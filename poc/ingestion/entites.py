"""Les entités dans l'ingestion : les noms propres comme notions, les pronoms ramenés au sujet de l'article.

À quoi ça sert : l'extracteur du POC (`cortex/extraction.py`) a été réglé pour des notions communes (« chat », « eau ») ; les faits
que demandent les jeux de questions portent sur des entités nommées (« Xawery Żuławski », « Polish-Russian War »). Sans ces deux
règles, la mesure de couverture de la phase 4 montre : « polish », « russian » et « war film » au lieu d'une notion pour le film, et
« He is the son of actress Małgorzata Braunek » qui ne relie Żuławski à rien, parce que « he » n'est pas une notion.

Deux règles, appliquées avant l'extraction, sur la liste de `Mot` :
1. **une suite de noms propres contigus est une seule notion** : « Xawery Żuławski » → le mot `xawery żuławski` (PROPN), qui garde la
   relation grammaticale de sa tête (le dernier mot, ou celui dont le gouverneur est hors de la suite) ;
2. **un pronom sujet ou possessif renvoie au sujet de l'article** : dans le paragraphe « Xawery Żuławski », « he », « she », « it »
   (sujets) et « his », « her », « its » (possessifs) deviennent le mot `xawery żuławski`. C'est la coréférence la plus simple qui
   soit, et dans un article d'encyclopédie elle est juste la plupart du temps ; quand elle est fausse, elle attribue au sujet de
   l'article un fait de quelqu'un d'autre : à mesurer.

Exemple : « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. He is the son of actress Małgorzata Braunek. »
avec le titre « Xawery Żuławski » donne, pour la seconde phrase, `be{agent: xawery żuławski, …}` et le lien `xawery żuławski →identite→
son`, `son →possession→ małgorzata braunek`.
"""

from __future__ import annotations

import re

from cortex.extraction import Mot

PRONOMS_SUJETS = {"he", "she", "it"}
PRONOMS_POSSESSIFS = {"his", "her", "its"}


def _refaire_indices(mots: list[Mot], pris: dict[int, int], formes: dict[int, str], categorie: dict[int, str] | None = None) -> list[Mot]:
    """Recolle la phrase après des fusions : `pris` envoie chaque position absorbée vers la tête de son groupe, `formes` donne la
    forme composée de chaque tête ; les gouverneurs sont redirigés et renumérotés (le même procédé que `fusionner_groupes`)."""
    reindex: dict[int, int] = {}
    suivant = 0
    for i in range(len(mots)):
        if i in pris and pris[i] != i:
            continue
        reindex[i] = suivant
        suivant += 1
    final: list[Mot] = []
    for i, m in enumerate(mots):
        if i in pris and pris[i] != i:
            continue
        g = m.gouverneur
        if g >= 0:
            g = reindex.get(pris.get(g, g), -1)
        final.append(Mot(
            forme=m.forme, base=formes.get(i, m.base), categorie=(categorie or {}).get(i, m.categorie),
            relation=m.relation, gouverneur=g, traits=m.traits, prefixe=m.prefixe,
        ))
    return final


def fusionner_noms_propres(mots: list[Mot]) -> list[Mot]:
    """Une suite de noms propres contigus devient une seule notion.

    Exemple : [the, united(PROPN), states(PROPN), army(PROPN), built, the, dam] → [the, `united states army`, built, the, dam], et
    `built` garde `united states army` comme sujet.
    Ce qu'elle fait : parcourt la phrase ; chaque plage maximale de PROPN consécutifs de longueur ≥ 2 est un groupe ; sa tête est le
    mot de la plage dont le gouverneur est hors de la plage (sinon le dernier) ; la forme est la suite des bases ; puis `_refaire_indices`.
    """
    pris: dict[int, int] = {}
    formes: dict[int, str] = {}
    i = 0
    n = len(mots)
    while i < n:
        if mots[i].categorie != "PROPN":
            i += 1
            continue
        j = i
        while j < n and mots[j].categorie == "PROPN":
            j += 1
        if j - i >= 2:
            plage = range(i, j)
            tete = next((k for k in plage if not (i <= mots[k].gouverneur < j)), j - 1)
            for k in plage:
                pris[k] = tete
            formes[tete] = " ".join(mots[k].base for k in plage if mots[k].base)
        i = j
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes)


def forme_du_titre(titre: str) -> str:
    """Le titre d'un article sous la forme d'une notion : minuscules, sans la parenthèse finale, sans ponctuation d'extrémité.

    Exemple : « Charles Saunders (director) » → `charles saunders` ; « Polish-Russian War (film) » → `polish-russian war`.
    """
    titre = re.sub(r"\s*\([^)]*\)\s*$", "", titre)
    return re.sub(r"\s+", " ", titre).strip().strip(".,;:").lower()


def ramener_pronoms(mots: list[Mot], titre: str | None) -> list[Mot]:
    """Les pronoms « he / she / it » sujets et « his / her / its » possessifs deviennent le sujet de l'article.

    Exemple : avec le titre « Xawery Żuławski », [he(PRON, nsubj), is, the, son, of, …] → [`xawery żuławski`(PROPN, nsubj), is, …].
    Ce qu'elle fait : rien sans titre ; sinon remplace chaque pronom de ces deux listes (sujet : relation nsubj ou nsubjpass ;
    possessif : relation poss) par un `Mot` PROPN de base `forme_du_titre(titre)`, même relation, même gouverneur.
    """
    if not titre:
        return mots
    forme = forme_du_titre(titre)
    if not forme or len(forme) < 3:
        return mots
    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.categorie != "PRON":
            continue
        sujet = m.base in PRONOMS_SUJETS and m.relation in ("nsubj", "nsubjpass")
        possessif = m.base in PRONOMS_POSSESSIFS and m.relation == "poss"
        if sujet or possessif:
            sortie[i] = Mot(forme=m.forme, base=forme, categorie="PROPN", relation=m.relation, gouverneur=m.gouverneur,
                            traits=m.traits, prefixe=m.prefixe)
    return sortie
