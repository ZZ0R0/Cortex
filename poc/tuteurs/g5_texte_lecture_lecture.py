"""Les tuteurs de lecture du groupe G5 (cas 1, 2, 3, 4, 5, 19, 23) : comptes sur le train de 2Wiki, exemples et mesure sur le dev.

    cd poc && ../.venv/bin/python -m tuteurs.g5_texte_lecture_banc comptes     # ~5 min, un processus, le train lu en flux
    cd poc && ../.venv/bin/python -m tuteurs.g5_texte_lecture_banc lecture

Le partage :
- cas 2, 3, 5 (comptes) : les comptes viennent du train de 2Wiki ; tout paragraphe du train dont le titre est aussi un titre de paragraphe
  du dev est sauté (cas 2 et 5 : on ne compte jamais une phrase qu'on mesurera) ; le cas 3 compte des questions, toutes différentes de celles
  du dev (2Wiki tire ses questions de gabarits communs : c'est le gabarit, pas la question, qui est appris) ;
- cas 1, 4, 19 : aucun compte appris ; les attendus viennent de 2Wiki (faits de preuve, titres des paragraphes de preuve) ;
- cas 23 : pas de corrigé dans 2Wiki ; un échantillon de phrases du dev, lu et jugé à la main (fichier `negation.jugements.tsv`).
"""

from __future__ import annotations

import json
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

from tuteurs import Exemple, couverture, ecrire_mesure
from tuteurs import g5_texte_lecture as g5
from tuteurs.g5_texte_lecture_banc import BASE, COMPTES, DOSSIER, JEU_DEV, JEU_TRAIN, VALEURS, lire_jeu_en_flux

RACINE_POC = Path(__file__).resolve().parents[1]


def titres_du_dev() -> set[str]:
    questions = json.loads(JEU_DEV.read_text(encoding="utf-8"))
    return {t for q in questions for t, _ in q["context"]}


def compter_train(limite: int | None = None) -> dict:
    """Les comptes des cas 2, 3, 5 sur le train de 2Wiki, écrits dans `comptes_train.json`.

    Exemple de ce qui est compté : la question « Who directed the film Blind Shaft? » → (director, [who, directed, the, film]) ; la phrase
    « Blind Shaft is a 2003 film directed by Li Yang » du fait (Blind Shaft, director, Li Yang) → (director, [film, directed]) ; la phrase
    « He was born on 12 June 1516 » → (date of birth, style du paragraphe, « J Mois AAAA »).
    """
    from mesures.banc_extracteur import RELATIONS_TAKALAYA, phrase_porteuse
    exclus = titres_du_dev()
    question = g5.Bayes()
    paire = g5.Bayes()
    formats: dict[str, Counter] = defaultdict(Counter)
    vus: set = set()
    c = Counter()
    t0 = time.time()
    for k, q in enumerate(lire_jeu_en_flux(JEU_TRAIN)):
        if limite and k >= limite:
            break
        c["questions"] += 1
        mots_q = g5.mots_de_question(q["question"])
        for r in dict.fromkeys(e[1] for e in q["evidences"]):
            question.ajouter(r, mots_q)
        for s, r, o in q["evidences"]:
            if r not in RELATIONS_TAKALAYA:
                continue
            titre, phrase, _ = phrase_porteuse(q, s, o, r)
            if not phrase:
                c["sans phrase"] += 1
                continue
            if titre in exclus:
                c["paragraphe du dev sauté"] += 1
                continue
            cle = (titre, phrase, r)
            if cle in vus:
                continue
            vus.add(cle)
            c["phrases comptées"] += 1
            paire.ajouter(r, g5.traits_de_paire(phrase, s, o))
            if r in g5.RELATIONS_DATES:
                from mesures.banc_extracteur import date_de_preuve
                d = date_de_preuve(o, annee_seule=True)
                if d is None:
                    continue
                annee = int(d[2:6])
                f = g5.format_de_date(phrase, annee)
                if f is None:
                    continue
                phrases = next((p for t, p in q["context"] if t == titre), [])
                style = g5.style_du_document(phrases, sauf=phrase)
                if style:
                    formats[f"{r}|{style}"][f] += 1      # (relation, style du paragraphe)
                formats[f"{r}|"][f] += 1                 # le repli : la relation seule, toutes les phrases
                formats["*|"][f] += 1                    # le témoin : toutes les relations
        if k % 20000 == 0:
            print(f"{k} questions, {time.time() - t0:.0f} s, {dict(c)}", flush=True)
    sortie = {"question": question.vers_json(), "paire": paire.vers_json(), "formats": {k: dict(v) for k, v in formats.items()},
              "comptes": dict(c), "durée_s": round(time.time() - t0)}
    COMPTES.parent.mkdir(parents=True, exist_ok=True)
    COMPTES.write_text(json.dumps(sortie, ensure_ascii=False))
    print(f"→ {COMPTES} ({dict(c)})")
    return sortie


# ── la mesure ──

def _membre(option, attendu) -> bool:
    return option in attendu


def _ecrire(numero: int, nom: str, tuteur_m: dict, details: dict) -> None:
    ecrire_mesure("texte", numero, nom, tuteur_m, details)
    print(f"[{numero}] {nom} : tuteur {tuteur_m['couverture']} taille {tuteur_m['taille_liste']['médiane']} vide {tuteur_m['liste_vide']:.3f}"
          f" présent {tuteur_m['présent dans la liste']:.3f} · témoin {details.get('témoin', {}).get('couverture')}"
          f" taille {details.get('témoin', {}).get('taille_liste', {}).get('médiane')}", flush=True)


def mesurer_cas3(comptes: dict, questions: list[dict]) -> None:
    """Cas 3 : chaque question du dev ; attendu = les relations de ses faits de preuve (la bonne option est l'une d'elles)."""
    bayes = g5.Bayes.depuis_json(comptes["question"])
    exemples = [Exemple({"question": q["question"], "bayes": bayes}, frozenset(e[1] for e in q["evidences"]), f"2Wiki dev q {k}")
                for k, q in enumerate(questions)]

    def temoin(ctx):
        return [g5.Option(r, p, "comptes") for r, p in ctx["bayes"].rang([])]
    m = couverture(g5.tuteur_relation_question, exemples, egal=_membre)
    t = couverture(temoin, exemples, egal=_membre)
    # toutes les relations demandées dans les k premières (une question compositionnelle en demande deux : director puis mother)
    toutes = Counter()
    par_type = defaultdict(Counter)
    for q, ex in zip(questions, exemples):
        opts = [o.valeur for o in sorted(g5.tuteur_relation_question(ex.contexte), key=lambda o: -o.score)]
        for k in (1, 2, 5):
            toutes[str(k)] += ex.attendu <= set(opts[:k])
        par_type[q["type"]]["n"] += 1
        par_type[q["type"]]["juste à 1"] += bool(opts) and opts[0] in ex.attendu
        par_type[q["type"]]["toutes à 2"] += ex.attendu <= set(opts[:2])
    _ecrire(3, "relation demandée par une question", m, {
        "jeu": "2Wiki dev, 12 576 questions ; comptes : 2Wiki train (167 454 questions)", "témoin": t,
        "témoin (définition)": "toutes les relations du train rangées par fréquence, aucun mot lu",
        "toutes les relations dans les k premières": {k: v / len(exemples) for k, v in toutes.items()},
        "par type de question": {k: dict(v) for k, v in par_type.items()}})


def phrases_des_faits(questions: list[dict]):
    """Pour chaque fait de preuve du dev à relation de la table : (q, f, fait, titre, phrase, mode de lecture), la phrase trouvée par le
    banc (`phrase_porteuse`)."""
    from mesures.banc_extracteur import RELATIONS_TAKALAYA, phrase_porteuse
    for k, q in enumerate(questions):
        for f, (s, r, o) in enumerate(q["evidences"]):
            if r not in RELATIONS_TAKALAYA:
                continue
            titre, phrase, mode = phrase_porteuse(q, s, o, r)
            if phrase:
                yield k, f, (s, r, o), titre, phrase, mode


def mesurer_cas2(comptes: dict, questions: list[dict], lecteur, valeurs: dict) -> None:
    """Cas 2 : chaque phrase du dev qui porte un fait de preuve (une fois par phrase et paire) ; contexte = les deux noms, leur nature
    lue dans la base, la phrase ; attendu = la relation du fait."""
    bayes = g5.Bayes.depuis_json(comptes["paire"])
    vus = set()
    exemples = []
    for k, f, (s, r, o), titre, phrase, mode in phrases_des_faits(questions):
        cle = (titre, phrase, s, o)
        if cle in vus:
            continue
        vus.add(cle)
        v = valeurs.get((k, f), {})
        ns = next((n for n in (lecteur.executeur.nature(i) for i in v.get("sujets") or []) if n), None)
        no = "date" if v.get("est_date") else next((n for n in (lecteur.nature(i) for i in v.get("objets") or []) if n), None)
        exemples.append(Exemple({"bayes": bayes, "phrase": phrase, "sujet": s, "objet": o, "nature_sujet": ns, "nature_objet": no}, r,
                                f"2Wiki dev q {k} f {f} « {phrase[:80]} »"))

    def temoin(ctx):
        return [g5.Option(r, p, "comptes") for r, p in ctx["bayes"].rang([])]

    def types_seuls(ctx):
        permises = g5.relations_permises(ctx["nature_sujet"], ctx["nature_objet"], list(ctx["bayes"].classes))
        return [g5.Option(r, p, "schéma") for r, p in ctx["bayes"].rang([], permises)]

    def mots_seuls(ctx):
        liste = g5.traits_de_paire(ctx["phrase"], ctx["sujet"], ctx["objet"])
        return [g5.Option(r, p, "comptes") for r, p in ctx["bayes"].rang(liste) if p >= g5.SEUIL_LISTE]
    m = couverture(g5.tuteur_relation_paire, exemples)
    natures = Counter((e.contexte["nature_sujet"] or "?", e.contexte["nature_objet"] or "?") for e in exemples)
    par_rel = defaultdict(Counter)
    for ex in exemples:
        opts = sorted(g5.tuteur_relation_paire(ex.contexte), key=lambda o: -o.score)
        par_rel[ex.attendu]["n"] += 1
        par_rel[ex.attendu]["juste à 1"] += bool(opts) and opts[0].valeur == ex.attendu
        par_rel[ex.attendu]["présent"] += any(o.valeur == ex.attendu for o in opts)
    _ecrire(2, "relation entre deux entités lues", m, {
        "jeu": "2Wiki dev, phrases porteuses des faits de preuve (une par phrase et paire)", "témoin": couverture(temoin, exemples),
        "types seuls": couverture(types_seuls, exemples), "mots seuls": couverture(mots_seuls, exemples),
        "natures lues (sujet / objet)": {f"{a} / {b}": n for (a, b), n in natures.most_common(20)},
        "par relation": {k: dict(v) for k, v in sorted(par_rel.items(), key=lambda x: -x[1]["n"])}})


def mesurer_cas5(comptes: dict, questions: list[dict]) -> None:
    """Cas 5 : chaque phrase du dev qui porte un fait de date ; attendu = le format dans lequel la phrase écrit la date."""
    from mesures.banc_extracteur import date_de_preuve
    formats = comptes["formats"]
    vus, exemples = set(), []
    for k, f, (s, r, o), titre, phrase, mode in phrases_des_faits(questions):
        if r not in g5.RELATIONS_DATES or (titre, phrase, r) in vus:
            continue
        vus.add((titre, phrase, r))
        d = date_de_preuve(o, annee_seule=True)
        if d is None:
            continue
        annee, mois, jour = int(d[2:6]), int(d[7:9]), int(d[10:12])
        attendu = g5.format_de_date(phrase, annee)
        if attendu is None:
            continue
        phrases = next((p for t, p in questions[k]["context"] if t == titre), [])
        style = g5.style_du_document(phrases, sauf=phrase)
        precision = 3 if jour else 2 if mois else 1
        exemples.append(Exemple({"comptes": formats, "relation": r, "style": style, "precision": precision}, attendu,
                                f"2Wiki dev q {k} f {f} « {phrase[:80]} »"))

    def temoin(ctx):
        table = ctx["comptes"]["*|"]
        total = sum(table.values())
        return [g5.Option(fm, n / total, "comptes") for fm, n in table.items()]
    m = couverture(g5.tuteur_format_date, exemples)
    avec_style = [e for e in exemples if e.contexte["style"]]
    _ecrire(5, "format d'une date", m, {
        "jeu": "2Wiki dev, phrases porteuses des faits de date", "témoin": couverture(temoin, exemples),
        "témoin (définition)": "tous les formats vus au train, toutes relations, rangés par fréquence",
        "formats attendus": dict(Counter(e.attendu for e in exemples)),
        "avec un style de document": {"exemples": len(avec_style), "tuteur": couverture(g5.tuteur_format_date, avec_style),
                                      "témoin": couverture(temoin, avec_style)},
        "nombres": "non mesuré : 2Wiki n'a aucune relation à valeur numérique hors des dates"})


_VOISINS: dict[int, set[int]] = {}


def voisins_de(base, noeud: int) -> set[int]:
    """Les voisins d'un nœud : les cibles de ses liens de profil et les autres parties de ses événements (2 000 premiers), sans les composés.
    Exemple : `julia (daughter of caesar)` → {caesar, pompey, …}."""
    if noeud in _VOISINS:
        return _VOISINS[noeud]
    v: set[int] = set()
    if not base.is_compound(noeud):
        v |= {c for _, c, n in base.links_typed(noeud) if n > 0 and not base.is_compound(c)}
        for ev in base.occurrences_all(noeud)[:2000]:
            v |= {p for _, p in base.parts(ev) if p != noeud and not base.is_compound(p)}
    _VOISINS[noeud] = v
    return v


def mesurer_cas1(questions: list[dict], lecteur, valeurs: dict) -> None:
    """Cas 1 : la mention d'une entité-pont. Dans un fait (S, r, O) suivi d'un fait (O, r', X), O est écrit dans le paragraphe de S et a son
    propre paragraphe de preuve ; attendu = le nœud de l'article de O (sa clé, `cle_d_article` du titre de preuve) et ses alias.
    Contexte : le texte de O, l'entité S du paragraphe ; candidats = ce que le nom désigne dans la base (résolution, clés homonymes)."""
    from ingestion.entites import cle_d_article, forme_du_titre
    from mesures.banc_extracteur import meme_nom_a_peu_pres
    base, banc = lecteur.base, lecteur.banc
    resoudre = resolveur_simple(base)
    homonymes: dict[str, list[str]] = defaultdict(list)
    for q in questions:
        for t, _ in q["context"]:
            cle = cle_d_article(t)
            if cle not in homonymes[forme_du_titre(t)]:
                homonymes[forme_du_titre(t)].append(cle)
    exemples, vus = [], set()
    for k, q in enumerate(questions):
        ev = q["evidences"]
        titres_preuve = [t for t, _ in q["supporting_facts"]]
        for i, (s, r, o) in enumerate(ev):
            if not any(e[0] == o for e in ev[i + 1:]) or (s, o) in vus:
                continue
            titre_o = next((t for t in titres_preuve if forme_du_titre(t) == forme_du_titre(o)), None) or \
                next((t for t in titres_preuve if meme_nom_a_peu_pres(o, forme_du_titre(t))), None)
            if titre_o is None:
                continue
            gold = base.id(cle_d_article(titre_o))
            if gold is None:
                continue
            vus.add((s, o))
            attendu = frozenset(banc.etendre([gold], base.name(gold)) | {gold})
            candidats = list(dict.fromkeys(banc.resolveur.resoudre(o)[0] +
                                           [i for i in (base.id(c) for c in homonymes.get(forme_du_titre(o), [])) if i is not None] +
                                           [i for i in [base.id(forme_du_titre(o))] if i is not None]))
            sujets = set(valeurs.get((k, i), {}).get("sujets") or [])
            phrases_s = next((p for t, p in q["context"] if forme_du_titre(t) == forme_du_titre(s)), [])
            entites = set(sujets)
            for x in sujets:
                entites |= voisins_de(base, x)
            entites |= {j for _, _, t, j in g5.mentions_de_personnes(phrases_s, resoudre) if forme_du_titre(t) != forme_du_titre(o)}
            entites -= set(candidats)
            forme_o = forme_du_titre(o)
            cles_o = homonymes.get(forme_o, [])
            articles = {c for c in candidats if (base.name(c) or "") in cles_o}
            partagees = {c for c in candidats if (base.name(c) or "") == forme_o and any(cl != forme_o for cl in cles_o)}
            poids = {c: len(base.occurrences_all(c)[:5000]) for c in candidats}
            exemples.append(Exemple({"candidats": candidats, "voisins": {c: voisins_de(base, c) for c in candidats},
                                     "entites_paragraphe": entites, "articles": articles, "formes_partagees": partagees,
                                     "poids": poids, "mention": o}, attendu,
                                    f"2Wiki dev q {k} : « {o} » lu dans l'article de « {s} »"))
    plusieurs = [e for e in exemples if len(e.contexte["candidats"]) >= 2]
    m = couverture(g5.tuteur_mention, exemples, egal=_membre)
    _ecrire(1, "nœud désigné par une mention", m, {
        "jeu": "2Wiki dev, entités-ponts (objet d'un fait, sujet du suivant)", "témoin": couverture(g5.tuteur_mention_temoin, exemples, egal=_membre),
        "témoin (définition)": "les mêmes candidats dans l'ordre de la résolution du banc, sans regarder le paragraphe",
        "plusieurs candidats": {"exemples": len(plusieurs), "tuteur": couverture(g5.tuteur_mention, plusieurs, egal=_membre),
                                "témoin": couverture(g5.tuteur_mention_temoin, plusieurs, egal=_membre)}})


def nom_court(titre: str) -> str | None:
    """Le dernier mot d'un nom de personne tel qu'il s'écrit seul (« Etan Boritzer » → « Boritzer ») ; None pour un titre d'un seul mot."""
    nom = re.sub(r"\s*\([^)]*\)\s*$", "", titre).split(",")[0].strip()
    mots = nom.split()
    if len(mots) < 2 or not mots[-1][:1].isupper() or len(mots[-1]) < 3 or mots[-1].lower() in g5.VIDES or "of" in mots[1:]:
        return None      # « Isabella I of Jerusalem » : le dernier mot est un lieu, pas un nom de famille
    if re.fullmatch(r"[IVXLC]+|\d+\w*", mots[-1]):
        return None
    return mots[-1]


def resolveur_simple(base):
    from ingestion.entites import forme_du_titre
    cache = {}

    def resoudre(texte: str):
        if texte not in cache:
            cache[texte] = base.id(forme_du_titre(texte))
        return cache[texte]
    return resoudre


def mesurer_cas19(questions: list[dict], lecteur) -> list[Exemple]:
    """Cas 19 : dans l'article d'une personne (« Etan Boritzer »), une phrase qui écrit le nom de famille seul (« Boritzer gained … ») ;
    attendu = le nœud de l'article (sa clé) et ses alias. Le témoin : ce que le nom court désigne dans toute la base."""
    from ingestion.entites import cle_d_article
    base, banc = lecteur.base, lecteur.banc
    resoudre = resolveur_simple(base)
    exemples, vus = [], set()
    for k, q in enumerate(questions):
        for titre, phrases in q["context"]:
            if titre in vus:
                continue
            vus.add(titre)
            court = nom_court(titre)
            cle = base.id(cle_d_article(titre))
            if court is None or cle is None or lecteur.executeur.nature(cle) != "person":
                continue
            attendu = frozenset(banc.etendre([cle], base.name(cle)) | {cle})
            globaux = list(dict.fromkeys(banc.resolveur.resoudre(court)[0] + [i for i in [base.id(court.lower())] if i is not None]))
            for j, p in enumerate(phrases[1:], start=1):
                m = re.search(rf"(?<![\w-]){re.escape(court)}(?![\w-])", p)
                if m is None:
                    continue
                mot_avant = re.search(r"([\w.'’-]+)\s*$", p[:m.start()])
                if mot_avant is not None and (mot_avant.group(1)[:1].isupper() or mot_avant.group(1).lower() == "the"):
                    continue      # « actress Vanda Gréville », « Edmond T. Gréville » : le nom court fait partie d'un nom long
                mentions = g5.mentions_de_personnes(phrases[:j], resoudre)
                exemples.append(Exemple({"mention": court, "titre": titre, "titre_id": cle, "mentions": mentions, "globaux": globaux},
                                        attendu, f"2Wiki dev q {k}, article « {titre} », phrase {j} : « {p[:90]} »"))
                break      # une phrase par article
    temoin = lambda ctx: g5.tuteur_meme_nom({**ctx, "titre_id": None, "mentions": []})  # noqa: E731
    recence = lambda ctx: g5.tuteur_meme_nom({**ctx, "titre_d_abord": False})  # noqa: E731
    m = couverture(g5.tuteur_meme_nom, exemples, egal=_membre)
    t = couverture(temoin, exemples, egal=_membre)
    import random
    lus = random.Random(20261102).sample(range(len(exemples)), min(30, len(exemples)))
    with open(DOSSIER / "meme_nom.echantillon.tsv", "w", encoding="utf-8") as f:
        for n in lus:
            f.write(f"{n}\t{exemples[n].provenance}\n")
    _ecrire(19, "même nom dans un document", m, {
        "jeu": "2Wiki dev, articles de personnes, première phrase qui écrit le nom de famille seul (sans prénom ni autre mot à majuscule "
               "devant) ; attendu = la personne de l'article, par construction", "témoin": t,
        "témoin (définition)": "ce que le nom court désigne dans toute la base (résolution du banc), sans le document",
        "variante récence (le nom long le plus récent d'abord, titre compris)": couverture(recence, exemples, egal=_membre),
        "échantillon à lire": str(DOSSIER / "meme_nom.echantillon.tsv")})
    return exemples


def mesurer_cas4(questions: list[dict], lecteur, valeurs: dict) -> None:
    """Cas 4 : une phrase qui porte un fait de preuve dans l'article du sujet sans le nommer (« sujet implicite ») et qui commence par un
    pronom (He, She, His, Her) ; attendu = le nœud du sujet (ses ids étendus)."""
    from ingestion.entites import cle_d_article
    base = lecteur.base
    resoudre = resolveur_simple(base)
    exemples, vus = [], set()
    for k, f, (s, r, o), titre, phrase, mode in phrases_des_faits(questions):
        if mode != "article du sujet, sujet implicite" or (titre, phrase) in vus:
            continue
        premier = re.match(r"\s*([A-Za-z]+)", phrase)
        if premier is None or premier.group(1).lower() not in g5.PRONOMS:
            continue
        sujets = valeurs.get((k, f), {}).get("sujets") or []
        if not sujets:
            continue
        vus.add((titre, phrase))
        phrases = next((p for t, p in questions[k]["context"] if t == titre), [])
        j = phrases.index(phrase) if phrase in phrases else len(phrases)
        mentions = g5.mentions_de_personnes(phrases[:j], resoudre)
        exemples.append(Exemple({"lecteur": lecteur, "pronom": premier.group(1), "titre_id": base.id(cle_d_article(titre)),
                                 "mentions": mentions}, frozenset(sujets), f"2Wiki dev q {k} f {f} « {phrase[:90]} »"))
    temoin = lambda ctx: g5.tuteur_pronom({**ctx, "filtre_genre": False, "sujet_d_abord": False})  # noqa: E731
    sujet_d_abord = lambda ctx: g5.tuteur_pronom({**ctx, "sujet_d_abord": True})  # noqa: E731
    m = couverture(g5.tuteur_pronom, exemples, egal=_membre)
    genres = Counter()
    for ex in exemples:
        g = next((lecteur.genre(i) for i in ex.attendu if lecteur.genre(i)), None)
        attendu = g5.PRONOMS[ex.contexte["pronom"].lower()]
        genres["genre du sujet connu"] += g is not None
        genres["genre accordé au pronom"] += g == attendu
        genres["genre contraire au pronom"] += g is not None and g != attendu
    recent = lambda ctx: g5.tuteur_pronom({**ctx, "sujet_d_abord": False})  # noqa: E731
    lus = exemples_de_pronoms_lus(questions, lecteur)
    details = {
        "jeu": "2Wiki dev, phrases porteuses de faits au sujet implicite qui commencent par un pronom (le référent est toujours le sujet de "
               "l'article, par construction : mesure biaisée en faveur du « sujet d'abord ») ; et un échantillon tiré au hasard, lu à la main",
        "témoin": couverture(temoin, exemples, egal=_membre),
        "témoin (définition)": "les personnes nommées avant dans le paragraphe (et le titre), la plus récente d'abord, sans le genre",
        "variante du plan (genre, la plus récente d'abord)": couverture(recent, exemples, egal=_membre),
        "genres": dict(genres), "exemples": len(exemples)}
    if lus:
        details["échantillon lu"] = {"exemples": len(lus), "tuteur": couverture(g5.tuteur_pronom, lus, egal=_membre),
                                     "variante du plan": couverture(recent, lus, egal=_membre),
                                     "témoin": couverture(temoin, lus, egal=_membre),
                                     "corrigé": dict(Counter(e.provenance.split(" | ")[0] for e in lus))}
    _ecrire(4, "référent d'un pronom", m, details)


def exemples_de_pronoms_lus(questions: list[dict], lecteur) -> list[Exemple]:
    """L'échantillon lu du cas 4 : 40 phrases du dev tirées au hasard (graine 20261102) qui commencent par He / She / His / Her, écrites dans
    `pronoms.echantillon.tsv` avec les phrases qui les précèdent ; le corrigé (`g5_pronoms.jugements.tsv`, à côté de ce fichier) dit pour
    chacune le référent : « sujet » (la personne de l'article), « autre:<nom> », ou « aucun » (aucune personne nommée avant)."""
    import random
    from ingestion.entites import cle_d_article, forme_du_titre
    base = lecteur.base
    resoudre = resolveur_simple(base)
    candidates, vus = [], set()
    for k, q in enumerate(questions):
        for titre, phrases in q["context"]:
            if titre in vus:
                continue
            vus.add(titre)
            for j, p in enumerate(phrases[1:], start=1):
                m = re.match(r"\s*([A-Za-z]+)\b", p)
                if m and m.group(1).lower() in g5.PRONOMS and m.group(1)[0].isupper():
                    candidates.append((k, titre, j))
    echantillon = random.Random(20261102).sample(candidates, 40)
    with open(DOSSIER / "pronoms.echantillon.tsv", "w", encoding="utf-8") as f:
        for n, (k, titre, j) in enumerate(echantillon):
            phrases = next(p for t, p in questions[k]["context"] if t == titre)
            avant = " ".join(" ".join(x.split()) for x in phrases[max(0, j - 2):j])
            f.write(f"{n}\t{titre}\t{avant[-400:]}\t{' '.join(phrases[j].split())}\n")
    chemin = Path(__file__).with_name("g5_pronoms.jugements.tsv")
    if not chemin.exists():
        return []
    juges = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if ligne.strip() and not ligne.startswith("#"):
            n, juge = ligne.split("\t")[:2]
            juges[int(n)] = juge.strip()
    sortie = []
    for n, (k, titre, j) in enumerate(echantillon):
        juge = juges.get(n)
        if juge is None:
            continue
        phrases = next(p for t, p in questions[k]["context"] if t == titre)
        titre_id = base.id(cle_d_article(titre))
        if juge == "sujet":
            attendu = frozenset([titre_id]) if titre_id is not None else frozenset()
        elif juge.startswith("autre:"):
            i = resoudre(juge[6:])
            attendu = frozenset([i]) if i is not None else frozenset()
        else:
            attendu = frozenset()
        pronom = re.match(r"\s*([A-Za-z]+)", phrases[j]).group(1)
        sortie.append(Exemple({"lecteur": lecteur, "pronom": pronom, "titre_id": titre_id,
                               "mentions": g5.mentions_de_personnes(phrases[:j], resoudre)}, attendu,
                              f"{juge.split(':')[0]} | {titre} | {phrases[j][:80]}"))
    return sortie


NEGATION = re.compile(r"\b(not|never|n't|no longer|neither|nor|without)\b", re.I)
DECLENCHEURS_NEGATION = {"born": "date of birth / place of birth", "died": "date of death / place of death", "married": "spouse",
                         "directed": "director", "son of": "father / mother", "daughter of": "father / mother", "buried": "place of burial",
                         "released": "publication date", "composed": "composer", "founded": "founded by / inception",
                         "studied": "educated at", "won": "award received", "father": "father", "mother": "mother"}


def mesurer_cas23(questions: list[dict], lecteur) -> None:
    """Cas 23 : les phrases du dev qui portent un mot de relation ET une négation, la polarité que le tuteur lit, et ce que la base en a
    fait. Le corrigé est un échantillon lu à la main (`negation.jugements.tsv` : phrase, « nie » / « ne nie pas » la relation)."""
    vues, phrases_niees = set(), []
    for k, q in enumerate(questions):
        for titre, phrases in q["context"]:
            for p in phrases:
                if (titre, p) in vues:
                    continue
                vues.add((titre, p))
                if not NEGATION.search(p):
                    continue
                dec = next((d for d in DECLENCHEURS_NEGATION if re.search(rf"\b{d}\b", p, re.I)), None)
                if dec is not None:
                    phrases_niees.append((k, titre, p, dec))
    chemin = DOSSIER / "negation.echantillon.tsv"
    import random
    rnd = random.Random(20261102)
    echantillon = rnd.sample(phrases_niees, min(60, len(phrases_niees)))
    with open(chemin, "w", encoding="utf-8") as f:
        for k, titre, p, dec in echantillon:
            propre = " ".join(p.split())          # une phrase de 2Wiki peut contenir un saut de ligne
            f.write(f"{k}\t{titre}\t{dec}\t{propre}\n")
    jugements_chemin = Path(__file__).with_name("g5_negation.jugements.tsv")
    exemples = []
    if jugements_chemin.exists():
        for ligne in jugements_chemin.read_text(encoding="utf-8").splitlines():
            if not ligne.strip() or ligne.startswith("#"):
                continue
            juge, dec, p = ligne.split("\t")[:3]
            exemples.append(Exemple({"phrase": p, "declencheur": dec}, juge, p[:90]))
    details = {"phrases du dev (uniques)": len(vues), "avec négation et mot de relation": len(phrases_niees),
               "échantillon écrit": str(chemin), "jugés": len(exemples)}
    if exemples:
        temoin = lambda ctx: [g5.Option("positif", 1.0, "état")]  # noqa: E731
        m = couverture(g5.tuteur_polarite, exemples)
        details["témoin"] = couverture(temoin, exemples)
        details["témoin (définition)"] = "ce que fait l'ingestion aujourd'hui sur les relations de 2Wiki : la lecture est toujours positive"
        details["corrigé"] = dict(Counter(e.attendu for e in exemples))
        _ecrire(23, "négation", m, details)
    else:
        print("[23] pas encore de jugements :", details)


def mesurer_lecture(args) -> None:
    import takalaya
    questions = json.loads(JEU_DEV.read_text(encoding="utf-8"))
    cas = set(args.cas or (1, 2, 3, 4, 5, 19, 23))
    comptes = json.loads(COMPTES.read_text(encoding="utf-8")) if cas & {2, 3, 5} else None
    if 3 in cas:
        mesurer_cas3(comptes, questions)
    if 5 in cas:
        mesurer_cas5(comptes, questions)
    if cas & {1, 2, 4, 19, 23}:
        base = takalaya.Archive.open(str(BASE))
        lecteur = g5.LecteurTakalaya(base)
        valeurs = {}
        with open(VALEURS, encoding="utf-8") as f:
            for ligne in f:
                v = json.loads(ligne)
                valeurs[(v["q"], v["f"])] = {k: v.get(k) for k in ("sujets", "objets", "est_date")}
        if 2 in cas:
            mesurer_cas2(comptes, questions, lecteur, valeurs)
        if 1 in cas:
            mesurer_cas1(questions, lecteur, valeurs)
        if 4 in cas:
            mesurer_cas4(questions, lecteur, valeurs)
        if 19 in cas:
            mesurer_cas19(questions, lecteur)
        if 23 in cas:
            mesurer_cas23(questions, lecteur)
