"""G3 — les tuteurs du code tirés de l'historique des commits (docs/PLAN-TUTEUR.md §2, cas 11, 12, 13, 14, 17, 40).

Un tuteur rend une liste fermée d'options avec un score (voir `poc/tuteurs/__init__.py`). Ceux de ce fichier tirent leurs scores de ce qui
s'est fait dans les commits passés (CommitPackFT côté train, l'historique git de Cortex avant le commit visé) et des 1 726 réparations du
train du jeu `reflexion-v3` :

- cas 11 `TuteurOuModifier` : où modifier, depuis le message du commit. Exemple réel (CommitPackFT dev, `setup.py`) : « Advance PyPI version
  to 2.4. » → l'instruction de module `setup(... version='2.3' ...)` en premier ;
- cas 12 `TuteurCoChangements` : après une écriture dans le fichier A, les fichiers B qui changent avec A dans l'historique de Cortex ;
- cas 13 `TuteurTransformations` : la forme d'après d'un nœud, parmi les transformations vues sur cette forme (`self.assertEquals(…)` →
  `self.assertEqual(…)`) ;
- cas 14 `TuteurCorrectionErreur` : les corrections concrètes d'une fonction dont un test est rouge, rangées selon la signature d'erreur
  (type d'exception, forme du message, ligne de la trace) ;
- cas 17 `TuteurApiRemplacante` : l'API qui remplace une API (`os.popen` → `subprocess.Popen`) ;
- cas 40 `tuteur_factorisation` : les groupes de blocs de même forme qu'une fonction pourrait factoriser (logique pure, sans compte).

Les fonctions de ce fichier ne lisent aucun fichier : les tables de comptes sont construites par `g3_code_historique_banc.py` et passées
aux tuteurs.
"""

from __future__ import annotations

import ast
import builtins
import difflib
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from tuteurs import Option

# ═══════════════════════════════════════════ outils communs : mots, unités, lignes touchées ═══════════════════════════════════════════

NOMS_NATIFS = frozenset(dir(builtins)) | {"self", "cls"}
MOTS_VIDES = frozenset("""a an the to of in on for and or with from by at as is be are was it its this that into not no do does
up use using via new now so than then when if else all any more less into out over under per also only just le la les de des du un une
et en au aux pour par sur dans avec sans ou à est sont qui que ne pas plus""".split())


def morceaux_d_identifiant(nom: str) -> list[str]:
    """À quoi ça sert : rapprocher un mot du message d'un nom du code.
    Exemple : morceaux_d_identifiant("assertEqualsHTTP_url") → ["assert", "equals", "http", "url"].
    Ce qu'elle fait : coupe au tiret bas et aux changements de casse, met en minuscules, garde les morceaux d'au moins 2 lettres."""
    pieces = []
    for p in nom.split("_"):
        pieces += re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|$)|[A-Z]?[a-z]+|\d+", p)
    return [p.lower() for p in pieces if len(p) >= 2]


def mots_du_message(message: str) -> set[str]:
    """À quoi ça sert : les mots d'une demande, comparables aux noms du code.
    Exemple : mots_du_message("Fix get_user_name crash") → {"fix", "get_user_name", "get", "user", "name", "crash"}.
    Ce qu'elle fait : prend la première ligne et le reste, garde chaque identifiant entier (en minuscules) et ses morceaux, retire les mots
    vides."""
    mots = set()
    for ident in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", message):
        if len(ident) >= 2 and ident.lower() not in MOTS_VIDES:
            mots.add(ident.lower())
        mots.update(m for m in morceaux_d_identifiant(ident) if m not in MOTS_VIDES)
    return mots


def litteraux_du_message(message: str) -> set[str]:
    """À quoi ça sert : les valeurs que dicte une demande (« version to '1.0.3' », « limit to 10 »).
    Exemple : litteraux_du_message("Change version number to '1.0.3'") → {"1.0.3"}.
    Ce qu'elle fait : chaînes entre guillemets et nombres (avec points), tels qu'écrits."""
    sortie = set(re.findall(r"['\"`]([^'\"`]{1,60})['\"`]", message))
    sortie.update(re.findall(r"(?<![\w.])\d+(?:\.\d+)*(?![\w])", message))
    return sortie


def forme_de_litteral(texte: str) -> str:
    """À quoi ça sert : reconnaître qu'un littéral du code a la forme d'une valeur du message (« 1.0.3 » et « 1.0.2 »).
    Exemple : forme_de_litteral("1.0.3") → "9.9.9" ; forme_de_litteral("v2.4b") → "a9.9a".
    Ce qu'elle fait : chiffres → 9, lettres → a (suites fusionnées), le reste tel quel."""
    s = re.sub(r"\d+", "9", texte)
    return re.sub(r"[A-Za-z]+", "a", s)


@dataclass
class Unite:
    """Un endroit où un commit peut écrire : une fonction, une classe, ou une instruction de module.

    À quoi ça sert : la liste fermée du cas 11 (les options sont des unités).
    Exemple : Unite(cle="fonction:Client.delay", sorte="fonction", nom="delay", debut=20, fin=37, …).
    Ce qu'elle fait : porte ses lignes (1-indexées, bornes comprises, décorateurs inclus), les noms qu'elle contient, les morceaux de ces
    noms, les mots de ses chaînes et ses littéraux."""

    cle: str
    sorte: str            # fonction | méthode | test | classe | module | imports | <nouveau>
    nom: str
    debut: int
    fin: int
    noms: set = field(default_factory=set)
    morceaux: set = field(default_factory=set)
    litteraux: list = field(default_factory=list)
    taille: int = 0       # nombre de lignes


def _noms_et_litteraux(noeuds) -> tuple[set, list]:
    noms, lits = set(), []
    for racine in noeuds:
        for n in ast.walk(racine):
            if isinstance(n, ast.Name):
                noms.add(n.id)
            elif isinstance(n, ast.Attribute):
                noms.add(n.attr)
            elif isinstance(n, ast.keyword) and n.arg:
                noms.add(n.arg)
            elif isinstance(n, ast.arg):
                noms.add(n.arg)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                noms.add(n.name)
            elif isinstance(n, ast.alias):
                noms.update((n.asname or n.name).split("."))
                noms.update(n.name.split("."))
            elif isinstance(n, ast.ImportFrom) and n.module:
                noms.update(n.module.split("."))
            elif isinstance(n, ast.Constant) and isinstance(n.value, (str, int, float)) and not isinstance(n.value, bool):
                if not (isinstance(n.value, str) and len(n.value) > 80):
                    lits.append(str(n.value))
    return noms, lits


def _unite(cle, sorte, nom, noeuds, debut, fin) -> Unite:
    noms, lits = _noms_et_litteraux(noeuds)
    morceaux = set()
    for x in noms:
        morceaux.add(x.lower())
        morceaux.update(morceaux_d_identifiant(x))
    for s in lits:
        morceaux.update(m.lower() for m in re.findall(r"[A-Za-z]{3,}", s))
    return Unite(cle, sorte, nom, debut, fin, noms, morceaux, lits, fin - debut + 1)


def _debut(n: ast.AST) -> int:
    decos = getattr(n, "decorator_list", None) or []
    return min([n.lineno] + [d.lineno for d in decos])


def unites_du_texte(texte: str, grain: str = "fin") -> list[Unite]:
    """À quoi ça sert : découper un fichier d'avant en endroits où écrire.
    Exemple : pour « import os\\n\\ndef f():\\n    return 1\\n\\nclass A:\\n    def g(self): … », grain "fin" →
    [imports (1–1), fonction f (3–4), méthode A.g (7–…), classe A (corps hors méthodes), <nouveau>] ; grain "portée" (la mesure du
    pilote) → [fonction f, classe A, <module>].
    Ce qu'elle fait : grain "portée" = fonctions et classes de premier niveau, le reste du fichier dans une unité `<module>` ; grain "fin"
    = la fonction la plus intérieure (méthodes comprises ; `test` si le nom commence par test), le corps propre d'une classe, chaque
    instruction de module (les imports groupés), plus `<nouveau>` pour ce qui s'ajoute hors de toute unité existante."""
    arbre = ast.parse(texte)
    nb = texte.count("\n") + 1
    unites: list[Unite] = []
    if grain == "portée":
        reste = []
        for s in arbre.body:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                sorte = "classe" if isinstance(s, ast.ClassDef) else ("test" if s.name.startswith("test") else "fonction")
                unites.append(_unite(f"{sorte}:{s.name}:{_debut(s)}", sorte, s.name, [s], _debut(s), s.end_lineno))
            else:
                reste.append(s)
        unites.append(_unite("<module>", "module", "<module>", reste, 1, nb))
        return unites

    def visiter(corps, prefixe: str, dans_classe: bool):
        propres = []
        for s in corps:
            if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = prefixe + s.name
                sorte = "test" if s.name.startswith("test") else ("méthode" if dans_classe else "fonction")
                # le corps propre de la fonction : sans les définitions emboîtées
                emboitees = [x for x in s.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
                u = _unite(f"{sorte}:{q}:{_debut(s)}", sorte, s.name, [s], _debut(s), s.end_lineno)
                unites.append(u)
                if emboitees:
                    visiter(emboitees, q + ".", False)
            elif isinstance(s, ast.ClassDef):
                q = prefixe + s.name
                propres_classe = [x for x in s.body if not isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
                u = _unite(f"classe:{q}:{_debut(s)}", "classe", s.name, propres_classe + s.bases + s.decorator_list, _debut(s),
                           s.end_lineno)
                u.noms.add(s.name)
                u.morceaux.update(morceaux_d_identifiant(s.name))
                unites.append(u)
                visiter(s.body, q + ".", True)
            else:
                propres.append(s)
        return propres

    hors = visiter(arbre.body, "", False)
    imports = [s for s in hors if isinstance(s, (ast.Import, ast.ImportFrom))]
    if imports:
        unites.append(_unite("imports", "imports", "imports", imports, min(s.lineno for s in imports), max(s.end_lineno for s in imports)))
    for s in hors:
        if isinstance(s, (ast.Import, ast.ImportFrom)):
            continue
        nom = ""
        if isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name):
            nom = s.targets[0].id
        elif isinstance(s, ast.Expr) and isinstance(s.value, ast.Call):
            f = s.value.func
            nom = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
        unites.append(_unite(f"module:{nom}:{s.lineno}", "module", nom, [s], s.lineno, s.end_lineno))
    unites.append(Unite("<nouveau>", "<nouveau>", "<nouveau>", 0, 0))
    return unites


def _unite_de_ligne(unites: list[Unite], ligne: int) -> Unite | None:
    """L'unité la plus intérieure (la plus courte) qui contient la ligne ; une classe ne prend que les lignes hors de ses méthodes."""
    dedans = [u for u in unites if u.debut <= ligne <= u.fin and u.sorte != "<nouveau>"]
    if not dedans:
        return None
    return min(dedans, key=lambda u: (u.fin - u.debut, u.sorte == "module"))


def unites_touchees(avant: str, apres: str, unites: list[Unite]) -> set[str]:
    """À quoi ça sert : l'attendu du cas 11 — les endroits que le commit a réellement changés.
    Exemple : un commit qui change `version='2.3'` en `version='2.4'` dans `setup(...)` → {"module:setup:5"}.
    Ce qu'elle fait : aligne les lignes d'avant et d'après (difflib, sans heuristique de rebut) ; chaque ligne d'avant supprimée ou
    remplacée (non blanche) touche son unité ; une insertion pure touche l'unité qui contient la ligne d'avant ET la suivante, sinon
    celle dont le corps précède quand le texte inséré est plus indenté qu'elle, sinon `<nouveau>` (grain fin) ou `<module>` (portée)."""
    a, b = avant.splitlines(), apres.splitlines()
    touchees = set()
    defaut = "<module>" if any(u.cle == "<module>" for u in unites) else "<nouveau>"
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        lignes = [i for i in range(i1, i2) if a[i].strip()]
        neuves = [j for j in range(j1, j2) if b[j].strip()]
        if not lignes and not neuves:
            continue
        for i in lignes:
            u = _unite_de_ligne(unites, i + 1)
            touchees.add(u.cle if u else defaut)
        if not lignes:
            # insertion pure entre la ligne i1 (1-indexée) et i1 + 1
            u1, u2 = _unite_de_ligne(unites, i1), _unite_de_ligne(unites, i1 + 1)
            retrait = len(b[neuves[0]]) - len(b[neuves[0]].lstrip())
            if u1 and u2 and u1.cle == u2.cle and u1.cle != "<module>":
                touchees.add(u1.cle)
            elif u1 and u1.cle != "<module>" and u1.sorte != "module" and retrait > _retrait_de(a, u1.debut):
                touchees.add(u1.cle)
            elif u2 and u2.cle != "<module>" and u2.sorte != "module" and retrait > _retrait_de(a, u2.debut):
                touchees.add(u2.cle)
            else:
                touchees.add(defaut)
    return touchees


def _retrait_de(lignes: list[str], ligne: int) -> int:
    if 1 <= ligne <= len(lignes):
        x = lignes[ligne - 1]
        return len(x) - len(x.lstrip())
    return 0


# ═══════════════════════════════════════════ cas 11 : où modifier, depuis la demande ═══════════════════════════════════════════

TAILLES = (3, 8, 20, 60)


def _cran(x: float, bornes) -> int:
    return next((i for i, b in enumerate(bornes) if x <= b), len(bornes))


def traits_d_unite(unite: Unite, mots: set[str], litteraux: set[str], frequence_mot: Counter, nb_unites: int) -> dict:
    """À quoi ça sert : ce que le tuteur du cas 11 sait d'une unité face à une demande.
    Exemple : unité `module:setup:5` (`setup(name='x', version='2.3', …)`), message « Advance PyPI version to 2.4. » →
    {"sorte": "module", "taille": 1, "nom": 2, "litteral": 1, "mots": ["version", …]}.
    Ce qu'elle fait : `nom` = 2 si un mot du message est le nom d'un nœud de l'unité et que ce mot est rare dans le fichier (≤ 2 unités),
    1 s'il l'est mais commun, 0 sinon ; `morceau` = 1 si un mot n'est qu'un morceau d'un nom ; `litteral` = 1 si une valeur du message a
    la forme d'un littéral de l'unité (« 2.4 » et « 2.3 ») ; `mots` = les mots du message présents dans l'unité (pour l'historique)."""
    noms_bas = {n.lower() for n in unite.noms}
    communs = mots & noms_bas
    nom = 0
    if communs:
        rare = min(frequence_mot[m] for m in communs)
        nom = 2 if rare <= max(2, nb_unites // 10) else 1
    morceau = 1 if (mots & unite.morceaux) - communs else 0
    lit = 0
    if litteraux and unite.litteraux:
        formes = {forme_de_litteral(x) for x in unite.litteraux}
        if any(forme_de_litteral(x) in formes for x in litteraux if any(c.isdigit() for c in x)) or litteraux & set(unite.litteraux):
            lit = 1
    return {"sorte": unite.sorte, "taille": _cran(unite.taille, TAILLES), "nom": nom, "morceau": morceau, "litteral": lit}


class TuteurOuModifier:
    """Cas 11 — où modifier, depuis la demande.

    À quoi ça sert : à la première décision d'un commit, rendre les endroits du fichier où écrire, rangés.
    Exemple : contexte {"message": "Advance PyPI version to 2.4.", "texte": <setup.py d'avant>} → [Option("module:setup:5", 2.9,
    "historique"), Option("imports", -1.2, …), …].
    Ce qu'elle fait : pour chaque unité du fichier (grain choisi), ajoute les log-rapports de chance comptés côté train (bayésien naïf) :
    a priori par (sorte, taille), nom de nœud égal à un mot du message (D151 côté takalaya), morceau de nom, littéral de même forme, et
    l'association historique mot du message → sorte d'unité touchée (« test » → fonctions `test_*`, « version » → instructions de module).
    """

    def __init__(self, tables: dict, grain: str = "fin"):
        self.tables = tables
        self.grain = grain

    @staticmethod
    def _logit(p: float) -> float:
        p = min(max(p, 1e-4), 1 - 1e-4)
        return math.log(p / (1 - p))

    def _taux(self, nom: str, cle) -> float | None:
        t = self.tables.get(nom, {}).get(str(cle))
        if not t or t[1] < 5:
            return None
        return (t[0] + 0.5) / (t[1] + 1.0)

    def __call__(self, contexte: dict) -> list[Option]:
        try:
            unites = contexte.get("unites") or unites_du_texte(contexte["texte"], self.grain)
        except SyntaxError:
            return []
        mots = mots_du_message(contexte["message"])
        lits = litteraux_du_message(contexte["message"])
        freq = Counter()
        for u in unites:
            freq.update({n.lower() for n in u.noms} & mots)
        base = self.tables.get("base", 0.2)
        sortie = []
        for u in unites:
            t = traits_d_unite(u, mots, lits, freq, len(unites))
            p0 = self._taux("a_priori", (t["sorte"], t["taille"])) or self._taux("sorte", t["sorte"]) or base
            score = self._logit(p0)
            source = "historique"
            for nom in ("nom", "morceau", "litteral"):
                p = self._taux(nom, (t[nom], t["sorte"] == "<nouveau>"))
                q = self._taux(nom, (0, t["sorte"] == "<nouveau>"))
                if p is not None and q is not None and t[nom]:
                    score += self._logit(p) - self._logit(q)
                    source = "état" if nom != "litteral" else source
            # l'historique : un mot du message → la sorte d'unité qu'il fait toucher (le meilleur mot)
            meilleur = 0.0
            for m in mots:
                p = self._taux("mot_sorte", (m, t["sorte"]))
                if p is not None:
                    q = self._taux("sorte", t["sorte"]) or base
                    meilleur = max(meilleur, self._logit(p) - self._logit(q))
            score += meilleur
            sortie.append(Option(u.cle, score, source))
        return sortie


def nouvelles_tables_ou_modifier() -> dict:
    """Des tables de comptes vides pour le cas 11 (voir `ajouter_aux_tables_ou_modifier`)."""
    return defaultdict(lambda: defaultdict(lambda: [0, 0]))


def ajouter_aux_tables_ou_modifier(tables: dict, message: str, unites: list[Unite], touchees: set[str]) -> None:
    """À quoi ça sert : les comptes du cas 11, côté train, un fichier à la fois.
    Exemple : message « Advance PyPI version to 2.4. », unités de setup.py, touchées {"module:setup:5"} → tables["litteral"]["(1, False)"]
    gagne (1 touchée, 1 vue).
    Ce qu'elle fait : pour chaque unité, compte (touchée, vue) par valeur de chaque trait ; `mot_sorte` compte, pour chaque mot du message,
    les unités de chaque sorte touchées / vues ; `_total` compte toutes les unités."""
    mots = mots_du_message(message)
    lits = litteraux_du_message(message)
    freq = Counter()
    for u in unites:
        freq.update({n.lower() for n in u.noms} & mots)
    for u in unites:
        t = traits_d_unite(u, mots, lits, freq, len(unites))
        y = 1 if u.cle in touchees else 0
        for nom, cle in (("a_priori", (t["sorte"], t["taille"])), ("sorte", t["sorte"]),
                         ("nom", (t["nom"], t["sorte"] == "<nouveau>")), ("morceau", (t["morceau"], t["sorte"] == "<nouveau>")),
                         ("litteral", (t["litteral"], t["sorte"] == "<nouveau>")), ("_total", "*")):
            c = tables[nom][str(cle)]
            c[0] += y
            c[1] += 1
        for m in mots:
            c = tables["mot_sorte"][str((m, t["sorte"]))]
            c[0] += y
            c[1] += 1


def fusionner_tables(a: dict, b: dict) -> dict:
    """Additionne les tables de comptes `b` dans `a` (sorties de deux ouvriers)."""
    for nom, t in b.items():
        for cle, (x, y) in t.items():
            c = a[nom][cle]
            c[0] += x
            c[1] += y
    return a


def finir_tables_ou_modifier(tables: dict, vu_min: int = 5) -> dict:
    """Tables figées en dict ordinaires ; les associations mot → sorte vues moins de `vu_min` fois sont retirées (rares, elles pèsent
    sans rien apprendre) ; `base` = part des unités touchées."""
    sortie = {k: {c: list(v) for c, v in t.items()} for k, t in tables.items()}
    sortie["mot_sorte"] = {k: v for k, v in sortie.get("mot_sorte", {}).items() if v[1] >= vu_min}
    tot = sortie.get("_total", {}).get("*", [0, 0])
    sortie["base"] = tot[0] / tot[1] if tot[1] else 0.2
    return sortie


def compter_tables_ou_modifier(echantillons, grain: str = "fin") -> dict:
    """À quoi ça sert : les comptes du cas 11 sur une suite d'exemples (tests, petits jeux).
    Exemple : échantillons = [(message, texte_avant, ensemble des clés touchées), …] → {"a_priori": {"('module', 0)": [12, 80]}, …}.
    Ce qu'elle fait : découpe chaque texte en unités et les ajoute aux tables."""
    tables = nouvelles_tables_ou_modifier()
    for message, texte, touchees in echantillons:
        try:
            unites = unites_du_texte(texte, grain)
        except SyntaxError:
            continue
        ajouter_aux_tables_ou_modifier(tables, message, unites, touchees)
    return finir_tables_ou_modifier(tables)


class TuteurFichiersDeLaDemande:
    """Cas 11, côté dépôt — quel fichier modifier, depuis la demande (un commit de plusieurs fichiers).

    À quoi ça sert : avant de choisir l'endroit dans un fichier, choisir le fichier parmi ceux du dépôt.
    Exemple (Cortex, commit 85d630c) : « Identité des entités (§8.2.1) : poc/ingestion/identite.py — l'index des articles … » →
    [Option("poc/ingestion/identite.py", 9.1, "état"), Option("poc/ingestion/vers_takalaya.py", 2.3, "historique"), …].
    Ce qu'elle fait : score = 8 si le chemin ou le nom du fichier est écrit dans le message ; + 2 × (morceaux du nom du fichier présents
    dans le message) ; + log de l'association historique (P(fichier changé | mot du message) / P(fichier changé), meilleur mot, comptée sur
    les commits passés) ; + log de l'a priori P(fichier changé). `ajouter(message, fichiers)` nourrit l'historique."""

    def __init__(self):
        self.n = 0
        self.fichier = Counter()
        self.mot = Counter()
        self.mot_fichier = Counter()

    def ajouter(self, message: str, fichiers: list[str]):
        self.n += 1
        mots = mots_du_message(message)
        fichiers = set(fichiers)
        self.fichier.update(fichiers)
        self.mot.update(mots)
        for m in mots:
            for f in fichiers:
                self.mot_fichier[(m, f)] += 1

    def __call__(self, contexte: dict) -> list[Option]:
        message = contexte["message"]
        mots = mots_du_message(message)
        sortie = []
        for f in contexte["fichiers"]:
            nom = f.rsplit("/", 1)[-1]
            score, source = 0.0, "historique"
            if f in message or (len(nom) > 4 and nom in message):
                score += 8.0
                source = "état"
            pieces = set(morceaux_d_identifiant(nom.rsplit(".", 1)[0]))
            score += 2.0 * len(pieces & mots)
            prior = (self.fichier[f] + 0.1) / (self.n + 1)
            meilleur = 0.0
            for m in mots:
                if self.mot[m] >= 2 and self.mot_fichier[(m, f)]:
                    meilleur = max(meilleur, math.log((self.mot_fichier[(m, f)] / self.mot[m]) / prior))
            score += meilleur + math.log(prior)
            sortie.append(Option(f, score, source))
        return sortie


# ═══════════════════════════════════════════ cas 12 : ce qui change avec quoi ═══════════════════════════════════════════

def _cle_de_test(chemin: str) -> str | None:
    """`poc/ingestion/identite.py` → `identite` ; `poc/tests/test_identite.py` → `identite` (le nom que partagent source et test)."""
    nom = chemin.rsplit("/", 1)[-1]
    if not nom.endswith(".py"):
        return None
    nom = nom[:-3]
    return nom[5:] if nom.startswith("test_") else nom


class TuteurCoChangements:
    """Cas 12 — ce qui change avec quoi.

    À quoi ça sert : après une écriture dans le fichier A pendant un commit, proposer les autres fichiers à changer.
    Exemple (historique de Cortex) : A = `poc/ingestion/vers_takalaya.py` → [Option("poc/tests/test_ingestion.py", 0.41, "historique"),
    Option("CLAUDE.md", 0.38, …), Option("docs/PLAN-INTELLECT.md", 0.30, …), …].
    Ce qu'elle fait : score = P(B change | A change) comptée sur les commits passés (paires exactes), avec repli sur les dossiers
    (P(dossier de B | dossier de A)) et sur la règle de nom source ↔ test (`x.py` ↔ `test_x.py`), puis l'a priori P(B change). Les
    candidats sont les fichiers existants (`fichiers`), A exclu, déjà écrits exclus.
    """

    def __init__(self, commits_passes: list[list[str]]):
        self.n = 0
        self.seul = Counter()
        self.paire = Counter()
        self.dossier = Counter()
        self.dossier_seul = Counter()
        self.test_ok = [0, 0]           # (le test du même nom a changé, le source a changé et le test existait)
        for fichiers in commits_passes:
            self.ajouter(fichiers)

    @staticmethod
    def _dossier(chemin: str) -> str:
        return chemin.rsplit("/", 1)[0] if "/" in chemin else "."

    def ajouter(self, fichiers: list[str]):
        """Ajoute un commit passé (ses fichiers changés) aux comptes."""
        fichiers = sorted(set(fichiers))
        self.n += 1
        self.seul.update(fichiers)
        dossiers = sorted({self._dossier(f) for f in fichiers})
        self.dossier_seul.update(dossiers)
        for a in fichiers:
            for b in fichiers:
                if a != b:
                    self.paire[(a, b)] += 1
        for a in dossiers:
            for b in dossiers:
                self.dossier[(a, b)] += 1

    def __call__(self, contexte: dict) -> list[Option]:
        a = contexte["ecrit"]
        deja = set(contexte.get("deja", ())) | {a}
        candidats = [f for f in contexte["fichiers"] if f not in deja]
        na = self.seul[a]
        da = self._dossier(a)
        nda = self.dossier_seul[da]
        cle_a = _cle_de_test(a)
        sortie = []
        for b in candidats:
            prior = (self.seul[b] + 0.1) / (self.n + 1)
            score = 0.0
            source = "historique"
            if na:
                score = (self.paire[(a, b)] + prior) / (na + 1)
            # repli par dossiers : P(dossier de B | dossier de A) × P(B | son dossier)
            db = self._dossier(b)
            if nda and self.dossier_seul[db]:
                rep = (self.dossier[(da, db)] / nda) * (self.seul[b] / self.dossier_seul[db])
                score = max(score, 0.5 * rep) if na else max(score, rep)
            if cle_a and _cle_de_test(b) == cle_a and (b.rsplit("/", 1)[-1].startswith("test_") != a.rsplit("/", 1)[-1].startswith("test_")):
                score += 0.5
                source = "schéma"
            score += 1e-3 * prior
            sortie.append(Option(b, score, source))
        return sortie


# ═══════════════════════════════════════════ cas 13 et 17 : transformations attestées ═══════════════════════════════════════════

def _vidage(n) -> str:
    if isinstance(n, list):
        return "[" + ",".join(_vidage(x) for x in n) + "]"
    return ast.dump(n, annotate_fields=False, include_attributes=False) if isinstance(n, ast.AST) else repr(n)


def _champs(n: ast.AST):
    for nom in n._fields:
        if nom in ("ctx", "type_comment", "kind"):
            continue
        yield nom, getattr(n, nom, None)


def paires_minimales(a: ast.AST, b: ast.AST, chemin: str = "", sortie=None, limite: int = 200):
    """À quoi ça sert : les plus petits nœuds qui diffèrent entre deux arbres alignés (avant, après).
    Exemple : avant `self.assertEquals(x, 1)`, après `self.assertEqual(x, 1)` → [(Attribute(self.assertEquals), Attribute(self.assertEqual),
    "…/func")] ; une suite d'instructions qui change de longueur donne une paire de listes (insertion / suppression).
    Ce qu'elle fait : descend tant que le type est le même et qu'un seul champ diffère ; dans les listes d'instructions, aligne par difflib
    sur les vidages et descend dans les remplacements un pour un."""
    if sortie is None:
        sortie = []
    if len(sortie) >= limite:
        return sortie
    if _vidage(a) == _vidage(b):
        return sortie
    if type(a) is not type(b) or not isinstance(a, ast.AST):
        sortie.append((a, b, chemin))
        return sortie
    differents = [(nom, x, getattr(b, nom, None)) for nom, x in _champs(a) if _vidage(x) != _vidage(getattr(b, nom, None))]
    scalaires = [d for d in differents if not isinstance(d[1], (ast.AST, list)) or not isinstance(d[2], (ast.AST, list))]
    if scalaires or not differents:
        sortie.append((a, b, chemin))
        return sortie
    if len(differents) > 1 and not isinstance(a, (ast.stmt, ast.excepthandler, ast.Module)):
        # une expression dont deux enfants changent : un seul changement, à ce nœud
        sortie.append((a, b, chemin))
        return sortie
    for nom, x, y in differents:
        if isinstance(x, ast.AST):
            paires_minimales(x, y, f"{chemin}/{nom}", sortie, limite)
        else:
            _paires_de_listes(a, b, nom, x, y, chemin, sortie, limite)
    return sortie


def _paires_de_listes(a, b, nom, x, y, chemin, sortie, limite):
    """La suite de `paires_minimales` pour un champ liste."""
    if len(x) == len(y):
        diff = [i for i in range(len(x)) if _vidage(x[i]) != _vidage(y[i])]
        if len(diff) == 1 or (x and isinstance(x[0], ast.stmt)):
            for i in diff:
                paires_minimales(x[i], y[i], f"{chemin}/{nom}#{i}", sortie, limite)
            return sortie
        sortie.append((a, b, chemin))
        return sortie
    if x and isinstance(x[0], ast.stmt) or y and isinstance(y[0], ast.stmt):
        vx, vy = [_vidage(s) for s in x], [_vidage(s) for s in y]
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, vx, vy, autojunk=False).get_opcodes():
            if op == "equal":
                continue
            if op == "replace" and i2 - i1 == j2 - j1:
                for k in range(i2 - i1):
                    paires_minimales(x[i1 + k], y[j1 + k], f"{chemin}/{nom}#{i1 + k}", sortie, limite)
            else:
                sortie.append((x[i1:i2], y[j1:j2], f"{chemin}/{nom}#{i1}"))
        return sortie
    sortie.append((a, b, chemin))
    return sortie


def _abstrait(n, noms: dict, profondeur: int = 99) -> str:
    """La forme d'un nœud d'avant : noms non natifs → _0, _1… (par ordre d'apparition), littéraux → ⟨lit:type⟩, attributs et opérateurs
    gardés ; au-delà de `profondeur`, un sous-nœud est réduit à son type."""
    if isinstance(n, list):
        return "[" + ",".join(_abstrait(x, noms, profondeur) for x in n) + "]"
    if not isinstance(n, ast.AST):
        return repr(n)
    if isinstance(n, ast.Name):
        if n.id in NOMS_NATIFS:
            return n.id
        return noms.setdefault(n.id, f"_{len(noms)}")
    if isinstance(n, ast.Constant):
        if n.value is None or isinstance(n.value, bool):
            return repr(n.value)
        return f"⟨lit:{type(n.value).__name__}⟩"
    if profondeur <= 0:
        return type(n).__name__
    parts = [f"{nom}={_abstrait(v, noms, profondeur - 1)}" for nom, v in _champs(n) if v is not None and v != []]
    return f"{type(n).__name__}({','.join(parts)})"


def cles_de_forme(avant) -> list[str]:
    """À quoi ça sert : les clés de repli d'un nœud d'avant (cas 13), de la plus précise à la plus grossière.
    Exemple : `self.assertEquals` → ["Attribute(value=self,attr='assertEquals')", "Attribute(value=self,attr='assertEquals')"
    (profondeur 1), "Attribute"].
    Ce qu'elle fait : forme abstraite entière ; forme à un étage ; type seul (une liste d'instructions : « [n instructions] »)."""
    if isinstance(avant, list):
        return [f"[{len(avant)}:" + ",".join(type(s).__name__ for s in avant) + "]", f"[{min(len(avant), 3)}]", "[liste]"]
    return [_abstrait(avant, {}), _abstrait(avant, {}, 1), type(avant).__name__]


def _index_avant(avant) -> dict:
    """vidage → chemin relatif, pour chaque sous-nœud d'avant (le moins profond gagne)."""
    index = {}

    def marcher(n, chemin):
        if isinstance(n, list):
            for i, x in enumerate(n):
                marcher(x, f"{chemin}#{i}")
            return
        if not isinstance(n, ast.AST):
            return
        index.setdefault(_vidage(n), chemin or "@")
        for nom, v in _champs(n):
            marcher(v, f"{chemin}.{nom}")
    marcher(avant, "")
    return index


def gabarit_de_transformation(avant, apres) -> str:
    """À quoi ça sert : l'attendu (et les options) du cas 13 — la forme d'après écrite RELATIVEMENT à celle d'avant, donc applicable à
    tout nœud de même forme.
    Exemple : avant `d[k]`, après `d.get(k)` → "Call(func=Attribute(value=@.value,attr='get'),args=[@.slice])" ; avant `except:`, après
    `except Exception:` → "ExceptHandler(type=Exception,body=@.body)".
    Ce qu'elle fait : tout sous-arbre d'après identique à un sous-arbre d'avant devient son chemin (`@…`) ; un nom neuf non natif devient
    ⟨nom⟩, un littéral neuf ⟨lit:type⟩ (les feuilles neuves sont remplies par d'autres tuteurs) ; le reste (types, attributs, opérateurs)
    est écrit tel quel."""
    index = _index_avant(avant)

    def rel(n):
        if isinstance(n, list):
            return "[" + ",".join(rel(x) for x in n) + "]"
        if not isinstance(n, ast.AST):
            return repr(n)
        v = _vidage(n)
        if v in index:
            return "@" + index[v] if index[v] != "@" else "@"
        if isinstance(n, ast.Name):
            return n.id if n.id in NOMS_NATIFS else "⟨nom⟩"
        if isinstance(n, ast.Constant):
            if n.value is None or isinstance(n.value, bool):
                return repr(n.value)
            return f"⟨lit:{type(n.value).__name__}⟩"
        parts = [f"{nom}={rel(x)}" for nom, x in _champs(n) if x is not None and x != []]
        return f"{type(n).__name__}({','.join(parts)})"
    return rel(apres)


def chemins_d_avant(avant) -> set:
    """Les chemins relatifs des sous-nœuds d'avant (pour `gabarit_applicable`, calculés une fois par nœud)."""
    chemins = set()

    def marcher(n, chemin):
        if isinstance(n, list):
            for i, x in enumerate(n):
                marcher(x, f"{chemin}#{i}")
            return
        if not isinstance(n, ast.AST):
            return
        chemins.add(chemin)
        for nom, v in _champs(n):
            marcher(v, f"{chemin}.{nom}")
    marcher(avant, "")
    return chemins


def gabarit_applicable(gabarit: str, avant, chemins: set | None = None) -> bool:
    """Un gabarit ne s'offre que si chaque chemin `@…` qu'il cite existe dans le nœud d'avant."""
    chemins = chemins if chemins is not None else chemins_d_avant(avant)
    for c in re.findall(r"@[.#\w]*", gabarit):
        if c != "@" and c[1:] not in chemins:
            return False
    return True


class TuteurTransformations:
    """Cas 13 — les transformations attestées d'une forme.

    À quoi ça sert : quand le nœud à modifier est choisi, proposer sa forme d'après parmi celles vues dans les commits du train.
    Exemple : nœud `self.assertEquals` → [Option("Attribute(value=@.value,attr='assertEqual')", …), …].
    Ce qu'elle fait : cherche la clé de forme la plus précise qui a des comptes, puis complète avec les clés plus grossières (repli) ; un
    gabarit n'est offert que s'il est applicable au nœud ; score = étage (3, 2, 1) + part du compte à cet étage. `table` :
    {clé: Counter(gabarit → compte)}."""

    def __init__(self, table: dict, largeur: int = 50):
        self.table = table
        self.largeur = largeur

    def __call__(self, contexte: dict) -> list[Option]:
        avant = contexte["avant"]
        chemins = chemins_d_avant(avant)
        vus = set()
        sortie = []
        for etage, cle in zip((3.0, 2.0, 1.0), cles_de_forme(avant)):
            compte = self.table.get(cle)
            if not compte:
                continue
            total = sum(compte.values())
            for g, c in sorted(compte.items(), key=lambda x: (-x[1], x[0]))[: 4 * self.largeur]:
                if g in vus or not gabarit_applicable(g, avant, chemins):
                    continue
                vus.add(g)
                sortie.append(Option(g, etage + c / total, "historique"))
            if len(sortie) >= self.largeur:
                break
        return sortie[: self.largeur]


def carte_des_imports(arbre: ast.AST) -> dict:
    """`import numpy as np` → {"np": "numpy"} ; `from os import path` → {"path": "os.path"}."""
    carte = {}
    for n in ast.walk(arbre):
        if isinstance(n, ast.Import):
            for a in n.names:
                carte[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            for a in n.names:
                carte[a.asname or a.name] = f"{n.module}.{a.name}"
    return carte


def nom_d_api(func: ast.AST, imports: dict) -> str | None:
    """À quoi ça sert : le nom d'une API appelée, comparable d'un fichier à l'autre.
    Exemple : `np.array` avec `import numpy as np` → "numpy.array" ; `self.assertEquals` → "self.assertEquals" ; `x.has_key` → "·.has_key".
    Ce qu'elle fait : résout la tête par les imports du fichier ; une tête qui n'est ni un module importé, ni `self`/`cls`, ni un natif
    devient « · »."""
    parties = []
    n = func
    while isinstance(n, ast.Attribute):
        parties.append(n.attr)
        n = n.value
    if not isinstance(n, ast.Name):
        if parties:
            return "·." + ".".join(reversed(parties[:1]))
        return None
    tete = n.id
    if tete in imports:
        tete = imports[tete]
    elif tete not in NOMS_NATIFS:
        if parties:
            return "·." + parties[0]
        return tete
    return ".".join([tete] + list(reversed(parties)))


def changements_d_api(a: ast.AST, b: ast.AST, imports_a: dict, imports_b: dict, sortie=None, paires=None):
    """À quoi ça sert : les exemples et les comptes du cas 17.
    Exemple : avant `os.popen(cmd).read()`, après `subprocess.check_output(cmd)` alignés au même endroit → [("os.popen",
    "subprocess.check_output")].
    Ce qu'elle fait : pour chaque paire minimale (avant, après), cherche l'appel le plus extérieur de chaque côté et compare les noms
    d'API ; garde la paire quand ils diffèrent."""
    sortie = [] if sortie is None else sortie
    for x, y, chemin in (paires if paires is not None else paires_minimales(a, b)):
        if not isinstance(x, ast.AST) or not isinstance(y, ast.AST):
            continue
        if chemin.endswith("/func"):
            # le nœud qui diffère est la tête d'un appel : `self.assertEquals` → `self.assertEqual`
            nx, ny = nom_d_api(x, imports_a), nom_d_api(y, imports_b)
            if nx and ny and nx != ny:
                sortie.append((nx, ny))
            continue
        # sinon : exactement une API appelée disparaît et une autre apparaît dans le nœud qui change
        ax = {nom_d_api(n.func, imports_a) for n in ast.walk(x) if isinstance(n, ast.Call)} - {None}
        ay = {nom_d_api(n.func, imports_b) for n in ast.walk(y) if isinstance(n, ast.Call)} - {None}
        retirees, ajoutees = ax - ay, ay - ax
        if len(retirees) == 1 and len(ajoutees) == 1:
            sortie.append((next(iter(retirees)), next(iter(ajoutees))))
    return sortie


def cles_d_api(nom: str) -> list[str]:
    """Clés de repli du cas 17 : le nom entier (« os.popen »), puis le dernier morceau (« .popen »)."""
    return [nom, "." + nom.rsplit(".", 1)[-1]]


class TuteurApiRemplacante:
    """Cas 17 — l'API qui remplace une API.

    À quoi ça sert : quand un appel doit changer d'API, proposer les API qui l'ont remplacé dans les commits du train.
    Exemple : `self.assertEquals` → [Option("self.assertEqual", 3.9, "historique"), Option("self.assertItemsEqual", 3.01, …)].
    Ce qu'elle fait : table {clé: Counter(api d'après → compte)} ; nom entier d'abord, puis dernier morceau ; score = étage + part ; une
    option de l'étage « dernier morceau » garde la tête de l'appel d'avant (`self.` + `assertEqual`)."""

    def __init__(self, table: dict, largeur: int = 50):
        self.table = table
        self.largeur = largeur

    def __call__(self, contexte: dict) -> list[Option]:
        api = contexte["api"]
        vus, sortie = set(), []
        tete = api.rsplit(".", 1)[0] if "." in api else ""
        for etage, cle in zip((2.0, 1.0), cles_d_api(api)):
            compte = self.table.get(cle)
            if not compte:
                continue
            total = sum(compte.values())
            for g, c in sorted(compte.items(), key=lambda x: (-x[1], x[0])):
                if etage == 1.0 and g.startswith("·."):
                    g = (tete + g[1:]) if tete else g[2:]
                if g in vus or g == api:
                    continue
                vus.add(g)
                sortie.append(Option(g, etage + c / total, "historique"))
        return sortie[: self.largeur]


# ═══════════════════════════════════════════ cas 14 : la correction selon la signature d'erreur ═══════════════════════════════════════════

COMPARAISONS_INVERSES = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}


def _locales(definition) -> list[str]:
    noms = [a.arg for a in definition.args.posonlyargs + definition.args.args + definition.args.kwonlyargs]
    for n in _noeuds_propres(definition):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            noms.append(n.id)
    return list(dict.fromkeys(noms))


def _noeuds_propres(definition):
    pile = list(ast.iter_child_nodes(definition))
    while pile:
        n = pile.pop(0)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        yield n
        pile.extend(ast.iter_child_nodes(n))


def corrections_candidates(definition) -> list[dict]:
    """À quoi ça sert : la liste fermée des corrections concrètes d'une fonction (cas 14), sans rien savoir de l'erreur.
    Exemple : dans `def f(n): if n < 3: return n` → [{sorte: "comparaison", ligne: 1, de: "<", vers: "<=", …}, {sorte: "constante", de: 3,
    vers: 2}, {sorte: "constante", de: 3, vers: 4}, {sorte: "condition_niée", …}, …].
    Ce qu'elle fait : les six opérations inverses des mutations de P4 sur chaque nœud de la fonction (sans descendre dans une définition
    emboîtée) : opérateur de comparaison basculé, `and` ↔ `or`, entier ± 1, nom renvoyé remplacé par un autre nom local, `not` retiré ou
    ajouté devant la condition d'un `if` / `while`, et un nom local ajouté comme argument positionnel à chaque rang d'un appel. Chaque
    candidate porte une fonction `appliquer(arbre)` qui fait le changement sur une copie."""
    locales = _locales(definition)
    # un argument retiré peut être un nom global lu ailleurs dans la fonction : les noms lus (hors natifs) s'ajoutent aux locales
    lus = [n.id for n in _noeuds_propres(definition) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in NOMS_NATIFS]
    arguments = list(dict.fromkeys(locales + lus))
    parametres = {a.arg for a in definition.args.posonlyargs + definition.args.args + definition.args.kwonlyargs}
    # un nom mort : posé (ou paramètre) mais jamais lu — la trace logique d'un argument retiré ou d'un renvoi changé
    morts = set(locales) - {n.id for n in _noeuds_propres(definition) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    sortie = []

    def ajouter(sorte, n, **plus):
        sortie.append({"sorte": sorte, "ligne": getattr(n, "lineno", 0), "col": getattr(n, "col_offset", 0), "type": type(n).__name__,
                       **plus})

    for n in _noeuds_propres(definition):
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in COMPARAISONS_INVERSES:
            ajouter("comparaison", n, de=type(n.ops[0]).__name__, vers=COMPARAISONS_INVERSES[type(n.ops[0])].__name__)
        elif isinstance(n, ast.BoolOp) and len(n.values) == 2:
            ajouter("booléen", n, de=type(n.op).__name__, vers="Or" if isinstance(n.op, ast.And) else "And")
        elif isinstance(n, ast.Call) and not any(isinstance(x, ast.Starred) for x in n.args) and not any(k.arg is None for k in n.keywords):
            for rang in range(len(n.args) + 1):
                for nom in arguments:
                    ajouter("argument_supprimé", n, rang=rang, nom=nom, appel=nom_d_api(n.func, {}) or "",
                            detail=(int(any(isinstance(x, ast.Name) and x.id == nom for x in n.args)), int(rang == len(n.args)),
                                    int(nom in morts)))
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            for v in sorted({n.value - 1, n.value + 1}):
                ajouter("constante", n, de=n.value, vers=v)
        elif isinstance(n, ast.Return) and isinstance(n.value, ast.Name):
            for nom in locales:
                if nom != n.value.id:
                    ajouter("renvoi", n.value, de=n.value.id, vers=nom, detail=(int(nom in parametres), int(nom in morts)))
        if isinstance(n, (ast.If, ast.While)):
            c = n.test
            if isinstance(c, ast.UnaryOp) and isinstance(c.op, ast.Not):
                ajouter("condition_niée", n, de="not", vers="")
            elif isinstance(c, (ast.Name, ast.Attribute, ast.Call, ast.Subscript, ast.Compare)):
                ajouter("condition_niée", n, de="", vers="not")
    return sortie


def appliquer_correction(arbre_fonction: ast.AST, c: dict) -> ast.AST:
    """Rend une copie de la fonction où la correction `c` est faite (repère : sorte, ligne, colonne, type du nœud)."""
    import copy
    f = copy.deepcopy(arbre_fonction)
    for n in _noeuds_propres(f):
        cible = n
        if c["sorte"] == "condition_niée":
            if not isinstance(n, (ast.If, ast.While)) or (n.lineno, n.col_offset) != (c["ligne"], c["col"]):
                continue
            n.test = n.test.operand if c["de"] == "not" else ast.UnaryOp(op=ast.Not(), operand=n.test)
            return f
        if type(cible).__name__ != c["type"] or (getattr(n, "lineno", 0), getattr(n, "col_offset", 0)) != (c["ligne"], c["col"]):
            continue
        s = c["sorte"]
        if s == "comparaison":
            n.ops[0] = getattr(ast, c["vers"])()
        elif s == "booléen":
            n.op = getattr(ast, c["vers"])()
        elif s == "argument_supprimé":
            n.args.insert(c["rang"], ast.Name(id=c["nom"], ctx=ast.Load()))
        elif s == "constante":
            n.value = c["vers"]
        elif s == "renvoi":
            n.id = c["vers"]
        return f
    return f


def signature_d_erreur(trace: list[dict]) -> dict:
    """À quoi ça sert : ce que le tuteur du cas 14 lit d'une trace de test rouge.
    Exemple : [{"exception": "TypeError", "message": "f() missing 1 required positional argument: 'nom'"}] → {"exception": "TypeError",
    "forme": "missing", "manquant": "nom", "appele": "f", "comparaison": None}.
    Ce qu'elle fait : prend le premier échec ; classe le message (missing, not subscriptable, unpack, NoneType, assert ==, …) ; garde le
    nom du paramètre manquant et la fonction appelée quand le message les dit, l'opérateur de l'assertion."""
    if not trace:
        return {"exception": "aucune", "forme": "", "manquant": None, "appele": None, "comparaison": None}
    t = trace[0]
    msg = t.get("message") or ""
    forme = "autre"
    manquant = appele = None
    m = re.search(r"(\w[\w.]*)\(\) missing \d+ required positional argument[s]?: '(\w+)'", msg)
    m2 = re.match(r"(\w[\w.]*)(?:\(\) takes| expected) .*argument", msg)
    if m:
        forme, appele, manquant = "missing", m.group(1).rsplit(".", 1)[-1], m.group(2)
    elif m2:
        # « len() takes exactly one argument (0 given) », « isinstance expected 2 arguments, got 1 »
        forme, appele = "nb_arguments", m2.group(1).rsplit(".", 1)[-1]
    elif "NoneType" in msg:
        forme = "NoneType"
    elif "not subscriptable" in msg:
        forme = "subscriptable"
    elif "unpack" in msg:
        forme = "unpack"
    elif "not iterable" in msg:
        forme = "iterable"
    elif msg.startswith("assert"):
        forme = "assert"
    elif "index out of range" in msg:
        forme = "index"
    # une variable nommée par le message : « cannot access local variable 'x' », « name 'x' is not defined »
    m3 = re.search(r"(?:local variable|name) '(\w+)'", msg)
    if m3 and forme == "autre":
        forme = "variable"
    comp = (t.get("comparaison") or {}).get("op")
    return {"exception": t.get("exception") or "?", "forme": forme, "manquant": manquant, "appele": appele, "comparaison": comp,
            "variable": m3.group(1) if m3 else None}


def traits_de_correction(c: dict, sig: dict, lignes_trace: set[int]) -> tuple:
    """Les traits d'une correction candidate face à une signature : (sorte, sur une ligne de la trace, nom = paramètre manquant, appel =
    fonction du message, détail propre à la sorte). Le détail : argument → (nom déjà argument de l'appel, ajouté en dernier) ; renvoi →
    le nom proposé est un paramètre ; constante → (vers le haut, valeur d'avant 0 ou 1) ; comparaison, booléen, négation → l'opérateur
    présent."""
    sur_trace = int(c["ligne"] in lignes_trace)
    nom_ok = appel_ok = 0
    s = c["sorte"]
    if s == "argument_supprimé":
        nom_ok = int(sig.get("manquant") is not None and c["nom"] == sig["manquant"])
        appel_ok = int(sig.get("appele") is not None and c.get("appel", "").rsplit(".", 1)[-1] == sig["appele"])
        detail = c.get("detail")
    elif s == "renvoi":
        detail = c.get("detail")
        nom_ok = int(sig.get("variable") is not None and c["de"] == sig["variable"])     # le nom renvoyé est celui que l'erreur nomme
    elif s == "constante":
        detail = (int(c["vers"] > c["de"]), int(c["de"] in (0, 1)))
    else:
        detail = c.get("de")
    return (s, sur_trace, nom_ok, appel_ok, str(detail))


class TuteurCorrectionErreur:
    """Cas 14 — la correction selon la signature d'erreur.

    À quoi ça sert : un test est rouge après une modification de la fonction F ; rendre les corrections concrètes de F rangées par ce que
    la trace dit.
    Exemple (train de reflexion-v3) : TypeError « Index.fichier_de() missing 1 required positional argument: 'noeud' » → en tête : ajouter
    l'argument `noeud` à l'appel de `fichier_de` (au rang compté le plus probable).
    Ce qu'elle fait : candidates = `corrections_candidates(F)` ; score = log P(sorte | exception, forme du message, opérateur de
    l'assertion) + log P(cette candidate est la juste | ses traits, la sorte juste est la sienne), les deux comptées sur les réparations
    du train (repli : clés plus courtes). Les tables : {"sorte|sig": {clé: {sorte: n}}, "juste|traits": {clé: [justes, vues]}}."""

    def __init__(self, tables: dict):
        self.tables = tables

    def p_sorte(self, sig: dict, sorte: str) -> float:
        t = self.tables["sorte|sig"]
        for cle in (f"{sig['exception']}|{sig['forme']}|{sig['comparaison']}", f"{sig['exception']}|{sig['forme']}", sig["exception"], "*"):
            c = t.get(cle)
            if c and sum(c.values()) >= 5:
                return (c.get(sorte, 0) + 0.2) / (sum(c.values()) + 1.2)
        return 1 / 6

    def p_juste(self, traits: tuple) -> float:
        t = self.tables["juste|traits"]
        for cle in (str(traits), str(traits[:4]), str(traits[:2]), str(traits[:1])):
            c = t.get(cle)
            if c and c[1] >= 5:
                return (c[0] + 0.1) / (c[1] + 1)
        return 0.01

    def __call__(self, contexte: dict) -> list[Option]:
        definition = contexte["definition"]
        sig = contexte["signature"]
        lignes = set(contexte.get("lignes_trace", ()))
        cands = corrections_candidates(definition)
        traits = [traits_de_correction(c, sig, lignes) for c in cands]
        sortie = []
        for c, t in zip(cands, traits):
            score = math.log(self.p_sorte(sig, c["sorte"])) + math.log(self.p_juste(t))
            sortie.append(Option(cle_de_correction(c), score, "historique"))
        return sortie


def cle_de_correction(c: dict) -> str:
    """L'identité d'une correction candidate (comparée à l'attendu)."""
    plus = {k: v for k, v in c.items() if k not in ("appel",)}
    return "|".join(f"{k}={plus[k]}" for k in sorted(plus))


def compter_tables_correction(taches) -> dict:
    """À quoi ça sert : les comptes du cas 14, côté train.
    Exemple : taches = [(définition mutée, signature, lignes de la trace, clé de la correction juste), …].
    Ce qu'elle fait : compte la sorte juste par signature (quatre niveaux de repli), et pour chaque candidate ses traits avec juste / vue."""
    sorte_sig: dict = defaultdict(Counter)
    juste: dict = defaultdict(lambda: [0, 0])
    for definition, sig, lignes, cle_juste, sorte_juste in taches:
        for cle in (f"{sig['exception']}|{sig['forme']}|{sig['comparaison']}", f"{sig['exception']}|{sig['forme']}", sig["exception"], "*"):
            sorte_sig[cle][sorte_juste] += 1
        for c in corrections_candidates(definition):
            if c["sorte"] != sorte_juste:
                continue                     # P(juste | traits, la sorte juste est celle de la candidate)
            t = traits_de_correction(c, sig, set(lignes))
            y = int(cle_de_correction(c) == cle_juste)
            for cle in (str(t), str(t[:4]), str(t[:2]), str(t[:1])):
                juste[cle][0] += y
                juste[cle][1] += 1
    return {"sorte|sig": {k: dict(v) for k, v in sorte_sig.items()}, "juste|traits": dict(juste)}


# ═══════════════════════════════════════════ cas 40 : la factorisation de doublons ═══════════════════════════════════════════

def _forme_clone(stmts: list[ast.stmt]) -> tuple[str, list[str], int]:
    """La forme d'une suite d'instructions avec ses feuilles en trous : (clé, feuilles dans l'ordre, nombre de nœuds)."""
    feuilles = []
    nb = 0

    def reference(n) -> bool:
        """Un nom ou une chaîne d'attributs sur un nom (`out`, `sys.stderr`, `self.x`) : une référence, donc un trou possible."""
        while isinstance(n, ast.Attribute):
            n = n.value
        return isinstance(n, ast.Name)

    def f(n):
        nonlocal nb
        if isinstance(n, list):
            return "[" + ",".join(f(x) for x in n) + "]"
        if not isinstance(n, ast.AST):
            return repr(n)
        nb += 1
        if isinstance(n, (ast.Name, ast.Attribute)) and reference(n):
            feuilles.append(ast.unparse(n))
            nb += sum(1 for _ in ast.walk(n)) - 1
            return "N"
        if isinstance(n, ast.Constant):
            feuilles.append(repr(n.value))
            return "C"
        if isinstance(n, ast.Call):
            # la fonction appelée reste écrite (`print`, `.write`) ; sa base (`out`, `sys.stderr`) est un trou
            fn = n.func
            if isinstance(fn, ast.Name):
                tete = f"F:{fn.id}"
            elif isinstance(fn, ast.Attribute):
                nb += 1
                tete = f"A({f(fn.value)}).{fn.attr}"
            else:
                tete = f(fn)
            return f"Call({tete}," + f(n.args) + "," + ",".join(f"{k.arg}={f(k.value)}" for k in n.keywords) + ")"
        return f"{type(n).__name__}(" + ",".join(f"{k}={f(v)}" for k, v in _champs(n) if v is not None and v != []) + ")"
    cle = f(stmts)
    return cle, feuilles, nb


PENALITE_PARAMETRE = 6     # un paramètre de plus coûte autant que 6 nœuds partagés : une instruction voisine qui ne diffère que par
                           # ses feuilles (`x = 1` / `y = 2`) n'est pas avalée dans la fenêtre au prix de deux paramètres


def tuteur_factorisation(contexte: dict, taille_min: int = 12, fenetre_max: int = 8) -> list[Option]:
    """Cas 40 — la factorisation de doublons (logique pure : aucune table).

    À quoi ça sert : proposer les groupes de blocs de même forme qu'une fonction nouvelle remplacerait, avec les feuilles qui diffèrent
    comme paramètres.
    Exemple : deux blocs `a = load(p1); a.check(); out.append(a)` et `b = load(p2); b.check(); out.append(b)` → Option(((3, 5), (7, 9)),
    score, "schéma") avec 2 paramètres (le nom local, le chemin).
    Ce qu'elle fait : pour chaque liste d'instructions du fichier et chaque fenêtre de 1 à `fenetre_max` instructions consécutives, la
    forme où noms et littéraux sont des trous ; groupe les fenêtres de même forme (au moins `taille_min` nœuds), garde des membres qui ne
    se chevauchent pas ; score = (membres − 1) × nœuds − PENALITE_PARAMETRE × paramètres (suites de valeurs qui diffèrent entre membres).
    Une option contenue dans une plus grande de mêmes membres est retirée. `contexte["details"]`, s'il est une liste, reçoit les paramètres."""
    try:
        arbre = contexte.get("arbre") or ast.parse(contexte["texte"])
    except SyntaxError:
        return []
    groupes: dict = defaultdict(list)
    for n in ast.walk(arbre):
        for nom, v in _champs(n):
            if not (isinstance(v, list) and v and isinstance(v[0], ast.stmt)):
                continue
            for i in range(len(v)):
                for L in range(1, fenetre_max + 1):
                    if i + L > len(v):
                        break
                    w = v[i:i + L]
                    if any(isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)) for s in w):
                        break
                    cle, feuilles, nb = _forme_clone(w)
                    if nb < taille_min:
                        continue
                    groupes[cle].append((w[0].lineno, w[-1].end_lineno, tuple(feuilles), nb))
    options = []
    for cle, membres in groupes.items():
        if len(membres) < 2:
            continue
        membres.sort()
        garde = []
        for m in membres:
            if all(m[0] > g[1] or m[1] < g[0] for g in garde):
                garde.append(m)
        if len(garde) < 2:
            continue
        nb = garde[0][3]
        # un paramètre = une suite de valeurs qui diffère entre membres (« a, b » aux trois places où était `m` : un seul paramètre)
        params = len({pos for pos in zip(*[g[2] for g in garde]) if len(set(pos)) > 1})
        score = (len(garde) - 1) * nb - PENALITE_PARAMETRE * params
        options.append((tuple((g[0], g[1]) for g in garde), score, params))
    # retirer une option contenue dans une plus grande de mêmes membres
    options.sort(key=lambda o: -o[1])
    gardees = []
    for o in options:
        if any(len(o[0]) <= len(g[0]) and all(any(gg[0] <= a and b <= gg[1] for gg in g[0]) for a, b in o[0]) for g in gardees):
            continue
        gardees.append(o)
    if isinstance(contexte.get("details"), list):
        contexte["details"].extend(gardees)
    return [Option(o[0], float(o[1]), "schéma") for o in gardees]


def _jetons(texte: str) -> list[str]:
    return re.findall(r"\w+|[^\s\w]", texte)


def detecter_factorisation(avant: str, apres: str) -> dict | None:
    """À quoi ça sert : l'attendu du cas 40, tiré d'un vrai commit.
    Exemple : un commit qui ajoute `def _charger(p)` appelée 2 fois, là où deux blocs de 3 lignes ont été retirés → {"fonction":
    "_charger", "parametres": 1, "blocs": [(12, 14), (20, 22)]}.
    Ce qu'elle fait : une fonction neuve (nom absent d'avant) appelée au moins deux fois dans le fichier d'après ; pour chaque ligne
    d'après qui l'appelle, le morceau de diff qui la contient doit retirer au moins une ligne non blanche d'avant, et ces lignes retirées
    doivent ressembler au corps de la fonction neuve (rapport de difflib sur les jetons ≥ 0,5 ; corps d'au moins 8 jetons) ; au moins
    deux tels morceaux distincts. Ce critère est indépendant de celui du tuteur (formes exactes). Rend None sinon."""
    try:
        ta, tb = ast.parse(avant), ast.parse(apres)
    except SyntaxError:
        return None
    noms_avant = {n.name for n in ast.walk(ta) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    neuves = {n.name: n for n in ast.walk(tb) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name not in noms_avant}
    if not neuves:
        return None
    a, b = avant.splitlines(), apres.splitlines()
    morceaux = [(i1, i2, j1, j2) for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]
    for nom, d in neuves.items():
        appels = [n for n in ast.walk(tb) if isinstance(n, ast.Call) and ((isinstance(n.func, ast.Name) and n.func.id == nom) or
                                                                          (isinstance(n.func, ast.Attribute) and n.func.attr == nom))]
        appels = [c for c in appels if not (d.lineno <= c.lineno <= d.end_lineno)]
        if len(appels) < 2:
            continue
        corps = [s for s in d.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str))]
        jetons_corps = _jetons("\n".join(ast.get_source_segment(apres, s) or "" for s in corps))
        if len(jetons_corps) < 8:
            continue
        blocs = set()
        for c in appels:
            for i1, i2, j1, j2 in morceaux:
                if j1 < c.lineno <= j2 and any(a[i].strip() for i in range(i1, i2)):
                    # le bloc retiré doit ressembler au corps de la fonction neuve (jetons, rapport ≥ 0,5) : une vraie factorisation,
                    # pas une aide neuve appelée à deux endroits sans rapport
                    if difflib.SequenceMatcher(None, _jetons("\n".join(a[i1:i2])), jetons_corps, autojunk=False).ratio() >= 0.5:
                        blocs.add((i1 + 1, i2))
        if len(blocs) >= 2:
            nparams = len(d.args.args) - (1 if d.args.args and d.args.args[0].arg in ("self", "cls") else 0)
            return {"fonction": nom, "parametres": nparams, "blocs": sorted(blocs)}
    return None


def option_de_factorisation_juste(valeur, attendu) -> bool:
    """Une option (membres) est juste si au moins deux de ses membres recouvrent deux blocs distincts de l'attendu."""
    blocs = attendu["blocs"] if isinstance(attendu, dict) else attendu
    touches = set()
    for a, b in valeur:
        for k, (x, y) in enumerate(blocs):
            if a <= y and x <= b:
                touches.add(k)
    return len(touches) >= 2
