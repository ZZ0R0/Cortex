"""Réglages communs des tests du POC.

L'ingestion (`ingestion/vers_takalaya.py`) rattache les noms propres aux titres d'articles par l'index d'`ingestion/identite.py`, choisi par la
variable d'environnement `CORTEX_IDENTITE` (défaut : l'index de `2wiki-tout` s'il est sur le disque). Un test ne doit pas dépendre de ce qui est
sur le disque : ici, sans identité par défaut (`sans`) ; les tests d'identité (`test_identite.py`) posent leur propre petit index par `avec_index`.
"""
import os

os.environ.setdefault("CORTEX_IDENTITE", "sans")
