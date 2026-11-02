"""Le banc du groupe G5 : exemples tenus à part et mesure sans réseau de chaque tuteur (PLAN-TUTEUR §6).

    cd poc && ../.venv/bin/python -m tuteurs.g5_texte_lecture_banc valeurs      # cas 14, 15, 16, 17, 18, 23, 24
    cd poc && ../.venv/bin/python -m tuteurs.g5_texte_lecture_banc comptes      # les comptes du train (cas 2, 3, 5)
    cd poc && ../.venv/bin/python -m tuteurs.g5_texte_lecture_banc lecture      # cas 1, 2, 3, 4, 5, 19

À quoi ça sert : chaque tuteur est jugé par la couverture à 1 / 5 / 20 (la bonne option dans les k premières) et la taille de sa liste,
contre un témoin naïf, sur des exemples tirés de 2Wiki.
Le partage : les tuteurs de valeur n'apprennent aucun compte ; leurs quelques constantes (multiplicateurs des lieux, poids de l'inverse) ont
été réglées sur les questions de rang pair du dev, et la mesure qui compte est celle des questions de rang impair (« mesure ») ; les
tuteurs à comptes (cas 2, 3, 5) comptent sur le train de 2Wiki, privé de tous les paragraphes dont le titre est aussi un titre du dev, et
se mesurent sur le dev.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from tuteurs import Exemple, couverture, ecrire_mesure  # noqa: E402
from tuteurs import g5_texte_lecture as g5  # noqa: E402

DOSSIER = RACINE_POC / "data" / "tuteurs" / "g5_texte_lecture"
VALEURS = DOSSIER / "valeurs_dev.jsonl"
COMPTES = DOSSIER / "comptes_train.json"
JEU_DEV = RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json"
JEU_TRAIN = RACINE_POC / "data" / "jeux" / "2wiki" / "train.json"
BASE = RACINE_POC / "data" / "takalaya" / "2wiki-contextes.rkyv"


SEUIL_MARQUE = 0.05   # une option sous ce score est « marquée » (compte × 0,0001 : contredite par un autre fait)


def egal_ensemble(option, attendu) -> bool:
    """L'option (un id ou un tuple d'ids d'un groupe) touche-t-elle l'ensemble des ids justes ?"""
    ids = set(option) if isinstance(option, tuple) else {option}
    return bool(ids & attendu)


def lire_jeu_en_flux(chemin: Path):
    """Les questions d'un fichier JSON (une liste) une à une, sans charger le fichier entier (train.json : 707 Mo)."""
    decodeur = json.JSONDecoder()
    tampon = ""
    with open(chemin, encoding="utf-8") as f:
        debut = True
        while True:
            morceau = f.read(1 << 20)
            tampon += morceau
            if debut:
                tampon = tampon.lstrip()[1:]
                debut = False
            while True:
                tampon = tampon.lstrip().lstrip(",").lstrip()
                if not tampon or tampon.startswith("]"):
                    break
                try:
                    objet, fin = decodeur.raw_decode(tampon)
                except json.JSONDecodeError:
                    break
                yield objet
                tampon = tampon[fin:]
            if not morceau:
                return


# ── les tuteurs de valeur ──

def exemples_de_valeur(lecteur, questions: list[dict], relations=None, moitie: str = "mesure") -> list[tuple[Exemple, dict]]:
    """Les exemples des tuteurs de valeur : un par fait de preuve écrit (juste ou faux) dont la base a au moins une valeur.

    Exemple : (q 9, f 1) Cleopatra IV / father → contexte {relation: father, sujets: [3118], valeurs: [{id: 3150, compte: 1, …}],
    titres_propres: [« Cleopatra IV of Egypt »]}, attendu = frozenset() (écrit faux : aucune valeur juste).
    `moitie` : « réglage » (questions de rang pair), « mesure » (rang impair), « tout ».
    """
    from ingestion.entites import forme_du_titre
    from mesures.banc_extracteur import titres_apparentes
    sortie = []
    with open(VALEURS, encoding="utf-8") as f:
        for ligne in f:
            v = json.loads(ligne)
            if moitie == "réglage" and v["q"] % 2:
                continue
            if moitie == "mesure" and not v["q"] % 2:
                continue
            if v.get("verdict") not in ("écrit juste", "écrit faux") or not v.get("valeurs"):
                continue
            if relations is not None and v["relation"] not in relations:
                continue
            q = questions[v["q"]]
            propres = [t for t, _ in q["context"] if forme_du_titre(t) == forme_du_titre(v["sujet"])] + titres_apparentes(v["sujet"], q)
            valeurs = [{k: x[k] for k in ("id", "compte", "evenements", "nom")} for x in v["valeurs"]]
            contexte = {"relation": v["relation"], "sujets": v["sujets"], "valeurs": valeurs, "titres_propres": propres,
                        "lecteur": lecteur}
            attendu = frozenset(x["id"] for x in v["valeurs"] if x["juste"])
            sortie.append((Exemple(contexte, attendu, f"2Wiki dev q {v['q']} f {v['f']} : {v['sujet']} / {v['relation']} / {v['objet']}"),
                           {"verdict": v["verdict"], "strict": v.get("strict", "")}))
    return sortie


def comparer(tuteur, temoin, exemples: list[tuple[Exemple, dict]]) -> dict:
    """Ce que le tuteur change par rapport au témoin, exemple par exemple.

    - gagnés : le témoin met une mauvaise valeur en tête, le tuteur la bonne ; perdus : l'inverse ;
    - justes retirés : la bonne valeur est dans la liste du témoin et plus dans celle du tuteur ;
    - faux écartés (sur les « écrit faux » : la base n'a aucune bonne valeur) : la liste du tuteur est vide, ou sa première option est
      marquée (score < SEUIL_MARQUE : une valeur contredite) — le lecteur ne lirait rien plutôt qu'une valeur fausse ;
    - faux en tête retirés : sur tous les exemples, la valeur fausse que le témoin lit en tête n'est plus en tête (retirée ou marquée).
    """
    c = Counter()
    for ex, info in exemples:
        to = sorted(temoin(ex.contexte), key=lambda o: -o.score)
        tu = sorted(tuteur(ex.contexte), key=lambda o: -o.score)
        ok_to = bool(to) and egal_ensemble(to[0].valeur, ex.attendu)
        ok_tu = bool(tu) and egal_ensemble(tu[0].valeur, ex.attendu) and tu[0].score >= SEUIL_MARQUE
        c["exemples"] += 1
        c["gagnés"] += (not ok_to) and ok_tu
        c["perdus"] += ok_to and not ok_tu
        dans_to = any(egal_ensemble(o.valeur, ex.attendu) for o in to)
        dans_tu = any(egal_ensemble(o.valeur, ex.attendu) for o in tu)
        c["justes retirés"] += dans_to and not dans_tu
        if info["verdict"] == "écrit faux":
            c["écrit faux"] += 1
            c["faux écartés"] += (not tu) or tu[0].score < SEUIL_MARQUE
        if to and not ok_to:
            c["faux en tête (témoin)"] += 1
            c["faux en tête retirés"] += (not tu) or tu[0].score < SEUIL_MARQUE or egal_ensemble(tu[0].valeur, ex.attendu)
        c["plusieurs valeurs"] += len(to) >= 2
    return dict(c)


def mesurer_valeurs(args) -> None:
    import takalaya
    base = takalaya.Archive.open(str(BASE))
    lecteur = g5.LecteurTakalaya(base)
    questions = json.loads(JEU_DEV.read_text(encoding="utf-8"))
    cas = [
        (14, "cohérence des dates", g5.tuteur_dates, g5.RELATIONS_DATES + ("father", "mother", "child")),
        (15, "cohérence des lieux", g5.tuteur_lieux, g5.LIEUX + ("country of citizenship",)),
        (16, "cohérence des types", g5.tuteur_types, None),
        (17, "unicité", g5.tuteur_unicite, tuple(g5.FONCTIONNELLES)),
        (18, "relations inverses", g5.tuteur_inverses, g5.PARENTE),
        (23, "négation", g5.tuteur_negation, None),
        (24, "sources en désaccord", g5.tuteur_sources, None),
        (0, "cohérence combinée", g5.tuteur_coherence, None),
    ]
    resume = {}
    for numero, nom, tuteur, relations in cas:
        if args.cas and numero not in args.cas:
            continue
        t0 = time.time()
        details = {"jeu": "2Wiki dev, faits de preuve écrits (banc canonique8)", "base": str(BASE.name)}
        for moitie in ("mesure", "réglage"):
            exemples = exemples_de_valeur(lecteur, questions, relations, moitie)
            exs = [e for e, _ in exemples]
            m_tu = couverture(tuteur, exs, egal=egal_ensemble)
            m_to = couverture(g5.tuteur_valeurs_par_compte, exs, egal=egal_ensemble)
            plusieurs = [e for e, _ in exemples if len(e.contexte["valeurs"]) >= 2]
            details[moitie] = {"tuteur": m_tu, "témoin par compte": m_to, "comparaison": comparer(tuteur, g5.tuteur_valeurs_par_compte, exemples),
                               "plusieurs valeurs": {"tuteur": couverture(tuteur, plusieurs, egal=egal_ensemble),
                                                     "témoin par compte": couverture(g5.tuteur_valeurs_par_compte, plusieurs, egal=egal_ensemble)}}
            if numero == 17:
                details[moitie]["conflits"] = mesurer_conflits(exemples)
            if numero == 24:
                details[moitie]["désaccords"] = mesurer_desaccords(exemples)
            if numero == 18:
                details[moitie]["vérification par l'inverse"] = mesurer_verification_inverse(lecteur, exemples)
                details[moitie]["non écrit rattrapés"] = mesurer_non_ecrits_inverses(lecteur, questions, moitie)
            if numero == 23:
                details[moitie]["négation"] = mesurer_negation(lecteur, exemples)
            if numero == 14:
                details[moitie]["contradictions sans alternative"] = mesurer_signal_dates(exemples)
        details["durée_s"] = round(time.time() - t0, 1)
        if numero and numero != 23:
            ecrire_mesure("texte", numero, nom, details["mesure"]["tuteur"], details)
        else:
            # le combiné n'a pas de numéro ; la négation côté base (cas 23) va à côté de sa mesure principale, celle de la lecture
            # (`texte-23.json`, écrite par `g5_texte_lecture_lecture.mesurer_cas23`)
            fichier = "texte-g5-coherence-combinee.json" if not numero else "texte-23-valeurs-en-base.json"
            (RACINE_POC / "data" / "mesures" / "tuteurs").mkdir(parents=True, exist_ok=True)
            (RACINE_POC / "data" / "mesures" / "tuteurs" / fichier).write_text(
                json.dumps({"nom": nom, "détails": details}, ensure_ascii=False, indent=1))
        resume[numero] = details
        d = details["mesure"]
        print(f"[{numero}] {nom} ({details['durée_s']} s) : tuteur {d['tuteur']['couverture']} taille {d['tuteur']['taille_liste']['médiane']}"
              f" · témoin {d['témoin par compte']['couverture']} · {d['comparaison']}", flush=True)
    (DOSSIER / "resume_valeurs.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str))


def mesurer_conflits(exemples) -> dict:
    """Le signal de conflit (cas 17) : parmi les faits où il est levé, combien ont une mauvaise valeur en tête (le tuteur d'unicité) ;
    parmi ceux où il ne l'est pas, combien. Un bon signal concentre les erreurs."""
    c = Counter()
    for ex, _ in exemples:
        tu = sorted(g5.tuteur_unicite(ex.contexte), key=lambda o: -o.score)
        faux = not tu or not egal_ensemble(tu[0].valeur, ex.attendu)
        cle = "levé" if g5.conflit(ex.contexte) else "non levé"
        c[cle] += 1
        c[cle + ", faux en tête"] += faux
    return dict(c)


def mesurer_signal_dates(exemples) -> dict:
    """Le signal du cas 14 quand aucune valeur n'échappe à la contradiction : sur combien de faits il est levé, et combien de ces faits ont
    pourtant la bonne valeur en tête (fausse alerte : c'est l'autre fait qui est faux) ; par sorte de contradiction."""
    c = Counter()
    for ex, _ in exemples:
        raisons = g5.contradictions_sans_alternative(ex.contexte)
        if not raisons:
            continue
        to = sorted(g5.tuteur_valeurs_par_compte(ex.contexte), key=lambda o: -o.score)
        juste = bool(to) and egal_ensemble(to[0].valeur, ex.attendu)
        sorte = raisons[0].split(" ")[0] + (" (enfant)" if "enfant" in raisons[0] else " (parent)" if "father" in raisons[0] or "mother" in raisons[0] else "")
        c["signalés"] += 1
        c["signalés, valeur juste en tête"] += juste
        c[f"{sorte} : signalés"] += 1
        c[f"{sorte} : juste en tête"] += juste
    return dict(c)


def mesurer_desaccords(exemples) -> dict:
    """Combien de faits ont des valeurs venues d'articles disjoints, et combien de valeurs ont une provenance (les liens de profil n'en ont
    pas)."""
    c = Counter()
    for ex, _ in exemples:
        c["faits"] += 1
        c["désaccord"] += g5.desaccord(ex.contexte)
        for v in ex.contexte["valeurs"]:
            p = g5.provenance_propre(ex.contexte, v)
            c["valeurs"] += 1
            c["valeurs sans provenance (liens)"] += p is None
            c["valeurs de l'article du sujet"] += p is True
            c["valeurs d'autres articles"] += p is False
            c["justes de l'article du sujet"] += p is True and v["id"] in ex.attendu
            c["justes d'autres articles"] += p is False and v["id"] in ex.attendu
    return dict(c)


def mesurer_verification_inverse(lecteur, exemples) -> dict:
    """La réponse se vérifie par l'inverse (cas 18) : la valeur que le témoin lit en tête est-elle aussi atteinte par deux faits ? Taux de
    justes parmi les confirmées et parmi les non confirmées."""
    c = Counter()
    for ex, _ in exemples:
        ctx = ex.contexte
        if ctx["relation"] not in g5.INVERSES:
            continue
        to = sorted(g5.tuteur_valeurs_par_compte(ctx), key=lambda o: -o.score)
        if not to:
            continue
        inv = g5.valeurs_par_l_inverse(lecteur, ctx["sujets"], ctx["relation"])
        confirme = any(lecteur.meme_chose(to[0].valeur, v) for v in inv)
        juste = to[0].valeur in ex.attendu
        cle = "confirmée" if confirme else ("non confirmée, inverse vide" if not inv else "non confirmée, inverse autre")
        c[cle] += 1
        c[cle + ", juste"] += juste
    return dict(c)


def mesurer_non_ecrits_inverses(lecteur, questions, moitie) -> dict:
    """Les faits de parenté « non écrit » (la base n'a rien pour le sujet dans cette relation) que l'inverse rattrape : la bonne valeur est
    dans la liste du tuteur des inverses. L'objet est jugé par les ids de l'objet de la preuve (`objets` du fichier des valeurs)."""
    c = Counter()
    with open(VALEURS, encoding="utf-8") as f:
        for ligne in f:
            v = json.loads(ligne)
            if (moitie == "réglage") == bool(v["q"] % 2):
                continue
            if v.get("verdict") != "non écrit" or v["relation"] not in g5.INVERSES or not v.get("sujets"):
                continue
            c["non écrit"] += 1
            objets = set(v.get("objets", []))
            if not objets:
                continue
            inv = g5.valeurs_par_l_inverse(lecteur, v["sujets"], v["relation"])
            c["avec objet résolu"] += 1
            c["liste inverse non vide"] += bool(inv)
            c["rattrapés"] += bool(set(inv) & objets)
    return dict(c)


def mesurer_negation(lecteur, exemples) -> dict:
    """Combien de valeurs ont des événements niés, et parmi elles combien sont justes."""
    c = Counter()
    for ex, _ in exemples:
        for v in ex.contexte["valeurs"]:
            evs = v.get("evenements", [])
            nies = [e for e in evs if lecteur.nie(e["id"])]
            c["valeurs"] += 1
            c["valeurs à événement nié"] += bool(nies)
            c["valeurs seulement niées"] += bool(nies) and len(nies) == len(evs) and sum(e["compte"] for e in evs) >= v["compte"]
            c["justes à événement nié"] += bool(nies) and v["id"] in ex.attendu
    return dict(c)


def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("quoi", choices=("valeurs", "comptes", "lecture"))
    p.add_argument("--cas", type=int, nargs="*", default=None)
    args = p.parse_args(argv)
    if args.quoi == "valeurs":
        mesurer_valeurs(args)
    elif args.quoi == "comptes":
        from tuteurs.g5_texte_lecture_lecture import compter_train
        compter_train()
    else:
        from tuteurs.g5_texte_lecture_lecture import mesurer_lecture
        mesurer_lecture(args)


if __name__ == "__main__":
    main()
