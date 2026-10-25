"""Étape 3.0 — les sources de texte.

Le corpus n'est jamais chargé en entier en mémoire : chaque source est un flux de
documents. Seuls les compteurs survivent (3.0.3).
"""

from __future__ import annotations

import os
import re
from typing import Iterator

# Les trois échelles du POC. On règle les paramètres sur la plus petite qui reste
# représentative, on construit le graphe final sur la plus grande.
SOURCES: dict[str, dict] = {
    # Rodage du pipeline : ~250 k articles, quelques minutes.
    "simple": {
        "jeu": "wikimedia/wikipedia",
        "config": "20231101.simple",
        "description": "Wikipédia en anglais simplifié — vocabulaire restreint, "
                       "sert à vérifier que la chaîne tourne, pas à mesurer.",
    },
    # Réglage des quatre paramètres ouverts (3.1.2, 3.2.3).
    "wikipedia": {
        "jeu": "wikimedia/wikipedia",
        "config": "20231101.en",
        "description": "Wikipédia anglais intégral — ~6,4 M articles. "
                       "Assez petit pour reconstruire le graphe en boucle.",
    },
    # Graphe final, paramètres figés.
    "fineweb-edu": {
        "jeu": "HuggingFaceFW/fineweb-edu",
        "config": "sample-10BT",
        "description": "FineWeb-Edu — filtré sur la qualité éducative. "
                       "Tranches de 10 B tokens ; monter en taille ensuite.",
    },
}


# Attributs de tableau et de mise en page qui survivent dans le champ « texte »
# du jeu wikimedia/wikipedia. On retire le nom **et** sa valeur : `align=left`
# doit disparaître entièrement, sinon `left` reste et pollue une notion réelle.
_ATTRIBUTS = (
    "align|bgcolor|colspan|rowspan|scope|style|class|valign|width|height|"
    "nowrap|cellpadding|cellspacing|border|bordercolor|thumb|frameless|"
    "cellborder|font-size|line-height|text-align|background|color"
)
# Pas de drapeau d'insensibilité à la casse : vérifié sur le corpus, MediaWiki
# écrit ces attributs en minuscules — zéro occurrence en majuscule contre 2 100 en
# minuscules. Le drapeau coûtait 1,8x sur une regex appliquée à 19,6 Go.
_BALISAGE = re.compile(
    rf"""(?x)
    \b(?:{_ATTRIBUTS})\s*=\s*(?:"[^"]*"|'[^']*'|[^\s|\]}}]*)   # attribut = valeur
  | \|-+                                                       # séparateur de ligne
  | \[\[[^\]|]*\|                                              # début de lien interne
  | \b\d+px\b                                                  # tailles d'image
  | \.(?:jpg|jpeg|png|gif|svg|ogg|webm)\b                       # extensions de fichier
    """
)


# Titres de section de Wikipédia. Ce ne sont pas du savoir mais des étiquettes
# de navigation — et elles dominaient le graphe : `also` était la notion la plus
# fréquente, `references` 7e, `link` 28e, `see` 31e. Mesuré dans le corpus :
# 55 319 « References », 37 702 « External links », 21 535 « See also ».
_SECTIONS = re.compile(
    r"(?i)\b(?:See also|External links?|References|Further reading|Notes and references"
    r"|Bibliography|Citations|Sources|Footnotes|Gallery|Notes)\b"
)


def nettoyer_balisage(texte: str) -> str:
    """Retire le balisage de tableau resté dans le texte.

    Constaté à la mesure de l'étape 3.3 : `align` (1,7 M occurrences, 107ᵉ
    notion), `center` (106ᵉ), `style` (161ᵉ), `bgcolor` (344ᵉ) formaient un amas
    soudé dans le graphe. Pire, `right`, `center` et `row` sont de **vrais mots
    anglais** dont le sens s'y trouvait noyé sous leur usage de balisage.

    Le nettoyage retire le nom de l'attribut **et sa valeur** : ne retirer que le
    nom laisserait `left`, `center`, `top` derrière lui, ce qui déplacerait le
    problème au lieu de le régler.
    """
    return _SECTIONS.sub(" ", _BALISAGE.sub(" ", texte))


def flux(source, limite=None, en_flux: bool = False, part=None) -> Iterator[str]:
    """Point d'entrée unique : un nom de source connue, ou un chemin de fichier.

    Permet aux mêmes fonctions de comptage de tourner sur le corpus HuggingFace
    ou sur une tranche exportée, sans les dupliquer.
    """
    if isinstance(source, str) and source in SOURCES:
        return documents(source, limite, en_flux=en_flux, part=part)
    return fichier(source, part)


def taille_source(source: str, limite: int | None = None) -> int | None:
    """Nombre de documents d'une source mise en cache, ou None si inconnu."""
    import datasets

    datasets.logging.set_verbosity_error()
    from datasets import load_dataset

    if source not in SOURCES:
        return None
    spec = SOURCES[source]
    jeu = load_dataset(spec["jeu"], spec["config"], split="train")
    return min(limite, len(jeu)) if limite else len(jeu)


def exporter(source: str, chemin, limite: int | None = None, barre: bool = False) -> int:
    """Écrit une tranche de corpus en texte brut, un document par ligne.

    Deux raisons, aucune n'est du confort :

    1. **Reproductibilité** — deux mesures de vitesse sur des corpus différents
       ne se comparent pas. Le fichier fige la tranche.
    2. **Indépendance à pyarrow** — le lecteur HuggingFace repose sur une
       extension C++ qui ne tourne pas sous tous les interpréteurs. Un fichier
       texte se lit avec la bibliothèque standard.

    Les retours à la ligne internes sont remplacés par des espaces : le
    découpage en mots ne les distingue pas d'un espace, l'information est donc
    intacte pour ce qu'on en fait.
    """
    flot = documents(source, limite, en_flux=False)
    if barre:
        try:
            from tqdm import tqdm

            flot = tqdm(
                flot, total=taille_source(source, limite),
                desc="3.0 export", unit="doc", unit_scale=True,
                bar_format="      {desc:<22} {bar:28} {n_fmt}/{total_fmt} "
                           "{rate_fmt} {elapsed}<{remaining}",
            )
        except ImportError:
            pass

    n = 0
    with open(chemin, "w", encoding="utf-8") as f:
        for texte in flot:
            f.write(nettoyer_balisage(texte).replace("\n", " ").replace("\r", " "))
            f.write("\n")
            n += 1
    return n


def fichier(chemin, part: tuple[int, int] | None = None) -> Iterator[str]:
    """Lit un corpus exporté. Une ligne = un document.

    La tranche est découpée en **plages d'octets**, pas en « une ligne sur n ».
    La seconde méthode oblige chaque travailleur à lire le fichier entier pour en
    jeter la quasi-totalité : l'entrée/sortie est alors multipliée par le nombre
    de lots, ce qui annule le gain de la parallélisation.

    Le fichier est ouvert en binaire pour que `tell()` reste bon marché, et la
    ligne coupée par une frontière revient au lot précédent.
    """
    indice, parts = part if part is not None else (0, 1)
    taille = os.path.getsize(chemin)
    debut = taille * indice // parts
    fin = taille * (indice + 1) // parts
    if debut >= fin:
        return

    with open(chemin, "rb") as f:
        if debut:
            # la ligne coupée par la frontière appartient au lot précédent — mais si la frontière tombe exactement sur un début de
            # ligne (l'octet d'avant est un saut de ligne), rien n'est coupé : jeter une ligne ici la perdait pour tout le monde, et
            # tous les titres du cache d'analyse (`titres[n]`) étaient décalés d'un document à partir de là (constaté le 25 octobre 2026
            # sur les contextes de 2Wiki : 59 % des documents avec le titre de l'article précédent)
            f.seek(debut - 1)
            if f.read(1) != b"\n":
                f.readline()
        while f.tell() < fin:
            ligne = f.readline()
            if not ligne:
                break
            yield ligne.decode("utf-8", "replace")


def documents(
    source: str,
    limite: int | None = None,
    en_flux: bool = True,
    part: tuple[int, int] | None = None,
) -> Iterator[str]:
    """Rend les documents d'une source, un par un.

    `en_flux=True` ne stocke rien sur le disque mais retélécharge à chaque passe.
    Le pipeline fait deux passes (3.1 puis 3.2) : mettre en cache est donc le bon
    choix dès que la source tient sur le disque.

    `part=(i, n)` ne rend que la `i`-ième tranche du corpus sur `n`. Chaque
    processus ouvre ainsi le corpus de son côté et ne lit que sa part — aucun
    document ne transite entre processus, ce qui coûterait plus cher que le
    traitement lui-même.

    La tranche est **contiguë** et non « un document sur n » : sinon chaque
    travailleur lit le corpus entier pour en jeter les 99 %  qui ne le concernent
    pas, et l'entrée/sortie est multipliée par le nombre de processus.
    """
    import datasets

    # Le message « requêtes non authentifiées » est répété par chaque processus
    # et noie les barres de progression. Rien à corriger, juste du bruit.
    datasets.logging.set_verbosity_error()
    from datasets import load_dataset

    if source not in SOURCES:
        raise ValueError(f"source inconnue : {source!r} — connues : {list(SOURCES)}")
    spec = SOURCES[source]

    jeu = load_dataset(
        spec["jeu"], spec["config"], split="train", streaming=en_flux
    )
    indice, parts = part if part is not None else (0, 1)

    if en_flux:
        # En flux, la taille est inconnue : on ne peut que sauter des documents.
        for n, exemple in enumerate(jeu):
            if limite is not None and n >= limite:
                return
            if n % parts == indice:
                yield exemple["text"]
        return

    total = len(jeu) if limite is None else min(limite, len(jeu))
    debut = total * indice // parts
    fin = total * (indice + 1) // parts
    if debut >= fin:
        return
    colonne = jeu.select(range(debut, fin)).with_format(None)
    for exemple in colonne:
        yield exemple["text"]
