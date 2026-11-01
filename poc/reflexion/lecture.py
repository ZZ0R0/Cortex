"""La lecture du jeu de la réflexion pour le pilote du plan 4 (`poc/pilote/`) : chaque pas d'une trajectoire devient un exemple de décision.

À quoi ça sert : le pilote (`pilote/etat.py`, `pilote/modele.py`) lit un état fait d'éléments pointables (les nœuds, chacun un vecteur
calculé depuis takalaya : nature, origine, relation, nom en jetons) et choisit une sorte d'action puis ses pointeurs, sous un masque. Le jeu
de la réflexion a la même forme, pour le code : les éléments de la fenêtre (repère, type, nom, rôle, chemin de calque, neuf, calque), le
masque (`permis`), l'action en gabarit + pointeurs. Ce module ne modifie rien du pilote ; il rend des enregistrements qu'un encodeur du
pilote peut lire.

Exemple : `for e in exemples("dev"): …` ; `e["sorte"]` → « op:créer » ; `e["gabarit"]` → « <op> créer $5 appel dans=⟨3⟩ fonction:⟨5⟩ … » ;
`e["pointeurs"]` → [3, 5, 6, 7, 9] (indices dans `e["éléments"]`) ; `e["masque_sortes"]` → un booléen par sorte de `SORTES_DU_PILOTE`.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from code_python.analyseur import RACINE_POC
from reflexion.environnement import SORTES, VERBES

JEU = RACINE_POC / "data" / "jeux" / "reflexion"            # le jeu v1 (PLAN-REFLEXION §10.9)
JEU_V2 = RACINE_POC / "data" / "jeux" / "reflexion-v2"      # le jeu v2 : les familles du §10 et les tâches de recherche (§11)
# une sorte par action, l'opération éclatée par verbe (le pilote choisit d'abord la sorte, puis ses pointeurs) ; GELÉE aux 21 sortes du
# jeu v2 (12 sortes, 10 verbes) : le vocabulaire et les masques du pilote ne bougent pas quand l'environnement gagne des actions
SORTES_DU_PILOTE = tuple([s for s in SORTES[:12] if s != "op"] + [f"op:{v}" for v in VERBES[:10]])
# le jeu v3 (P4, 1ᵉʳ novembre 2026) : les mêmes, puis les sortes et les verbes ajoutés depuis (`noter`, `op:déplacer`), en dernier
SORTES_DU_PILOTE_V3 = SORTES_DU_PILOTE + tuple([s for s in SORTES[12:]] + [f"op:{v}" for v in VERBES[10:]])


def trajectoires(split: str, dossier: Path = JEU):
    """Les trajectoires d'un côté (train, dev, test), une à la fois."""
    with gzip.open(dossier / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
        for ligne in f:
            yield json.loads(ligne)


def sorte_du_pas(pas: dict) -> str:
    """« lire », « rendre », … ou « op:<verbe> » pour une opération."""
    if pas["sorte"] != "op":
        return pas["sorte"]
    return "op:" + pas["action"].split()[1]


def masque_des_sortes(permis: dict, liste: tuple = SORTES_DU_PILOTE_V3) -> list[bool]:
    """Le masque au niveau des sortes (dans l'ordre de `liste` ; ses 21 premières sont celles du v2) : une sorte d'opération est permise
    quand son verbe a au moins un élément permis."""
    sortes = set(permis.get("sortes", []))
    sortie = []
    for s in liste:
        if s.startswith("op:"):
            verbe = s[3:]
            sortie.append("op" in sortes and bool(permis.get(verbe)))
        else:
            sortie.append(s in sortes)
    return sortie


def exemples(split: str, dossier: Path = JEU):
    """Chaque pas de chaque trajectoire, en exemple de décision : la fenêtre (texte), les éléments, le masque des sortes, le masque complet,
    la sorte choisie, le gabarit et les pointeurs ; plus le contexte (tâche, famille, profondeur)."""
    for t in trajectoires(split, dossier):
        for k, pas in enumerate(t["pas"]):
            if "fenêtre" not in pas:
                continue
            yield {"tâche": t["id"], "famille": t["famille"], "pas": k, "profondeur": pas["profondeur"], "fenêtre": pas["fenêtre"],
                   "éléments": pas["éléments"], "masque_sortes": masque_des_sortes(pas["permis"]), "permis": pas["permis"],
                   "sorte": sorte_du_pas(pas), "gabarit": pas["pointée"]["gabarit"], "pointeurs": pas["pointée"]["pointeurs"],
                   "dans_le_masque": pas["dans_le_masque"], "retour": pas["retour"], "issue": t.get("issue")}
