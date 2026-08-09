"""Cortex — POC V1 d'une architecture d'IA à couches segmentées.

Les modules suivent les étapes de SPEC-POC.md :

    corpus    3.0   les sources de texte
    tokenize  3.1   normalisation, filtrage, lemmatisation
    nodes     3.1   la liste des nœuds
    edges     3.2   le comptage des arêtes et le PMI
    graph     ---   stockage, lecture humaine, édition
"""

__all__ = ["corpus", "tokenize", "nodes", "edges", "graph"]
