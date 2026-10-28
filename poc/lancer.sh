#!/usr/bin/env bash
# Lance une commande de Cortex avec les réglages d'exécution du second audit d'optimisation (§1.3, §1.4, §1.8) :
#
#   - jemalloc à la place du malloc de la glibc (LD_PRELOAD) : Takalaya.load −14 %, save −20 % (audit §1.4), base identique
#     octet pour octet (vérifié par cmp sur 2wiki-contextes, rapport docs/rapports-agents/2026-10-28-plan1-correctifs-audit-2.md) ;
#   - un fil de calcul pour numpy / torch / MKL (OMP_NUM_THREADS=1, OPENBLAS_NUM_THREADS=1, MKL_NUM_THREADS=1) : OpenBLAS lance sinon
#     64 fils par processus, qui tournent à vide (4,8 s de processeur par import numpy) ;
#   - sur demande, le processus fixé à un nœud NUMA (ses fils et sa mémoire), par poc/cortex/execution.py (numactl n'est pas installé).
#
# Usage (depuis n'importe quel dossier) :
#
#     poc/lancer.sh [--noeud 0|1|carte] [--memoire preferer|lier|defaut] [--fils-libres] [--sans-jemalloc] [--] commande…
#
# Exemples :
#
#     poc/lancer.sh .venv/bin/python poc/mesures/banc_extracteur.py               # jemalloc + un fil de calcul
#     poc/lancer.sh --noeud carte --fils-libres .venv/bin/python poc/pilote/entrainer.py …   # entraînement : sur le nœud de la carte,
#                                                                                           # torch garde ses fils
#     poc/lancer.sh --noeud 1 .venv/bin/python poc/ingestion/vers_takalaya.py …     # l'écrivain et ses ouvriers sur le nœud 1
#
# --fils-libres : ne pas limiter les fils de calcul (un programme qui fait du calcul matriciel lourd sur le processeur).
# --sans-jemalloc : garder l'allocateur de la glibc (mesure témoin).
# Une variable déjà posée par l'appelant (OMP_NUM_THREADS=8 poc/lancer.sh …) est gardée.

set -euo pipefail

ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="$ICI/../.venv/bin/python"
[ -x "$PYTHON" ] || PYTHON="$(command -v python3)"   # un arbre de travail git sans .venv à sa racine : execution.py n'importe que la bibliothèque standard
JEMALLOC=/usr/lib/x86_64-linux-gnu/libjemalloc.so.2

noeud=""
memoire="preferer"
fils_libres=0
jemalloc=1
while [ $# -gt 0 ]; do
    case "$1" in
        --noeud) noeud="$2"; shift 2 ;;
        --memoire) memoire="$2"; shift 2 ;;
        --fils-libres) fils_libres=1; shift ;;
        --sans-jemalloc) jemalloc=0; shift ;;
        --) shift; break ;;
        -*) echo "lancer.sh : option inconnue : $1" >&2; exit 2 ;;
        *) break ;;
    esac
done
if [ $# -eq 0 ]; then
    echo "usage : poc/lancer.sh [--noeud 0|1|carte] [--memoire preferer|lier|defaut] [--fils-libres] [--sans-jemalloc] [--] commande…" >&2
    exit 2
fi

if [ "$jemalloc" = 1 ]; then
    if [ -r "$JEMALLOC" ]; then
        export LD_PRELOAD="$JEMALLOC${LD_PRELOAD:+:$LD_PRELOAD}"
    else
        echo "lancer.sh : $JEMALLOC absent, allocateur de la glibc" >&2
    fi
fi
if [ "$fils_libres" = 0 ]; then
    export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
    export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
    export MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"
fi

if [ -n "$noeud" ]; then
    # -I : ni le dossier du script (poc/cortex contient un tokenize.py qui masquerait celui de Python) ni les variables PYTHON*.
    exec "$PYTHON" -I "$ICI/cortex/execution.py" --noeud "$noeud" --memoire "$memoire" -- "$@"
fi
exec "$@"
