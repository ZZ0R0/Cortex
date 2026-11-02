"""L'état du pilote sur le code et la grammaire de ses actions (PLAN-REFLEXION §11) : ce que l'environnement de la réflexion
(`reflexion/environnement.py`, takalaya V3) présente au réseau, et ce qu'il lui permet de choisir, décision par décision.

À quoi ça sert : sur 2Wiki, le pilote choisit une sorte d'action puis pointe des nœuds et des relations (`pilote/etat.py`). Sur le code,
une action est plus longue — `<op> créer $5 appel dans=#6347 fonction:#6690 argument#1:#6693 mot_clé#1:$4 résolution=interne </op>` —
mais elle se décompose de la même façon en une suite de CHOIX, chacun parmi une liste que l'environnement calcule :

    sorte        op:créer                      (parmi les sortes que le masque permet)
    calque       #6347 fonction __init__       (un élément de la fenêtre qui est un calque où l'on peut créer)
    type         appel                         (parmi les types que la règle `contient` du type `fonction` accepte : 70 types)
    partie       rôle fonction                 (parmi les rôles que la règle `accepte` du type `appel` donne, ou un attribut, ou FIN)
    nœud         #6690 attribut nouvelle_portee (parmi les éléments dont le type est dans la règle `vers` du rôle)
    partie       rôle argument                 (le rang `argument#1` est le suivant : il n'est pas choisi)
    …
    partie       attribut résolution
    valeur       interne                       (parmi les valeurs du but, les noms des éléments, les valeurs connues de cet attribut)
    partie       FIN

Chaque liste ne contient que ce qui est permis : une action mal formée (un id jamais montré, un rôle que le type n'accepte pas, une partie
qui vise un type que le rôle refuse) n'est pas exprimable. Une liste est faite de CANDIDATS ; un candidat est un élément de l'état (un
nœud de la fenêtre, une valeur du but), un symbole (un type, un rôle, un mot-clé de l'action, une valeur connue), ou un nœud hors de
l'état (une partie du nœud que `lire` va ouvrir), toujours accompagné de sa CLÉ (« ("noeud", 6690) », « ("type", "appel") ») : la
démonstration du solveur se lit en clés, et la cible d'une décision est l'ensemble des candidats qui portent la clé du solveur.

**L'état** : une suite d'éléments (pas un texte) — les nœuds de la fenêtre (`observer()["éléments"]`, dans leur ordre) et les nœuds neufs
qu'elle ne montre plus ; le but de chaque cadre de la pile et chacune de ses valeurs (« nom = strict ») ; l'état de la tâche
(profondeur, pas, étape, écritures de l'essai, testé ou non) ; le compte des sites à faire et des sous-tâches rendues ; les 4 derniers
retours (la sorte de l'action, son verdict, pour `lancer_tests` le verdict de chaque vérification, les mots de l'erreur) ; les 3 derniers
résultats rendus. Chaque nœud porte ce que la fenêtre en dit (son type, son nom et son texte court en jetons, son rôle et son rang dans la
vue du nœud en cours, s'il est la cible d'un cadre, un site à faire, nommé par un retour en échec, vu récemment…). Une sous-tâche finie
n'est plus qu'UN élément (son résultat), comme dans la fenêtre.

Exemple : `etat = Etat(env, obs, vocabulaire, tokeniseur)` ; `c = Constructeur(env, etat)` ; `c.sortes_permises()` ;
`c.commencer("op:créer")` ; `d = c.decision()` → (« calque », [Candidat…]) ; `c.choisir(3)` ; … ; `c.texte()` → l'action.
"""

from __future__ import annotations

import json
import re
import string
from dataclasses import dataclass, field
from pathlib import Path

# ═══════════════════════════════ les constantes de l'état ═══════════════════════════════

G_PAD, G_NOEUD, G_CACHE, G_BUT, G_VALEUR, G_ETAT, G_AFAIRE, G_RENDU, G_RETOUR, G_RESULTAT, G_PARTIE = range(11)
GENRES = 11
SYMBOLES_PAR_ELEMENT = 4
CATEGORIES = 12            # des traits entiers, chacun avec sa table (0 = sans), voir `ligne_de_noeud` et `Etat`
TAILLE_CATEGORIE = 64
NOM_MAX = 6                # jetons du nom d'un nœud, ou de la valeur d'un but
TEXTE_MAX = 16             # jetons du texte court d'un nœud, ou des mots d'un retour
LARGEUR_LIGNE = 1 + SYMBOLES_PAR_ELEMENT + CATEGORIES + 1 + NOM_MAX + TEXTE_MAX
RETOURS_LUS = 4
RESULTATS_LUS = 3
ELEMENTS_MAX = 160
LIGNES_GARDEES_MAX = 200_000   # lignes gardées par tâche (`Etat.ligne`) : au plus ~60 Mo
CANDIDATS_MAX = 384        # 256 jusqu'au 1ᵉʳ novembre ; les valeurs typées (`code_typee.py`) s'ajoutent aux 182 à 248 constantes `nom`
RANGS_D_ATTRIBUT = 4       # les rangs proposés pour changer une valeur d'un attribut ordonné dans une copie
PARTIES_MAX = 24           # au plus 24 parties (et 24 changements de copie) dans une action : au-delà, seul FIN reste

# les drapeaux d'un nœud (bits)
D_NEUF, D_CALQUE, D_REMPLACE, D_COURANT, D_CIBLE_ICI, D_CIBLE_PLUS_HAUT, D_CALQUE_DU_COURANT, D_PARENT_DU_COURANT, D_REMPLACANT_DU_COURANT, \
    D_SYMBOLE_DU_BUT, D_DANS_UN_ECHEC, D_CACHE, D_SITE_DU_CADRE, D_DANS_LA_TACHE, D_FICHIER_DU_CADRE, D_FICHIER_DE_LA_RACINE = \
    (1 << k for k in range(16))
DRAPEAUX = 16
# la provenance d'un nœud (le chemin de calque, réduit à ce qui décide) : est-il dans le fichier de la cible du cadre courant, dans celui
# de la cible de la tâche racine ? (« dans ce fichier appelant, faut-il importer l'enveloppe ? » : oui si ce n'est pas le fichier de f)

# les sortes d'action du pilote (`reflexion/lecture.SORTES_DU_PILOTE`, sans `op:attribut` et `op:texte` : aucune tâche apprenable ne les
# emploie — seuls les commits, dont la fenêtre ne dit pas le texte d'après, en écrivent)
SORTES_EXCLUES = ("op:attribut", "op:texte")
# les sortes que le constructeur sait écrire (une sorte nouvelle de l'environnement n'est pas proposée tant qu'elle n'est pas écrite ici)
SORTES_CONNUES = ("lire", "appelants", "lecteurs", "chercher", "ouvrir_sous_tâche", "rendre", "essayer", "rembobiner", "lancer_tests",
                  "op:créer", "op:créer_calque", "op:lier", "op:délier", "op:remplacer", "op:renommer",
                  "appelés", "membres", "op:copier")
MOTS = ("FIN", "SEUL", "in", "fichiers", "portées", "fait", "échec", "lu", "non_lu", "après", "nom",
        "texte", "prose", "éditer", "coupe", "résolu")           # les mots de la génération typée (`code_typee.py`), ajoutés le 1ᵉʳ novembre
# les origines d'une valeur typée (`code_typee.py`) : d'où vient un candidat de valeur quand il n'est ni du but ni visible
ORIGINES = ("portée", "neuf", "fichier", "bibliothèque", "message", "corpus")
VERDICTS = ("ok", "erreur", "échec", "rien")
VERIFICATIONS = ("contrôle", "compilation", "pytest")
NOEUDS_DU_BUT = {"cible", "site", "symbole"}

# les sortes de décision (ce que le réseau choisit à chaque position du décodage d'une action)
DECISIONS = ("sorte", "cible", "partie_lue", "mode", "calque", "valeur", "but", "type", "partie", "noeud", "rang", "lien", "nouveau",
             "clé", "verdict", "source", "changement")
K = {nom: k for k, nom in enumerate(DECISIONS)}


def seau(n: int, bornes=(0, 1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 256, 512, 1024)) -> int:
    """Un entier rangé dans une tranche (1 + l'indice de la première borne qui le dépasse) : 0 → 1, 5 → 6, 1 000 → 18."""
    for k, b in enumerate(bornes):
        if n <= b:
            return k + 1
    return len(bornes) + 1


# ═══════════════════════════════ les nœuds neufs, dans les deux environnements ═══════════════════════════════
# Le jeu v1 (commit 9f51f22) garde chaque nœud neuf dans une table `Neuf` (`env.neufs` : nom → Neuf, `env.neuf_par_id` : id → Neuf) ;
# l'environnement refondu du jeu v2 (commit 975c194 et après) lit les nœuds neufs dans la version de takalaya et ne garde que les noms
# (`env.neufs` : nom → id). Ces deux fonctions rendent la même chose dans les deux.

def neufs_par_nom(env) -> dict[str, int]:
    """Les nœuds neufs de la tâche : « $5 » → id."""
    return {nom: (x if isinstance(x, int) else x.identifiant) for nom, x in env.neufs.items()}


def nom_du_neuf(env, n: int) -> str | None:
    """Le nom (« $5 ») d'un nœud neuf, rien si n n'est pas neuf."""
    table = getattr(env, "neuf_par_id", None)
    if table is not None:
        x = table.get(n)
        return x.nom_local if x is not None else None
    return next((nom for nom, i in env.neufs.items() if i == n), None)


# ═══════════════════════════════ le vocabulaire des symboles ═══════════════════════════════

class Vocabulaire:
    """Les symboles du pilote, chacun un entier : les types et les rôles de `schéma:python` (la grammaire), les sortes de but de
    `schéma:réflexion`, les sortes d'action, les mots de l'action (FIN, in, fichiers…), les verdicts, les clés d'attribut, et les valeurs
    connues de chaque clé (`val:<clé>=<valeur>`, apprises sur le train : `sorte=bool`, `contexte=lecture`, `résolution=interne`…).

    0 = rien, 1 = inconnu. Gelé après la fabrication des démonstrations du train (`geler`) ; écrit en JSON à côté du jeu.
    """

    def __init__(self, symboles: list[str] | None = None, constantes: dict[str, list[str]] | None = None,
                 attributs_de_calque: dict[str, list[str]] | None = None):
        self.symboles = list(symboles or ["<rien>", "<inconnu>"])
        self.index = {s: k for k, s in enumerate(self.symboles)}
        self.constantes = {k: list(v) for k, v in (constantes or {}).items()}       # clé → valeurs connues (en texte d'action)
        self.attributs_de_calque = {k: list(v) for k, v in (attributs_de_calque or {}).items()}
        self.gele = symboles is not None
        self.comptes: dict[tuple[str, str], int] = {}

    def id(self, s: str | None) -> int:
        if s is None:
            return 0
        if s not in self.index:
            if self.gele:
                return 1
            self.index[s] = len(self.symboles)
            self.symboles.append(s)
        return self.index[s]

    def compter_constante(self, cle: str, valeur: str) -> None:
        self.comptes[(cle, valeur)] = self.comptes.get((cle, valeur), 0) + 1

    def geler(self, seuil: int = 2) -> None:
        """Les valeurs vues au moins `seuil` fois deviennent les constantes de leur clé ; le vocabulaire ne grandit plus."""
        for (cle, valeur), n in sorted(self.comptes.items()):
            if n >= seuil and valeur not in self.constantes.setdefault(cle, []):
                self.constantes[cle].append(valeur)
                self.id(f"val:{cle}={valeur}")
        self.gele = True

    def ecrire(self, chemin: Path) -> None:
        chemin.write_text(json.dumps({"symboles": self.symboles, "constantes": self.constantes,
                                      "attributs de calque": self.attributs_de_calque}, ensure_ascii=False, indent=0), encoding="utf-8")

    @classmethod
    def lire(cls, chemin: Path) -> "Vocabulaire":
        d = json.loads(Path(chemin).read_text(encoding="utf-8"))
        return cls(d["symboles"], d["constantes"], d.get("attributs de calque", {}))


def amorcer(vocabulaire: Vocabulaire, env) -> None:
    """Les symboles que l'environnement connaît d'avance : types, rôles, sortes de but, sortes d'action, mots, verdicts."""
    from reflexion.environnement import BUTS
    from reflexion.lecture import SORTES_DU_PILOTE
    g = env.grammaire
    for s in SORTES_DU_PILOTE:
        vocabulaire.id(f"sorte:{s}")
    for b in BUTS:
        vocabulaire.id(f"but:{b}")
    for t in sorted(set(g.contient) | set(g.roles) | {x for v in g.contient.values() for x in v}):
        vocabulaire.id(f"type:{t}")
    for roles in g.roles.values():
        for r in roles:
            vocabulaire.id(f"attr:{r.removeprefix('attribut:')}" if r.startswith("attribut:") else f"rôle:{r}")
    for m in MOTS:
        vocabulaire.id(f"mot:{m}")
    for o in ORIGINES:
        vocabulaire.id(f"origine:{o}")
    for v in VERDICTS:
        vocabulaire.id(f"verdict:{v}")
    for v in VERIFICATIONS:
        for x in ("ok", "échec"):
            vocabulaire.id(f"vérif:{v}:{x}")
    for d in DECISIONS:
        vocabulaire.id(f"décision:{d}")


# ═══════════════════════════════ les jetons ═══════════════════════════════

class Jetons:
    """Le BPE du pilote sur le code (`pilote/jetons.py`, appris sur les sources de l'instantané) ; garde les découpages faits."""

    def __init__(self, tokeniseur):
        self.tok = tokeniseur
        self.cache: dict[str, list[int]] = {}

    COUPE = 160                # caractères lus d'abord d'un texte long (un retour de pytest : plusieurs milliers de caractères)

    def __call__(self, texte: str | None, n: int) -> list[int]:
        if not texte:
            return [0] * n
        cle = (texte, n)
        ids = self.cache.get(cle)
        if ids is None:                         # gardés complétés à n (la ligne les recopie : la liste gardée n'est pas modifiée)
            ids = self.premiers(texte, n)
            ids = self.cache[cle] = ids + [0] * (n - len(ids))
        return ids

    def premiers(self, texte: str, n: int) -> list[int]:
        """Les n premiers jetons de `texte`, sans découper tout le texte (0,7 µs par caractère : 2 ms pour un retour de 3 000 caractères,
        mesuré le 28 octobre). Le BPE ne fusionne jamais à travers deux pré-jetons (ponctuation isolée, puis l'expression de ByteLevel,
        dont seul le dernier ou l'avant-dernier pré-jeton d'un préfixe peut différer de celui du texte entier : `\\s+(?!\\S)` regarde un
        caractère plus loin) : les jetons d'un préfixe qui finissent avant le début de son avant-dernier pré-jeton sont ceux du texte
        entier. S'il y en a au moins n, ce sont les n premiers ; sinon le préfixe double, jusqu'au texte entier."""
        coupe = self.COUPE
        while coupe < len(texte):
            prefixe = texte[:coupe]
            pre = self.tok.pre_tokenizer.pre_tokenize_str(prefixe)
            if len(pre) >= 3:
                sur = pre[-2][1][0]
                e = self.tok.encode(prefixe)
                ids = [i for i, (_, fin) in zip(e.ids, e.offsets) if fin <= sur]
                if len(ids) >= n:
                    return ids[:n]
            coupe *= 2
        return self.tok.encode(texte).ids[:n]


# ═══════════════════════════════ l'état ═══════════════════════════════

def role_et_rang(role: str) -> tuple[str, int]:
    """« argument#3 » → (« argument », 3) ; « fonction/objet » → (« fonction », 0) ; « » → (« », 0)."""
    tete = role.split("/")[0]
    base, _, rang = tete.partition("#")
    return base, (int(rang) if rang.isdigit() else 0)


def mots_d_un_retour(texte: str) -> str:
    """Les mots d'un retour sans ses repères (« #446043 l. 11 » → « l. 11 ») : ce que dit l'erreur, pas les ids."""
    return re.sub(r"[#$]\d+", " ", texte)


def caches_du_pilote(env) -> dict:
    """Les lectures gardées par le pilote sur un environnement (voir `Etat.lu`) : posées sur l'objet de l'environnement, elles vivent
    autant que la tâche. `seuil` : le plus petit id neuf vu — les ids de la base sont en dessous (2³¹ dans l'environnement refondu,
    D112 ; dans le gel v1, les ids neufs viennent après ceux de la base)."""
    caches = getattr(env, "_caches_du_pilote", None)
    if caches is None:
        import sys
        premier = getattr(sys.modules.get(type(env).__module__), "PREMIER_ID_DE_VERSION", None)
        caches = {"base": {}, "neufs": {}, "seuil": premier if premier is not None else float("inf")}
        env._caches_du_pilote = caches
    return caches


@dataclass
class Element:
    ligne: list[int]
    noeud: int | None = None          # le nœud que l'élément désigne (un nœud de la fenêtre, un nœud neuf caché)
    texte: str | None = None          # la valeur d'un but (« strict »), en texte d'action
    cle: str | None = None            # la clé de cette valeur (« nom »)


class Etat:
    """L'état présenté au réseau à un pas (voir l'en-tête du module) : `elements` (lignes d'entiers de largeur `LARGEUR_LIGNE`),
    `index_du_noeud` (nœud → élément), `valeurs` (les éléments qui sont des valeurs du but : (clé, texte, élément))."""

    def __init__(self, env, obs: dict, vocabulaire: Vocabulaire, jetons: Jetons, traits: frozenset = frozenset()):
        self.env, self.obs, self.v, self.j = env, obs, vocabulaire, jetons
        self.traits = traits
        self.ablations = ablations_de(traits)          # PLAN-FUSION F0 : ce que l'on retire des lignes (voir `ABLATIONS`)
        self._lus: dict[int, tuple] = {}
        # les nœuds de la base dont une étape de la version a lié ou délié une partie (`env.parties` diffère alors de la base)
        etapes = env.etapes()
        self._sources_des_liens = {de for etape in etapes for de, _, _ in etape.liens}
        # la génération de la version : `modifications` compte chaque écriture et chaque retour arrière, les étapes vivantes leurs
        # écritures ; la différence ne change qu'à un retour arrière (`rembobiner`, `rendre échec`), quand des ids neufs sont rendus
        self._generation = env.modifications - sum(e.ecritures for e in etapes)
        self.elements: list[Element] = []
        self.index_du_noeud: dict[int, int] = {}
        self.valeurs: list[tuple[str, str, int]] = []
        self.visibles: list[int] = []
        self._construire()

    # ── une ligne ──
    def ligne(self, genre: int, symboles=(), categories=(), drapeaux: int = 0, nom: str | None = None, texte: str | None = None) -> list[int]:
        """Une ligne d'entiers (voir l'en-tête). Fonction pure de ses arguments et du vocabulaire : le résultat est gardé sur l'environnement
        pour toute la tâche (`caches_du_pilote`, clé = les arguments), car la ligne d'un nœud qui n'a pas changé est refaite à chaque pas
        (12 µs par ligne, 100 à 600 lignes par pas sur le calque de travail : le premier coût de l'état, profil du 2 novembre 2026)."""
        cle = (genre, tuple(symboles), tuple(categories), drapeaux, nom, texte)
        lignes = caches_du_pilote(self.env).setdefault("lignes", {})
        ligne = lignes.get(cle)
        if ligne is None:
            s = [self.v.id(x) for x in symboles][:SYMBOLES_PAR_ELEMENT]
            c = [min(TAILLE_CATEGORIE - 1, max(0, int(x))) for x in categories][:CATEGORIES]
            ligne = ([genre] + s + [0] * (SYMBOLES_PAR_ELEMENT - len(s)) + c + [0] * (CATEGORIES - len(c)) + [drapeaux]
                     + self.j(nom, NOM_MAX) + self.j(texte, TEXTE_MAX))
            if len(lignes) < LIGNES_GARDEES_MAX:
                lignes[cle] = ligne
        ligne = list(ligne)                                # une copie : l'appelant peut écrire dedans (`EtatGraphe._historique`)
        return ablater_lignes(ligne, self.ablations) if self.ablations else ligne

    def ligne_de_noeud(self, n: int, genre: int = G_NOEUD, position: int = 0, role: str = "", drapeaux: int = 0) -> list[int]:
        """La ligne d'un nœud. Symboles : type, rôle (dans la vue du nœud en cours), sorte du but dont il est la cible, verdict du dernier
        retour qui le nomme. Catégories : 0 position dans la fenêtre, 1 rang dans le rôle, 2 profondeur dans la vue (1 partie, 2 petite
        partie, 3 le nœud en cours), 3 âge du dernier retour qui le nomme, 4 rang parmi les sites à faire montrés, 5 rang parmi les
        résultats montrés, 6 rang parmi les vus, 7 profondeur du cadre dont il est la cible, 8 nombre de parties, 9 nombre d'appelants."""
        env, c = self.env, self._contexte
        base, rang = role_et_rang(role)
        neuf, calque, remplace, type_, appelants, nombre_de_parties, nom, court, fichier = lu = self.lu(n)
        d = drapeaux
        if neuf:
            d |= D_NEUF
        if calque:
            d |= D_CALQUE
        if remplace:
            d |= D_REMPLACE
        if n == env.courant:
            d |= D_COURANT
        if n in c["cibles"]:
            d |= D_CIBLE_ICI if c["cibles"][n] == env.cadre.profondeur else D_CIBLE_PLUS_HAUT
        if n == c["calque_du_courant"]:
            d |= D_CALQUE_DU_COURANT
        if n == c["parent_du_courant"]:
            d |= D_PARENT_DU_COURANT
        if n == c["remplacant_du_courant"]:
            d |= D_REMPLACANT_DU_COURANT
        if n in c["symboles"]:
            d |= D_SYMBOLE_DU_BUT
        if n in c["echecs"]:
            d |= D_DANS_UN_ECHEC
        if n == env.cadre.site:
            d |= D_SITE_DU_CADRE
        if fichier is not None and fichier == c["fichier_du_cadre"]:
            d |= D_FICHIER_DU_CADRE
        if fichier is not None and fichier == c["fichier_de_la_racine"]:
            d |= D_FICHIER_DE_LA_RACINE
        age, verdict = c["retours"].get(n, (0, None))
        profondeur_vue = 3 if n == env.courant else (2 if "/" in role else 1 if role else 0)
        if "sous_tests" in self.traits and fichier is not None and self.sous_tests(fichier):
            profondeur_vue += 32           # le trait « son fichier est sous poc/tests/ » (PLAN-REFLEXION §15.8), dans la même catégorie
        return self.ligne(genre, [f"type:{type_}" if type_ else None, f"rôle:{base}" if base else None,
                                  c["sorte_de_cible"].get(n), f"verdict:{verdict}" if verdict else None],
                          [position + 1, rang, profondeur_vue, age, c["a_faire"].get(n, 0), c["rendus"].get(n, 0), c["vus"].get(n, 0),
                           c["cibles"].get(n, -1) + 1, seau(nombre_de_parties), seau(appelants)]
                          + ([nom_du_but(nom, c["valeurs_du_cadre"])] if "nom_du_but" in self.traits else []),
                          d, nom, court)

    def lu(self, n: int) -> tuple:
        """Ce que l'environnement dit d'un nœud, hors du contexte du pas : (neuf, calque, remplacé, type, appelants, nombre de parties,
        nom, texte court, fichier). Lu une fois par pas (`_lus`). Ce qui ne change jamais pour un nœud de la base (son type, s'il est un
        calque, son fichier, ses appelants, son nom, ses parties dans la base) est gardé sur l'environnement (`caches_du_pilote`) pour toute
        la tâche ; le nombre de parties n'est relu par `env.parties` que si une étape de la version a lié ou délié une partie de ce nœud
        (c'est le seul cas où `parties` diffère de la base) ; le texte court vient de `env.court` (que l'environnement garde lui-même
        jusqu'à l'écriture qui le touche)."""
        x = self._lus.get(n)
        if x is None:
            x = self._lus[n] = self._lire(n)
        return x

    def _lire(self, n: int) -> tuple:
        env = self.env
        caches = caches_du_pilote(env)
        neuf = env.est_neuf(n)
        if neuf:
            caches["seuil"] = min(caches["seuil"], n)
        base = not neuf and n < caches["seuil"]
        # un nœud neuf garde son type, son calque, son fichier, son nom tant qu'il vit ; son id n'est rendu (et repris par un autre
        # nœud) qu'après un retour arrière : la clé est (id, génération), la génération ne change qu'aux retours arrière
        cle_neuf = (n, self._generation) if neuf else None
        fixe = caches["base"].get(n) if base else caches["neufs"].get(cle_neuf) if neuf else None
        if fixe is None:
            calque = env.est_calque(n)
            type_ = env.type_de(n)
            appelants = env.nombre_d_appelants(n) if type_ in ("fonction", "classe") and not neuf else 0
            fixe = (calque, type_, appelants, self._fichier_lu(n), env.nom_de(n), self._nombre_de_parties(n, type_))
            if base:
                caches["base"][n] = fixe
            elif neuf:
                if len(caches["neufs"]) > 50000:
                    caches["neufs"].clear()
                caches["neufs"][cle_neuf] = fixe
        calque, type_, appelants, fichier, nom, parties = fixe
        if (base or neuf) and n in self._sources_des_liens:
            parties = self._nombre_de_parties(n, type_)
        return (neuf, calque, env.remplacant(n) is not None, type_, appelants, parties, nom, env.court(n), fichier)

    def _nombre_de_parties(self, n: int, type_: str | None) -> int:
        try:
            return len(self.env.parties(n)) if type_ not in (None,) else 0
        except Exception:  # noqa: BLE001 — un nœud sans parties lisibles
            return 0

    def type_de(self, n: int) -> str | None:
        return self.lu(n)[3]

    def sous_tests(self, fichier: int) -> bool:
        """Le fichier est-il sous `poc/tests/` (le chemin du monde, gardé pour toute la tâche) ? Pour un commit, le chemin de la tâche."""
        caches = caches_du_pilote(self.env).setdefault("sous_tests", {})
        if fichier not in caches:
            try:
                chemin = self.env.monde.chemin_du_fichier(fichier) or ""
            except Exception:  # noqa: BLE001 — un monde d'un seul fichier (un commit) : le chemin de la tâche
                chemin = str(self.env.tache.get("fichier") or "")
            caches[fichier] = "/tests/" in f"/{chemin}" or chemin.startswith("tests/")
        return caches[fichier]

    def _fichier(self, n: int | None) -> int | None:
        if n is None:
            return None
        return self.lu(n)[8]

    def _fichier_lu(self, n: int) -> int | None:
        try:
            return self.env.fichier_de(n)
        except Exception:  # noqa: BLE001 — une notion, un nœud sans fichier
            return None

    # ── le contexte du pas, lu une fois ──
    def _lire_le_contexte(self) -> dict:
        env = self.env
        cadre = env.cadre
        cibles, sorte_de_cible, symboles = {}, {}, set()
        for c in env.pile:
            if c.cible is not None:
                cibles[c.cible] = c.profondeur
                sorte_de_cible[c.cible] = f"but:{c.sorte}"
            for cle, x in c.args.items():
                if cle == "symbole" and isinstance(x, int):
                    symboles.add(x)
        courant = env.courant
        parent = env.parent(courant) if courant is not None else None
        restants, total = env.a_faire_restants(cadre)
        a_faire = {}
        for k, fait in enumerate(restants):
            s = env.journal.partie(fait, "site")
            if s is not None and s not in a_faire:
                a_faire[s] = k + 1 if k < 3 else 4
        resultats = env.journal.membres(cadre.calque, "résultat")
        rendus = {}
        for k, fait in enumerate(reversed(resultats[-RESULTATS_LUS:])):
            s = env.journal.partie(fait, "site")
            if s is not None:
                rendus.setdefault(s, k + 1)
        retours, echecs, lus = {}, set(), []
        faits = env.journal.membres(cadre.calque, "retour")[-RETOURS_LUS:]
        for age, fait in enumerate(reversed(faits)):
            action = env.journal.valeur(fait, "action") or ""
            verdict = env.journal.valeur(fait, "verdict") or ""
            detail = env.journal.valeur(fait, "détail") or ""
            lus.append((action, verdict, detail))
            for rep in re.findall(r"(?<![\w#$])([#$]\d+)", action + " " + detail):
                n = env.noeud_du_repere(rep)
                if n is None:
                    continue
                retours.setdefault(n, (age + 1, verdict))
                if verdict == "échec" and rep in detail:
                    echecs.add(n)
        vus = {n: k + 1 for k, n in enumerate(reversed(env.vus[-12:]))}
        valeurs_du_cadre = []
        if "nom_du_but" in self.traits:
            from code_python.convention import valeur_en_texte
            valeurs_du_cadre = [valeur_en_texte(x) for k, x in cadre.args.items()
                                if k != "sorte" and k not in NOEUDS_DU_BUT and isinstance(x, str) and x]
        return {"valeurs_du_cadre": valeurs_du_cadre, "cibles": cibles, "sorte_de_cible": sorte_de_cible, "symboles": symboles,
                "fichier_du_cadre": self._fichier(cadre.cible), "fichier_de_la_racine": self._fichier(env.pile[0].cible),
                "calque_du_courant": env.calque_de(courant) if courant is not None else None,
                "parent_du_courant": parent[0] if parent else None,
                "remplacant_du_courant": env.remplacant(courant) if courant is not None else None,
                "a_faire": a_faire, "a_faire_compte": (len(restants), total), "rendus": rendus, "resultats": resultats,
                "retours": retours, "echecs": echecs, "lus": lus, "vus": vus}

    def _construire(self) -> None:
        env = self.env
        self._contexte = c = self._lire_le_contexte()
        # 1. les nœuds de la fenêtre, dans leur ordre
        for k, e in enumerate(self.obs["éléments"]):
            n = env.noeud_du_repere(e["repère"])
            self.index_du_noeud[n] = len(self.elements)
            self.visibles.append(n)
            self.elements.append(Element(self.ligne_de_noeud(n, G_NOEUD, k, e.get("rôle") or ""), noeud=n))
        # 2. les nœuds neufs que la fenêtre ne montre plus (`lire $k` les rouvre)
        neufs = neufs_par_nom(env)
        for nom in sorted(neufs, key=lambda x: int(x[1:])):
            n = neufs[nom]
            if n not in self.index_du_noeud:
                self.index_du_noeud[n] = len(self.elements)
                self.elements.append(Element(self.ligne_de_noeud(n, G_CACHE, 0, "", D_CACHE), noeud=n))
        # 3. le but de chaque cadre, et ses valeurs
        for c_ in env.pile:
            courant = c_ is env.cadre
            self.elements.append(Element(self.ligne(G_BUT, [f"but:{c_.sorte}"], [c_.profondeur + 1, int(courant) + 1],
                                                    D_DANS_LA_TACHE if courant else 0)))
            for cle, x in c_.args.items():
                if cle in ("sorte",) or cle in NOEUDS_DU_BUT or x is None:
                    continue
                from code_python.convention import valeur_en_texte
                texte = valeur_en_texte(x) if not isinstance(x, str) or not x.startswith('"') else x
                self.valeurs.append((cle, texte, len(self.elements)))
                self.elements.append(Element(self.ligne(G_VALEUR, [f"clé:{cle}", f"but:{c_.sorte}"], [c_.profondeur + 1, int(courant) + 1],
                                                        0, texte, None), texte=texte, cle=cle))
        # 4. l'état de la tâche
        cadre = env.cadre
        self.elements.append(Element(self.ligne(G_ETAT, [], [cadre.profondeur + 1, seau(cadre.pas), seau(env.pas_total), seau(env.etape),
                                                            seau(env.ouvert.ecritures), int(env.non_teste) + 1,
                                                            int(cadre.pas >= env.pas_max_par_tache - 1) + 1, len(env.pile)])))
        restants, total = c["a_faire_compte"]
        if total:
            self.elements.append(Element(self.ligne(G_AFAIRE, [], [seau(len(restants) if isinstance(restants, list) else restants),
                                                                  seau(total)])))
        resultats = c["resultats"]
        if resultats:
            verdicts = [env.journal.valeur(f, "verdict") for f in resultats]
            self.elements.append(Element(self.ligne(G_RENDU, [], [seau(len(resultats)), seau(verdicts.count("fait")),
                                                                 seau(len(resultats) - verdicts.count("fait"))])))
            for k, fait in enumerate(reversed(resultats[-RESULTATS_LUS:])):
                site = env.journal.partie(fait, "site")
                verdict = env.journal.valeur(fait, "verdict")
                self.elements.append(Element(self.ligne(G_RESULTAT, [f"verdict:{verdict}" if verdict else None,
                                                                     f"type:{env.type_de(site)}" if site is not None else None],
                                                        [k + 1, (self.index_du_noeud.get(site, -1) + 2) if site is not None else 0])))
        # 5. les derniers retours
        for age, (action, verdict, detail) in enumerate(c["lus"]):
            sorte = sorte_d_une_action(action)
            verifs = dict(re.findall(r"(contrôle|compilation|pytest) : (ok|échec)", detail)) if sorte == "lancer_tests" else {}
            symboles = [f"sorte:{sorte}", f"verdict:{verdict}"] + [f"vérif:{x}:{verifs[x]}" for x in VERIFICATIONS if x in verifs][:2]
            categories = [age + 1] + [{"ok": 1, "échec": 2}.get(verifs.get(x), 0) + 1 for x in VERIFICATIONS]
            self.elements.append(Element(self.ligne(G_RETOUR, symboles, categories, 0, None,
                                                    mots_d_un_retour(detail if verdict != "ok" else ""))))
        if len(self.elements) > ELEMENTS_MAX:
            raise ValueError(f"état trop grand : {len(self.elements)} éléments")

    def lignes(self) -> list[list[int]]:
        return [e.ligne for e in self.elements]


# les traits que l'état peut ajouter (choisis à la fabrication des démonstrations, gardés avec le modèle) : `nom_du_but` (§15.3) ;
# `sous_tests` (le fichier d'un nœud est sous poc/tests/, §15.8) ; `valeur_actuelle` (sur un candidat `valeur` d'un `copier`, la valeur
# égale à celle que la source porte déjà, §15.8) ; `typee` (la génération typée de `code_typee.py` : le constructeur `ConstructeurTypee`)
# `corpus` (les bases de connaissance de code de P2, `connaissance/recherche.py` : les membres d'un module tiers ou du dépôt comme origine)
# `graphe` (PLAN-FUSION F2, `code_graphe.py` : l'état est un calque de travail — nœuds de takalaya et arêtes réelles — encodé par propagation ;
# les lignes des nœuds sont structurelles, sans aucun des traits ci-dessus)
# `erreurs` (PLAN-FUSION F3, `code_graphe_erreurs.py` : les faits de P4 — notes, erreurs de test, cadres, valeurs locales — sont des nœuds du
# calque de travail avec leurs arêtes ; l'action `noter` est écrite)
# `controle` (corrections de F2, 2 novembre 2026, `code_graphe.py` : la ligne d'un nœud écrit par la version porte `D_ECRIT`, l'état porte la
# dernière sorte jouée et sa série, des arêtes `écrit` et `vu`) ; `noms` (arêtes `même_nom` entre nœuds de même nom ou même texte, arêtes
# `message` vers tous les nœuds du calque — takalaya D151)
TRAITS = ("nom_du_but", "sous_tests", "valeur_actuelle", "typee", "corpus", "graphe", "erreurs", "controle", "noms")

# ═══════════════════════════════ les ablations (PLAN-FUSION F0, 1ᵉʳ novembre 2026) ═══════════════════════════════
# Une ablation retire de chaque ligne de l'état ce que l'on veut mesurer ; elle s'applique aux démonstrations déjà faites (en colonnes,
# `ablater_lignes`) et aux lignes de la boucle fermée (`Etat.ligne`), donc le réseau voit la même chose des deux côtés. Elle est gardée
# avec le modèle comme un trait `ablation:<nom>`.
#   `sans_traits` : sur les lignes de nœud (G_NOEUD, G_CACHE), ne restent que le genre, le type, le rôle, la position dans la fenêtre et
#     le rang dans le rôle, les drapeaux structurels (neuf, calque, remplacé, courant, caché), le nom et le texte court — disparaissent :
#     la sorte du but dont le nœud est la cible, le verdict du dernier retour qui le nomme, la profondeur dans la vue (+ sous_tests), l'âge
#     du retour, les rangs parmi les sites à faire / les rendus / les vus, la profondeur du cadre, le nombre de parties, le nombre
#     d'appelants, `nom_du_but`, et les drapeaux cible / calque du courant / parent du courant / remplaçant / symbole du but / dans un
#     échec / site du cadre / fichier du cadre / fichier de la racine ; sur les candidats d'une décision `valeur`, le rang `valeur_actuelle`.
#   `sans_noms` : tous les jetons de nom et de texte (de toutes les lignes) remplacés par le jeton 1 (`</say>`, jamais dans un nom).
#   `sans_aretes_de_faits` (PLAN-FUSION F3, `code_graphe_erreurs.py`) : les faits de P4 (notes, erreurs) restent des lignes, aucune arête
#     ne les touche (appliquée aux arêtes, pas aux lignes : `ablater_lignes` l'ignore).
ABLATIONS = ("sans_traits", "sans_noms", "sans_aretes_de_faits")
DRAPEAUX_STRUCTURELS = D_NEUF | D_CALQUE | D_REMPLACE | D_COURANT | D_CACHE
GENRES_DE_NOEUD = (G_NOEUD, G_CACHE)
C_SYMBOLES = slice(1, 1 + SYMBOLES_PAR_ELEMENT)
C_CATEGORIES = slice(1 + SYMBOLES_PAR_ELEMENT, 1 + SYMBOLES_PAR_ELEMENT + CATEGORIES)
C_DRAPEAUX = 1 + SYMBOLES_PAR_ELEMENT + CATEGORIES
C_JETONS = slice(C_DRAPEAUX + 1, LARGEUR_LIGNE)


def ablations_de(traits) -> frozenset:
    """Les ablations d'un jeu de traits (« ablation:sans_traits » → « sans_traits »)."""
    return frozenset(t.split(":", 1)[1] for t in traits if t.startswith("ablation:"))


def ablater_lignes(lignes, ablations: frozenset):
    """Les lignes (un tableau numpy [N, LARGEUR_LIGNE], ou une ligne en liste) après les ablations ; rend un nouveau tableau (ou liste)."""
    import numpy as np
    if not ablations:
        return lignes
    liste = isinstance(lignes, list)
    x = np.array([lignes] if liste else lignes, dtype=np.int64, copy=True)
    if x.ndim == 2 and x.shape[0]:
        if "sans_traits" in ablations:
            noeud = np.isin(x[:, 0], GENRES_DE_NOEUD)
            x[noeud, 3:1 + SYMBOLES_PAR_ELEMENT] = 0                       # symboles 2 et 3 : sorte du but, verdict
            x[noeud, 1 + SYMBOLES_PAR_ELEMENT + 2:1 + SYMBOLES_PAR_ELEMENT + CATEGORIES] = 0   # catégories 2 à 11
            x[noeud, C_DRAPEAUX] &= DRAPEAUX_STRUCTURELS
        if "sans_noms" in ablations:
            j = x[:, C_JETONS]
            j[j > 0] = 1
            x[:, C_JETONS] = j
    if liste:
        return [int(v) for v in x[0]]
    return x.astype(lignes.dtype) if hasattr(lignes, "dtype") else x


def nom_du_but(nom: str | None, valeurs: list[str]) -> int:
    """Le trait « nom du but » d'un nœud (catégorie 10 de sa ligne, PLAN-REFLEXION §15) : son nom est-il une valeur du but du cadre
    courant ? 0 : non ; 1 + 2k : le nom EST la k-ième valeur (« debut » et `premier=debut`) ; 2 + 2k : le nom la porte comme mot de tête
    ou de fin séparé par « _ » (« texte_source » et `premier=texte`, la règle de `recherche.va_avec`). Ce que l'ordre des arguments
    demande de lire (« l'argument au rang 1 porte-t-il le nom du second paramètre ? »), sans comparer des jetons entre deux éléments."""
    if not nom:
        return 0
    for k, x in enumerate(valeurs[:8]):
        if nom == x:
            return 1 + 2 * k
    for k, x in enumerate(valeurs[:8]):
        if nom.endswith("_" + x) or nom.startswith(x + "_"):
            return 2 + 2 * k
    return 0


def sorte_d_une_action(action: str) -> str:
    """« <op> créer … » → « op:créer » ; « lire #3 » → « lire »."""
    if action.startswith("<op>"):
        mots = action.split()
        return "op:" + (mots[1] if len(mots) > 1 else "?")
    return action.split(None, 1)[0] if action else ""


# ═══════════════════════════════ la grammaire des actions ═══════════════════════════════

@dataclass
class Candidat:
    """Un choix possible à une décision : sa clé (ce qu'il veut dire), ce que le réseau en voit (un élément de l'état, un symbole, un
    rang, un nœud hors de l'état), et ce qu'il écrit dans l'action."""
    cle: tuple
    element: int = -1
    symbole: str | None = None
    rang: int = 0
    noeud_hors: int | None = None      # un nœud qui n'est pas un élément (une partie à ouvrir) : sa ligne est calculée à part
    role_hors: str = ""
    texte: str | None = None
    ligne_hors: list[int] | None = None   # une ligne déjà calculée pour un candidat hors de l'état (une valeur typée, `code_typee.py`)

    def hors(self, etat: "Etat") -> list[int] | None:
        """La ligne d'un candidat qui n'est pas un élément de l'état (rien s'il en est un)."""
        if self.ligne_hors is not None:
            return self.ligne_hors
        if self.noeud_hors is not None:
            return etat.ligne_de_noeud(self.noeud_hors, role=self.role_hors)
        return None


@dataclass
class Decision:
    sorte: str
    candidats: list[Candidat]
    contexte: str | None = None        # un symbole qui précise la décision (la clé dont on choisit la valeur, le rôle dont on choisit le nœud)


_BLANC = re.compile(r"\s")          # `str.isspace` et `\s` (motif en str) suivent la même table Unicode


def champs_du_gabarit(gabarit: str) -> list[str]:
    return [f for _, f, _, _ in string.Formatter().parse(gabarit) if f and f != "repère"]


class Constructeur:
    """La machine qui fait une action choix par choix (voir l'en-tête). Elle lit l'environnement (le masque `permis`, la grammaire de
    `schéma:python`, les sous-buts de `schéma:réflexion`, les parties des nœuds) et l'état ; elle ne propose que des choix permis, et
    chaque suite de choix finit sur une action complète.

    Utilisation : `sortes_permises()` ; `commencer(sorte)` ; tant que `decision()` n'est pas rien : `choisir(i)` ; `texte()`.
    """

    def __init__(self, env, etat: Etat):
        self.env, self.etat = env, etat
        self.permis = etat.obs["permis"]
        self.g = env.grammaire
        self.v = etat.v
        self._index = {e["repère"]: k for k, e in enumerate(etat.obs["éléments"])}
        # gardés le temps du pas (l'état ne change pas entre les décisions) : la première décision de chaque sorte (calculée par
        # `sortes_permises`, reprise par `commencer`), les cibles de chaque rôle, les valeurs proposées
        self._premieres: dict[str, Decision | None] = {}
        self._cibles: dict[str, list[Candidat]] = {}
        self._valeurs_communes: list[Candidat] | None = None
        self._decision_courante: Decision | None = None
        self._decision_a_jour = False

    # ── les sortes ──
    def sortes_permises(self) -> list[str]:
        from reflexion.lecture import SORTES_DU_PILOTE, masque_des_sortes
        masque = masque_des_sortes(self.permis)
        sortie = []
        for s, ok in zip(SORTES_DU_PILOTE, masque):
            if not ok or s in SORTES_EXCLUES or s not in SORTES_CONNUES:
                continue
            self.commencer(s)
            if self._premiere_decision_possible():
                sortie.append(s)
            self._premieres[s] = self._decision_courante
        return sortie

    def _premiere_decision_possible(self) -> bool:
        d = self.decision()
        return d is None or bool(d.candidats)

    def commencer(self, sorte: str) -> None:
        self.sorte = sorte
        self.choix: list[Candidat] = []
        self.etat_machine: dict = {"phase": 0}
        self._decision = None
        self._decision_a_jour = sorte in self._premieres
        self._decision_courante = self._premieres.get(sorte)

    # ── les listes ──
    def element_du_permis(self, k: int) -> int:
        """L'indice dans l'état d'un indice d'élément du masque (les deux suivent l'ordre de la fenêtre)."""
        return k

    def candidat_noeud(self, n: int) -> Candidat:
        e = self.etat.index_du_noeud.get(n, -1)
        return Candidat(("noeud", n), element=e, noeud_hors=None if e >= 0 else n)

    def noeuds_du_permis(self, indices) -> list[Candidat]:
        return [self.candidat_noeud(self.etat.visibles[k]) for k in indices if k < len(self.etat.visibles)]

    def calques_visibles(self) -> list[Candidat]:
        return self.noeuds_du_permis(self.permis.get("chercher", []))

    def valeurs(self, cle: str) -> list[Candidat]:
        """Les valeurs qu'un attribut ou un argument peut prendre : les valeurs des buts de la pile, les noms des nœuds de la fenêtre,
        les valeurs connues de cette clé (le vocabulaire du train). Plusieurs candidats peuvent porter le même texte (« False » du but et
        « False » connu) : la démonstration les vise tous."""
        sortie = [Candidat(("valeur", texte), element=k, texte=texte) for _, texte, k in self.etat.valeurs]
        for texte in self.v.constantes.get(cle, []):
            sortie.append(Candidat(("valeur", texte), symbole=f"val:{cle}={texte}", texte=texte))
        sortie += self._valeurs_des_visibles()
        return sortie[:CANDIDATS_MAX]

    def _valeurs_des_visibles(self) -> list[Candidat]:
        """Les noms des nœuds de la fenêtre, puis leurs attributs (recopier `module_résolu=…`) : la partie de `valeurs` qui ne dépend
        pas de la clé, calculée une fois par pas."""
        if self._valeurs_communes is None:
            from code_python.convention import valeur_en_texte
            sortie = []
            for k, n in enumerate(self.etat.visibles):
                nom = self.etat.lu(n)[6]
                if nom:
                    texte = valeur_en_texte(nom)
                    sortie.append(Candidat(("valeur", texte), element=k, symbole="mot:nom", texte=texte))
            for k, n in enumerate(self.etat.visibles):
                for a, x in self.attributs(n):
                    texte = valeur_en_texte(x)
                    sortie.append(Candidat(("valeur", texte), element=k, symbole=f"attr:{a}", texte=texte))
                if len(sortie) >= CANDIDATS_MAX:
                    break
            self._valeurs_communes = sortie
        return self._valeurs_communes

    def valeurs_d_un_mot(self, cle: str) -> list[Candidat]:
        """Les valeurs qu'une action séparée par des blancs peut porter (`chercher NOM in #c`, `ouvrir_sous_tâche … clé=valeur`, `membres
        #c type clé=valeur`) : sans blanc. Une valeur à blanc y est illisible (6 actions mal formées sur les commits, le 28 octobre à 08 h :
        `chercher "Entités : fusion des noms…" in #2` → « action illisible ») ; dans un `<op>`, une valeur entre guillemets est lue entière."""
        return [c for c in self.valeurs(cle) if c.texte is not None and not _BLANC.search(c.texte)]

    def attributs(self, n: int) -> list[tuple[str, str]]:
        """Les attributs d'un nœud (`env.attributs`) ; ceux d'un nœud de la base ne changent jamais (une écriture crée un nœud neuf) :
        gardés pour toute la tâche (`caches_du_pilote`), ceux d'un nœud neuf le temps du pas."""
        if not hasattr(self, "_attributs"):
            self._attributs = {}
        if n in self._attributs:
            return self._attributs[n]
        caches = caches_du_pilote(self.env)
        base = not self.etat.lu(n)[0] and n < caches["seuil"]
        garde = caches.setdefault("attributs", {}) if base else self._attributs
        if n not in garde:
            try:
                garde[n] = self.env.attributs(n)
            except Exception:  # noqa: BLE001
                garde[n] = []
        self._attributs[n] = garde[n]
        return garde[n]

    def parties_de(self, n: int) -> list[tuple[str, int]]:
        """Les parties d'un nœud vues par la version (gardées le temps du pas : la version ne change pas entre deux décisions)."""
        if not hasattr(self, "_parties"):
            self._parties = {}
        if n not in self._parties:
            try:
                self._parties[n] = self.env.parties(n)
            except Exception:  # noqa: BLE001
                self._parties[n] = []
        return self._parties[n]

    # ── la décision suivante ──
    def decision(self) -> Decision | None:
        """La décision à prendre maintenant, ou rien si l'action est complète. Calculée une fois par position de l'action (`choisir`
        la relit)."""
        if not self._decision_a_jour:
            self._decision_courante = self._calculer_decision()
            self._decision_a_jour = True
        return self._decision_courante

    def _calculer_decision(self) -> Decision | None:
        m, s, env, p = self.etat_machine, self.sorte, self.env, self.permis
        ph = m["phase"]
        if s in ("essayer", "rembobiner", "lancer_tests"):
            return None
        if s == "rendre":
            if ph == 0:
                verdicts = ["fait", "échec"] + (["lu", "non_lu"] if self._rendre_lu() else [])
                return Decision("verdict", [Candidat(("verdict", v), symbole=f"mot:{v}", texte=v) for v in verdicts])
            return None
        if s == "lire":
            if ph == 0:
                cands = self.noeuds_du_permis(p.get("lire", []))
                neufs = neufs_par_nom(env)
                for nom in p.get("lire_neuf", []):
                    x = neufs.get(nom)
                    if x is not None and x not in self.etat.visibles:
                        cands.append(self.candidat_noeud(x))
                return Decision("cible", cands)
            if ph == 1:
                n = self.choix[0].cle[1]
                k = self._index.get(f"#{n}")
                if k is None or (k not in p.get("lire_partie_de", []) and str(k) not in p.get("lire_partie", {})
                                 and k not in p.get("lire_partie", {})):
                    return None
                cands = [Candidat(("fin",), symbole="mot:FIN")]
                for role, x in self.parties_de(n):
                    base, rang = role_et_rang(role)
                    c = self.candidat_noeud(x)
                    cands.append(Candidat(("partie", role), element=c.element, noeud_hors=c.noeud_hors, symbole=f"rôle:{base}", rang=rang,
                                          role_hors=role))
                return Decision("partie_lue", cands[:CANDIDATS_MAX])
            return None
        if s in ("appelants", "lecteurs"):
            if ph == 0:
                return Decision("cible", self.noeuds_du_permis(p.get(s, [])))
            if ph == 1:
                mots = ["SEUL", "in", "fichiers" if s == "appelants" else "portées"]
                return Decision("mode", [Candidat(("mode", x), symbole=f"mot:{x}") for x in mots])
            if ph == 2 and self.choix[1].cle[1] == "in":
                return Decision("calque", self.calques_visibles())
            return None
        if s == "appelés":
            return Decision("cible", self.noeuds_du_permis(p.get("appelés", []))) if ph == 0 else None
        if s == "membres":
            membres = p.get("membres", {})
            if ph == 0:
                return Decision("calque", self.noeuds_du_permis([int(k) for k in membres]))
            if ph == 1:
                k = self._index[f"#{self.choix[0].cle[1]}"]
                return Decision("type", [Candidat(("type", t), symbole=f"type:{t}") for t in membres.get(k, membres.get(str(k), []))])
            if ph == 2:
                type_ = self.choix[1].cle[1]
                cles = [r.removeprefix("attribut:") for r in self.g.roles.get(type_, {}) if r.startswith("attribut:")]
                return Decision("clé", [Candidat(("fin",), symbole="mot:FIN")]
                                + [Candidat(("attr", c), symbole=f"attr:{c}") for c in cles if c not in m.get("cles", [])
                                   and self.valeurs_d_un_mot(c)])
            if ph == 3:
                return Decision("valeur", self.valeurs_d_un_mot(m["cle"]), f"attr:{m['cle']}")
            return None
        if s == "chercher":
            if ph == 0:
                return Decision("valeur", self.valeurs_d_un_mot("nom_cherché"), "clé:nom_cherché")
            if ph == 1:
                return Decision("calque", self.calques_visibles())
            return None
        if s == "ouvrir_sous_tâche":
            buts = p.get("ouvrir_sous_tâche", {})
            if ph == 0:
                return Decision("but", [Candidat(("but", b), symbole=f"but:{b}") for b in buts])
            if ph == 1:
                return Decision("cible", self.noeuds_du_permis(buts[self.choix[0].cle[1]]))
            # puis les arguments : une clé (ou FIN), sa valeur
            if ph == 2:
                restantes = [c for c in self._cles_du_sous_but(self.choix[0].cle[1]) if c not in m.get("cles", [])
                             and (c in NOEUDS_DU_BUT or self.valeurs_d_un_mot(c))]
                return Decision("clé", [Candidat(("fin",), symbole="mot:FIN")]
                                + [Candidat(("clé", c), symbole=f"clé:{c}") for c in restantes])
            if ph == 3:
                cle = m["cle"]
                if cle in NOEUDS_DU_BUT:
                    return Decision("noeud", [self.candidat_noeud(n) for n in self.etat.visibles
                                              if self.etat.type_de(n) is not None and not self.etat.lu(n)[0]], f"clé:{cle}")
                return Decision("valeur", self.valeurs_d_un_mot(cle), f"clé:{cle}")
            return None
        if s.startswith("op:"):
            return self._decision_op(s[3:])
        return None

    def _rendre_lu(self) -> bool:
        from reflexion import environnement as E
        return "lu" in getattr(E, "VERDICTS_DE_RENDU", ())

    def _cles_du_sous_but(self, sorte: str) -> list[str]:
        """Les arguments qu'un sous-but peut recevoir : les champs de son gabarit (BUTS) et les arguments du cadre courant."""
        from reflexion.environnement import BUTS, ROLES
        cles = champs_du_gabarit(BUTS.get(sorte, ""))
        for c in self.env.cadre.args:
            if c in ROLES and c not in cles and c not in ("cible", "sorte"):
                cles.append(c)
        return cles

    def _decision_op(self, verbe: str) -> Decision | None:
        m, env, p, g = self.etat_machine, self.env, self.permis, self.g
        ph = m["phase"]
        if verbe in ("créer", "créer_calque"):
            if ph == 0:
                return Decision("calque", [c for c in self.noeuds_du_permis(p.get(verbe, [])) if self.dans_la_version(c.cle[1])])
            calque = self.choix[0].cle[1]
            type_calque = env.type_de(calque)
            if ph == 1:
                types = g.contient.get(type_calque, [])
                if verbe == "créer_calque":
                    calques = {t for t, s in env.t.sortes_de_type.items() if s == "calque"}
                    types = [t for t in types if t in calques]
                return Decision("type", [Candidat(("type", t), symbole=f"type:{t}") for t in types])
            type_ = self.choix[1].cle[1]
            if verbe == "créer_calque" and ph == 2:
                return Decision("valeur", self.valeurs("nom"), "clé:nom")
            if ph == 3:            # une partie : un rôle, un attribut, ou FIN
                faits = m.setdefault("faits", {})
                cands = [Candidat(("fin",), symbole="mot:FIN")]
                if len(m.get("parties", [])) + len(m.get("attributs", [])) >= PARTIES_MAX:
                    return Decision("partie", cands)
                if verbe == "créer":
                    for role, regle in g.roles.get(type_, {}).items():
                        if role.startswith("attribut:"):
                            continue
                        if regle["au_plus"] is not None and faits.get(role, 0) >= regle["au_plus"]:
                            continue
                        if not self._cibles_du_role(role):
                            continue
                        cands.append(Candidat(("rôle", role), symbole=f"rôle:{role}", rang=faits.get(role, 0) + 1 if regle["ordonné"] else 0))
                cles = [r.removeprefix("attribut:") for r in g.roles.get(type_, {}) if r.startswith("attribut:")]
                if verbe == "créer_calque":
                    cles += [c for c in self.v.attributs_de_calque.get(type_, []) if c not in cles]
                for cle in cles:
                    if cle in m.setdefault("attributs", []) or (verbe == "créer_calque" and cle == "nom"):
                        continue
                    if self._attribut_ordonne(type_, cle) and not self._valeurs_d_attribut(type_, cle):
                        continue                    # un attribut ordonné sans valeur en liste possible : pas proposé
                    cands.append(Candidat(("attr", cle), symbole=f"attr:{cle}"))
                return Decision("partie", cands)
            if ph == 4:            # le nœud du rôle choisi
                return Decision("noeud", self._cibles_du_role(m["role"]), f"rôle:{m['role']}")
            if ph == 5:            # la valeur de l'attribut choisi
                return Decision("valeur", self._valeurs_d_attribut(type_, m["attr"]), f"attr:{m['attr']}")
            return None
        if verbe == "lier":
            if ph == 0:                # seules les sources qui ont au moins un rôle dont la cible est visible, et où la version peut écrire
                return Decision("source", [c for c in self.noeuds_du_permis(p.get("lier", []))
                                           if self.dans_la_version(c.cle[1]) and self._roles_a_lier(c.cle[1])])
            de = self.choix[0].cle[1]
            roles = g.roles.get(env.type_de(de), {})
            if ph == 1:
                return Decision("partie", [Candidat(("rôle", r), symbole=f"rôle:{r}") for r in self._roles_a_lier(de)])
            role = self.choix[1].cle[1]
            if ph == 2:            # le rang d'un rôle ordonné : avant une partie présente, ou après la dernière
                rangs = [role_et_rang(r)[1] for r, _ in self.parties_de(de) if role_et_rang(r)[0] == role]
                haut = max(rangs or [0])
                tous = list(range(1, haut + 2))
                if len(tous) > CANDIDATS_MAX - 10:
                    tous = tous[:40] + tous[-(CANDIDATS_MAX - 50):]
                return Decision("rang", [Candidat(("rang", r), symbole="mot:après" if r == haut + 1 else "mot:FIN" if r == haut else None,
                                                  rang=r if r < 32 else 32 + min(31, haut + 1 - r)) for r in tous], f"rôle:{role}")
            if ph == 3:
                return Decision("noeud", self._cibles_du_role(role), f"rôle:{role}")
            return None
        if verbe == "délier":
            if ph == 0:            # les sources où la version peut écrire, et qui gardent au moins un lien à retirer
                cands = self.noeuds_du_permis([int(k) for k in p.get("délier", {})])
                return Decision("source", [c for c in cands if self.dans_la_version(c.cle[1]) and self._liens_a_delier(c.cle[1])])
            de = self.choix[0].cle[1]
            if ph == 1:
                cands = []
                for role, j in self._liens_a_delier(de):
                    base, rang = role_et_rang(role)
                    cands.append(Candidat(("lien", role, self.etat.visibles[j]), element=j, symbole=f"rôle:{base}", rang=rang))
                return Decision("lien", cands)
            return None
        if verbe == "remplacer":
            if ph == 0:
                return Decision("source", [c for c in self.noeuds_du_permis([int(k) for k in p.get("remplacer", {})])
                                           if self.dans_la_version(c.cle[1])])
            ancien = self.choix[0].cle[1]
            k = self._index[f"#{ancien}"]
            if ph == 1:
                return Decision("nouveau", self.noeuds_du_permis(p["remplacer"].get(k, p["remplacer"].get(str(k), []))))
            return None
        if verbe == "copier":
            if ph == 0:
                return Decision("source", self.noeuds_du_permis(p.get("copier", [])))
            source = self.choix[0].cle[1]
            type_ = env.type_de(source)
            roles = g.roles.get(type_, {})
            if ph == 1:            # un changement (remplacer, insérer, retirer une partie ; changer un attribut) ou FIN
                presents = self._rangs_de_copie(source)
                cands = [Candidat(("fin",), symbole="mot:FIN")]
                if len(m.get("changements", [])) + len(m.get("attributs", [])) >= PARTIES_MAX:
                    return Decision("changement", cands)
                for role, regle in roles.items():
                    if role.startswith("attribut:") or not self._cibles_du_role(role):
                        continue
                    cands.append(Candidat(("changer", "=", role), symbole=f"rôle:{role}", rang=1))
                    if regle["ordonné"]:
                        cands.append(Candidat(("changer", "+", role), symbole=f"rôle:{role}", rang=2))
                    if presents.get(role, 0):
                        cands.append(Candidat(("changer", "-", role), symbole=f"rôle:{role}", rang=3))
                for r, regle in roles.items():
                    if not r.startswith("attribut:"):
                        continue
                    cle = r.removeprefix("attribut:")
                    # un attribut ordonné (`opérateurs` d'une comparaison) se change valeur par valeur, par son rang : `opérateurs#1="<="`
                    for k in ([f"{cle}#{i}" for i in range(1, RANGS_D_ATTRIBUT + 1)] if regle.get("ordonné") else [cle]):
                        if k not in m.get("attributs", []):
                            cands.append(Candidat(("attr", k), symbole=f"attr:{cle}", rang=role_et_rang(k)[1]))
                return Decision("changement", cands)
            if ph == 2:            # le rang d'une partie ordonnée
                n = self._rangs_de_copie(source).get(m["role"], 0)
                haut = n if m["mode"] == "-" else n + 1
                return Decision("rang", [Candidat(("rang", r), symbole="mot:après" if r == n + 1 else None, rang=min(r, 63))
                                         for r in range(1, haut + 1)][-CANDIDATS_MAX:], f"rôle:{m['role']}")
            if ph == 3:
                return Decision("noeud", self._cibles_du_role(m["role"]), f"rôle:{m['role']}")
            if ph == 4:
                return Decision("valeur", self._valeurs_de_copie(source, m["attr"]), f"attr:{m['attr']}")
            return None
        if verbe == "renommer":
            if ph == 0:
                return Decision("source", [c for c in self.noeuds_du_permis(p.get("renommer", [])) if self.dans_la_version(c.cle[1])])
            if ph == 1:
                return Decision("valeur", self.valeurs("nom_neuf"), "clé:nom_neuf")
            return None
        return None

    def _valeurs_de_copie(self, source: int, attr: str) -> list[Candidat]:
        """Les valeurs d'un attribut changé dans une copie ; avec le trait `valeur_actuelle` (PLAN-REFLEXION §15.8), un candidat égal à la
        valeur que la source porte déjà pour cette clé est marqué (son rang vaut 1 : recopier la valeur actuelle ne change rien — sur la
        faute, le pilote écrivait la valeur ACTUELLE dans 8 % des inversions)."""
        valeurs = self.valeurs(attr)
        if "valeur_actuelle" not in self.etat.traits or "sans_traits" in self.etat.ablations:
            return valeurs
        from code_python.convention import valeur_en_texte
        cle = attr.partition("#")[0]
        # la valeur en place sous ses deux écritures : `valeur_en_texte("3")` donne `"3"` (du JSON : la chaîne se relit comme un nombre) alors
        # qu'un candidat typé de littéral porte `3` — jusqu'au 2 novembre 2026, le trait ne marquait jamais la valeur actuelle d'un littéral
        # entier (F3 : constante 0 / 67, « il écrit la valeur actuelle » ; F2 : 89 fichiers de CommitPackFT rendus identiques à l'avant)
        actuelles = {valeur_en_texte(x) for a, x in self.attributs(source) if a == cle} | {str(x) for a, x in self.attributs(source) if a == cle}
        if not actuelles:
            return valeurs
        return [Candidat(c.cle, c.element, c.symbole, 1, c.noeud_hors, c.role_hors, c.texte, c.ligne_hors)
                if c.texte in actuelles and c.rang == 0 else c for c in valeurs]

    def _attribut_ordonne(self, type_: str, cle: str) -> bool:
        return bool(self.g.roles.get(type_, {}).get(f"attribut:{cle}", {}).get("ordonné"))

    def _valeurs_d_attribut(self, type_: str, cle: str) -> list[Candidat]:
        """Les valeurs d'un attribut ; pour un attribut ordonné (« opérateurs » d'une comparaison : takalaya demande un rang), seulement
        les valeurs en liste (`["=="]`) — une valeur seule y est refusée (7 refus de la première boucle fermée)."""
        valeurs = self.valeurs(cle)
        if self._attribut_ordonne(type_, cle):
            valeurs = [c for c in valeurs if (c.texte or "").startswith("[")]
        return valeurs

    def _rangs_de_copie(self, source: int) -> dict[str, int]:
        """Le nombre de parties de chaque rôle de la copie en cours : celles de la source, plus les insertions, moins les retraits déjà
        choisis."""
        n: dict[str, int] = {}
        for role, _ in self.parties_de(source):
            base = role_et_rang(role)[0]
            n[base] = n.get(base, 0) + 1
        for mode, role, rang, _ in self.etat_machine.get("changements", []):
            if mode == "+" or (mode == "=" and rang is not None and rang > n.get(role, 0)) or (mode == "=" and rang is None and not n.get(role)):
                n[role] = n.get(role, 0) + 1
            elif mode == "-":
                n[role] = n.get(role, 0) - 1
        return n

    def _roles_a_lier(self, de: int) -> list[str]:
        """Les rôles qu'un `lier` peut encore ajouter à ce nœud : ceux du type, hors attributs, qui ont une cible visible et qui ne sont pas
        déjà à `au_plus` parties (« le type fonction accepte le rôle nom 1 fois au plus » : 21 refus sur Cortex, 23 sur les tâches fabriquées)."""
        roles = self.g.roles.get(self.env.type_de(de), {})
        pleins = self._roles_pleins(de, roles)
        return [r for r in roles if not r.startswith("attribut:") and r not in pleins and self._cibles_du_role(r)]

    def _roles_pleins(self, de: int, roles: dict) -> set[str]:
        """Les rôles de ce nœud dont la règle `au_plus` est atteinte par ses parties actuelles (`nom` d'une fonction déjà nommée)."""
        comptes: dict[str, int] = {}
        for r, _ in self.parties_de(de):
            base = role_et_rang(r)[0]
            comptes[base] = comptes.get(base, 0) + 1
        return {r for r, regle in roles.items() if regle.get("au_plus") is not None and comptes.get(r, 0) >= regle["au_plus"]}

    def _liens_a_delier(self, de: int) -> list:
        """Les liens (rôle, indice d'élément) qu'un `délier` peut retirer de ce nœud : ceux du masque dont la cible est dans le sous-arbre où la
        version est posée (takalaya refuse les autres : 1 511 `délier` refusés en F2)."""
        p = self.permis
        k = self._index.get(f"#{de}")
        if k is None:
            return []
        liens = p["délier"].get(k, p["délier"].get(str(k), []))
        return [(role, j) for role, j in liens if j < len(self.etat.visibles) and self.dans_la_version(self.etat.visibles[j])]

    def dans_la_version(self, n: int) -> bool:
        """Le nœud est-il dans le sous-arbre du calque où la version du code est posée (`monde.attache` : le fichier d'un commit) ? Takalaya
        refuse toute écriture ailleurs (D69 : « #n est hors du sous-arbre du calque #c, où la version est posée ») ; un nœud neuf y est par
        construction ; un nœud de la base y est s'il y est rangé ou si son fichier y est. Gardé pour toute la tâche."""
        env = self.env
        attache = getattr(getattr(env, "monde", None), "attache", None)
        if attache is None or n == attache or env.est_neuf(n):
            return True
        cache = caches_du_pilote(env).setdefault("dans_la_version", {})
        if n not in cache:
            try:
                dedans = bool(env.m.is_in_calque(n, attache))
                if not dedans:
                    fichier = self.etat.lu(n)[8]
                    dedans = fichier is not None and (fichier == attache or bool(env.m.is_in_calque(fichier, attache)))
            except Exception:  # noqa: BLE001 — un module sans `is_in_calque`, une notion : on laisse l'environnement juger
                dedans = True
            cache[n] = dedans
        return cache[n]

    def _cibles_du_role(self, role: str) -> list[Candidat]:
        """Les éléments visibles qu'un rôle peut viser : ceux dont le type est dans sa règle `vers` (tout nœud typé s'il n'en a pas), moins
        les nœuds déjà placés dans l'action en cours (le même nœud deux fois — `mot_clé#1:$4 mot_clé#2:$4` — n'est dans aucune
        démonstration ; correctif « masque » du 1ᵉʳ novembre, PLAN-REFLEXION §15.7, reporté ici)."""
        if role not in self._cibles:
            vers = self.g.vers.get(role)
            sortie = []
            for n in self.etat.visibles:
                t = self.etat.type_de(n)
                if t is None or (vers is not None and t not in vers):
                    continue
                sortie.append(self.candidat_noeud(n))
            self._cibles[role] = sortie[:CANDIDATS_MAX]
        pris = {c.cle[1] for c in self.choix if c.cle and c.cle[0] == "noeud"}
        return [c for c in self._cibles[role] if c.cle[1] not in pris] if pris else self._cibles[role]

    # ── avancer ──
    def choisir(self, i: int) -> None:
        d = self._derniere = self.decision()
        c = d.candidats[i]
        self.choix.append(c)
        self._decision_a_jour = False
        m = self.etat_machine
        s = self.sorte
        if s == "ouvrir_sous_tâche":
            if m["phase"] == 2:
                if c.cle[0] == "fin":
                    m["phase"] = 4
                else:
                    m["cle"] = c.cle[1]
                    m.setdefault("cles", []).append(c.cle[1])
                    m["phase"] = 3
                return
            if m["phase"] == 3:
                m.setdefault("valeurs", []).append((m["cle"], c))
                m["phase"] = 2
                return
            m["phase"] += 1
            return
        if s == "membres":
            if m["phase"] == 2:
                if c.cle[0] == "fin":
                    m["phase"] = 4
                else:
                    m["cle"] = c.cle[1]
                    m.setdefault("cles", []).append(c.cle[1])
                    m["phase"] = 3
                return
            if m["phase"] == 3:
                m.setdefault("valeurs", []).append((m["cle"], c))
                m["phase"] = 2
                return
            m["phase"] += 1
            return
        if s == "op:copier":
            if m["phase"] == 0:
                m["phase"] = 1
                return
            if m["phase"] == 1:
                if c.cle[0] == "fin":
                    m["phase"] = 5
                elif c.cle[0] == "attr":
                    m["attr"] = c.cle[1]
                    m.setdefault("attributs", []).append(c.cle[1])
                    m["phase"] = 4
                else:
                    _, m["mode"], m["role"] = c.cle
                    ordonne = self.g.roles.get(self.env.type_de(self.choix[0].cle[1]), {}).get(m["role"], {}).get("ordonné")
                    m["rang"] = None
                    m["phase"] = 2 if ordonne else 3
                    if not ordonne and m["mode"] == "-":
                        m.setdefault("changements", []).append(("-", m["role"], None, None))
                        m["phase"] = 1
                return
            if m["phase"] == 2:
                m["rang"] = c.cle[1]
                if m["mode"] == "-":
                    m.setdefault("changements", []).append(("-", m["role"], m["rang"], None))
                    m["phase"] = 1
                else:
                    m["phase"] = 3
                return
            if m["phase"] == 3:
                m.setdefault("changements", []).append((m["mode"], m["role"], m["rang"], c))
                m["phase"] = 1
                return
            if m["phase"] == 4:
                m.setdefault("valeurs", []).append((m["attr"], c))
                m["phase"] = 1
                return
        if s == "op:lier" and m["phase"] == 1 and not self.g.roles.get(self.env.type_de(self.choix[0].cle[1]), {}).get(
                c.cle[1], {}).get("ordonné"):
            m["phase"] = 3                           # un rôle sans rang (`nom`) : le nœud tout de suite
            return
        if s in ("op:créer", "op:créer_calque"):
            if m["phase"] in (0, 1):
                m["phase"] += 1 if not (s == "op:créer" and m["phase"] == 1) else 2
                return
            if m["phase"] == 2:                      # le nom d'un calque neuf
                m["nom"] = c
                m["phase"] = 3
                return
            if m["phase"] == 3:
                if c.cle[0] == "fin":
                    m["phase"] = 6
                elif c.cle[0] == "rôle":
                    m["role"], m["rang"] = c.cle[1], c.rang
                    m["phase"] = 4
                else:
                    m["attr"] = c.cle[1]
                    m.setdefault("attributs", []).append(c.cle[1])
                    m["phase"] = 5
                return
            if m["phase"] == 4:
                role = m["role"] + (f"#{m['rang']}" if m["rang"] else "")
                m.setdefault("parties", []).append((role, c))
                m.setdefault("faits", {})[m["role"]] = m["faits"].get(m["role"], 0) + 1
                m["phase"] = 3
                return
            if m["phase"] == 5:
                m.setdefault("valeurs", []).append((m["attr"], c))
                m["phase"] = 3
                return
        m["phase"] += 1

    # ── l'action écrite ──
    def reference(self, n: int) -> str:
        nom = nom_du_neuf(self.env, n)
        return nom if nom is not None else f"#{n}"

    def nom_neuf(self) -> str:
        """Le nom du prochain nœud neuf : un de plus que le plus grand des noms en cours (un essai jeté rend ses noms)."""
        return "$" + str(1 + max([int(k[1:]) for k in self.env.neufs] + [0]))

    def texte(self) -> str:
        s, c, m = self.sorte, self.choix, self.etat_machine
        ref = lambda x: self.reference(x.cle[1])  # noqa: E731
        if s in ("essayer", "rembobiner", "lancer_tests"):
            return s
        if s == "rendre":
            return f"rendre {c[0].cle[1]}"
        if s == "lire":
            nom = nom_du_neuf(self.env, c[0].cle[1])
            if nom is not None and c[0].element >= len(self.etat.visibles):
                texte = f"lire {nom}"
            else:
                texte = f"lire #{c[0].cle[1]}"
            if len(c) > 1 and c[1].cle[0] == "partie":
                texte += f" {c[1].cle[1]}"
            return texte
        if s in ("appelants", "lecteurs"):
            texte = f"{s} #{c[0].cle[1]}"
            if c[1].cle[1] == "in":
                texte += f" in {ref(c[2])}"
            elif c[1].cle[1] != "SEUL":
                texte += f" {c[1].cle[1]}"
            return texte
        if s == "chercher":
            return f"chercher {c[0].texte} in {ref(c[1])}"
        if s == "appelés":
            return f"appelés #{c[0].cle[1]}"
        if s == "membres":
            return " ".join([f"membres {ref(c[0])} {c[1].cle[1]}"] + [f"{k}={x.texte}" for k, x in m.get("valeurs", [])])
        if s == "ouvrir_sous_tâche":
            morceaux = [f"ouvrir_sous_tâche {c[0].cle[1]} #{c[1].cle[1]}"]
            for cle, x in m.get("valeurs", []):
                morceaux.append(f"{cle}={ref(x) if x.cle[0] == 'noeud' else x.texte}")
            return " ".join(morceaux)
        from code_python.convention import ecrire_op, texte_en_valeur
        verbe = s[3:]
        if verbe == "créer":
            o = {"op": "créer", "id": self.nom_neuf(), "type": c[1].cle[1], "calque": ref(c[0]),
                 "parties": [(r, ref(x)) for r, x in m.get("parties", [])],
                 "attributs": {k: texte_en_valeur(x.texte) for k, x in m.get("valeurs", [])}}
            return ecrire_op(o)
        if verbe == "créer_calque":
            o = {"op": "créer_calque", "id": self.nom_neuf(), "type": c[1].cle[1], "parent": ref(c[0]), "nom": texte_en_valeur(m["nom"].texte),
                 "attributs": {k: texte_en_valeur(x.texte) for k, x in m.get("valeurs", [])}}
            return ecrire_op(o)
        if verbe == "lier":
            role = c[1].cle[1] + (f"#{c[2].cle[1]}" if len(c) == 4 else "")
            return ecrire_op({"op": "lier", "de": ref(c[0]), "rôle": role, "vers": ref(c[-1])})
        if verbe == "délier":
            return ecrire_op({"op": "délier", "de": ref(c[0]), "rôle": c[1].cle[1], "vers": self.reference(c[1].cle[2])})
        if verbe == "remplacer":
            return ecrire_op({"op": "remplacer", "ancien": ref(c[0]), "nouveau": ref(c[1])})
        if verbe == "copier":
            morceaux = ["copier", self.nom_neuf(), ref(c[0])]
            for mode, role, rang, x in m.get("changements", []):
                r = role + (f"#{rang}" if rang is not None else "")
                morceaux.append(f"-{r}" if mode == "-" else f"{'+' if mode == '+' else ''}{r}:{ref(x)}")
            from code_python.convention import valeur_en_texte
            morceaux += [f"{k}={x.texte}" for k, x in m.get("valeurs", [])]
            return "<op> " + " ".join(morceaux) + " </op>"
        if verbe == "renommer":
            return ecrire_op({"op": "renommer", "id": self.nom_neuf(), "nœud": ref(c[0]), "nom": texte_en_valeur(c[1].texte)})
        raise ValueError(f"sorte inconnue : {s}")


# ═══════════════════════════════ une action du solveur, lue en clés ═══════════════════════════════

def cles_de_l_action(env, action: str) -> tuple[str, list[tuple]]:
    """L'action d'un solveur en (sorte, clés dans l'ordre des décisions du `Constructeur`) — la démonstration en choix.

    Exemple : `<op> créer $4 argument_nommé dans=#6347 valeur:$3 nom=strict </op>` → (« op:créer », [("noeud", 6347),
    ("type", "argument_nommé"), ("rôle", "valeur"), ("noeud", 490167), ("attr", "nom"), ("valeur", "strict"), ("fin",)]).
    """
    from code_python.convention import lire_op, valeur_en_texte
    sorte = sorte_d_une_action(action)
    mots = action.split()
    noeud = lambda rep: ("noeud", env.noeud_du_repere(rep) if isinstance(rep, str) else rep)  # noqa: E731
    if sorte in ("essayer", "rembobiner", "lancer_tests"):
        return sorte, []
    if sorte == "rendre":
        return sorte, [("verdict", mots[1] if len(mots) > 1 else "fait")]
    if sorte == "noter":                                   # PLAN-FUSION F3 (`code_graphe_erreurs.ConstructeurErreurs`)
        from pilote.code_graphe_erreurs import cles_de_noter
        return sorte, cles_de_noter(env, action)
    if sorte == "lire":
        cles = [noeud(mots[1])]
        cles.append(("partie", mots[2]) if len(mots) > 2 else ("fin",))
        return sorte, cles
    if sorte in ("appelants", "lecteurs"):
        cles = [noeud(mots[1])]
        if "in" in mots:
            cles += [("mode", "in"), noeud(mots[mots.index("in") + 1])]
        elif len(mots) > 2:
            cles.append(("mode", mots[2]))
        else:
            cles.append(("mode", "SEUL"))
        return sorte, cles
    if sorte == "chercher":
        return sorte, [("valeur", mots[1]), noeud(mots[3])]
    if sorte == "appelés":
        return sorte, [noeud(mots[1])]
    if sorte == "membres":
        cles = [noeud(mots[1]), ("type", mots[2])]
        for mot in mots[3:]:
            k, _, v = mot.partition("=")
            cles += [("attr", k), ("valeur", v)]
        return sorte, cles + [("fin",)]
    if sorte == "op:copier":
        from reflexion.environnement import lire_copie
        o = lire_copie(action)
        cles = [noeud(o["source"])]
        for mode, role, x in o["changements"]:
            base, _, rang = role.partition("#")
            cles.append(("changer", mode, base))
            if rang.isdigit():
                cles.append(("rang", int(rang)))
            if mode != "-":
                cles.append(noeud(x))
        for k, v in o["attributs"].items():
            cles += [("attr", k), ("valeur", valeur_en_texte(v))]
        return sorte, cles + [("fin",)]
    if sorte == "ouvrir_sous_tâche":
        cles = [("but", mots[1]), noeud(mots[2])]
        for mot in mots[3:]:
            cle, _, valeur = mot.partition("=")
            cles.append(("clé", cle))
            cles.append(noeud(valeur) if cle in NOEUDS_DU_BUT else ("valeur", valeur))
        cles.append(("fin",))
        return sorte, cles
    o = lire_op(action)
    verbe = o["op"]
    if verbe == "créer":
        cles = [noeud(o["calque"]), ("type", o["type"])]
        for role, x in o["parties"]:
            cles += [("rôle", role.partition("#")[0]), noeud(x)]
        for cle, v in o.get("attributs", {}).items():
            cles += [("attr", cle), ("valeur", valeur_en_texte(v))]
        return sorte, cles + [("fin",)]
    if verbe == "créer_calque":
        cles = [noeud(o["parent"]), ("type", o["type"]), ("valeur", valeur_en_texte(o["nom"]))]
        for cle, v in o.get("attributs", {}).items():
            cles += [("attr", cle), ("valeur", valeur_en_texte(v))]
        return sorte, cles + [("fin",)]
    if verbe == "lier":
        base, _, rang = o["rôle"].partition("#")
        return sorte, [noeud(o["de"]), ("rôle", base)] + ([("rang", int(rang))] if rang.isdigit() else []) + [noeud(o["vers"])]
    if verbe == "délier":
        return sorte, [noeud(o["de"]), ("lien", o["rôle"], noeud(o["vers"])[1])]
    if verbe == "remplacer":
        return sorte, [noeud(o["ancien"]), noeud(o["nouveau"])]
    if verbe == "renommer":
        return sorte, [noeud(o["nœud"]), ("valeur", valeur_en_texte(o["nom"]))]
    return sorte, [("inconnu", verbe)]


def suivre(constructeur: Constructeur, sorte: str, cles: list[tuple]) -> tuple[list[tuple[Decision, list[int]]], str | None]:
    """Rejoue les clés d'une démonstration dans le constructeur : pour chaque décision, les candidats qui portent la clé (la cible) ;
    rend (décisions et cibles, raison de l'échec ou rien). Une décision optionnelle (la partie d'un `lire`) prend FIN quand les clés
    sont épuisées ; une clé qu'aucun candidat ne porte arrête la lecture (le pas est hors de ce que la grammaire du pilote exprime)."""
    constructeur.commencer(sorte)
    sortie = []
    k = 0
    while (d := constructeur.decision()) is not None:
        cle = cles[k] if k < len(cles) else ("fin",)
        cibles = [i for i, c in enumerate(d.candidats) if c.cle == cle]
        if not cibles:
            return sortie, f"{d.sorte} : {cle[0]} {str(cle[1:])[:60]} absent des {len(d.candidats)} candidats"
        sortie.append((d, cibles))
        constructeur.choisir(cibles[0])
        k += 1
    if k < len(cles) and cles[k:] != [("fin",)]:
        return sortie, f"clés en trop : {cles[k:][:3]}"
    return sortie, None
