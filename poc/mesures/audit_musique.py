#!/usr/bin/env python3
"""L'audit lu du banc de MuSiQue : 60 faits « non écrit », « écrit faux » ou « non relié », lus à la main (PLAN §8.9).

    CORTEX_IDENTITE=poc/data/corpus/musique-dev.identite .venv/bin/python poc/mesures/audit_musique.py preparer
    .venv/bin/python poc/mesures/audit_musique.py conclure --jugements poc/mesures/audit_musique.jugements.tsv

À quoi ça sert : le banc (`banc_musique.py`) aligne un fait de MuSiQue sur son paragraphe de support par les noms. Or le corrigé de MuSiQue
vient de T-REx, qui aligne un triplet de Wikidata sur un paragraphe où les deux noms apparaissent, sans garantir que le paragraphe DIT la
relation : « Planet Cake … cakes for … Nicole Kidman, … Keith Urban » porte le fait (Nicole Kidman, spouse, Keith Urban) dans le corrigé.
« Non écrit » y est donc une borne haute des manques. L'audit tire 60 faits, les fait lire, et rend la part de vrais manques et, pour chacun,
l'étape de la chaîne qui le perd.

L'échantillon (graine 26, faits distincts) : 25 « non écrit » (relations de la table de 2Wiki), 10 « écrit faux », 25 « non relié » (les
autres relations). Le jugement, défini comme dans `audit_banc.py` : « oui » = le paragraphe de support (un pronom qui renvoie au sujet compte)
dit le fait tel que le corrigé le pose ; « partiel » = il le dit à moitié ou par inférence ; « non » = il cite l'objet sans dire le fait. Pour
« écrit faux » : « oui » = la base a vraiment une autre valeur, fausse, et pas la bonne.

L'étape qui perd le fait (pour un « oui » ou un « partiel ») :
- **spaCy** : l'arbre de dépendances coupe ou relie mal la phrase (le sujet et l'objet ne sont pas dans la même phrase de l'arbre) ;
- **fusion** : l'objet n'est jamais un mot à lui seul (« Christian rock band Hawk Nelson » fusionné en un seul nom, « Live from Austin, TX »
  absorbe « Austin ») ;
- **coréférence** : le sujet n'est pas nommé dans la phrase et aucun mot n'est ramené à lui (« The game was released for … ») ;
- **règle absente** : la relation est dans les vingt de 2Wiki mais aucune règle ne lit cette tournure (« Green is the fourth studio album by
  British progressive rock musician Steve Hillage » : `performer` n'est lu que par « perform / sing / record ») ;
- **relation hors des vingt** : la relation n'a ni règle ni rôle dans l'ingestion (« author », « located in the administrative territorial
  entity ») : rien ne peut l'écrire ;
- **lecteur** : un lecteur appris écrit une valeur fausse, ou n'écrit pas une tournure qu'il lit sur 2Wiki ;
- **résolution** : la base a le fait, sous une autre graphie ou une autre clé, que le banc ne retrouve pas.
Le rejeu (`tracer_fait.tracer`) donne, pour les relations de la table, la première étape où le fait disparaît ; il guide la lecture.

Pour « écrit faux », la cinquième colonne dit qui a écrit la valeur fausse (`SOURCES_DU_FAUX`, retrouvé par le rejeu : `tracer_fait.
sources_du_faux`) ; l'étape est celle qui a perdu la bonne valeur quand le paragraphe la dit.

La pollution, à part (`audit_musique.pollution.tsv`) : le banc ne juge que les faits du corrigé ; une valeur fausse écrite pour un sujet que le
corrigé ne demande pas n'y apparaît jamais. 30 événements `direct{…}` et 30 `parent{…}` de la base, tirés au sort (graine 26), jugés vrais
ou faux en lisant leur paragraphe, avec la règle qui les écrit (le rejeu).

Ce qu'il écrit : `poc/data/mesures/audit_musique.fiches.jsonl` et `.fiches.txt` (preparer : les fiches à lire) ; `audit_musique.json` et
`.txt` (conclure). Les jugements, versionnés : `poc/mesures/audit_musique.jugements.tsv` (id, jugement, étape, justification).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from mesures.banc_extracteur import RELATIONS_TAKALAYA, phrase_contient  # noqa: E402
from mesures.banc_musique import au_format_2wiki, decouper_phrases, lire_questions  # noqa: E402

DONNEES = RACINE_POC / "data"
FAITS = DONNEES / "mesures" / "banc_musique.faits.jsonl"
FICHES = DONNEES / "mesures" / "audit_musique.fiches.jsonl"
SORTIE = DONNEES / "mesures" / "audit_musique"
JUGEMENTS = RACINE_POC / "mesures" / "audit_musique.jugements.tsv"
SOURCE = "musique-dev"
GRAINE = 26
TAILLES = {"non écrit": 25, "écrit faux": 10, "non relié": 25}
JUGEMENTS_POSSIBLES = ("oui", "non", "partiel")
ETAPES = ("spaCy", "fusion", "coréférence", "règle absente", "relation hors des vingt", "lecteur", "résolution")
SOURCES_DU_FAUX = ("lecteur_appris", "lecteur_paragraphe", "règle", "homonyme", "aucune")
POLLUTION = RACINE_POC / "mesures" / "audit_musique.pollution.tsv"   # 60 faits écrits par la base, tirés au sort, jugés vrais ou faux


def tirer(faits: list[dict], tailles: dict[str, int] = TAILLES, graine: int = GRAINE) -> list[dict]:
    """L'échantillon : pour chaque verdict de `tailles`, autant de faits distincts (pas les doublons) tirés sans remise avec la graine.
    Exemple : `tirer(faits)` → 25 « non écrit », 10 « écrit faux », 25 « non relié », chacun avec un id « nonecrit-000 », « faux-003 »…"""
    hasard = random.Random(graine)
    out = []
    for verdict, n in tailles.items():
        candidats = [f for f in faits if not f.get("doublon") and f.get("verdict") == verdict]
        for k, f in enumerate(hasard.sample(candidats, min(n, len(candidats)))):
            out.append({**f, "id_question": f.get("id"), "id": f"{verdict.replace(' ', '').replace('é', 'e')}-{k:03d}"})
    return out


def phrase_du_support(fait: dict) -> str:
    """La phrase du paragraphe de support qui contient l'objet (la première), ou le paragraphe entier si aucune.
    Exemple : (objet « Steve Hillage », support « Green is the fourth studio album by … Steve Hillage. It was … ») → la première phrase."""
    phrases = decouper_phrases(fait.get("texte_support", ""))
    return next((p for p in phrases if phrase_contient(p.lower(), fait["objet"])), fait.get("texte_support", ""))


class RejoueurMusique:
    """Le rejeu de `tracer_fait` sur les parts de `musique-dev`, un paragraphe désigné par son couple (titre, texte) : un même titre revient
    avec plusieurs textes dans ce corpus (1 090 titres), le rang par titre seul de `Rejoueur` prendrait le premier."""

    def __init__(self, processus: int = 8) -> None:
        from mesures import tracer_fait
        dossier = DONNEES / "analyse" / SOURCE
        titres = DONNEES / "corpus" / f"{SOURCE}.titres.txt"
        groupes, documents_par_part = tracer_fait.compter_groupes_des_parts(tracer_fait.parts_d_analyse(dossier), processus)
        self.rejoueur = tracer_fait.Rejoueur(dossier, titres, processus, groupes=groupes)
        self.rejoueur.documents_par_part = documents_par_part
        lignes_t = titres.read_text(encoding="utf-8").split("\n")
        lignes_c = (DONNEES / "corpus" / f"{SOURCE}.txt").read_text(encoding="utf-8").split("\n")
        self.rang: dict[tuple[str, str], int] = {}
        for i, (t, c) in enumerate(zip(lignes_t, lignes_c)):
            self.rang.setdefault((t, c), i)

    def tracer(self, question: dict, fait: dict, base) -> dict:
        """Le tracé d'un fait (`tracer_fait.tracer`) dans son paragraphe de support."""
        from mesures import tracer_fait
        titre = fait["titre_support"]
        rang = self.rang.get((titre, fait["texte_support"].replace("\n", " ").replace("\r", " ")))
        if rang is None:
            return {"verdict": "", "detail": "paragraphe absent du corpus"}
        self.rejoueur.rang_titre[titre] = rang
        t = tracer_fait.tracer(self.rejoueur, au_format_2wiki(question), fait["sujet"], fait["relation"], fait["objet"], titre,
                               phrase_du_support(fait), "article du sujet" if titre == fait["sujet"] else "", base_canonique=base)
        return {"verdict": t.get("verdict", ""), "etape": t.get("etape", ""), "detail": t.get("detail", "")}


def preparer(faits_chemin: Path = FAITS, jeu: Path = DONNEES / "jeux" / "musique" / "musique_ans_v1.0_dev.jsonl",
             base_chemin: Path = DONNEES / "takalaya" / "musique-dev.rkyv", tracer: bool = True) -> list[dict]:
    """Tire l'échantillon, rejoue les faits des relations de la table, écrit les fiches (JSONL et texte lisible)."""
    faits = [json.loads(l) for l in open(faits_chemin, encoding="utf-8")]
    fiches = tirer(faits)
    questions = lire_questions(jeu)
    base = rejoueur = None
    if tracer:
        import takalaya
        # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
        base = takalaya.Archive.open(str(base_chemin))
        rejoueur = RejoueurMusique()
    lignes = []
    for f in fiches:
        f["phrase_support"] = phrase_du_support(f)
        if rejoueur is not None and f["relation"] in RELATIONS_TAKALAYA:
            try:
                f["trace"] = rejoueur.tracer(questions[f["q"]], f, base)
            except Exception as e:   # un rejeu qui casse ne doit pas empêcher la lecture
                f["trace"] = {"verdict": "", "detail": f"rejeu en erreur : {type(e).__name__}: {e}"}
        lignes.append(f"[{f['id']}] {f['sujet']} —{f['relation']}→ {f['objet']}   ({f['verdict']}, {f['famille']})")
        lignes.append(f"    support [{f['titre_support']}] {f['texte_support']}")
        lignes.append(f"    phrase : {f['phrase_support']}")
        if f.get("base"):
            lignes.append(f"    base : {' ; '.join(f['base'])[:300]}")
        if f.get("trace"):
            lignes.append(f"    rejeu : {f['trace']['verdict']} {f['trace'].get('etape', '')} — {f['trace']['detail'][:300]}")
        lignes.append("")
    FICHES.parent.mkdir(parents=True, exist_ok=True)
    with open(FICHES, "w", encoding="utf-8") as sortie:
        for f in fiches:
            sortie.write(json.dumps(f, ensure_ascii=False) + "\n")
    FICHES.with_suffix(".txt").write_text("\n".join(lignes), encoding="utf-8")
    return fiches


def lire_jugements(chemin: Path) -> dict[str, dict]:
    """Les jugements : une ligne « id \\t oui|non|partiel \\t étape \\t justification » ; les lignes en « # » sont des commentaires."""
    out = {}
    for ligne in chemin.read_text(encoding="utf-8").split("\n"):
        if not ligne.strip() or ligne.startswith("#"):
            continue
        champs = ligne.split("\t")
        ident, jugement = champs[0].strip(), champs[1].strip()
        if jugement not in JUGEMENTS_POSSIBLES:
            raise ValueError(f"jugement inconnu pour {ident} : {jugement!r}")
        etape = champs[2].strip() if len(champs) > 2 else ""
        if etape and etape not in ETAPES and etape != "—":
            raise ValueError(f"étape inconnue pour {ident} : {etape!r}")
        source = champs[4].strip() if len(champs) > 4 else ""
        if source and source not in SOURCES_DU_FAUX:
            raise ValueError(f"source du faux inconnue pour {ident} : {source!r}")
        out[ident] = {"jugement": jugement, "etape": etape, "justification": champs[3].strip() if len(champs) > 3 else "", "source_du_faux": source}
    return out


def lire_pollution(chemin: Path) -> list[dict]:
    """Les jugements de pollution : « id \t fait \t juste|faux|incertain \t sources (séparées par des virgules) \t justification »."""
    out = []
    for ligne in chemin.read_text(encoding="utf-8").split("\n"):
        if not ligne.strip() or ligne.startswith("#"):
            continue
        ident, fait, jugement, sources, *reste = ligne.split("\t")
        if jugement.strip() not in ("juste", "faux", "incertain"):
            raise ValueError(f"jugement de pollution inconnu pour {ident} : {jugement!r}")
        out.append({"id": ident.strip(), "fait": fait.strip(), "jugement": jugement.strip(),
                    "sources": [x.strip() for x in sources.split(",") if x.strip()], "justification": reste[0].strip() if reste else ""})
    return out


def conclure_pollution(lignes: list[dict]) -> dict:
    """La précision des faits écrits, par tête (`direct`, `parent`) et par règle qui écrit : une règle compte pour un fait si elle en est une
    source ; « lecteur_appris seul » : le fait n'a que le lecteur par phrase pour source.
    Exemple : 30 `direct`, 2 justes → précision 7 % ; les 28 faux écrits par lecteur_appris.regle."""
    par_tete: dict[str, Counter] = defaultdict(Counter)
    par_source: dict[str, Counter] = defaultdict(Counter)
    for x in lignes:
        tete = x["id"].split("-")[0]
        par_tete[tete][x["jugement"]] += 1
        sources = set(x["sources"])
        cles = [f"{tete} · {s}" for s in sources] + ([f"{tete} · lecteur_appris.regle seul"] if sources == {"lecteur_appris.regle"} else [])
        for c in cles:
            par_source[c][x["jugement"]] += 1
    def precision(c: Counter) -> float:
        n = c["juste"] + c["faux"]
        return round(c["juste"] / n, 4) if n else 0.0
    return {"par_tete": {t: {**dict(c), "precision": precision(c)} for t, c in par_tete.items()},
            "par_source": {s: {**dict(c), "precision": precision(c)} for s, c in sorted(par_source.items())}}


def conclure(fiches: list[dict], jugements: dict[str, dict]) -> dict:
    """Par verdict du banc : la part de vrais manques (« oui »), de partiels, de faux manques (« non ») ; par étape, le nombre de vrais
    manques (oui + partiel) et deux exemples ; qui écrit la valeur des « écrit faux ».
    Exemple (26 octobre 2026) : 25 « non écrit » lus, 8 oui, 2 partiel, 15 non → 40 % de vrais manques, 60 % de « non écrit » qui ne sont
    pas des manques (le paragraphe cite les deux noms sans dire la relation)."""
    par_verdict: dict[str, Counter] = defaultdict(Counter)
    par_etape: Counter = Counter()
    par_etape_verdict: dict[str, Counter] = defaultdict(Counter)
    exemples: dict[str, list] = defaultdict(list)
    sources_faux: Counter = Counter()
    for f in fiches:
        j = jugements.get(f["id"])
        if j is None:
            continue
        par_verdict[f["verdict"]][j["jugement"]] += 1
        par_verdict[f["verdict"]]["lus"] += 1
        if j["source_du_faux"]:
            sources_faux[j["source_du_faux"]] += 1
        if j["etape"] not in ("", "—"):   # un « écrit faux » jugé « non » peut avoir perdu la bonne valeur : son étape compte aussi
            par_etape[j["etape"]] += 1
            par_etape_verdict[f["verdict"]][j["etape"]] += 1
            if len(exemples[j["etape"]]) < 2:
                exemples[j["etape"]].append(f"{f['sujet']} —{f['relation']}→ {f['objet']} : {j['justification']}")
    return {
        "lus": sum(c["lus"] for c in par_verdict.values()),
        "par_verdict": {v: {**dict(c), "vrais_manques": round((c["oui"] + c["partiel"]) / c["lus"], 4) if c["lus"] else 0.0}
                        for v, c in par_verdict.items()},
        "par_etape": dict(par_etape.most_common()),
        "par_etape_et_verdict": {v: dict(c.most_common()) for v, c in par_etape_verdict.items()},
        "sources_du_faux": dict(sources_faux.most_common()),
        "exemples": dict(exemples),
    }


def lisible(rapport: dict) -> str:
    l = [f"AUDIT LU DU BANC DE MUSIQUE : {rapport['lus']} faits lus"]
    for v, c in rapport["par_verdict"].items():
        l.append(f"  {v:<12} lus {c['lus']:>3} · oui {c.get('oui', 0):>3} · partiel {c.get('partiel', 0):>3} · non {c.get('non', 0):>3} "
                 + (f"→ vraiment faux (oui) {c.get('oui', 0) / c['lus']:.0%}" if v == "écrit faux" else f"→ vrais manques (oui + partiel) {c['vrais_manques']:.0%}"))
    l.append("qui écrit la valeur des « écrit faux » : " + " · ".join(f"{k} {n}" for k, n in rapport.get("sources_du_faux", {}).items()))
    l.append("étape qui perd le fait (les vrais manques, et la bonne valeur perdue des « écrit faux ») :")
    for e, n in rapport["par_etape"].items():
        l.append(f"  {n:>3}  {e}")
        for x in rapport["exemples"].get(e, []):
            l.append(f"         {x}")
    pol = rapport.get("pollution")
    if pol:
        l.append("POLLUTION (faits écrits par la base, tirés au sort, jugés en lisant leur paragraphe) :")
        for t, c in pol["par_tete"].items():
            l.append(f"  {t:<8} juste {c.get('juste', 0):>3} · faux {c.get('faux', 0):>3} · incertain {c.get('incertain', 0):>2} → précision {c['precision']:.0%}")
        for s_, c in pol["par_source"].items():
            l.append(f"     {s_:<40} juste {c.get('juste', 0):>3} · faux {c.get('faux', 0):>3} → précision {c['precision']:.0%}")
    return "\n".join(l)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("action", choices=("preparer", "conclure"))
    p.add_argument("--faits", type=Path, default=FAITS)
    p.add_argument("--jugements", type=Path, default=JUGEMENTS)
    p.add_argument("--sans-rejeu", action="store_true", help="preparer sans rejouer la chaîne (plus rapide)")
    args = p.parse_args(argv)
    if args.action == "preparer":
        fiches = preparer(args.faits, tracer=not args.sans_rejeu)
        print(f"{len(fiches)} fiches → {FICHES} et {FICHES.with_suffix('.txt')}")
        print(Counter(f.get("trace", {}).get("verdict", "") for f in fiches).most_common())
        return
    fiches = [json.loads(l) for l in open(FICHES, encoding="utf-8")]
    rapport = conclure(fiches, lire_jugements(args.jugements))
    if POLLUTION.exists():
        rapport["pollution"] = conclure_pollution(lire_pollution(POLLUTION))
    Path(str(SORTIE) + ".json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    texte = lisible(rapport)
    Path(str(SORTIE) + ".txt").write_text(texte, encoding="utf-8")
    print(texte)


if __name__ == "__main__":
    main()
