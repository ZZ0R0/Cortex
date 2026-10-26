"""La table du banc pour les relations que seul le lecteur V2 apprend (PLAN §8.13) : où le banc cherche, dans la base, le fait d'une
relation hors des 26 de 2Wiki.

À quoi ça sert : `banc_extracteur.RELATIONS_TAKALAYA` dit, pour chaque relation de 2Wiki, quel lien ou quel événement de la base l'écrit
(`director` → `direct{patient: film, agent: X}`) ; une relation absente de la table n'est jugée que par le critère générique du banc de
MuSiQue (« relié non typé » : un lien quelconque relie le sujet et l'objet). Le lecteur V2 écrit 74 relations nouvelles, chacune sous son
rôle (`regles/lecteur_paragraphe.ROLES_V2`) ; cette table les rend jugeables comme typées — « écrit juste » si le rôle attendu relie le
sujet à l'objet, « écrit faux » s'il le relie à un autre objet.

Exemple : « contains the administrative territorial entity » → `dict(liens=["contient"], evenements=[])` : le fait (Clark County,
contains…, Mesquite) est écrit juste si la base a `clark county nevada →contient→ mesquite` ; « cast member » → l'événement
`star{patient: film, agent: acteur}`.

Ce qu'il fait : `table_v2()` construit les entrées depuis `ROLES_V2` (un lien → son rôle ; un événement → son verbe et ses rôles ; une
relation de date → `date=True`) ; `inscrire(table)` les ajoute à `RELATIONS_TAKALAYA` (sans toucher aux relations déjà présentes, dont
occupation) et rend les noms ajoutés ; `FAMILLE_V2` est le nom de leur famille dans le rapport.
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

FAMILLE_V2 = "relations apprises (V2)"


def table_v2() -> dict[str, dict]:
    """Les entrées de la table du banc pour les relations de `ROLES_V2` (voir l'en-tête). Exemple : « point in time » →
    {"liens": ["moment"], "evenements": [], "date": True}."""
    from ingestion.lecteur_paragraphe import RELATIONS_V2_DATE
    from ingestion.regles.lecteur_paragraphe import ROLES_V2
    sortie = {}
    for relation, sorte in ROLES_V2.items():
        if sorte[0] == "evenement":
            _, verbe, role_sujet, role_objet = sorte
            entree = dict(liens=[], evenements=[(verbe, {role_sujet}, {role_objet})])
        else:
            entree = dict(liens=[sorte[1]], evenements=[])
        if relation in RELATIONS_V2_DATE:
            entree["date"] = True
        sortie[relation] = entree
    return sortie


def inscrire(table: dict[str, dict]) -> set[str]:
    """Ajoute à `table` (la `RELATIONS_TAKALAYA` du banc) les relations de `table_v2()` qu'elle n'a pas ; rend leurs noms. Exemple : 74
    noms, dont « located in the administrative territorial entity » ; « occupation », déjà là, n'est pas changée."""
    ajoutees = set()
    for relation, entree in table_v2().items():
        if relation not in table:
            table[relation] = entree
            ajoutees.add(relation)
    return ajoutees
