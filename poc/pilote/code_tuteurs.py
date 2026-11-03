"""Les tuteurs du code dans le pilote des commits (PLAN-TUTEUR §1 « takalaya propose, le réseau choisit », §5 techniques 3 et 4 ;
PLAN-REFLEXION §28) : la première fois que des tuteurs mesurés sans réseau (G1, G1 b, G3) entrent dans la boucle du pilote à graphe.

De quoi on parle. Le pilote des commits lit le message d'un commit et le fichier d'avant, puis agit (lire une partie, ouvrir une
sous-tâche sur une fonction, copier un nœud avec un changement, remplacer, lier, délier…) ; chaque action est une suite de DÉCISIONS, et
à chaque décision le constructeur (`code_etat.Constructeur`) offre une liste fermée de candidats que le réseau note. Un TUTEUR est une
fonction qui, à un pas, rend une liste d'options avec un score tiré de ce que la base sait. Trois façons de le brancher, une par
tuteur, chacune derrière une option :

1. **L'ordre d'un commit (G1 b, cas 18)** — `ordre_du_tuteur`. Les démonstrations rejouent les opérations de référence d'un commit ; dans
   l'ordre d'origine, une LECTURE d'un nom neuf est souvent créée avant sa DÉFINITION (`créer nom{n, lecture}` avant `créer nom{n,
   écriture}`) : le solveur écrit alors le nom lettre à lettre, et un état intermédiaire lit un nom que rien ne lie. Le tuteur propose un
   tri des opérations (`g1b_code_regles_suite.ordonner` : définition avant lecture, nœud neuf montré complet, corps jamais vidé) ; les
   démonstrations sont refaites dans cet ordre (`code_commits_demonstrations --ordre-tuteur`), le réseau réentraîné dessus. Exemple (le
   petit commit des tests) : `créer $1 nom{m, lecture}` … ; l'ordre ne change rien s'il n'y a pas de nom neuf lu avant d'être défini.

2. **Où modifier (G3, cas 11)** — `PrioriOuModifier`. Au début d'un commit, le tuteur range les PORTÉES du fichier (fonctions et classes de
   premier niveau, plus `<module>` pour le reste) par un score additif de log-rapports de chances compté sur CommitPackFT train (le mot du
   message est le nom d'un nœud de la portée, un littéral du message a la forme d'un littéral de la portée, l'a priori par sorte et
   taille). Aux décisions qui choisissent où aller — la cible d'`ouvrir_sous_tâche` et la partie lue du fichier (`lire #fichier corps#k`)
   — le score du réseau reçoit λ · log(U · p(portée)) (p = la distribution du tuteur sur les U portées : 0 pour une portée moyenne) ; le
   réseau n'est pas réentraîné (produit d'experts, technique 3). Exemple (Cortex, `9de0e41`, `poc/intellect/sans_modele.py`, « Phase 5 :
   questions sans ambiguïté et avec sujet… ») : 5 portées, la classe `Repondeur` reçoit +1,52 · λ, la fonction `evaluer` −1,71 · λ.

3. **Les tuteurs exacts de G1 comme masque** — `MasqueG1` (technique 4, propagation de contraintes : appliquée avant tout score). Les
   candidats qu'une règle exacte exclut sortent du masque :
   - `grammaire` (cas 1, la grammaire de Python au-delà des règles-nœuds) : le `texte` d'un littéral doit se relire comme un littéral
     (` documents,` ou `#  =` ne le sont pas ; un segment de chaîne formatée ne porte ni guillemet, ni accolade, ni fin de ligne) ; un
     `remplacer` garde la sorte de place — le `nom` d'une fonction, d'une classe, d'un paramètre est un `nom` (`def '5'(…)` venait d'un
     littéral mis à cette place), une cible d'affectation est un nom, un attribut, un indice, un n-uplet, une liste ou un étoilé ;
   - `bloc` (cas 18, règle 5) : un `délier` ne vide pas un corps (`try:` sans instruction, `if …:` vide ne compilent pas) ;
   - `lié` (cas 8 a) : un nom LU que rien ne lie dans le fichier, la version ni les natifs lèverait `NameError` : il n'est plus proposé
     (le tuteur de l'import dirait quel import il imposerait ; ici le nom est retiré, pas l'import ajouté) ;
   - `appels` (cas 8 b) : une fonction qui gagne un paramètre impose de revisiter ses appels (les arêtes `appelle`) ; tant qu'un appel
     n'est pas réécrit, `rendre fait` à la racine n'est pas proposé.
   Chaque règle compte ce qu'elle retire (`env.stats_tuteurs`), pour dire si elle a servi.
"""

from __future__ import annotations

import ast
import builtins
import json
import keyword
import math
import re
from collections import Counter
from pathlib import Path

from pilote.code_etat import Candidat, Decision, caches_du_pilote, role_et_rang
from pilote.code_typee import ConstructeurTypee

RACINE_POC = Path(__file__).resolve().parent.parent
TABLES_OU_MODIFIER = RACINE_POC / "data" / "tuteurs" / "g3_code_historique" / "tables11-portée.json"
DECISIONS_DU_PRIORI = ("sous_tâche", "partie_lue", "cible_lue")
REGLES_DU_MASQUE = ("grammaire", "bloc", "lié", "appels")
NATIFS = frozenset(dir(builtins)) | {"__file__", "__name__", "__doc__", "__spec__", "__path__", "__builtins__", "__package__",
                                     "__loader__", "__annotations__", "__dict__", "__class__", "__module__", "__qualname__"}
CONTEXTES_DE_DEFINITION = frozenset({"écriture", "importation", "paramètre", "définition", "capture", "déclaration"})
TYPES_SYMBOLES = ("variable", "paramètre", "fonction", "classe", "nom_importé")
# le nom d'une définition est un identifiant : à ces places, seul un `nom` remplace un `nom`
PLACES_DE_NOM = frozenset({("fonction", "nom"), ("classe", "nom"), ("paramètre", "nom"), ("gestionnaire", "nom"), ("nom_importé", "nom")})
# une cible d'affectation (Store) : un nom, un attribut, un indice, un n-uplet, une liste, un étoilé (`"x" = 1` ne compile pas)
TYPES_DE_CIBLE = frozenset({"nom", "attribut", "accès_indicé", "n_uplet", "liste", "étoilé"})
PLACES_DE_CIBLE = frozenset({("affectation", "cible"), ("affectation_annotée", "cible"), ("affectation_augmentée", "cible"),
                             ("boucle_pour", "cible"), ("clause_pour", "cible"), ("élément_avec", "cible")})
ROLES_DE_BLOC = frozenset({"corps", "sinon", "finalement", "gestionnaire"})
_TABLES: dict | None = None


# ═══════════════════════════════ 1. l'ordre d'un commit (G1 b, cas 18) ═══════════════════════════════

def ordonner_sans_regle_5(ops: list[dict], info: dict) -> list[int] | None:
    """`g1b_code_regles_suite.ordonner` sans la règle (5) (« dans un calque, les `lier` d'un rôle de bloc avant les `délier` ») : les
    `lier` / `délier` d'une même place gardent leur ordre d'origine (`contraintes_d_ordre(ops, None)`), les règles (1) à (4) restent.

    À quoi ça sert : la règle (5) déplace les `lier corps#k` avant les `délier` ; le rang `k` des opérations de référence est celui de
    l'ordre d'origine, et le réseau ne le retrouve plus (imitation du rang d'un `lier corps` : 90,1 % → 36,0 %, rapport §1).
    Exemple : [délier #f corps#1 #9, lier #f corps#1 $2] reste dans cet ordre ; une lecture de `x` neuf passe toujours après sa définition.
    Rend un tri topologique qui garde l'ordre d'origine partout où rien n'oblige (le plus petit indice d'abord) ; rien s'il y a un cycle."""
    import heapq
    from tuteurs.g1b_code_regles_suite import contraintes_d_ordre, est_role_de_bloc
    avant = contraintes_d_ordre(ops, info)
    liers: dict[str, list[int]] = {}
    for i, o in enumerate(ops):
        if o["op"] == "lier" and est_role_de_bloc(o["rôle"]):
            liers.setdefault(str(o["de"]), []).append(i)
    for i, o in enumerate(ops):
        if o["op"] == "délier" and est_role_de_bloc(o["rôle"]):
            for a in liers.get(str(o["de"]), []):
                if a > i:
                    avant[i].discard(a)
    for b, a_s in enumerate(contraintes_d_ordre(ops, None)):
        avant[b] |= a_s
    apres: list[list[int]] = [[] for _ in ops]
    degre = [len(a) for a in avant]
    for b, a_s in enumerate(avant):
        for a in a_s:
            apres[a].append(b)
    tas = [i for i, d in enumerate(degre) if d == 0]
    heapq.heapify(tas)
    sortie = []
    while tas:
        i = heapq.heappop(tas)
        sortie.append(i)
        for b in apres[i]:
            degre[b] -= 1
            if degre[b] == 0:
                heapq.heappush(tas, b)
    return sortie if len(sortie) == len(ops) else None


def ordre_du_tuteur(monde, preparee: dict, texte_avant: str, regle_5: bool = True) -> tuple[list, dict]:
    """À quoi ça sert : refaire les morceaux (portée, opérations) d'une tâche de commit dans l'ordre proposé par le tuteur du cas 18.

    Exemple : opérations [créer $1 nom{key, lecture}, renommer #9 key (la définition)] → ordre [1, 0] ; les morceaux sont recoupés par
    portée (`reflexion.taches.decouper`) dans ce nouvel ordre, les `$k` renumérotés dans l'ordre de création (`code_typee.renumeroter`).

    Ce qu'elle fait : relit les opérations de la tâche (concaténation des morceaux = l'ordre d'origine), calcule les noms neufs, les
    définitions et les lectures (`definitions_et_lectures`, le contexte d'un nœud existant lu dans la base pour `renommer`), trie
    (`ordonner`) ; rend (morceaux, bilan : opérations, déplacées, lectures avant définition avant / après, cycle). Un cycle laisse
    l'ordre d'origine. `regle_5=False` : `ordonner_sans_regle_5` (les `lier` / `délier` d'un corps gardent leur ordre)."""
    from reflexion.taches import decouper, portees_des_operations
    from pilote.code_typee import renumeroter
    from tuteurs.g1b_code_regles_suite import definitions_et_lectures, noms_du_texte, ordonner, violations_de_creation
    ops = [o for _, suite in preparee["morceaux"] for o in suite]
    t = monde.t
    try:
        r_ctx = t.role("attribut:contexte")
    except Exception:  # noqa: BLE001 — une base sans ce rôle
        r_ctx = None

    def contexte_de(n):
        if not isinstance(n, int) or r_ctx is None:
            return None
        return next((t.m.name(p) for r, p in t.m.parts(n) if r == r_ctx), None)
    info = definitions_et_lectures(ops, noms_du_texte(texte_avant) or set(), contexte_de)
    ordre = ordonner(ops, info) if regle_5 else ordonner_sans_regle_5(ops, info)
    origine = list(range(len(ops)))
    bilan = {"opérations": len(ops), "noms neufs": len(info["neufs"]),
             "lus avant d'être définis (origine)": len(violations_de_creation(origine, info)), "cycle": ordre is None}
    if ordre is None:
        bilan.update({"déplacées": 0, "lus avant d'être définis (proposé)": bilan["lus avant d'être définis (origine)"]})
        return preparee["morceaux"], bilan
    bilan.update({"déplacées": sum(a != b for a, b in zip(origine, ordre)),
                  "lus avant d'être définis (proposé)": len(violations_de_creation(ordre, info))})
    if ordre == origine:
        return preparee["morceaux"], bilan
    neuves = [ops[i] for i in ordre]
    morceaux = decouper(neuves, portees_des_operations(monde, monde.attache, neuves))
    return renumeroter(morceaux), bilan


# ═══════════════════════════════ 2. où modifier (G3, cas 11), a priori × réseau ═══════════════════════════════

def tables_ou_modifier() -> dict:
    """Les comptes du cas 11 au grain « portée » (CommitPackFT train, `tuteurs/g3_code_historique_banc.py`) ; lus une fois."""
    global _TABLES
    if _TABLES is None:
        _TABLES = json.loads(TABLES_OU_MODIFIER.read_text(encoding="utf-8"))
    return _TABLES


class PrioriOuModifier:
    """À quoi ça sert : ajouter au score du réseau, aux décisions qui choisissent l'endroit, λ · log(U · p) où p est la probabilité que
    le tuteur du cas 11 donne à la portée du candidat (U portées dans le fichier : une portée moyenne ne bouge pas).

    Exemple : `PrioriOuModifier(1.0)` ; sur `poc/intellect/sans_modele.py` (commit `9de0e41`), scores du tuteur `Repondeur` 7,48,
    `main` 4,56, `evaluer` 4,25, `<module>` 1,17, `normaliser` −0,85 → ajouts +1,52, −1,40, −1,71, −4,79, −6,82 ; au pas
    `ouvrir_sous_tâche modifier_portée #?`, la classe `Repondeur` gagne 1,52 · λ. Un fichier d'une seule portée (`setup.py`) : ajout 0.

    Ce qu'elle fait : une fois par tâche (gardé sur l'environnement), découpe le texte d'avant en portées (`unites_du_texte`, grain
    « portée »), les note (`TuteurOuModifier`), relie chaque fonction ou classe de premier niveau du fichier (une partie `corps#k` du
    fichier dans la base) à sa portée par le nom et la ligne ; un nœud de la base va à la portée qui le contient (son chemin de calques),
    le fichier à `<module>`, un nœud neuf nulle part (rien n'est ajouté). `decisions` : `sous_tâche` (la cible d'`ouvrir_sous_tâche`),
    `partie_lue` (`lire #fichier <partie>`), `cible_lue` (la cible d'un `lire`, seulement si c'est une portée de premier niveau)."""

    def __init__(self, lam: float, decisions=("sous_tâche", "partie_lue"), tables: dict | None = None):
        self.lam = float(lam)
        self.decisions = frozenset(decisions)
        self.tables = tables

    def de_la_tache(self, env) -> dict:
        caches = caches_du_pilote(env)
        if "priori" in caches:
            return caches["priori"]
        from tuteurs.g3_code_historique import TuteurOuModifier, unites_du_texte
        fichier = env.monde.attache
        texte = env.monde.octets(fichier).decode("utf-8", "replace") if hasattr(env.monde, "octets") else ""
        sortie = {"ajout": {}, "portée": {}, "fichier": fichier, "liste": []}
        try:
            unites = unites_du_texte(texte, "portée")
        except (SyntaxError, ValueError, RecursionError):
            caches["priori"] = sortie
            return sortie
        message = env.tache.get("but", {}).get("message", "")
        options = TuteurOuModifier(self.tables or tables_ou_modifier(), "portée")({"message": message, "texte": texte, "unites": unites})
        if options:
            m = max(o.score for o in options)
            z = sum(math.exp(o.score - m) for o in options)
            u = len(options)
            sortie["ajout"] = {o.valeur: math.log(u * math.exp(o.score - m) / z) for o in options}
            sortie["liste"] = sorted(((o.valeur, round(o.score, 2)) for o in options), key=lambda x: -x[1])
        # les fonctions et classes de premier niveau du fichier → leur portée, par le nom puis l'ordre du texte
        par_nom: dict[str, list[str]] = {}
        for u in unites:
            if u.sorte != "module":
                par_nom.setdefault(u.nom, []).append(u.cle)
        noeuds: dict[str, list[int]] = {}
        for _, x in env.parties(fichier):
            if env.type_de(x) in ("fonction", "classe"):
                nom = env.m.name(x)
                if nom:
                    noeuds.setdefault(nom, []).append(x)
        for nom, xs in noeuds.items():
            xs = sorted(xs, key=lambda n: (env.m.span(n) or (0, 0, 0))[1])
            for x, cle in zip(xs, par_nom.get(nom, [])):
                sortie["portée"][x] = cle
        caches["priori"] = sortie
        return sortie

    def portee_de(self, env, n: int, p: dict) -> str | None:
        """La portée (clé du tuteur) d'un nœud de la base ; le fichier → `<module>` ; un nœud neuf → rien."""
        fichier = p["fichier"]
        if n == fichier:
            return "<module>"
        if n in p["portée"]:
            return p["portée"][n]
        if env.est_neuf(n) or n >= 2 ** 31:
            return None
        try:
            chemin = env.m.calque_path(n)
        except Exception:  # noqa: BLE001
            return None
        if fichier not in chemin:
            return None
        k = chemin.index(fichier)
        if k >= 1 and chemin[k - 1] in p["portée"]:
            return p["portée"][chemin[k - 1]]
        return "<module>"

    def noeuds_de_la_decision(self, c, d) -> list[int | None] | None:
        """Les nœuds que désignent les candidats d'une décision que le tuteur juge (un par candidat, rien pour FIN), ou rien si la décision
        n'est pas de celles-là."""
        if c.sorte == "ouvrir_sous_tâche" and d.sorte == "cible" and "sous_tâche" in self.decisions:
            return [x.cle[1] if x.cle[0] == "noeud" else None for x in d.candidats]
        if c.sorte == "lire" and d.sorte == "partie_lue" and "partie_lue" in self.decisions and c.choix:
            if c.choix[0].cle[1] != c.env.monde.attache:
                return None
            parties = dict(c.parties_de(c.choix[0].cle[1]))
            return [parties.get(x.cle[1]) if x.cle[0] == "partie" else None for x in d.candidats]
        if c.sorte == "lire" and d.sorte == "cible" and "cible_lue" in self.decisions:
            p = self.de_la_tache(c.env)
            return [x.cle[1] if x.cle[0] == "noeud" and x.cle[1] in p["portée"] else None for x in d.candidats]
        return None

    def ajouts(self, c, d) -> list[float] | None:
        noeuds = self.noeuds_de_la_decision(c, d)
        if noeuds is None:
            return None
        env = c.env
        p = self.de_la_tache(env)
        if not p["ajout"]:
            return None
        sortie = []
        for n in noeuds:
            cle = self.portee_de(env, n, p) if n is not None else None
            sortie.append(p["ajout"].get(cle, 0.0) if cle is not None else 0.0)
        return sortie

    def ajuster(self, c, d, scores):
        """Le score du réseau plus λ · ajout ; compte sur l'environnement les décisions jugées et celles dont le choix a changé."""
        if self.lam == 0.0:
            return scores
        a = self.ajouts(c, d)
        if a is None:
            return scores
        import numpy as np
        s = np.asarray(scores, dtype=np.float64)
        nouveaux = s + self.lam * np.asarray(a, dtype=np.float64)
        stats = stats_tuteurs(c.env)
        stats["priori : décisions jugées"] += 1
        if int(np.argmax(nouveaux)) != int(np.argmax(s)):
            stats["priori : choix changés"] += 1
        return nouveaux


# ═══════════════════════════════ 3. les tuteurs exacts de G1 comme masque ═══════════════════════════════

def stats_tuteurs(env) -> Counter:
    s = getattr(env, "stats_tuteurs", None)
    if s is None:
        s = env.stats_tuteurs = Counter()
    return s


def categorie_du_texte(texte: str) -> str | None:
    """« constante » (un littéral Python complet), « segment » (un morceau de chaîne formatée : ne se relit pas seul), ou rien."""
    try:
        e = ast.parse(texte.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return "segment"
    if isinstance(e, ast.Constant) or (isinstance(e, ast.UnaryOp) and isinstance(e.operand, ast.Constant)):
        return "constante"
    return None


def texte_permis(categorie: str | None, texte: str) -> bool:
    """Le texte d'un littéral garde la catégorie de sa place : une constante reste une constante (`'1.0.3'`, `3`) ; un segment de chaîne
    formatée ne porte ni guillemet, ni accolade, ni fin de ligne. Exemple : catégorie « constante », ` documents,` → faux ; `'x'` → vrai."""
    if categorie == "constante":
        return categorie_du_texte(texte) == "constante"
    if categorie == "segment":
        return not re.search(r"['\"{}\n]", texte)
    return True


GUILLEMETS = ("'" * 3, '"' * 3, "'", '"')


def prefixe_de_constante(texte: str) -> bool:
    """Un début de texte peut-il encore finir en UN littéral ? Pour une chaîne : rien après le guillemet fermant (`'abc'x` non,
    `"baptize96''` oui tant que le guillemet d'ouverture n'est pas refermé) ; pour un nombre : chiffres, `.`, `e`, `x`, `_`, `j`, un signe
    en tête ; `True`, `False`, `None` par leurs débuts. Exemple : `"1.0.3"` → vrai ; `'1.0'.3` → faux ; `,.0` → faux."""
    if not texte:
        return True
    tete = re.match(r"^[rRbBuUfF]{0,2}", texte)
    lettres = tete.group(0)
    reste = texte[len(lettres):]
    q = next((g for g in GUILLEMETS if reste.startswith(g)), None)
    if q is None:
        if lettres and not reste:
            return True
        return bool(re.match(r"^[-+]?[0-9][0-9a-fA-FxXoObB_.eEjJ+-]*$|^[-+]?\.?[0-9]*$", texte)) or \
            any(m.startswith(texte) for m in ("True", "False", "None"))
    corps = reste[len(q):]
    brut = "r" in lettres.lower()
    i = 0
    while i < len(corps):
        if corps[i] == "\\" and not brut:
            i += 2
            continue
        if corps.startswith(q, i):
            return i + len(q) == len(corps)      # le guillemet fermant est le dernier caractère
        if len(q) == 1 and corps[i] == "\n":
            return False
        i += 1
    return True


def valeur_de(c: Candidat) -> str | None:
    """La valeur qu'un candidat écrit (le texte d'action relu : `" documents,"` → ` documents,`)."""
    if c.texte is None:
        return None
    from code_python.convention import texte_en_valeur
    v = texte_en_valeur(c.texte)
    return v if isinstance(v, str) else str(v)


def lies_du_texte(texte: str) -> tuple[set[str], bool]:
    """Les noms qu'un texte lie (variables, paramètres, définitions, imports, gestionnaires, `global`), et s'il a un `import *`."""
    try:
        arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return set(), True
    lies, etoile = set(), False
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load):
            lies.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            lies.add(n.name)
        elif isinstance(n, ast.arg):
            lies.add(n.arg)
        elif isinstance(n, ast.alias):
            if n.name == "*":
                etoile = True
            lies.add(n.asname or n.name.split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            lies.add(n.name)
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            lies.update(n.names)
        elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name:
            lies.add(n.name)
    return lies, etoile


def noms_non_lies(texte: str, avant: str | None = None) -> set[str] | None:
    """Les noms qu'un texte LIT sans que rien ne les lie (ni le texte, ni les natifs) ; avec `avant`, seulement ceux que l'avant ne lisait
    pas déjà ainsi ; rien si le texte ne s'analyse pas, vide s'il a un `import *`. La mesure « lit un nom non lié » (NameError)."""
    try:
        arbre = ast.parse(texte)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    lies, etoile = lies_du_texte(texte)
    if etoile:
        return set()
    lus = {n.id for n in ast.walk(arbre) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    sortie = lus - lies - NATIFS
    if avant is not None:
        deja = noms_non_lies(avant)
        sortie -= deja or set()
    return sortie


def texte_du_fichier(env) -> str:
    """Le texte d'avant du fichier de la tâche."""
    return env.monde.octets(env.monde.attache).decode("utf-8", "replace") if hasattr(env.monde, "octets") else ""


class MasqueG1:
    """À quoi ça sert : retirer d'une décision du constructeur les candidats qu'une règle exacte exclut (voir l'en-tête, point 3).

    Exemple : `MasqueG1({"grammaire"})` ; à la décision « valeur » d'un `copier #littéral texte=?`, les candidats ` documents,` et `#  =`
    sortent, `'1.0.3'` reste ; à la décision « nouveau » de `remplacer #nom_de_def`, seuls les `nom` restent.

    Ce qu'elle fait : `filtrer(c, d)` rend la décision (la même si rien n'est retiré) ; une liste n'est jamais vidée (si tout serait
    retiré, rien ne l'est, et c'est compté) ; chaque retrait est compté par règle dans `env.stats_tuteurs`."""

    def __init__(self, regles=REGLES_DU_MASQUE):
        self.regles = frozenset(regles)

    # ── l'appui : ce que la base et la version disent ──
    def _texte_du_noeud(self, env, n: int) -> str | None:
        """Le texte d'un littéral : son attribut `texte` (la version le voit), sinon sa tranche dans le fichier d'avant."""
        try:
            for a, x in env.attributs(n):
                if a == "texte":
                    return x
        except Exception:  # noqa: BLE001
            pass
        if not env.est_neuf(n):
            e = env.m.span(n)
            if e is not None:
                return env.monde.octets(e[0])[e[1]:e[2]].decode("utf-8", "replace")
        return None

    def _categorie_de_place(self, env, n: int) -> str | None:
        """La catégorie du texte d'un littéral par sa PLACE : sous une chaîne formatée (`f"…{x}…"`), un segment ; ailleurs une constante.
        Exemple : le littéral `)$` de `rf"^({_MOIS}){ANNEE})$"` (parent chaîne_formatée) → segment ; `"s"` d'un dictionnaire → constante."""
        try:
            place = env.parent(n)
        except Exception:  # noqa: BLE001
            place = None
        if place is not None and env.type_de(place[0]) == "chaîne_formatée":
            return "segment"
        t = self._texte_du_noeud(env, n)
        return categorie_du_texte(t) if t is not None else None

    @staticmethod
    def _types_de_place(type_parent: str | None, role: str) -> set | None:
        """Les types qu'admet la place (type du parent, rôle) au sens de Python, rien si la règle `vers` de takalaya suffit."""
        if (type_parent, role) in PLACES_DE_NOM:
            return {"nom"}
        if (type_parent, role) in PLACES_DE_CIBLE:
            return TYPES_DE_CIBLE
        return None

    def _nouveaux_permis(self, env, ancien: int, candidats: list) -> list[bool]:
        """Pour `remplacer #ancien $k` : chaque candidat garde-t-il la sorte de place de l'ancien (un `nom` au nom d'une définition, une
        cible d'affectation…) et, pour un littéral, la catégorie de la place (segment sous une chaîne formatée, constante ailleurs) ?"""
        place = env.parent(ancien)
        if place is None:
            return [True] * len(candidats)
        type_parent = env.type_de(place[0])
        permis = self._types_de_place(type_parent, role_et_rang(place[1])[0])
        dans_fstring = type_parent == "chaîne_formatée"
        sortie = []
        for x in candidats:
            ok = True
            if x.cle[0] == "noeud":
                ty = env.type_de(x.cle[1])
                if permis is not None and ty not in permis:
                    ok = False
                elif ty == "littéral":
                    t = self._texte_du_noeud(env, x.cle[1])
                    if t is not None and (categorie_du_texte(t) == "constante") == dans_fstring:
                        ok = False
            sortie.append(ok)
        return sortie

    def _attributs(self, c, n: int) -> dict:
        try:
            return {a: x for a, x in c.attributs(n)}
        except Exception:  # noqa: BLE001
            return {}

    def _lies(self, c) -> tuple[set[str], set[str]] | None:
        """(noms liés, leurs préfixes) : ceux du fichier d'avant, les définitions que la version a créées, les natifs ; rien s'il y a un
        `import *` (on ne sait pas ce qu'il lie)."""
        env = c.env
        caches = caches_du_pilote(env)
        if "liés du fichier" not in caches:
            caches["liés du fichier"] = lies_du_texte(texte_du_fichier(env))
        lies, etoile = caches["liés du fichier"]
        if etoile:
            return None
        # les natifs, sans les noms spéciaux (`__spec__`, `__debug__`…) que le fichier n'emploie pas : la v1 du masque les laissait, et
        # le `g04m` y a reporté ses noms inventés (`nom=_5` devenu `nom=__spec__` 25 fois dans `jeux/generer.py`) — une restriction de
        # plus que la règle exacte, dite comme telle au rapport
        lus = caches.get("lus du fichier")
        if lus is None:
            lus = caches["lus du fichier"] = set(re.findall(r"__\w+__", texte_du_fichier(env)))
        lies = set(lies) | {x for x in NATIFS if not (x.startswith("__") and x.endswith("__")) or x in lus or x in ("__name__", "__file__")}
        for _, n in env.neufs.items():
            if not env.est_neuf(n):
                continue
            ty = env.type_de(n)
            nom = env.nom_de(n)
            if not nom:
                continue
            if ty in TYPES_SYMBOLES or ty in ("fonction", "classe"):
                lies.add(nom)
            elif ty == "nom" and self._attributs(c, n).get("contexte") in CONTEXTES_DE_DEFINITION:
                lies.add(nom)
        prefixes = {x[:k] for x in lies for k in range(1, len(x) + 1)}
        return lies, prefixes

    def _lecture_en_cours(self, c, d) -> bool:
        """La décision choisit-elle le nom d'un nœud `nom` LU (créé avec contexte=lecture, copié d'une lecture, ou une lecture renommée) ?"""
        from pilote.code_texte import type_en_cours
        if c.sorte == "op:renommer" and d.contexte == "clé:nom_neuf" and c.choix:
            return self._attributs(c, c.choix[0].cle[1]).get("contexte") == "lecture"
        if d.contexte != "attr:nom" or type_en_cours(c) != "nom":
            return False
        valeurs = {k: x.texte for k, x in c.etat_machine.get("valeurs", [])}
        if c.sorte == "op:créer":
            return valeurs.get("contexte") == "lecture"
        if c.sorte == "op:copier" and c.choix:
            return valeurs.get("contexte", self._attributs(c, c.choix[0].cle[1]).get("contexte")) == "lecture"
        return False

    # ── le filtre ──
    def filtrer(self, c, d: Decision) -> Decision:
        if not d.candidats:
            return d
        garder = [True] * len(d.candidats)
        regle_de = [None] * len(d.candidats)
        env = c.env

        def retirer(i: int, regle: str) -> None:
            if garder[i]:
                garder[i] = False
                regle_de[i] = regle

        texte_en_cours = c.etat_machine.get("texte_en_cours")
        # (a) la grammaire : le texte d'un littéral, la place d'un remplacement
        if "grammaire" in self.regles:
            if d.sorte == "valeur" and d.contexte == "attr:texte" and c.sorte in ("op:copier", "op:créer"):
                from pilote.code_texte import type_en_cours
                if type_en_cours(c) == "littéral":
                    cat = "constante"
                    if c.sorte == "op:copier" and c.choix:
                        cat = self._categorie_de_place(env, c.choix[0].cle[1])
                    for i, x in enumerate(d.candidats):
                        v = valeur_de(x)
                        if v is not None and x.cle[0] == "valeur" and not texte_permis(cat, v):
                            retirer(i, "grammaire")
                        elif x.cle == ("éditer",) and cat == "segment":      # une édition part d'un littéral entre guillemets
                            retirer(i, "grammaire")
            if d.contexte == "mot:texte" and texte_en_cours is not None and texte_en_cours["cle"] == "texte" \
                    and texte_en_cours["type"] == "littéral":
                cat = "constante"
                if c.sorte == "op:copier" and c.choix:
                    cat = self._categorie_de_place(env, c.choix[0].cle[1])
                deja = "".join(texte_en_cours["morceaux"])
                for i, x in enumerate(d.candidats):
                    if x.cle == ("fin_texte",):
                        if not texte_permis(cat, deja):
                            retirer(i, "grammaire")
                    elif cat == "segment" and x.texte and not texte_permis(cat, deja + x.texte):
                        retirer(i, "grammaire")
                    elif cat == "constante" and x.texte and not prefixe_de_constante(deja + x.texte):
                        retirer(i, "grammaire")
            # la place d'un nœud lié, créé ou changé dans une copie : le nom d'une définition est un `nom`, une cible un nom, un attribut…
            if d.sorte == "noeud" and (d.contexte or "").startswith("rôle:") and c.choix:
                role = role_et_rang(d.contexte[5:])[0]
                type_parent = None
                if c.sorte in ("op:lier", "op:copier"):
                    type_parent = env.type_de(c.choix[0].cle[1])
                elif c.sorte == "op:créer" and len(c.choix) > 1:
                    type_parent = c.choix[1].cle[1]
                permis = {"nom"} if (type_parent, role) in PLACES_DE_NOM else TYPES_DE_CIBLE if (type_parent, role) in PLACES_DE_CIBLE \
                    else None
                if permis is not None:
                    for i, x in enumerate(d.candidats):
                        if x.cle[0] == "noeud" and env.type_de(x.cle[1]) not in permis:
                            retirer(i, "grammaire")
            if c.sorte == "op:remplacer" and d.sorte == "nouveau" and c.choix:
                for i, ok in enumerate(self._nouveaux_permis(env, c.choix[0].cle[1], d.candidats)):
                    if not ok:
                        retirer(i, "grammaire")
            # en amont, pour qu'une impasse ne garde pas toute la liste : une source de `remplacer` sans nouveau permis, un rôle de `lier`
            # (ou de `créer`) sans cible permise ne sont pas proposés
            if c.sorte == "op:remplacer" and d.sorte == "source":
                remplacer = c.permis.get("remplacer", {})
                for i, x in enumerate(d.candidats):
                    k = c._index.get(f"#{x.cle[1]}")
                    nouveaux = c.noeuds_du_permis(remplacer.get(k, remplacer.get(str(k), []))) if k is not None else []
                    if nouveaux and not any(self._nouveaux_permis(env, x.cle[1], nouveaux)):
                        retirer(i, "grammaire")
            if d.sorte == "partie" and c.choix and c.sorte in ("op:lier", "op:créer"):
                type_parent = env.type_de(c.choix[0].cle[1]) if c.sorte == "op:lier" else (c.choix[1].cle[1] if len(c.choix) > 1 else None)
                for i, x in enumerate(d.candidats):
                    if x.cle[0] != "rôle":
                        continue
                    permis = self._types_de_place(type_parent, role_et_rang(x.cle[1])[0])
                    if permis is not None and not any(env.type_de(y.cle[1]) in permis for y in c._cibles_du_role(x.cle[1])
                                                      if y.cle[0] == "noeud"):
                        retirer(i, "grammaire")
            # le premier morceau d'un littéral constant : un guillemet, un préfixe de chaîne, un chiffre ou un signe (`.jsonl.gz.` n'en
            # finit jamais un, et une impasse laisserait FIN seul)
            if d.contexte == "mot:texte" and texte_en_cours is not None and texte_en_cours["cle"] == "texte" \
                    and texte_en_cours["type"] == "littéral" and not texte_en_cours["morceaux"]:
                cat = self._categorie_de_place(env, c.choix[0].cle[1]) if c.sorte == "op:copier" and c.choix else "constante"
                if cat == "constante":
                    for i, x in enumerate(d.candidats):
                        if x.texte and not re.match(r"^([rRbBuUfF]{0,2}['\"]|[0-9+-]|True|False|None)", x.texte):
                            retirer(i, "grammaire")
        # (b) un corps n'est jamais vidé
        if "bloc" in self.regles and c.sorte == "op:délier" and d.sorte == "lien" and c.choix:
            de = c.choix[0].cle[1]
            if env.type_de(de) != "fichier":
                comptes = Counter(role_et_rang(r)[0] for r, _ in env.parties(de))
                for i, x in enumerate(d.candidats):
                    base = role_et_rang(x.cle[1])[0]
                    if base in ROLES_DE_BLOC and comptes.get(base, 0) <= 1 and base != "sinon" and base != "finalement":
                        retirer(i, "bloc")
                    elif base == "gestionnaire" and comptes.get("gestionnaire", 0) <= 1 and not comptes.get("finalement"):
                        retirer(i, "bloc")
        # (c) un nom lu doit être lié
        if "lié" in self.regles:
            if d.sorte == "valeur" and self._lecture_en_cours(c, d):
                appui = self._lies(c)
                if appui is not None:
                    lies, _ = appui
                    for i, x in enumerate(d.candidats):
                        v = valeur_de(x)
                        if x.cle[0] == "valeur" and v is not None and v not in lies:
                            retirer(i, "lié")
            elif d.contexte == "mot:texte" and texte_en_cours is not None and texte_en_cours["cle"] in ("nom", "nom_neuf") \
                    and self._lecture_en_cours(c, texte_en_cours["décision"]):
                appui = self._lies(c)
                if appui is not None:
                    lies, prefixes = appui
                    deja = "".join(texte_en_cours["morceaux"])
                    for i, x in enumerate(d.candidats):
                        if x.cle == ("fin_texte",):
                            if deja not in lies:
                                retirer(i, "lié")
                        elif x.texte is not None and deja + x.texte not in prefixes:
                            retirer(i, "lié")
        # (d) les appels à revisiter avant de rendre « fait » à la racine
        if "appels" in self.regles and c.sorte == "rendre" and d.sorte == "verdict" and getattr(env.cadre, "profondeur", 1) == 0:
            restants = appels_a_revisiter(env)
            if restants:
                for i, x in enumerate(d.candidats):
                    if x.cle == ("verdict", "fait"):
                        retirer(i, "appels")
        retires = [i for i, g in enumerate(garder) if not g]
        if not retires:
            return d
        stats = stats_tuteurs(env)
        if len(retires) == len(d.candidats):
            stats["masque : liste qui serait vidée (gardée)"] += 1
            return d
        for i in retires:
            stats[f"masque {regle_de[i]} : candidats retirés"] += 1
        for regle in set(regle_de[i] for i in retires):
            stats[f"masque {regle} : décisions touchées"] += 1
        return Decision(d.sorte, [x for x, g in zip(d.candidats, garder) if g], d.contexte)


def fonctions_qui_gagnent_un_parametre(env) -> list[int]:
    """Les fonctions de la base dont la version a AUGMENTÉ le nombre de paramètres (un `lier #f paramètre#k …` qui n'est pas le retour
    d'un paramètre délié : déplacer ou remplacer un paramètre n'impose rien aux appels)."""
    from code_python.convention import parties_de
    vues = []
    for etape in env.etapes():
        for (de, role, _), n in etape.liens.items():
            if n and role.startswith("paramètre") and de not in vues and not env.est_neuf(de) and env.type_de(de) == "fonction":
                vues.append(de)
    sortie = []
    for f in vues:
        avant = sum(1 for r, _ in parties_de(env.t, f) if r.startswith("paramètre"))
        apres = sum(1 for r, _ in env.parties(f) if r.startswith("paramètre"))
        if apres > avant:
            sortie.append(f)
    return sortie


def appels_a_revisiter(env) -> list[int]:
    """Cas 8 b : les appels (arêtes `appelle` de takalaya) d'une fonction qui a gagné un paramètre, que la version n'a pas encore
    réécrits (ni l'appel ni une de ses parties écrits, l'appel non remplacé)."""
    fonctions = fonctions_qui_gagnent_un_parametre(env)
    if not fonctions:
        return []
    from pilote.code_graphe import ecrits_de_la_version
    ecrits = ecrits_de_la_version(env)
    sortie = []
    for f in fonctions:
        try:
            sites = env.m.sources_in_family(f, env.t.stats, env.t.role("appelle"))
        except Exception:  # noqa: BLE001
            continue
        for s in sites:
            if s in ecrits or env.remplacant(s) is not None:
                continue
            if any(x in ecrits for _, x in env.parties(s)):
                continue
            sortie.append(s)
    return sortie


class ConstructeurTuteurs(ConstructeurTypee):
    """Le constructeur de la génération typée (`code_typee.ConstructeurTypee`) dont chaque décision fraîchement calculée passe par le
    masque des tuteurs exacts (`MasqueG1`). Une décision déjà posée (la valeur synthétisée à la fin d'un texte libre) n'est pas refiltrée :
    ses indices sont ceux que la tête texte attend."""

    masque: MasqueG1 | None = None

    def __init__(self, env, etat, alphabet=None, tok=None, masque: MasqueG1 | None = None):
        super().__init__(env, etat, alphabet, tok)
        self.masque = masque

    def decision(self):
        frais = not self._decision_a_jour
        d = super().decision()
        if frais and d is not None and self.masque is not None:
            d2 = self.masque.filtrer(self, d)
            if d2 is not d:
                self._decision_courante = d2
                d = d2
        return d


def pilote_avec_tuteurs(reseau, vocabulaire, jetons, alphabet, tok, masque: MasqueG1 | None = None,
                        priori: PrioriOuModifier | None = None):
    """Le pilote des commits (`code_commits_boucle.PiloteCommits`) avec le masque des tuteurs exacts et l'a priori « où modifier »."""
    from pilote.code_commits_boucle import PiloteCommits

    class PiloteTuteurs(PiloteCommits):
        def constructeur_de(self, env, etat):
            if "typee" in self.traits:
                return ConstructeurTuteurs(env, etat, self.alphabet, self.tok, masque=masque)
            return super().constructeur_de(env, etat)

    p = PiloteTuteurs(reseau, vocabulaire, jetons, alphabet, tok)
    if priori is not None:
        p.ajuster = priori.ajuster
    return p
