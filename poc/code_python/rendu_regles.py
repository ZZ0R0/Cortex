"""Les mesures de la règle de rendu (takalaya D87 à D91, PLAN-AGENT §11.2) : ce que les gabarits de `schéma:python` savent écrire.

À quoi ça sert : en monde B (PLAN-AGENT §8.4 point 2), le modèle de Cortex écrit des opérations sur les nœuds et takalaya rend le texte.
Un nœud neuf n'a pas de texte source : il est écrit par la règle de rendu de son type (`schema.py`, `GABARITS`). Ce module mesure ce
que ces règles écrivent, sur les fichiers de `poc/` et `test_takalaya.py` rejoués dans une base V3 (`vers_v3.py`) :
(a) chaque fichier écrit par les SEULES règles (`render_rules`, sans aucun texte source) contre l'original — le sens (les deux textes
    donnent le même arbre `ast`) et le texte (identique caractère pour caractère à l'original ; depuis PLAN-AGENT §11.7, les
    commentaires et les lignes vides sont des nœuds du bloc et s'écrivent) ; les écarts rangés par type de nœud ;
(b) les lignes du texte d'origine que le rendu par les règles ne redonne pas, rangées : vide, commentaire seul, ligne d'une
    instruction coupée sur plusieurs lignes (réécrite sur une), autre (espaces, parenthèses) — ce qu'un nœud neuf écrit par les règles
    perd ; une mesure, pas un objectif ;
(c) la modification d'`est_date` (poc/ingestion/dates.py) dans une version : le paramètre `strict: bool = False` et une instruction
    neuve qui contient un appel neuf (`if strict:` / `assert isinstance(base, str)`), écrits par les seules opérations de takalaya
    (aucun texte donné) ; `render_source` ne change que ces lignes ; le fichier compile ; `tests/test_dates.py` passe ; `rewind_version`
    rend le fichier identique ; `fold_into` donne une étendue à chaque nœud neuf.

Lancement : `cd poc && ../.venv/bin/python -m code_python.rendu_regles` (écrit `data/code_python/v3/rendu_regles.json`).
"""

from __future__ import annotations

import argparse
import ast
import difflib
import json
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

from code_python.operations import lire_dossier
from code_python.vers_v3 import DOSSIER_V3, SORTIE, Traducteur, charger_takalaya_v3, construire, lancer_les_tests, RepondeurV3

# Les classes `ast` dont le texte d'un nœud est écrit tel que la source le donne dans la référence (un littéral garde son texte)
_LITTERAUX = (ast.Constant,)


class UnparseLitteral(ast._Unparser):  # noqa: SLF001 — la référence est `ast.unparse` lui-même, à un seul changement près
    """`ast.unparse`, sauf qu'un littéral (une chaîne, un nombre, une docstring, une f-string entière) est écrit comme dans la source.

    À quoi ça sert : la règle de rendu d'un littéral écrit son texte source (`attribut:texte`) — `"x"` reste `"x"`, `1_000` reste
    `1_000` — là où `ast.unparse` écrit `repr(valeur)` (`'x'`, `1000`). Pour comparer ce que les RÈGLES écrivent (espaces, parenthèses,
    sauts de ligne, ordre), la référence garde les littéraux comme la source.
    Exemple : `UnparseLitteral(source).visit(ast.parse(source))` sur `x = "a"  +1` rend `x = "a" + 1`.
    """

    def __init__(self, source: str = ""):
        super().__init__()
        self.source_litterale = source

    def segment(self, noeud) -> str | None:
        return ast.get_source_segment(self.source_litterale, noeud) if self.source_litterale else None

    def visit_Constant(self, node):
        texte = self.segment(node)
        if texte is None:
            return super().visit_Constant(node)
        if "\n" in texte and chaines_collees(texte) > 1:
            texte = f"({texte})"                 # deux chaînes collées sur deux lignes : entre parenthèses, comme la règle les écrit
        self.write(texte)

    def visit_JoinedStr(self, node):
        texte = self.segment(node)
        if texte is None:
            return super().visit_JoinedStr(node)
        self.write(texte)

    def _write_docstring(self, node):
        self.fill()
        self.write(self.segment(node) or repr(node.value))


def chaines_collees(texte: str) -> int:
    """Le nombre de jetons chaîne d'un texte de littéral (`"a"\n  "b"` : 2) ; 1 pour une chaîne seule, même sur plusieurs lignes."""
    import io
    import tokenize
    try:
        return sum(1 for jeton in tokenize.generate_tokens(io.StringIO(texte).readline) if jeton.type == tokenize.STRING)
    except (tokenize.TokenError, SyntaxError):
        return 1


def reference(source: str, noeud: ast.AST | None = None) -> str:
    """`ast.unparse` du fichier (ou d'un de ses nœuds), littéraux écrits comme la source."""
    arbre = noeud if noeud is not None else ast.parse(source)
    return UnparseLitteral(source).visit(arbre)


def meme_sens(texte: str, original: str) -> bool:
    """Les deux textes donnent-ils le même arbre `ast` (sans les positions) ?"""
    try:
        return ast.dump(ast.parse(texte.lstrip("\ufeff"))) == ast.dump(ast.parse(original.lstrip("\ufeff")))
    except SyntaxError:
        return False


def lignes_coupees(original: str) -> set[int]:
    """Les numéros (depuis 0) des lignes qui appartiennent à une instruction simple, ou à l'en-tête d'une instruction composée, écrite
    sur plusieurs lignes (`x = f(a,` / `      b)`) : la règle les réécrit sur une seule.

    Exemple : `MOIS = {"january": 1,` / `        "october": 10}` → les deux lignes.
    """
    coupees: set[int] = set()
    try:
        arbre = ast.parse(original.lstrip("\ufeff"))
    except SyntaxError:
        return coupees
    for noeud in ast.walk(arbre):
        if not isinstance(noeud, ast.stmt):
            continue
        corps = [x for champ in ("body", "orelse", "handlers", "finalbody", "cases") for x in (getattr(noeud, champ, None) or [])]
        debut = noeud.lineno if not getattr(noeud, "decorator_list", None) else noeud.lineno
        fin = (min(x.lineno for x in corps) - 1) if corps else noeud.end_lineno
        if fin > debut:
            coupees.update(range(debut - 1, fin))
    return coupees


def lignes_differentes(rendu: str, original: str) -> tuple[int, int, Counter]:
    """Les lignes de l'original absentes du rendu (supprimées ou modifiées, par `difflib`), leur nombre, le nombre de lignes de
    l'original, et ces lignes rangées : vide, commentaire seul, coupée (une instruction écrite sur plusieurs lignes, réécrite sur une),
    autre (espaces, parenthèses, une instruction sur la ligne d'un en-tête)."""
    lignes = original.splitlines()
    coupees = lignes_coupees(original)
    perdues = []
    numero = 0
    for ligne in difflib.ndiff(lignes, rendu.splitlines()):
        if ligne.startswith("- "):
            perdues.append((numero, ligne[2:]))
        if ligne.startswith(("- ", "  ")):
            numero += 1
    sortes = Counter("vide" if not ligne.strip() else "commentaire seul" if ligne.strip().startswith("#")
                     else "coupée" if n in coupees else "autre" for n, ligne in perdues)
    return len(perdues), len(lignes), sortes


def ecarts_par_type(t: Traducteur, fichier: int, source: str) -> Counter:
    """Les nœuds du fichier que les règles n'écrivent pas comme la référence, rangés par type : pour chaque nœud `ast` qui a une
    étendue, le nœud V3 de même étendue et de même type est écrit par `render_rules` et comparé à `reference(source, nœud)` ; seul le
    plus petit nœud fautif compte (un parent dont un enfant est déjà fautif n'est pas compté).
    """
    from code_python.schema import TABLE_AST
    m = t.m
    octets = source.encode("utf-8")
    debuts = [0]
    for i, octet in enumerate(octets):
        if octet == 10:
            debuts.append(i + 1)
    par_etendue = defaultdict(list)
    for noeud in t.noeuds_du_fichier[fichier]:
        e = m.span(noeud)
        if e is not None:
            par_etendue[(e[1], e[2])].append(noeud)
    fautifs: list[tuple[int, int, str]] = []
    for noeud_ast in ast.walk(ast.parse(source)):
        if not isinstance(noeud_ast, (ast.stmt, ast.expr)) or not hasattr(noeud_ast, "end_lineno"):
            continue
        classe = type(noeud_ast).__name__
        type_attendu = TABLE_AST.get(classe, (None,))[0]
        debut = debuts[noeud_ast.lineno - 1] + noeud_ast.col_offset          # `col_offset` compte des octets UTF-8
        fin = debuts[noeud_ast.end_lineno - 1] + noeud_ast.end_col_offset
        candidats = [n for n in par_etendue.get((debut, fin), []) if t.type_de(n) == type_attendu]
        if not candidats:
            continue
        try:
            rendu = m.render_rules(candidats[0])
        except Exception:  # noqa: BLE001 — un nœud que les règles ne savent pas écrire est un écart
            rendu = None
        attendu = reference(source, noeud_ast).lstrip("\n")
        # un nœud écrit seul : `ast.unparse` lui donne le contexte TEST (un n-uplet, un `yield`, un `:=` entre parenthèses), le
        # rendu seul aucun contexte ; les parenthèses extérieures ne sont pas un écart de la règle
        if rendu != attendu and attendu != f"({rendu})":
            fautifs.append((debut, fin, type_attendu))
    compte = Counter()
    for debut, fin, type_ in fautifs:
        if not any(d >= debut and f <= fin and (d, f) != (debut, fin) for d, f, _ in fautifs):
            compte[type_] += 1
    return compte


def mesurer_le_rendu(t: Traducteur, exemples: int = 12) -> dict:
    """(a) et (b) sur tous les fichiers de la base : rendu par les seules règles contre la référence et contre l'original."""
    bilan = Counter()
    differents: list[dict] = []
    debut = time.perf_counter()
    for projet, fichiers in t.fichiers.items():
        for fichier in fichiers:
            original = t.m.source(fichier)
            rendu = t.m.render_rules(fichier)
            bilan["fichiers"] += 1
            bilan["même sens que l'original (ast.dump)"] += meme_sens(rendu, original)
            bilan["texte identique à l'original"] += rendu == original
            perdues, total, sortes = lignes_differentes(rendu, original)
            bilan["lignes de l'original"] += total
            bilan["lignes de l'original que le rendu ne redonne pas"] += perdues
            for sorte, nombre in sortes.items():
                bilan[f"… dont {sorte}"] += nombre
            bilan["lignes de l'original : commentaires seuls"] += sum(1 for ligne in original.splitlines() if ligne.strip().startswith("#"))
            bilan["lignes de l'original : vides"] += sum(1 for ligne in original.splitlines() if not ligne.strip())
            if rendu != original:
                if len(differents) < exemples:
                    diff = [l for l in difflib.unified_diff(original.splitlines(), rendu.splitlines(), lineterm="", n=0)][2:8]
                    differents.append({"fichier": f"{projet}:{t.m.name(fichier)}", "diff (original → règles)": diff})
    bilan["secondes"] = round(time.perf_counter() - debut, 1)
    return {**bilan, "exemples": differents}


# ═══════════════════════════════ (c) la modification d'est_date par les seules opérations ═══════════════════════════════

class Ecrivain:
    """Les écritures de nœuds neufs dans une version, à la manière de l'exécuteur d'opérations (PLAN-AGENT §11.4) : chaque nœud par
    son type et ses parties, attributs compris (`attribut:nom`, `attribut:contexte`…), occurrence neuve (takalaya D91).

    Exemple : `e.nom(fonction, "strict", "lecture")` rend une occurrence `nom{attribut:nom: «strict», attribut:contexte: «lecture»}`.
    """

    def __init__(self, t: Traducteur, version: int):
        self.t, self.m, self.v = t, t.m, version

    def noeud(self, calque: int, type_: str, parties: list[tuple[str, int]], attributs: dict) -> int:
        roles = [(self.t.role(r), n) for r, n in parties] + self.t.parties_d_attributs(attributs)
        return self.m.version_occurrence_in(self.v, calque, self.t.types[type_], roles)

    def nom(self, calque: int, nom: str, contexte: str, cible: int | None = None) -> int:
        occurrence = self.noeud(calque, "nom", [], {"nom": nom, "contexte": contexte})
        if cible is not None:                    # le renvoi `référence` vers le symbole (ce que l'analyseur aurait écrit)
            self.m.version_accumulate(self.v, occurrence, self.t.role("référence"), cible, 1)
        return occurrence


def modifier_est_date(t: Traducteur, temporaire: Path | None, avec_tests: bool = True, projet: str = "cortex-poc") -> dict:
    """(c) Le paramètre `strict: bool = False` et l'instruction `if strict: assert isinstance(base, str)` ajoutés à `est_date` dans une
    version posée sur `dates.py`, par les seules écritures de nœuds (aucun texte donné : chaque nœud neuf est rendu par sa règle)."""
    m = t.m
    repondeur = RepondeurV3(t, projet)
    dates = repondeur.fichier_par_chemin("poc/ingestion/dates.py")
    est_date = repondeur.calque("poc/ingestion/dates.py", "est_date")
    original = m.source(dates)
    natifs = t.natifs
    version = m.open_version(dates)
    e = Ecrivain(t, version)
    # le paramètre : nom, annotation `bool` (un natif), défaut `False`
    strict = e.nom(est_date, "strict", "paramètre")
    annotation = e.nom(dates, "bool", "lecture", m.resolve_name("bool", natifs))   # lue dans l'englobant (règle evalue_dans_l_englobant)
    defaut = e.noeud(dates, "littéral", [], {"texte": "False", "sorte": "bool"})
    parametre = e.noeud(est_date, "paramètre", [("nom", strict), ("annotation", annotation), ("défaut", defaut)],
                        {"nom": "strict", "sorte": "positionnel"})
    rangs = repondeur.ranges(est_date, "paramètre")
    m.version_accumulate(version, est_date, t.role(f"paramètre#{len(rangs) + 1}"), parametre, 1)
    # l'instruction neuve, en deuxième position du corps (après la docstring) : `if strict:` / `    assert isinstance(base, str)`
    symbole_base = m.resolve_name("base", est_date)
    appel = e.noeud(est_date, "appel", [("fonction", e.nom(est_date, "isinstance", "lecture", m.resolve_name("isinstance", natifs))),
                                        ("argument#1", e.nom(est_date, "base", "lecture", symbole_base)),
                                        ("argument#2", e.nom(est_date, "str", "lecture", m.resolve_name("str", natifs)))], {})
    assertion = e.noeud(est_date, "assertion", [("condition", appel)], {})
    si = e.noeud(est_date, "si", [("condition", e.nom(est_date, "strict", "lecture", parametre)), ("corps#1", assertion)], {})
    corps = repondeur.ranges(est_date, "corps")
    for rang, ancien in enumerate(corps[1:], 2):           # les rangs 2… décalés d'un cran
        m.version_set(version, est_date, t.role(f"corps#{rang}"), ancien, 0)
    m.version_accumulate(version, est_date, t.role("corps#2"), si, 1)
    for rang, ancien in enumerate(corps[1:], 3):
        m.version_accumulate(version, est_date, t.role(f"corps#{rang}"), ancien, 1)
    rendu = m.render_source(dates, version)
    bilan: dict = {"règles seules : le paramètre neuf": m.render_rules(parametre, version),
                   "règles seules : l'instruction neuve": m.render_rules(si, version)}
    diff = [l for l in difflib.unified_diff(original.splitlines(), rendu.splitlines(), lineterm="", n=0)][2:]
    bilan["lignes changées (diff)"] = diff
    try:
        compile(rendu, "dates.py", "exec")
        bilan["compile"] = True
    except SyntaxError as erreur:
        bilan["compile"] = str(erreur)
    bilan["base inchangée pendant la version"] = m.render_source(dates) == original
    if avec_tests and temporaire is not None:
        bilan["tests/test_dates.py"] = lancer_les_tests({"poc/ingestion/dates.py": rendu}, ["tests/test_dates.py"], temporaire)
    m.commit_version(version)
    # rewind d'une seconde étape vide, puis d'une étape qui retire tout : le fichier d'origine revient à travers une version neuve
    m.rewind_version(version)
    bilan["rewind d'un ouvert vide : le rendu reste"] = m.render_source(dates, version) == rendu
    essai = m.open_version(dates)
    bilan["une autre version ne voit rien"] = m.render_source(dates, essai) == original
    m.drop_version(essai)
    # fold_into : le texte de la base devient le rendu ; chaque nœud neuf a l'étendue de son texte (D90)
    m.fold_into(version)
    texte = m.source(dates)
    octets = texte.encode("utf-8")

    def ecrit(noeud: int) -> str | None:
        e = m.span(noeud)
        return None if e is None else octets[e[1]:e[2]].decode("utf-8")

    bilan["fold_into : texte de la base = rendu"] = texte == rendu
    bilan["fold_into : étendues des nœuds neufs"] = {"paramètre": ecrit(parametre), "appel": ecrit(appel), "si": ecrit(si),
                                                     "défaut": ecrit(defaut)}
    bilan["fold_into : est_date commence par"] = (ecrit(est_date) or "").splitlines()[0]
    # le retour arrière par une version : retirer les deux ajouts redonne le fichier d'origine
    retour = m.open_version(dates)
    m.version_set(retour, est_date, t.role(f"paramètre#{len(rangs) + 1}"), parametre, 0)
    m.version_set(retour, est_date, t.role("corps#2"), si, 0)
    for rang, ancien in enumerate(corps[1:], 2):
        m.version_set(retour, est_date, t.role(f"corps#{rang + 1}"), ancien, 0)
        m.version_accumulate(retour, est_date, t.role(f"corps#{rang}"), ancien, 1)
    bilan["retirer les deux ajouts dans une version : fichier d'origine"] = m.render_source(dates, retour) == original
    m.rewind_version(retour)
    bilan["rewind_version : le texte modifié"] = m.render_source(dates, retour) == rendu
    m.drop_version(retour)
    return bilan


def mesurer_la_version_avant_fold(t: Traducteur, projet: str = "cortex-poc") -> dict:
    """`rewind_version` d'une version qui a ajouté le paramètre : le fichier d'origine, octet pour octet (avant tout `fold_into`)."""
    m = t.m
    repondeur = RepondeurV3(t, projet)
    dates = repondeur.fichier_par_chemin("poc/ingestion/dates.py")
    est_date = repondeur.calque("poc/ingestion/dates.py", "est_date")
    original = m.source(dates)
    version = m.open_version(dates)
    e = Ecrivain(t, version)
    parametre = e.noeud(est_date, "paramètre", [("nom", e.nom(est_date, "strict", "paramètre"))], {"nom": "strict", "sorte": "positionnel"})
    m.version_accumulate(version, est_date, t.role("paramètre#2"), parametre, 1)
    change = m.render_source(dates, version) != original
    m.rewind_version(version)
    retour = m.render_source(dates, version) == original
    m.drop_version(version)
    return {"la version change le texte": change, "rewind_version : fichier identique": retour}


# ═══════════════════════════════ les deux styles, sur un même état du dépôt (PLAN-AGENT §11.8) ═══════════════════════════════

def _un_fichier_par_les_regles(paquet: tuple[str, str, str]) -> dict:
    """Un fichier seul (un fichier d'après de CommitPackFT) analysé dans un style, rejoué dans une base V3, écrit par les seules règles."""
    chemin, texte, style = paquet
    from code_python.analyseur import analyser_sources
    projet = analyser_sources({chemin: texte}, modules="poc", style=style)
    if chemin not in projet.fichiers:
        return {"non analysable": 1}
    tk = _module_v3()
    try:
        t, _ = construire(tk, {"essai": projet.operations()})
        fichier = next(iter(t.fichiers["essai"]))
        rendu = t.m.render_rules(fichier)
    except Exception:  # noqa: BLE001 — un refus est compté
        return {"erreur": 1}
    perdues, total, sortes = lignes_differentes(rendu, texte)
    bilan = {"fichiers": 1, "texte identique à l'original": int(rendu == texte), "même sens": int(meme_sens(rendu, texte)),
             "lignes": total, "lignes perdues": perdues, "nœuds ligne_vide": sum(1 for n in projet.noeuds.values() if n.type == "ligne_vide")}
    bilan.update({f"… dont {k}": v for k, v in sortes.items()})
    return bilan


_TK = None


def _module_v3():
    global _TK
    if _TK is None:
        _TK = charger_takalaya_v3()
    return _TK


def mesurer_les_styles(styles: list[str], projets: list[str], commitpackft: int, processus: int) -> dict:
    """Pour chaque style : les fichiers de `poc/` (un même instantané, lu une fois) et `commitpackft` fichiers d'après de CommitPackFT
    écrits par les seules règles — fichiers identiques à l'original, lignes perdues (par sorte), nœuds `ligne_vide` rangés (ce que le
    modèle aurait à écrire en plus des instructions)."""
    import multiprocessing
    from code_python.analyseur import PROJETS, Projet
    instantane = {}
    for nom in projets:
        projet = Projet(nom)
        instantane[nom] = {str(p.relative_to(projet.racine)): p.read_bytes() for p in projet.lister()}
    paquets_cpft = []
    if commitpackft:
        from code_python.jeu_operations import paquets_commitpackft
        paquets_cpft = paquets_commitpackft()[0][:commitpackft]
    rapport: dict = {}
    for style in styles:
        tk = _module_v3()
        operations = {nom: Projet(nom, PROJETS[nom], style=style).analyser(sources=sources).operations()
                      for nom, sources in instantane.items()}
        t, _ = construire(tk, operations)
        poc = {k: v for k, v in mesurer_le_rendu(t).items() if k != "exemples"}
        poc["nœuds ligne_vide"] = sum(1 for ops in operations.values() for o in ops
                                      if o["op"] == "creer_noeud" and o["type"] == "ligne_vide")
        rapport[style] = {"poc": poc}
        if paquets_cpft:
            total = Counter()
            with multiprocessing.get_context("fork").Pool(processus, maxtasksperchild=200) as pool:
                for bilan in pool.imap_unordered(_un_fichier_par_les_regles, [(p["chemin"], p["apres"], style) for p in paquets_cpft],
                                                 chunksize=8):
                    total.update(bilan)
            rapport[style]["commitpackft (fichiers d'après)"] = dict(total)
    return rapport

def main() -> None:
    parser = argparse.ArgumentParser(description="les mesures de la règle de rendu (takalaya D87 à D91)")
    parser.add_argument("--projets", type=Path, nargs="*", default=[SORTIE / "cortex-poc", SORTIE / "takalaya-tests"])
    parser.add_argument("--temporaire", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--sans-tests", action="store_true")
    parser.add_argument("--styles", nargs="*", default=None, help="comparer ces styles (schema.STYLES) sur un même instantané de poc/ "
                                                                 "et sur CommitPackFT, au lieu des mesures (a) à (c)")
    parser.add_argument("--commitpackft", type=int, default=0, help="avec --styles : le nombre de fichiers d'après de CommitPackFT")
    parser.add_argument("--processus", type=int, default=16)
    arguments = parser.parse_args()
    if arguments.styles:
        rapport = mesurer_les_styles(arguments.styles, ["cortex-poc", "takalaya-tests"], arguments.commitpackft, arguments.processus)
        DOSSIER_V3.mkdir(parents=True, exist_ok=True)
        (DOSSIER_V3 / "styles.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(rapport, ensure_ascii=False, indent=1))
        return
    tk = charger_takalaya_v3()
    operations = {d.name: lire_dossier(d) for d in arguments.projets}
    t, ingestion = construire(tk, operations)
    rapport = {"base": {k: ingestion[k] for k in ("secondes", "ids_alloues", "regles_noeuds")}}
    rapport["(a, b) le rendu par les seules règles"] = mesurer_le_rendu(t)
    rapport["(c) rewind avant fold_into"] = mesurer_la_version_avant_fold(t)
    rapport["(c) est_date par les opérations"] = modifier_est_date(t, arguments.temporaire, avec_tests=not arguments.sans_tests)
    DOSSIER_V3.mkdir(parents=True, exist_ok=True)
    (DOSSIER_V3 / "rendu_regles.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rapport, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
