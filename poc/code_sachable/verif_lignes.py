"""I7 de PLAN-RAISONNEMENT, parties 2 et 3 : prédire les propriétés de la valeur que la prochaine ligne doit produire, et vérifier dans
la recherche chaque ligne exécutée contre cette valeur attendue.

À quoi ça sert : la recherche d'I2 (`recherche_valeurs.py`) range un début de programme par la proximité de ses variables à la SORTIE
FINALE. Une ligne intermédiaire juste (`v1 = list(map(int, str(n)))` pour « somme des chiffres de n ») est loin de la sortie (une liste
contre un nombre : proximité 0) et passe derrière des lignes fausses qui rendent un nombre. Ici chaque ligne est notée par l'accord entre
la valeur qu'elle produit vraiment et la valeur qu'une ligne à cette place devrait produire (PLAN-RAISONNEMENT §5, point 2).

INTERFACE (pour l'assemblage) :
    from code_sachable.verif_lignes import brancher
    moteur = systeme.construire(options, budget, temps)          # ou solveur_valeurs / solveur_blocs / solveur_i5
    moteur = brancher(moteur)                                     # « --verif-lignes » : mode « predit » (défaut), sans la référence
    moteur = brancher(moteur, mode="trace")                       # entraînement (C6) : la référence est connue, ses valeurs servent
    r = moteur.resoudre(tache, bac, tache["tests"])               # même sortie que la recherche d'I2, plus r["stats"]["I7 …"]
  OPTION QUI L'ACTIVE : `brancher` (dans `systeme.construire`, après la construction du moteur, quand `o["verif_lignes"]`, en
  dernier : le mélange se pose devant toute autre classe, `--appris` compris) ; réglages `REGLAGES_I7` (`mu` accord du prédicteur,
  `mu_j` juge de ligne, `rho` / `lam_r` remontée — à 0 par défaut —, `beta` batterie sur une variable égale à la sortie, `coupe`
  contradiction, `verts` batterie sur les verts, `tau` mode trace). Avec `--accord` (I6), `resoudre_avec_accord` passe son
  `BacQuiContinue` : le bac vérifiant se pose dessus, les verts passent à I6 sans contrôle de batterie (I6 a la sienne). Lanceur de
  fumée : `python -m code_sachable.verif_lignes fumee --verif-lignes` (voir en bas). Fichiers lus (une fois par processus) :
  `poc/data/raisonnement/i7-lignes-verifiees/predicteur.json` (`… verif_lignes entrainer`) et `juge.json` (`… verif_lignes juge`).
  Absent → la pièce tourne sans (aucune erreur).

Définitions, sur des cas réels.
- **Le contexte d'une tâche** (`contexte`) : ce que le solveur sait sans la référence — la sorte de la sortie attendue (« n » nombre, « l »
  liste…, `traces.SORTES`), celle de l'entrée principale (le premier argument qui a une longueur), la **relation entrée → sortie** des 3
  exemples visibles (pour 9 propriétés de `traces.PROPRIETES` : « 1 » vraie sur les trois, « 0 » fausse sur les trois, « - » sinon) et la
  **classe de mots** de l'énoncé (« tri », « compte », « somme »…, `MOTS`). MBPP 12 (« sort a given matrix … according to the sum of its
  rows ») : sortie « l », entrée « l », relation `0110100--` (même longueur, même contenu que l'entrée, croissante, pas vide), mot « tri ».
- **Le pas** : une instruction du corps au niveau 0, de sorte « affecte » (`=`), « augmente » (`+=`), « mute » (`x.append(…)`) ou
  « bloc » (for, while, if… : la valeur est lue quand le bloc est fini), et son rang parmi les pas (0, 1, 2 et plus).
- **Le prédicteur** (`Predicteur`) : une table de comptes apprise sur les traces de référence (`traces.py` : MBPP train et prompt, les
  fonctions de la fabrique d'I4, les fonctions courtes du corpus de C2) ; pour un (contexte, pas), la probabilité de chaque propriété de
  la valeur écrite (« égale à la sortie », « même longueur que l'entrée », « liste »…). Repli du plus précis au plus général
  (`NIVEAUX`) : le premier niveau qui a au moins `SUPPORT_MIN` pas d'entraînement pour cette propriété répond.
- **L'accord d'une ligne** : pour chaque nom écrit par la ligne et chaque entrée visible, la moyenne, sur les propriétés prédites avec
  assurance (P ≥ 0,8 ou ≤ 0,2), de P si la propriété est vraie sur la valeur réelle, 1 − P sinon ; l'accord de la ligne est le meilleur
  de ses noms. Une **contradiction** : une propriété prédite à P ≥ 0,985 (ou ≤ 0,015, support ≥ 40) que la valeur réelle dément.
- **La remontée** (calque des effets remonté depuis la sortie) : une valeur v telle qu'une opération de `traces.OPS_UN_PAS` (`len`,
  `sum`, `sorted`, `''.join`…) mène de v à la sortie attendue, sur les trois entrées visibles : la ligne est à un pas du but ; le nom de
  l'opération est relevé au trou de la fonction appelée par le `return` (`lam_r`).
- **La batterie d'I6** (`accord.batterie`) : les propriétés que l'énoncé annonce et que les 3 tests confirment ; quand une variable vaut
  la sortie attendue sur les trois entrées visibles, sa valeur sur les entrées tirées est confrontée à la batterie ; un programme complet
  vert qui la viole sur les entrées tirées d'I6 est rendu « rouge » à la recherche (qui continue), et rendu seulement si aucun autre vert
  n'est trouvé.

Ce que la recherche en fait (le mélange `AvecVerifLignes`, posé devant la classe du moteur par `brancher` ; aucun module d'I2 n'est
modifié) : le bac passé à la recherche est enveloppé (`BacVerifiant`) ; chaque lot de débuts de programme qu'I2 envoie au bac est
réécrit pour que le fils relève aussi, pour les noms écrits par la dernière instruction de chaque début, le code des propriétés
(`traces.AIDE_PROPRIETES`, le même code que pour les traces) ; la réponse d'I2 n'est pas touchée. Puis, pour chaque début gardé par I2 :
V (la valeur de branche d'I2) reçoit + μ · (accord − 0,93) / 0,07 + μ_j · borne(log(P_juge / P̄) / log 4, ±1) + ρ si remontée − β si la
batterie est violée ; une ligne dont tous les noms sont en contradiction est coupée (`coupe`).
- **Le juge de ligne** (`JugeDeLigne`) : une régression logistique (≈ 400 poids) qui donne P(la valeur écrite est sur le chemin d'une
  référence) à partir des propriétés agrégées de la valeur sur les entrées visibles (`agreger` : « 1 » vraie sur toutes, « 0 » fausse
  sur toutes, « - »), de sa sorte, de la sorte de la sortie attendue, de la sorte du pas, de la remontée et de l'accord du prédicteur.
  Appris sur les lignes que la recherche d'I2 exécute pour des tâches de MBPP TRAIN (étiquette par la trace de la référence) ; P̄ = sa
  moyenne sur l'entraînement. Mode « trace » (entraînement, référence connue) : + τ quand une valeur écrite par la ligne
a, sur les trois entrées visibles, la même empreinte qu'une valeur de la trace de la référence (ligne « sur le chemin »).

Commandes (depuis `poc/`) :
    ../.venv/bin/python -m code_sachable.verif_lignes entrainer            # la table, depuis les traces côté entraînement
    ../.venv/bin/python -m code_sachable.verif_lignes mesurer              # précision sur les traces de MBPP validation
    ./lancer.sh ../.venv/bin/python -m code_sachable.verif_lignes fumee --limite 20 --budget 1000 --verif-lignes
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.traces import (AIDE_PROPRIETES, INDICE, MORCEAU, PROPRIETES, SORTES, SORTIE, espace_proprietes,  # noqa: E402
                                  lire_traces, noms_ecrits, sorte_de_pas, taches_a_tracer)

PREDICTEUR = SORTIE / "predicteur.json"
SOURCES_ENTRAINEMENT = ("mbpp-train", "corpus-io", "i4-corpus")
SOURCE_MESURE = "mbpp-validation"
SUPPORT_MIN = 15
ASSURANCE = 0.8              # une propriété compte dans l'accord quand P ≥ 0,8 ou P ≤ 0,2
CONTRADICTION = 0.985        # … et contredit la ligne quand P ≥ 0,985 ou ≤ 0,015
CENTRE = 0.93                # l'accord médian des pas de référence de MBPP validation (mesure du prédicteur) : une ligne au-dessus
                             # est relevée, en dessous abaissée — une ligne notée n'est pas favorisée du seul fait d'être notée
SUPPORT_CONTRADICTION = 40
CIBLES = PROPRIETES + tuple("sorte_" + c for c in SORTES)
# les 9 propriétés de la relation entrée → sortie des exemples visibles
REL = ("égale_entrée", "même_longueur_entrée", "même_contenu_entrée", "sous_ensemble_entrée", "élément_entrée", "croissant", "vide",
       "non_négatif", "entier")
MOTS = (
    ("tri", r"\b(sort\w*|ascending|descending|order\w*)\b"),
    ("compte", r"\b(count\w*|number of|how many|frequency|occurrences?)\b"),
    ("somme", r"\b(sum|total|add\w*)\b"),
    ("max", r"\b(max\w*|largest|biggest|greatest|highest|longest)\b"),
    ("min", r"\b(min\w*|smallest|lowest|least|shortest)\b"),
    ("inverse", r"\b(revers\w*|rotat\w*)\b"),
    ("unique", r"\b(unique|distinct|duplicates?)\b"),
    ("filtre", r"\b(remove\w*|filter\w*|extract\w*|delet\w*|select\w*|common)\b"),
    ("verifie", r"\b(check\w*|whether|determine|is valid|validate)\b"),
    ("produit", r"\b(product|multipl\w*|power|square\w*|cube|factorial)\b"),
    ("convertit", r"\b(convert\w*|replace\w*|transform\w*|change)\b"),
    ("cherche", r"\b(find\w*|search\w*|index|position|locate)\b"),
    ("chaine", r"\b(string\w*|char\w*|words?|letters?|vowels?)\b"),
    ("liste", r"\b(list\w*|arrays?|tuples?|elements?)\b"),
)
NIVEAUX = (("sortie", "entree", "rel", "mot", "sorte", "pos"), ("sortie", "entree", "rel", "sorte", "pos"),
           ("sortie", "entree", "mot", "sorte"), ("sortie", "entree", "sorte"), ("sortie", "sorte"), ("sorte",))
SORTES_DE_PAS = ("affecte", "augmente", "mute", "bloc")


# ═══════════════════════════════ 1. le contexte d'une tâche (sans la référence) ═══════════════════════════════

def classe_de_mots(enonce: str) -> str:
    e = (enonce or "").lower()
    for nom, motif in MOTS:
        if re.search(motif, e):
            return nom
    return "autre"


def _couples_visibles(tache: dict) -> list[tuple[tuple, object]]:
    from code_sachable.recherche_valeurs import lire_but
    but = lire_but(dict(tache, tests=list(tache.get("tests") or [])))
    sortie = []
    for args, att in zip(but["entrees"], but["attendus"]):
        if att is None:
            continue
        try:
            sortie.append((ast.literal_eval(args), ast.literal_eval(att)))
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
    return sortie


def contexte(tache: dict) -> dict:
    """Le contexte d'une tâche, lu dans l'énoncé et les assertions VISIBLES (voir le docstring du module)."""
    E = espace_proprietes()
    couples = _couples_visibles(tache)
    sortes_y = Counter(E["__i7s"](y) for _, y in couples)
    sortes_a = Counter(E["__i7s"](E["__i7principale"](a)) for a, _ in couples)
    rel = []
    for p in REL:
        vals = []
        for a, y in couples:
            code, _ = E["__i7props"](y, a, None, False)
            c = code[INDICE[p]]
            if c != "-":
                vals.append(c)
        rel.append(vals[0] if vals and len(set(vals)) == 1 and len(vals) == len(couples) else "-")
    return {"sortie": sortes_y.most_common(1)[0][0] if sortes_y else "?",
            "entree": sortes_a.most_common(1)[0][0] if sortes_a else "?",
            "rel": "".join(rel), "mot": classe_de_mots(tache.get("enonce", ""))}


def cles_du_pas(ctx: dict, sorte: str, pos: int) -> dict:
    return dict(ctx, sorte=sorte, pos=str(min(pos, 2)))


# ═══════════════════════════════ 2. le prédicteur : une table de comptes ═══════════════════════════════

def observation(code: str, sorte_valeur: str) -> dict[str, bool]:
    """Les cibles observées d'une valeur : ses propriétés définies et sa sorte."""
    obs = {p: c == "1" for p, c in zip(PROPRIETES, code) if c != "-"}
    for c in SORTES:
        obs["sorte_" + c] = sorte_valeur == c
    return obs


class Predicteur:
    """Pour un (contexte, pas) : la probabilité de chaque propriété de la valeur écrite. Table {niveau: {clé: {cible: [poids vrai, poids
    faux]}}} ; chaque pas d'une trace compte 1 en tout (réparti sur ses entrées et ses noms)."""

    def __init__(self, table: dict | None = None):
        self.table = table or {str(i): {} for i in range(len(NIVEAUX))}
        self._cache: dict = {}

    @staticmethod
    def cle(cles: dict, niveau: int) -> str:
        return "|".join(str(cles[k]) for k in NIVEAUX[niveau])

    def ajouter(self, cles: dict, obs: dict[str, bool], poids: float) -> None:
        for i in range(len(NIVEAUX)):
            d = self.table[str(i)].setdefault(self.cle(cles, i), {})
            for c, v in obs.items():
                w = d.setdefault(c, [0.0, 0.0])
                w[0 if v else 1] += poids

    def predire(self, cles: dict) -> dict[str, tuple[float, float, int]]:
        """{cible: (P, support, niveau)} ; une cible sans support suffisant à aucun niveau est absente."""
        k = tuple(str(cles[x]) for x in NIVEAUX[0])
        if k in self._cache:
            return self._cache[k]
        sortie = {}
        for c in CIBLES:
            for i in range(len(NIVEAUX)):
                d = self.table[str(i)].get(self.cle(cles, i))
                if not d or c not in d:
                    continue
                vt, vf = d[c]
                if vt + vf >= SUPPORT_MIN:
                    sortie[c] = ((vt + 0.5) / (vt + vf + 1.0), vt + vf, i)
                    break
        self._cache[k] = sortie
        return sortie

    def sauver(self, chemin: Path = PREDICTEUR) -> None:
        arrondi = {n: {k: {c: [round(a, 3), round(b, 3)] for c, (a, b) in d.items()} for k, d in t.items()} for n, t in self.table.items()}
        chemin.write_text(json.dumps({"niveaux": NIVEAUX, "table": arrondi}, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def charger(cls, chemin: Path = PREDICTEUR) -> "Predicteur":
        return cls(json.loads(chemin.read_text(encoding="utf-8"))["table"])

    def parametres(self) -> int:
        return sum(2 * len(d) for t in self.table.values() for d in t.values())


def pas_de_la_trace(tr: dict):
    """Les pas d'une trace pour le prédicteur : (sorte de pas, rang, [(noms → (code, sorte)) par entrée à attendu])."""
    insts = [d for d in tr.get("instructions", []) if d["prof"] == 0]
    rang = 0
    for d in insts:
        sp = _sorte_de_classe(d["sorte"])
        if sp not in SORTES_DE_PAS:
            continue
        k = "f" if sp == "bloc" else "a"
        par_entree = []
        for ex in tr.get("executions", []):
            if ex["attendu"] is None:
                continue
            p = next((x for x in ex["pas"] if x["s"] == d["s"] and x["k"] == k and x["n"] == 1), None)
            if p is None:
                continue
            noms = {n: (v["p"], v["c"]) for n, v in p["ecrit"].items() if n in d["ecrit"]}
            if noms:
                par_entree.append((ex, noms))
        yield d, sp, rang, par_entree
        rang += 1


def _sorte_de_classe(nom: str) -> str:
    if nom in ("Assign", "AnnAssign"):
        return "affecte"
    if nom == "AugAssign":
        return "augmente"
    if nom == "Expr":
        return "mute"                # les docstrings ne sont plus listées (traces.instrumenter) : une instruction Expr est un appel
    if nom in ("For", "AsyncFor", "While", "If", "With", "AsyncWith", "Try", "TryStar", "Match"):
        return "bloc"
    if nom == "Return":
        return "retour"
    return "autre"


def _taches_par_id(source: str) -> dict:
    return {t["id"]: t for t in taches_a_tracer(source)}


def entrainer(sources=SOURCES_ENTRAINEMENT, journal=print) -> Predicteur:
    P = Predicteur()
    c = Counter()
    for s in sources:
        taches = _taches_par_id(s)
        for tr in lire_traces(s):
            t = taches.get(tr["id"])
            if t is None or "erreur" in tr:
                continue
            ctx = contexte(t)
            for d, sp, rang, par_entree in pas_de_la_trace(tr):
                if not par_entree:
                    continue
                n = sum(len(noms) for _, noms in par_entree)
                for _, noms in par_entree:
                    for _, (code, so) in noms.items():
                        P.ajouter(cles_du_pas(ctx, sp, rang), observation(code, so), 1.0 / n)
                c[s + " : pas"] += 1
            c[s + " : programmes"] += 1
    journal(json.dumps(dict(c), ensure_ascii=False), flush=True)
    return P


# ═══════════════════════════════ 3. la mesure du prédicteur sur MBPP validation ═══════════════════════════════

def accord_d_une_valeur(pred: dict, obs: dict[str, bool], assurance: float = ASSURANCE) -> tuple[float | None, list[str]]:
    """(accord, contradictions) d'une valeur observée contre une prédiction. Accord = moyenne de P (ou 1 − P) sur les cibles assurées ;
    None si aucune cible assurée n'est observable."""
    s, n, contra = 0.0, 0, []
    for c, (p, sup, _) in pred.items():
        if c not in obs or (1 - assurance) < p < assurance:
            continue
        v = obs[c]
        s += p if v else 1 - p
        n += 1
        # une sorte rare n'est pas une contradiction (MBPP 537, validation : `temp = set()` dans une tâche chaîne → chaîne)
        if not c.startswith("sorte_") and sup >= SUPPORT_CONTRADICTION and (p >= CONTRADICTION and not v or p <= 1 - CONTRADICTION and v):
            contra.append(c)
    return (s / n if n else None), contra


def mesurer(P: Predicteur, source: str = SOURCE_MESURE) -> dict:
    """Précision des propriétés prédites contre la trace de la référence (chaque (pas, nom, entrée) est une observation)."""
    taches = _taches_par_id(source)
    base = Predicteur()               # témoin : le niveau le plus général seul (la sorte du pas), même table
    base.table = {str(i): (P.table[str(len(NIVEAUX) - 1)] if i == len(NIVEAUX) - 1 else {}) for i in range(len(NIVEAUX))}
    seuils = (0.8, 0.9, 0.95, 0.98)
    m = {nom: {"observations": 0, "cibles observées": 0, "log-perte": 0.0, "par seuil": {s: [0, 0] for s in seuils},
               "vraies 0,9": [0, 0], "fausses 0,1": [0, 0], "sorte": [0, 0],
               "par propriété (seuil 0,9)": defaultdict(lambda: [0, 0])} for nom in ("prédicteur", "témoin (sorte du pas seule)")}
    pas_total, pas_contredits, pas_contredits_tous = 0, 0, 0
    remontee = Counter()
    accords = []
    for tr in lire_traces(source):
        t = taches.get(tr["id"])
        if t is None or "erreur" in tr:
            continue
        ctx = contexte(t)
        etapes = list(pas_de_la_trace(tr))
        for d, sp, rang, par_entree in etapes:
            if not par_entree:
                continue
            cles = cles_du_pas(ctx, sp, rang)
            pas_total += 1
            contredit_un, contredit_tous = False, True
            for nom, M in (("prédicteur", P), ("témoin (sorte du pas seule)", base)):
                pred = M.predire(cles)
                for _, noms in par_entree:
                    for _, (code, so) in noms.items():
                        obs = observation(code, so)
                        m[nom]["observations"] += 1
                        ps = {c: pred[c][0] for c in pred if c.startswith("sorte_")}
                        if ps:
                            m[nom]["sorte"][0] += 1
                            m[nom]["sorte"][1] += max(ps, key=ps.get) == "sorte_" + so
                        for c, v in obs.items():
                            if c not in pred:
                                continue
                            p = pred[c][0]
                            m[nom]["cibles observées"] += 1
                            m[nom]["log-perte"] -= math.log(p if v else 1 - p)
                            for s in seuils:
                                if p >= s or p <= 1 - s:
                                    m[nom]["par seuil"][s][0] += 1
                                    m[nom]["par seuil"][s][1] += (p >= s) == v
                            if not c.startswith("sorte_"):
                                if p >= 0.9:
                                    m[nom]["vraies 0,9"][0] += 1
                                    m[nom]["vraies 0,9"][1] += v
                                elif p <= 0.1:
                                    m[nom]["fausses 0,1"][0] += 1
                                    m[nom]["fausses 0,1"][1] += not v
                            if p >= 0.9 or p <= 0.1:
                                q = m[nom]["par propriété (seuil 0,9)"][c]
                                q[0] += 1
                                q[1] += (p >= 0.9) == v
                        if nom == "prédicteur":
                            a, contra = accord_d_une_valeur(pred, obs)
                            if a is not None:
                                accords.append(a)
                            if contra:
                                contredit_un = True
                            else:
                                contredit_tous = False
            pas_contredits += contredit_un
            pas_contredits_tous += contredit_tous and contredit_un
        # la remontée : le dernier pas de niveau 0 avant le `return` final du corps, et sa valeur
        ret = [x for x in tr.get("instructions", []) if x["prof"] == 0 and x["sorte"] == "Return"]
        avant = [e for e in etapes if ret and e[0]["s"] < ret[-1]["s"] and e[3]]
        if avant:
            d, sp, rang, par_entree = avant[-1]
            remontee["programmes à pas avant le retour"] += 1
            eg = all(any(code[INDICE["égale_sortie"]] == "1" for code, _ in noms.values()) for _, noms in par_entree)
            up = all(any(code[INDICE["égale_sortie"]] == "1" or code[INDICE["un_pas_sortie"]] == "1" for code, _ in noms.values())
                     for _, noms in par_entree)
            remontee["valeur égale à la sortie"] += eg
            remontee["égale ou à un pas (OPS_UN_PAS)"] += up
            remontee["à un pas seulement"] += up and not eg
    sortie = {}
    for nom, x in m.items():
        sortie[nom] = {"observations (pas × nom × entrée)": x["observations"], "cibles observées": x["cibles observées"],
                       "log-perte moyenne": round(x["log-perte"] / max(1, x["cibles observées"]), 4),
                       "sorte de la valeur (la plus probable) juste": f"{x['sorte'][1]} / {x['sorte'][0]}",
                       "propriétés (hors sorte) prédites vraies à P ≥ 0,9 : vraies": f"{x['vraies 0,9'][1]} / {x['vraies 0,9'][0]}",
                       "propriétés (hors sorte) prédites fausses à P ≤ 0,1 : fausses": f"{x['fausses 0,1'][1]} / {x['fausses 0,1'][0]}",
                       "par seuil d'assurance": {f"P ≥ {s} ou ≤ {1 - s:.2f}": {
                           "prédites": n, "part des cibles": round(n / max(1, x["cibles observées"]), 3),
                           "justes": j, "précision": round(j / max(1, n), 4)} for s, (n, j) in x["par seuil"].items()},
                       "par propriété (seuil 0,9)": {c: {"prédites": n, "précision": round(j / max(1, n), 3)}
                                                     for c, (n, j) in sorted(x["par propriété (seuil 0,9)"].items())}}
    accords.sort()
    sortie["pas de référence"] = pas_total
    sortie["pas de référence avec une contradiction (au moins un nom)"] = pas_contredits
    sortie["pas de référence coupés (tous leurs noms contredits)"] = pas_contredits_tous
    sortie["accord des pas de référence (quartiles)"] = [round(accords[int(q * (len(accords) - 1))], 3) for q in (0.1, 0.25, 0.5, 0.75)] \
        if accords else []
    sortie["remontée"] = dict(remontee)
    return sortie


# ═══════════════════════════════ 3 bis. le juge de ligne : P(la ligne est sur le chemin d'une référence | ses propriétés) ═══════════════════════════════

JUGE = SORTIE / "juge.json"


def agreger(codes: list[str]) -> str:
    """Les codes de propriétés d'une valeur sur les entrées visibles → un code : « 1 » (vraie partout), « 0 » (fausse partout), « - »."""
    return "".join(c[0] if len(set(c)) == 1 else "-" for c in zip(*codes)) if codes else ""


def traits_du_nom(sortie: str, pas: str, rang: int, agg: str, sorte_v: str, un_pas: bool, accord: float | None) -> list[str]:
    """Les traits d'une valeur écrite pour le juge : sorte de la sortie attendue, sorte de la valeur, sorte du pas, rang ; chaque
    propriété agrégée (seule et croisée avec la sorte de la sortie) ; la remontée ; l'accord du prédicteur par dixième.
    Exemple (MBPP 12) : `v1 = sorted(M, key=sum)` → « so=l », « sv=l », « pas=affecte », « p0=1 » (égale à la sortie)…"""
    f = [f"so={sortie}", f"sv={sorte_v}", f"pas={pas}", f"rang={min(rang, 2)}", f"sosv={sortie}{sorte_v}", f"un={bool(un_pas)}",
         f"acc={'-' if accord is None else int(accord * 10)}"]
    for i, c in enumerate(agg):
        f.append(f"p{i}={c}")
        f.append(f"so{sortie}p{i}={c}")
    return f


class JugeDeLigne:
    """Le juge appris : P(la valeur écrite par une ligne est sur le chemin de la référence | ses traits), une régression logistique
    (quelques centaines de poids : un par trait vu à l'entraînement). Appris sur les lignes que la recherche d'I2 exécute pour des tâches
    de MBPP TRAIN (étiquette : la valeur a, sur les trois entrées visibles, l'empreinte d'une valeur écrite par une même instruction de
    la trace de la référence), chaque tâche pesant le même poids."""

    def __init__(self, vocabulaire: dict | None = None, poids: list | None = None, biais: float = 0.0, moyenne: float = 0.2):
        self.vocabulaire = vocabulaire or {}
        self.poids = poids or []
        self.biais = biais
        self.moyenne = moyenne

    def predire_traits(self, traits: list[str]) -> float:
        z = self.biais + sum(self.poids[self.vocabulaire[t]] for t in traits if t in self.vocabulaire)
        return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))

    def sauver(self, chemin: Path = JUGE) -> None:
        chemin.write_text(json.dumps({"moyenne": self.moyenne, "biais": self.biais,
                                      "poids": {t: round(self.poids[i], 5) for t, i in self.vocabulaire.items()}},
                                     ensure_ascii=False, indent=0), encoding="utf-8")

    @classmethod
    def charger(cls, chemin: Path = JUGE) -> "JugeDeLigne":
        d = json.loads(chemin.read_text(encoding="utf-8"))
        voc = {t: i for i, t in enumerate(d["poids"])}
        return cls(voc, list(d["poids"].values()), d["biais"], d["moyenne"])

    def parametres(self) -> int:
        return len(self.poids) + 1


def _lignes_du_journal(chemin: Path):
    """(tâche, sortie attendue, entrée du journal par nom) lus dans un journal de fumée (`*.journal.jsonl`)."""
    with chemin.open(encoding="utf-8") as f:
        for l in f:
            d = json.loads(l)
            for x in d["lignes"]:
                yield d["id"], d["contexte"]["sortie"], x


def _traits_du_journal(so: str, x: list) -> list[str]:
    return traits_du_nom(so, x[3], x[4], x[5], x[6], x[1], x[0])


def entrainer_juge(journaux: list[Path], epoques: int = 300, pas: float = 0.5, l2: float = 1e-3) -> JugeDeLigne:
    """Descente de gradient sur toute la base (numpy), chaque tâche pesant le même poids."""
    import numpy as np
    lignes = [(i, so, x) for j in journaux for i, so, x in _lignes_du_journal(j) if x[2] is not None and not (len(x) > 9 and x[9])]
    par_tache = Counter(i for i, _, _ in lignes)
    voc: dict = {}
    X = []
    for _, so, x in lignes:
        ts = _traits_du_journal(so, x)
        X.append([voc.setdefault(t, len(voc)) for t in ts])
    A = np.zeros((len(X), len(voc)), dtype=np.float32)
    for r, idx in enumerate(X):
        A[r, idx] = 1.0
    y = np.array([1.0 if x[2] else 0.0 for _, _, x in lignes], dtype=np.float32)
    w = np.array([1.0 / par_tache[i] for i, _, _ in lignes], dtype=np.float32)
    w /= w.mean()
    W = np.zeros(len(voc), dtype=np.float32)
    b = 0.0
    for _ in range(epoques):
        pr = 1.0 / (1.0 + np.exp(-(A @ W + b)))
        g = (pr - y) * w
        W -= pas * (A.T @ g / len(y) + l2 * W)
        b -= pas * float(g.mean())
    pr = 1.0 / (1.0 + np.exp(-(A @ W + b)))
    return JugeDeLigne(voc, [float(v) for v in W], float(b), float((pr * w).sum() / w.sum()))


def auc(sur: list[float], hors: list[float]) -> float | None:
    import bisect
    if not sur or not hors:
        return None
    hs = sorted(hors)
    tot = sum(bisect.bisect_left(hs, a) + 0.5 * (bisect.bisect_right(hs, a) - bisect.bisect_left(hs, a)) for a in sur)
    return round(tot / (len(sur) * len(hors)), 4)


def mesurer_juge(J: JugeDeLigne, journal: Path) -> dict:
    """AUC du juge et de l'accord du prédicteur sur un journal (MBPP validation), par nom écrit."""
    sj, hj, sa, ha = [], [], [], []
    for _, so, x in _lignes_du_journal(journal):
        if x[2] is None or len(x) > 9 and x[9]:
            continue
        pj = J.predire_traits(_traits_du_journal(so, x))
        (sj if x[2] else hj).append(pj)
        if x[0] is not None:
            (sa if x[2] else ha).append(x[0])
    return {"noms écrits notés": len(sj) + len(hj), "sur le chemin": len(sj), "AUC du juge": auc(sj, hj),
            "AUC de l'accord du prédicteur": auc(sa, ha),
            "P moyenne du juge sur / hors chemin": [round(sum(sj) / max(1, len(sj)), 4), round(sum(hj) / max(1, len(hj)), 4)]}


# ═══════════════════════════════ 4. le vérificateur dans la recherche ═══════════════════════════════

REGLAGES_I7 = {"mode": "predit", "mu": 0.25, "mu_j": 0.25, "rho": 0.0, "beta": 0.75, "coupe": True, "verts": True, "lam_r": 0.0,
               "tau": 0.75, "entrees_verts": 40, "journal": False}
# `rho` et `lam_r` (la remontée) sont à 0 par défaut : sur la fumée de MBPP validation, 114 des 4 423 lignes « à un pas du but » sont sur
# le chemin de la référence (2,6 %) contre 3 501 des 13 125 autres (26,7 %) — la remontée par OPS_UN_PAS relève surtout des lignes fausses.
# `journal` (mesure seulement, sur MBPP validation) : la trace de la référence est faite aussi en mode « predit », SANS servir au
# rangement ; chaque ligne notée est écrite (accord, remontée, contradiction, sur le chemin de la référence) dans r["I7 journal"].

# Le code ajouté au programme d'un lot de débuts d'I2 (après son `AIDE`, qui définit `__eval`, `__Cap`, `__emp`) : `__i7e` appelle
# le début, relève les propriétés des noms écrits par sa dernière instruction (`__I7W[k]`), puis rend EXACTEMENT ce que `__eval` aurait
# rendu. Les relevés sont relus par morceaux (`__i7m`).
AIDE_VERIF = r'''
import json as __i7js
__I7 = []
__I7S = None
__I7Q = {}

def __i7note(k, j, r, args, y, has):
    noms = __I7W.get(k, ())
    if isinstance(r, __Cap):
        vals = [(n, r.l[n]) for n in noms if n in r.l]
    else:
        vals = [("__ret", r)]
    egaux = __I7Q.get(k, ()) if not has else ()
    rec = {}
    for n, v in vals:
        if type(v).__name__ == "module" or callable(v) and not isinstance(v, type) and __i7s(v) == "a":
            continue
        p, o = __i7props(v, args, y, has)
        x = [p, o, __emp(v) if __I7EMP else "", __i7s(v)]
        if n in egaux:
            try:
                t = repr(v)
                if len(t) <= 1500:
                    x.append(t)
            except BaseException:
                pass
        rec[n] = x
    if has:
        eqs = {n for n, x in rec.items() if x[0][0] == "1"}
        q = __I7Q.get(k)
        __I7Q[k] = eqs if q is None else (q & eqs)
    __I7.append([k, j, bool(has), rec])

def __i7e(appel, args, k, j, attendu=None, has=False):
    try:
        r = appel()
    except BaseException:
        __I7.append([k, j, bool(has), None])
        raise
    try:
        __i7note(k, j, r, args, attendu, has)
    except BaseException:
        pass
    return __eval(lambda: r, attendu, has)

def __i7m(i):
    global __I7S
    if __I7S is None:
        __I7S = "\n".join(__i7js.dumps(x, ensure_ascii=True, separators=(",", ":")) for x in __I7)
    return __I7S[i * __I7MORCEAU:(i + 1) * __I7MORCEAU]
'''

_APPEL_I2 = re.compile(r"^__eval\(lambda: (__p(\d+))(\(.*\))(?:, (__A\d+), True)?\)$", re.S)
_FIN_DEF = "\n    return __Cap(locals())\n"


def _defs_du_lot(programme: str) -> dict[str, str]:
    """{« __p3 » : corps du début (le texte entre la ligne `def` et `return __Cap(locals())`)} lus dans le programme d'un lot d'I2."""
    sortie = {}
    for m in re.finditer(r"^def (__p\d+)\([^\n]*\):\n", programme, re.M):
        fin = programme.find(_FIN_DEF, m.end() - 1)
        if fin < 0:
            continue
        sortie[m.group(1)] = programme[m.end():fin + 1]
    return sortie


def derniere_instruction(corps: str) -> tuple[list[str], str, int] | None:
    """(noms écrits, sorte de pas, rang) de la dernière instruction de niveau 0 d'un corps de début. `v1 = sorted(M)` / `v2 = v1[0]` →
    ([v2], « affecte », 1)."""
    try:
        arbre = ast.parse("def __f():\n" + corps + "    pass\n")
    except (SyntaxError, ValueError, RecursionError):
        return None
    corps_ = arbre.body[0].body[:-1]
    if not corps_:
        return None
    pas = [st for st in corps_ if sorte_de_pas(st) in SORTES_DE_PAS]
    der = corps_[-1]
    sp = sorte_de_pas(der)
    if sp not in SORTES_DE_PAS:
        return None
    return [n for n in noms_ecrits(der) if n != "__ret"], sp, len(pas) - 1


class BacVerifiant:
    """Le bac passé à la recherche quand I7 est branché : il réécrit les lots de débuts d'I2 pour relever les propriétés des noms
    écrits, et il vérifie les verts par la batterie d'I6 (les autres opérations vont au vrai bac telles quelles)."""

    def __init__(self, bac, moteur):
        object.__setattr__(self, "_bac", bac)
        object.__setattr__(self, "_m", moteur)
        object.__setattr__(self, "releves", {})       # corps du début → {"noms", "sorte", "rang", "appels": {j: (args, has, rec)}}
        object.__setattr__(self, "rang", 0)

    def __getattr__(self, nom):
        return getattr(self._bac, nom)

    def __setattr__(self, nom, v):
        if nom == "delai":
            setattr(self._bac, nom, v)
        else:
            object.__setattr__(self, nom, v)

    def appels(self, programme, appels, chemins=None, delai_programme=None):
        if "def __eval(" not in programme or not appels or not all(a.startswith("__eval(lambda: __p") for a in appels):
            return self._bac.appels(programme, appels, chemins, delai_programme)
        defs = _defs_du_lot(programme)
        info, ecrits = {}, {}
        for nom, corps in defs.items():
            d = derniere_instruction(corps)
            if d is not None and d[0]:
                info[nom] = (corps, d)
                ecrits[nom] = tuple(d[0])
        if not info:
            return self._bac.appels(programme, appels, chemins, delai_programme)
        neufs, places = [], []
        par_k: Counter = Counter()
        for a in appels:
            m = _APPEL_I2.match(a)
            if m is None or m.group(1) not in info:
                neufs.append(a)
                places.append(None)
                continue
            nom, args, att = m.group(1), m.group(3), m.group(4)
            j = par_k[nom]
            par_k[nom] += 1
            neufs.append(f"__i7e(lambda: {nom}{args}, {args}, {nom!r}, {j}, {att or 'None'}, {att is not None})")
            places.append((nom, j, args, att is not None))
        n_morceaux = min(400, 4 + (len(appels) * (120 + 90 * max(len(x) for x in ecrits.values()))) // MORCEAU)
        prog = "\n".join([programme, AIDE_PROPRIETES, f"__I7W = {ecrits!r}", "__I7EMP = True",
                          f"__I7MORCEAU = {MORCEAU}", AIDE_VERIF])
        res = self._bac.appels(prog, neufs + [f"__i7m({i})" for i in range(n_morceaux)], chemins, delai_programme)
        if isinstance(res, str):
            self._m.vl_stats["I7 lots sans relevé"] += 1
            return res
        n = len(appels)
        try:
            texte = "".join(ast.literal_eval(t) for s, t in res[n:] if s == "valeur")
        except (ValueError, SyntaxError):
            texte = ""
        args_de = {(p[0], p[1]): (p[2], p[3]) for p in places if p}
        for ligne in texte.split("\n"):
            try:
                k, j, has, rec = json.loads(ligne)
            except (ValueError, TypeError):
                continue
            if k not in info:
                continue
            corps, (noms, sp, rang) = info[k]
            r = self.releves.setdefault(corps, {"noms": noms, "sorte": sp, "rang": rang, "appels": {}, "texte": corps.rstrip()[-160:]})
            r["appels"][j] = (args_de.get((k, j), ("", has))[0], has, rec)
        return res[:n]

    def tester(self, programmes, tests, setup="", arret_au_premier_vert=False):
        m = self._m
        if not m.vl["verts"] or not m._vl_batterie and not m._vl_bool:
            return self._bac.tester(programmes, tests, setup, arret_au_premier_vert)
        res = self._bac.tester(programmes, tests, setup, arret_au_premier_vert=False)
        sortie = []
        for p, (etat, typ) in zip(programmes, res):
            self.rang += 1
            if etat == "vert":
                v = m._vl_violations_du_vert(p, setup, self._bac)
                if v:
                    m.vl_stats["I7 verts rendus rouges (batterie)"] += 1
                    m._vl_verts_violes.append({"essayes": self.rang, "programme": p, "violations": v})
                    sortie.append(("rouge", "batterie (I7)"))
                    continue
                sortie.append((etat, typ))
                if arret_au_premier_vert:
                    break
            else:
                sortie.append((etat, typ))
        return sortie


_CLASSES_ETAT: dict = {}


def _classe_etat(base):
    """La classe d'état du moteur plus un champ `vl_ops` (les opérations de la remontée du dernier début), créée une fois par classe."""
    if base not in _CLASSES_ETAT:
        _CLASSES_ETAT[base] = dataclasses.make_dataclass(base.__name__ + "I7", [("vl_ops", tuple, ())], bases=(base,))
    return _CLASSES_ETAT[base]


# le nom appelé au `return` qui applique une opération de la remontée (`traces.AIDE_PROPRIETES.__I7OPS`)
NOM_DE_L_OPERATION = {"len": "len", "sum": "sum", "max": "max", "min": "min", "abs": "abs", "int": "int", "round": "round",
                      "float": "float", "len(set)": "len", "bool": "bool", "any": "any", "all": "all", "sorted": "sorted",
                      "sorted_rev": "sorted", "list": "list", "list_rev": "list", "list(set)": "list", "sorted(set)": "sorted",
                      "tuple": "tuple", "tuple(sorted)": "tuple", "set": "set", "dict": "dict", "str": "str", "join": "join",
                      "join_espace": "join", "upper": "upper", "lower": "lower", "strip": "strip", "title": "title",
                      "split": "split", "moyenne": "sum", "prod": "prod"}


class AvecVerifLignes:
    """Le mélange posé devant la classe du moteur (voir le docstring du module). `vl` = les réglages (`REGLAGES_I7`)."""

    vl: dict = dict(REGLAGES_I7)
    _vl_P: Predicteur | None = None
    _vl_J: "JugeDeLigne | None" = None

    def depart(self, tache: dict):
        e = super().depart(tache)
        cls = _classe_etat(type(e))
        return cls(**{f.name: getattr(e, f.name) for f in dataclasses.fields(e)})

    # --- la préparation d'une tâche ---

    def _vl_preparer(self, tache: dict, bac) -> None:
        from code_sachable.accord import batterie
        self.vl_stats: Counter = Counter()
        self._vl_ctx = contexte(tache)
        self._vl_batterie = batterie(tache) if self.vl["verts"] or self.vl["beta"] else []
        couples = _couples_visibles(tache)
        self._vl_bool = bool(couples) and all(isinstance(y, bool) for _, y in couples)
        self._vl_verts_violes: list = []
        self._vl_entrees_verts = None
        self._vl_ref = None
        self._vl_journal: list = []
        if (self.vl["mode"] == "trace" or self.vl.get("journal")) and tache.get("code"):
            from code_sachable.recherche_valeurs import lire_but
            from code_sachable.traces import tracer
            but = lire_but(dict(tache, tests=list(tache.get("tests") or [])))
            entrees = [(e, a, True) for e, a in zip(but["entrees"], but["attendus"])]
            tr = tracer(tache, bac, entrees)
            ref: dict = {}
            for ex in tr.get("executions", []):
                d = ref.setdefault(ex["args"], defaultdict(set))
                for p in ex["pas"]:
                    for v in p["ecrit"].values():
                        if v["p"][INDICE["égale_entrée"]] != "1":
                            d[p["s"]].add(v["e"])
            self._vl_ref = ref
            self.vl_stats["I7 trace de référence (pas)"] = sum(len(e["pas"]) for e in tr.get("executions", []))

    def _vl_violations_du_vert(self, programme: str, setup: str, bac) -> int:
        """Nombre de (propriété, entrée tirée) où le vert contredit la batterie d'I6, plus les sorties non booléennes quand les tests
        attendent des booléens."""
        from code_sachable.accord import _args_de_l_appel, entrees_sans_reference
        from code_sachable.juge_strict import _relire
        if self._vl_entrees_verts is None:
            self._vl_entrees_verts = [a for a, _ in entrees_sans_reference(self.tache, self.vl["entrees_verts"])]
        appels = self._vl_entrees_verts
        if not appels:
            return 0
        res = bac.appels((setup or "") + "\n" + programme, appels)
        self.vl_stats["I7 verts vérifiés"] += 1
        if isinstance(res, str):
            return 0
        n = 0
        for appel, (sorte, texte) in zip(appels, res):
            if sorte != "valeur":
                continue
            s = _relire(texte)
            if self._vl_bool and not isinstance(s, bool):
                n += 1
            args = _args_de_l_appel(appel)
            if args is None:
                continue
            for _, _, f in self._vl_batterie:
                try:
                    v = f(args, s)
                except Exception:  # noqa: BLE001
                    v = None
                n += v is False
        return n

    # --- la note des lignes ---

    def evaluer(self, etats: list, bac) -> list:
        sortie = super().evaluer(etats, bac)
        if not isinstance(bac, BacVerifiant) or not bac.releves:
            return sortie
        from code_sachable.recherche_blocs import fermer_les_blocs
        releves = bac.releves
        garde = []
        for e in sortie:
            prog = self.rendre(e)
            corps = fermer_les_blocs(prog.split("\n", 1)[1] if "\n" in prog else "")
            r = releves.get(corps)
            if r is None:
                garde.append(e)
                continue
            coupe = self._vl_noter(e, r)
            if coupe:
                self.vl_stats["I7 lignes coupées (contradiction)"] += 1
                continue
            garde.append(e)
        releves.clear()
        return garde

    def _vl_noter(self, e, r: dict) -> bool:
        """Note la ligne (modifie `e.bonus`, `e.vl_ops`) ; rend True si elle est à couper."""
        R = self.vl
        appels = r["appels"]
        vis = {j: a for j, a in appels.items() if a[1]}
        if not vis or any(a[2] is None for a in vis.values()):
            return False
        self.vl_stats["I7 lignes notées"] += 1
        noms = set.intersection(*(set(a[2]) for a in vis.values()))
        if not noms:
            return False
        delta = 0.0
        sur = self._vl_sur_le_chemin(vis, noms) if self._vl_ref is not None else None
        if sur:
            self.vl_stats["I7 lignes sur le chemin de la référence"] += 1
        if R["mode"] == "trace":
            if sur:
                delta += R["tau"]
            e.bonus += delta
            return False
        P = self._vl_P
        pred = P.predire(cles_du_pas(self._vl_ctx, r["sorte"], r["rang"])) if P is not None else {}
        meilleur, contra_tous = None, True
        ops: list = []
        remonte = False
        J = self._vl_J
        pj_max = None
        for n in noms:
            agg = agreger([rec[n][0] for _, _, rec in vis.values()])
            sorte_v = _sorte_du_code(next(iter(vis.values()))[2][n])
            # une valeur qui ne dépend pas de l'entrée (`v1 = 0`, `v1 = []`) : même empreinte sur toutes les entrées visibles ; elle
            # est « sur le chemin » dès que la référence initialise un compteur, le juge ne la note pas
            constante = len(vis) >= 2 and len({rec[n][2] for _, _, rec in vis.values()}) == 1
            acc, contra = [], False
            for _, _, rec in vis.values():
                code = rec[n][0]
                a, c = accord_d_une_valeur(pred, observation(code, _sorte_du_code(rec[n])))
                if a is not None:
                    acc.append(a)
                contra = contra or bool(c)
            m_n = sum(acc) / len(acc) if acc else None
            if m_n is not None:
                meilleur = m_n if meilleur is None else max(meilleur, m_n)
            contra_tous = contra_tous and contra
            un_pas = [rec[n][0][INDICE["un_pas_sortie"]] == "1" for _, _, rec in vis.values()]
            communs = []
            if all(un_pas):
                remonte = True
                communs = sorted(set.intersection(*(set(rec[n][1]) for _, _, rec in vis.values())))
                ops.extend(communs)
            pj = J.predire_traits(traits_du_nom(self._vl_ctx["sortie"], r["sorte"], r["rang"], agg, sorte_v, all(un_pas), m_n)) \
                if J is not None and not constante else None
            if pj is not None:
                pj_max = pj if pj_max is None else max(pj_max, pj)
            if R.get("journal"):
                sur_n = self._vl_sur_le_chemin(vis, {n}) if self._vl_ref is not None else None
                self._vl_journal.append([None if m_n is None else round(m_n, 4), all(un_pas), sur_n, r["sorte"], r["rang"], agg,
                                         sorte_v, communs, None if pj is None else round(pj, 4), constante, r.get("texte", ""), n])
        if meilleur is not None:
            delta += R["mu"] * (meilleur - CENTRE) / (1 - CENTRE)
            self.vl_stats["I7 accord (somme ×1000)"] += int(1000 * meilleur)
        if pj_max is not None and R["mu_j"]:
            # ± mu_j quand la ligne est 4 fois plus (moins) souvent sur un chemin juste que la moyenne des lignes de la recherche
            delta += R["mu_j"] * max(-1.0, min(1.0, math.log(max(pj_max, 1e-4) / J.moyenne) / math.log(4)))
        if remonte:
            delta += R["rho"]
            self.vl_stats["I7 lignes à un pas du but (remontée)"] += 1
        if ops:
            e.vl_ops = tuple(dict.fromkeys(NOM_DE_L_OPERATION[o] for o in ops if o in NOM_DE_L_OPERATION))
        if R["beta"] and self._vl_batterie:
            if self._vl_viole_batterie(appels, noms):
                delta -= R["beta"]
                self.vl_stats["I7 lignes égales à la sortie mais contre la batterie"] += 1
        e.bonus += delta
        coupe = bool(R["coupe"] and pred and contra_tous)
        if coupe and R.get("journal"):
            self.vl_stats["I7 coupées sur le chemin (journal)"] += bool(sur)
        return coupe

    def _vl_sur_le_chemin(self, vis: dict, noms: set) -> bool:
        """Une valeur écrite par la ligne a, sur chaque entrée visible, l'empreinte d'une valeur écrite par une même instruction de la
        référence (hors valeurs égales à un argument)."""
        for n in noms:
            ss = None
            for args, _, rec in vis.values():
                ref = self._vl_ref.get(args)
                if ref is None or not rec[n][2]:
                    ss = set()
                    break
                s_n = {s for s, emps in ref.items() if rec[n][2] in emps}
                ss = s_n if ss is None else ss & s_n
                if not ss:
                    break
            if ss:
                return True
        return False

    def _vl_viole_batterie(self, appels: dict, noms: set) -> bool:
        from code_sachable.juge_strict import _relire
        for args, has, rec in appels.values():
            if has or not rec:
                continue
            try:
                a = ast.literal_eval(args)
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                continue
            for n in noms:
                x = rec.get(n)
                if not x or len(x) < 5:
                    continue
                s = _relire(x[4])
                for _, _, f in self._vl_batterie:
                    try:
                        if f(a, s) is False:
                            return True
                    except Exception:  # noqa: BLE001
                        continue
        return False

    # --- la remontée au trou de la fonction rendue ---

    def options_valeurs(self, e) -> list:
        from code_sachable.recherche_valeurs import MARQUE_FONCTION, MARQUE_METHODE
        opts = super().options_valeurs(e)
        ops = getattr(e, "vl_ops", ())
        if not ops or not opts or not self.vl["lam_r"]:
            return opts
        t = e.pile[0]
        if t.sorte not in ("nom", "attr") or t.ref2 not in (MARQUE_FONCTION, MARQUE_METHODE):
            return opts
        nouvelles = [(o[0], o[1] + (self.vl["lam_r"] if o[0] in ops else 0.0)) + tuple(o[2:]) for o in opts]
        if all(o[0] not in ops for o in opts):
            return opts
        self.vl_stats["I7 relèves de la remontée au retour"] += 1
        nouvelles.sort(key=lambda o: -o[1])
        mx = max(o[1] for o in nouvelles)
        z = math.log(sum(math.exp(o[1] - mx) for o in nouvelles)) + mx
        return [(o[0], o[1] - z) + tuple(o[2:]) for o in nouvelles]

    # --- la boucle : celle du moteur, avec le bac vérifiant ---

    def resoudre(self, tache: dict, bac, tests_filtre: list[str], tests_caches: list[str] | None = None) -> dict:
        t0 = time.perf_counter()
        self._vl_preparer(tache, bac)
        b = BacVerifiant(bac, self)
        r = super().resoudre(tache, b, tests_filtre, tests_caches)
        if not r.get("resolu") and self._vl_verts_violes:
            v = self._vl_verts_violes[0]
            r.update(resolu=True, programme=v["programme"], essayes=v["essayes"], fin="vert contre la batterie (I7)")
            self.vl_stats["I7 vert contre la batterie rendu faute d'autre"] += 1
        st = r.setdefault("stats", {})
        st.update({k: v for k, v in self.vl_stats.items()})
        st["I7 secondes (préparation comprise)"] = round(time.perf_counter() - t0, 2)
        if self.vl.get("journal"):
            r["I7 journal"] = self._vl_journal
        return r


def _sorte_du_code(x) -> str:
    """La sorte (un caractère de `traces.SORTES`) d'une valeur relevée par le fils : [code, opérations, empreinte, sorte, texte?]."""
    return x[3] if len(x) > 3 else "?"


def brancher(moteur, mode: str = "predit", predicteur: Predicteur | None = None, **reglages):
    """Pose la vérification ligne par ligne sur un moteur de recherche (solveur d'I2, moteur des blocs, solveur d'I5, ou le moteur
    composé par `systeme.construire`) ; rend le même objet, de classe `AvecVerifLignes` + la sienne."""
    moteur.__class__ = type(type(moteur).__name__ + "I7", (AvecVerifLignes, type(moteur)), {})
    moteur.vl = dict(REGLAGES_I7, mode=mode, **reglages)
    if mode == "predit":
        moteur._vl_P = predicteur or _charge(Predicteur, PREDICTEUR)
        moteur._vl_J = _charge(JugeDeLigne, JUGE) if moteur.vl["mu_j"] or moteur.vl.get("journal") else None
    return moteur


_CHARGES: dict = {}


def _charge(cls, chemin: Path):
    """Le prédicteur ou le juge, lu une fois par processus ; None si le fichier n'existe pas."""
    if chemin not in _CHARGES:
        _CHARGES[chemin] = cls.charger(chemin) if chemin.exists() else None
    return _CHARGES[chemin]


# ═══════════════════════════════ 5. la fumée (MBPP validation, ≤ 20 tâches) ═══════════════════════════════

def fumee(a: dict) -> dict:
    """La même recherche avec et sans I7, sur les mêmes tâches de MBPP validation, jugée par les deux juges."""
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (6 << 30, 6 << 30))
    except (ValueError, OSError):
        pass
    from code_sachable import systeme
    from code_sachable.bac import Bac
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import juger_strict, lire_oracle
    if a["cote"] == "test":
        raise SystemExit("I7 : pas de mesure sur MBPP test (une seule passe de tests, lancée par l'assemblage)")
    taches = systeme.taches(a["jeu"], a["cote"], None, a.get("ids"))[a.get("debut", 0):a.get("debut", 0) + a["limite"]]
    oracle = lire_oracle(a["jeu"])
    options = {"blocs": a["blocs"], "effets": a["effets"]}
    configs = [("sans", None)] if not a["verif_lignes"] else []
    if a["verif_lignes"]:
        configs = [("sans", None), (a["mode"], a["mode"])] if a["avec_temoin"] else [(a["mode"], a["mode"])]
    SORTIE.mkdir(parents=True, exist_ok=True)
    nom = a["sortie"] or f"fumee-{a['cote']}-b{a['budget']}-n{len(taches)}" + ("-blocs" if a["blocs"] else "")
    bilans = {}
    with Bac(delai=0.5) as bac:
        for cfg, mode in configs:
            chemin = SORTIE / f"{nom}-{cfg}.jsonl"
            res = []
            journal: list = []
            (SORTIE / f"{nom}-{cfg}.journal.jsonl").unlink(missing_ok=True)
            with chemin.open("w", encoding="utf-8") as f:
                for t in taches:
                    moteur = systeme.construire(options, a["budget"], a["temps"])
                    if mode:
                        moteur = brancher(moteur, mode=mode, **dict(a["reglages"], journal=a["journal"]))
                    try:
                        r = moteur.resoudre(t, bac, t["tests"])
                    except Exception as x:  # noqa: BLE001
                        r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:300]}
                    if r.get("resolu"):
                        r["juste_ancien"] = juger_reponse(t, r["programme"], bac)["juste"]
                        if t["id"] in oracle:
                            js = juger_strict(t, r["programme"], bac, oracle[t["id"]])
                            r["verdict_strict"], r["juste_strict"] = js["verdict"], js["juste_strict"]
                    j = r.pop("I7 journal", None)
                    if j is not None:
                        journal.extend(j)
                        r["I7 journal (noms notés, sur le chemin)"] = [len(j), sum(1 for x in j if x[2])]
                        with (SORTIE / f"{nom}-{cfg}.journal.jsonl").open("a", encoding="utf-8") as fj:
                            fj.write(json.dumps({"id": t["id"], "contexte": contexte(t), "lignes": j}, ensure_ascii=False) + "\n")
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                    f.flush()
                    res.append(r)
                    print(cfg, t["id"], r.get("resolu"), r.get("essayes"), r.get("juste_strict"), r.get("secondes"), flush=True)
            from code_sachable.recherche_valeurs import bilan
            b = bilan(res, len(taches))
            b["essayes des justes stricts"] = {r["id"]: r["essayes"] for r in res if r.get("juste_strict")}
            if journal:
                b["discrimination (lignes notées de la recherche)"] = discrimination(journal)
            bilans[cfg] = b
    (SORTIE / f"{nom}.bilan.json").write_text(json.dumps(bilans, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilans


def discrimination(journal: list) -> dict:
    """Ce que les notes d'I7 disent des lignes que la recherche exécute, contre le chemin de la référence (mesure seulement) :
    AUC de l'accord (probabilité qu'une ligne sur le chemin ait un accord plus haut qu'une ligne hors chemin), part sur le chemin des
    lignes à un pas du but et des autres, lignes coupées qui étaient sur le chemin."""
    sur = [x[0] for x in journal if x[2] and x[0] is not None]
    hors = [x[0] for x in journal if x[2] is False and x[0] is not None]
    sj = [x[8] for x in journal if x[2] and x[8] is not None]
    hj = [x[8] for x in journal if x[2] is False and x[8] is not None]
    cst = [x for x in journal if len(x) > 9 and x[9]]
    rem = [x for x in journal if x[1]]
    non = [x for x in journal if not x[1]]
    ops: Counter = Counter()
    for x in rem:
        for o in x[7]:
            ops[(o, bool(x[2]))] += 1
    return {"noms écrits notés": len(journal), "sur le chemin": sum(1 for x in journal if x[2]),
            "constantes : noms, dont sur le chemin": [len(cst), sum(1 for x in cst if x[2])],
            "AUC de l'accord (sur / hors chemin)": auc(sur, hors), "AUC du juge (sur / hors chemin)": auc(sj, hj),
            "accord moyen sur / hors chemin": [round(sum(sur) / max(1, len(sur)), 4), round(sum(hors) / max(1, len(hors)), 4)],
            "à un pas du but : noms, dont sur le chemin": [len(rem), sum(1 for x in rem if x[2])],
            "les autres : noms, dont sur le chemin": [len(non), sum(1 for x in non if x[2])],
            "opérations de la remontée (op, sur le chemin) : noms": {f"{o} {s}": n for (o, s), n in ops.most_common(30)}}


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    sous.add_parser("entrainer")
    sous.add_parser("mesurer")
    xj = sous.add_parser("juge")
    xj.add_argument("--journaux", required=True, help="journaux de MBPP train, séparés par des virgules (noms dans SORTIE)")
    xj.add_argument("--mesure", default=None, help="journal de MBPP validation pour l'AUC")
    x = sous.add_parser("fumee")
    x.add_argument("--jeu", default="mbpp-full")
    x.add_argument("--cote", default="validation")
    x.add_argument("--limite", type=int, default=20)
    x.add_argument("--debut", type=int, default=0, help="saute les k premières tâches (collecte en deux processus)")
    x.add_argument("--ids", default=None)
    x.add_argument("--budget", type=int, default=1000)
    x.add_argument("--temps", type=float, default=60.0)
    x.add_argument("--blocs", action="store_true")
    x.add_argument("--effets", type=int, default=0)
    x.add_argument("--verif-lignes", dest="verif_lignes", action="store_true")
    x.add_argument("--mode", default="predit", choices=("predit", "trace"))
    x.add_argument("--sans-temoin", dest="avec_temoin", action="store_false")
    x.add_argument("--sortie", default=None)
    x.add_argument("--journal", action="store_true", help="mesure : lignes notées contre le chemin de la référence")
    for k, v in REGLAGES_I7.items():
        if k in ("mode", "journal"):
            continue
        if isinstance(v, bool):
            x.add_argument(f"--sans-{k}", dest=k, action="store_false", default=True)
        else:
            x.add_argument(f"--{k.replace('_', '-')}", dest=k, type=type(v), default=v)
    a = vars(p.parse_args())
    if a["commande"] == "entrainer":
        P = entrainer()
        P.sauver()
        print("paramètres (comptes) :", P.parametres(), flush=True)
    elif a["commande"] == "juge":
        J = entrainer_juge([SORTIE / n for n in a["journaux"].split(",")])
        J.sauver()
        sortie = {"journaux": a["journaux"], "moyenne (P sur l'entraînement, pondérée)": round(J.moyenne, 4),
                  "paramètres": J.parametres()}
        if a["mesure"]:
            sortie["mesure"] = mesurer_juge(J, SORTIE / a["mesure"])
        (SORTIE / "juge.mesure.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(sortie, ensure_ascii=False, indent=1))
    elif a["commande"] == "mesurer":
        m = mesurer(Predicteur.charger())
        (SORTIE / "predicteur.mesure-validation.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(m, ensure_ascii=False, indent=1))
    else:
        a["reglages"] = {k: a.pop(k) for k in list(REGLAGES_I7) if k not in ("mode", "journal")}
        a["ids"] = a["ids"].split(",") if a["ids"] else None
        print(json.dumps(fumee(a), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
