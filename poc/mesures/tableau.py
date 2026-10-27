#!/usr/bin/env python3
"""Le journal de la chaîne : une ligne de chiffres par commit (PLAN-INTELLECT §8.1.3).

    .venv/bin/python poc/mesures/tableau.py --base 2wiki-contextes \\
        --couverture poc/data/takalaya/2wiki-contextes.couverture.json \\
        --compose poc/data/jeux/2wiki/dev.json.compose.2wiki-contextes.jsonl \\
        --banc poc/data/mesures/banc_extracteur.json \\
        --marcheur poc/data/jeux/2wiki/dev.json.marcheur.guidees.json --note "banc de l'extracteur"
    .venv/bin/python poc/mesures/tableau.py --afficher

À quoi ça sert : les chiffres de la chaîne (couverture de la base, répondeur composé, banc de l'extracteur, marcheur) sont écrits par quatre
scripts dans quatre fichiers, et chaque campagne les cite de mémoire. Cette commande lit les rapports qui existent et ajoute UNE ligne JSON à
`poc/data/mesures/journal.jsonl` : la date, le commit git, la base, et les chiffres — on relit l'évolution ligne par ligne, et plus aucun
chiffre n'est rapporté sans sa ligne. `--afficher` imprime les dix dernières lignes en table.

Ce qu'une ligne contient (chaque champ `null` si le rapport n'a pas été donné) :
- `couverture` : le taux total de triplets couverts et le taux par relation principale (`RELATIONS_PRINCIPALES`), lus dans le `.json` de
  `couverture.py` ;
- `compose` : questions, justes, fausses, taux, lus dans le `.jsonl` de `compose.py` (une ligne par question, champ `juste`) ;
- `banc` : le taux « écrit juste » total et par relation principale, et le taux strict « juste et lu » (la valeur la plus comptée est la
  bonne : colonne `lu✓`), et le score d'ingestion exact (écrit juste / faits que les paragraphes disent, colonne `ingé.`, PLAN §8.15),
  lus dans le `.json` de `banc_extracteur.py` ;
- `marcheur` : exact, fondées, borne, précision quand il répond, refus et refus justifiés, éditabilité (« 93/100 »), lus dans le `.json`
  du marcheur (`test`, `editabilite`).
- `cause` (27 octobre 2026, mesures honnêtes, PLAN §8.17) : ce qui a changé depuis la ligne précédente de la même base — « base » (la base
  a changé, le code du banc est le même), « banc » (même base, banc corrigé), « mêlé » (les deux) ou « identique ». Elle est calculée par
  les empreintes (`empreintes` : le contenu du fichier de la base, le contenu des fichiers du banc `CODE_DU_BANC`, jugements compris) ;
  `--cause` la force. Exemple réel : la ligne « homonymes » du 26 octobre (juste et lu 81,3 → 84,5 %) est « mêlé » — rejoué sur la même
  base, le banc corrigé seul donne +887 faits juste et lu, la base +100 (`CAUSES_DU_JOURNAL`).

L'ordre des chiffres de `--afficher` (décision de l'utilisateur, 27 octobre 2026) : le chiffre BRUT d'abord (écrit juste / faits de preuve,
avec les deux nombres : « 28559/31120 91.8% »), puis le strict (juste et lu), puis seulement les chiffres rapportés aux faits que les
paragraphes disent, chacun avec son dénominateur : `ingé.asym` (le score du §8.15, le « dit » jugé sur les seuls « non écrit ») et
`ingé.sym` (le score symétrique du §8.17, le « dit » jugé aussi sur un échantillon lu des « écrit juste » et « écrit faux »).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

JOURNAL = RACINE_POC / "data" / "mesures" / "journal.jsonl"
# Les fichiers dont dépend le verdict du banc : changer l'un d'eux, c'est changer le banc (les jugements lus compris). Les règles d'ingestion
# que le banc importe (`entites.forme_du_titre`, `dates`) y sont : un changement là compte « mêlé » — prudent, jamais « base » à tort.
CODE_DU_BANC = ("mesures/banc_extracteur.py", "mesures/couverture.py", "mesures/faits_dits.py", "mesures/faits_dits.jugements.tsv",
                "mesures/echantillon_dits.py", "mesures/echantillon_dits.jugements.tsv", "mesures/valeurs_vraies.py",
                "ingestion/entites.py", "ingestion/dates.py")
RELATIONS_PRINCIPALES = ("director", "date of birth", "father", "date of death", "publication date", "country of citizenship",
                         "place of birth", "spouse", "mother", "place of death")


def commit_git(racine: Path | None = None) -> str:
    """Le commit court du dépôt (« ba742e4 »), ou « ? » hors d'un dépôt git."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(racine or RACINE_POC), capture_output=True, text=True,
                              check=True).stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return "?"


def lire_couverture(chemin: Path) -> dict:
    """{"totale": 0.764, "par_relation": {"director": 0.80, …}} depuis le rapport de `couverture.py`."""
    r = json.loads(Path(chemin).read_text(encoding="utf-8"))
    par_relation = {rel: round(c.get("couverts", 0) / c["total"], 4) for rel, c in r.get("par_relation", {}).items()
                    if rel in RELATIONS_PRINCIPALES and c.get("total")}
    return {"totale": r.get("couverture_triplets"), "triplets": r.get("triplets"), "par_relation": par_relation}


def lire_compose(chemin: Path) -> dict:
    """{"questions": 12576, "justes": 4302, "fausses": 8274, "taux": 0.342} depuis le `.jsonl` de `compose.py`."""
    questions = justes = 0
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if not ligne.strip():
                continue
            questions += 1
            justes += bool(json.loads(ligne).get("juste"))
    return {"questions": questions, "justes": justes, "fausses": questions - justes, "taux": round(justes / questions, 4) if questions else None}


def lire_banc(chemin: Path) -> dict:
    """{"ecrit_juste": 0.714, "par_relation": {"director": 0.78, …}, "non_ecrit": …, "ecrit_faux": …, "absent": …} depuis `banc_extracteur.json`."""
    r = json.loads(Path(chemin).read_text(encoding="utf-8"))
    taux = r.get("taux", {})
    return {"faits": r.get("faits"), "ecrit_juste": taux.get("écrit juste"), "ecrit_faux": taux.get("écrit faux"), "non_ecrit": taux.get("non écrit"),
            "absent": taux.get("absent des paragraphes"),
            # le verdict strict (26 octobre 2026) : la valeur la plus comptée est la bonne (`banc_extracteur.lecture_stricte`)
            "juste_et_lu": r.get("taux_strict"),
            # le score d'ingestion exact (PLAN §8.15) : écrit juste / faits dits, avec et sans les « partiel » ; non jugés à part
            "ingestion_dits": (r.get("ingestion_exacte") or {}).get("score_dits"),
            "ingestion_avec_partiels": (r.get("ingestion_exacte") or {}).get("score_avec_partiels"),
            "ingestion_non_juges": (r.get("ingestion_exacte") or {}).get("non_juge"),
            # les nombres, pour que chaque taux s'affiche avec son dénominateur (27 octobre 2026)
            "ecrit_juste_n": (r.get("verdicts") or {}).get("écrit juste", round((taux.get("écrit juste") or 0) * (r.get("faits") or 0))),
            "juste_et_lu_n": (r.get("stricts") or {}).get("juste et lu"),
            "ingestion_dits_denominateur": (r.get("ingestion_exacte") or {}).get("dits"),
            "ingestion_avec_partiels_denominateur": (r.get("ingestion_exacte") or {}).get("dits_avec_partiels"),
            # le score symétrique (PLAN §8.17, `echantillon_dits.py`) : le « dit » jugé aussi sur un échantillon des « écrit juste » et « faux »
            "ingestion_symetrique": ((r.get("ingestion_symetrique") or {}).get("dits") or {}).get("score"),
            "ingestion_symetrique_ic95": ((r.get("ingestion_symetrique") or {}).get("dits") or {}).get("score_ic95"),
            "ingestion_symetrique_denominateur": ((r.get("ingestion_symetrique") or {}).get("dits") or {}).get("dits_estimes"),
            "ingestion_symetrique_avec_partiels": ((r.get("ingestion_symetrique") or {}).get("avec_partiels") or {}).get("score"),
            "strict_par_relation": {rel: round(c.get("juste et lu", 0) / c["total"], 4) for rel, c in r.get("par_relation", {}).items()
                                    if rel in RELATIONS_PRINCIPALES and c.get("total") and "juste et lu" in c},
            "par_relation": {rel: round(c["écrit juste"] / c["total"], 4) for rel, c in r.get("par_relation", {}).items()
                             if rel in RELATIONS_PRINCIPALES and c.get("total")}}


def lire_marcheur(chemin: Path) -> dict:
    """Les chiffres du test du marcheur : exact (`marcheur`), fondées, borne, précision quand il répond, refus, refus justifiés, éditabilité."""
    r = json.loads(Path(chemin).read_text(encoding="utf-8"))
    t = r.get("test") or {}
    e = r.get("editabilite") or {}
    return {"questions": t.get("questions"), "exact": t.get("marcheur"), "fondees": t.get("fondees"), "borne": t.get("borne"),
            "precision_repondu": t.get("precision_repondu"), "refus": t.get("refus"), "refus_justifies": t.get("refus_justifies"),
            "editabilite": f"{e['suivent']}/{e['total']}" if e.get("total") else None}


def empreinte_fichiers(chemins, racine: Path = RACINE_POC) -> str:
    """L'empreinte (blake2b, 16 caractères) du contenu d'une liste de fichiers, dans l'ordre ; un fichier absent compte comme vide.

    Exemple : `CODE_DU_BANC` au commit 6907193 → « 3f…» ; toucher une ligne de `banc_extracteur.py` ou un jugement du `.tsv` la change."""
    h = hashlib.blake2b(digest_size=8)
    for c in chemins:
        chemin = racine / c
        h.update(c.encode("utf-8"))
        if chemin.exists():
            h.update(chemin.read_bytes())
    return h.hexdigest()


def empreinte_base(chemin: Path | str | None) -> str | None:
    """L'empreinte du contenu du fichier de la base (blake2b par blocs de 8 Mo ; une base de 270 Mo en ~0,5 s), ou None s'il manque."""
    if not chemin:
        return None
    chemin = Path(chemin)
    if not chemin.is_absolute() and not chemin.exists():
        for racine in (RACINE_POC.parent, RACINE_POC):
            if (racine / chemin).exists():
                chemin = racine / chemin
                break
    if not chemin.exists():
        return None
    h = hashlib.blake2b(digest_size=8)
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(8 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def cause_du_changement(ligne: dict, precedente: dict | None) -> str:
    """Ce qui a changé entre deux lignes du journal de la même base : « base », « banc », « mêlé », « identique », ou « inconnue ».

    Exemple : même empreinte de banc, empreinte de base différente → « base » (la vague du lecteur V2 du 27 octobre) ; même base, banc
    différent → « banc » ; les deux → « mêlé » (il faut alors rejouer l'ancien et le nouveau banc sur la même base pour savoir la part
    de chacun). Sans empreintes d'un côté (lignes d'avant le 27 octobre) → « inconnue »."""
    if precedente is None:
        return "première"
    a, b = (precedente.get("empreintes") or {}), (ligne.get("empreintes") or {})
    if not (a.get("base") and b.get("base") and a.get("banc") and b.get("banc")):
        return "inconnue"
    base, banc = a["base"] != b["base"], a["banc"] != b["banc"]
    return {(True, True): "mêlé", (True, False): "base", (False, True): "banc", (False, False): "identique"}[(base, banc)]


def ligne_du_jour(base: str, couverture: Path | None = None, compose: Path | None = None, banc: Path | None = None, marcheur: Path | None = None,
                  note: str = "", racine_git: Path | None = None, cause: str | None = None, journal: Path | None = None,
                  fichier_base: Path | None = None) -> dict:
    """La ligne JSON : date, commit, base, la cause du changement, les empreintes, et les quatre blocs (null quand le rapport n'est pas
    donné). La cause est calculée contre la dernière ligne du `journal` qui porte le même nom de base (`cause_du_changement`), sauf si
    `cause` la force ; le fichier de la base est `fichier_base`, à défaut celui que nomme le rapport du banc (`"base"`)."""
    rapport_banc = json.loads(Path(banc).read_text(encoding="utf-8")) if banc else {}
    ligne = {"date": dt.datetime.now().isoformat(timespec="minutes"), "commit": commit_git(racine_git), "base": base, "note": note,
             "couverture": lire_couverture(couverture) if couverture else None,
             "compose": lire_compose(compose) if compose else None,
             "banc": lire_banc(banc) if banc else None,
             "marcheur": lire_marcheur(marcheur) if marcheur else None,
             "rapports": {k: str(v) for k, v in (("couverture", couverture), ("compose", compose), ("banc", banc), ("marcheur", marcheur)) if v},
             "empreintes": {"base": empreinte_base(fichier_base or rapport_banc.get("base")), "banc": empreinte_fichiers(CODE_DU_BANC)}}
    precedente = None
    if journal is not None and Path(journal).exists():
        for l in Path(journal).read_text(encoding="utf-8").splitlines():
            if l.strip():
                x = json.loads(l)
                if x.get("base") == base:
                    precedente = x
    ligne["cause"] = cause or cause_du_changement(ligne, precedente)
    return ligne


# Les causes des lignes d'avant les empreintes (27 octobre 2026), établies en rejouant les bancs : le banc de chaque commit (extrait par
# `git archive`) sur les bases gardées dans `poc/data/takalaya/`, et le banc actuel sur toutes (PLAN §8.17.4). Clé : « date commit base ».
# « mêlé » donne la part de chacun, dans les deux ordres quand ils diffèrent (interaction : le banc corrigé voit ce que la base a écrit).
CAUSES_DU_JOURNAL = {
    "2026-10-26T00:58 cb3b2b8 2wiki-contextes": ("première", "première ligne (base 32 bits, plus lisible)"),
    "2026-10-26T01:53 e4ca1fd 2wiki-contextes": ("base", "banc 5b94e3d inchangé ; base = 2wiki-contextes.coref2.rkyv (rejoué : 22 616 juste)"),
    "2026-10-26T02:20 1ab0596 2wiki-contextes.temoin": ("base", "témoin, même banc"),
    "2026-10-26T02:20 1ab0596 2wiki-contextes.lecteur": ("base", "même banc que le témoin"),
    "2026-10-26T05:27 c744608 2wiki-contextes.fin3": ("mêlé", "banc 7dc9d6c+723e64c sur coref2 : juste +152, faux −298 ; sur fin3 723e64c seul +3"),
    "2026-10-26T05:51 5021fb0 2wiki-contextes": ("mêlé", "depuis e4ca1fd : banc +152 juste (−298 faux), rejoué sur coref2 ; base +4 482"),
    "2026-10-26T06:46 ca7063d 2wiki-contextes": ("banc", "verdict strict ajouté (juste et lu) ; écrit juste identique"),
    "2026-10-26T06:46 ca7063d 2wiki-contextes.consol-temoin": ("banc", "verdict strict ajouté"),
    "2026-10-26T06:46 ca7063d 2wiki-contextes.consol": ("banc", "verdict strict ajouté"),
    "2026-10-26T06:50 3e88e7d 2wiki-contextes": ("base", "banc 25c3d33 inchangé ; juste +39, juste et lu +491"),
    "2026-10-26T16:36 3743535 2wiki-contextes": ("mêlé", "banc 38966ff (clé d'article) : 0 sur la base d'avant, +24 juste / +271 lu sur la nouvelle ; "
                                                          "base : −3 / +261 (banc nouveau) ou −27 / −10 (banc ancien)"),
    "2026-10-26T18:13 5966dbc 2wiki-contextes": ("base", "banc inchangé ; juste +878, juste et lu +1 362"),
    "2026-10-26T18:57 0dee32a 2wiki-contextes.homonymes": ("mêlé", "sur la base canonique5 : banc +18 juste / +887 lu, base −22 / +100 ; "
                                                                     "dans l'autre ordre base −18 / +27, banc +14 / +960"),
    "2026-10-26T19:38 2898c02 musique-dev": ("première", "autre jeu (MuSiQue)"),
    "2026-10-26T20:42 67820dc 2wiki-contextes.non-ecrit": ("base", "banc inchangé depuis 0dee32a"),
    "2026-10-26T20:49 67820dc 2wiki-contextes": ("base", "banc inchangé ; juste +171, juste et lu +332 depuis homonymes"),
    "2026-10-27T01:50 8cf0d7e 2wiki-contextes.metiers": ("base", "bancs 22ab263 et 6907193 sans effet sur les verdicts (banc actuel sur la "
                                                                   "canonique6 = mêmes chiffres) ; ingé. ajouté"),
    "2026-10-27T01:50 8cf0d7e 2wiki-contextes.ingestion95": ("base", "même banc que la ligne métiers"),
    "2026-10-27T02:00 6907193 2wiki-contextes": ("base", "= ingestion95 reconstruite ; banc actuel identique"),
    "2026-10-27T03:04 667f75a 2wiki-contextes": ("base", "lecteur V2 : banc identique (le banc actuel redonne canonique7 et canonique8 "
                                                           "fait pour fait) ; juste +165, juste et lu +287"),
    "2026-10-27T03:09 cb6e27f 2wiki-contextes": ("identique", "même base que 667f75a"),
}


def completer_journal(journal: Path = JOURNAL) -> int:
    """Complète les lignes passées du journal : les nombres que `lire_banc` lit depuis le 27 octobre 2026 (relus dans le rapport du banc de
    la ligne, s'il existe encore) et la cause (`CAUSES_DU_JOURNAL`). Rend le nombre de lignes complétées ; réécrit le fichier."""
    lignes = [json.loads(l) for l in Path(journal).read_text(encoding="utf-8").splitlines() if l.strip()]
    n = 0
    for l in lignes:
        cle = f"{l['date'][:16]} {l['commit']} {l['base']}"
        if "cause" not in l and cle in CAUSES_DU_JOURNAL:
            l["cause"], l["decomposition"] = CAUSES_DU_JOURNAL[cle]
            n += 1
        chemin = (l.get("rapports") or {}).get("banc")
        if l.get("banc") and chemin:
            for racine in (Path(chemin), RACINE_POC.parent / chemin, RACINE_POC / chemin):
                if racine.exists():
                    relu = lire_banc(racine)
                    # un rapport réécrit depuis (même chemin, autre base : « banc_extracteur.json ») ne complète rien
                    if relu.get("ecrit_juste") == l["banc"].get("ecrit_juste") and relu.get("faits") == l["banc"].get("faits"):
                        for k, v in relu.items():
                            l["banc"].setdefault(k, v)
                    break
    Path(journal).write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), encoding="utf-8")
    return n


def ajouter_ligne(ligne: dict, journal: Path = JOURNAL) -> None:
    journal.parent.mkdir(parents=True, exist_ok=True)
    with open(journal, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")


def pct(x) -> str:
    return f"{x:.1%}" if isinstance(x, (int, float)) else "—"


def brut(b: dict) -> str:
    """Le chiffre brut avec ses deux nombres : « 28559/31120 91.8% » (écrit juste / faits de preuve)."""
    if b.get("ecrit_juste") is None:
        return "—"
    faits = b.get("faits")
    n = b.get("ecrit_juste_n")
    if n is None and faits:
        n = round(b["ecrit_juste"] * faits)
    return f"{n}/{faits} {pct(b['ecrit_juste'])}" if n is not None and faits else pct(b["ecrit_juste"])


def sur(taux, denominateur) -> str:
    """Un taux et son dénominateur : « 96.8%/29502 » ; « 96.8%/? » quand le dénominateur n'a pas été gardé ; « — » sans taux."""
    if not isinstance(taux, (int, float)):
        return "—"
    return f"{pct(taux)}/{denominateur if denominateur is not None else '?'}"


def afficher(journal: Path = JOURNAL, n: int = 10) -> str:
    """Les `n` dernières lignes du journal en table : date, commit, base, cause du changement, puis le chiffre BRUT du banc (écrit juste /
    faits de preuve, les deux nombres), le strict (juste et lu), les scores rapportés aux faits dits avec leur dénominateur (asymétrique
    §8.15, symétrique §8.17), puis couverture, compose, marcheur (exact, fondées, borne, précision quand il répond, refus justifiés / refus,
    éditabilité), note."""
    if not Path(journal).exists():
        return f"(aucun journal : {journal})"
    lignes = [json.loads(l) for l in Path(journal).read_text(encoding="utf-8").splitlines() if l.strip()][-n:]
    entete = (f"{'date':<16} {'commit':<8} {'base':<18} {'cause':<10} {'brut (juste/faits)':>18} {'lu✓':>6} {'ingé.asym/dits':>14} "
              f"{'ingé.sym/dits':>13} {'couv.':>6} {'compose':>8} {'exact':>6} {'fond.':>6} {'borne':>6} {'préc.':>6} {'refus':>9} {'édit.':>7}  note")
    out = [entete, "-" * len(entete)]
    for l in lignes:
        c, k, b, m = l.get("couverture") or {}, l.get("compose") or {}, l.get("banc") or {}, l.get("marcheur") or {}
        refus = f"{m['refus_justifies']}/{m['refus']}" if m.get("refus") is not None and m.get("refus_justifies") is not None else "—"
        cause = l.get("cause") or CAUSES_DU_JOURNAL.get(f"{l['date'][:16]} {l['commit']} {l['base']}", ("—",))[0]
        out.append(f"{l['date'][:16]:<16} {l['commit']:<8} {l['base'][:18]:<18} {cause[:10]:<10} {brut(b):>18} {pct(b.get('juste_et_lu')):>6} "
                   f"{sur(b.get('ingestion_dits'), b.get('ingestion_dits_denominateur')):>14} "
                   f"{sur(b.get('ingestion_symetrique'), b.get('ingestion_symetrique_denominateur')):>13} "
                   f"{pct(c.get('totale')):>6} {pct(k.get('taux')):>8} "
                   f"{pct(m.get('exact')):>6} {pct(m.get('fondees')):>6} {pct(m.get('borne')):>6} {pct(m.get('precision_repondu')):>6} {refus:>9} "
                   f"{m.get('editabilite') or '—':>7}  {l.get('note', '')[:40]}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", default="", help="le nom de la base mesurée (« 2wiki-contextes »)")
    p.add_argument("--couverture", type=Path, default=None, help="le .json de couverture.py")
    p.add_argument("--compose", type=Path, default=None, help="le .jsonl de compose.py")
    p.add_argument("--banc", type=Path, default=None, help="le .json de banc_extracteur.py")
    p.add_argument("--marcheur", type=Path, default=None, help="le .json du marcheur")
    p.add_argument("--note", default="", help="ce qui a changé depuis la ligne précédente")
    p.add_argument("--journal", type=Path, default=JOURNAL)
    p.add_argument("--afficher", action="store_true", help="imprimer les 10 dernières lignes, sans en ajouter")
    p.add_argument("--lignes", type=int, default=10, help="--afficher : le nombre de lignes")
    p.add_argument("--cause", default=None, choices=("base", "banc", "mêlé", "identique"),
                   help="forcer la cause du changement (sinon calculée par les empreintes de la base et du banc)")
    p.add_argument("--fichier-base", type=Path, default=None, help="le fichier .rkyv de la base (sinon celui que nomme le rapport du banc)")
    p.add_argument("--completer", action="store_true", help="compléter les lignes passées (nombres, cause de CAUSES_DU_JOURNAL)")
    args = p.parse_args(argv)
    if args.completer:
        print(f"{completer_journal(args.journal)} lignes complétées")
        print(afficher(args.journal, args.lignes))
        return
    if args.afficher:
        print(afficher(args.journal, args.lignes))
        return
    if not (args.couverture or args.compose or args.banc or args.marcheur):
        p.error("donner au moins un rapport (--couverture, --compose, --banc, --marcheur), ou --afficher")
    ligne = ligne_du_jour(args.base, args.couverture, args.compose, args.banc, args.marcheur, args.note, cause=args.cause, journal=args.journal,
                          fichier_base=args.fichier_base)
    ajouter_ligne(ligne, args.journal)
    print(json.dumps(ligne, ensure_ascii=False, indent=1))
    print(afficher(args.journal, 3))


if __name__ == "__main__":
    main()
