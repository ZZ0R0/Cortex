"""Les règles d'extraction par relation : un module par famille de relations (parenté, lieux, nationalité…).

À quoi ça sert : chaque module de ce dossier définit une fonction `regle(mots, titre) -> (evenements, liens)` et l'inscrit par
`vers_takalaya.inscrire_regle(regle)` à l'import. Ce fichier importe tous les modules du dossier, pour que déposer un fichier ici
suffise à brancher une règle (voir `REGLES_RELATIONS` dans `vers_takalaya.py` pour le format exact).
"""

from __future__ import annotations

import importlib
import pkgutil

for module in pkgutil.iter_modules(__path__):
    importlib.import_module(f"{__name__}.{module.name}")
