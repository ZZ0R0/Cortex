"""Comment un processus de Cortex s'installe sur la machine : nœud NUMA, fils de calcul, allocateur.

Second audit d'optimisation (`docs/rapports-agents/2026-10-28-plan1-audit-optimisation-2.md`, §1.3, §1.4, §1.8). Trois réglages qui ne
changent aucun résultat, seulement le temps :

1. **Le nœud NUMA.** La machine a deux processeurs ; chacun a sa mémoire (32 Go). Un « nœud » = un processeur et sa mémoire : les fils
   0–19 et 40–59 sont sur le nœud 0, les fils 20–39 et 60–79 sur le nœud 1 ; la carte graphique est sur le nœud 1. Une page lue depuis
   l'autre nœud coûte plus cher : `Takalaya.load` 0,94 s en local contre 1,20 s en distant (+27 %), `links_typed` +34 % (mesuré par
   l'audit). `fixer_noeud(1)` fixe le processus sur les fils du nœud 1 (`os.sched_setaffinity`) et lui demande sa mémoire sur ce nœud
   (appel système `set_mempolicy`, par `ctypes`, sans droits). Les processus enfants (fork ou spawn) héritent des deux.

2. **Les fils de calcul.** numpy (OpenBLAS) lance 64 fils dans chaque processus ; ils attendent en tournant : `import numpy` coûte 0,2 s
   réelles mais 4,8 s de processeur. Pour un ouvrier qui ne fait pas de gros calcul matriciel, `un_fil_de_calcul()` (ou le lanceur
   `poc/lancer.sh`) pose `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1` AVANT l'import de numpy.

3. **L'allocateur.** jemalloc (`/usr/lib/x86_64-linux-gnu/libjemalloc.so.2`, déjà installé) remplace le `malloc` de la glibc par la
   variable `LD_PRELOAD` : `load` −14 %, `save` −20 % (audit §1.4). Elle doit être posée avant le lancement du programme : c'est le rôle de
   `poc/lancer.sh`. `allocateur()` dit lequel est actif.

Ce module n'importe que la bibliothèque standard : il peut être lancé comme programme pour fixer un nœud puis exécuter une commande
(c'est ce que fait `poc/lancer.sh --noeud N`, `numactl` n'étant pas installé) :

    .venv/bin/python -I poc/cortex/execution.py --noeud 1 --memoire preferer -- .venv/bin/python poc/mesures/banc_extracteur.py

Dans un programme Python :

    from cortex import execution
    execution.un_fil_de_calcul()          # avant `import numpy`
    execution.fixer_noeud(execution.noeud_de_la_carte())

Dans un `multiprocessing.Pool`, pour envoyer les ouvriers sur l'autre nœud que l'écrivain :

    Pool(16, initializer=execution.initialiser_ouvrier, initargs=(0,))
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

JEMALLOC = "/usr/lib/x86_64-linux-gnu/libjemalloc.so.2"

# Les variables qui limitent les fils des bibliothèques de calcul (OpenBLAS de numpy, OpenMP de torch, MKL). Lues par la bibliothèque à
# son chargement : les poser après `import numpy` ne change plus rien.
VARIABLES_FILS = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")

# Politiques mémoire de Linux (`include/uapi/linux/mempolicy.h`) et numéro de l'appel système `set_mempolicy` sur x86_64.
MPOL_DEFAULT = 0
MPOL_PREFERRED = 1
MPOL_BIND = 2
APPEL_SET_MEMPOLICY = 238
APPEL_GET_MEMPOLICY = 239

POLITIQUES = {"preferer": MPOL_PREFERRED, "lier": MPOL_BIND, "defaut": MPOL_DEFAULT}

DOSSIER_NOEUDS = Path("/sys/devices/system/node")


def lire_liste_de_fils(texte: str) -> list[int]:
    """Lit une liste de fils au format du noyau.

    À quoi ça sert : `/sys/devices/system/node/node1/cpulist` s'écrit « 20-39,60-79 ».
    Exemple : `lire_liste_de_fils("20-39,60-79")` → [20, 21, …, 39, 60, …, 79] (40 fils) ; `lire_liste_de_fils("3")` → [3].
    Ce qu'elle fait : découpe aux virgules, développe chaque intervalle « a-b ».
    """
    fils: list[int] = []
    for morceau in texte.strip().split(","):
        if not morceau:
            continue
        if "-" in morceau:
            debut, fin = morceau.split("-")
            fils.extend(range(int(debut), int(fin) + 1))
        else:
            fils.append(int(morceau))
    return fils


def noeuds() -> dict[int, list[int]]:
    """Les nœuds NUMA de la machine et leurs fils.

    À quoi ça sert : savoir sur quels fils fixer un processus.
    Exemple : sur le serveur, {0: [0..19, 40..59], 1: [20..39, 60..79]}. Sur une machine sans NUMA visible : {0: tous les fils}.
    Ce qu'elle fait : lit `/sys/devices/system/node/node*/cpulist`.
    """
    trouves: dict[int, list[int]] = {}
    if DOSSIER_NOEUDS.is_dir():
        for dossier in sorted(DOSSIER_NOEUDS.glob("node[0-9]*")):
            trouves[int(dossier.name[4:])] = lire_liste_de_fils((dossier / "cpulist").read_text())
    if not trouves:
        trouves[0] = sorted(os.sched_getaffinity(0))
    return trouves


def noeud_de_la_carte() -> int:
    """Le nœud NUMA auquel la carte graphique NVIDIA est branchée.

    À quoi ça sert : le processus qui nourrit la carte (chargement des lots, copies vers la carte) doit tourner sur ce nœud.
    Exemple : sur le serveur, la carte est en `0000:af:00.0` et son `numa_node` vaut 1 → rend 1.
    Ce qu'elle fait : cherche dans `/sys/bus/pci/devices` un appareil du fabricant NVIDIA (0x10de) de classe affichage (0x03…) et lit son
    `numa_node` ; rend 0 si aucun n'est trouvé ou si le noyau ne le sait pas (−1).
    """
    for appareil in sorted(Path("/sys/bus/pci/devices").glob("*")):
        try:
            if (appareil / "vendor").read_text().strip() != "0x10de":
                continue
            if not (appareil / "class").read_text().strip().startswith("0x03"):
                continue
            noeud = int((appareil / "numa_node").read_text().strip())
        except (OSError, ValueError):
            continue
        return max(noeud, 0)
    return 0


def _libc():
    return ctypes.CDLL(None, use_errno=True)


def poser_politique_memoire(noeud: int | None, politique: str = "preferer") -> None:
    """Demande au noyau de prendre les pages de ce processus sur un nœud.

    À quoi ça sert : que la mémoire lue par le processus soit locale à ses fils.
    Exemple : `poser_politique_memoire(1, "preferer")` → les pages allouées ensuite viennent du nœud 1 tant qu'il en a, sinon de l'autre.
    `"lier"` (MPOL_BIND) interdit l'autre nœud : un processus qui dépasse les 32 Go du nœud est alors tué par le noyau — à n'employer que
    pour une mesure. `"defaut"` rend la politique du système.
    Ce qu'elle fait : appel système `set_mempolicy(mode, &masque, 64)`. La politique vaut pour les pages allouées APRÈS l'appel ; elle est
    héritée par les enfants (fork, exec). Lève `OSError` si le noyau refuse.
    """
    mode = POLITIQUES[politique]
    if mode == MPOL_DEFAULT or noeud is None:
        resultat = _libc().syscall(APPEL_SET_MEMPOLICY, MPOL_DEFAULT, None, 0)
    else:
        masque = ctypes.c_ulong(1 << noeud)
        resultat = _libc().syscall(APPEL_SET_MEMPOLICY, mode, ctypes.byref(masque), 64)
    if resultat != 0:
        erreur = ctypes.get_errno()
        raise OSError(erreur, f"set_mempolicy({politique}, nœud {noeud}) : {os.strerror(erreur)}")


def politique_memoire() -> tuple[int, int]:
    """La politique mémoire du processus : (mode, masque des nœuds).

    À quoi ça sert : vérifier ce que `poser_politique_memoire` a fait (tests).
    Exemple : après `poser_politique_memoire(1, "preferer")` → (1, 0b10) ; sans réglage → (0, 0).
    Ce qu'elle fait : appel système `get_mempolicy(&mode, &masque, 64, NULL, 0)`.
    """
    mode = ctypes.c_int(0)
    masque = ctypes.c_ulong(0)
    if _libc().syscall(APPEL_GET_MEMPOLICY, ctypes.byref(mode), ctypes.byref(masque), 64, None, 0) != 0:
        erreur = ctypes.get_errno()
        raise OSError(erreur, f"get_mempolicy : {os.strerror(erreur)}")
    return mode.value, masque.value


def fixer_noeud(noeud: int | None, memoire: str | None = "preferer") -> list[int]:
    """Fixe le processus sur les fils d'un nœud NUMA et, si demandé, sa mémoire sur ce nœud.

    À quoi ça sert : l'écrivain d'une ingestion ou un lecteur de takalaya paie +27 à +34 % quand ses pages sont sur l'autre nœud.
    Exemple : `fixer_noeud(1)` sur le serveur → le processus ne tourne plus que sur les fils 20–39 et 60–79, ses nouvelles pages viennent
    du nœud 1 ; rend la liste des 40 fils. `fixer_noeud(None)` ne fait rien et rend les fils actuels.
    Ce qu'elle fait : `os.sched_setaffinity(0, fils)` — appliqué au fil appelant ; les fils créés ensuite (et les processus enfants)
    en héritent, d'où l'intérêt de l'appeler tôt, avant `import numpy` ou `torch` — puis `poser_politique_memoire`. Les fils déjà
    interdits au processus (par exemple par `taskset`) restent interdits : on prend l'intersection.
    """
    if noeud is None:
        return sorted(os.sched_getaffinity(0))
    tous = noeuds()
    if noeud not in tous:
        raise ValueError(f"nœud {noeud} inconnu : la machine a les nœuds {sorted(tous)}")
    permis = os.sched_getaffinity(0)
    fils = sorted(set(tous[noeud]) & permis) or sorted(tous[noeud])
    os.sched_setaffinity(0, fils)
    if memoire is not None:
        poser_politique_memoire(noeud, memoire)
    return fils


def un_fil_de_calcul(forcer: bool = False, avertir: bool = True) -> dict[str, str]:
    """Limite numpy, torch et MKL à un fil de calcul dans ce processus et ses enfants.

    À quoi ça sert : un ouvrier qui fait des règles en Python pur n'a pas besoin des 64 fils d'OpenBLAS, qui tournent à vide (4,8 s de
    processeur par `import numpy`, audit §1.8).
    Exemple : appelé en tête d'un programme, avant `import numpy` → `OMP_NUM_THREADS=1`… dans `os.environ` ; rend les variables posées.
    Une variable déjà posée par l'utilisateur est gardée, sauf `forcer=True`.
    Ce qu'elle fait : pose les variables ; si torch est déjà importé, appelle aussi `torch.set_num_threads(1)` (torch relit le nombre de
    fils à cet appel). Si numpy est déjà importé, OpenBLAS a déjà lancé ses fils : un avertissement est écrit sur la sortie d'erreur
    (sauf `avertir=False` : un ouvrier « fork » hérite de numpy importé par le principal, l'avertissement n'y apprend rien).
    """
    posees = {}
    for variable in VARIABLES_FILS:
        if forcer or variable not in os.environ:
            os.environ[variable] = "1"
            posees[variable] = "1"
    if "torch" in sys.modules:
        sys.modules["torch"].set_num_threads(1)
    if avertir and "numpy" in sys.modules and posees.get("OPENBLAS_NUM_THREADS"):
        print("[execution] numpy était déjà importé : OPENBLAS_NUM_THREADS=1 ne vaut que pour les processus enfants",
              file=sys.stderr)
    return posees


def allocateur() -> str:
    """L'allocateur de mémoire actif dans ce processus : « jemalloc » ou « glibc ».

    À quoi ça sert : écrire dans un rapport de mesure dans quelles conditions elle a été faite.
    Exemple : lancé par `poc/lancer.sh` → « jemalloc » ; lancé directement → « glibc ».
    Ce qu'elle fait : cherche `libjemalloc` dans les bibliothèques chargées (`/proc/self/maps`).
    """
    try:
        with open("/proc/self/maps", encoding="utf-8", errors="replace") as f:
            if any("libjemalloc" in ligne for ligne in f):
                return "jemalloc"
    except OSError:
        pass
    return "glibc"


def etat() -> dict:
    """Le réglage d'exécution du processus, pour un rapport.

    À quoi ça sert : qu'une mesure dise sur quels fils, avec quelle politique mémoire et quel allocateur elle a tourné.
    Exemple : {"fils": "20-39,60-79", "politique_memoire": "preferer:1", "allocateur": "jemalloc", "OMP_NUM_THREADS": "1", …}.
    Ce qu'elle fait : lit l'affinité, la politique mémoire, l'allocateur et les variables de fils.
    """
    fils = sorted(os.sched_getaffinity(0))
    intervalles, debut = [], None
    for i, f in enumerate(fils):
        if debut is None:
            debut = f
        if i + 1 == len(fils) or fils[i + 1] != f + 1:
            intervalles.append(f"{debut}-{f}" if f != debut else str(f))
            debut = None
    try:
        mode, masque = politique_memoire()
        nom = {v: k for k, v in POLITIQUES.items()}.get(mode, str(mode))
        politique = nom if mode == MPOL_DEFAULT else f"{nom}:{','.join(str(n) for n in range(64) if masque >> n & 1)}"
    except OSError:
        politique = "inconnue"
    resultat = {"fils": ",".join(intervalles), "politique_memoire": politique, "allocateur": allocateur()}
    for variable in VARIABLES_FILS:
        resultat[variable] = os.environ.get(variable, "")
    return resultat


def initialiser_ouvrier(noeud: int | None = None, memoire: str | None = "preferer", un_fil: bool = True) -> None:
    """L'`initializer` d'un `multiprocessing.Pool` : place un ouvrier sur un nœud et le limite à un fil de calcul.

    À quoi ça sert : l'écrivain d'une ingestion sur un nœud, ses ouvriers sur l'autre (audit §1.3).
    Exemple : `Pool(16, initializer=execution.initialiser_ouvrier, initargs=(0,))` → chaque ouvrier tourne sur les fils du nœud 0.
    Ce qu'elle fait : `un_fil_de_calcul()` (pour les ouvriers « spawn », dont numpy n'est pas encore importé), puis `fixer_noeud`.
    """
    if un_fil:
        un_fil_de_calcul()
    fixer_noeud(noeud, memoire)


def pool_fork(processus: int, initializer=None, initargs: tuple = ()):
    """Un `multiprocessing.Pool` « fork » dont les ouvriers partagent la mémoire du principal sans la recopier.

    À quoi ça sert : le banc, la couverture et `compose` passent aux ouvriers un objet déjà préparé (base ouverte, spaCy chargé, caches
    remplis) par héritage du `fork`, sans rien sérialiser.
    Exemple : `with execution.pool_fork(16) as pool: list(pool.imap(f, tranches))`.
    Ce qu'elle fait : `gc.freeze()` avant de créer le pool, puis `gc.unfreeze()` à la sortie du `with`. Sans le gel, le ramasse-miettes
    d'un ouvrier parcourt tous les objets hérités et écrit dans leur en-tête : chaque page touchée est recopiée (copie sur écriture),
    1 à 2 Go par ouvrier. Mesuré sur la couverture du dev, 16 ouvriers : 9,4 s → 6,7 s. Chaque ouvrier est limité à un fil de calcul
    (`un_fil_de_calcul(avertir=False)`) avant l'`initializer` donné.
    """
    import contextlib
    import gc
    import multiprocessing as mp

    def debut(*arguments):
        un_fil_de_calcul(avertir=False)
        if initializer is not None:
            initializer(*arguments)

    @contextlib.contextmanager
    def gere():
        gc.freeze()
        try:
            with mp.get_context("fork").Pool(processus, initializer=debut, initargs=initargs) as pool:
                yield pool
        finally:
            gc.unfreeze()

    return gere()


def _principal(arguments: list[str]) -> int:
    """`execution.py [--noeud N|carte] [--memoire preferer|lier|defaut] [--un-fil] -- commande…` : règle puis exécute la commande.

    À quoi ça sert : remplacer `numactl` (non installé) dans `poc/lancer.sh`.
    Exemple : `execution.py --noeud carte -- python entrainer.py` → la commande tourne sur les fils du nœud 1, mémoire préférée au nœud 1.
    Ce qu'elle fait : lit les options jusqu'à `--`, règle le processus, puis `os.execvp` : la commande remplace ce processus et hérite de
    l'affinité, de la politique mémoire et de l'environnement.
    """
    noeud: int | None = None
    memoire = "preferer"
    un_fil = False
    i = 0
    while i < len(arguments) and arguments[i] != "--":
        option = arguments[i]
        if option == "--noeud":
            valeur = arguments[i + 1]
            noeud = noeud_de_la_carte() if valeur == "carte" else int(valeur)
            i += 2
        elif option == "--memoire":
            memoire = arguments[i + 1]
            if memoire not in POLITIQUES:
                print(f"--memoire : {memoire} inconnu ({', '.join(POLITIQUES)})", file=sys.stderr)
                return 2
            i += 2
        elif option == "--un-fil":
            un_fil = True
            i += 1
        else:
            print(f"option inconnue : {option}", file=sys.stderr)
            return 2
    commande = arguments[i + 1:]
    if not commande:
        print("usage : execution.py [--noeud N|carte] [--memoire preferer|lier|defaut] [--un-fil] -- commande…", file=sys.stderr)
        return 2
    if un_fil:
        un_fil_de_calcul()
    fixer_noeud(noeud, memoire if noeud is not None else None)
    os.execvp(commande[0], commande)
    return 0   # jamais atteint


if __name__ == "__main__":
    sys.exit(_principal(sys.argv[1:]))
