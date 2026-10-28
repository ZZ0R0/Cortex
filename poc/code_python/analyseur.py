"""L'analyseur : un dépôt de code Python → les opérations de takalaya V3 (calques, nœuds, rôles, dénotations, renvois, étendues).

À quoi ça sert : c'est le chemin texte → calques du parsing structuré (PLAN-AGENT §5). Sur `poc/ingestion/dates.py`, il écrit le calque
du fichier, le calque de chaque fonction (`est_date`…), un nœud par morceau de syntaxe (l'appel `FORME_DATE.fullmatch(base)`, le
nom `base`…), la dénotation de chaque nom dans sa portée (`base` dans le calque `est_date`), le renvoi de chaque occurrence vers son
symbole (le `FORME_DATE` lu dans `est_date` → le symbole FORME_DATE du fichier), les appels résolus (`appelle→`), les imports résolus
(`importe→`), et l'étendue en octets de chaque nœud.

Ce qu'il fait, dans l'ordre :
1. chaque fichier est lu par `ast` (l'arbre) et `tokenize` (les commentaires, et la position des identifiants que `ast` ne situe pas :
   le nom après `def`, après `except … as`, dans `global`) ; chaque nœud ast devient un nœud typé par `schéma:python` (TABLE_AST) ;
2. les portées : chaque fichier, classe, fonction, lambda, compréhension est un calque ; chaque liaison d'un nom y est notée ;
3. quand tous les fichiers sont lus : les symboles (un par nom lié par portée), les imports (vers un fichier, un symbole d'un autre
   fichier, ou un module externe), puis la résolution de chaque occurrence (portee.py), puis les appels et les attributs ;
4. l'écriture des opérations : un fichier jsonl par fichier source, plus le schéma et le projet.

Lancement : `cd poc && ../.venv/bin/python -m code_python.analyseur --projet cortex-poc` (ou `takalaya-tests`, ou `tous`).
"""

from __future__ import annotations

import argparse
import ast
import bisect
import io
import json
import keyword
import re
import sys
import time
import tokenize as tokenize_stdlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from code_python.operations import ecrire_jsonl
from code_python.portee import Portee, Resolu, deplacer_les_globales, portee_englobante_non_comprehension, resoudre, \
    resoudre_dans_le_fichier, resoudre_nonlocal
from code_python.schema import ATTRIBUTS_AST, CONTEXTES, NOM_DU_SCHEMA, OPERATEURS, STYLE_PAR_DEFAUT, TABLE_AST, Schema, \
    operations_du_schema

RACINE_POC = Path(__file__).resolve().parent.parent
SORTIE = RACINE_POC / "data" / "code_python"

# Les dépôts analysés : racine du dépôt, dossier analysé (relatif à la racine), racine des modules (l'entrée de sys.path), exclusions
PROJETS = {
    "cortex-poc": {"racine": RACINE_POC.parent, "dossier": "poc", "modules": "poc",
                   "exclus": ["poc/data", ".venv"]},
    "takalaya-tests": {"racine": RACINE_POC.parent / "takalaya", "dossier": "code/tests/python", "modules": "code/tests/python",
                       "exclus": []},
}

TYPES_DE_COMPREHENSION = {"ListComp": "liste", "SetComp": "ensemble", "DictComp": "dictionnaire", "GeneratorExp": "générateur"}
NOMS_DE_COMPREHENSION = {"ListComp": "<listcomp>", "SetComp": "<setcomp>", "DictComp": "<dictcomp>", "GeneratorExp": "<genexpr>"}


@dataclass
class Noeud:
    """Un nœud du modèle, avant l'écriture des opérations.

    Exemple : l'appel `FORME_DATE.fullmatch(base)` → Noeud(type="appel", calque=<est_date>, parties=[("fonction", <attribut>),
    ("argument#1", <nom base>)], debut=5911, fin=5937).
    """

    id: int
    type: str
    calque: int | None
    attributs: dict = field(default_factory=dict)
    parties: list = field(default_factory=list)
    debut: int | None = None
    fin: int | None = None
    est_calque: bool = False
    fichier: int | None = None
    renvois: list = field(default_factory=list)


def debuts_des_lignes(source: bytes) -> list[int]:
    """Les octets où commence chaque ligne (0, puis après chaque `\n`).

    Exemple : `debuts_des_lignes(b"a\nbc\n")` → `[0, 2, 5]`. Ce qu'elle fait : `bytes.find` de saut en saut (pas une boucle par octet).
    """
    debuts = [0]
    i = source.find(b"\n")
    while i >= 0:
        debuts.append(i + 1)
        i = source.find(b"\n", i + 1)
    return debuts


class Jetons:
    """Les jetons de `tokenize` d'un fichier, avec leurs positions en octets.

    À quoi ça sert : `ast` ne situe pas certains identifiants (le nom après `def`, après `as` dans `except E as e`, les noms d'un
    `global`) ni les commentaires ; les jetons les situent. `tokenize` donne des colonnes en caractères ; elles sont converties en octets.

    Exemple : sur `def est_date(base):`, `suivant(0, chaine="def")` → le jeton « def » ; le jeton suivant de type NAME → « est_date ».
    """

    def __init__(self, source: bytes, debuts_lignes: list[int], bom: int = 0):
        lignes = source.split(b"\n")
        textes = [ligne.decode("utf-8") for ligne in lignes]
        # une ligne en ASCII : une colonne en caractères est une colonne en octets, bornée à la ligne comme la tranche `[:c]` (le jeton
        # NEWLINE finit après le `\n`, que `split` retire) ; sinon le préfixe est encodé
        ascii_ = [ligne.isascii() for ligne in lignes]
        if bom:                                 # `tokenize` compte les colonnes de la première ligne sans la marque d'ordre des octets
            textes[0] = textes[0][1:]
            debuts_lignes = [debuts_lignes[0] + bom] + debuts_lignes[1:]
        self.liste: list[tuple[int, str, int, int]] = []
        for jeton in tokenize_stdlib.tokenize(io.BytesIO(source).readline):
            if jeton.type in (tokenize_stdlib.ENCODING, tokenize_stdlib.ENDMARKER):
                continue
            (l1, c1), (l2, c2) = jeton.start, jeton.end
            if l1 - 1 < len(textes):
                debut = debuts_lignes[l1 - 1] + (min(c1, len(lignes[l1 - 1])) if ascii_[l1 - 1] else len(textes[l1 - 1][:c1].encode("utf-8")))
            else:
                debut = len(source)
            if l2 - 1 < len(textes):
                fin = debuts_lignes[l2 - 1] + (min(c2, len(lignes[l2 - 1])) if ascii_[l2 - 1] else len(textes[l2 - 1][:c2].encode("utf-8")))
            else:
                fin = len(source)
            self.liste.append((jeton.type, jeton.string, debut, fin))
        self.debuts = [j[2] for j in self.liste]

    def suivant(self, depuis: int, chaine: str | None = None, sorte: int | None = None) -> tuple[int, str, int, int]:
        """Le premier jeton qui commence à `depuis` ou après, de cette chaîne ou de cette sorte."""
        for jeton in self.liste[bisect.bisect_left(self.debuts, depuis):]:
            if (chaine is None or jeton[1] == chaine) and (sorte is None or jeton[0] == sorte):
                return jeton
        raise ValueError(f"jeton {chaine or sorte} introuvable après l'octet {depuis}")

    def precedent(self, avant: int, chaine: str) -> tuple[int, str, int, int]:
        """Le dernier jeton de cette chaîne qui commence avant l'octet `avant`."""
        for jeton in reversed(self.liste[:bisect.bisect_left(self.debuts, avant)]):
            if jeton[1] == chaine:
                return jeton
        raise ValueError(f"jeton {chaine} introuvable avant l'octet {avant}")

    def entre(self, debut: int, fin: int, sorte: int) -> list[tuple[int, str, int, int]]:
        """Les jetons d'une sorte compris dans `[debut, fin)`."""
        trouves = []
        for jeton in self.liste[bisect.bisect_left(self.debuts, debut):]:
            if jeton[2] >= fin:
                break
            if jeton[0] == sorte and jeton[3] <= fin:
                trouves.append(jeton)
        return trouves

    def commentaires(self) -> list[tuple[int, str, int, int]]:
        return [j for j in self.liste if j[0] == tokenize_stdlib.COMMENT]


@dataclass
class InfoImport:
    """Un nom importé, en attente de résolution (quand tous les fichiers sont lus)."""

    noeud: int
    sorte: str            # « import » ou « depuis »
    module: str           # le module écrit (« a.b.c » pour import a.b.c ; « ingestion.dates » pour from ingestion.dates import x)
    niveau: int           # les points d'un import relatif
    nom: str              # le nom importé (« est_date ») ; pour `import a.b.c` : « a.b.c »
    alias: str | None
    portee: Portee


class AnalyseFichier:
    """L'analyse d'un fichier : l'arbre de nœuds, les portées, les occurrences à résoudre.

    Exemple : `AnalyseFichier(projet, Path("poc/ingestion/dates.py"), parent=<dossier ingestion>)`.
    """

    def __init__(self, projet: "Projet", chemin_relatif: str, source: bytes, parent: int):
        self.projet = projet
        self.schema = projet.schema
        self.chemin = chemin_relatif
        self.source = source
        self.debuts_lignes = debuts_des_lignes(source)
        self.arbre = ast.parse(source, filename=chemin_relatif, type_comments=False)
        self.bom = 3 if source.startswith(b"\xef\xbb\xbf") else 0     # `ast` et `tokenize` comptent la ligne 1 sans la marque (U+FEFF)
        self.jetons = Jetons(source, self.debuts_lignes, self.bom)
        self.portees: list[Portee] = []
        self.portee_de: dict[int, Portee] = {}
        self.occurrences: list[tuple[int, str, Portee]] = []
        self.appels: list[tuple[int, Portee]] = []
        self.attributs_a_resoudre: list[tuple[int, Portee]] = []
        self.imports: list[InfoImport] = []
        self.classes: list[tuple[int, list[int], Portee]] = []
        self.commentaires_dans_un_litteral = 0
        nom = chemin_relatif.rsplit("/", 1)[-1]
        self.id = projet.creer_calque("fichier", parent, nom, 0, len(source), fichier=None)
        projet.noeuds[self.id].fichier = self.id
        projet.noeuds[self.id].attributs["chemin"] = chemin_relatif
        self.portee = self.nouvelle_portee(self.id, "fichier", nom, None)
        for k, instruction in enumerate(self.arbre.body, 1):
            projet.ajouter_partie(self.id, f"corps#{k}", self.visiter(instruction, self.id))
        if source and not source.endswith(b"\n"):
            projet.noeuds[self.id].attributs["sans_saut_final"] = True      # le gabarit du fichier n'écrit pas le dernier saut de ligne
        ranges = RangementDesBlocs(self).ranger()
        self.attacher_les_commentaires(ranges)

    # --- les outils ---

    def octet(self, ligne: int, colonne: int) -> int:
        return self.debuts_lignes[ligne - 1] + colonne + (self.bom if ligne == 1 else 0)

    def etendue(self, n: ast.AST) -> tuple[int, int]:
        """Les octets `[début, fin)` d'un nœud ast ; calculés pour ceux qu'`ast` ne situe pas (clause `for`, `with … as`, `case`)."""
        if isinstance(n, ast.comprehension):
            jeton_for = self.jetons.precedent(self.etendue(n.target)[0], "for")
            debut = jeton_for[2]
            if n.is_async:
                debut = self.jetons.precedent(debut, "async")[2]
            fins = [self.etendue(x)[1] for x in [n.target, n.iter, *n.ifs]]
            return debut, max(fins)
        if isinstance(n, ast.withitem):
            morceaux = [self.etendue(n.context_expr)] + ([self.etendue(n.optional_vars)] if n.optional_vars else [])
            return morceaux[0][0], max(f for _, f in morceaux)
        if isinstance(n, ast.match_case):
            debut = self.jetons.precedent(self.etendue(n.pattern)[0], "case")[2]
            return debut, self.etendue(n.body[-1])[1]
        return self.octet(n.lineno, n.col_offset), self.octet(n.end_lineno, n.end_col_offset)

    def texte(self, debut: int, fin: int) -> str:
        return self.source[debut:fin].decode("utf-8")

    def nouvelle_portee(self, calque: int, sorte: str, nom: str, parent: Portee | None) -> Portee:
        portee = Portee(calque, sorte, nom, parent)
        self.portees.append(portee)
        self.portee_de[calque] = portee
        return portee

    def creer(self, type_: str, calque: int, attributs: dict, parties: list, debut: int, fin: int) -> int:
        return self.projet.creer(type_, calque, attributs, parties, debut, fin, self.id)

    def creer_nom(self, nom: str, calque: int, debut: int, contexte: str, portee: Portee | None,
                  fin: int | None = None) -> int:
        """Une occurrence d'identifiant (nœud `nom`), à résoudre depuis `portee` (rien si `portee` est None).

        Exemple : le `base` de `FORME_DATE.fullmatch(base)` → nom{nom: base, contexte: lecture}, résolu depuis la portée de est_date.
        """
        if fin is None:
            jeton = self.jetons.suivant(debut, sorte=tokenize_stdlib.NAME)
            if jeton[2] != debut:
                raise ValueError(f"{self.chemin} : identifiant {nom!r} attendu à l'octet {debut}, trouvé {jeton[1]!r}")
            fin = jeton[3]
        attributs = {"nom": nom, "contexte": contexte}
        ecrit = self.texte(debut, fin)
        if ecrit != nom:
            attributs["texte"] = ecrit          # un identifiant non normalisé NFKC : le texte écrit diffère du nom
        identifiant = self.creer("nom", calque, attributs, [], debut, fin)
        if portee is not None:
            self.occurrences.append((identifiant, nom, portee))
        return identifiant

    def nom_apres(self, depuis: int, mot: str) -> tuple[int, str, int, int]:
        """Le jeton identifiant qui suit le mot-clé `mot` (le nom après `def`, `class`, `as`)."""
        jeton = self.jetons.suivant(depuis, chaine=mot, sorte=tokenize_stdlib.NAME)
        return self.jetons.suivant(jeton[3], sorte=tokenize_stdlib.NAME)

    def attribut(self, valeur):
        if isinstance(valeur, ast.expr_context):
            return CONTEXTES[type(valeur).__name__]
        if isinstance(valeur, (ast.operator, ast.boolop, ast.unaryop, ast.cmpop)):
            return OPERATEURS[type(valeur).__name__]
        if isinstance(valeur, list):
            return [self.attribut(v) for v in valeur]
        return valeur

    # --- la visite ---

    def visiter(self, n: ast.AST, calque: int) -> int:
        """Le nœud ast `n`, écrit dans `calque` : rend l'id de son nœud."""
        methode = getattr(self, "visiter_" + type(n).__name__, None)
        if methode is not None:
            return methode(n, calque)
        return self.visiter_generique(n, calque)

    def visiter_generique(self, n: ast.AST, calque: int, attributs: dict | None = None) -> int:
        """Un nœud ast par la table du schéma : chaque champ-nœud devient une partie (rangée si c'est une liste), chaque champ simple un
        attribut ; un champ inconnu fait échouer l'analyse."""
        classe = type(n).__name__
        type_, _, champs = TABLE_AST[classe]
        connus = ATTRIBUTS_AST.get(classe, {})
        attributs = {} if attributs is None else attributs
        parties = []
        for champ in n._fields:
            valeur = getattr(n, champ)
            if champ in champs:
                role = champs[champ]
                if isinstance(valeur, list):
                    for k, v in enumerate(valeur, 1):
                        if v is not None:
                            parties.append((f"{role}#{k}", self.visiter(v, calque)))
                elif valeur is not None:
                    parties.append((role, self.visiter(valeur, calque)))
            elif champ in connus:
                cle = connus[champ]
                if cle is None:
                    if isinstance(valeur, list) and valeur and isinstance(valeur[0], ast.AST):
                        raise NotImplementedError(f"{self.chemin} : {classe}.{champ} non modélisé (paramètres de type, PEP 695)")
                elif valeur is not None:
                    attributs[cle] = self.attribut(valeur)
            else:
                raise ValueError(f"{self.chemin} : champ ast inconnu {classe}.{champ}")
        if classe == "TryStar":
            attributs["étoile"] = True          # `except*` : le gabarit de `essai` le lit (takalaya D87)
        if classe in ("AsyncFor", "AsyncWith"):
            attributs["asynchrone"] = True      # `async for`, `async with` : même type que `for`, `with`
        debut, fin = self.etendue(n)
        return self.creer(type_, calque, attributs, parties, debut, fin)

    def visiter_JoinedStr(self, n: ast.JoinedStr, calque: int) -> int:
        """Une f-string, écrite pour que ses seules règles redonnent son texte exactement (PLAN-AGENT §11.11).

        Le texte d'une f-string se coupe aux `{…}` de ses valeurs formatées (leurs étendues `ast` sont exactes) : entre deux, un morceau
        de texte brut — le texte d'un littéral, les guillemets et le préfixe d'une chaîne collée (`"a " f"{b}"` : le morceau `a " f"`),
        les sauts de ligne entre deux chaînes collées sur deux lignes. Attributs :
        - la `chaîne_formatée` : `préfixe` et `guillemet` de sa première chaîne (`f"`, `rf` et trois guillemets, `"` si elle n'est pas
          une f-string), `guillemet_fin` si la dernière se ferme autrement ; une spécification de format (`:>{w}`) n'en a pas ;
        - un littéral : `texte_fstring`, le morceau brut qui lui revient (`texte_fstring_vide` s'il est vide : le `y=` d'un `{y=}` est
          dans les accolades) ;
        - un morceau sans littéral (`f"{x}" f"{y}"` : `" f"`) : `avant` sur la valeur formatée qui le suit, `après` sur la dernière ;
        - une valeur formatée (`valeur_formatee_exacte`) : ses blancs, son `=`, ses parenthèses, une conversion `!r` que `=` sous-entend.

        Exemple : `f"v{b!r}"` → chaîne_formatée{préfixe: f, guillemet: ", partie#1: littéral{texte: v}, partie#2: …} ;
        `"a {" f"{b}"` → préfixe vide, le littéral `a {" f"` (son accolade n'est pas doublée : la première chaîne n'est pas une f-string).
        """
        identifiant = self.visiter_generique(n, calque)
        debut, fin = self.etendue(n)
        texte = self.texte(debut, fin)
        noeud = self.projet.noeuds[identifiant]
        entete = FORME_ENTETE_FSTRING.match(texte)
        if texte.startswith(":") or entete is None:
            debut_morceaux, fin_morceaux = debut + 1, fin       # une spécification de format : le `:` est écrit par la valeur formatée
        else:
            prefixe, guillemet = entete.group(1), entete.group(2)
            noeud.attributs["guillemet"] = guillemet
            if prefixe:
                noeud.attributs["préfixe"] = prefixe       # vide : la première chaîne collée n'est pas une f-string (`"a " f"{b}"`)
            fermeture = self.guillemet_de_fin(fin)
            if fermeture != guillemet:
                noeud.attributs["guillemet_fin"] = fermeture
            debut_morceaux, fin_morceaux = debut + len(entete.group(0).encode("utf-8")), fin - len(fermeture)
            if "\n" in texte and self.entre_parentheses_propres(debut, fin) \
                    and len(self.jetons.entre(debut, fin, tokenize_stdlib.FSTRING_START) + self.jetons.entre(debut, fin, tokenize_stdlib.STRING)) > 1:
                noeud.attributs["multiligne"] = True    # `(f"a"\n f"b")` : deux chaînes collées sur deux lignes, entre parenthèses
        parties = [self.projet.noeuds[partie] for _, partie in noeud.parties]
        curseur, litteral = debut_morceaux, None
        for valeur, morceau in zip(n.values, parties):
            if isinstance(valeur, ast.FormattedValue):
                debut_fv, fin_fv = self.etendue(valeur)
                self.morceau_de_fstring(litteral, morceau, "avant", curseur, debut_fv)
                self.valeur_formatee_exacte(valeur, morceau, debut_fv, fin_fv)
                curseur, litteral = fin_fv, None
            elif morceau.type == "littéral":
                litteral = morceau
        dernier = parties[-1] if parties and isinstance(n.values[-1], ast.FormattedValue) else None
        self.morceau_de_fstring(litteral, dernier, "après", curseur, fin_morceaux)
        return identifiant

    def morceau_de_fstring(self, litteral: Noeud | None, porteur: Noeud | None, cle: str, debut: int, fin: int) -> None:
        """Le morceau brut `[debut, fin)` d'une f-string : au littéral qui le couvre (`texte_fstring`), sinon, s'il n'est pas vide, à la
        valeur formatée voisine (`avant` ou `après`).

        Exemple : `f"a{x}b" "c"` : le morceau `b" "c` au littéral `bc` ; `f"{x}" f"{y}"` : `" f"` en `avant` de `{y}`.
        """
        morceau = self.texte(debut, fin) if fin > debut else ""
        if litteral is not None:
            if not morceau:
                litteral.attributs["texte_fstring_vide"] = True
            elif morceau != litteral.attributs["texte"]:
                litteral.attributs["texte_fstring"] = morceau
        elif morceau and porteur is not None:
            porteur.attributs[cle] = morceau

    def valeur_formatee_exacte(self, n: ast.FormattedValue, noeud: Noeud, debut: int, fin: int) -> None:
        """Ce que le texte d'une valeur formatée dit en plus de ses parties : `ouverture` (les blancs après `{`), `entre_parenthèses`
        (des parenthèses autour de la valeur), `après_valeur` (les blancs et le `=` après elle), `conversion_implicite` (`{y=}` : `ast`
        y met `!r`, que le texte n'écrit pas).

        Exemple : `{y=}` → {après_valeur: « = », conversion_implicite: True} ; `{(a if b else c)}` → {entre_parenthèses: True} ;
        `{x!r:>{w}}` → rien.
        """
        debut_valeur, fin_valeur = self.etendue(n.value)
        borne = self.etendue(n.format_spec)[0] if n.format_spec is not None else fin - 1
        apres = self.texte(fin_valeur, borne)
        if n.conversion != -1:
            if "!" in apres:
                apres = apres[:apres.rindex("!")]
            else:
                noeud.attributs["conversion_implicite"] = True
        ouverture = self.texte(debut + 1, debut_valeur)
        if ouverture.endswith("(") and apres.startswith(")"):
            noeud.attributs["entre_parenthèses"] = True
            ouverture, apres = ouverture[:-1], apres[1:]
        if ouverture:
            noeud.attributs["ouverture"] = ouverture
        if apres:
            noeud.attributs["après_valeur"] = apres

    def entre_parentheses_propres(self, debut: int, fin: int) -> bool:
        """Le texte `[debut, fin)` est-il entouré de parenthèses qui ne sont que les siennes (`x = (f"a"\n f"b")`), pas celles d'un appel
        (`print(f"a"\n f"b")`) ni d'un n-uplet ?"""
        avant = self.source[:debut].rstrip()
        apres = self.source[fin:].lstrip()
        if not avant.endswith(b"(") or not apres.startswith(b")"):
            return False
        avant = avant[:-1].rstrip()
        mot = re.search(rb"[A-Za-z_][A-Za-z_0-9]*$", avant)
        if mot is not None:
            return keyword.iskeyword(mot.group(0).decode("ascii"))    # `return (…)` : les siennes ; `print(…)` : celles de l'appel
        return avant[-1:] not in (b")", b"]", b"\"", b"'") and not avant[-1:].isalnum()

    def guillemet_de_fin(self, fin: int) -> str:
        """Le guillemet qui ferme la dernière chaîne d'une f-string (`f"a" 'b'` → `'`), lu sur son jeton."""
        for jeton in reversed(self.jetons.liste[:bisect.bisect_left(self.jetons.debuts, fin)]):
            if jeton[3] == fin and jeton[0] in (tokenize_stdlib.FSTRING_END, tokenize_stdlib.STRING):
                if jeton[0] == tokenize_stdlib.FSTRING_END:
                    return jeton[1]
                corps = jeton[1].lstrip("rRbBuUfF")
                return corps[:3] if corps[:3] in ('"""', "'''") else corps[:1]
            if jeton[3] < fin:
                break
        return self.texte(fin - 1, fin)

    def visiter_Tuple(self, n: ast.Tuple, calque: int) -> int:
        """Un n-uplet : `parenthèses` s'il est écrit entre parenthèses qui sont les siennes (`(a, b)`, `('email',)`) — pas celles d'un
        élément (`(a), (b)`) ; le gabarit les écrit alors, et la réécriture au plus près d'un n-uplet dont un élément change les garde.

        Exemple : `fields = ('email',)` → n_uplet{parenthèses: True, élément#1: littéral} ; `x = a, b` → n_uplet sans l'attribut.
        """
        debut, fin = self.etendue(n)
        attributs = {"parenthèses": True} if self.entre_ses_parentheses(debut, fin) else {}
        return self.visiter_generique(n, calque, attributs)

    def entre_ses_parentheses(self, debut: int, fin: int) -> bool:
        """Le texte `[debut, fin)` commence par `(` et finit par la `)` qui lui répond (`(a, b)` vrai ; `(a), (b)` faux)."""
        jetons = self.jetons.entre(debut, fin, tokenize_stdlib.OP)
        if not jetons or jetons[0][1] != "(" or jetons[0][2] != debut or self.source[fin - 1:fin] != b")":
            return False
        profondeur = 0
        for jeton in jetons:
            if jeton[1] in "([{":
                profondeur += 1
            elif jeton[1] in ")]}":
                profondeur -= 1
                if profondeur == 0:
                    return jeton[3] == fin
        return False

    def visiter_If(self, n: ast.If, calque: int) -> int:
        """Un `si` : `else:` suivi d'un seul `if` imbriqué et `elif` donnent le même arbre `ast` ; la source dit lequel. Le `si` dont
        le `sinon` est un `if` écrit dans un bloc `else:` reçoit `sinon_bloc` (le gabarit écrit alors `else:` et le `if` en dessous,
        sinon `elif`).

        Exemple : `if a:\n    x\nelse:\n    if b:\n        y` → si{sinon_bloc: True, sinon#1: si{…}} ; `if a: x\nelif b: y` → rien.
        """
        attributs = {}
        if len(n.orelse) == 1 and isinstance(n.orelse[0], ast.If):
            debut = self.etendue(n.orelse[0])[0]
            if self.texte(debut, debut + 4) != "elif":
                attributs["sinon_bloc"] = True
        return self.visiter_generique(n, calque, attributs)

    def visiter_Constant(self, n: ast.Constant, calque: int) -> int:
        debut, fin = self.etendue(n)
        sorte = "Ellipsis" if n.value is Ellipsis else type(n.value).__name__
        attributs = {"texte": self.texte(debut, fin), "sorte": sorte}
        if "\n" in attributs["texte"] and len(self.jetons.entre(debut, fin, tokenize_stdlib.STRING)) > 1:
            attributs["multiligne"] = True      # `("a"\n "b")` : deux chaînes collées sur deux lignes, à écrire entre parenthèses
        return self.creer("littéral", calque, attributs, [], debut, fin)

    def visiter_Name(self, n: ast.Name, calque: int) -> int:
        contexte = CONTEXTES[type(n.ctx).__name__]
        portee = self.portee_de[calque]
        debut, fin = self.etendue(n)
        identifiant = self.creer_nom(n.id, calque, debut, contexte, portee, fin)
        if contexte != "lecture":
            portee.lier(n.id, "affectation" if contexte == "écriture" else "suppression", identifiant)
        return identifiant

    def visiter_AnnAssign(self, n: ast.AnnAssign, calque: int) -> int:
        """`x: int = 0` lie x ; `x: int` sans valeur ne lie rien à l'exécution (aucune instruction) mais rend x local dans une fonction :
        la cible est notée de contexte « annotation » (liaison de sorte « annotation »)."""
        if n.value is not None or not isinstance(n.target, ast.Name):
            return self.visiter_generique(n, calque)
        portee = self.portee_de[calque]
        debut, fin = self.etendue(n.target)
        cible = self.creer_nom(n.target.id, calque, debut, "annotation", portee, fin)
        portee.lier(n.target.id, "annotation", cible)
        parties = [("cible", cible), ("annotation", self.visiter(n.annotation, calque))]
        debut, fin = self.etendue(n)
        return self.creer("affectation_annotée", calque, {"simple": n.simple}, parties, debut, fin)

    def visiter_NamedExpr(self, n: ast.NamedExpr, calque: int) -> int:
        """`(x := v)` : x est lié dans la première portée qui n'est pas une compréhension (règle `lie_dans_l_englobant`)."""
        valeur = self.visiter(n.value, calque)
        portee = portee_englobante_non_comprehension(self.portee_de[calque], self.schema)
        debut, fin = self.etendue(n.target)
        cible = self.creer_nom(n.target.id, calque, debut, "écriture", portee, fin)
        portee.lier(n.target.id, "affectation", cible)
        debut, fin = self.etendue(n)
        return self.creer("affectation_expression", calque, {}, [("cible", cible), ("valeur", valeur)], debut, fin)

    def debut_avec_decorateurs(self, n: ast.FunctionDef | ast.ClassDef) -> int:
        """Le début d'une définition, décorateurs compris (`ast` la fait commencer au mot `def`) : l'octet du premier `@`."""
        debut = self.etendue(n)[0]
        if n.decorator_list:
            debut = min(debut, self.jetons.precedent(self.etendue(n.decorator_list[0])[0], "@")[2])
        return debut

    def visiter_FunctionDef(self, n: ast.FunctionDef, calque: int) -> int:
        """Une fonction : un calque (type `fonction`) membre du calque englobant, qui porte sa portée."""
        if getattr(n, "type_params", None):
            raise NotImplementedError(f"{self.chemin} : paramètres de type (PEP 695) non modélisés")
        regle = self.schema.evalue_dans_l_englobant.get("fonction", set())
        englobante = self.portee_de[calque]
        debut, fin = self.debut_avec_decorateurs(n), self.etendue(n)[1]
        fonction = self.projet.creer_calque("fonction", calque, n.name, debut, fin, self.id)
        self.projet.noeuds[fonction].attributs["asynchrone"] = isinstance(n, ast.AsyncFunctionDef)
        portee = self.nouvelle_portee(fonction, "fonction", n.name, englobante)
        dans = lambda partie: calque if partie in regle else fonction      # noqa: E731 — le calque où une partie est lue
        for k, decorateur in enumerate(n.decorator_list, 1):
            self.projet.ajouter_partie(fonction, f"décorateur#{k}", self.visiter(decorateur, dans("décorateur")))
            if isinstance(decorateur, ast.Name):
                portee.decorateurs.append(decorateur.id)
        jeton = self.nom_apres(self.etendue(n)[0], "def")
        nom = self.creer_nom(n.name, calque, jeton[2], "définition", englobante, jeton[3])
        self.projet.ajouter_partie(fonction, "nom", nom)
        englobante.lier(n.name, "définition", fonction)
        self.parametres(n.args, fonction, portee, dans)
        if n.returns is not None:
            self.projet.ajouter_partie(fonction, "retour", self.visiter(n.returns, dans("retour")))
        for k, instruction in enumerate(n.body, 1):
            self.projet.ajouter_partie(fonction, f"corps#{k}", self.visiter(instruction, fonction))
        return fonction

    visiter_AsyncFunctionDef = visiter_FunctionDef

    def parametres(self, args: ast.arguments, fonction: int, portee: Portee, dans) -> None:
        """Les paramètres mis à plat, dans l'ordre écrit : `paramètre#1…` ; défauts et annotations lus dans l'englobant (règle)."""
        positionnels = args.posonlyargs + args.args
        defauts = [None] * (len(positionnels) - len(args.defaults)) + list(args.defaults)
        liste = [(a, d, "positionnel_seul" if i < len(args.posonlyargs) else "positionnel")
                 for i, (a, d) in enumerate(zip(positionnels, defauts))]
        if args.vararg:
            liste.append((args.vararg, None, "étoile"))
        liste += [(a, d, "mot_clé_seul") for a, d in zip(args.kwonlyargs, args.kw_defaults)]
        if args.kwarg:
            liste.append((args.kwarg, None, "double_étoile"))
        premier_mot_cle_seul = len(positionnels) + 1 if args.kwonlyargs and not args.vararg else None
        for k, (a, defaut, sorte) in enumerate(liste, 1):
            debut_du_nom, fin = self.etendue(a)
            parties = [("nom", self.creer_nom(a.arg, fonction, debut_du_nom, "paramètre", portee))]
            # l'étendue du paramètre couvre ce que son gabarit écrit : `*args`, `**kw`, le `*, ` du premier mot-clé seul, le `, /` du
            # dernier positionnel seul (sinon ces signes restent dans le texte de la fonction quand le paramètre est remplacé :
            # `*args` → `self` rendait `*self`)
            debut = debut_du_nom
            if sorte == "étoile" or k == premier_mot_cle_seul:
                debut = self.jetons.precedent(debut_du_nom, "*")[2]
            elif sorte == "double_étoile":
                debut = self.jetons.precedent(debut_du_nom, "**")[2]
            if a.annotation is not None:
                parties.append(("annotation", self.visiter(a.annotation, dans("annotation_de_paramètre"))))
            if defaut is not None:
                parties.append(("défaut", self.visiter(defaut, dans("défaut"))))
                fin = max(fin, self.etendue(defaut)[1])
            if sorte == "positionnel_seul" and k == len(args.posonlyargs):
                fin = self.jetons.suivant(fin, "/")[3]
            parametre = self.creer("paramètre", fonction, {"nom": a.arg, "sorte": sorte}, parties, debut, fin)
            portee.lier(a.arg, "paramètre", parametre)
            if k == 1:
                portee.premier_parametre = a.arg
            self.projet.ajouter_partie(fonction, f"paramètre#{k}", parametre)

    def visiter_Lambda(self, n: ast.Lambda, calque: int) -> int:
        regle = self.schema.evalue_dans_l_englobant.get("lambda", set())
        debut, fin = self.etendue(n)
        fonction = self.projet.creer_calque("lambda", calque, "<lambda>", debut, fin, self.id)
        portee = self.nouvelle_portee(fonction, "lambda", "<lambda>", self.portee_de[calque])
        self.parametres(n.args, fonction, portee, lambda partie: calque if partie in regle else fonction)
        self.projet.ajouter_partie(fonction, "valeur", self.visiter(n.body, fonction))
        return fonction

    def visiter_ClassDef(self, n: ast.ClassDef, calque: int) -> int:
        """Une classe : un calque (type `classe`) ; ses décorateurs, bases et mots-clés sont lus dans l'englobant (règle)."""
        if getattr(n, "type_params", None):
            raise NotImplementedError(f"{self.chemin} : paramètres de type (PEP 695) non modélisés")
        regle = self.schema.evalue_dans_l_englobant.get("classe", set())
        englobante = self.portee_de[calque]
        debut, fin = self.debut_avec_decorateurs(n), self.etendue(n)[1]
        classe = self.projet.creer_calque("classe", calque, n.name, debut, fin, self.id)
        portee = self.nouvelle_portee(classe, "classe", n.name, englobante)
        dans = lambda partie: calque if partie in regle else classe      # noqa: E731
        for k, decorateur in enumerate(n.decorator_list, 1):
            self.projet.ajouter_partie(classe, f"décorateur#{k}", self.visiter(decorateur, dans("décorateur")))
        jeton = self.nom_apres(self.etendue(n)[0], "class")
        self.projet.ajouter_partie(classe, "nom", self.creer_nom(n.name, calque, jeton[2], "définition", englobante, jeton[3]))
        if not n.bases and not n.keywords and self.jetons.suivant(jeton[3])[1] == "(":
            self.projet.noeuds[classe].attributs["parenthèses"] = True     # `class C():` (le gabarit écrit `()`, `ast` ne le dit pas)
        englobante.lier(n.name, "définition", classe)
        bases = []
        for k, base in enumerate(n.bases, 1):
            bases.append(self.visiter(base, dans("base")))
            self.projet.ajouter_partie(classe, f"base#{k}", bases[-1])
        for k, mot in enumerate(n.keywords, 1):
            self.projet.ajouter_partie(classe, f"mot_clé#{k}", self.visiter(mot, dans("mot_clé")))
        for k, instruction in enumerate(n.body, 1):
            self.projet.ajouter_partie(classe, f"corps#{k}", self.visiter(instruction, classe))
        self.classes.append((classe, bases, englobante))
        return classe

    def visiter_comprehension_calque(self, n, calque: int) -> int:
        """Une compréhension : un calque (portée propre) ; la source de la première clause est lue dans l'englobant (règle)."""
        classe = type(n).__name__
        regle = self.schema.evalue_dans_l_englobant.get("compréhension", set())
        debut, fin = self.etendue(n)
        comprehension = self.projet.creer_calque("compréhension", calque, NOMS_DE_COMPREHENSION[classe], debut, fin, self.id)
        self.projet.noeuds[comprehension].attributs["sorte"] = TYPES_DE_COMPREHENSION[classe]
        self.nouvelle_portee(comprehension, "compréhension", NOMS_DE_COMPREHENSION[classe], self.portee_de[calque])
        for k, clause in enumerate(n.generators, 1):
            parties = [("cible", self.visiter(clause.target, comprehension))]
            source_dans = calque if (k == 1 and "source de la clause 1" in regle) else comprehension
            parties.append(("source", self.visiter(clause.iter, source_dans)))
            for j, filtre in enumerate(clause.ifs, 1):
                parties.append((f"filtre#{j}", self.visiter(filtre, comprehension)))
            debut_c, fin_c = self.etendue(clause)
            identifiant = self.creer("clause_pour", comprehension, {"asynchrone": bool(clause.is_async)}, parties, debut_c, fin_c)
            self.projet.ajouter_partie(comprehension, f"clause#{k}", identifiant)
        if classe == "DictComp":
            self.projet.ajouter_partie(comprehension, "clé", self.visiter(n.key, comprehension))
            self.projet.ajouter_partie(comprehension, "valeur", self.visiter(n.value, comprehension))
        else:
            self.projet.ajouter_partie(comprehension, "élément", self.visiter(n.elt, comprehension))
        return comprehension

    visiter_ListComp = visiter_SetComp = visiter_DictComp = visiter_GeneratorExp = visiter_comprehension_calque

    def visiter_imports(self, n: ast.Import | ast.ImportFrom, calque: int) -> int:
        """`import a.b as c`, `from m import x as y` : un nœud `nom_importé` par nom, qui lie le nom dans la portée."""
        portee = self.portee_de[calque]
        parties = []
        for k, alias in enumerate(n.names, 1):
            debut, fin = self.etendue(alias)
            attributs = {"nom": alias.name}
            if alias.asname:
                attributs["alias"] = alias.asname
            sous_parties = []
            if alias.name == "*":
                identifiant = self.creer("nom_importé", calque, attributs, [], debut, fin)
                portee.imports_etoile.append(identifiant)
            else:
                lie = alias.asname or (alias.name.split(".")[0] if isinstance(n, ast.Import) else alias.name)
                noms = self.jetons.entre(debut, fin, tokenize_stdlib.NAME)
                jeton = noms[-1] if alias.asname else noms[0]
                sous_parties.append(("nom", self.creer_nom(lie, calque, jeton[2], "importation", portee, jeton[3])))
                attributs["lie"] = lie
                identifiant = self.creer("nom_importé", calque, attributs, sous_parties, debut, fin)
                portee.lier(lie, "import", identifiant)
            if isinstance(n, ast.Import):
                self.imports.append(InfoImport(identifiant, "import", alias.name, 0, alias.name, alias.asname, portee))
            else:
                self.imports.append(InfoImport(identifiant, "depuis", n.module or "", n.level, alias.name, alias.asname, portee))
            parties.append((f"importé#{k}", identifiant))
        debut, fin = self.etendue(n)
        if isinstance(n, ast.Import):
            return self.creer("import", calque, {}, parties, debut, fin)
        attributs = {"niveau": n.level}
        if n.module:
            attributs["module"] = n.module
        if self.jetons.suivant(self.jetons.suivant(debut, chaine="import")[3])[1] == "(":
            attributs["parenthèses"] = True     # `from m import (a, b)` : le gabarit écrit les parenthèses (`ast` ne les dit pas)
        return self.creer("import_depuis", calque, attributs, parties, debut, fin)

    visiter_Import = visiter_ImportFrom = visiter_imports

    def visiter_declaration(self, n: ast.Global | ast.Nonlocal, calque: int) -> int:
        """`global x, y` / `nonlocal x` : les noms sont déclarés dans la portée ; chaque nom est une occurrence (contexte déclaration)."""
        portee = self.portee_de[calque]
        debut, fin = self.etendue(n)
        jetons = self.jetons.entre(debut, fin, tokenize_stdlib.NAME)[1:]      # le premier est le mot-clé
        parties = []
        for k, (nom, jeton) in enumerate(zip(n.names, jetons), 1):
            (portee.globales if isinstance(n, ast.Global) else portee.nonlocales).add(nom)
            parties.append((f"nom#{k}", self.creer_nom(nom, calque, jeton[2], "déclaration", portee, jeton[3])))
        type_ = "déclaration_globale" if isinstance(n, ast.Global) else "déclaration_nonlocale"
        return self.creer(type_, calque, {}, parties, debut, fin)

    visiter_Global = visiter_Nonlocal = visiter_declaration

    def visiter_ExceptHandler(self, n: ast.ExceptHandler, calque: int) -> int:
        portee = self.portee_de[calque]
        parties = []
        if n.type is not None:
            parties.append(("type_exception", self.visiter(n.type, calque)))
        if n.name:
            jeton = self.nom_apres(self.etendue(n.type)[1], "as")
            parties.append(("nom", self.creer_nom(n.name, calque, jeton[2], "capture", portee, jeton[3])))
            portee.lier(n.name, "capture", parties[-1][1])
        for k, instruction in enumerate(n.body, 1):
            parties.append((f"corps#{k}", self.visiter(instruction, calque)))
        debut, fin = self.etendue(n)
        return self.creer("gestionnaire", calque, {}, parties, debut, fin)

    def visiter_capture(self, n, calque: int) -> int:
        """Les motifs de `match` qui lient un nom : `case x`, `case [*reste]`, `case {**reste}`, `case P() as p`."""
        identifiant = self.visiter_generique(n, calque)
        nom = n.rest if isinstance(n, ast.MatchMapping) else n.name
        if nom:
            portee = self.portee_de[calque]
            debut, fin = self.etendue(n)
            jeton = self.jetons.entre(debut, fin, tokenize_stdlib.NAME)[-1]
            occurrence = self.creer_nom(nom, calque, jeton[2], "capture", portee, jeton[3])
            self.projet.noeuds[identifiant].parties.append(("nom", occurrence))
            portee.lier(nom, "capture", occurrence)
        return identifiant

    visiter_MatchAs = visiter_MatchStar = visiter_MatchMapping = visiter_capture

    def visiter_Call(self, n: ast.Call, calque: int) -> int:
        identifiant = self.visiter_generique(n, calque)
        self.appels.append((identifiant, self.portee_de[calque]))
        if len(n.args) == 1 and not n.keywords and isinstance(n.args[0], ast.GeneratorExp) \
                and self.etendue(n.args[0])[1] == self.etendue(n)[1]:
            # `f(x for x in y)` : le générateur seul argument prend les parenthèses de l'appel (son étendue, `(x for x in y)`, les
            # contient) ; la règle de l'appel ne les écrit pas une seconde fois, et les écrit autour de lui quand il n'est plus seul
            # (`f((x for x in y), strict=False)`, un mot-clé ajouté par une version)
            generateur = next(e for r, e in self.projet.noeuds[identifiant].parties if r == "argument#1")
            self.projet.noeuds[generateur].attributs["parenthèses_de_l_appel"] = True
        return identifiant

    def visiter_Attribute(self, n: ast.Attribute, calque: int) -> int:
        identifiant = self.visiter_generique(n, calque)
        self.attributs_a_resoudre.append((identifiant, self.portee_de[calque]))
        return identifiant

    # --- les commentaires ---

    def attacher_les_commentaires(self, ranges: set[int]) -> None:
        """Les commentaires qui ne sont pas des éléments d'un bloc (`ranges` : l'octet de début de ceux qui le sont, PLAN-AGENT §11.7) —
        ceux d'une expression écrite sur plusieurs lignes, ceux d'entre deux décorateurs — deviennent chacun un nœud `commentaire`,
        partie `commentaire#k` du plus petit nœud qui le contient (un littéral excepté : un commentaire entre deux morceaux d'une chaîne
        concaténée fait partie du texte du littéral)."""
        noeuds = self.projet.noeuds
        enfants_tries: dict[int, list[int]] = {}

        def enfants(noeud: int) -> list[int]:
            if noeud not in enfants_tries:
                liste = [c for _, c in noeuds[noeud].parties if noeuds[c].debut is not None]
                enfants_tries[noeud] = sorted(liste, key=lambda c: noeuds[c].debut)
            return enfants_tries[noeud]

        for _, texte, debut, fin in self.jetons.commentaires():
            if debut in ranges:
                continue
            courant = self.id
            while True:
                suivant = None
                for c in enfants(courant):
                    if noeuds[c].debut <= debut and fin <= noeuds[c].fin:
                        suivant = c
                        break
                if suivant is None:
                    break
                courant = suivant
            if noeuds[courant].type in ("littéral", "nom"):
                self.commentaires_dans_un_litteral += 1
                continue
            rang = 1 + sum(1 for role, _ in noeuds[courant].parties if role.startswith("commentaire#"))
            identifiant = self.creer("commentaire", courant if noeuds[courant].est_calque else noeuds[courant].calque,
                                     {"texte": texte}, [], debut, fin)
            self.projet.ajouter_partie(courant, f"commentaire#{rang}", identifiant)
            enfants_tries.pop(courant, None)


# Les rôles ordonnés qui forment un bloc d'instructions (un élément par ligne logique, indenté sous un en-tête)
ROLES_DE_BLOC = ("corps", "sinon", "finalement")
# Les jetons qui ne disent rien de la structure : un en-tête est le dernier jeton significatif avant la première instruction d'un bloc
JETONS_DE_MISE_EN_FORME = {tokenize_stdlib.NEWLINE, tokenize_stdlib.NL, tokenize_stdlib.COMMENT, tokenize_stdlib.INDENT,
                           tokenize_stdlib.DEDENT, tokenize_stdlib.ENDMARKER}


@dataclass
class Bloc:
    """Un bloc d'instructions : le nœud qui le porte, son rôle (`corps`, `sinon`, `finalement`), ses éléments.

    Exemple : le corps d'`est_date` → Bloc(proprietaire=<est_date>, role="corps", elements=[<docstring>, <return>], entete=162 (la ligne
    du `:`), retrait="    ", instruction=<est_date>, parent=<bloc du fichier>).
    """

    proprietaire: int
    role: str
    elements: list[int]
    entete: int = 0                     # la ligne de l'en-tête (le `:`) ; 0 pour le fichier
    jeton_entete: int | None = None     # l'octet du `:`
    debut_region: int = 1               # les lignes où un commentaire ou une ligne vide peut appartenir à ce bloc
    fin_region: int = 0
    retrait: str = ""                   # les blancs de tête de la ligne de la première instruction
    instruction: int | None = None      # l'instruction qui porte ce bloc (lui-même pour une fonction ; l'essai pour un gestionnaire)
    parent: "Bloc | None" = None
    neufs: list = field(default_factory=list)   # (position, id) des nœuds de mise en forme rangés dans ce bloc


class RangementDesBlocs:
    """Les commentaires et les lignes vides d'un fichier, rangés comme éléments de leur bloc (PLAN-AGENT §11.7).

    À quoi ça sert : un nœud écrit par les seules règles (un nœud neuf en monde B) doit pouvoir redonner ses commentaires et ses lignes
    vides ; ils deviennent donc des nœuds du bloc, à leur rang parmi les instructions, avec un gabarit chacun (`schema.py`). Trois sortes :
    - `commentaire` : une ligne qui ne porte qu'un commentaire ; `colonne` (ou `retrait`) s'il n'est pas à l'indentation du bloc ;
    - `commentaire_de_fin` : un commentaire en fin de ligne logique ; l'élément qui suit l'instruction simple de cette ligne, ou le premier
      élément du bloc dont c'est l'en-tête (`if x:  # un`) ; `espaces` (ou `retrait`) si l'écart avant `#` n'est pas de deux espaces ;
    - `ligne_vide` : une suite de lignes vides (`lignes`, et `texte` si elles portent des blancs) ; son étendue est son texte.

    À quel bloc appartient une ligne : au plus profond bloc dont la région la contient, sans être dans une de ses instructions ; si elle
    suit la dernière instruction de ce bloc (un commentaire après la dernière ligne d'une fonction), elle peut aussi appartenir aux blocs
    qui l'englobent, jusqu'au premier où une instruction la suit (ou qui est dans l'instruction qui porte le bloc : avant un `else`) ;
    parmi ceux-là, un commentaire va au plus profond dont l'indentation ne dépasse pas sa colonne, une ligne vide va avec le commentaire
    qui la suit (sinon au bloc le plus extérieur) ; dans une même suite de lignes, on ne revient jamais vers l'intérieur.
    Le style (`schema.lignes_avant_definition`) dit les lignes vides qu'une définition met devant elle : la `ligne_vide` qui en a autant
    n'est pas rangée, et `ligne_vide{lignes: 0}` dit qu'il n'y en a aucune là où le style en mettrait.

    Exemple : `def f():\n    x = 1\n    # fin\n\n\ndef g(): …` → le corps de f : [x = 1, commentaire « # fin »] (f s'étend jusqu'au
    commentaire) ; le fichier : [f, ligne_vide{lignes: 2}, g] en style `unparse`, [f, g] en style `pep8`.
    """

    def __init__(self, analyse: AnalyseFichier):
        self.analyse = analyse
        self.projet = analyse.projet
        self.noeuds = analyse.projet.noeuds
        self.source = analyse.source
        self.debuts = analyse.debuts_lignes
        self.nombre_de_lignes = len(self.debuts) - (1 if self.source.endswith(b"\n") else 0)
        self.jetons = analyse.jetons.liste

    def ligne(self, octet: int) -> int:
        return bisect.bisect_right(self.debuts, octet)

    def texte_ligne(self, numero: int) -> bytes:
        fin = self.debuts[numero] if numero < len(self.debuts) else len(self.source)
        return self.source[self.debuts[numero - 1]:fin].rstrip(b"\n")

    # --- les blocs ---

    def lire_les_blocs(self) -> None:
        noeuds = self.noeuds
        identifiants = range(self.analyse.id, self.projet.prochain)
        self.parent_de: dict[int, int] = {}
        for i in identifiants:
            for _, c in noeuds[i].parties:
                self.parent_de[c] = i
        self.blocs: list[Bloc] = []
        self.bloc_de: dict[int, Bloc] = {}          # instruction → le bloc où elle est un élément
        for i in identifiants:
            par_role: dict[str, list[tuple[int, int]]] = {}
            for role, c in noeuds[i].parties:
                base, _, rang = role.partition("#")
                if base in ROLES_DE_BLOC and rang:
                    par_role.setdefault(base, []).append((int(rang), c))
            if i == self.analyse.id and "corps" not in par_role:
                par_role["corps"] = []              # un fichier sans instruction (que des commentaires) : son bloc est vide
            for base, liste in par_role.items():
                elements = [c for _, c in sorted(liste)]
                if base == "sinon" and noeuds[i].type == "si" and len(elements) == 1 and noeuds[elements[0]].type == "si" \
                        and self.source[noeuds[elements[0]].debut:noeuds[elements[0]].debut + 4] == b"elif":
                    continue                        # un `elif` : ses lignes d'avant appartiennent au bloc qui le précède
                bloc = Bloc(i, base, elements)
                self.blocs.append(bloc)
                for e in elements:
                    self.bloc_de[e] = bloc
        debuts_jetons = [j[2] for j in self.jetons]
        for bloc in self.blocs:
            if not bloc.elements:
                continue
            premier = noeuds[bloc.elements[0]]
            debut_ligne = self.debuts[self.ligne(premier.debut) - 1]
            bloc.retrait = self.source[debut_ligne:premier.debut].decode("utf-8")
            if bloc.proprietaire == self.analyse.id:
                continue
            k = bisect.bisect_left(debuts_jetons, premier.debut) - 1
            while k >= 0 and self.jetons[k][0] in JETONS_DE_MISE_EN_FORME:
                k -= 1
            bloc.jeton_entete = self.jetons[k][2]
            bloc.entete = self.ligne(bloc.jeton_entete)
            bloc.debut_region = bloc.entete + 1
        self.sous_blocs: dict[int | None, list[Bloc]] = {}
        for bloc in self.blocs:
            instruction = bloc.proprietaire if bloc.proprietaire != self.analyse.id else None
            while instruction is not None and instruction not in self.bloc_de:
                instruction = self.parent_de.get(instruction)
            bloc.instruction = instruction
            bloc.parent = self.bloc_de.get(instruction) if instruction is not None else None
            self.sous_blocs.setdefault(instruction, []).append(bloc)
        significatifs = [j[2] for j in self.jetons if j[0] not in JETONS_DE_MISE_EN_FORME]
        for instruction, blocs in self.sous_blocs.items():
            blocs.sort(key=lambda b: noeuds[b.elements[0]].debut if b.elements else 0)
            for k, bloc in enumerate(blocs):
                if instruction is None:
                    bloc.fin_region = self.nombre_de_lignes
                elif k + 1 < len(blocs):
                    bloc.fin_region = blocs[k + 1].entete - 1
                else:
                    j = bisect.bisect_left(significatifs, noeuds[instruction].fin)
                    bloc.fin_region = (self.ligne(significatifs[j]) - 1) if j < len(significatifs) else self.nombre_de_lignes
        self.bloc_du_fichier = next((b for b in self.sous_blocs.get(None, [])), None)

    def derniere_ligne(self, instruction: int) -> int:
        n = self.noeuds[instruction]
        return self.ligne(max(n.debut, n.fin - 1))

    def fin_etendue(self, instruction: int) -> int:
        """La dernière ligne d'une instruction, les régions de ses blocs comprises (un commentaire après sa dernière ligne)."""
        fin = self.derniere_ligne(instruction)
        for bloc in self.sous_blocs.get(instruction, []):
            fin = max(fin, bloc.fin_region)
        return fin

    def chaine(self, ligne: int) -> list[Bloc] | None:
        """Les blocs candidats d'une ligne de commentaire ou vide, du plus profond au plus extérieur ; None : la ligne est dans une
        instruction (une expression sur plusieurs lignes, entre deux décorateurs) et n'appartient à aucun bloc."""
        bloc = self.bloc_du_fichier
        if bloc is None:
            return None
        while True:
            dedans = None
            for e in bloc.elements:
                if self.ligne(self.noeuds[e].debut) <= ligne <= self.fin_etendue(e):
                    dedans = e
                    break
            if dedans is None:
                break
            suivant = next((b for b in self.sous_blocs.get(dedans, []) if b.debut_region <= ligne <= b.fin_region), None)
            if suivant is None:
                return None
            bloc = suivant
        chaine = [bloc]
        while bloc.elements:
            dernier = bloc.elements[-1]
            if ligne <= self.derniere_ligne(dernier) or ligne < self.ligne(self.noeuds[bloc.elements[0]].debut):
                break                               # une instruction du bloc suit la ligne
            if bloc.instruction is None or ligne <= self.derniere_ligne(bloc.instruction) or bloc.parent is None:
                break                               # la ligne est dans l'instruction qui porte le bloc (avant un `else`)
            bloc = bloc.parent
            chaine.append(bloc)
        return chaine

    # --- le rangement ---

    def ranger(self) -> set[int]:
        """Range les commentaires et les lignes vides dans leurs blocs ; rend l'octet de début de chaque commentaire rangé."""
        self.lire_les_blocs()
        ranges: set[int] = set()
        commentaires = {j[2]: j for j in self.jetons if j[0] == tokenize_stdlib.COMMENT}
        debut_de_ligne_commentee = {}
        for debut, j in commentaires.items():
            ligne = self.ligne(debut)
            if not self.source[self.debuts[ligne - 1]:debut].strip():
                debut_de_ligne_commentee[ligne] = j
        # les lignes seules : vides ou commentaires, par suites de lignes consécutives
        lignes = [n for n in range(1, self.nombre_de_lignes + 1)
                  if n in debut_de_ligne_commentee or not self.texte_ligne(n).strip()]
        suites: list[list[int]] = []
        for n in lignes:
            if suites and suites[-1][-1] == n - 1:
                suites[-1].append(n)
            else:
                suites.append([n])
        for suite in suites:
            chaine = self.chaine(suite[0])
            if chaine is None:
                continue
            limite, en_attente, choix = 0, [], []
            for n in suite:
                if n not in debut_de_ligne_commentee:
                    en_attente.append(n)
                    continue
                jeton = debut_de_ligne_commentee[n]
                colonne = len(self.source[self.debuts[n - 1]:jeton[2]].decode("utf-8"))
                k = next((i for i in range(limite, len(chaine)) if len(chaine[i].retrait) <= colonne), len(chaine) - 1)
                choix += [(m, k) for m in en_attente] + [(n, k)]
                en_attente, limite = [], k
            choix += [(m, len(chaine) - 1) for m in en_attente]
            vides: list[int] = []
            for position, (n, k) in enumerate(choix):
                if n in debut_de_ligne_commentee:
                    jeton = debut_de_ligne_commentee[n]
                    self.ajouter_commentaire(chaine[k], jeton)
                    ranges.add(jeton[2])
                    continue
                vides.append(n)
                fin_de_suite = position + 1 == len(choix) or choix[position + 1][0] in debut_de_ligne_commentee \
                    or choix[position + 1][1] != k
                if fin_de_suite:
                    self.ajouter_lignes_vides(chaine[k], vides)
                    vides = []
        # les commentaires de fin de ligne logique
        fins_simples: dict[int, int] = {}
        for bloc in self.blocs:
            for e in bloc.elements:
                if e not in self.sous_blocs:
                    fins_simples[self.noeuds[e].fin] = e
        entetes = {bloc.jeton_entete: bloc for bloc in self.blocs if bloc.jeton_entete is not None}
        for k, jeton in enumerate(self.jetons):
            if jeton[0] != tokenize_stdlib.COMMENT or self.ligne(jeton[2]) in debut_de_ligne_commentee:
                continue
            if k + 1 >= len(self.jetons) or self.jetons[k + 1][0] != tokenize_stdlib.NEWLINE or k == 0:
                continue
            avant = self.jetons[k - 1]
            if avant[3] in fins_simples:
                instruction = fins_simples[avant[3]]
                bloc, position = self.bloc_de[instruction], avant[3]
            elif avant[1] == ":" and avant[2] in entetes:
                bloc, position = entetes[avant[2]], avant[3]
            else:
                continue
            ecart = self.source[avant[3]:jeton[2]].decode("utf-8")
            attributs = {"texte": jeton[1]}
            if ecart.strip(" "):
                attributs["retrait"] = ecart
            elif len(ecart) != 2:
                attributs["espaces"] = len(ecart)
            identifiant = self.creer(bloc, "commentaire_de_fin", attributs, jeton[2], jeton[3])
            bloc.neufs.append((position, 0, identifiant))
            ranges.add(jeton[2])
        self.ecrire_les_blocs()
        return ranges

    def creer(self, bloc: Bloc, type_: str, attributs: dict, debut: int, fin: int) -> int:
        proprietaire = self.noeuds[bloc.proprietaire]
        calque = bloc.proprietaire if proprietaire.est_calque else proprietaire.calque
        return self.analyse.creer(type_, calque, attributs, [], debut, fin)

    def ajouter_commentaire(self, bloc: Bloc, jeton: tuple) -> None:
        n = self.ligne(jeton[2])
        retrait = self.source[self.debuts[n - 1]:jeton[2]].decode("utf-8")
        attributs = {"texte": jeton[1]}
        if retrait != bloc.retrait:
            if retrait.strip(" "):
                attributs["retrait"] = retrait      # une tabulation
            else:
                attributs["colonne"] = len(retrait)
        identifiant = self.creer(bloc, "commentaire", attributs, jeton[2], jeton[3])
        bloc.neufs.append((jeton[2], 1, identifiant))

    def ajouter_lignes_vides(self, bloc: Bloc, lignes: list[int]) -> None:
        """Une suite de lignes vides consécutives : `ligne_vide{lignes: n}` ; son étendue est son texte : du saut de ligne qui termine la
        ligne d'avant à celui qui termine la dernière ligne vide (exclu : il est le saut que la règle de l'élément suivant écrit), un
        `\\n` et les blancs de chaque ligne (takalaya D107 : un nœud fait de blancs garde son texte et son étendue)."""
        premiere, derniere = lignes[0], lignes[-1]
        debut = self.debuts[premiere - 1] - 1
        point = self.debuts[derniere] - 1 if derniere < len(self.debuts) else len(self.source)
        if premiere == 1:           # au début du fichier : aucune ligne avant ; le premier saut est celui que le rendu seul retire (D107)
            texte = "\n" + self.source[:point].decode("utf-8")
        else:
            texte = self.source[debut:point].decode("utf-8")
        attributs = {"lignes": len(lignes)}
        if texte != "\n" * len(lignes):
            attributs["texte"] = texte
        identifiant = self.creer(bloc, "ligne_vide", attributs, max(debut, 0), point)
        bloc.neufs.append((max(debut, 0), 0, identifiant))

    def ecrire_les_blocs(self) -> None:
        """Chaque bloc : ses éléments (instructions et nœuds de mise en forme) dans l'ordre du texte, la règle du style appliquée devant
        chaque définition, puis les parties du nœud qui le porte renumérotées ; le nœud (et ses ancêtres) s'étend jusqu'à son dernier
        élément."""
        noeuds = self.noeuds
        defaut = self.analyse.schema.lignes_avant_definition
        for bloc in self.blocs:
            liste = sorted([(noeuds[e].debut, 1, e) for e in bloc.elements] + bloc.neufs)
            elements = [e for _, _, e in liste]
            voulu = defaut["module"] if bloc.proprietaire == self.analyse.id else defaut["bloc"]
            sortie: list[int] = []
            for e in elements:
                if noeuds[e].type in ("fonction", "classe") and noeuds[e].est_calque and voulu:
                    precedent = sortie[-1] if sortie else None
                    if precedent is not None and noeuds[precedent].type == "ligne_vide":
                        avant = sortie[-2] if len(sortie) >= 2 else None
                        vide = noeuds[precedent].attributs
                        if avant is not None and noeuds[avant].type != "commentaire" and vide["lignes"] == voulu and "texte" not in vide:
                            del noeuds[sortie.pop()]    # les lignes vides du style : la règle les écrit ; le nœud n'existe pas
                    elif precedent is not None and noeuds[precedent].type != "commentaire":
                        point = self.debuts[self.ligne(noeuds[e].debut) - 1] - 1
                        sortie.append(self.creer(bloc, "ligne_vide", {"lignes": 0}, point, point))
                sortie.append(e)
            if sortie == bloc.elements:
                continue
            proprietaire = noeuds[bloc.proprietaire]
            autres = [(r, c) for r, c in proprietaire.parties if r.partition("#")[0] != bloc.role]
            place = next((i for i, (r, _) in enumerate(proprietaire.parties) if r.partition("#")[0] == bloc.role),
                         len(proprietaire.parties))
            avant = [(r, c) for r, c in proprietaire.parties[:place] if r.partition("#")[0] != bloc.role]
            proprietaire.parties = avant + [(f"{bloc.role}#{k}", e) for k, e in enumerate(sortie, 1)] + autres[len(avant):]
            for k in range(1, len(sortie) + 1):
                self.projet.compter_rang(f"{bloc.role}#{k}")
            fin = max(noeuds[e].fin for e in sortie)
            courant: int | None = bloc.proprietaire
            while courant is not None and noeuds[courant].fin is not None and noeuds[courant].fin < fin:
                noeuds[courant].fin = fin
                courant = self.parent_de.get(courant)


class Projet:
    """Un dépôt analysé : tous ses nœuds, ses calques, ses fichiers, et la résolution entre fichiers.

    Exemple : `Projet("cortex-poc").analyser()` puis `.ecrire(SORTIE / "cortex-poc")`.
    """

    def __init__(self, nom: str, config: dict | None = None, schema: Schema | None = None, style: str | None = None):
        self.nom = nom
        self.style = style or STYLE_PAR_DEFAUT          # le style d'écriture (schema.STYLES) : les gabarits et les lignes vides d'avant un def
        self.config = config or PROJETS[nom]
        self.racine: Path = self.config["racine"]
        self.schema = schema or schema_du_style(self.style)
        self.noeuds: dict[int, Noeud] = {}
        self.prochain = 1
        self.rangs: Counter = Counter()
        self.fichiers: dict[str, AnalyseFichier] = {}
        self.echecs: dict[str, str] = {}
        self.dossiers: dict[str, int] = {}
        self.modules: dict[str, int] = {}            # nom pointé → calque fichier ou dossier
        self.module_de: dict[int, str] = {}
        self.natifs: dict[str, int] = {}
        self.externes: dict[str, int] = {}
        self.valeur_import: dict[int, tuple] = {}
        self.denotations: list[tuple[str, int, int]] = []
        self.implicites: dict[tuple[int, str], int] = {}
        self.compteurs: Counter = Counter()
        self.liaisons_de_variable: dict[int, tuple[list, Portee]] = {}
        self.parent_de: dict[int, tuple[str, int]] | None = None
        self.projet = self.creer_calque("projet", None, nom, None, None, None)
        self.calque_natifs = self.creer_calque("natifs", self.projet, "python:natifs", None, None, None)
        self.calque_externes = self.creer_calque("externes", self.projet, "externes", None, None, None)

    # --- la création des nœuds ---

    def creer(self, type_: str, calque: int | None, attributs: dict, parties: list, debut, fin, fichier) -> int:
        identifiant = self.prochain
        self.prochain += 1
        self.noeuds[identifiant] = Noeud(identifiant, type_, calque, attributs, list(parties), debut, fin, False, fichier)
        for role, _ in parties:
            self.compter_rang(role)
        return identifiant

    def creer_calque(self, type_: str, parent: int | None, nom: str, debut, fin, fichier) -> int:
        identifiant = self.creer(type_, parent, {"nom": nom}, [], debut, fin, fichier)
        self.noeuds[identifiant].est_calque = True
        return identifiant

    def ajouter_partie(self, noeud: int, role: str, partie: int) -> None:
        self.noeuds[noeud].parties.append((role, partie))
        self.compter_rang(role)

    def compter_rang(self, role: str) -> None:
        if "#" in role:
            base, rang = role.rsplit("#", 1)
            self.rangs[base] = max(self.rangs[base], int(rang))

    def renvoyer(self, de: int, role: str, vers: int) -> None:
        self.noeuds[de].renvois.append((role, vers))

    # --- les fichiers ---

    def lister(self) -> list[Path]:
        """Les fichiers .py du dossier analysé, triés, hors exclusions."""
        dossier = self.racine / self.config["dossier"]
        exclus = [self.racine / e for e in self.config["exclus"]]
        return sorted(p for p in dossier.rglob("*.py")
                      if not any(p.is_relative_to(e) for e in exclus) and "__pycache__" not in p.parts)

    def dossier(self, chemin: str) -> int:
        """Le calque dossier d'un chemin relatif (créé avec ses parents)."""
        if chemin in self.dossiers:
            return self.dossiers[chemin]
        parent = self.projet if "/" not in chemin else self.dossier(chemin.rsplit("/", 1)[0])
        identifiant = self.creer_calque("dossier", parent, chemin.rsplit("/", 1)[-1], None, None, None)
        self.noeuds[identifiant].attributs["chemin"] = chemin
        self.ajouter_partie(parent, f"membre#{sum(1 for r, _ in self.noeuds[parent].parties if r.startswith('membre#')) + 1}",
                            identifiant)
        self.dossiers[chemin] = identifiant
        return identifiant

    def analyser(self, fichiers: list[Path] | None = None, sources: dict[str, bytes] | None = None) -> "Projet":
        """Lit chaque fichier, puis résout tout. `sources` (chemin relatif → octets) remplace la lecture du disque (tests, historique)."""
        sys.setrecursionlimit(max(sys.getrecursionlimit(), 20000))
        if sources is None:
            sources = {str(p.relative_to(self.racine)): p.read_bytes() for p in (fichiers or self.lister())}
        for chemin in sorted(sources):
            parent = self.dossier(chemin.rsplit("/", 1)[0]) if "/" in chemin else self.projet
            try:
                analyse = AnalyseFichier(self, chemin, sources[chemin], parent)
            except (SyntaxError, NotImplementedError, ValueError, UnicodeDecodeError, tokenize_stdlib.TokenError) as erreur:
                self.echecs[chemin] = f"{type(erreur).__name__}: {erreur}"
                continue
            self.fichiers[chemin] = analyse
            rang = sum(1 for r, _ in self.noeuds[parent].parties if r.startswith("membre#")) + 1
            self.ajouter_partie(parent, f"membre#{rang}", analyse.id)
        self.indexer_les_modules()
        self.creer_les_symboles()
        self.resoudre_les_imports()
        self.resoudre_les_occurrences()
        self.resoudre_les_classes()
        self.resoudre_les_attributs_et_appels()
        return self

    # --- les modules ---

    def indexer_les_modules(self) -> None:
        """Le nom pointé de chaque fichier et de chaque dossier, relatif à la racine des modules (`poc/ingestion/dates.py` →
        « ingestion.dates » ; `poc/ingestion/__init__.py` et le dossier → « ingestion »)."""
        racine = self.config["modules"]
        for chemin, analyse in self.fichiers.items():
            if not (chemin == racine or chemin.startswith(racine + "/")):
                continue
            relatif = chemin[len(racine) + 1:][:-3].split("/")
            if relatif[-1] == "__init__":
                relatif = relatif[:-1]
            if relatif:
                self.modules[".".join(relatif)] = analyse.id
                self.module_de[analyse.id] = ".".join(relatif)
        for chemin, identifiant in self.dossiers.items():
            if chemin.startswith(racine + "/"):
                pointe = chemin[len(racine) + 1:].replace("/", ".")
                self.module_de[identifiant] = pointe
                self.modules.setdefault(pointe, identifiant)
        # un paquet avec __init__.py : le nom pointé désigne le fichier __init__ ; le dossier reste joignable par `dossier_de_paquet`
        self.dossier_de_paquet = {}
        for chemin, identifiant in self.dossiers.items():
            if chemin.startswith(racine + "/"):
                self.dossier_de_paquet[chemin[len(racine) + 1:].replace("/", ".")] = identifiant

    def module(self, pointe: str, depuis: AnalyseFichier | None = None) -> tuple:
        """Ce que désigne un module importé : (« interne », calque) ou (« externe », nœud module_externe).

        Exemple : « ingestion.dates » → (« interne », <fichier dates.py>) ; « re » → (« externe », <module_externe re>).
        Ordre : la racine des modules, puis le dossier du fichier qui importe (un script lancé directement a son dossier dans sys.path).
        """
        if pointe in self.modules:
            return ("interne", self.modules[pointe])
        if depuis is not None and "/" in depuis.chemin:
            dossier = depuis.chemin.rsplit("/", 1)[0]
            racine = self.config["modules"]
            if dossier.startswith(racine + "/"):
                voisin = dossier[len(racine) + 1:].replace("/", ".") + "." + pointe
                if voisin in self.modules:
                    return ("interne", self.modules[voisin])
        return ("externe", self.externe(pointe, module=True))

    def externe(self, pointe: str, module: bool) -> int:
        """Le nœud d'un module externe (`re`, `torch.nn`) ou d'un nom d'un module externe (`re.compile`)."""
        if pointe not in self.externes:
            identifiant = self.creer("module_externe" if module else "membre_externe", self.calque_externes,
                                     {"nom": pointe, "catégorie": categorie_de_module(pointe.split(".")[0], self)}, [], None, None, None)
            self.externes[pointe] = identifiant
            self.denotations.append((pointe, identifiant, self.calque_externes))
        return self.externes[pointe]

    def natif(self, nom: str) -> int:
        if nom not in self.natifs:
            self.natifs[nom] = self.creer("natif", self.calque_natifs, {"nom": nom}, [], None, None, None)
            self.denotations.append((nom, self.natifs[nom], self.calque_natifs))
        return self.natifs[nom]

    # --- les symboles ---

    def creer_les_symboles(self) -> None:
        """Un symbole par nom lié dans chaque portée : le paramètre, la fonction ou la classe (si c'est sa seule liaison), le nom importé
        (idem), sinon un nœud `variable` ; puis sa dénotation dans le calque de la portée (F2)."""
        for analyse in self.fichiers.values():
            deplacer_les_globales(analyse.portees)
        for analyse in self.fichiers.values():
            for portee in analyse.portees:
                for nom, liaisons in portee.liaisons.items():
                    sortes = [l.sorte for l in liaisons]
                    if "paramètre" in sortes:
                        symbole = next(l.noeud for l in liaisons if l.sorte == "paramètre")
                    elif len(liaisons) == 1 and sortes[0] in ("définition", "import"):
                        symbole = liaisons[0].noeud
                    else:
                        symbole = self.creer("variable", portee.calque, {"nom": nom}, [], None, None, analyse.id)
                        self.liaisons_de_variable[symbole] = (liaisons, portee)
                    portee.symboles[nom] = symbole
                    self.denotations.append((nom, symbole, portee.calque))
        for analyse in self.fichiers.values():
            for portee in analyse.portees:
                for nom in sorted(portee.globales):
                    r = resoudre_dans_le_fichier(nom, portee.fichier(), self.schema)
                    if r.sorte == "symbole":
                        self.denotations.append((nom, r.noeud, portee.calque))
                for nom in sorted(portee.nonlocales):
                    r = resoudre_nonlocal(nom, portee, self.schema)
                    if r.sorte == "symbole":
                        self.denotations.append((nom, r.noeud, portee.calque))

    # --- les imports ---

    def absolu(self, info: InfoImport, analyse: AnalyseFichier) -> str:
        """Le nom pointé absolu du module d'un import (les imports relatifs résolus).

        Exemple : `from .tokenize import Reglages` dans cortex/graph.py → « cortex.tokenize ».
        """
        if info.niveau == 0:
            return info.module
        paquet = self.module_de.get(analyse.id, "")
        if not analyse.chemin.endswith("__init__.py"):
            paquet = paquet.rsplit(".", 1)[0] if "." in paquet else ""
        hors_de_la_racine = False
        for _ in range(info.niveau - 1):
            hors_de_la_racine |= "." not in paquet
            paquet = paquet.rsplit(".", 1)[0] if "." in paquet else ""
        absolu = ".".join(x for x in (paquet, info.module) if x)
        if hors_de_la_racine or not absolu:
            return "." * info.niveau + (info.module or "")    # au-delà de la racine des modules : le nom relatif, introuvable
        return absolu

    def membre(self, cible: tuple, nom: str, analyse: AnalyseFichier | None = None) -> tuple:
        """Le nom `nom` pris dans un module (`from M import nom`, `M.nom`).

        Exemple : (« interne », <dates.py>), « est_date » → (« symbole », <fonction est_date>) ; un paquet → son __init__ puis ses
        sous-modules ; (« externe », <re>), « compile » → (« externe », <membre_externe re.compile>).
        """
        sorte, identifiant = cible
        if sorte == "externe":
            module = self.noeuds[identifiant].attributs["nom"]
            return ("externe", self.externe(module + ("" if module.endswith(".") else ".") + nom, module=False))
        if sorte != "interne":
            return ("non_resolu", "module inconnu")
        noeud = self.noeuds[identifiant]
        pointe = self.module_de.get(identifiant, "")
        if noeud.type == "fichier":
            portee = self.fichiers[noeud.attributs["chemin"]].portee
            if nom in portee.symboles:
                return ("symbole", portee.symboles[nom])
        if pointe and pointe + "." + nom in self.modules:
            return ("interne", self.modules[pointe + "." + nom])
        return ("non_resolu", f"{nom} absent de {pointe or noeud.attributs['nom']}")

    def resoudre_les_imports(self) -> None:
        """Chaque `nom_importé` → ce qu'il importe (`importe→`) ; la valeur du nom lié est gardée pour la résolution des appels."""
        for analyse in self.fichiers.values():
            for info in analyse.imports:
                attributs = self.noeuds[info.noeud].attributs
                if info.sorte == "import":
                    cible = self.module(info.module, analyse)
                    attributs["module_résolu"] = info.module
                    if info.alias:
                        valeur = cible
                    else:
                        valeur = self.module(info.module.split(".")[0], analyse)
                else:
                    pointe = self.absolu(info, analyse)
                    attributs["module_résolu"] = pointe
                    module = self.module(pointe, analyse)
                    if info.nom == "*":
                        self.renvoyer(info.noeud, "importe", module[1])
                        if module[0] == "interne":
                            self.renvoyer(info.portee.calque, "importe", module[1])
                        continue
                    cible = valeur = self.membre(module, info.nom, analyse)
                self.valeur_import[info.noeud] = valeur
                if cible[0] in ("interne", "symbole", "externe"):
                    self.renvoyer(info.noeud, "importe", cible[1])
                    self.compteurs[f"import:{'externe' if cible[0] == 'externe' else 'interne'}"] += 1
                else:
                    attributs["résolution"] = "non_résolu"
                    self.compteurs["import:non_résolu"] += 1

    def etoiles(self, fichier: Portee, nom: str) -> Resolu | None:
        """Un nom cherché dans les fichiers importés par `from m import *`."""
        for alias in fichier.imports_etoile:
            for role, cible in self.noeuds[alias].renvois:
                if role == "importe" and self.noeuds[cible].type == "fichier":
                    portee = self.fichiers[self.noeuds[cible].attributs["chemin"]].portee
                    if nom in portee.symboles:
                        return Resolu("symbole", portee.symboles[nom], portee, nom)
        return None

    # --- les occurrences ---

    def resoudre_les_occurrences(self) -> None:
        """Chaque occurrence `nom` → `référence→` son symbole (ou un natif, ou un nom implicite) ; sinon marquée non résolue."""
        for analyse in self.fichiers.values():
            for identifiant, nom, portee in analyse.occurrences:
                r = resoudre(nom, portee, self.schema, self.etoiles)
                self.compteurs[f"nom:{r.sorte}"] += 1
                if r.sorte == "symbole":
                    self.renvoyer(identifiant, "référence", r.noeud)
                elif r.sorte == "natif":
                    self.renvoyer(identifiant, "référence", self.natif(nom))
                elif r.sorte == "implicite":
                    self.renvoyer(identifiant, "référence", self.implicite(r.portee, nom, analyse))
                else:
                    self.noeuds[identifiant].attributs["résolution"] = "non_résolu"

    def implicite(self, portee: Portee, nom: str, analyse: AnalyseFichier) -> int:
        """Le symbole d'un nom implicite (`__name__` d'un fichier ; `__class__` d'une classe = la classe elle-même)."""
        if nom == "__class__":
            return portee.calque
        cle = (portee.calque, nom)
        if cle not in self.implicites:
            self.implicites[cle] = self.creer("variable", portee.calque, {"nom": nom, "implicite": True}, [], None, None, analyse.id)
            self.denotations.append((nom, self.implicites[cle], portee.calque))
        return self.implicites[cle]

    # --- les valeurs : ce qu'une expression désigne statiquement ---

    def valeur_du_symbole(self, symbole: int, profondeur: int = 0) -> tuple:
        """Ce que désigne un symbole : (« fonction », id), (« classe », id), (« module », fichier), (« paquet », dossier), (« externe »,
        id), (« natif », id), (« instance », classe) pour `self`, ou (« inconnu », raison).

        Exemple : le nom importé `est_date` dans vers_takalaya.py → (« fonction », <est_date de dates.py>).
        """
        if profondeur > 20:
            return ("inconnu", "chaîne d'imports trop longue")
        noeud = self.noeuds[symbole]
        if noeud.type in ("fonction", "classe"):
            return (noeud.type, symbole)
        if noeud.type == "fichier":
            return ("module", symbole)
        if noeud.type == "dossier":
            return ("paquet", symbole)
        if noeud.type in ("module_externe", "membre_externe"):
            return ("externe", symbole)
        if noeud.type == "natif":
            return ("natif", symbole)
        if noeud.type == "nom_importé":
            valeur = self.valeur_import.get(symbole, ("inconnu", "import non résolu"))
            if valeur[0] == "symbole":
                return self.valeur_du_symbole(valeur[1], profondeur + 1)
            if valeur[0] == "interne":
                return self.valeur_du_symbole(valeur[1], profondeur + 1)
            if valeur[0] == "externe":
                return ("externe", valeur[1])
            return ("inconnu", "import non résolu")
        if noeud.type == "paramètre":
            fonction = noeud.calque
            analyse = self.fichiers[self.noeuds[self.noeuds[fonction].fichier].attributs["chemin"]]
            portee = analyse.portee_de[fonction]
            if (portee.sorte == "fonction" and portee.parent is not None and portee.parent.sorte == "classe"
                    and portee.premier_parametre == noeud.attributs["nom"] and "staticmethod" not in portee.decorateurs):
                return ("classe" if "classmethod" in portee.decorateurs else "instance", portee.parent.calque)
            return ("inconnu", "paramètre")
        if noeud.type == "variable":
            return self.valeur_d_un_alias(symbole, profondeur)
        return ("inconnu", noeud.type)

    def valeur_d_un_alias(self, variable: int, profondeur: int) -> tuple:
        """Une variable liée UNE fois, par `x = <nom ou attribut>` (une seule cible), désigne ce que désigne cette expression.

        Exemple : `nn = torch.nn` dans une fonction, puis `nn.Linear(d, d)` → `torch.nn.Linear` (membre externe) ; `lire = Lecteur.lire`
        → la méthode. Sinon (deux liaisons, valeur calculée) : inconnu.
        """
        liaisons, portee = self.liaisons_de_variable.get(variable, ([], None))
        if len(liaisons) != 1 or liaisons[0].sorte != "affectation":
            return ("inconnu", "variable")
        if self.parent_de is None:
            self.parent_de = {partie: (role, n.id) for n in self.noeuds.values() for role, partie in n.parties}
        role, parent = self.parent_de.get(liaisons[0].noeud, (None, None))
        noeud = self.noeuds.get(parent)
        if noeud is None or noeud.type != "affectation" or role != "cible#1" or \
                sum(1 for r, _ in noeud.parties if r.startswith("cible#")) != 1:
            return ("inconnu", "variable")
        expression = dict(noeud.parties)["valeur"]
        if self.noeuds[expression].type not in ("nom", "attribut"):
            return ("inconnu", "variable")
        valeur = self.valeur(expression, portee, profondeur + 1)
        return valeur if valeur[0] != "inconnu" else ("inconnu", "variable")

    def valeur(self, expression: int, portee: Portee, profondeur: int = 0) -> tuple:
        """Ce que désigne une expression : un nom (par son renvoi `référence`), ou un attribut d'une valeur connue."""
        noeud = self.noeuds[expression]
        if noeud.type == "nom":
            for role, cible in noeud.renvois:
                if role == "référence":
                    return self.valeur_du_symbole(cible, profondeur)
            return ("inconnu", "nom non résolu")
        if noeud.type == "attribut":
            objet = dict(noeud.parties)["objet"]
            return self.membre_de_valeur(self.valeur(objet, portee, profondeur), noeud.attributs["nom"], profondeur + 1)
        if noeud.type in ("fonction", "classe"):
            return (noeud.type, expression)
        return ("inconnu", f"expression {noeud.type}")

    def membre_de_valeur(self, valeur: tuple, nom: str, profondeur: int = 0) -> tuple:
        """L'attribut `nom` d'une valeur connue : le membre d'un module ou d'un paquet, la méthode d'une classe (bases du dépôt comprises),
        le nom d'un module externe. `profondeur` suit la chaîne (`json = json.JSONEncoder` dans un fichier `json.py` boucle sinon)."""
        sorte = valeur[0]
        if sorte == "module" or sorte == "paquet":
            cible = self.membre(("interne", valeur[1]), nom)
            if cible[0] in ("symbole", "interne"):
                return self.valeur_du_symbole(cible[1], profondeur)
            return ("inconnu", "membre absent du module")
        if sorte in ("classe", "instance"):
            symbole = self.chercher_dans_la_classe(valeur[1], nom, set())
            if symbole is None:
                return ("inconnu", "attribut d'instance" if sorte == "instance" else "membre absent de la classe")
            return self.valeur_du_symbole(symbole, profondeur)
        if sorte == "externe":
            return ("externe", self.externe(self.noeuds[valeur[1]].attributs["nom"] + "." + nom, module=False))
        return ("inconnu", "attribut d'une valeur inconnue")

    def chercher_dans_la_classe(self, classe: int, nom: str, vus: set[int]) -> int | None:
        """Le symbole `nom` du corps d'une classe, sinon de ses bases connues (dans l'ordre écrit, en profondeur)."""
        if classe in vus:
            return None
        vus.add(classe)
        analyse = self.fichiers[self.noeuds[self.noeuds[classe].fichier].attributs["chemin"]]
        portee = analyse.portee_de[classe]
        if nom in portee.symboles:
            return portee.symboles[nom]
        for role, base in self.noeuds[classe].renvois:
            if role == "hérite":
                trouve = self.chercher_dans_la_classe(base, nom, vus)
                if trouve is not None:
                    return trouve
        return None

    def resoudre_les_classes(self) -> None:
        """Les bases connues d'une classe : `hérite→` (avant les appels : la recherche d'une méthode suit les bases)."""
        for analyse in self.fichiers.values():
            for classe, bases, portee in analyse.classes:
                for base in bases:
                    valeur = self.valeur(base, portee)
                    if valeur[0] == "classe":
                        self.renvoyer(classe, "hérite", valeur[1])
                    self.compteurs[f"base:{'interne' if valeur[0] == 'classe' else valeur[0]}"] += 1

    def resoudre_les_attributs_et_appels(self) -> None:
        """Chaque attribut d'une valeur connue → `attribut_de→` le membre ; chaque appel → `appelle→` sa cible connue, sinon marqué
        non résolu avec la raison (compté dans le rapport)."""
        for analyse in self.fichiers.values():
            for identifiant, portee in analyse.attributs_a_resoudre:
                valeur = self.valeur(identifiant, portee)
                if valeur[0] in ("fonction", "classe", "module", "paquet", "externe"):
                    self.renvoyer(identifiant, "attribut_de", valeur[1])
            for identifiant, portee in analyse.appels:
                fonction = dict(self.noeuds[identifiant].parties)["fonction"]
                valeur = self.valeur(fonction, portee)
                attributs = self.noeuds[identifiant].attributs
                if valeur[0] in ("fonction", "classe"):
                    self.renvoyer(identifiant, "appelle", valeur[1])
                    attributs["résolution"] = "interne"
                elif valeur[0] in ("natif", "externe"):
                    self.renvoyer(identifiant, "appelle", valeur[1])
                    attributs["résolution"] = valeur[0]
                else:
                    attributs["résolution"] = "non_résolu"
                    attributs["raison"] = valeur[1] if valeur[0] == "inconnu" else valeur[0]
                self.compteurs[f"appel:{attributs['résolution']}"] += 1
                if attributs["résolution"] == "non_résolu":
                    self.compteurs[f"appel non résolu:{attributs['raison']}"] += 1

    # --- l'écriture ---

    def operations_du_fichier(self, analyse: AnalyseFichier, denotations_par_calque: dict[int, list]) -> list[dict]:
        """Les opérations d'un fichier : calques en pré-ordre, nœuds en post-ordre (parties d'abord), puis renvois, dénotations, étendues."""
        noeuds = self.noeuds
        operations: list[dict] = []
        vus: set[int] = set()
        variables_par_calque: dict[int, list[int]] = {}
        for portee in analyse.portees:
            for symbole in portee.symboles.values():
                if noeuds[symbole].type == "variable" and noeuds[symbole].calque == portee.calque:
                    variables_par_calque.setdefault(portee.calque, []).append(symbole)
        for (calque, _), symbole in self.implicites.items():
            if noeuds[symbole].fichier == analyse.id:
                variables_par_calque.setdefault(calque, []).append(symbole)
        ordre: list[int] = []

        def emettre(identifiant: int) -> None:
            if identifiant in vus:
                return
            vus.add(identifiant)
            noeud = noeuds[identifiant]
            if noeud.est_calque:
                operation = {"op": "creer_calque", "id": identifiant, "parent": noeud.calque, "type": noeud.type,
                             "nom": noeud.attributs["nom"]}
                autres = {k: v for k, v in noeud.attributs.items() if k != "nom"}
                if autres:
                    operation["attributs"] = autres
                operations.append(operation)
                ordre.append(identifiant)
                if noeud.type == "fichier":
                    operations.append({"op": "texte_source", "calque": identifiant, "texte": analyse.source.decode("utf-8")})
                for variable in variables_par_calque.get(identifiant, []):
                    vus.add(variable)
                    operations.append({"op": "creer_noeud", "id": variable, "calque": identifiant, "type": "variable",
                                       "attributs": noeuds[variable].attributs})
                for _, partie in noeud.parties:
                    emettre(partie)
                for role, partie in noeud.parties:
                    operations.append({"op": "lier", "de": identifiant, "role": role, "vers": partie})
            else:
                for _, partie in noeud.parties:
                    emettre(partie)
                operation = {"op": "creer_noeud", "id": identifiant, "calque": noeud.calque, "type": noeud.type}
                if noeud.attributs:
                    operation["attributs"] = noeud.attributs
                if noeud.parties:
                    operation["parties"] = [[role, partie] for role, partie in noeud.parties]
                operations.append(operation)
                ordre.append(identifiant)

        emettre(analyse.id)
        lignes = analyse.debuts_lignes
        for identifiant in ordre:
            for role, vers in noeuds[identifiant].renvois:
                operations.append({"op": "lier", "de": identifiant, "role": role, "vers": vers})
        for calque in [i for i in ordre if noeuds[i].est_calque]:
            for etiquette, symbole in denotations_par_calque.get(calque, []):
                operations.append({"op": "denoter", "etiquette": etiquette, "noeud": symbole, "calque": calque})
        for identifiant in ordre:
            noeud = noeuds[identifiant]
            if noeud.debut is not None:
                ligne = bisect.bisect_right(lignes, noeud.debut)
                ligne_fin = bisect.bisect_right(lignes, max(noeud.debut, noeud.fin - 1))
                operations.append({"op": "etendue", "noeud": identifiant, "fichier": analyse.id, "debut": noeud.debut,
                                   "fin": noeud.fin, "ligne": ligne, "ligne_fin": ligne_fin})
        return operations

    def operations_du_projet(self, denotations_par_calque: dict[int, list]) -> list[dict]:
        """Le projet, ses dossiers, les calques des natifs et des externes, avec leurs nœuds et dénotations."""
        operations: list[dict] = []
        for identifiant in sorted(self.noeuds):
            noeud = self.noeuds[identifiant]
            if noeud.type in ("projet", "dossier", "natifs", "externes"):
                operation = {"op": "creer_calque", "id": identifiant, "parent": noeud.calque, "type": noeud.type,
                             "nom": noeud.attributs["nom"]}
                autres = {k: v for k, v in noeud.attributs.items() if k != "nom"}
                if autres:
                    operation["attributs"] = autres
                operations.append(operation)
            elif noeud.type in ("natif", "module_externe", "membre_externe"):
                operations.append({"op": "creer_noeud", "id": identifiant, "calque": noeud.calque, "type": noeud.type,
                                   "attributs": noeud.attributs})
        for identifiant in sorted(self.noeuds):
            noeud = self.noeuds[identifiant]
            if noeud.type in ("projet", "dossier"):
                for role, partie in noeud.parties:
                    operations.append({"op": "lier", "de": identifiant, "role": role, "vers": partie})
        for calque in (self.calque_natifs, self.calque_externes):
            for etiquette, symbole in denotations_par_calque.get(calque, []):
                operations.append({"op": "denoter", "etiquette": etiquette, "noeud": symbole, "calque": calque})
        return operations

    def ecrire(self, dossier: Path) -> dict:
        """Écrit `schema_python.jsonl`, `_projet.jsonl`, `fichiers/<chemin>.jsonl` et `rapport.json` ; rend le rapport."""
        denotations_par_calque: dict[int, list] = {}
        for etiquette, symbole, calque in self.denotations:
            denotations_par_calque.setdefault(calque, []).append((etiquette, symbole))
        ecrire_jsonl(dossier / "schema_python.jsonl", operations_du_schema(dict(self.rangs), self.style))
        ecrire_jsonl(dossier / "_projet.jsonl", self.operations_du_projet(denotations_par_calque))
        total = 0
        for chemin, analyse in self.fichiers.items():
            operations = self.operations_du_fichier(analyse, denotations_par_calque)
            total += len(operations)
            ecrire_jsonl(dossier / "fichiers" / (chemin + ".jsonl"), operations)
        rapport = self.rapport()
        rapport["operations_fichiers"] = total
        (dossier / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
        return rapport

    def operations(self) -> list[dict]:
        """Toutes les opérations, dans l'ordre de chargement, sans écrire de fichier (pour les tests)."""
        denotations_par_calque: dict[int, list] = {}
        for etiquette, symbole, calque in self.denotations:
            denotations_par_calque.setdefault(calque, []).append((etiquette, symbole))
        operations = operations_du_schema(dict(self.rangs), self.style) + self.operations_du_projet(denotations_par_calque)
        for analyse in self.fichiers.values():
            operations += self.operations_du_fichier(analyse, denotations_par_calque)
        return operations

    def rapport(self) -> dict:
        types = Counter(n.type for n in self.noeuds.values())
        return {"projet": self.nom, "fichiers": len(self.fichiers), "echecs": self.echecs, "noeuds": len(self.noeuds),
                "calques": sum(1 for n in self.noeuds.values() if n.est_calque), "types": dict(types.most_common()),
                "compteurs": dict(sorted(self.compteurs.items())),
                "commentaires_dans_un_litteral": sum(a.commentaires_dans_un_litteral for a in self.fichiers.values())}


# L'en-tête d'une f-string : son préfixe (`f`, `rf`, `Fr`…) et son guillemet (le triple d'abord)
FORME_ENTETE_FSTRING = re.compile(r"""([A-Za-z]*)('''|\"\"\"|'|")""")


def morceau_fidele(texte: str, valeur: str, prefixe: str, guillemet: str) -> bool:
    """Le texte source d'un morceau de f-string, remis seul entre ses guillemets, redonne-t-il sa valeur ?

    Exemple : (« v », « v », « f », « " ») → vrai ; (« c" "d », « cd », « f », « " ») → faux (deux chaînes collées).
    """
    try:
        arbre = ast.parse(f"{prefixe}{guillemet}{texte}{guillemet}", mode="eval").body
    except SyntaxError:
        return False
    morceaux = arbre.values if isinstance(arbre, ast.JoinedStr) else [arbre]
    return len(morceaux) == 1 and isinstance(morceaux[0], ast.Constant) and morceaux[0].value == valeur


def texte_de_morceau(valeur: str, guillemet: str, brut: bool) -> str:
    """Le texte d'un morceau de f-string écrit depuis sa valeur : accolades doublées ; hors chaîne brute, barre oblique inverse,
    guillemet, saut de ligne (entre guillemets simples) et caractères non imprimables échappés.

    Exemple : (« a{b} », « " », faux) → « a{{b}} » ; (« dit "oui" », « " », faux) → « dit \\"oui\\" ».
    """
    texte = valeur.replace("{", "{{").replace("}", "}}")
    if brut:
        return texte
    sortie = []
    for caractere in texte:
        if caractere == "\\":
            sortie.append("\\\\")
        elif len(guillemet) == 1 and caractere == guillemet:
            sortie.append("\\" + caractere)
        elif len(guillemet) == 1 and caractere == "\n":
            sortie.append("\\n")
        elif not caractere.isprintable() and caractere not in "\n\t":
            sortie.append(caractere.encode("unicode_escape").decode("ascii"))
        else:
            sortie.append(caractere)
    return "".join(sortie)


def categorie_de_module(premier: str, projet: Projet) -> str:
    """La catégorie d'un module externe : bibliothèque standard, compilé dans le dossier, installé, ou introuvable.

    Exemple : « re » → « bibliothèque standard » ; « distutils » (retiré en 3.12) → « bibliothèque standard » ; « torch » →
    « installé » ; « takalaya » (le .so du dossier des tests) → « compilé dans le dossier » s'il y a un .so de ce nom à la racine des
    modules du projet ; « utils » → « introuvable », même lancé depuis un dossier qui contient un paquet `utils/`.

    Ce qu'elle fait : elle ne lit que la liste figée `modules_connus.json` (`MODULES_CONNUS`) et la racine des modules déclarée du
    projet — jamais `sys.path`, le dossier courant ni `importlib.util.find_spec` (dont la réponse dépendait du dossier d'où l'analyse
    tourne et, pour `distutils`, de ce que le processus avait déjà importé) : l'analyse est la même partout, octet pour octet.
    """
    connus = modules_connus()
    if premier in connus["bibliothèque standard"]:
        return "bibliothèque standard"
    racine = projet.racine / projet.config["modules"]
    if list(racine.glob(premier + ".*.so")) or (racine / (premier + ".so")).exists():
        return "compilé dans le dossier"
    return "installé" if premier in connus["installés"] else "introuvable"


MODULES_CONNUS = Path(__file__).resolve().parent / "modules_connus.json"

# Les modules que la bibliothèque standard de Python 3 a contenus puis retirés (PEP 632 : distutils en 3.12 ; PEP 594 : les « piles
# mortes » en 3.13 ; imp, asynchat, asyncore, smtpd en 3.12). Le code de CommitPackFT (2012 à 2020) les importe comme la bibliothèque
# standard de son temps ; `sys.stdlib_module_names` de 3.13 ne les a plus.
RETIRES_DE_LA_BIBLIOTHEQUE = ["aifc", "asynchat", "asyncore", "audioop", "cgi", "cgitb", "chunk", "crypt", "distutils", "imghdr", "imp",
                              "lib2to3", "mailcap", "msilib", "nis", "nntplib", "ossaudiodev", "pipes", "smtpd", "sndhdr", "spwd",
                              "sunau", "telnetlib", "uu", "xdrlib"]

_MODULES_CONNUS: dict[str, frozenset] = {}


def modules_connus() -> dict[str, frozenset]:
    """La liste figée des modules : « bibliothèque standard » et « installés » (`modules_connus.json`, écrit par `figer_modules_connus`).

    Exemple : `"re" in modules_connus()["bibliothèque standard"]` vrai ; `"numpy" in modules_connus()["installés"]` vrai.
    Lue une fois par processus ; rien n'y est ajouté pendant une analyse.
    """
    if not _MODULES_CONNUS:
        donnees = json.loads(MODULES_CONNUS.read_text(encoding="utf-8"))
        _MODULES_CONNUS.update({"bibliothèque standard": frozenset(donnees["bibliothèque standard"]),
                                "installés": frozenset(donnees["installés"])})
    return _MODULES_CONNUS


def noms_de_premier_niveau(dossier: Path) -> set[str]:
    """Les noms importables qu'un dossier de `sys.path` donne, lus sur le disque sans rien importer.

    Exemple : `site-packages/` qui contient `numpy/`, `six.py`, `indexed_bzip2.cpython-313-x86_64-linux-gnu.so`, `numpy.libs/`,
    `takalaya.so.avant-v3`, `__pycache__/` → {numpy, six, indexed_bzip2} (`numpy.libs` n'est pas un identifiant, `.so.avant-v3` pas un
    suffixe de module, `__pycache__` n'est pas un paquet).
    Ce qu'elle fait : un sous-dossier dont le nom est un identifiant (paquet, ou portion d'un paquet-espace comme `google/`) ; un fichier
    dont la fin est un suffixe de module de cet interpréteur (`importlib.machinery.all_suffixes()` : `.py`, `.pyc`, `.so`…).
    """
    import importlib.machinery
    suffixes = sorted(importlib.machinery.all_suffixes(), key=len, reverse=True)
    noms = set()
    for entree in dossier.iterdir():
        if entree.is_dir():
            if entree.name.isidentifier() and entree.name != "__pycache__":
                noms.add(entree.name)
            continue
        for suffixe in suffixes:
            if entree.name.endswith(suffixe) and entree.name[:-len(suffixe)].isidentifier():
                noms.add(entree.name[:-len(suffixe)])
                break
    return noms


def figer_modules_connus(sortie: Path = MODULES_CONNUS) -> dict:
    """Écrit la liste figée des modules : la bibliothèque standard de cet interpréteur (`sys.stdlib_module_names`, plus les modules
    retirés de Python 3, `RETIRES_DE_LA_BIBLIOTHEQUE`) et les noms de premier niveau des dossiers `site-packages` du `.venv`.

    À quoi ça sert : `categorie_de_module` ne lit que ce fichier ; on le refait (`python -m code_python.analyseur --figer-modules`)
    quand on veut que l'analyse voie un paquet installé depuis — c'est une décision visible (le fichier est versionné), pas un effet du
    dossier courant. Seuls les dossiers `site-packages` / `dist-packages` comptent, jamais le dossier du code ni le dossier courant.
    """
    import site
    installes: set[str] = set()
    for dossier in site.getsitepackages():
        if Path(dossier).is_dir():
            installes |= noms_de_premier_niveau(Path(dossier))
    bibliotheque = set(sys.stdlib_module_names) | set(RETIRES_DE_LA_BIBLIOTHEQUE)
    donnees = {"python": f"{sys.version_info.major}.{sys.version_info.minor}",
               "source des installés": "les dossiers site-packages du .venv de Cortex (site.getsitepackages)",
               "bibliothèque standard": sorted(bibliotheque), "installés": sorted(installes - bibliotheque)}
    sortie.write_text(json.dumps(donnees, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    _MODULES_CONNUS.clear()
    return donnees


_SCHEMAS: dict[str, Schema] = {}


def schema_du_style(style: str) -> Schema:
    """Le schéma relu d'un style, une fois par processus (0,5 ms par `Projet`, deux par fichier du jeu de modifications) : un `Schema`
    n'est écrit que par `Schema.depuis`, l'analyseur ne fait que le lire."""
    if style not in _SCHEMAS:
        _SCHEMAS[style] = Schema.depuis(operations_du_schema(style=style))
    return _SCHEMAS[style]


def module_installe(premier: str) -> bool:
    """Ce module est-il dans la liste figée des paquets installés (`modules_connus.json`) ? Sans import ni `find_spec`.

    Exemple : `module_installe("numpy")` vrai ; `module_installe("model")` faux, quel que soit le dossier courant.
    """
    return premier in modules_connus()["installés"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--projet", default="tous", choices=[*PROJETS, "tous"])
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    parser.add_argument("--style", default=STYLE_PAR_DEFAUT, help="le style d'écriture (schema.STYLES : unparse, pep8)")
    parser.add_argument("--figer-modules", action="store_true", help="refait modules_connus.json depuis le .venv, puis s'arrête")
    arguments = parser.parse_args()
    if arguments.figer_modules:
        donnees = figer_modules_connus()
        print(f"{MODULES_CONNUS} : {len(donnees['bibliothèque standard'])} de la bibliothèque standard, {len(donnees['installés'])} installés")
        return
    for nom in (PROJETS if arguments.projet == "tous" else [arguments.projet]):
        debut = time.time()
        projet = Projet(nom, style=arguments.style).analyser()
        rapport = projet.ecrire(arguments.sortie / nom)
        print(json.dumps({k: rapport[k] for k in ("projet", "fichiers", "echecs", "noeuds", "calques", "operations_fichiers")},
                         ensure_ascii=False), f"{time.time() - debut:.1f} s")
        print(json.dumps(rapport["compteurs"], ensure_ascii=False))


def analyser_sources(sources: dict[str, str | bytes], modules: str = "p", style: str | None = None) -> Projet:
    """Analyse des sources données en mémoire (chemin relatif → texte), comme un petit dépôt dont la racine des modules est `modules`.

    Exemple : `analyser_sources({"p/m.py": "def f(a, b):\\n    return f(b, a)\\n"})` → le projet analysé (pour les tests).
    """
    config = {"racine": Path("/nonexistent"), "dossier": modules, "modules": modules, "exclus": []}
    octets = {chemin: (texte.encode("utf-8") if isinstance(texte, str) else texte) for chemin, texte in sources.items()}
    return Projet("essai", config, style=style).analyser(sources=octets)


if __name__ == "__main__":
    main()
