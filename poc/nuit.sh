#!/bin/bash
# Enchaîne l'analyse et le comptage typé sans intervention.
#
# L'analyse dure des heures ; le comptage doit démarrer dès qu'elle finit, sinon
# la machine reste inutilisée jusqu'au matin. Le script attend la fin du
# processus d'analyse, vérifie que toutes les parts sont saines, puis construit
# le graphe.
#
#     setsid nohup ./nuit.sh > data/analyse/nuit.log 2>&1 &

cd /home/guts/Documents/Cortex/poc || exit 1
PY=../.venv/bin/python

echo "[$(date '+%H:%M')] attente de la fin de l'analyse"
while pgrep -f "ingerer.py" > /dev/null; do sleep 60; done

PARTS=$(ls data/analyse/wikipedia/*.gz 2>/dev/null | wc -l)
echo "[$(date '+%H:%M')] analyse terminée · $PARTS parts"

# Une part tronquée ferait échouer le comptage au milieu. On les repère avant.
echo "[$(date '+%H:%M')] vérification de l'intégrité"
$PY - <<'EOF'
from pathlib import Path
from cortex import analyse, parallele
parts = parallele.parts_analysees(Path("data/analyse/wikipedia"))
mauvaises = [p for p in parts if not analyse.part_valide(p)]
for p in mauvaises:
    print(f"  corrompue, supprimée : {p.name}")
    p.unlink()
print(f"  {len(parts) - len(mauvaises)} parts saines sur {len(parts)}")
EOF

# Une part manquante ou corrompue laisse un trou dans le corpus : on la refait.
MANQUANTES=$(( 512 - $(ls data/analyse/wikipedia/*.gz 2>/dev/null | wc -l) ))
if [ "$MANQUANTES" -gt 0 ]; then
    echo "[$(date '+%H:%M')] $MANQUANTES parts à refaire"
    $PY ingerer.py --processus 22
fi

echo "[$(date '+%H:%M')] construction du graphe typé"
$PY construire_typé.py

echo "[$(date '+%H:%M')] terminé"
