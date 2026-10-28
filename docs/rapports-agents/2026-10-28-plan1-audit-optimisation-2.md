# Second audit d'optimisation (plan 1) — ce que le premier audit a manqué

État : **en cours** (28 octobre 2026, 02 h). Lecture seule : aucun fichier des dépôts modifié sauf ce rapport ; la carte graphique
n'est pas utilisée pour du calcul (lectures `nvidia-smi` seulement). Copie de travail : `/tmp/claude-1000/-home-zyx-Documents-Cortex/
32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/opti2/`.

Charge de la machine pendant l'audit (`uptime`, sur 80 fils) : 20 à 35 (d'autres agents entraînent, ingèrent et testent).

## Premiers relevés (bruts, à compléter)

- Carte : pendant l'entraînement d'interaction en cours (monde B, `--compiler`) : 234 à 249 W sur 300 W permis, SM 100 %, 2 842 MHz,
  68 °C ; aucune raison de bridage active (« SW Power Cap » cumulé 0,29 s depuis le démarrage). La limite de 300 W n'est pas atteinte.
- PCIe : 13 à 97 Mo/s reçus pendant l'entraînement, sur ~12 000 Mo/s utiles en gen 3 x16.
- Processeur : HPE ProLiant ML350 Gen10, pas de pilote cpufreq (fréquence gérée par le microprogramme HPE), turbo actif (2,4 à 3,07 GHz
  sous charge, 2,94 GHz sur un cœur seul pendant que les autres travaillent).
- Mémoire : 18 Go de swap occupés au moment de la mesure, swap sur le même disque que les données.
- NUMA : 2 nœuds de 32 Go, `numa_balancing=1`, `numactl` non installé.
