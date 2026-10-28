#!/usr/bin/env python3
"""Les entités de départ d'une question, sans le contexte de 2Wiki (PLAN-INTELLECT §7.4, décision du 25 octobre 2026 au soir).

    cd poc && ../.venv/bin/python intellect/depart.py --base data/takalaya/2wiki-contextes.rkyv --jeu data/jeux/2wiki/dev.json
    cd poc && ../.venv/bin/python intellect/depart.py --base data/takalaya/2wiki-contextes.rkyv "Which film came out first, Aanaval Mothiram or Heroes Of The Street?"

À quoi ça sert : le marcheur appris (`intellect/marcheur.py`) part d'une entité de la question. Sa classe `Depart` cherche dans la question les
**titres des paragraphes de contexte** que le jeu 2Wiki fournit avec chaque question — une béquille : une question posée à la main n'a
pas de liste de titres. Ce module trouve les entités dans le texte de la question seul, et mesure l'accord avec la méthode par titres.

Les trois pistes, mesurées séparément (`--methode casse|base|spacy|combinee`) :
1. `decouper_par_la_casse` : les suites de mots en majuscule initiale. 2Wiki écrit chaque mot d'une entité en casse de titre (« Heroes Of
   The Street », « The Raven'S Dance », « 3Rd Prince Of Wagram ») et les mots de la question en minuscules (« the director of film »,
   « or », « and ») ; le possessif ajouté par le gabarit est « 's » avec un s minuscule (« Lothair Ii's mother », « Blanche Of Portugal
   (1259–1321)'s ») alors qu'un « 'S » majuscule est dans le titre (« Adam'S Rib »). Une suite s'arrête donc sur un mot en minuscule
   ou sur un « 's » final ; une parenthèse ou un nombre la continue (« (1950 Film) », « 3 Dots »).
2. `decouper_par_la_base` : les plus longues fenêtres de mots qui sont une notion de la base (`base.id(forme_du_titre(fenêtre))`), sans
   tenir compte de la casse, en refusant les fenêtres qui commencent ou finissent par un mot de la question (`MOTS_OUTILS` : « film »,
   « director », « mother »… sont des notions de la base mais jamais une entité de départ).
3. `decouper_par_spacy` : les noms propres de l'analyse spaCy (`cortex.analyse`), fusionnés par `ingestion.entites.fusionner_noms_propres`
   (la même règle que l'ingestion : « xawery żuławski » est un mot).
`entites_de_la_question` les combine : la casse d'abord ; sans aucun groupe en casse de titre (une question écrite à la main, en
minuscules), spaCy puis la base. (Redécouper par la base un groupe non résolu a été mesuré : ça fait baisser l'accord, voir la fonction.)
Chaque texte est résolu en notion par le `Resolveur` de `mesures/couverture.py` (la forme du titre, puis les lemmes), comme `Depart`.

Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → `[("Polish-Russian War (Film)", 3012)]` ;
« Which film came out first, Aanaval Mothiram or Heroes Of The Street? » → `[("Aanaval Mothiram", 517), ("Heroes Of The Street", 9280)]` ;
« Who is Blanche Of Portugal (1259–1321)'s paternal grandmother? » → `[("Blanche Of Portugal (1259–1321)", 41)]`.

La mesure (`mesurer`) : sur chaque question du jeu, les ids des entités trouvées contre ceux de la méthode par titres (`Depart.entites`
avec le contexte) : égalité exacte, toutes les entités des titres retrouvées, une entité en trop, une entité manquante ; par type de
question ; les désaccords les plus fréquents en clair ; le temps par question.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from ingestion.entites import forme_du_titre, fusionner_noms_propres  # noqa: E402

PARENTHESE_FINALE = re.compile(r"\s*\([^)]*\)\s*$")
CONTRACTION_EN_CASSE_DE_TITRE = re.compile(r"(\w['’])([A-Z])(?=[a-z]*(?:\s|$|[,:?!]))")   # « Couldn'T », « You'Re », « I'Ll », « Don'T »

# le premier mot d'une question : jamais une entité, même en majuscule
MOTS_DE_QUESTION = frozenset({"who", "which", "what", "where", "when", "are", "do", "did", "was", "were", "is", "does", "why", "how", "whose"})

# les mots des gabarits de 2Wiki (et les mots-outils usuels) : une fenêtre qui commence ou finit par l'un d'eux n'est pas une entité.
# Beaucoup sont des notions de la base (« film », « director », « mother ») : c'est pour cela qu'il faut les nommer.
MOTS_OUTILS = frozenset("""
the of film films movie movies is or and was born has father mother place country first and same from who earlier did died later birth
death both paternal maternal released die grandfather grandmother nationality song husband wife out performer came older younger
directors more whose in located date recently have composer at spouse burial does work than other father-in-law mother-in-law that study
lived longer award share graduate originate founder birthday album child uncle magazine cause got published bands company sibling-in-law
are established received earned founded won one as child-in-law stepmother creator producer university villages editor grandchild
school aunt mountains presenter schools rivers stepfather opened scope profession high teacher museum airports businesses stations marry
a an band to singer stepchild member wider which go prison manufactured lead guitarist keyboardist producers churches detained lakes
co-husband universities also buildings formed drummer islands married sibling vocalist joined played with had magazines left after
three albums leader museums fiddler trumpeter by for on his her their its this these those it he she they be been being
""".split()) | MOTS_DE_QUESTION

DETERMINANTS = frozenset({"the", "a", "an"})   # un titre peut commencer par un déterminant : « The Mask of Fu Manchu », « A Self Made Hero »

LONGUEUR_MAX_FENETRE = 8   # mots : « Siemowit Iii, Duke Of Masovia » en fait 5 ; aucun titre du jeu n'en a plus de 8 utiles


# ───────────────────────────── 1. le découpage par la casse ─────────────────────────────

def _mot_d_entite(mot: str, groupe_ouvert: bool = False) -> bool:
    """Un mot qui peut appartenir à une entité en casse de titre : son premier caractère alphanumérique est une majuscule ou un chiffre
    (« Heroes », « (1950 », « 3Rd », « 'N' », « $1,000,000 », « '56 », « ʻAhomeʻE »), ou il n'a aucun caractère alphanumérique (« – »,
    « & », « ± », « ! ») et une suite est ouverte — un signe seul ne commence pas une entité.

    Exemple : « Heroes » → vrai ; « & » avec une suite ouverte → vrai, sans → faux ; « director » → faux ; « 's » → faux.
    """
    if not mot:
        return False
    # « ʻ » (U+02BB, dans « ʻAhomeʻE ») est une lettre pour Python mais n'a pas de casse : on cherche la première lettre à casse ou chiffre
    premier = next((c for c in mot if c.isdigit() or c.isupper() or c.islower()), None)
    if premier is None:
        return groupe_ouvert
    return premier.isupper() or premier.isdigit()


def decouper_par_la_casse(question: str) -> list[str]:
    """Les suites de mots en majuscule initiale, dans l'ordre : les entités d'une question de 2Wiki.

    Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → [« Polish-Russian War (Film) »] ;
    « Which film came out first, Aanaval Mothiram or Heroes Of The Street? » → [« Aanaval Mothiram », « Heroes Of The Street »] ;
    « Who is Blanche Of Portugal (1259–1321)'s paternal grandmother? » → [« Blanche Of Portugal (1259–1321) »] ;
    « Where did Coulson Wallop's father study? » → [« Coulson Wallop »].
    Ce qu'elle fait : parcourt les mots (séparés par des blancs) ; le premier mot est sauté s'il est un mot de question ; un mot d'entité
    (`_mot_d_entite` : majuscule ou chiffre en tête, ou un signe seul dans une suite ouverte : « Ingrid – Die Geschichte Eines
    Fotomodells », « Plunkett & Macleane ») prolonge la suite courante, tout autre mot la ferme ; un mot qui finit par « 's » (s minuscule : le possessif du
    gabarit) ou par « ' » (« Jones' father ») ferme la suite après avoir perdu ce suffixe, sauf si le mot suivant est un mot d'entité
    (« The Daltons' Women », « Rock 'N' Roll Revue » restent entiers) ; les virgules, points d'interrogation et
    deux-points qui terminent une suite tombent (« Heart Of Stone (1950 Film), » → sans la virgule ; « Trieste Mia!, » garde son « ! »,
    qui est dans le titre). Une virgule entre deux mots d'entité reste (« Siemowit Iii, Duke Of Masovia »).
    """
    mots = re.sub(r"\s+", " ", question.strip()).rstrip("?").split(" ")
    if mots and mots[0].lower().strip(",") in MOTS_DE_QUESTION:
        mots = mots[1:]
    groupes: list[str] = []
    courant: list[str] = []

    def fermer() -> None:
        if courant:
            texte = " ".join(courant).strip(" ,:;?")
            if texte and any(c.isalnum() for c in texte):
                groupes.append(texte)
        courant.clear()

    for k, mot in enumerate(mots):
        if not _mot_d_entite(mot, bool(courant)):
            fermer()
            continue
        possessif = re.search(r"(?:'s|’s|'|’)[,:?]*$", mot)
        suivant_est_entite = k + 1 < len(mots) and _mot_d_entite(mots[k + 1])
        cite = mot[0] in "'’"        # « 'Arkansaw' » : un mot entre apostrophes garde la sienne
        if possessif and not suivant_est_entite and not cite:      # « Wallop's father », « (1259–1321)'s paternal » ferment ; « Daltons' Women », « 'N' Roll » non
            courant.append(mot[:possessif.start()])
            fermer()
            continue
        courant.append(mot)
    fermer()
    return groupes


# ───────────────────────────── 2. le découpage par la base ─────────────────────────────

def _mots_de_la_question(question: str) -> list[str]:
    """Les mots d'une question pour les fenêtres : séparés par des blancs, sans les parenthèses finales ni le possessif, sans la ponctuation
    d'extrémité ; la casse est gardée pour le texte rendu.

    Exemple : « Who is Blanche Of Portugal (1259–1321)'s paternal grandmother? » → [Who, is, Blanche, Of, Portugal, (1259–1321), paternal,
    grandmother].
    """
    q = re.sub(r"\s+", " ", question.strip())
    q = re.sub(r"(?<=\S)(?:'s|’s)(?=\s|$|[,?])", "", q)        # le possessif ; « Adam'S Rib » n'a pas de blanc après « 'S »
    return [m.strip(",;:?!") or m for m in q.split(" ") if m.strip(",;:?!")]


def decouper_par_la_base(question: str, base, mots_outils: frozenset[str] = MOTS_OUTILS) -> list[str]:
    """Les plus longues fenêtres de mots qui sont une notion de la base, sans recouvrement, dans l'ordre de la question.

    Exemple : « Which film came out first, Aanaval Mothiram or Heroes Of The Street? », avec « aanaval mothiram » et « heroes of the
    street » dans la base → [« Aanaval Mothiram », « Heroes Of The Street »] ; « film » est aussi une notion mais c'est un mot-outil.
    Ce qu'elle fait : toutes les fenêtres de 1 à `LONGUEUR_MAX_FENETRE` mots, les plus longues d'abord ; une fenêtre est gardée si elle ne
    commence ni ne finit par un mot de `mots_outils` (en minuscules ; un déterminant en tête d'une fenêtre d'au moins deux mots est
    permis : « The Mask Of Fu Manchu »), si `base.id(forme_du_titre(fenêtre))` existe, et si elle ne recouvre
    pas une fenêtre déjà prise. Une fenêtre d'un seul mot n'est gardée que s'il commence par une majuscule ou un chiffre (« Mutnofret »,
    « Phoolwari ») : un nom commun seul n'est pas un départ.
    """
    mots = _mots_de_la_question(question)
    n = len(mots)
    candidats: list[tuple[int, int]] = []
    for taille in range(min(LONGUEUR_MAX_FENETRE, n), 0, -1):
        for debut in range(0, n - taille + 1):
            fin = debut + taille
            premier, dernier = mots[debut], mots[fin - 1]
            if dernier.lower() in mots_outils:
                continue
            if premier.lower() in mots_outils and not (taille >= 2 and premier.lower() in DETERMINANTS):
                continue                      # « The Mask Of Fu Manchu » commence par un déterminant : permis ; « film Blind Shaft » non
            if taille == 1 and not (premier[0].isupper() or premier[0].isdigit()):
                continue
            if debut == 0 and premier.lower() in MOTS_DE_QUESTION:
                continue
            forme = forme_du_titre(" ".join(mots[debut:fin]))
            if forme and base.id(forme) is not None:
                candidats.append((debut, fin))
    pris: list[tuple[int, int]] = []
    for debut, fin in candidats:            # déjà triés : les plus longues d'abord, puis par position
        if all(fin <= d or debut >= f for d, f in pris):
            pris.append((debut, fin))
    return [" ".join(mots[d:f]) for d, f in sorted(pris)]


# ───────────────────────────── 3. le découpage par spaCy ─────────────────────────────

def decouper_par_spacy(question: str) -> list[str]:
    """Les noms propres de la question selon spaCy, fusionnés comme à l'ingestion.

    Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → [« polish russian war »] (la forme fusionnée est
    en minuscules : c'est `Mot.base`, celle que l'ingestion pose dans takalaya).
    Ce qu'elle fait : `cortex.analyse.analyser` sur la question sans sa parenthèse finale ni son possessif, `fusionner_noms_propres`, puis
    chaque mot de catégorie PROPN est une entité (sa `base` : la suite des bases du groupe fusionné).
    """
    from cortex.analyse import analyser
    texte = " ".join(_mots_de_la_question(question))
    mots = next(iter(analyser([texte])), [])
    mots = fusionner_noms_propres(mots)
    return [m.base for m in mots if m.categorie == "PROPN" and m.base and m.base not in MOTS_OUTILS]


# ───────────────────────────── 4. la résolution et la combinaison ─────────────────────────────

def resoudre_textes(textes: list[str], resolveur) -> list[tuple[str, int | None]]:
    """Chaque texte → (texte, id de la notion ou None), par `Resolveur.resoudre` (la forme du titre, puis les lemmes) — la même règle que
    `Depart.entites` du marcheur ; un texte non trouvé qui porte une contraction en casse de titre (« Couldn'T ») est réessayé en « Couldn't ».

    Exemple : [« Polish-Russian War (Film) »] → [(« Polish-Russian War (Film) », 3012)] si « polish russian war » est une notion.
    """
    out: list[tuple[str, int | None]] = []
    for t in textes:
        ids, _ = resolveur.resoudre(t.strip(" .?,"))
        if not ids and CONTRACTION_EN_CASSE_DE_TITRE.search(t):
            # « Couldn'T Be Fairer », « You'Re », « I'Ll » : 2Wiki met la lettre après l'apostrophe en majuscule, l'analyse ne la reconnaît
            # plus ; on réessaie avec « Couldn't », la graphie du titre
            ids, _ = resolveur.resoudre(CONTRACTION_EN_CASSE_DE_TITRE.sub(lambda m: m.group(1) + m.group(2).lower(), t).strip(" .?,"))
        out.append((t, ids[0] if ids else None))
    return out


def entites_de_la_question(question: str, base, resolveur, methode: str = "combinee") -> list[tuple[str, int | None]]:
    """Les entités de départ d'une question, à partir de son texte seul : [(texte tel qu'écrit, id de la notion ou None)], dans l'ordre.

    Exemple : « Which film came out first, Aanaval Mothiram or Heroes Of The Street? » → [(« Aanaval Mothiram », 517), (« Heroes Of The
    Street », 9280)] ; « Where did Coulson Wallop's father study? » → [(« Coulson Wallop », 77)].
    Ce qu'elle fait, méthode « combinee » : les groupes en casse de titre (`decouper_par_la_casse`), résolus ; un groupe que le résolveur
    ne trouve pas reste avec None — le redécouper en fenêtres de la base a été mesuré et retiré (« Red 2 (Film) », absent de la base,
    devenait « Red » : l'accord avec la méthode par titres passait de 98,8 à 96,2 %) ; sans aucun groupe en casse de titre (une question
    écrite en minuscules), les noms propres de spaCy, puis à défaut les fenêtres de la base sur toute la question. Les autres méthodes
    (« casse », « base », « spacy ») appliquent un seul découpage, pour la mesure.
    """
    if methode == "casse":
        return resoudre_textes(decouper_par_la_casse(question), resolveur)
    if methode == "base":
        return resoudre_textes(decouper_par_la_base(question, base), resolveur)
    if methode == "spacy":
        return resoudre_textes(decouper_par_spacy(question), resolveur)
    if methode != "combinee":
        raise ValueError(f"méthode inconnue : {methode}")

    groupes = decouper_par_la_casse(question)
    if not groupes:
        groupes = decouper_par_spacy(question) or decouper_par_la_base(question, base)
    return resoudre_textes(groupes, resolveur)


# ───────────────────────────── 5. la mesure contre la méthode par titres ─────────────────────────────

def ids_de(entites: list[tuple[str, int | None]]) -> tuple:
    return tuple(i for _, i in entites)


def mesurer(questions: list[dict], base, methode: str, limite: int | None = None) -> dict:
    """Compare les entités trouvées sans contexte à celles de la méthode par titres (`marcheur.Depart`), sur les ids.

    Exemple de sortie : {"total": 12576, "exact": 0.97, "contient": 0.98, "en_trop": 0.01, "manquant": 0.02, "par_type": {...},
    "desaccords": [[nombre, type, question, titres, sans_contexte], ...], "temps_par_question_ms": 1.9, "temps_titres_ms": 0.8}.
    « exact » : les tuples d'ids sont égaux ; « contient » : tous les ids de la méthode par titres sont dans les nôtres ; « en_trop » : au
    moins un id de plus ; « manquant » : au moins un id des titres absent ; « ordre » : mêmes ids, ordre différent. Deux résolveurs
    séparés, pour que le cache de l'un ne fausse pas le temps de l'autre.
    """
    from intellect.marcheur import Depart
    from mesures.couverture import Resolveur
    depart = Depart(base)
    resolveur = Resolveur(base, souple=False)
    if limite:
        questions = questions[:limite]
    comptes: dict[str, Counter] = {}
    desaccords: Counter = Counter()
    exemples: dict[tuple, dict] = {}
    temps_titres = temps_sans = 0.0
    for q in questions:
        t0 = time.perf_counter()
        par_titres = depart.entites(q["question"], q["context"])
        t1 = time.perf_counter()
        sans = entites_de_la_question(q["question"], base, resolveur, methode)
        t2 = time.perf_counter()
        temps_titres += t1 - t0
        temps_sans += t2 - t1
        a, b = ids_de(par_titres), ids_de(sans)
        c = comptes.setdefault(q["type"], Counter())
        c["total"] += 1
        if a == b:
            c["exact"] += 1
        else:
            if set(a) == set(b):
                c["ordre"] += 1
            if set(a) <= set(b):
                c["contient"] += 1
            if set(b) - set(a):
                c["en_trop"] += 1
            if set(a) - set(b):
                c["manquant"] += 1
            # la cause en clair : les textes des deux côtés, sans les ids
            cle = (q["type"], tuple(t for t, _ in par_titres), tuple(t for t, _ in sans))
            squelette = (q["type"], tuple(sorted(set(t for t, _ in par_titres) - set(t for t, _ in sans))),
                         tuple(sorted(set(t for t, _ in sans) - set(t for t, _ in par_titres))))
            desaccords[squelette] += 1
            exemples.setdefault(squelette, {"question": q["question"], "titres": [list(e) for e in par_titres], "sans_contexte": [list(e) for e in sans]})
        if a == b:
            c["contient"] += 1
    total = Counter()
    for c in comptes.values():
        total.update(c)

    def taux(c: Counter) -> dict:
        n = c["total"] or 1
        return {k: round(c[k] / n, 4) for k in ("exact", "contient", "en_trop", "manquant", "ordre")} | {"total": c["total"]}

    return {
        "methode": methode,
        "total": total["total"],
        **{k: v for k, v in taux(total).items() if k != "total"},
        "par_type": {t: taux(c) for t, c in sorted(comptes.items())},
        "temps_par_question_ms": round(1000 * temps_sans / max(1, total["total"]), 3),
        "temps_titres_ms": round(1000 * temps_titres / max(1, total["total"]), 3),
        "desaccords": [{"nombre": n, "type": s[0], "titres_seuls": list(s[1]), "sans_contexte_seuls": list(s[2]), **exemples[s]}
                       for s, n in desaccords.most_common(30)],
    }


def imprimer(rapport: dict) -> None:
    print(f"méthode {rapport['methode']} — {rapport['total']} questions ; exact {100 * rapport['exact']:.1f} % ; contient {100 * rapport['contient']:.1f} % ; "
          f"en trop {100 * rapport['en_trop']:.1f} % ; manquant {100 * rapport['manquant']:.1f} % ; ordre {100 * rapport['ordre']:.1f} % ; "
          f"{rapport['temps_par_question_ms']} ms/question (titres : {rapport['temps_titres_ms']} ms)")
    for t, c in rapport["par_type"].items():
        print(f"  {t:20s} {c['total']:6d}  exact {100 * c['exact']:5.1f} %  contient {100 * c['contient']:5.1f} %  en trop {100 * c['en_trop']:4.1f} %  manquant {100 * c['manquant']:4.1f} %")
    print("désaccords les plus fréquents (titres seuls → sans contexte seuls) :")
    for d in rapport["desaccords"]:
        print(f"  {d['nombre']:4d} {d['type']:18s} {d['titres_seuls']} → {d['sans_contexte_seuls']}")
        print(f"       {d['question']}")
        print(f"       titres : {d['titres']} ; sans contexte : {d['sans_contexte']}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, help="le jeu de questions (dev.json) : mesure contre la méthode par titres")
    p.add_argument("--methode", default="combinee", choices=["casse", "base", "spacy", "combinee", "toutes"])
    p.add_argument("--limite", type=int)
    p.add_argument("--sortie", type=Path, help="le rapport JSON (défaut : <jeu>.depart.<methode>.json)")
    p.add_argument("questions", nargs="*")
    args = p.parse_args()
    import takalaya
    from mesures.couverture import Resolveur
    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(args.base))
    if args.questions:
        resolveur = Resolveur(base, souple=False)
        for q in args.questions:
            for m in (["casse", "base", "spacy", "combinee"] if args.methode == "toutes" else [args.methode]):
                print(f"{m:9s} {entites_de_la_question(q, base, resolveur, m)}")
        return
    questions = json.loads(args.jeu.read_text())
    for m in (["casse", "base", "spacy", "combinee"] if args.methode == "toutes" else [args.methode]):
        rapport = mesurer(questions, base, m, args.limite)
        imprimer(rapport)
        sortie = args.sortie or args.jeu.with_name(f"{args.jeu.name}.depart.{m}.json")
        sortie.write_text(json.dumps(rapport, ensure_ascii=False, indent=1))
        print(f"→ {sortie}")


if __name__ == "__main__":
    main()
