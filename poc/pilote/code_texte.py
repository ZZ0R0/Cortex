"""La tête texte du pilote sur le code (PLAN-REFLEXION §17) : écrire un nom ou un littéral qui n'existe nulle part, par morceaux
pointables d'abord, par jetons libres masqués ensuite ; et la mesure de ce que couvrent la recopie, les jetons et la recherche de forme.

À quoi ça sert : le pilote ne choisit que parmi des candidats que takalaya ou l'état lui présentent ; une valeur d'attribut (`nom=strict`)
est pointée parmi les valeurs du but, les noms des nœuds visibles et les constantes du train. Un commit crée des nœuds dont le nom
(`producer`, `maybe_declare`) ou le texte (`'bin/fuel-download'`) n'est nulle part : il faut du texte. Ici, une valeur peut être le
candidat « ⟨texte⟩ » ; il ouvre une suite de décisions de même forme que les autres (choisir un candidat) où chaque candidat est un
MORCEAU : (a) un morceau pointable — un mot du message (`code_demande.py`), le nom d'un nœud visible, le texte d'un littéral visible — ou
(b) un jeton du BPE du pilote parmi un alphabet borné (les jetons fréquents dans les noms et littéraux du train, plus chaque caractère),
puis FIN. Chaque morceau est MASQUÉ par ce que takalaya acceptera : un `nom` doit rester un identifiant ; le `texte` d'un littéral suit sa
`sorte` (`str` : ouvert et fermé par le même guillemet ; `int` : des chiffres) ; le nom d'un calque neuf ne doit pas être déjà pris dans son
parent (`Executeur.nom_pris`, D123) ; un `module` est des identifiants séparés par des points.

Exemple : `nom=maybe_declare` quand le message dit « Declare queues … » et qu'aucun nœud visible ne porte ce nom : ⟨texte⟩, puis les
morceaux « maybe » (jeton), « _ » (jeton), « declare » (jeton ; « Declare » du message a une majuscule), FIN — 5 décisions. Avec « declare »
dans le message en minuscules, 4 décisions dont une pointée.

(c) **La recherche de code de même forme** (`formes_copiables`) : pour un nœud neuf composé (un appel, une affectation), existe-t-il
dans le fichier un nœud du même type, aux mêmes rôles, qui ne diffère que par k parties ou attributs ? Si oui, `<op> copier $k #n … </op>`
l'écrit en un choix de source et k changements au lieu d'une création partie par partie. Mesuré, pas encore joué par le pilote.

La mesure (`mesurer_couverture`) : pour chaque valeur neuve des opérations de référence (nom, texte, module, alias, nom de calque,
nom neuf d'un renommage), est-elle (a1) un morceau tel quel — mot du message, identifiant du fichier d'avant, littéral du fichier d'avant —,
(a2) une composition de 2 ou 3 morceaux (« get_name » = « get » + « name »), ou (b) rien de cela (il faut des jetons libres : on compte
combien) ; et pour chaque nœud neuf composé, (c) copiable avec au plus 2 changements.
"""

from __future__ import annotations

import json
import re
import tokenize
import io
from collections import Counter

from pilote.code_etat import CANDIDATS_MAX, Candidat, Constructeur, Decision

# les clés d'attribut dont la valeur peut être un texte libre (les autres sont des énumérations : sorte, contexte, opérateur…)
CLES_TEXTE_LIBRE = {"nom", "texte", "nom_neuf", "module", "alias", "lie", "nom_cherché"}
CLES_IDENTIFIANT = {"nom", "nom_neuf", "alias", "lie", "nom_cherché"}
MORCEAUX_MAX = 24                 # morceaux d'un texte libre au plus ; au-delà, FIN seul
JETONS_LIBRES = 448               # jetons fréquents gardés dans l'alphabet (plus les jetons d'un caractère)
IDENTIFIANT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
MODULE = re.compile(r"^\.*[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*\.?$|^\.+$")
ENTIER = re.compile(r"^(0[xXoObB][0-9a-fA-F_]*|[0-9][0-9_]*)$")
FLOTTANT = re.compile(r"^[0-9][0-9_]*\.?[0-9_]*([eE][+-]?[0-9]*)?$|^\.[0-9][0-9_]*([eE][+-]?[0-9]*)?$")
PREFIXE_DE_CHAINE = re.compile(r"^[rRbBuUfF]{0,2}$")


# ═══════════════════════════════ l'alphabet des jetons libres ═══════════════════════════════

def morceau_d_un_jeton(tok, identifiant: int) -> str | None:
    """Le texte d'un jeton BPE au niveau de l'octet (« Ġname » → « name ») ; rien si le jeton n'est pas un texte entier (un octet d'un
    caractère sur plusieurs octets, un jeton spécial)."""
    texte = tok.decode([identifiant])
    if not texte or "�" in texte:
        return None
    return texte


def alphabet(tok, textes: list[str], k: int = JETONS_LIBRES) -> dict[int, str]:
    """L'alphabet des jetons libres : les k jetons les plus fréquents dans les textes donnés (les valeurs neuves du train), plus tous les
    jetons d'un seul caractère (toute chaîne ASCII reste exprimable) ; id → morceau."""
    comptes: Counter = Counter()
    for texte in textes:
        comptes.update(tok.encode(texte).ids)
    sortie: dict[int, str] = {}
    for i in range(tok.get_vocab_size()):
        m = morceau_d_un_jeton(tok, i)
        if m is not None and len(m) == 1:
            sortie[i] = m
    for i, _ in comptes.most_common():
        if len(sortie) >= k + 128 + 100:
            break
        m = morceau_d_un_jeton(tok, i)
        if m is not None and i not in sortie:
            sortie[i] = m
    return sortie


# ═══════════════════════════════ les masques ═══════════════════════════════

def sorte_du_litteral(constructeur: Constructeur) -> str | None:
    """La `sorte` déjà choisie pour le littéral en cours de création ; dans une copie (`op:copier`), celle de la source si elle n'est pas
    changée (une copie garde les attributs de sa source : le masque du `texte` suit la sorte du littéral copié) ; rien sinon."""
    for cle, c in constructeur.etat_machine.get("valeurs", []):
        if cle == "sorte":
            return c.texte
    if constructeur.sorte == "op:copier" and constructeur.choix and constructeur.choix[0].cle[0] == "noeud":
        return next((x for a, x in constructeur.attributs(constructeur.choix[0].cle[1]) if a == "sorte"), None)
    return None


def type_en_cours(constructeur: Constructeur) -> str | None:
    s = constructeur.sorte
    if s in ("op:créer", "op:créer_calque") and len(constructeur.choix) > 1:
        return constructeur.choix[1].cle[1]
    if s == "op:copier" and constructeur.choix:
        return constructeur.env.type_de(constructeur.choix[0].cle[1])
    return None


def prefixe_permis(cle: str, type_: str | None, sorte: str | None, texte: str) -> bool:
    """Un début de valeur est-il encore acceptable pour cette clé (voir l'en-tête) ?"""
    if not texte:
        return True
    if cle in CLES_IDENTIFIANT:
        if type_ == "nom_importé" and cle == "nom":           # `import os.path` : le nom importé est pointé
            return bool(MODULE.match(texte))
        return bool(IDENTIFIANT.match(texte))
    if cle == "module":
        return bool(MODULE.match(texte))
    if cle == "texte":
        if type_ in ("commentaire", "commentaire_de_fin"):
            return texte.startswith("#") and "\n" not in texte
        if type_ == "littéral":
            if sorte == "str" or sorte == "bytes":
                tete = re.match(r"^([rRbBuUfF]{0,2})(['\"]|$)", texte)
                if tete is None:
                    return False
                if not tete.group(2):
                    return PREFIXE_DE_CHAINE.match(texte) is not None
                corps = texte[tete.end():]
                return "\n" not in corps or texte[tete.end() - 1:].startswith(tete.group(2) * 3)
            if sorte == "int":
                return bool(ENTIER.match(texte)) or texte in ("0x", "0o", "0b")
            if sorte == "float":
                return bool(FLOTTANT.match(texte))
            if sorte == "bool":
                return "True".startswith(texte) or "False".startswith(texte)
            if sorte == "NoneType":
                return "None".startswith(texte)
            if sorte == "Ellipsis":
                return "...".startswith(texte)
        return "\n" not in texte or type_ in ("littéral", "ligne_vide")
    return True


def fin_permise(cle: str, type_: str | None, sorte: str | None, texte: str, constructeur: Constructeur | None = None) -> bool:
    """Le texte en cours est-il une valeur complète acceptable ?"""
    if not texte:
        return False
    if cle in CLES_IDENTIFIANT:
        if type_ == "nom_importé" and cle == "nom":
            return bool(MODULE.match(texte)) and not texte.endswith(".")
        if not IDENTIFIANT.match(texte):
            return False
        if constructeur is not None and constructeur.sorte == "op:créer_calque" and cle == "nom" and constructeur.choix:
            return not nom_pris(constructeur.env, texte, constructeur.choix[0].cle[1])
        return True
    if cle == "module":
        return bool(MODULE.match(texte)) and not texte.endswith(".") or texte.strip(".") == "" and texte != ""
    if cle == "texte" and type_ == "littéral":
        if sorte in ("str", "bytes"):
            tete = re.match(r"^([rRbBuUfF]{0,2})(['\"])", texte)
            if tete is None:
                return False
            q = tete.group(2)
            corps = texte[tete.end():]
            if corps.startswith(q * 2) and len(texte) >= tete.end() + 6:
                return texte.endswith(q * 3)
            return len(corps) >= 1 and texte.endswith(q) and not texte.endswith("\\" + q)
        if sorte == "int":
            return bool(ENTIER.match(texte)) and texte not in ("0x", "0o", "0b")
        if sorte == "float":
            return bool(FLOTTANT.match(texte)) and any(ch.isdigit() for ch in texte) and not texte.endswith(("e", "E", "+", "-"))
        if sorte == "bool":
            return texte in ("True", "False")
        if sorte == "NoneType":
            return texte == "None"
        if sorte == "Ellipsis":
            return texte == "..."
    return True


def nom_pris(env, nom: str, parent: int) -> bool:
    """Le nom désigne-t-il déjà un symbole du parent (vu par la version) ? La règle de `differences.Executeur.nom_pris` (un calque neuf
    de ce nom serait renommé « nom@$k » par l'exécuteur)."""
    try:
        return bool(env.executeur.executeur.nom_pris(nom, parent))
    except Exception:  # noqa: BLE001 — un parent neuf, un nom que takalaya refuse
        return False


# ═══════════════════════════════ le constructeur à tête texte ═══════════════════════════════

class ConstructeurTexte(Constructeur):
    """Le constructeur du pilote sur le code avec la tête texte (voir l'en-tête). `alphabet` : id de jeton → morceau ; `tok` : le BPE."""

    def __init__(self, env, etat, alphabet: dict[int, str], tok):
        super().__init__(env, etat)
        self.alphabet = alphabet
        self.tok = tok
        self._morceaux_pointables: list[Candidat] | None = None

    # ── les valeurs : le candidat ⟨texte⟩ ──
    def valeurs(self, cle: str) -> list[Candidat]:
        """Les valeurs de la clé (`Constructeur.valeurs`) et, pour une clé à texte libre, le candidat ⟨texte⟩ — toujours présent, même
        quand la liste est pleine (les constantes et les noms visibles sont coupés avant lui)."""
        sortie = super().valeurs(cle)
        if cle in CLES_TEXTE_LIBRE:
            sortie = sortie[:CANDIDATS_MAX - 1] + [Candidat(("texte_libre",), symbole="mot:texte")]
        return sortie

    def valeurs_d_un_mot(self, cle: str) -> list[Candidat]:
        sortie = super().valeurs_d_un_mot(cle)
        if cle in CLES_TEXTE_LIBRE and cle in CLES_IDENTIFIANT:
            sortie = sortie + [Candidat(("texte_libre",), symbole="mot:texte")]
        return sortie

    def _valeurs_d_attribut(self, type_: str, cle: str) -> list[Candidat]:
        valeurs = super()._valeurs_d_attribut(type_, cle)
        # le texte d'un littéral attend sa sorte (le masque en dépend) : tant qu'elle n'est pas choisie, pas de texte libre
        if type_ == "littéral" and cle == "texte" and sorte_du_litteral(self) is None:
            valeurs = [c for c in valeurs if c.cle != ("texte_libre",)]
        return valeurs

    # ── les morceaux ──
    def morceaux_pointables(self) -> list[Candidat]:
        """Les morceaux qu'un texte libre peut recopier : les valeurs du but (dont les mots du message), les noms des nœuds visibles,
        leurs attributs `texte` et `nom` ; une fois par pas."""
        if self._morceaux_pointables is None:
            vus: dict[str, Candidat] = {}
            for cle, texte, k in self.etat.valeurs:
                if texte and texte not in vus and not texte.startswith('"'):
                    vus[texte] = Candidat(("jeton", texte), element=k, symbole=f"clé:{cle}", texte=texte)
            for c in self._valeurs_des_visibles():
                t = c.texte
                if t and t not in vus and c.symbole in ("mot:nom", "attr:texte", "attr:nom", "attr:module"):
                    if t.startswith('"') and t.endswith('"'):
                        try:
                            t = json.loads(t)
                        except ValueError:
                            continue
                    if t and t not in vus:
                        vus[t] = Candidat(("jeton", t), element=c.element, symbole=c.symbole, texte=t)
            self._morceaux_pointables = list(vus.values())[:96]
        return self._morceaux_pointables

    def _decision_texte(self) -> Decision:
        m = self.etat_machine["texte_en_cours"]
        cle, type_, sorte, texte = m["cle"], m["type"], m["sorte"], "".join(m["morceaux"])
        cands = []
        fin = fin_permise(cle, type_, sorte, texte, self)
        if fin or len(m["morceaux"]) >= MORCEAUX_MAX:
            cands.append(Candidat(("fin_texte",), symbole="mot:FIN"))
        if len(m["morceaux"]) >= MORCEAUX_MAX:
            return Decision("valeur", cands, "mot:texte")
        for c in self.morceaux_pointables():
            if prefixe_permis(cle, type_, sorte, texte + c.texte):
                cands.append(c)
        for i, morceau in self.alphabet.items():
            if prefixe_permis(cle, type_, sorte, texte + morceau):
                cands.append(Candidat(("jeton", morceau), symbole=f"jeton:{i}", texte=morceau))
        if not cands:                       # rien ne peut suivre : FIN quand même (takalaya ou la compilation jugeront)
            cands.append(Candidat(("fin_texte",), symbole="mot:FIN"))
        return Decision("valeur", cands, "mot:texte")

    def _calculer_decision(self) -> Decision | None:
        if self.etat_machine.get("texte_en_cours") is not None:
            return self._decision_texte()
        return super()._calculer_decision()

    def choisir(self, i: int) -> None:
        d = self.decision()
        c = d.candidats[i]
        m = self.etat_machine
        if m.get("texte_en_cours") is not None:
            t = m["texte_en_cours"]
            if c.cle == ("fin_texte",):
                texte = "".join(t["morceaux"])
                m["texte_en_cours"] = None
                attendue = t["décision"]
                from code_python.convention import valeur_en_texte
                synth = Candidat(("valeur", valeur_en_texte(texte)), symbole="mot:texte", texte=valeur_en_texte(texte))
                self._decision_courante = Decision(attendue.sorte, attendue.candidats + [synth], attendue.contexte)
                self._decision_a_jour = True
                self.choix.append(c)
                super().choisir(len(attendue.candidats))
                return
            t["morceaux"].append(c.texte)
            self.choix.append(c)
            self._decision_a_jour = False
            return
        if c.cle == ("texte_libre",):
            cle = (d.contexte or "").split(":", 1)[-1]
            m["texte_en_cours"] = {"cle": cle, "type": type_en_cours(self), "sorte": sorte_du_litteral(self), "morceaux": [], "décision": d}
            self.choix.append(c)
            self._decision_a_jour = False
            return
        super().choisir(i)

    def texte(self) -> str:
        """L'action écrite ; les choix de la tête texte (⟨texte⟩, morceaux, FIN) n'y figurent pas : seule la valeur assemblée compte (le
        constructeur de base lit ses choix par position)."""
        c = self.choix
        self.choix = [x for x in c if x.cle[0] not in ("texte_libre", "jeton", "fin_texte")]
        try:
            return super().texte()
        finally:
            self.choix = c


# ═══════════════════════════════ une démonstration lue avec la tête texte ═══════════════════════════════

def suivre_texte(constructeur: ConstructeurTexte, sorte: str, cles: list[tuple]) -> tuple[list, str | None]:
    """`code_etat.suivre` avec la tête texte : quand une clé (« valeur », v) n'est portée par aucun candidat mais que ⟨texte⟩ l'est, le
    texte v est découpé EN LIGNE : à chaque décision, parmi les candidats permis, le plus long morceau qui est un préfixe de ce qui reste
    (un morceau pointable avant un jeton de même longueur) ; puis FIN. Rend (décisions et cibles, raison de l'échec ou rien)."""
    from code_python.convention import texte_en_valeur
    constructeur.commencer(sorte)
    sortie: list = []
    k = 0
    while (d := constructeur.decision()) is not None:
        cle = cles[k] if k < len(cles) else ("fin",)
        cibles = [i for i, c in enumerate(d.candidats) if c.cle == cle]
        if cibles:
            sortie.append((d, cibles))
            constructeur.choisir(cibles[0])
            k += 1
            continue
        libre = next((i for i, c in enumerate(d.candidats) if c.cle == ("texte_libre",)), None)
        if libre is None or cle[0] != "valeur":
            return sortie, f"{d.sorte} : {cle[0]} {str(cle[1:])[:60]} absent des {len(d.candidats)} candidats"
        voulu = cle[1]
        texte = texte_en_valeur(voulu) if isinstance(voulu, str) and voulu.startswith('"') else voulu
        if not isinstance(texte, str):
            return sortie, f"valeur non textuelle : {voulu!r}"
        sortie.append((d, [libre]))
        constructeur.choisir(libre)
        reste = texte
        while True:
            d2 = constructeur.decision()
            if d2 is None or constructeur.etat_machine.get("texte_en_cours") is None:
                return sortie, "texte : la machine a quitté le texte"
            if reste == "":
                fins = [i for i, c in enumerate(d2.candidats) if c.cle == ("fin_texte",)]
                if not fins:
                    return sortie, f"texte : FIN interdite après {texte!r}"
                sortie.append((d2, fins))
                constructeur.choisir(fins[0])
                break
            meilleur, longueur = [], 0
            for i, c in enumerate(d2.candidats):
                t = c.texte
                if t and reste.startswith(t):
                    if len(t) > longueur:
                        meilleur, longueur = [i], len(t)
                    elif len(t) == longueur:
                        meilleur.append(i)
            if not meilleur:
                return sortie, f"texte : aucun morceau pour {reste[:20]!r} dans {texte!r}"
            # tous les candidats du même texte sont cibles (« declare » du message et le jeton « declare »)
            sortie.append((d2, meilleur))
            constructeur.choisir(meilleur[0])
            reste = reste[longueur:]
        k += 1
    if k < len(cles) and cles[k:] != [("fin",)]:
        return sortie, f"clés en trop : {cles[k:][:3]}"
    return sortie, None


def attributs_ordonnes(o: dict) -> dict:
    """Une opération `créer` dont les attributs sont écrits dans l'ordre que la tête texte demande : les énumérations (`sorte`, `contexte`…)
    d'abord, les textes libres (`nom`, `texte`, `module`, `alias`, `lie`) en dernier. La même opération pour takalaya."""
    if o.get("op") not in ("créer", "créer_calque") or not o.get("attributs"):
        return o
    a = o["attributs"]
    cles = sorted(a, key=lambda k: (k in CLES_TEXTE_LIBRE, k))
    return {**o, "attributs": {k: a[k] for k in cles}}


# ═══════════════════════════════ la mesure : recopie, jetons libres, forme ═══════════════════════════════

def identifiants_du_texte(texte: str) -> set[str]:
    """Les identifiants d'un texte Python (par `tokenize` ; vide s'il ne se découpe pas)."""
    sortie = set()
    try:
        for t in tokenize.generate_tokens(io.StringIO(texte).readline):
            if t.type == tokenize.NAME:
                sortie.add(t.string)
    except (tokenize.TokenError, SyntaxError, IndentationError):
        pass
    return sortie


def litteraux_du_texte(texte: str) -> set[str]:
    """Les textes des littéraux (nombres et chaînes) d'un texte Python, tels qu'écrits dans la source."""
    sortie = set()
    try:
        for t in tokenize.generate_tokens(io.StringIO(texte).readline):
            if t.type in (tokenize.NUMBER, tokenize.STRING):
                sortie.add(t.string)
    except (tokenize.TokenError, SyntaxError, IndentationError):
        pass
    return sortie


def valeurs_neuves(ops: list[dict]) -> list[tuple[str, str, str]]:
    """Les valeurs textuelles des nœuds neufs d'une liste d'opérations de référence : (clé, type, valeur)."""
    sortie = []
    for o in ops:
        if o["op"] == "créer":
            for k, v in (o.get("attributs") or {}).items():
                if k in CLES_TEXTE_LIBRE and isinstance(v, str):
                    sortie.append((k, o["type"], v))
        elif o["op"] == "créer_calque":
            if not o["nom"].startswith("<"):
                sortie.append(("nom", o["type"], o["nom"]))
        elif o["op"] == "renommer":
            sortie.append(("nom_neuf", "nom", o["nom"]))
        elif o["op"] == "renommer_calque":
            sortie.append(("nom", "calque", o["nom"]))
    return sortie


def classer_valeur(cle: str, valeur: str, mots_du_message: set[str], identifiants: set[str], litteraux: set[str], tok=None) -> tuple[str, int]:
    """La catégorie d'une valeur neuve : « a1 message », « a1 fichier » (identifiant ou littéral du fichier d'avant), « a2 composition »
    (2 ou 3 morceaux de ces ensembles séparés par « _ » ou « . », ou une chaîne dont le corps est un morceau), « b jetons » ; et le nombre
    de jetons BPE que (b) demanderait (0 sinon)."""
    if valeur in mots_du_message:
        return "a1 message", 0
    if valeur in identifiants or valeur in litteraux:
        return "a1 fichier", 0
    morceaux = mots_du_message | identifiants
    if cle == "texte" and len(valeur) >= 2 and valeur[0] in "'\"" and valeur[-1] == valeur[0]:
        corps = valeur[1:-1]
        if corps in morceaux or corps in {l[1:-1] for l in litteraux if len(l) >= 2}:
            return "a2 composition", 0
    parts = [p for p in re.split(r"[_.]", valeur) if p]
    if 2 <= len(parts) <= 3 and all(p in morceaux for p in parts) and re.fullmatch(r"[A-Za-z0-9_.]+", valeur):
        return "a2 composition", 0
    n = len(tok.encode(valeur).ids) if tok is not None else 0
    return "b jetons", n


def mesurer_couverture(paquets_et_ops: list[tuple[dict, list[dict]]], tok=None) -> dict:
    """La mesure (a1 / a2 / b) sur des paquets (message, texte d'avant) et leurs opérations de référence ; par clé et en tout."""
    from pilote.code_demande import MOT
    comptes: Counter = Counter()
    jetons: list[int] = []
    par_cle: dict[str, Counter] = {}
    for p, ops in paquets_et_ops:
        mots = set(MOT.findall(p["message"]))
        idents = identifiants_du_texte(p["avant"])
        lits = litteraux_du_texte(p["avant"])
        for cle, _, valeur in valeurs_neuves(ops):
            cat, n = classer_valeur(cle, valeur, mots, idents, lits, tok)
            comptes[cat] += 1
            comptes["valeurs"] += 1
            par_cle.setdefault(cle, Counter())[cat] += 1
            par_cle[cle]["valeurs"] += 1
            if n:
                jetons.append(n)
    total = max(1, comptes["valeurs"])
    return {"valeurs neuves": comptes["valeurs"],
            "a1 message": comptes["a1 message"], "a1 fichier": comptes["a1 fichier"], "a2 composition": comptes["a2 composition"],
            "b jetons": comptes["b jetons"],
            "parts %": {k: round(100 * comptes[k] / total, 1) for k in ("a1 message", "a1 fichier", "a2 composition", "b jetons")},
            "jetons par valeur libre (médiane, moyenne, max)": [sorted(jetons)[len(jetons) // 2], round(sum(jetons) / len(jetons), 2), max(jetons)] if jetons else None,
            "par clé": {k: dict(c) for k, c in sorted(par_cle.items())}}


def formes_copiables(monde, tache: dict, changements_max: int = 2) -> dict:
    """(c) Pour chaque nœud neuf composé des opérations de référence (un `créer` avec au moins une partie), un nœud du même type existe-t-il
    dans le fichier d'avant avec les mêmes rôles (même multi-ensemble de rôles de base) et au plus `changements_max` parties ou attributs
    différents ? Compte : composés, copiables à 0 / 1 / 2 changements, et les types les plus copiables."""
    from code_python.convention import parties_de
    from code_python.operations import base_du_role
    t, m = monde.t, monde.m
    ops = [o for _, suite in tache["morceaux"] for o in suite]
    attributs_de = {}

    def attributs(n: int) -> dict:
        if n not in attributs_de:
            attributs_de[n] = {}
            for r, c in m.parts(n):
                nom = monde.noms_de_role.get(r, "")
                if isinstance(nom, str) and nom.startswith("attribut:"):
                    attributs_de[n][nom.removeprefix("attribut:")] = m.name(c)
        return attributs_de[n]

    par_type: dict[int, list[int]] = {}
    comptes: Counter = Counter()
    types_copiables: Counter = Counter()
    for o in ops:
        if o["op"] != "créer" or not o["parties"]:
            continue
        comptes["composés"] += 1
        tete = t.types.get(o["type"])
        if tete is None:
            continue
        if tete not in par_type:
            try:
                par_type[tete] = [n for n in m.matching(tete, [], [], []) if t.type_de(n) == o["type"]]
            except Exception:  # noqa: BLE001
                par_type[tete] = []
        roles_voulus = Counter(base_du_role(r)[0] for r, _ in o["parties"])
        voulus = {r: x for r, x in o["parties"]}
        attrs_voulus = {k: str(v) for k, v in (o.get("attributs") or {}).items()}
        meilleur = None
        for n in par_type[tete]:
            parties = parties_de(t, n)
            if Counter(base_du_role(r)[0] for r, _ in parties) != roles_voulus:
                continue
            diff = sum(1 for r, x in parties if voulus.get(r) != x)
            a = attributs(n)
            diff += sum(1 for k, v in attrs_voulus.items() if a.get(k) != v) + sum(1 for k in a if k not in attrs_voulus)
            if meilleur is None or diff < meilleur:
                meilleur = diff
                if diff == 0:
                    break
        if meilleur is not None and meilleur <= changements_max:
            comptes[f"copiable à {meilleur} changement(s)"] += 1
            comptes["copiables"] += 1
            types_copiables[o["type"]] += 1
        elif meilleur is not None:
            comptes["même forme, plus de changements"] += 1
        else:
            comptes["aucun nœud de même forme"] += 1
    return {**comptes, "types copiables": dict(types_copiables.most_common(8))}


# ═══════════════════════════════ la mesure, en ligne de commande ═══════════════════════════════

def main() -> None:
    """`cd poc && ../.venv/bin/python -m pilote.code_texte --source commitpackft --splits dev` : la couverture (a1 / a2 / b) des valeurs
    neuves des opérations de référence, et (c) les composés copiables (sur un échantillon joué dans la base)."""
    import argparse
    import json as json_
    import time
    from pilote import code_commits
    from pilote.jetons import charger
    parser = argparse.ArgumentParser(description="recopie, jetons libres, forme : ce que couvrent les trois voies de la tête texte")
    parser.add_argument("--source", choices=("cortex", "commitpackft"), default="commitpackft")
    parser.add_argument("--splits", default="dev")
    parser.add_argument("--formes-sur", type=int, default=300, help="fichiers joués dans la base pour la mesure (c)")
    arguments = parser.parse_args()
    debut = time.perf_counter()
    splits = set(arguments.splits.split(","))
    tok = charger(code_commits.RACINE_POC / "data" / "modeles" / "pilote-code.tokeniseur.json")
    paquets = code_commits.paquets_de_cortex(splits) if arguments.source == "cortex" else code_commits.paquets_de_commitpackft(splits)
    ops: dict = {}
    nom = "operations_git.jsonl" if arguments.source == "cortex" else "operations_commitpackft.jsonl"
    for ligne in (code_commits.JEUX_CODE / nom).open(encoding="utf-8"):
        o = json_.loads(ligne)
        cle = (o["sha"], o["chemin"]) if arguments.source == "cortex" else o["numero"]
        ops[cle] = o.get("operations") or []
    paires = [(p, ops.get((p["sha"], p["chemin"]) if arguments.source == "cortex" else p["numero"], [])) for p in paquets]
    couverture = mesurer_couverture(paires, tok)
    tk = code_commits.module_takalaya()
    formes: Counter = Counter()
    types: Counter = Counter()
    echantillon = paquets[:: max(1, len(paquets) // arguments.formes_sur)][:arguments.formes_sur]
    for p in echantillon:
        t = {"id": "x", "famille": "commit", "split": p["split"], "paquet": p, "source": arguments.source}
        try:
            monde, preparee = code_commits.monde_de_la_tache(tk, t)
        except Exception:  # noqa: BLE001
            formes["fichiers écartés"] += 1
            continue
        r = formes_copiables(monde, preparee)
        types.update(r.pop("types copiables"))
        formes.update(r)
        formes["fichiers"] += 1
    sortie = {"source": arguments.source, "splits": sorted(splits), "fichiers": len(paires), "couverture des valeurs neuves": couverture,
              "formes copiables (c), sur un échantillon": {**formes, "types copiables": dict(types.most_common(10)),
                                                           "part des composés copiables à ≤ 2 changements %": round(100 * formes["copiables"] / max(1, formes["composés"]), 1)},
              "secondes": round(time.perf_counter() - debut)}
    chemin = code_commits.MESURES / f"pilote.commits-{arguments.source}.couverture.{arguments.splits.replace(',', '-')}.json"
    chemin.write_text(json_.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json_.dumps(sortie, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
