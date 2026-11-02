"""G4b — suite des tuteurs G4 (code, exécution et tests) : cas 15 sur des sauts réalistes, trou d'une branche sœur (cas 19), arguments et
valeur attendue d'un test (cas 16). Les tuteurs de G4 sont importés de `tuteurs.g4_code_execution`, jamais réécrits.

Ce que ce fichier ajoute, dans l'ordre du rapport `docs/rapports-agents/2026-11-02-tuteurs-g4b_code_execution_suite.md` :

1. **Cas 15 sur des sauts réalistes** (mesure `code-115`). Le jeu de P4 (`reflexion-v3`) ne mute un entier que de ± 1 : les voisins ± 1
   couvrent tout par construction. Ici, de nouvelles mutations d'un entier, aux sauts qu'on voit dans les vrais commits : `× 10`, `+ 10`,
   `÷ 10`, un autre entier littéral du même fichier, `0 ↔ 1`, une valeur de version (`+ 1` sur un entier qui sert de version) ; sur les
   fonctions de `poc/` qu'un test rapide atteint (le graphe d'appels de P4, `reflexion.recherche.Graphe`) ; gardées celles qui font rougir
   un test (`reflexion.recherche.tuer`), tracées par le greffon de P4 (`reflexion.controles.tracer`). Le tuteur 15 de G4 est mesuré avec
   et sans la trace, et une variante qui ajoute les entiers du fichier comme dernier recours (`tuteur_valeur_execution_fichier`).
2. **Le trou d'une branche sœur par sa constante** (cas 19, mesure `code-119`) : `tuteur_trou_par_constante`.
3. **Les arguments et la valeur attendue d'un test** (cas 16, mesure `code-116`) : `tuteur_arguments_de_test`, `tuteur_valeur_attendue`.

L'environnement de la réflexion (`poc/reflexion/`) est importé tel quel ; rien n'y est modifié (un autre chantier, P5, y travaille).

Lancement (depuis `poc/`, avec `OMP_NUM_THREADS=1`) :
    python -m tuteurs.g4b_code_execution_suite candidats      # étape A du cas 15 : les mutations candidates (le monde de l'instantané)
    python -m tuteurs.g4b_code_execution_suite tuer [--processus 2] [--borne 600]   # étape B : pytest + trace (reprend où il s'est arrêté)
    python -m tuteurs.g4b_code_execution_suite mesurer 115 116 119
"""

from __future__ import annotations

import ast
import collections
import gzip
import json
import re
import sys
import time
import warnings
from pathlib import Path

from tuteurs import Exemple, Option, RACINE_POC, couverture, ecrire_mesure
from tuteurs import g4_code_execution as G4

DOSSIER_DONNEES = RACINE_POC / "data" / "tuteurs" / "g4b_code_execution_suite"
CANDIDATS = DOSSIER_DONNEES / "mutations_candidates.jsonl"
TUEES = DOSSIER_DONNEES / "mutations_tuees.jsonl"


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# 1. Cas 15 sur des sauts réalistes
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

SAUTS = ("fois_dix", "plus_dix", "divise_dix", "autre_litteral", "zero_un", "version")
MUTATIONS_PAR_FONCTION = 2
CONTEXTE_DE_VERSION = re.compile(r"version|format|schema|schéma|protocol", re.I)


def _tirage(cle: str, modulo: int) -> int:
    from reflexion.taches import tirage
    return tirage(cle, modulo)


def _contexte_de_version(definition: ast.AST, constante: ast.Constant) -> bool:
    """Vrai si l'entier sert de version : affecté à un nom, passé à un mot-clé, rangé sous une clé ou comparé à une valeur dont le nom
    contient « version », « format », « schema » ou « protocol » (`VERSION = 3`, `{"version": 2}`, `if fmt_version == 1`)."""
    for n in ast.walk(definition):
        cibles: list = []
        if isinstance(n, ast.Assign) and n.value is constante:
            cibles = [ast.unparse(t) for t in n.targets]
        elif isinstance(n, ast.keyword) and n.value is constante and n.arg:
            cibles = [n.arg]
        elif isinstance(n, ast.Dict):
            cibles = [ast.unparse(k) for k, v in zip(n.keys, n.values) if v is constante and k is not None]
        elif isinstance(n, ast.Compare) and constante in n.comparators:
            cibles = [ast.unparse(n.left)]
        if any(CONTEXTE_DE_VERSION.search(c) for c in cibles):
            return True
    return False


def sauts_d_un_entier(valeur: int, entiers_du_fichier: dict, cle: str, version: bool = False) -> dict[str, int]:
    """À quoi ça sert : les nouvelles valeurs réalistes d'un entier littéral, une par sorte de saut.
    Exemple : sauts_d_un_entier(3, {3: 4, 100: 2, 7: 1}, "k") → {"fois_dix": 30, "plus_dix": 13, "autre_litteral": 100} ;
    sauts_d_un_entier(0, …) → {"plus_dix": 10, "zero_un": 1, …} ; sauts_d_un_entier(2, …, version=True) → {…, "version": 3}.
    Ce qu'elle fait : `× 10` (si l'entier n'est pas 0), `+ 10`, `÷ 10` (division entière, si l'entier vaut au moins 10), un autre entier
    littéral du même fichier (tiré par hachage parmi ceux qui ne sont pas des voisins ± 2 et qui sont positifs), `0 ↔ 1`, et `+ 1` quand
    l'entier sert de version. Les valeurs rendues sont positives (un littéral `ast` n'est jamais négatif : `-5` est `-(5)`)."""
    sortie: dict[str, int] = {}
    if valeur != 0:
        sortie["fois_dix"] = valeur * 10
    sortie["plus_dix"] = valeur + 10
    if valeur >= 10:
        sortie["divise_dix"] = valeur // 10
    autres = sorted(int(k) for k in entiers_du_fichier if int(k) >= 0 and abs(int(k) - valeur) > 2)
    if autres:
        sortie["autre_litteral"] = autres[_tirage(f"{cle}:autre", len(autres))]
    if valeur in (0, 1):
        sortie["zero_un"] = 1 - valeur
    if version:
        sortie["version"] = valeur + 1
    return sortie


def _remplacer_et_prouver(texte: str, constante: ast.Constant, nouveau: int) -> str | None:
    """Le texte où le littéral `constante` vaut `nouveau`, prouvé : l'arbre muté = l'arbre d'origine avec cette seule valeur changée."""
    octets = texte.encode("utf-8")
    debuts = [0] + [k + 1 for k, c in enumerate(octets) if c == 10]
    a = debuts[constante.lineno - 1] + constante.col_offset
    b = debuts[constante.end_lineno - 1] + constante.end_col_offset
    mute = (octets[:a] + str(nouveau).encode("utf-8") + octets[b:]).decode("utf-8")
    attendu = ast.parse(texte)
    cible = next((x for x in ast.walk(attendu) if isinstance(x, ast.Constant) and (x.lineno, x.col_offset, x.end_lineno, x.end_col_offset)
                  == (constante.lineno, constante.col_offset, constante.end_lineno, constante.end_col_offset)), None)
    if cible is None:
        return None
    cible.value = nouveau
    try:
        if ast.dump(ast.parse(mute)) != ast.dump(attendu):
            return None
    except (SyntaxError, ValueError):
        return None
    return mute


def construire_le_monde():
    """Le monde de l'instantané du jeu `reflexion-v3`, son index (avec les durées des tests, lues dans le cache de pytest) et le graphe des
    fonctions qu'un test rapide atteint — ce que `reflexion/jeu.py` construit, sans rien y changer. Rend (dossier, index, graphe)."""
    from reflexion.controles import durees_des_tests
    from reflexion.module import charger
    from reflexion.monde import instantane, monde_du_poc
    from reflexion.recherche import Graphe
    from reflexion.taches import DUREE_MAX_D_UN_TEST, FICHIERS_LENTS, Index

    resume = json.loads((G4.JEU_REFLEXION / "resume.json").read_text())
    tk = charger()
    sha, dossier = instantane(resume["instantané"])
    monde = monde_du_poc(tk, dossier, sha)
    index = Index(monde)
    index.durees = durees_des_tests(dossier, [c.removeprefix("poc/") for c in index.tests], processus=2)
    index.durees.update({c: max(index.durees.get(c, 0), 10 * DUREE_MAX_D_UN_TEST) for c in FICHIERS_LENTS})
    return dossier, index, Graphe(index)


def candidats_sauts(dossier: Path, index, graphe, par_fonction: int = MUTATIONS_PAR_FONCTION) -> list[dict]:
    """À quoi ça sert : les mutations candidates d'un entier aux sauts réalistes (étape A du cas 15).
    Exemple : dans `poc/mesures/faits_dits.py:score_ingestion.scores`, `round(x, 4)` → `round(x, 40)` (« fois_dix ») ; la tâche garde
    l'ancien (4), le nouveau (40), la ligne, les fichiers de test qui atteignent la fonction (3 au plus, les plus rapides).
    Ce qu'elle fait : pour chaque fonction de `graphe.par_fonction` (dans l'ordre d'un hachage, comme P4), ses entiers littéraux (sans
    descendre dans les fonctions emboîtées : `taches._noeuds_de_la_fonction`) ; pour chacun, les sauts de `sauts_d_un_entier` ; au plus
    `par_fonction` mutations par fonction, de sortes différentes, la sorte la moins tirée jusque-là d'abord (pour équilibrer les sortes) ;
    chaque texte muté est prouvé par `ast`."""
    from reflexion.taches import _noeuds_de_la_fonction, chemin_de_fichier, definition_de, index_parties, partage, tirage

    monde = index.monde
    m = monde.m
    textes = {c: (dossier / c).read_text(encoding="utf-8") for c in index.textes if (dossier / c).exists()}
    entiers = {c: dict(G4._entiers_du_fichier(t)) for c, t in textes.items()}
    tirees: collections.Counter = collections.Counter()
    sortie = []
    for f in sorted(graphe.par_fonction, key=lambda f: tirage(f"sauts:{chemin_de_fichier(monde, f)}:{m.name(f)}:{f}", 10 ** 9)):
        chemin = chemin_de_fichier(monde, f)
        nom = m.name(f)
        nom_noeud = next((c for role, c in index_parties(monde, f) if role == "nom"), None)
        if not nom or nom_noeud is None or m.is_compound(f) or chemin not in textes:
            continue
        texte = textes[chemin]
        definition = definition_de(texte, m.span_line(nom_noeud), nom)
        if definition is None:
            continue
        qualifie = monde.repondeur.qualifie(f)
        possibles = []
        for n in _noeuds_de_la_fonction(definition):
            if isinstance(n, ast.Constant) and type(n.value) is int:
                cle = f"sauts:{chemin}:{qualifie}:{n.lineno}:{n.col_offset}"
                for sorte, nouveau in sauts_d_un_entier(n.value, entiers[chemin], cle, _contexte_de_version(definition, n)).items():
                    possibles.append((sorte, n, nouveau, cle))
        if not possibles:
            continue
        possibles.sort(key=lambda x: (tirees[x[0]], tirage(f"{x[3]}:{x[0]}", 10 ** 9)))
        choisies, sortes = [], set()
        for sorte, n, nouveau, cle in possibles:
            if len(choisies) >= par_fonction:
                break
            if sorte in sortes:
                continue
            mute = _remplacer_et_prouver(texte, n, nouveau)
            if mute is None:
                continue
            sortes.add(sorte)
            tirees[sorte] += 1
            choisies.append((sorte, n, nouveau, mute))
        tests = graphe.par_fonction[f]
        fichiers = sorted({graphe.fichier_de_test[x] for x in tests}, key=lambda c: (index.durees.get(c.removeprefix("poc/"), 0), c))[:3]
        for sorte, n, nouveau, mute in choisies:
            sortie.append({
                "id": f"saut:{chemin}:{qualifie}:{n.lineno}:{n.col_offset}:{sorte}", "fichier": chemin, "fonction": qualifie,
                "split": partage(chemin), "mutation": {"sorte": sorte, "ligne": n.lineno, "colonne": n.col_offset, "ancien": n.value,
                                                       "nouveau": nouveau},
                "textes_modifiés": {chemin: mute}, "cibles_pytest": [c.removeprefix("poc/") for c in fichiers],
                "atteignants": {monde.repondeur.qualifie(t) + "@" + graphe.fichier_de_test[t]: cran for t, cran in tests.items()}})
    return sortie


def ecrire_candidats() -> dict:
    """Étape A : construit le monde, écrit `mutations_candidates.jsonl` (une mutation par ligne, dans l'ordre où l'étape B les teste :
    les sortes entrelacées) ; rend un petit bilan."""
    debut = time.perf_counter()
    dossier, index, graphe = construire_le_monde()
    cands = candidats_sauts(dossier, index, graphe)
    par_sorte: dict[str, list] = collections.defaultdict(list)
    for c in cands:
        par_sorte[c["mutation"]["sorte"]].append(c)
    ordre = []
    while any(par_sorte.values()):         # entrelacer les sortes : une borne de 600 garde toutes les sortes
        for s in SAUTS:
            if par_sorte.get(s):
                ordre.append(par_sorte[s].pop(0))
    DOSSIER_DONNEES.mkdir(parents=True, exist_ok=True)
    with open(CANDIDATS, "w", encoding="utf-8") as f:
        for c in ordre:
            f.write(json.dumps({**c, "dossier": str(dossier)}, ensure_ascii=False) + "\n")
    bilan = {"fonctions atteintes par un test rapide": len(graphe.par_fonction), "candidates": len(ordre),
             "par sorte": dict(collections.Counter(c["mutation"]["sorte"] for c in ordre)), "secondes": round(time.perf_counter() - debut)}
    (DOSSIER_DONNEES / "mutations_candidates.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1))
    return bilan


def _tuer_et_tracer(candidat: dict) -> dict:
    """Étape B pour une mutation : pytest sur ses fichiers de test (original puis muté, `recherche.tuer`) ; si un test qui passait rougit,
    la trace des 3 premiers tests cassés par le greffon de P4 (`controles.tracer`). Les textes d'origine sont lus dans l'instantané."""
    from reflexion.controles import DELAI_DE_RECHERCHE, TESTS_TRACES, identifiant_pytest, tracer
    from reflexion.recherche import tuer

    dossier = Path(candidat["dossier"])
    originaux = {c: (dossier / c).read_text(encoding="utf-8") for c in candidat["textes_modifiés"]}
    debut = time.perf_counter()
    try:
        tuee = tuer(candidat, dossier, originaux)
    except Exception as erreur:  # noqa: BLE001 — une mutation qui casse pytest lui-même
        return {"id": candidat["id"], "cassés": [], "erreur": f"{type(erreur).__name__}: {erreur}"[:300]}
    tuee["secondes (tuer)"] = round(time.perf_counter() - debut, 2)
    if tuee["cassés"]:
        fichiers = {"poc/" + c: None for c in _fichiers_de_l_instantane(dossier)}
        identifiants = [identifiant_pytest(n, fichiers) for n in tuee["cassés"][:TESTS_TRACES]]
        trace = tracer(dossier, candidat["textes_modifiés"], identifiants, delai=DELAI_DE_RECHERCHE)
        tuee["trace"] = trace["erreurs"]
        cadres = [c for e in trace["erreurs"] for c in e.get("cadres", [])]
        tuee["ligne fautive dans la trace"] = any(c["fichier"] == candidat["fichier"] and c["ligne"] == candidat["mutation"]["ligne"]
                                                  for c in cadres)
        tuee["secondes (trace)"] = round(trace["µs"] / 1e6, 2)
    return tuee


_FICHIERS: dict = {}


def _fichiers_de_l_instantane(dossier: Path) -> list[str]:
    """Les fichiers Python de l'instantané, relatifs à `poc/` (« tests/test_x.py ») : `identifiant_pytest` en a besoin."""
    if dossier not in _FICHIERS:
        _FICHIERS[dossier] = [str(p.relative_to(dossier / "poc")) for p in (dossier / "poc").rglob("*.py")]
    return _FICHIERS[dossier]


def tuer_les_candidats(processus: int = 2, borne: int = 600) -> dict:
    """Étape B : soumet les `borne` premières mutations candidates aux tests (`processus` ouvriers), écrit une ligne par mutation dans
    `mutations_tuees.jsonl` ; reprend où il s'est arrêté (les ids déjà écrits sont sautés)."""
    import multiprocessing

    cands = [json.loads(l) for l in open(CANDIDATS, encoding="utf-8")][:borne]
    faits = set()
    if TUEES.exists():
        faits = {json.loads(l)["id"] for l in open(TUEES, encoding="utf-8") if l.strip()}
    restants = [c for c in cands if c["id"] not in faits]
    debut = time.perf_counter()
    n = 0
    with open(TUEES, "a", encoding="utf-8") as f, multiprocessing.get_context("fork").Pool(processus) as pool:
        for r in pool.imap(_tuer_et_tracer, restants, chunksize=1):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
            if n % 20 == 0:
                print(f"  {n}/{len(restants)} · {time.perf_counter() - debut:.0f} s", flush=True)
    return {"testées": n, "déjà faites": len(faits), "secondes": round(time.perf_counter() - debut)}


def tuteur_valeur_execution_fichier(contexte: dict) -> list[Option]:
    """À quoi ça sert : le tuteur 15 de G4, fermé sur les entiers du fichier — un saut réaliste (`× 10`, un autre littéral) sort des
    voisins ± 2 ; l'ancienne valeur est souvent un entier déjà écrit ailleurs dans le fichier.
    Exemple : littéral actuel 40 (était 4), trace `assert 0.667 == 0.6667` → [4 (décimales de l'attendu, 0,85), 41, 39 (voisins), …,
    puis 2, 1, 3… (entiers du fichier par fréquence, 0,01 à 0,06)].
    Ce qu'elle fait : les options de `G4.tuteur_valeur_execution` (exécution puis voisins, selon `contexte`), puis chaque entier du fichier
    qui n'y est pas encore, à 0,01 + 0,05 × sa part (sous les voisins ± 2 et sous les preuves faibles de l'exécution) ; jamais la valeur
    actuelle."""
    options = G4.tuteur_valeur_execution(contexte)
    deja = {o.valeur for o in options}
    actuel = G4._entier(G4._litteral(str(contexte.get("valeur_actuelle"))))
    entiers = {int(k): n for k, n in (contexte.get("entiers_du_fichier") or {}).items()}
    total = sum(entiers.values()) or 1
    supplement = [Option(v, round(0.01 + 0.05 * n / total, 6), "comptes") for v, n in sorted(entiers.items(), key=lambda x: -x[1])
                  if v not in deja and v != actuel]
    return sorted(options + supplement, key=lambda o: -o.score)


POIDS_SOMME = {"voisin1": 0.1, "voisin2": 0.05, "fichier": 0.3, "faible": 0.3}   # fixés sur la part train (voir mesurer_115)


def tuteur_valeur_execution_somme(contexte: dict) -> list[Option]:
    """À quoi ça sert : la valeur d'un entier fautif, quand le saut peut être ± 1 comme × 10 : les sources s'ADDITIONNENT au lieu de
    se ranger par étages (G4 met toujours les voisins ± 1 devant les entiers du fichier, ce qui ne vaut que pour des mutations ± 1).
    Exemple : littéral actuel 40, fichier {4: 3, 2: 1, 40: 1}, trace `assert 0.6667 == 0.667` → 4 = 0,85 (décimales de l'attendu)
    + 0,3 × 3/4 (part dans le fichier) ; 41 = 0,1 (voisin) ; 2 = 0,3 × 1/4.
    Ce qu'elle fait : les preuves de l'exécution de `G4.tuteur_valeur_execution` sans voisins (fortes, score ≥ 0,8, gardées ; faibles
    × `faible`), + `fichier` × la part de la valeur parmi les entiers du fichier (valeur actuelle exclue), + `voisin1` pour ± 1 et
    `voisin2` pour ± 2 ; `contexte["poids"]` remplace `POIDS_SOMME` ; `contexte["trace"] = []` donne la variante sans exécution."""
    poids = {**POIDS_SOMME, **(contexte.get("poids") or {})}
    actuel = G4._entier(G4._litteral(str(contexte.get("valeur_actuelle"))))
    total: dict = collections.defaultdict(float)
    source: dict = {}
    for o in G4.tuteur_valeur_execution(dict(contexte, voisins=False)):
        total[o.valeur] += o.score if o.score >= 0.8 else o.score * poids["faible"]
        source[o.valeur] = "exécution"
    entiers = {int(k): n for k, n in (contexte.get("entiers_du_fichier") or {}).items() if int(k) != actuel}
    n_total = sum(entiers.values()) or 1
    for v, n in entiers.items():
        total[v] += poids["fichier"] * n / n_total
        source.setdefault(v, "comptes")
    if actuel is not None:
        for d, cle in ((1, "voisin1"), (-1, "voisin1"), (2, "voisin2"), (-2, "voisin2")):
            total[actuel + d] += poids[cle]
            source.setdefault(actuel + d, "état")
    return sorted((Option(v, round(s, 6), source[v]) for v, s in total.items() if v != actuel), key=lambda o: -o.score)


def exemples_sauts() -> list[tuple[dict, Exemple]]:
    """À quoi ça sert : les exemples du cas 15 sur des sauts réalistes, depuis les mutations que les tests ont vues (`mutations_tuees.jsonl`).
    Exemple : `round(x, 4)` → `round(x, 40)` (« fois_dix »), test rouge `assert 0.6667 == 0.667…` → contexte {valeur_actuelle "40",
    trace […], entiers_du_fichier {…}}, attendu 4.
    Ce qu'elle fait : joint chaque mutation tuée (au moins un test rouge, une trace) à sa candidate ; les entiers du fichier sont ceux de
    l'instantané, une occurrence de l'ancien remplacée par le nouveau (le fichier tel que le voit la réparation). Rend [(mutation, Exemple)]."""
    cands = {c["id"]: c for c in map(json.loads, open(CANDIDATS, encoding="utf-8"))}
    entiers_cache: dict = {}
    sortie = []
    for t in map(json.loads, open(TUEES, encoding="utf-8")):
        if not t.get("cassés") or t["id"] not in cands:
            continue
        c = cands[t["id"]]
        m = c["mutation"]
        if c["fichier"] not in entiers_cache:
            entiers_cache[c["fichier"]] = G4._entiers_du_fichier((Path(c["dossier"]) / c["fichier"]).read_text(encoding="utf-8"))
        entiers = collections.Counter(entiers_cache[c["fichier"]])
        entiers[int(m["ancien"])] -= 1
        entiers[int(m["nouveau"])] += 1
        entiers = +entiers
        contexte = {"valeur_actuelle": str(m["nouveau"]), "trace": t.get("trace") or [], "entiers_du_fichier": dict(entiers.most_common())}
        sortie.append(({**m, "split": c["split"], "ligne fautive dans la trace": t.get("ligne fautive dans la trace")},
                       Exemple(contexte, int(m["ancien"]), c["id"])))
    return sortie


# ─── la mutation `renvoi` : la variable rendue, lue dans les valeurs locales de la fonction à son retour ──────────────────────────

GREFFON_G4B = Path(__file__).resolve().parent / "greffons_g4b"
RETOURS = DOSSIER_DONNEES / "retours_renvoi.jsonl"


def _reparations_renvoi() -> list[dict]:
    """Les réparations de la mutation `renvoi` du jeu `reflexion-v3` (les trois parts)."""
    sortie = []
    for part in ("train", "dev", "test"):
        with gzip.open(G4.JEU_REFLEXION / f"{part}.jsonl.gz", "rt") as f:
            for ligne in f:
                d = json.loads(ligne)
                if d.get("famille") == "réparation" and (d.get("mutation") or {}).get("sorte") == "renvoi":
                    sortie.append({k: d[k] for k in ("id", "fichier", "fonction", "split", "mutation", "trace", "but", "cibles_pytest")})
    return sortie


def texte_mute_renvoi(original: str, mutation: dict) -> str | None:
    """Le texte muté d'une réparation `renvoi`, refait depuis l'original : à l'octet `début`, le nom `ancien` devient `nouveau` (la
    mutation ne change rien avant elle, donc l'octet est le même dans les deux textes) ; None si l'original n'a pas `ancien` à cet octet."""
    octets = original.encode("utf-8")
    a, ancien = mutation["début"], mutation["ancien"].encode("utf-8")
    if octets[a:a + len(ancien)] != ancien:
        return None
    return (octets[:a] + mutation["nouveau"].encode("utf-8") + octets[a + len(ancien):]).decode("utf-8")


def _retours_d_une_reparation(tache: dict) -> dict:
    """pytest sur les tests rouges d'une réparation `renvoi` (3 au plus, ceux de la trace de P4), avec le greffon `retour_g4b_pytest` :
    les valeurs locales de la fonction mutée à chacun de ses retours. Une copie de l'instantané par lancement (effacée ensuite)."""
    import os
    import shutil
    import subprocess
    import tempfile
    from reflexion.controles import MODULE_DES_TESTS

    resume = json.loads((G4.JEU_REFLEXION / "resume.json").read_text())
    from reflexion.monde import DOSSIER as DOSSIER_REFLEXION
    instantane = DOSSIER_REFLEXION / "instantanes" / resume["instantané"][:12]
    original = (instantane / tache["fichier"]).read_text(encoding="utf-8")
    mute = texte_mute_renvoi(original, tache["mutation"])
    if mute is None:
        return {"id": tache["id"], "erreur": "mutation introuvable"}
    tests = list(dict.fromkeys(t["test"] for t in tache.get("trace") or []))[:3] or [tache["but"]["nom"]]
    (DOSSIER_DONNEES / "tmp").mkdir(parents=True, exist_ok=True)
    dossier = Path(tempfile.mkdtemp(prefix="retour-", dir=DOSSIER_DONNEES / "tmp"))
    try:
        shutil.copytree(instantane / "poc", dossier / "poc", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        (dossier / tache["fichier"]).write_text(mute, encoding="utf-8")
        sortie = dossier / "retours.jsonl"
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONHASHSEED": "0",
               "PYTHONPATH": os.pathsep.join([str(MODULE_DES_TESTS), str(GREFFON_G4B)]),
               "G4B_RETOUR_FICHIER": tache["fichier"], "G4B_RETOUR_NOM": tache["fonction"].split(".")[-1],
               "G4B_RETOUR_LIGNE": str(tache["mutation"]["ligne"]), "G4B_RETOUR_SORTIE": str(sortie)}
        debut = time.perf_counter()
        try:
            subprocess.run([str(RACINE_POC.parent / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                            "-p", "retour_g4b_pytest", *tests], cwd=dossier / "poc", capture_output=True, text=True, timeout=120, env=env)
        except subprocess.TimeoutExpired:
            return {"id": tache["id"], "erreur": "plus de 120 s"}
        lignes = [json.loads(l) for l in sortie.read_text(encoding="utf-8").splitlines()] if sortie.exists() else []
        return {"id": tache["id"], "tests": lignes, "secondes": round(time.perf_counter() - debut, 2)}
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


def tracer_les_retours(processus: int = 2) -> dict:
    """Lance `_retours_d_une_reparation` sur toutes les réparations `renvoi` (`processus` ouvriers), écrit `retours_renvoi.jsonl`
    (reprend où il s'est arrêté)."""
    import multiprocessing

    taches = _reparations_renvoi()
    faits = {json.loads(l)["id"] for l in open(RETOURS, encoding="utf-8")} if RETOURS.exists() else set()
    restantes = [t for t in taches if t["id"] not in faits]
    debut = time.perf_counter()
    with open(RETOURS, "a", encoding="utf-8") as f, multiprocessing.get_context("fork").Pool(processus) as pool:
        for r in pool.imap(_retours_d_une_reparation, restantes, chunksize=1):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
    return {"tâches": len(taches), "lancées": len(restantes), "secondes": round(time.perf_counter() - debut)}


def tuteur_variable_rendue(contexte: dict) -> list[Option]:
    """À quoi ça sert : à la réparation d'un `return x` fautif, proposer la variable à rendre.
    Exemple : `noms_et_valeurs` rend `q_objet` au lieu de `sortie` ; le test attend `{'Harvard': …}` ; au retour de la fonction, les
    locales sont `sortie = {'Harvard': …}`, `q_objet = 'Q13371'`, … → [("sortie", 1.0, exécution), puis les autres noms de la fonction].
    Ce qu'elle fait : contexte = {"nom_actuel": "q_objet", "noms": [paramètres et noms écrits par la fonction, dans l'ordre],
    "attendus": [textes `droite` des comparaisons `==` de la trace], "retours": [{"rendu", "locales": [[nom, valeur]…]}…],
    "executer": bool}. (1) Une locale dont la valeur au retour égale un attendu du test, 1,0 ; (2) une locale de même type (même début de
    `repr` : `{`, `[`, `'`, chiffre) que l'attendu, 0,4 ; (3) une locale dont la valeur au retour diffère de la valeur rendue, 0,2 ;
    (4) les noms de la fonction dans l'ordre (paramètres d'abord), 0,1 − 0,001 × rang. Le nom actuel n'est jamais proposé.
    Sans exécution (`executer` faux) : (4) seul, le témoin de ce que les valeurs au retour apportent."""
    actuel = contexte.get("nom_actuel")
    scores: dict = {}
    if contexte.get("executer", True):
        attendus = [a for a in contexte.get("attendus") or [] if a]
        for r in contexte.get("retours") or []:
            for nom, v in r.get("locales") or []:
                if nom == actuel or nom not in (contexte.get("noms") or [nom]):
                    continue
                if any(egal_par_valeur(v, a) for a in attendus):
                    G4._ajouter(scores, nom, 1.0, "exécution")
                elif any(v[:1] == a[:1] or (v[:1].isdigit() and a[:1].isdigit()) for a in attendus):
                    G4._ajouter(scores, nom, 0.4, "exécution")
                elif v != r.get("rendu"):
                    G4._ajouter(scores, nom, 0.2, "exécution")
    for k, nom in enumerate(contexte.get("noms") or []):
        if nom != actuel:
            G4._ajouter(scores, nom, 0.1 - 0.001 * k, "schéma")
    return G4._options(scores)


def exemples_renvoi() -> list[tuple[dict, Exemple]]:
    """Les exemples de la mutation `renvoi` : une réparation par exemple (contexte de `tuteur_variable_rendue`, attendu = l'ancien nom) ;
    les noms de la fonction sont lus dans l'original de l'instantané (`reflexion.taches._locales`)."""
    from reflexion.monde import DOSSIER as DOSSIER_REFLEXION
    from reflexion.taches import _locales

    resume = json.loads((G4.JEU_REFLEXION / "resume.json").read_text())
    instantane = DOSSIER_REFLEXION / "instantanes" / resume["instantané"][:12]
    retours = {r["id"]: r for r in map(json.loads, open(RETOURS, encoding="utf-8"))} if RETOURS.exists() else {}
    sortie = []
    for t in _reparations_renvoi():
        m = t["mutation"]
        arbre = ast.parse((instantane / t["fichier"]).read_text(encoding="utf-8"))
        nom = t["fonction"].split(".")[-1]
        defs = [n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom
                and n.lineno <= m["ligne"] <= (n.end_lineno or n.lineno)]
        if not defs:
            continue
        definition = min(defs, key=lambda n: (n.end_lineno or 0) - n.lineno)
        attendus = [x["comparaison"]["droite"] for x in t.get("trace") or [] if (x.get("comparaison") or {}).get("op") == "=="]
        r = retours.get(t["id"]) or {}
        lus = [x for test in r.get("tests") or [] for x in test.get("retours") or []]
        sortie.append(({**m, "split": t["split"], "retours lus": bool(lus), "attendus": bool(attendus)},
                       Exemple({"nom_actuel": m["nouveau"], "noms": _locales(definition), "attendus": attendus, "retours": lus},
                               m["ancien"], t["id"])))
    return sortie


def _mesure_renvoi() -> dict:
    """La mesure de la mutation `renvoi` : avec et sans les valeurs au retour ; sur les tâches dont la trace a une comparaison `==`."""
    exs = exemples_renvoi()
    tous = [e for _, e in exs]
    comp = [e for m, e in exs if m["attendus"]]
    sans = [Exemple(dict(e.contexte, executer=False), e.attendu, e.provenance) for e in tous]
    concret = next((e for m, e in exs if m["attendus"] and m["retours lus"]
                    and (o := tuteur_variable_rendue(e.contexte)) and o[0].valeur == e.attendu and o[0].source == "exécution"), None)
    return {"exemples": len(tous), "retours lus": sum(m["retours lus"] for m, _ in exs),
            "trace avec une comparaison ==": len(comp),
            "tuteur (valeurs au retour + noms)": couverture(tuteur_variable_rendue, tous),
            "témoin : noms de la fonction dans l'ordre, sans exécution": couverture(tuteur_variable_rendue, sans),
            "traces avec une comparaison ==, tuteur": couverture(tuteur_variable_rendue, comp),
            "traces avec une comparaison ==, témoin": couverture(tuteur_variable_rendue, [Exemple(dict(e.contexte, executer=False), e.attendu)
                                                                                            for e in comp]),
            "cas concret": G4._cas_concret(tuteur_variable_rendue, concret) if concret else None}


def _ecart(m: dict) -> str:
    e = abs(int(m["nouveau"]) - int(m["ancien"]))
    return "1" if e == 1 else "2" if e == 2 else "3 à 10" if e <= 10 else "11 ou plus"


def mesurer_115() -> dict:
    """Mesure le cas 15 sur des sauts réalistes : le tuteur de G4 avec et sans la trace, la variante fermée sur le fichier, le témoin ;
    par sorte de saut, par écart, par part ; la pondération par les écarts des vrais commits d'un entier (CommitPackFT, G4)."""
    exs = exemples_sauts()
    tous = [e for _, e in exs]

    def var(e: Exemple, **k) -> Exemple:
        return Exemple(dict(e.contexte, **k), e.attendu, e.provenance)
    variantes = {
        "tuteur G4 (exécution + voisins)": (G4.tuteur_valeur_execution, lambda e: e),
        "exécution seule (G4 sans voisins)": (G4.tuteur_valeur_execution, lambda e: var(e, voisins=False)),
        "voisins seuls (G4 sans trace)": (G4.tuteur_valeur_execution, lambda e: var(e, trace=[])),
        "exécution + voisins + entiers du fichier": (tuteur_valeur_execution_fichier, lambda e: e),
        "voisins + entiers du fichier, sans trace": (tuteur_valeur_execution_fichier, lambda e: var(e, trace=[])),
        "exécution + entiers du fichier, sans voisins": (tuteur_valeur_execution_fichier, lambda e: var(e, voisins=False)),
        "témoin naïf (entiers du fichier par fréquence, valeur actuelle comprise)": (G4.temoin_valeur_execution, lambda e: e),
    }
    details: dict = {"jeu": "mutations d'un entier aux sauts réalistes sur les fonctions de poc/ atteintes par un test rapide "
                            "(instantané de reflexion-v3), gardées si un test rougit ; trace du greffon de P4",
                     "candidates": json.loads((DOSSIER_DONNEES / "mutations_candidates.bilan.json").read_text())}
    testees = [json.loads(l) for l in open(TUEES, encoding="utf-8")]
    cands = {c["id"]: c for c in map(json.loads, open(CANDIDATS, encoding="utf-8"))}
    par_sorte_bilan: dict = collections.defaultdict(collections.Counter)
    for t in testees:
        s = cands[t["id"]]["mutation"]["sorte"]
        par_sorte_bilan[s]["testées"] += 1
        par_sorte_bilan[s]["tuées"] += bool(t.get("cassés"))
        par_sorte_bilan[s]["ligne fautive dans la trace"] += bool(t.get("ligne fautive dans la trace"))
        par_sorte_bilan[s]["avec une comparaison dans la trace"] += any((x.get("comparaison") or {}).get("op") for x in t.get("trace") or [])
    details["testées et tuées, par sorte"] = {k: dict(v) for k, v in par_sorte_bilan.items()}
    details["secondes par mutation (tuer, médiane)"] = sorted(t.get("secondes (tuer)", 0) for t in testees)[len(testees) // 2] if testees else None
    details["variantes"] = {nom: couverture(t, [f(e) for e in tous]) for nom, (t, f) in variantes.items()}
    details["par sorte de saut"] = {s: {nom: couverture(t, [f(e) for m, e in exs if m["sorte"] == s])["couverture"]
                                        for nom, (t, f) in variantes.items()} | {"exemples": sum(m["sorte"] == s for m, _ in exs)}
                                    for s in SAUTS if any(m["sorte"] == s for m, _ in exs)}
    details["par écart |nouveau − ancien|"] = {b: {nom: couverture(t, [f(e) for m, e in exs if _ecart(m) == b])["couverture"]
                                                   for nom, (t, f) in variantes.items()} | {"exemples": sum(_ecart(m) == b for m, _ in exs)}
                                               for b in ("1", "2", "3 à 10", "11 ou plus") if any(_ecart(m) == b for m, _ in exs)}
    details["dev + test seulement"] = {nom: couverture(t, [f(e) for m, e in exs if m["split"] != "train"])["couverture"]
                                       for nom, (t, f) in variantes.items()}
    avec_comp = [(m, e) for m, e in exs if any((x.get("comparaison") or {}).get("op") for x in e.contexte["trace"])]
    details["traces avec une comparaison"] = {nom: couverture(t, [f(e) for _, e in avec_comp])["couverture"] | {"exemples": len(avec_comp)}
                                             for nom, (t, f) in variantes.items()}
    forts = [(e, o[0]) for e in tous if (o := G4.tuteur_valeur_execution(e.contexte)) and o[0].source == "exécution"]
    details["preuve de l'exécution en tête : juste / en tout"] = [sum(o.valeur == e.attendu for e, o in forts), len(forts)]
    # Le jeu mêlé : les écarts de 1 viennent du jeu de P4 (284 mutations ± 1), les autres de ces sauts ; chaque tranche d'écart pèse
    # comme dans les 364 vrais commits d'un seul entier de CommitPackFT (G4) : 1 → 123, 3 à 10 → 59, 11 ou plus → 168 (l'écart 2, 14
    # commits, n'a pas d'exemple : ni P4 ni ces sauts ne le tirent).
    poids_ecart = {"1": 123, "3 à 10": 59, "11 ou plus": 168}
    p4 = G4.exemples_valeur_execution()
    melange = [(p, "1", e) for p, e in p4] + [(m["split"], _ecart(m), e) for m, e in exs if _ecart(m) in ("3 à 10", "11 ou plus")]

    def ponderee(tuteur, f, parts) -> dict:
        sortie = {}
        for k in ("1", "5", "20"):
            acc = 0.0
            for b, w in poids_ecart.items():
                lot = [f(e) for p, bb, e in melange if bb == b and p in parts]
                acc += w * (couverture(tuteur, lot)["couverture"][k] if lot else 0.0)
            sortie[k] = round(acc / sum(poids_ecart.values()), 4)
        return sortie
    # les poids de la somme, choisis sur la part train seule (@1 + @5 pondérés), puis mesurés sur dev + test
    grille = []
    for v1 in (0.02, 0.05, 0.1, 0.2):
        for fi in (0.1, 0.3, 1.0):
            for fa in (0.3, 1.0):
                pz = {"voisin1": v1, "voisin2": v1 / 2, "fichier": fi, "faible": fa}
                r = ponderee(tuteur_valeur_execution_somme, lambda e, pz=pz: var(e, poids=pz), {"train"})
                grille.append((r["1"] + r["5"], pz, r))
    grille.sort(key=lambda x: -x[0])
    choisis = grille[0][1]
    details["somme : poids choisis sur train (@1 + @5 pondérés)"] = {"poids": choisis, "train": grille[0][2],
                                                                    "poids du code (POIDS_SOMME)": POIDS_SOMME,
                                                                    "les 5 meilleurs sur train": [[g[1], g[2]] for g in grille[:5]]}
    variantes_m = {**variantes,
                   "somme (exécution + fichier + voisins), poids choisis sur train": (tuteur_valeur_execution_somme,
                                                                                      lambda e: var(e, poids=choisis)),
                   "somme sans trace (fichier + voisins)": (tuteur_valeur_execution_somme, lambda e: var(e, poids=choisis, trace=[])),
                   "somme, poids du code": (tuteur_valeur_execution_somme, lambda e: e),
                   "somme sans trace, poids du code": (tuteur_valeur_execution_somme, lambda e: var(e, trace=[]))}
    details["jeu mêlé pondéré par les écarts des vrais commits (dev + test)"] = {
        nom: ponderee(t, f, {"dev", "test"}) for nom, (t, f) in variantes_m.items()}
    details["jeu mêlé pondéré par les écarts des vrais commits (toutes parts)"] = {
        nom: ponderee(t, f, {"train", "dev", "test"}) for nom, (t, f) in variantes_m.items()}
    details["jeu mêlé : exemples par tranche d'écart"] = dict(collections.Counter(b for _, b, _ in melange))
    details["variantes, sauts seuls : somme"] = {nom: couverture(t, [f(e) for e in tous]) for nom, (t, f) in variantes_m.items()
                                                 if nom.startswith("somme")}

    def bien(e):
        o = tuteur_valeur_execution_somme(var(e, poids=choisis).contexte)
        return o and o[0].valeur == e.attendu and o[0].source == "exécution"
    concret = next((e for m, e in exs if m["sorte"] == "fois_dix" and bien(e) and any(
        (x.get("comparaison") or {}).get("op") == "==" for x in e.contexte["trace"])), None) or next((e for e in tous if bien(e)), tous[0])
    details["cas concret"] = {"provenance": concret.provenance, "trace": [{k: x.get(k) for k in ("test", "exception", "message",
                                                                                                   "comparaison")}
                                                                          for x in concret.contexte["trace"][:1]],
                              "tuteur G4": G4._cas_concret(G4.tuteur_valeur_execution, concret),
                              "somme": G4._cas_concret(tuteur_valeur_execution_somme, var(concret, poids=choisis)),
                              "somme sans trace": G4._cas_concret(tuteur_valeur_execution_somme, var(concret, poids=choisis, trace=[])),
                              "témoin": G4._cas_concret(G4.temoin_valeur_execution, concret)}
    details["mutation renvoi (greffon G4b : locales de la fonction à son retour)"] = _mesure_renvoi()
    mesure = couverture(tuteur_valeur_execution_somme, [var(e, poids=choisis) for e in tous])
    ecrire_mesure("code", 115, "valeur tirée de l'exécution sur des sauts réalistes (suite du cas 15)", mesure, details)
    return {"mesure": mesure, "détails": details}


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# 2. Cas 19 — le trou d'une branche sœur, lu dans la constante de la branche
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def _mots(texte: str) -> list[str]:
    """Les mots d'un identifiant ou d'une chaîne, en minuscules : casse chameau, chiffres, séparateurs.
    Exemple : "DefaultValue" → ["default", "value"] ; "SHA-1" → ["sha", "1"] ; "HTTPServer" → ["http", "server"] ; "no_echo" → ["no", "echo"]."""
    return [m.lower() for m in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+", texte)]


def variantes_de_constante(constante: str) -> dict[str, str]:
    """À quoi ça sert : les écritures d'une constante de branche qu'un nom ou une chaîne de son corps reprend (les normalisations).
    Exemple : "'DefaultValue'" → {"brute": "DefaultValue", "minuscule": "defaultvalue", "MAJUSCULE": "DEFAULTVALUE", "serpent":
    "default_value", "SERPENT": "DEFAULT_VALUE", "collé": "defaultvalue", "chameau": "defaultValue", "Chameau": "DefaultValue", "tiret":
    "default-value"} ; "'samp.client.receiveCall'" → aussi "dernier:serpent" = "receive_call".
    Ce qu'elle fait : retire les guillemets (une constante entière ou une classe d'`isinstance` garde son texte) ; pour le texte entier et,
    s'il est pointé ou à barres, pour son dernier segment (préfixe « dernier: »), les variantes de casse et de séparateur."""
    brut = constante
    if brut[:2] in ("b'", 'b"') and len(brut) >= 3:
        brut = brut[2:-1]
    elif len(brut) >= 2 and brut[0] == brut[-1] and brut[0] in "'\"":
        brut = brut[1:-1]
    sortie: dict[str, str] = {}

    def ajouter(prefixe: str, t: str) -> None:
        if not t:
            return
        mots = _mots(t)
        sortie[prefixe + "brute"] = t
        sortie[prefixe + "minuscule"] = t.lower()
        sortie[prefixe + "MAJUSCULE"] = t.upper()
        if mots:
            sortie[prefixe + "serpent"] = "_".join(mots)
            sortie[prefixe + "SERPENT"] = "_".join(mots).upper()
            sortie[prefixe + "collé"] = "".join(mots)
            sortie[prefixe + "chameau"] = mots[0] + "".join(m.capitalize() for m in mots[1:])
            sortie[prefixe + "Chameau"] = "".join(m.capitalize() for m in mots)
            sortie[prefixe + "tiret"] = "-".join(mots)
    ajouter("", brut)
    dernier = re.split(r"[./:]", brut)[-1]
    if dernier and dernier != brut:
        ajouter("dernier:", dernier)
    return sortie


def regles_des_soeurs(soeurs: list[tuple[str, str]]) -> collections.Counter:
    """À quoi ça sert : apprendre, sur les branches sœurs, comment la feuille du trou s'écrit depuis la constante de la branche.
    Exemple : [("'DefaultValue'", "default_value"), ("'NoEcho'", "no_echo")] → Counter({("serpent", "", ""): 2, …}) ;
    [("'json'", "dump_json"), ("'yaml'", "dump_yaml")] → Counter({("brute", "dump_", ""): 2, ("minuscule", "dump_", ""): 2, …}).
    Ce qu'elle fait : pour chaque sœur, chaque variante de sa constante (`variantes_de_constante`) contenue dans sa feuille donne une règle
    (variante, préfixe, suffixe) ; une règle compte une fois par sœur qu'elle explique."""
    regles: collections.Counter = collections.Counter()
    for constante, feuille in soeurs:
        vues = set()
        for nom, v in variantes_de_constante(constante).items():
            if v and v in feuille:
                i = feuille.index(v)
                vues.add((nom, feuille[:i], feuille[i + len(v):]))
        regles.update(vues)
    return regles


def tuteur_trou_par_constante(contexte: dict) -> list[Option]:
    """À quoi ça sert : remplir le trou d'une nouvelle branche sœur (une feuille qui diffère d'une sœur à l'autre) depuis la constante de
    la nouvelle branche.
    Exemple : chaîne `if name == 'DefaultValue': self.default_value = value elif name == 'NoEcho': self.no_echo = bool(value)…`, nouvelle
    branche `elif name == 'ParameterKey':` → [("parameter_key", 1.0, règle « serpent » apprise sur les sœurs), …].
    Ce qu'elle fait : contexte = {"constante": "'ParameterKey'", "soeurs": [(constante, feuille au même trou)…], "noms_du_fichier":
    {feuille: compte} (les feuilles du fichier, sans la branche à écrire)}. Trois sources, de la plus forte à la plus faible :
    (1) les règles apprises sur les sœurs (`regles_des_soeurs`) appliquées à la nouvelle constante : score = part des sœurs expliquées
        (+ 0,001 si le nom produit existe déjà dans le fichier ; si le fichier a le même nom à la casse près, ce nom-là aussi) ; quand les
        sœurs ont des entiers en suite arithmétique (4, 3, 2), le terme suivant (1) à 0,4 ; les valeurs des sœurs elles-mêmes, à
        0,15 × leur part (un trou `True` / `False`) ;
    (2) les feuilles du fichier dont la forme normalisée (minuscules, lettres et chiffres) égale celle de la constante (0,3), la contient
        (0,2) ou y est contenue (0,1), départagées par leur compte ;
    (3) les variantes de la constante sans règle (0,05 pour la brute et la forme serpent, 0,02 pour les autres) ;
    enfin les autres feuilles du fichier par fréquence (0,01 × part), pour que la liste soit fermée sur ce que le fichier montre."""
    constante = contexte.get("constante") or ""
    soeurs = contexte.get("soeurs") or []
    noms = contexte.get("noms_du_fichier") or {}
    scores: dict = {}
    variantes = variantes_de_constante(constante)
    par_normal: dict = {}
    for feuille in noms:
        par_normal.setdefault(G4._normal(feuille), feuille)
    for (nom, prefixe, suffixe), n in regles_des_soeurs(soeurs).most_common():
        if nom in variantes:
            v = prefixe + variantes[nom] + suffixe
            s = n / max(1, len(soeurs))
            G4._ajouter(scores, v, s + (0.001 if v in noms else 0.0), "état")
            existant = par_normal.get(G4._normal(v))
            if existant is not None and existant != v:         # « LatlonOptions » produit, « LatLonOptions » écrit dans le fichier
                G4._ajouter(scores, existant, s + 0.002, "état")
    valeurs = [f for _, f in soeurs]
    entiers = [int(f) for f in valeurs if re.fullmatch(r"-?\d+", f)]
    if len(entiers) == len(valeurs) >= 2 and len({b - a for a, b in zip(entiers, entiers[1:])}) == 1 and entiers[1] != entiers[0]:
        G4._ajouter(scores, str(entiers[-1] + entiers[1] - entiers[0]), 0.4, "état")     # 4, 3, 2 → 1 (suite arithmétique)
    for f, n in collections.Counter(valeurs).most_common():
        G4._ajouter(scores, f, 0.15 * n / len(valeurs), "état")                            # une des valeurs des sœurs (True / False)
    cles = {G4._normal(variantes.get("brute", "")), G4._normal(variantes.get("dernier:brute", ""))}
    cles = {c for c in cles if len(c) >= 2}
    total = sum(noms.values()) or 1
    for feuille, n in noms.items():
        f = G4._normal(feuille)
        if not f:
            continue
        for c in cles:
            if f == c:
                G4._ajouter(scores, feuille, 0.3 + 0.01 * n / total, "comptes")
            elif c in f:
                G4._ajouter(scores, feuille, 0.2 + 0.01 * n / total, "comptes")
            elif len(f) >= 3 and f in c:
                G4._ajouter(scores, feuille, 0.1 + 0.01 * n / total, "comptes")
    for nom, v in variantes.items():
        G4._ajouter(scores, v, 0.05 if nom in ("brute", "serpent") else 0.02, "schéma")
    for feuille, n in noms.items():
        if feuille not in scores:
            G4._ajouter(scores, feuille, 0.01 * n / total, "comptes")
    return G4._options(scores)


def temoin_trou(contexte: dict) -> list[Option]:
    """Le témoin naïf du trou : toutes les feuilles du fichier (noms, attributs, constantes), par fréquence, sans regarder la constante."""
    return [Option(v, float(n), "comptes") for v, n in sorted((contexte.get("noms_du_fichier") or {}).items(), key=lambda x: -x[1])]


def _chemin_disque(projet: str, chemin: str) -> Path:
    """Le fichier du corpus de G4 sur le disque (paquets tiers, bibliothèque standard ou `poc/`)."""
    if projet == "stdlib":
        return G4.STDLIB / chemin
    if projet == "cortex":
        return RACINE_POC.parent / chemin
    return G4.PAQUETS / chemin


def exemples_trou_de_branche(corpus: list[dict], cote: str | None = "mesure") -> tuple[list[Exemple], dict]:
    """À quoi ça sert : les exemples du tuteur de trou — les mêmes chaînes que G4 (dernière branche tenue à part, côté « mesure »).
    Exemple : `boto/cloudformation/template.py:42`, sujet `name`, branche tenue à part `'ParameterKey'` : sœurs de même forme
    `'DefaultValue'` → `default_value`, `'Description'` → `description` ; trou à la 2ᵉ feuille ; attendu `parameter_key`.
    Ce qu'elle fait : pour chaque chaîne dont la dernière branche a la forme d'au moins une sœur (comme `G4.mesure_des_feuilles`), chaque
    position où les sœurs de même forme diffèrent est un trou (un exemple). Les feuilles du fichier sont relues dans le source (toutes
    les feuilles `ast` du module, `G4.forme_et_feuilles`) moins celles de la branche tenue à part. `cote` : "mesure" (les exemples de G4),
    "compte", ou None (toutes les chaînes : le tuteur ne compte rien, aucune n'est vue avant d'être mesurée). Rend (exemples, bilan)."""
    exemples = []
    bilan: collections.Counter = collections.Counter()
    feuilles_par_fichier: dict = {}
    for r in corpus:
        if cote is not None and r["côté"] != cote:
            continue
        for ch in r["chaînes"]:
            brs = ch["branches"]
            cible = brs[-1]
            memes = [b for b in brs[:-1] if b["forme"] == cible["forme"]]
            bilan["chaînes"] += 1
            if not memes:
                continue
            bilan["chaînes à forme sœur"] += 1
            pred = G4.feuilles_par_analogie([b["feuilles"] for b in memes])
            cle = (r["projet"], r["chemin"])
            if cle not in feuilles_par_fichier:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        arbre = ast.parse(_chemin_disque(*cle).read_text(encoding="utf-8", errors="replace"))
                    feuilles_par_fichier[cle] = collections.Counter(G4.forme_et_feuilles(arbre.body)[1])
                except (OSError, SyntaxError, ValueError, RecursionError):
                    feuilles_par_fichier[cle] = None
            tout = feuilles_par_fichier[cle]
            if tout is None:
                bilan["fichier illisible"] += 1
                continue
            noms = +(tout - collections.Counter(cible["feuilles"]))
            for i, (p, v) in enumerate(zip(pred, cible["feuilles"])):
                if p != G4.TROU:
                    continue
                bilan["trous"] += 1
                soeurs = [(b["constante"], b["feuilles"][i]) for b in memes if len(b["feuilles"]) == len(cible["feuilles"])]
                lu = G4.lu_dans_la_constante(v, cible["constante"])
                bilan["trous lus dans la constante"] += lu
                exemples.append(Exemple({"constante": cible["constante"], "soeurs": soeurs, "noms_du_fichier": dict(noms),
                                         "lu_dans_la_constante": lu}, v,
                                        f"{r['projet']}:{r['chemin']}:{ch['ligne']} ({ch['sujet']}) trou {i}"))
    return exemples, dict(bilan)


def mesurer_119() -> dict:
    """Mesure le tuteur de trou (cas 19) : sur les exemples de G4 (côté « mesure »), puis sur toutes les chaînes ; témoin ; sources."""
    corpus = G4.lire_corpus()
    exs, bilan = exemples_trou_de_branche(corpus, "mesure")
    tous, bilan_tous = exemples_trou_de_branche(corpus, None)
    lus = [e for e in exs if e.contexte["lu_dans_la_constante"]]
    sans_regles = [Exemple(dict(e.contexte, soeurs=[]), e.attendu, e.provenance) for e in exs]
    sans_fichier = [Exemple(dict(e.contexte, noms_du_fichier={}), e.attendu, e.provenance) for e in exs]
    present_fichier = sum(1 for e in exs if e.attendu in e.contexte["noms_du_fichier"])
    concret = next((e for e in exs if "template.py" in e.provenance and e.attendu == "parameter_key"), exs[0] if exs else None)
    details = {
        "jeu": "G4 corpus (paquets tiers, stdlib, poc/), chaînes de branches sœurs du côté « mesure », dernière branche tenue à part ; "
               "un exemple par trou (position où les sœurs de même forme diffèrent)",
        "bilan": bilan,
        "trous dont l'attendu se lit dans la constante (G4.lu_dans_la_constante)": couverture(tuteur_trou_par_constante, lus),
        "sans les règles des sœurs (normalisations et fichier seuls)": couverture(tuteur_trou_par_constante, sans_regles),
        "sans les feuilles du fichier (règles des sœurs et variantes seules)": couverture(tuteur_trou_par_constante, sans_fichier),
        "témoin naïf (feuilles du fichier par fréquence)": couverture(temoin_trou, exs),
        "attendu présent ailleurs dans le fichier": round(present_fichier / len(exs), 4) if exs else None,
        "toutes les chaînes (côtés compte + mesure ; le tuteur ne compte rien)": {"bilan": bilan_tous,
                                                                                   "tuteur": couverture(tuteur_trou_par_constante, tous),
                                                                                   "témoin": couverture(temoin_trou, tous)},
        "cas concret": G4._cas_concret(tuteur_trou_par_constante, concret) if concret else None,
    }
    mesure = couverture(tuteur_trou_par_constante, exs)
    ecrire_mesure("code", 119, "trou d'une branche sœur lu dans sa constante (suite du cas 19)", mesure, details)
    return {"mesure": mesure, "détails": details}


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# 3. Cas 16 — les arguments et la valeur attendue d'un test
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

TACHES_C2 = RACINE_POC / "data" / "connaissance" / "c2c3"


def _valeur(noeud: ast.AST):
    """(True, valeur) si le nœud est un littéral (`ast.literal_eval`), sinon (False, None)."""
    try:
        return True, ast.literal_eval(noeud)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return False, None


def _texte(v) -> str:
    """Le texte canonique d'une valeur littérale : `repr` (« 'a' » et « "a" » donnent le même texte ; 1, 1.0 et True restent distincts)."""
    return repr(v)


def assertions_d_egalite(source: str, entree: str) -> list[dict]:
    """À quoi ça sert : les tests « appel → valeur attendue » d'une tâche, un par assertion.
    Exemple : "assert remove_Occ(\\"hello\\",\\"l\\") == \\"heo\\"" (entrée `remove_Occ`) → [{"appel": 'remove_Occ("hello","l")', "arguments":
    [(True, "'hello'"), (True, "'l'")], "attendu": "'heo'", "attendu littéral": True}] ; dans HumanEval, `candidate(…)` dans `check`.
    Ce qu'elle fait : chaque `assert X == Y` dont un côté est l'appel de l'entrée (ou de `candidate`) avec des arguments positionnels ;
    chaque argument est rendu (littéral ?, texte canonique) ; l'attendu est l'autre côté (texte canonique s'il est littéral)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(source)
    except SyntaxError:
        return []
    sortie = []
    for n in ast.walk(arbre):
        if not (isinstance(n, ast.Assert) and isinstance(n.test, ast.Compare) and len(n.test.ops) == 1 and isinstance(n.test.ops[0], ast.Eq)):
            continue
        gauche, droite = n.test.left, n.test.comparators[0]
        for appel, autre in ((gauche, droite), (droite, gauche)):
            if isinstance(appel, ast.Call) and isinstance(appel.func, ast.Name) and appel.func.id in (entree, "candidate") \
                    and not appel.keywords and not any(isinstance(a, ast.Starred) for a in appel.args):
                arguments = []
                for a in appel.args:
                    ok, v = _valeur(a)
                    arguments.append((ok, _texte(v) if ok else ast.unparse(a)))
                ok, v = _valeur(autre)
                sortie.append({"appel": f"{entree}(" + ", ".join(ast.unparse(a) for a in appel.args) + ")", "arguments": arguments,
                               "attendu": _texte(v) if ok else ast.unparse(autre), "attendu littéral": ok,
                               "type attendu": type(v).__name__ if ok else None})
                break
    return sortie


def _atomes(v, sortie: list) -> None:
    if isinstance(v, (list, tuple, set, frozenset)):
        for e in v:
            _atomes(e, sortie)
    elif isinstance(v, dict):
        for k, e in v.items():
            _atomes(k, sortie)
            _atomes(e, sortie)
    else:
        sortie.append(v)


def _type_de(texte: str) -> str:
    try:
        return type(ast.literal_eval(texte)).__name__
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return "?"


def _par_cle(args) -> dict:
    """Les arguments d'un appel par clé : une liste [(littéral ?, texte)…] → {"0": …, "1": …} ; un dict (positions et « kw:nom ») tel quel."""
    return {str(k): tuple(v) for k, v in (enumerate(args) if isinstance(args, list) else args.items())}


def tuteur_arguments_de_test(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer la valeur d'un argument du test d'une fonction (cas 16, les trous du squelette `f(⟨a⟩, ⟨b⟩)`).
    Exemple : MBPP 11, `remove_Occ(s, ch)`, tests sœurs `remove_Occ("abcda","a")`, `remove_Occ("PHP","P")` ; 2ᵉ argument du test tenu à
    part → ['a' (sœur, 0,8), 'P' (sœur, 0,8), …, 'abcda' (autre position du même type), …].
    Ce qu'elle fait : contexte = {"position": i (ou « kw:nom » pour un argument nommé), "soeurs": [[(littéral ?, texte)…] ou {clé: (littéral
    ?, texte)} par appel sœur], "defauts": {clé: texte} (valeurs par défaut de la signature), "litteraux_enonce": [texte…] (nombres et
    chaînes de l'énoncé), "repli": {type: {texte: compte}}}. Le type de la position = celui des sœurs, à défaut celui de la valeur par
    défaut.
    Sources, de la plus forte à la plus faible : (1) les littéraux des sœurs à la même position, 0,6 + 0,2 × part ; (2) la valeur par
    défaut du paramètre, 0,5 ; (3) les littéraux des sœurs aux autres positions, du même type que la position, 0,3 ; (4) les nombres et
    chaînes de l'énoncé, du même type, 0,25 ; (5) les éléments des conteneurs des sœurs à cette position, du type des éléments, 0,15 ;
    (6) le repli : les 20 littéraux les plus fréquents de ce type dans les tests d'autres tâches (côté « compte »), 0,01 × part."""
    i = str(contexte["position"])
    soeurs = [_par_cle(a) for a in contexte.get("soeurs") or []]
    scores: dict = {}
    a_la_position = [args[i][1] for args in soeurs if i in args and args[i][0]]
    defaut = (contexte.get("defauts") or {}).get(i)
    types = collections.Counter(_type_de(t) for t in a_la_position)
    type_principal = types.most_common(1)[0][0] if types else (_type_de(defaut) if defaut is not None else None)
    for t, n in collections.Counter(a_la_position).most_common():
        G4._ajouter(scores, t, 0.6 + 0.2 * n / len(a_la_position), "état")
    if defaut is not None:
        G4._ajouter(scores, defaut, 0.5, "schéma")
    for args in soeurs:
        for j, (ok, t) in args.items():
            if ok and j != i and (type_principal is None or _type_de(t) == type_principal):
                G4._ajouter(scores, t, 0.3, "état")
    for t in contexte.get("litteraux_enonce") or []:
        if type_principal is None or _type_de(t) == type_principal:
            G4._ajouter(scores, t, 0.25, "état")
    elements = []
    for t in a_la_position:
        try:
            _atomes(ast.literal_eval(t), elements) if _type_de(t) in ("list", "tuple", "set", "dict") else None
        except (ValueError, SyntaxError):
            pass
    for v in elements:
        if isinstance(v, (int, float, str, bool)) or v is None:
            G4._ajouter(scores, _texte(v), 0.15, "état")
    repli = (contexte.get("repli") or {}).get(type_principal or "?", {})
    total = sum(repli.values()) or 1
    for t, n in list(repli.items())[:20]:
        G4._ajouter(scores, t, 0.01 * n / total, "comptes")
    return G4._options(scores)


def temoin_arguments(contexte: dict) -> list[Option]:
    """Le témoin naïf des arguments : tous les littéraux de la spécification (sœurs, toutes positions, puis énoncé), dans l'ordre où ils
    apparaissent, sans regarder la position ni le type."""
    vus: list[str] = []
    for args in contexte.get("soeurs") or []:
        for ok, t in _par_cle(args).values():
            if ok and t not in vus:
                vus.append(t)
    for t in contexte.get("litteraux_enonce") or []:
        if t not in vus:
            vus.append(t)
    return [Option(t, -k, "comptes") for k, t in enumerate(vus)]


_BAC: list = [None]


def executer_appel(programme: str, appel: str, delai: float = 2.0) -> tuple[str, str]:
    """À quoi ça sert : exécuter la fonction sur des arguments, dans un processus fils borné en temps et sans réseau (`code_sachable.bac`).
    Exemple : executer_appel("def f(a, b):\\n    return a + b", "f(1, 2)") → ("valeur", "3").
    Ce qu'elle fait : un seul fils par processus (gardé entre les appels) ; rend (« valeur », repr) | (« exception », type) |
    (« non_littéral », type) | (« délai », «») | (« erreur », message) si le programme lui-même échoue."""
    from code_sachable.bac import Bac
    if _BAC[0] is None:
        _BAC[0] = Bac(delai=delai)
    r = _BAC[0].appels(programme, [appel])
    if isinstance(r, str):
        return "erreur", r
    return tuple(r[0])


def tuteur_valeur_attendue(contexte: dict) -> list[Option]:
    """À quoi ça sert : proposer la valeur attendue d'un test (`assert f(args) == ⟨attendu⟩`), en exécutant la fonction sur les arguments.
    Exemple : MBPP 11, appel `remove_Occ("hello", "l")` → [("'heo'", 1.0, exécution), puis les attendus des sœurs ("'bcd'", "'H'"), 0,05].
    Ce qu'elle fait : contexte = {"programme": préambule + code de la fonction, "appel": texte de l'appel, "attendus_soeurs": [texte…],
    "litteraux_enonce": [texte…], "executer": bool}. (1) La valeur rendue par l'exécution (`executer_appel`), 1,0, quand elle s'écrit
    comme un littéral ; (2) les attendus des tests sœurs, 0,05 × part ; (3) les littéraux de l'énoncé du type des attendus sœurs, 0,01.
    Sans exécution (`executer` faux) : (2) et (3) seuls — le témoin de ce que l'exécution apporte."""
    scores: dict = {}
    if contexte.get("executer", True):
        sorte, texte = executer_appel(contexte["programme"], contexte["appel"])
        if sorte == "valeur":
            G4._ajouter(scores, _texte(ast.literal_eval(texte)), 1.0, "exécution")
    soeurs = contexte.get("attendus_soeurs") or []
    for t, n in collections.Counter(soeurs).most_common():
        G4._ajouter(scores, t, 0.05 * n / len(soeurs), "état")
    types = {_type_de(t) for t in soeurs}
    for t in contexte.get("litteraux_enonce") or []:
        if _type_de(t) in types:
            G4._ajouter(scores, t, 0.01, "état")
    return G4._options(scores)


def _taches_c2() -> list[dict]:
    """Les tâches MBPP (full) et HumanEval de C2 (`code_sachable/taches.py`), références vertes seulement."""
    sortie = []
    for nom in ("mbpp-full", "humaneval"):
        with open(TACHES_C2 / f"taches-{nom}.jsonl", encoding="utf-8") as f:
            sortie += [t for t in map(json.loads, f) if t.get("reference_verte") and t.get("entree")]
    return sortie


def _defauts(code: str, entree: str) -> dict:
    """Les valeurs par défaut littérales des paramètres positionnels de l'entrée : {position (texte): texte canonique}."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            arbre = ast.parse(code)
    except SyntaxError:
        return {}
    f = next((n for n in arbre.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == entree), None)
    if f is None:
        return {}
    pos = f.args.posonlyargs + f.args.args
    sortie = {}
    for k, d in enumerate(f.args.defaults):
        ok, v = _valeur(d)
        if ok:
            sortie[str(len(pos) - len(f.args.defaults) + k)] = _texte(v)
    return sortie


def exemples_test_de_fonction(executer: bool = True) -> tuple[list[tuple[str, Exemple]], list[tuple[str, Exemple]], dict]:
    """À quoi ça sert : les exemples du cas 16 « arguments et valeur attendue », depuis MBPP (full) et HumanEval.
    Exemple : MBPP 11 a trois tests ; chacun est tenu à part tour à tour, les deux autres sont ses sœurs ; un exemple par argument
    littéral (attendu : son texte) et un exemple « valeur attendue » par test dont l'attendu est un littéral.
    Ce qu'elle fait : les tests sœurs d'HumanEval comprennent les exemples de la docstring (`>>> f(3.5)` → `0.5`, partie de l'énoncé). Le
    repli des arguments (littéraux les plus fréquents par type) est compté sur les tests des tâches MBPP des côtés train, validation et
    prompt ; les exemples viennent de MBPP test et d'HumanEval (rien de ce qui est compté n'est mesuré). Rend (exemples d'arguments
    [(jeu, Exemple)], exemples de valeur attendue [(jeu, Exemple)], bilan)."""
    taches = _taches_c2()
    repli: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for t in taches:
        if t["jeu"] == "mbpp-full" and t["cote"] != "test":
            for s in t["tests"]:
                for a in assertions_d_egalite(s, t["entree"]):
                    for ok, x in a["arguments"]:
                        if ok:
                            repli[_type_de(x)][x] += 1
    repli_trie = {ty: dict(c.most_common(20)) for ty, c in repli.items()}
    args_ex, att_ex = [], []
    bilan: collections.Counter = collections.Counter()
    for t in taches:
        if t["jeu"] == "mbpp-full" and t["cote"] != "test":
            continue
        asserts = [a for s in t["tests"] for a in assertions_d_egalite(s, t["entree"])]
        docstring = [a for s in t.get("exemples_docstring") or [] for a in assertions_d_egalite(s, t["entree"])]
        enonce = litteraux_de_l_enonce(t.get("enonce") or "")
        programme = (t.get("setup") or "") + "\n" + t["code"]
        defauts = _defauts(t["code"], t["entree"])
        bilan["tâches"] += 1
        for k, a in enumerate(asserts):
            soeurs = [b for j, b in enumerate(asserts) if j != k] + docstring
            if not soeurs:
                continue
            bilan["tests tenus à part"] += 1
            for i, (ok, x) in enumerate(a["arguments"]):
                bilan["arguments"] += 1
                if not ok:
                    bilan["arguments non littéraux"] += 1
                    continue
                args_ex.append((t["jeu"], Exemple({"position": i, "soeurs": [b["arguments"] for b in soeurs], "defauts": defauts,
                                                    "litteraux_enonce": enonce, "repli": repli_trie}, x,
                                                   f"{t['id']} test {k} argument {i}")))
            if not a["attendu littéral"] or not all(ok for ok, _ in a["arguments"]):
                bilan["attendus non littéraux ou appel non littéral"] += 1
                continue
            att_ex.append((t["jeu"], Exemple({"programme": programme, "appel": a["appel"], "executer": executer,
                                               "attendus_soeurs": [b["attendu"] for b in soeurs if b["attendu littéral"]],
                                               "litteraux_enonce": enonce}, a["attendu"], f"{t['id']} test {k}")))
    return args_ex, att_ex, dict(bilan)


def litteraux_de_l_enonce(enonce: str) -> list[str]:
    """À quoi ça sert : les nombres et les chaînes entre guillemets de l'énoncé seul (pas des tests : le champ `litteraux` des tâches de C2
    contient aussi ceux des tests, donc ceux du test tenu à part).
    Exemple : « Write a function to find the n-th power of 2.5 using 'pow'. » → ["2.5", "'pow'"].
    Ce qu'elle fait : mêmes expressions que `code_sachable.taches.litteraux_et_types` pour l'énoncé ; textes canoniques, sans doublon."""
    sortie: list[str] = []
    for m in re.finditer(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])", enonce):
        t = m.group(0)
        v = _texte(float(t) if "." in t else int(t))
        if v not in sortie:
            sortie.append(v)
    for m in re.finditer(r"'([^'\n]{1,40})'|\"([^\"\n]{1,40})\"", enonce):
        v = _texte(m.group(1) if m.group(1) is not None else m.group(2))
        if v not in sortie:
            sortie.append(v)
    return sortie


def arguments_d_un_appel(appel: ast.Call) -> dict:
    """Les arguments d'un appel par clé : positions « 0 », « 1 »… et « kw:nom » ; chacun (littéral ?, texte canonique ou source).
    Exemple : `relire(chemin, strict=True)` → {"0": (False, "chemin"), "kw:strict": (True, "True")}."""
    sortie = {}
    for i, a in enumerate(appel.args):
        if isinstance(a, ast.Starred):
            break
        ok, v = _valeur(a)
        sortie[str(i)] = (ok, _texte(v) if ok else ast.unparse(a))
    for k in appel.keywords:
        if k.arg:
            ok, v = _valeur(k.value)
            sortie["kw:" + k.arg] = (ok, _texte(v) if ok else ast.unparse(k.value))
    return sortie


def defauts_d_une_definition(definition: ast.FunctionDef, methode: bool) -> dict:
    """Les valeurs par défaut littérales d'une signature, par clé d'appel : position (sans `self` / `cls` pour un appel de méthode) et
    « kw:nom ». Exemple : `def lire(self, chemin, strict=False)` appelée `x.lire(…)` → {"1": "False", "kw:strict": "False"}."""
    pos = definition.args.posonlyargs + definition.args.args
    decale = 1 if methode and pos and pos[0].arg in ("self", "cls") else 0
    sortie = {}
    for k, d in enumerate(definition.args.defaults):
        ok, v = _valeur(d)
        if ok:
            j = len(pos) - len(definition.args.defaults) + k
            sortie[str(j - decale)] = _texte(v)
            sortie["kw:" + pos[j].arg] = _texte(v)
    for a, d in zip(definition.args.kwonlyargs, definition.args.kw_defaults):
        if d is not None:
            ok, v = _valeur(d)
            if ok:
                sortie["kw:" + a.arg] = _texte(v)
    return sortie


def exemples_arguments_corpus(corpus: list[dict]) -> tuple[list[Exemple], dict]:
    """À quoi ça sert : les arguments du cas 16 sur les vrais fichiers de test du corpus de G4 (paquets tiers et `poc/tests/`), côté « mesure ».
    Exemple : `poc/tests/test_audit_banc.py`, un test de `tirer` qui appelle `tirer(lignes, 3, graine=7)` : un exemple par argument
    littéral (« 1 » → 3, « kw:graine » → 7) ; sœurs = les appels de `tirer` dans les AUTRES tests du fichier ; défauts = la signature de
    `tirer` lue dans les fichiers non-test du projet qui la définissent.
    Ce qu'elle fait : la fonction testée = `G4.fonction_testee` ; le premier appel de cette fonction dans le test est l'appel tenu à part ;
    le repli (littéraux les plus fréquents par type) est compté sur les appels des fichiers de test côté « compte ». Rend (exemples, bilan)."""
    definies: dict[str, set] = collections.defaultdict(set)
    ou: dict[tuple, list] = collections.defaultdict(list)
    for r in corpus:
        definies[r["projet"]].update(r["définies"])
        for nom in r["définies"]:
            ou[(r["projet"], nom)].append(r["chemin"])
    arbres: dict = {}

    def defauts(projet: str, nom: str, methode: bool) -> dict:
        sortie: dict = {}
        for chemin in ou.get((projet, nom), [])[:5]:
            cle = (projet, chemin)
            if cle not in arbres:
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        arbres[cle] = ast.parse(_chemin_disque(projet, chemin).read_text(encoding="utf-8", errors="replace"))
                except (OSError, SyntaxError, ValueError, RecursionError):
                    arbres[cle] = None
            if arbres[cle] is None:
                continue
            for n in ast.walk(arbres[cle]):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom:
                    for k, v in defauts_d_une_definition(n, methode).items():
                        sortie.setdefault(k, v)
        return sortie

    def appels(fn, f):
        return [n for n in ast.walk(fn) if isinstance(n, ast.Call) and G4._nom_appele(n) == f]

    repli: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    par_fichier = []
    for r in corpus:
        if not r["tests_source"]:
            continue
        lus = []
        for t in r["tests_source"]:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    fn = ast.parse(t["source"]).body[0]
            except (SyntaxError, IndexError, RecursionError):
                continue
            f = G4.fonction_testee(fn, definies[r["projet"]])
            if f is None:
                continue
            lus.append((t["nom"], f, appels(fn, f)))
        if r["côté"] == "compte":
            for _, _, cs in lus:
                for c in cs:
                    for ok, x in arguments_d_un_appel(c).values():
                        if ok:
                            repli[_type_de(x)][x] += 1
        else:
            par_fichier.append((r, lus))
    repli_trie = {ty: dict(c.most_common(20)) for ty, c in repli.items()}
    exemples = []
    bilan: collections.Counter = collections.Counter()
    for r, lus in par_fichier:
        for k, (nom, f, cs) in enumerate(lus):
            if not cs:
                continue
            bilan["tests"] += 1
            tenu = cs[0]
            soeurs = [arguments_d_un_appel(c) for j, (_, g, ds) in enumerate(lus) if j != k and g == f for c in ds]
            bilan["tests avec au moins un appel sœur"] += bool(soeurs)
            dfs = defauts(r["projet"], f, isinstance(tenu.func, ast.Attribute))
            for cle, (ok, x) in arguments_d_un_appel(tenu).items():
                bilan["arguments"] += 1
                if not ok:
                    bilan["arguments non littéraux"] += 1
                    continue
                exemples.append(Exemple({"position": cle, "soeurs": soeurs, "defauts": dfs, "litteraux_enonce": [], "repli": repli_trie},
                                        x, f"{r['projet']}:{r['chemin']}::{nom} {f} argument {cle}"))
    return exemples, dict(bilan)


def _mesure_arguments_corpus() -> dict:
    """La mesure des arguments sur le corpus de G4 : tuteur, sœurs seules, défauts seuls, témoin ; Cortex seul ; un cas concret."""
    exs, bilan = exemples_arguments_corpus(G4.lire_corpus())
    cortex = [e for e in exs if e.provenance.startswith("cortex:")]
    avec_soeurs = [e for e in exs if e.contexte["soeurs"]]
    def bien_range(e):
        return e.attendu in [o.valeur for o in tuteur_arguments_de_test(e.contexte)[:3]]
    concret = next((e for e in cortex if bien_range(e)), None) or next((e for e in exs if e.contexte["defauts"] and bien_range(e)), exs[0])
    return {"bilan": bilan, "tuteur": couverture(tuteur_arguments_de_test, exs),
            "tuteur, Cortex seul": couverture(tuteur_arguments_de_test, cortex),
            "tuteur, tests qui ont un appel sœur": couverture(tuteur_arguments_de_test, avec_soeurs),
            "sœurs seules": couverture(tuteur_arguments_de_test, [Exemple(dict(e.contexte, defauts={}, repli={}), e.attendu) for e in exs]),
            "défauts de la signature seuls": couverture(tuteur_arguments_de_test,
                                                        [Exemple(dict(e.contexte, soeurs=[], repli={}), e.attendu) for e in exs]),
            "attendu = la valeur par défaut": round(sum(e.contexte["defauts"].get(str(e.contexte["position"])) == e.attendu
                                                        for e in exs) / max(1, len(exs)), 4),
            "témoin naïf (littéraux des appels sœurs, dans l'ordre)": couverture(temoin_arguments, exs),
            "cas concret": G4._cas_concret(tuteur_arguments_de_test, concret)}


def egal_par_valeur(a: str, b: str) -> bool:
    """Deux textes de littéraux égaux au sens de `==` (« 240.0 » et « 240 » : le test `assert f(…) == 240.0` passe aussi) ; sinon les
    textes comparés tels quels."""
    try:
        return a == b or ast.literal_eval(a) == ast.literal_eval(b)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return a == b


def mesurer_116() -> dict:
    """Mesure le cas 16 (arguments et valeur attendue) sur MBPP test et HumanEval ; témoins ; sans exécution."""
    args_ex, att_ex, bilan = exemples_test_de_fonction()
    tous_args = [e for _, e in args_ex]
    tous_att = [e for _, e in att_ex]
    sans_exec = [Exemple(dict(e.contexte, executer=False), e.attendu, e.provenance) for e in tous_att]
    par_jeu = {}
    for jeu in sorted({j for j, _ in args_ex}):
        par_jeu[jeu] = {"arguments": couverture(tuteur_arguments_de_test, [e for j, e in args_ex if j == jeu]),
                        "valeur attendue": couverture(tuteur_valeur_attendue, [e for j, e in att_ex if j == jeu], egal=egal_par_valeur)}
    # un appel entier juste : tous ses arguments dans les 1 / 5 premières options
    par_test: dict = collections.defaultdict(list)
    for e in tous_args:
        opts = [o.valeur for o in tuteur_arguments_de_test(e.contexte)]
        rang = opts.index(e.attendu) + 1 if e.attendu in opts else None
        par_test[e.provenance.rsplit(" argument", 1)[0]].append(rang)
    appels_justes = {str(k): round(sum(all(r is not None and r <= k for r in rs) for rs in par_test.values()) / max(1, len(par_test)), 4)
                     for k in (1, 5, 20)}
    concret_arg = next((e for e in tous_args if e.provenance.startswith("mbpp/") and e.attendu in [o.valeur for o in tuteur_arguments_de_test(e.contexte)[:3]]), tous_args[0])
    echec_arg = next((e for e in tous_args if e.provenance.startswith("mbpp/11 ")), tous_args[0])
    concret_att = next((e for e in tous_att if e.provenance.startswith("mbpp/11 ")), tous_att[0])
    details = {
        "jeu": "MBPP full côté test (500 tâches) + HumanEval (164) ; chaque test « assert f(args) == attendu » tenu à part tour à tour, "
               "les autres tests de la tâche (et, pour HumanEval, les exemples de la docstring) sont ses sœurs ; repli compté sur MBPP "
               "train + validation + prompt",
        "bilan": bilan,
        "arguments : témoin naïf (tous les littéraux de la spécification, dans l'ordre)": couverture(temoin_arguments, tous_args),
        "arguments : appel entier juste (tous ses arguments littéraux dans les k premières)": appels_justes,
        "arguments : sœurs seules (sans défauts, énoncé ni repli)": couverture(tuteur_arguments_de_test, [Exemple(
            dict(e.contexte, defauts={}, litteraux_enonce=[], repli={}), e.attendu) for e in tous_args]),
        "valeur attendue (égale par `==` : le test écrit passe)": couverture(tuteur_valeur_attendue, tous_att, egal=egal_par_valeur),
        "valeur attendue (texte identique, sans `==` entre types : 240.0 ≠ 240)": couverture(tuteur_valeur_attendue, tous_att),
        "valeur attendue sans exécution (attendus des sœurs et énoncé)": couverture(tuteur_valeur_attendue, sans_exec, egal=egal_par_valeur),
        "par jeu": par_jeu,
        "arguments sur les fichiers de test du corpus de G4 (côté mesure)": _mesure_arguments_corpus(),
        "cas concret (argument)": G4._cas_concret(tuteur_arguments_de_test, concret_arg),
        "cas concret d'échec (argument)": G4._cas_concret(tuteur_arguments_de_test, echec_arg),
        "cas concret (valeur attendue)": G4._cas_concret(tuteur_valeur_attendue, concret_att),
    }
    mesure = couverture(tuteur_arguments_de_test, tous_args)
    ecrire_mesure("code", 116, "arguments et valeur attendue d'un test (suite du cas 16)", mesure, details)
    return {"mesure": mesure, "détails": details}


# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Lancement
# ═══════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def main(argv: list[str]) -> None:
    import argparse

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("commande", choices=["candidats", "tuer", "retours", "mesurer"])
    p.add_argument("cas", nargs="*", type=int)
    p.add_argument("--processus", type=int, default=2)
    p.add_argument("--borne", type=int, default=600)
    a = p.parse_args(argv)
    if a.commande == "candidats":
        print(json.dumps(ecrire_candidats(), ensure_ascii=False, indent=1))
    elif a.commande == "tuer":
        print(json.dumps(tuer_les_candidats(a.processus, a.borne), ensure_ascii=False, indent=1))
    elif a.commande == "retours":
        print(json.dumps(tracer_les_retours(a.processus), ensure_ascii=False, indent=1))
    else:
        for cas in a.cas or [115, 116, 119]:
            r = MESURES[cas]()
            print(cas, json.dumps(r.get("mesure", r), ensure_ascii=False)[:2000], flush=True)


MESURES: dict = {115: mesurer_115, 116: mesurer_116, 119: mesurer_119}

if __name__ == "__main__":
    main(sys.argv[1:])
