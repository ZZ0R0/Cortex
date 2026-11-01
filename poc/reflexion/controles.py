"""Les vérifications de `lancer_tests` (PLAN-REFLEXION §10.5) : le contrôle du but de la tâche courante, la compilation des fichiers touchés,
et pytest à la racine ; chacune lit le texte que takalaya rend à travers la version du code — jamais l'état interne de l'environnement.

À quoi ça sert : une tâche fabriquée a un test qui lui est propre, déterministe, comme un test unitaire écrit pour elle ; un échec dit où :
« 1 appel sans strict=False : #140609 l. 623 ». Exemples, sur `ajouter strict à est_date` :
- `mettre_à_jour_appel #140609` : le fichier `identite.py` rendu par la version est relu par `ast` ; l'appel visé est le k-ième appel nommé
  `est_date` du fichier (k calculé à la création de la tâche sur le texte d'origine : la modification n'ajoute ni ne retire d'appel nommé
  ainsi, l'ordre reste) ; il doit avoir le mot-clé `strict` de valeur `False`, une seule fois ;
- `ajouter_paramètre` : la même chose pour chaque site, plus `def est_date(…, *, strict)` (mot-clé seul, sans défaut) ;
- `renommer_dans #portée` : le fichier rendu est relu par `tokenize` ; il doit avoir autant d'identifiants que l'original ; chaque
  occurrence du symbole dans la portée (son rang parmi les identifiants, calculé à la création) doit s'écrire avec le nouveau nom ; à la
  racine, tous les autres identifiants doivent être inchangés ;
- `appliquer_commit` : le fichier rendu doit être le texte d'après du commit, octet pour octet ; le détail ne dit que « réussi » ou
  « échoué » (depuis le 1ᵉʳ novembre : il disait l'octet du premier écart, une fuite de la cible).
La compilation : `compile()` de chaque fichier touché. pytest : les fichiers de test visés, lancés dans une copie de l'instantané où chaque
fichier touché est écrit tel que la version le rend ; un résultat est gardé par empreinte des textes (le même texte, le même verdict).
"""

from __future__ import annotations

import ast
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import tokenize
import xml.etree.ElementTree as ET
from pathlib import Path

from code_python.analyseur import RACINE_POC
from code_python.executeurs import VERDICTS, empreinte
from reflexion.monde import DOSSIER


# ═══════════════════════════════ les lectures du texte ═══════════════════════════════

def appels_nommes(arbre: ast.AST, noms: set[str]) -> list[ast.Call]:
    """Les appels dont la fonction s'appelle d'un de ces noms (`f(…)` ou `x.f(…)`), dans l'ordre du texte."""
    sortie = []
    for n in ast.walk(arbre):
        if isinstance(n, ast.Call):
            f = n.func
            nom = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
            if nom in noms:
                sortie.append(n)
    return sorted(sortie, key=lambda c: (c.lineno, c.col_offset))


def nom_appele(appel: ast.Call) -> str | None:
    f = appel.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None


def position(texte: str, octet: int) -> tuple[int, int]:
    """(ligne à partir de 1, colonne en octets UTF-8) d'un octet du texte : la position que `ast` donne."""
    octets = texte.encode("utf-8")
    ligne = octets.count(b"\n", 0, octet) + 1
    debut = octets.rfind(b"\n", 0, octet) + 1
    return ligne, octet - debut


def ordinal_d_appel(texte: str, octet: int, noms: set[str]) -> int | None:
    """Le rang (à partir de 0) de l'appel qui commence à cet octet parmi les appels nommés ainsi du texte ; rien si aucun n'y commence."""
    ligne, colonne = position(texte, octet)
    for k, appel in enumerate(appels_nommes(ast.parse(texte), noms)):
        if (appel.lineno, appel.col_offset) == (ligne, colonne):
            return k
    return None


def identifiants(texte: str) -> list[tuple[int, str]]:
    """Les identifiants (jetons NAME de `tokenize`) d'un texte : (octet de début, texte), dans l'ordre."""
    lignes = texte.splitlines(keepends=True)
    debuts, total = [], 0
    for ligne in lignes:
        debuts.append(total)
        total += len(ligne.encode("utf-8"))
    sortie = []
    for jeton in tokenize.generate_tokens(io.StringIO(texte).readline):
        if jeton.type == tokenize.NAME:
            ligne, colonne = jeton.start
            octet = debuts[ligne - 1] + len(lignes[ligne - 1][:colonne].encode("utf-8"))
            sortie.append((octet, jeton.string))
    return sortie


def rendu(env, chemin: str) -> str:
    return env.m.render_source(env.monde.fichiers[chemin], env.v_code)


def verification(sorte: str, ok: bool, detail: str, debut: float, **plus) -> dict:
    return {"sorte": sorte, "ok": ok, "détail": detail, "µs": round((time.perf_counter() - debut) * 1e6), **plus}


# ═══════════════════════════════ les contrôles par sorte de but ═══════════════════════════════

def controle_sites(env, sites: list[int], cle: str, accepter) -> tuple[bool, str]:
    """Pour chaque site (un appel de la base), l'appel de même rang dans le fichier rendu doit passer `accepter(appel)` ; rend (ok, détail
    des sites qui échouent, leurs repères)."""
    info = env.tache["contrôle"]
    noms = set(info["noms_d_appel"])
    par_fichier: dict[str, list] = {}
    fautifs = []
    for site in sites:
        chemin, rang = info[cle][str(site)]
        if chemin not in par_fichier:
            try:
                arbre = ast.parse(rendu(env, chemin))
            except SyntaxError as erreur:
                return False, f"{chemin} ne s'analyse plus : {erreur.msg} l. {erreur.lineno}"
            appels = appels_nommes(arbre, noms)
            enveloppe = info.get("nouveau") if info.get("ancien") else None
            if enveloppe:                                   # l'appel que l'enveloppe fait à l'ancienne fonction n'est pas un site
                dedans = [(d.lineno, d.end_lineno) for d in arbre.body if isinstance(d, ast.FunctionDef) and d.name == enveloppe]
                appels = [a for a in appels if not any(x <= a.lineno <= y for x, y in dedans)]
            par_fichier[chemin] = appels
        appels = par_fichier[chemin]
        if len(appels) != info["appels_par_fichier"][chemin]:
            return False, f"{chemin} : {len(appels)} appels nommés {'/'.join(sorted(noms))} au lieu de {info['appels_par_fichier'][chemin]}"
        if not accepter(appels[rang]):
            fautifs.append(f"#{site} l. {appels[rang].lineno}")
    if fautifs:
        return False, f"{len(fautifs)} sur {len(sites)} : " + ", ".join(fautifs[:6]) + (" …" if len(fautifs) > 6 else "")
    return True, f"{len(sites)} appels justes"


def passe_le_mot_cle(nom: str, valeur: str):
    def accepter(appel: ast.Call) -> bool:
        mots = [k for k in appel.keywords if k.arg == nom]
        return len(mots) == 1 and ast.unparse(mots[0].value) == valeur
    return accepter


def appelle(nom: str):
    return lambda appel: nom_appele(appel) == nom


def controle_definition(env) -> tuple[bool, str]:
    """`def f(…, *, nom)` : la fonction visée a le paramètre mot-clé seul sans défaut (lue dans le fichier rendu, la k-ième définition de
    ce nom)."""
    info = env.tache["contrôle"]
    try:
        arbre = ast.parse(rendu(env, info["fichier_def"]))
    except SyntaxError as erreur:
        return False, f"{info['fichier_def']} ne s'analyse plus : {erreur.msg} l. {erreur.lineno}"
    defs = sorted([n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == info["fonction"]],
                  key=lambda n: (n.lineno, n.col_offset))
    d = defs[info["rang_def"]] if len(defs) > info["rang_def"] else None
    if d is None:
        return False, f"def {info['fonction']} introuvable"
    nom = info["nom"]
    for a, defaut in zip(d.args.kwonlyargs, d.args.kw_defaults):
        if a.arg == nom:
            return (defaut is None), ("ok" if defaut is None else f"« {nom} » a un défaut")
    return False, f"def {info['fonction']} l. {d.lineno} n'a pas le paramètre mot-clé seul « {nom} »"


def controle_renommage(env, portee: int | None) -> tuple[bool, str]:
    """Les identifiants du fichier rendu comparés à ceux de l'original (voir l'en-tête)."""
    info = env.tache["contrôle"]
    try:
        apres = identifiants(rendu(env, info["fichier"]))
    except (tokenize.TokenError, SyntaxError) as erreur:
        return False, f"le fichier ne se découpe plus : {erreur}"
    avant = info["identifiants"]
    if len(apres) != len(avant):
        return False, f"{len(apres)} identifiants au lieu de {len(avant)}"
    cibles = {int(k): v for k, v in info["rangs"].items()}          # occurrence → rang de son identifiant
    portees = {int(k): v for k, v in info["portées"].items()}
    fautes = []
    for occurrence, rang in cibles.items():
        if portee is not None and portees[occurrence] != portee:
            continue
        if apres[rang][1] != info["nouveau"]:
            fautes.append(f"#{occurrence} « {apres[rang][1]} »")
    if portee is None:
        rangs = set(cibles.values())
        changes = [k for k, (a, b) in enumerate(zip(avant, apres)) if k not in rangs and a != b[1]]
        if changes:
            fautes.append(f"{len(changes)} autres identifiants changés (le premier : « {avant[changes[0]]} » → « {apres[changes[0]][1]} »)")
    if fautes:
        return False, f"{len(fautes)} fautes : " + ", ".join(fautes[:5])
    n = sum(1 for o in cibles if portee is None or portees[o] == portee)
    return True, f"{n} occurrences écrites « {info['nouveau']} »"


def controle_enveloppe(env) -> tuple[bool, str]:
    info = env.tache["contrôle"]
    try:
        arbre = ast.parse(rendu(env, info["fichier_def"]))
    except SyntaxError as erreur:
        return False, f"{info['fichier_def']} ne s'analyse plus : {erreur.msg} l. {erreur.lineno}"
    attendu = ast.dump(ast.parse(f"def {info['nouveau']}(*args, **kwargs):\n    return {info['ancien']}(*args, **kwargs)\n").body[0])
    trouves = [n for n in arbre.body if isinstance(n, ast.FunctionDef) and n.name == info["nouveau"]]
    if not trouves:
        return False, f"pas de def {info['nouveau']} au niveau du module"
    return (ast.dump(trouves[0]) == attendu), ("ok" if ast.dump(trouves[0]) == attendu else ast.unparse(trouves[0])[:120])


def controle_import(env, chemin: str) -> tuple[bool, str]:
    info = env.tache["contrôle"]
    if not info["imports"].get(chemin):
        return True, "pas d'import à écrire"
    arbre = ast.parse(rendu(env, chemin))
    for n in arbre.body:
        if isinstance(n, ast.ImportFrom) and any(a.name == info["nouveau"] and a.asname is None for a in n.names):
            return True, f"« {info['nouveau']} » importé"
    return False, f"« {info['nouveau']} » n'est pas importé dans {chemin}"


def controle(env, cadre) -> tuple[bool, str]:
    """Le contrôle du but d'un cadre (voir l'en-tête)."""
    info = env.tache["contrôle"]
    a = cadre.args
    sorte = cadre.sorte
    if sorte == "ajouter_paramètre":
        ok, detail = controle_definition(env)
        if not ok:
            return ok, detail
        return controle_sites(env, [int(s) for s in info["sites"]], "sites", passe_le_mot_cle(info["nom"], info["valeur"]))
    if sorte == "mettre_à_jour_appel":
        if str(cadre.cible) not in info["sites"]:
            return False, f"#{cadre.cible} n'est pas un appel de la tâche"
        return controle_sites(env, [cadre.cible], "sites", passe_le_mot_cle(a.get("nom", ""), a.get("valeur", "")))
    if sorte == "renommer_symbole":
        return controle_renommage(env, None)
    if sorte == "renommer_dans":
        return controle_renommage(env, cadre.cible)
    if sorte == "créer_enveloppe":
        return controle_enveloppe(env)
    if sorte == "remplacer_appel":
        if str(cadre.cible) not in info["sites"]:
            return False, f"#{cadre.cible} n'est pas un appel de la tâche"
        return controle_sites(env, [cadre.cible], "sites", appelle(a.get("nouveau", "")))
    if sorte == "remplacer_dans_fichier":
        chemin = env.monde.chemin_du_fichier(cadre.cible)
        sites = [int(s) for s, (c, _) in info["sites"].items() if c == chemin]
        ok, detail = controle_sites(env, sites, "sites", appelle(info["nouveau"]))
        if not ok:
            return ok, detail
        ok2, detail2 = controle_import(env, chemin)
        return ok2, f"{detail} ; {detail2}"
    if sorte == "remplacer_appels":
        ok, detail = controle_enveloppe(env)
        if not ok:
            return ok, "enveloppe : " + detail
        ok, detail = controle_sites(env, [int(s) for s in info["sites"]], "sites", appelle(info["nouveau"]))
        if not ok:
            return ok, detail
        manquants = [c for c, besoin in info["imports"].items() if besoin and not controle_import(env, c)[0]]
        return (not manquants), (detail if not manquants else f"import manquant dans {', '.join(manquants)}")
    if sorte == "appliquer_commit":
        return controle_commit(env)
    if sorte == "modifier_portée":
        return True, "pas de contrôle propre : le commit est vérifié à la racine"
    if sorte in ("corriger_test", "examiner_fonction", "essayer_correction", "réparer"):
        return controle_tests_casses(env)
    if sorte == "retirer_si_mort":
        return controle_nom_retire(env)
    if sorte == "vérifier_lecteur":
        return True, "pas de contrôle propre : la décision se lit à la racine"
    if sorte == "corriger_ordre":
        return controle_ordre(env, [int(x) for x in info["sites"]])
    if sorte == "vérifier_appel":
        if str(cadre.cible) not in info["sites"]:
            return False, f"#{cadre.cible} n'est pas un appel de la tâche"
        return controle_ordre(env, [cadre.cible])
    return False, f"sorte de but sans contrôle : {sorte}"


def controle_commit(env) -> tuple[bool, str]:
    """Le contrôle d'un commit : le fichier rendu est-il le texte d'après, octet pour octet ? Neutre depuis le 1ᵉʳ novembre 2026 : réussi
    ou échoué, rien de plus — le détail disait « le rendu diffère du texte d'après à l'octet 2769 », l'endroit de la cible."""
    info = env.tache["contrôle"]
    if rendu(env, info["chemin"]) == info["après"]:
        return True, "réussi : le rendu est le texte d'après du commit"
    return False, "échoué : le rendu n'est pas le texte d'après du commit"


def controle_tests_casses(env) -> tuple[bool, str]:
    """Une tâche « un test échoue » (et ses sous-tâches) : les tests que la faute casse passent (lancés seuls, par leur identifiant pytest :
    une seconde au lieu du fichier entier), puis aucun test des fichiers visés n'est cassé (le fichier entier, seulement si le premier
    passe)."""
    info = env.tache["contrôle"]
    r = env.lanceur_de_tests(env, info["identifiants"])
    encore = [n for n in info["cassés"] if r["tests"].get(n) != "réussi"]
    if encore:
        return False, f"{len(encore)} sur {len(info['cassés'])} échouent encore ({encore[0]})"
    r2 = env.lanceur_de_tests(env)
    if not r2["ok"]:
        return False, f"les tests qui échouaient passent, mais {r2['détail']}"
    return True, f"les {len(info['cassés'])} tests qui échouaient passent ; aucun autre cassé"


def controle_nom_retire(env) -> tuple[bool, str]:
    """« Retirer un nom s'il est mort » : gardé (sa définition est encore là) → ok ; retiré → aucun identifiant de ce nom ne doit rester
    dans `poc/` (les fichiers touchés relus dans le texte rendu, les autres dans le texte d'origine). La justesse de la décision (était-il
    mort ?) n'est pas lue ici : elle se mesure à part, sur la vérité de la tâche."""
    info = env.tache["contrôle"]
    nom = info["nom"]
    try:
        arbre = ast.parse(rendu(env, info["fichier"]))
    except SyntaxError as erreur:
        return False, f"{info['fichier']} ne s'analyse plus : {erreur.msg} l. {erreur.lineno}"
    if definit(arbre, nom):
        return True, f"« {nom} » gardé"
    touches = {env.monde.chemin_du_fichier(f): f for f in env.fichiers_touches()}
    restes = []
    for chemin, lignes in sorted(info["occurrences"].items()):
        if chemin in touches:
            texte = rendu(env, chemin)
            lignes = [texte.encode("utf-8").count(b"\n", 0, o) + 1 for o, n in identifiants(texte) if n == nom]
        if lignes:
            restes.append(f"{chemin} l. {lignes[0]}" + (f" (+{len(lignes) - 1})" if len(lignes) > 1 else ""))
    if restes:
        return False, f"« {nom} » retiré mais encore écrit : " + ", ".join(restes[:3])
    return True, f"« {nom} » retiré ; plus aucun « {nom} » dans poc/"


def definit(arbre: ast.Module, nom: str) -> bool:
    """Le module définit-il ce nom à son niveau (`def`, `class`, une affectation) ?"""
    for n in arbre.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.name == nom:
            return True
        cibles = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, (ast.AnnAssign, ast.AugAssign)) else []
        if any(isinstance(c, ast.Name) and c.id == nom for c in cibles):
            return True
    return False


def controle_ordre(env, sites: list[int]) -> tuple[bool, str]:
    """« Deux appelants passent deux arguments dans le mauvais ordre » : à chaque site, l'appel de même rang dans le fichier rendu a, aux
    deux places, les textes que le code juste y avait (`attendus`, lus à la création sur le texte d'origine)."""
    info = env.tache["contrôle"]
    noms = set(info["noms_d_appel"])
    par_fichier, fautifs = {}, []
    for site in sites:
        chemin, rang = info["sites"][str(site)]
        if chemin not in par_fichier:
            try:
                par_fichier[chemin] = appels_nommes(ast.parse(rendu(env, chemin)), noms)
            except SyntaxError as erreur:
                return False, f"{chemin} ne s'analyse plus : {erreur.msg} l. {erreur.lineno}"
        appels = par_fichier[chemin]
        if len(appels) != info["appels_par_fichier"][chemin]:
            return False, f"{chemin} : {len(appels)} appels nommés {'/'.join(sorted(noms))} au lieu de {info['appels_par_fichier'][chemin]}"
        i, j = info["positions"][str(site)]
        a = appels[rang]
        textes = [ast.unparse(a.args[k]) if k < len(a.args) else None for k in (i, j)]
        if textes != info["attendus"][str(site)]:
            fautifs.append(f"#{site} l. {a.lineno}")
    if fautifs:
        return False, f"{len(fautifs)} sur {len(sites)} dans le mauvais ordre : " + ", ".join(fautifs[:6])
    return True, f"{len(sites)} appels dans l'ordre de la définition"


def compiler(env) -> tuple[bool, str, int]:
    """`compile()` de chaque fichier touché par la version, tel qu'elle le rend."""
    fichiers = env.fichiers_touches()
    for f in fichiers:
        chemin = env.monde.chemin_du_fichier(f)
        try:
            compile(env.m.render_source(f, env.v_code), chemin, "exec")
        except SyntaxError as erreur:
            return False, f"{chemin} l. {erreur.lineno} : {erreur.msg}", len(fichiers)
    return True, f"{len(fichiers)} fichiers", len(fichiers)


def verifier(env, cadre, racine: bool) -> list[dict]:
    """Les vérifications d'un `lancer_tests` : contrôle, compilation, et pytest à la racine si la tâche a un lanceur de tests."""
    sortie = []
    debut = time.perf_counter()
    ok, detail = controle(env, cadre)
    sortie.append(verification("contrôle", ok, detail, debut, exécuteur=f"contrôle:{cadre.sorte}"))
    debut = time.perf_counter()
    ok, detail, _ = compiler(env)
    sortie.append(verification("compilation", ok, detail, debut, exécuteur="compile"))
    if racine and env.lanceur_de_tests is not None:
        debut = time.perf_counter()
        r = env.lanceur_de_tests(env)
        detail, trace = r["détail"], []
        if env.tache["but"]["sorte"] == "corriger_test" and r.get("cassés"):
            # lire l'échec : les fonctions que la trace du premier test cassé nomme, écrites comme faits à faire de la racine
            trace = trace_de_l_echec(env, r["messages"].get(r["cassés"][0], ""))
            if trace:
                detail += " ; trace : " + " ← ".join(f"#{f} {env.nom_de(f)}" for f in trace[:4])
        sortie.append(verification("pytest", r["ok"], detail, debut, exécuteur="pytest", empreinte=r["empreinte"], tests=r["tests"],
                                   pytest_secondes=r.get("secondes", 0.0), en_cache=r.get("en_cache", False), à_faire=trace))
    return sortie


# ═══════════════════════════════ pytest ═══════════════════════════════

CACHE_PYTEST = DOSSIER / "cache_pytest"
# Le module takalaya que les tests de l'instantané importent (`import takalaya`), figé : celui du `.venv` change quand un autre chantier
# l'installe (la bascule V3, le 28 octobre à 05 h 10, a cassé `tests/test_ingestion.py` sur le code de `ae2d2a5`), et un verdict gardé
# en cache ne vaut que pour le module qui l'a produit. Copié une fois depuis `.venv/…/takalaya.so.avant-v3` (le module 64 bits du
# 26 octobre, celui de l'instantané) ; son dossier est mis en tête de `PYTHONPATH` et son empreinte entre dans la clé du cache.
MODULE_DES_TESTS = DOSSIER / "env" / "4fafc2f49b3a"
# (pas de variable OMP_NUM_THREADS… imposée : tests/test_execution.py vérifie justement celles que poc/cortex/execution.py pose)


# Le greffon pytest qui rend la trace d'un test rouge en données (`greffons/trace_reflexion_pytest.py`, P4) ; sa version entre dans la clé
# du cache des traces (une trace gardée ne vaut que pour le greffon qui l'a écrite)
GREFFONS = Path(__file__).resolve().parent / "greffons"
VERSION_DU_GREFFON = "1"
TESTS_TRACES = 3            # au plus 3 tests rouges tracés par `lancer_tests`
CADRES_TRACES = 8           # au plus 8 cadres de la trace (les plus profonds) par test
LOCALES_TRACEES = 20        # au plus 20 variables locales du point d'échec


_CONTENUS: dict[tuple, str] = {}


def contenu_de_la_copie(copie: Path) -> str:
    """L'empreinte des fichiers d'une copie hors de `data/reflexion/` (le petit projet d'un test) : deux sessions de pytest peuvent donner
    le même dossier temporaire (`…/projet2`) à deux projets différents ; sans le contenu dans la clé, la ligne de base de l'un servait à
    l'autre (trouvé le 1ᵉʳ novembre : « pytest : ok — réussi 2, échoué 2 » dans la suite complète). Gardée par (chemin, nombre de
    fichiers, dates)."""
    fichiers = sorted(f for f in Path(copie, "poc").rglob("*.py") if "__pycache__" not in f.parts)
    signe = (str(Path(copie).resolve()), len(fichiers), sum(f.stat().st_mtime_ns for f in fichiers))
    if signe not in _CONTENUS:
        _CONTENUS[signe] = empreinte({str(f.relative_to(copie)): f.read_text(encoding="utf-8", errors="replace") for f in fichiers})
    return _CONTENUS[signe]


def lancer_pytest(copie: Path, textes: dict[str, str], cibles: list[str], delai: int = 600, trace: bool = False) -> dict:
    """pytest dans une copie de `copie/poc` où chaque fichier de `textes` (chemin « poc/… » → texte) est écrit ; rend les verdicts par test
    (junit), la dernière ligne de pytest, la durée, et l'empreinte (textes + cibles). Gardé sur le disque par empreinte.

    `trace` : pytest est lancé avec le greffon `trace_reflexion_pytest` (et `PYTHONHASHSEED=0`) ; le résultat a en plus `erreurs`, une
    entrée par test rouge (voir le greffon) ; gardé sous une autre clé (la version du greffon y entre)."""
    # un fichier écrit tel qu'il est déjà dans la copie ne change rien : il sort de l'empreinte (le même état, le même verdict)
    textes = {c: x for c, x in textes.items() if not ((copie / c).exists() and (copie / c).read_text(encoding="utf-8") == x)}
    # une copie hors de `data/reflexion/` (le petit projet d'un test) entre dans l'empreinte : deux projets aux mêmes noms de fichiers
    # n'ont pas les mêmes tests ; les instantanés et les commits gardent l'empreinte du jeu v1 (son cache sert encore)
    hors = {} if Path(copie).resolve().is_relative_to(DOSSIER.resolve()) else {"\0copie": str(Path(copie).resolve()),
                                                                               "\0contenu de la copie": contenu_de_la_copie(copie)}
    marque = empreinte({**textes, "\0cibles": " ".join(cibles), **hors, "\0module des tests": MODULE_DES_TESTS.name,
                        **({"\0greffon de trace": VERSION_DU_GREFFON} if trace else {})})
    cache = CACHE_PYTEST / f"{marque}.json"
    if cache.exists():
        return {**json.loads(cache.read_text(encoding="utf-8")), "en_cache": True}
    (DOSSIER / "tmp").mkdir(parents=True, exist_ok=True)
    dossier = Path(tempfile.mkdtemp(prefix="pytest-", dir=DOSSIER / "tmp"))
    try:
        cible = dossier / "poc"
        shutil.copytree(copie / "poc", cible, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        for chemin, texte in textes.items():
            (cible / chemin.removeprefix("poc/")).write_text(texte, encoding="utf-8")
        junit = dossier / "junit.xml"
        fichier_de_trace = dossier / "trace.jsonl"
        greffon = ["-p", "trace_reflexion_pytest"] if trace else []
        chemins = [str(MODULE_DES_TESTS), *([str(GREFFONS)] if trace else []), *filter(None, [os.environ.get("PYTHONPATH")])]
        environnement = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": os.pathsep.join(chemins)}
        if trace:
            environnement.update({"REFLEXION_TRACE": str(fichier_de_trace), "PYTHONHASHSEED": "0"})
        debut = time.perf_counter()
        try:
            processus = subprocess.run([str(RACINE_POC.parent / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                        *greffon, f"--junitxml={junit}", *cibles], cwd=cible, capture_output=True, text=True, timeout=delai,
                                       env=environnement)
            lignes = processus.stdout.strip().splitlines()
            fin = lignes[-1] if lignes else processus.stderr[-200:]
        except subprocess.TimeoutExpired:
            fin = f"plus de {delai} s"
        verdicts, messages = {}, {}
        if junit.exists():
            for cas in ET.parse(junit).getroot().iter("testcase"):
                nom = f"{cas.get('classname', '')}::{cas.get('name')}"
                etat = "passed"
                for enfant in cas:
                    if enfant.tag in ("failure", "error", "skipped"):
                        etat = {"failure": "failed"}.get(enfant.tag, enfant.tag)
                        if enfant.tag != "skipped":          # la trace de l'échec (les cadres « fichier.py:ligne: »), pour la lire
                            messages[nom] = (enfant.text or enfant.get("message") or "")[-6000:]
                verdicts[nom] = VERDICTS.get(etat, etat)
        resultat = {"verdicts": verdicts, "messages": messages, "ligne": fin, "secondes": round(time.perf_counter() - debut, 2),
                    "empreinte": marque}
        if trace:
            resultat["erreurs"] = ([json.loads(x) for x in fichier_de_trace.read_text(encoding="utf-8").splitlines() if x.strip()]
                                   if fichier_de_trace.exists() else [])
        CACHE_PYTEST.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(resultat, ensure_ascii=False), encoding="utf-8")
        return {**resultat, "en_cache": False}
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


DELAI_DE_RECHERCHE = 60      # secondes : un essai d'inversion peut faire une boucle infinie (`while i < n` → `while i <= n`)


def lanceur(copie: Path, cibles: list[str], originaux: dict[str, str], reference: dict[str, str] | None = None, delai: int = 600,
            traces: bool = True):
    """Le lanceur de tests d'une tâche : pytest sur `cibles` avec les fichiers touchés rendus par la version ; « ok » quand aucun test qui
    réussit sur le code de référence (la ligne de base, lancée une fois par liste de cibles) n'échoue sur la version.

    `originaux` : chemin → texte de départ de chaque fichier que la tâche peut toucher (écrit tel quel quand la version ne l'a pas touché :
    pour une tâche à faute injectée, le texte fautif) ; `reference` : les textes de la ligne de base (le code juste ; par défaut
    `originaux`). `lancer(env, cibles=…)` lance d'autres cibles (les tests cassés seuls, par leur identifiant pytest). `delai` : au-delà,
    pytest est arrêté et rien n'a tourné (un échec).

    `traces` (P4) : quand des tests sont cassés, les `TESTS_TRACES` premiers sont relancés seuls avec le greffon de trace (`tracer`) ;
    la trace est rendue dans `traces` et ajoutée à `env.traces_du_pas` (que `lancer_tests` écrit en faits)."""
    bases: dict[tuple, dict] = {}
    reference = originaux if reference is None else reference

    def lancer(env, cibles_=None) -> dict:
        cibles_ = list(cibles if cibles_ is None else cibles_)
        if not cibles_:                                    # sans cible, pytest lancerait tout `tests/` : rien n'est lancé
            return {"ok": True, "détail": "aucun fichier de test rapide ne vise ce code", "tests": {}, "empreinte": None, "secondes": 0.0,
                    "en_cache": False, "messages": {}, "cassés": []}
        cle = tuple(cibles_)
        if cle not in bases:
            bases[cle] = lancer_pytest(copie, reference, cibles_)
        base = bases[cle]
        textes = {env.monde.chemin_du_fichier(f): env.m.render_source(f, env.v_code) for f in env.fichiers_touches()}
        textes = {**originaux, **textes}
        r = lancer_pytest(copie, textes, cibles_, delai=delai)
        reussis_avant = {n for n, v in base["verdicts"].items() if v == "réussi"}
        casses = sorted(n for n, v in r["verdicts"].items() if v != "réussi" and n in reussis_avant)
        compte = {v: list(r["verdicts"].values()).count(v) for v in ("réussi", "échoué", "erreur", "sauté")}
        detail = ", ".join(f"{k} {n}" for k, n in compte.items() if n) or r["ligne"][:80]
        if casses:
            test = noeud_du_test(env, casses[0])
            detail = f"{len(casses)} tests cassés ({casses[0]}" + (f" #{test}" if test is not None else "") + ") ; " + detail
        if not r["verdicts"] and base["verdicts"]:
            detail = "aucun test n'a tourné : " + r["ligne"][:120]
        ok = not casses and (bool(r["verdicts"]) or not base["verdicts"])
        trace = None
        if casses and traces and getattr(env, "avec_traces", False):
            trace = tracer(copie, textes, [identifiant_pytest(n, env.monde.fichiers) for n in casses[:TESTS_TRACES]], delai=delai)
            env.traces_du_pas.append(trace)
        return {"ok": ok, "détail": detail, "tests": r["verdicts"], "empreinte": r["empreinte"], "secondes": r["secondes"],
                "en_cache": r["en_cache"], "messages": r.get("messages", {}), "cassés": casses, "trace": trace}
    return lancer


def tracer(copie: Path, textes: dict[str, str], identifiants: list[str], delai: int = 600) -> dict:
    """La trace des tests rouges `identifiants` (« tests/test_calc.py::test_somme ») sur ces textes : pytest relancé sur eux seuls avec le
    greffon de trace (`lancer_pytest(…, trace=True)`, gardé par empreinte). Rend {"erreurs": [une par test rouge, voir le greffon],
    "secondes", "µs" (le temps de l'appel, cache compris), "en_cache"}."""
    debut = time.perf_counter()
    r = lancer_pytest(copie, textes, identifiants, delai=delai, trace=True)
    return {"erreurs": r.get("erreurs", []), "secondes": r["secondes"], "en_cache": r["en_cache"],
            "µs": round((time.perf_counter() - debut) * 1e6)}


def noeuds_du_point(env, chemin: str | None, ligne: int | None) -> tuple[int | None, int | None]:
    """Les nœuds de la base que désigne un point de la trace (fichier « poc/… », ligne) : (la fonction qui contient la ligne, lue dans le
    texte que la version rend ; l'instruction de cette ligne — le plus grand nœud du fichier qui y commence, seulement si la version n'a
    pas touché le fichier : sinon les lignes de la base ne sont plus celles du rendu). (rien, rien) hors du projet."""
    if chemin is None or ligne is None or chemin not in env.monde.fichiers:
        return None, None
    fonction = fonction_de_la_ligne(env, chemin, int(ligne))
    fichier = env.monde.fichiers[chemin]
    if fichier in env.fichiers_touches():
        return fonction, None
    par_ligne = env.monde.__dict__.setdefault("_noeuds_par_ligne", {})
    if fichier not in par_ligne:
        table: dict[int, tuple] = {}
        m, t = env.m, env.t
        for n in t.noeuds_du_fichier.get(fichier, ()):
            e = m.span(n)
            if e is None or t.type_de(n) in ("fichier", "commentaire", "ligne_vide"):
                continue
            cle = (e[1], -(e[2] - e[1]), n)              # le plus tôt dans la ligne, puis le plus long
            l = m.span_line(n)
            if l not in table or cle < table[l]:
                table[l] = cle
        par_ligne[fichier] = {l: c[2] for l, c in table.items()}
    return fonction, par_ligne[fichier].get(int(ligne))


def noeud_du_test(env, nom: str) -> int | None:
    """La fonction de test d'un nom de junit (« tests.test_dates::test_est_date », « tests.test_x.TestY::test_z[1] ») dans la base de la
    tâche ; rien si elle n'y est pas (un test engendré, une méthode d'une classe imbriquée)."""
    classe, _, nom_du_test = nom.partition("::")
    nom_du_test = nom_du_test.split("[", 1)[0]
    morceaux = classe.split(".")
    for k in range(len(morceaux), 0, -1):
        chemin = "poc/" + "/".join(morceaux[:k]) + ".py"
        if chemin in env.monde.fichiers:
            try:
                return env.monde.repondeur.calque(chemin, ".".join(morceaux[k:] + [nom_du_test]))
            except Exception:  # noqa: BLE001 — un nom que la base n'a pas
                return None
    return None


def identifiant_pytest(nom: str, fichiers: dict) -> str:
    """Le nom de junit → l'identifiant que pytest prend en argument : « tests.test_x.TestY::test_z » → « tests/test_x.py::TestY::test_z »."""
    classe, _, nom_du_test = nom.partition("::")
    morceaux = classe.split(".")
    for k in range(len(morceaux), 0, -1):
        chemin = "/".join(morceaux[:k]) + ".py"
        if "poc/" + chemin in fichiers:
            return "::".join([chemin, *morceaux[k:], nom_du_test])
    return f"{classe.replace('.', '/')}.py::{nom_du_test}"


CADRE = re.compile(r"^(\S+\.py):(\d+): ", re.M)


def trace_de_l_echec(env, message: str) -> list[int]:
    """Les fonctions de la base hors de `tests/` que la trace d'un échec nomme (les cadres « ingestion/dates.py:42: in est_date »), la plus
    profonde d'abord : la fonction qui contient la ligne, lue dans le texte que la version rend. Une faute qui lève une exception est dans
    l'une d'elles ; une assertion fausse n'en nomme aucune (le seul cadre est le test)."""
    sortie = []
    for chemin, ligne in reversed(CADRE.findall(message)):
        chemin = "poc/" + chemin.removeprefix("./")
        if chemin not in env.monde.fichiers or chemin.startswith("poc/tests/"):
            continue
        f = fonction_de_la_ligne(env, chemin, int(ligne))
        if f is not None and f not in sortie:
            sortie.append(f)
    return sortie


def fonction_de_la_ligne(env, chemin: str, ligne: int) -> int | None:
    """La fonction (calque) la plus proche qui contient cette ligne du fichier rendu ; rien au niveau du module."""
    try:
        arbre = ast.parse(rendu(env, chemin))
    except SyntaxError:
        return None
    meilleure = None

    def descendre(noeud, noms):
        nonlocal meilleure
        for enfant in ast.iter_child_nodes(noeud):
            if isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                qualifie = noms + [enfant.name]
                if enfant.lineno <= ligne <= (enfant.end_lineno or enfant.lineno) and not isinstance(enfant, ast.ClassDef):
                    meilleure = qualifie
                descendre(enfant, qualifie)
            else:
                descendre(enfant, noms)
    descendre(arbre, [])
    if meilleure is None:
        return None
    try:
        return env.monde.repondeur.calque(chemin, ".".join(meilleure))
    except Exception:  # noqa: BLE001 — une fonction que la base nomme autrement (deux définitions du même nom)
        return None


def durees_des_tests(copie: Path, fichiers: list[str], processus: int = 4, delai: int = 120) -> dict[str, float]:
    """La durée de chaque fichier de test lancé seul sur l'instantané (secondes ; `delai` + 1 s'il dépasse) : `lancer_tests` ne lance que
    les fichiers rapides (un fichier qui entraîne un réseau prend des minutes et des dizaines de cœurs). Gardé par empreinte, comme pytest."""
    from concurrent.futures import ThreadPoolExecutor

    def un(fichier: str) -> tuple[str, float]:
        r = lancer_pytest(copie, {}, [fichier], delai=delai)
        return fichier, (r["secondes"] if not r["ligne"].startswith("plus de") else delai + 1)
    with ThreadPoolExecutor(processus) as pool:
        return dict(pool.map(un, fichiers))
