"""Exécution des passes de comptage sur plusieurs cœurs.

Le profil de la version mono-cœur donnait ~1 s de calcul numpy (déjà en C) pour
~9 s de boucle Python. Le gain n'est donc pas dans un changement de langage mais
dans les cœurs inutilisés.

Mesuré : PyPy est 1,8× **plus lent** ici — ses points forts sont les boucles
Python interprétées, or les points chauds de cette chaîne sont déjà en C, et son
accès à numpy passe par une couche de compatibilité coûteuse à chaque appel.

Principe : aucun document ne transite entre processus. Chaque travailleur ouvre
le corpus de son côté et ne lit que sa tranche. Seuls les compteurs remontent.
"""

from __future__ import annotations

import re
import multiprocessing as mp
import shutil
import os
from collections import Counter
from pathlib import Path

import numpy as np

from . import corpus as corpus_mod
from . import edges, nodes
from .nodes import Vocabulaire
from .tokenize import Reglages

# Plus de lots que de processus : un document long ne bloque pas un cœur pendant
# que les autres attendent, et la progression avance par petits pas.
LOTS_PAR_PROCESSUS = 4

# Découpage du corpus pour l'analyse. **Constante volontaire, indépendante du
# nombre de processus.**
#
# Sinon `part0005` ne désigne pas la même portion du corpus d'un run à l'autre :
# changer le nombre de processus entre deux reprises fait ré-analyser certaines
# portions et **en oublier d'autres silencieusement**. Constaté après trois
# lancements successifs à 27, 16 puis 22 processus, qui découpaient le corpus en
# 432, 256 puis 352 parts — les parts conservées n'étaient plus comparables.
PARTS_ANALYSE = 512


def _barre(iterable, total: int, titre: str, actif: bool):
    if not actif:
        return iterable
    try:
        from tqdm import tqdm
    except ImportError:
        return iterable
    return tqdm(iterable, total=total, desc=titre, unit="lot",
                bar_format="      {desc:<22} {bar:28} {n_fmt}/{total_fmt} {rate_fmt}")


def _travail_export(args: tuple) -> tuple[int, str, int]:
    source, limite, part, gabarit = args
    chemin = Path(gabarit.format(part[0]))
    n = 0
    with open(chemin, "w", encoding="utf-8") as f:
        for texte in corpus_mod.documents(source, limite, en_flux=False, part=part):
            f.write(corpus_mod.nettoyer_balisage(texte)
                    .replace("\n", " ").replace("\r", " "))
            f.write("\n")
            n += 1
    return part[0], str(chemin), n


def exporter(
    source: str, chemin: Path, limite: int | None,
    processus: int, barre: bool = True,
) -> int:
    """Export réparti — le seul étage qui était resté mono-cœur.

    Le nettoyage du balisage (6.4 de SPEC-POC.md) est une expression régulière
    appliquée à chaque caractère du corpus. Mesurée à 12,7 Mo/s sur un cœur :
    50 minutes pour Wikipédia, et **plusieurs jours pour FineWeb-Edu**, qui fait
    250 fois sa taille. Ce n'était donc pas une optimisation de confort mais un
    blocage pour l'étape suivante.

    Chaque travailleur écrit sa propre part ; le parent les recolle dans l'ordre.
    La recopie finale est bornée par le disque, pas par le calcul.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    gabarit = str(chemin) + ".part{:03d}"
    lots = processus * LOTS_PAR_PROCESSUS
    taches = [(source, limite, (i, lots), gabarit) for i in range(lots)]

    parts: dict[int, str] = {}
    total = 0
    with mp.Pool(processus) as pool:
        for indice, part, n in _barre(
            pool.imap_unordered(_travail_export, taches), lots, "3.0 export", barre
        ):
            parts[indice] = part
            total += n

    # Recollage dans l'ordre des tranches : le corpus doit rester une suite de
    # documents cohérente, même si les travailleurs ont fini dans le désordre.
    ordonnees = [parts[i] for i in sorted(parts)]
    with open(chemin, "wb") as sortie:
        for source_part in _barre(ordonnees, len(ordonnees), "3.0 recollage", barre):
            with open(source_part, "rb") as f:
                shutil.copyfileobj(f, sortie, length=32 * 1024 * 1024)
            os.unlink(source_part)
    return total


_CONTEXTE_ANALYSE: dict = {}


def _init_analyse(corpus_texte: str, dossier: str) -> None:
    _CONTEXTE_ANALYSE.update(corpus=corpus_texte, dossier=dossier)
    from . import analyse
    analyse.analyseur()          # charge le modèle une fois par processus


def _travail_analyse(part: tuple[int, int]) -> tuple[int, int]:
    from . import analyse
    c = _CONTEXTE_ANALYSE
    chemin = Path(c["dossier"]) / f"part{part[0]:04d}.gz"
    if chemin.exists():
        # Reprise : une part déjà écrite n'est pas ré-analysée. Sur 2,2 h de
        # calcul, une interruption ne doit pas tout recommencer.
        return part[0], -1
    n = analyse.ecrire_analyse(corpus_mod.fichier(c["corpus"], part), chemin)
    return part[0], n


def analyser_corpus(
    corpus_texte: Path, dossier: Path, processus: int, barre: bool = True,
) -> int:
    """Analyse grammaticale du corpus, répartie sur les cœurs.

    L'étape la plus coûteuse de toute la chaîne — 2,2 h — et la seule qu'on ne
    veut jamais refaire. Chaque part est écrite séparément et **une part déjà
    présente est sautée** : une interruption ne coûte que la part en cours.
    """
    dossier.mkdir(parents=True, exist_ok=True)
    # Plus de parts que de processus, pour que la reprise après interruption ne
    # perde qu'un petit morceau de travail.
    lots = PARTS_ANALYSE
    total = 0
    with mp.Pool(
        processus, initializer=_init_analyse,
        initargs=(str(corpus_texte), str(dossier)),
        maxtasksperchild=8,     # recycle les processus : la mémoire de spaCy
                                # ne redescend jamais complètement après un gros
                                # document. La cause et la borne (le budget de
                                # caractères par lot) : analyse.CARACTERES_PAR_LOT.
    ) as pool:
        for _, n in _barre(
            pool.imap_unordered(_travail_analyse, [(i, lots) for i in range(lots)]),
            lots, "analyse", barre,
        ):
            if n > 0:
                total += n
    return total


PART_D_ANALYSE = re.compile(r"^part\d+\.gz$")


def parts_analysees(dossier: Path) -> list[Path]:
    """Les parts du corpus analysé, dans l'ordre : seulement `partNNNN.gz`.

    Un fichier comme `part0001.lecteur.jsonl.gz` (les prédictions du lecteur appris, 26 octobre 2026) n'est pas une part : pris pour
    tel, il doublait le nombre de parts et décalait tous les titres de l'ingestion (constaté par le banc tracé).
    """
    return sorted(p for p in dossier.glob("part*.gz") if PART_D_ANALYSE.match(p.name))


def _travail_formes(args: tuple):
    source, limite, en_flux, part, reglages = args
    return nodes.compter_formes(
        corpus_mod.flux(source, limite, en_flux=en_flux, part=part), reglages
    )


def compter_formes(
    source, limite, en_flux: bool, reglages: Reglages,
    processus: int, barre: bool = True,
) -> tuple[Counter, Counter, int]:
    """Passe 1 répartie — chaque travailleur rend son décompte, on somme."""
    lots = processus * LOTS_PAR_PROCESSUS
    taches = [(source, limite, en_flux, (i, lots), reglages) for i in range(lots)]
    total_freqs: Counter = Counter()
    total_maj: Counter = Counter()
    total_mots = 0
    with mp.Pool(processus) as pool:
        for freqs, majuscules, total in _barre(
            pool.imap_unordered(_travail_formes, taches), lots, "3.1 formes", barre
        ):
            total_freqs.update(freqs)
            total_maj.update(majuscules)
            total_mots += total
    return total_freqs, total_maj, total_mots


_CONTEXTE_PAIRES: dict = {}


def _init_paires(source, limite, en_flux, dossier, vocab, reglages) -> None:
    """Charge le vocabulaire **une fois par processus**, pas une fois par lot.

    Sans ça, le vocabulaire est sérialisé et transmis à chaque tâche. Sur
    Wikipédia anglais il pèse plusieurs dizaines de méga-octets : à quatre lots
    par processus, la sérialisation coûte plus cher que le calcul, et le temps
    total *augmente* quand on ajoute des cœurs.
    """
    _CONTEXTE_PAIRES.update(
        source=source, limite=limite, en_flux=en_flux,
        dossier=dossier, vocab=vocab, reglages=reglages,
    )


def _travail_paires(part: tuple[int, int]) -> int:
    c = _CONTEXTE_PAIRES
    tranches = edges.compter_paires(
        corpus_mod.flux(c["source"], c["limite"], en_flux=c["en_flux"], part=part),
        c["vocab"], c["reglages"], Path(c["dossier"]) / f"p{part[0]:04d}",
    )
    return tranches.total_paires


def compter_paires(
    source, limite, en_flux: bool, vocab: Vocabulaire,
    reglages: edges.ReglagesAretes, dossier_travail: Path,
    processus: int, barre: bool = True,
) -> int:
    """Passe 2 répartie — chaque travailleur écrit ses propres tranches.

    Les tranches restent séparées par lot : l'agrégation les relit toutes pour un
    même numéro de tranche, ce qui revient au même que si un seul processus les
    avait écrites.
    """
    dossier_travail.mkdir(parents=True, exist_ok=True)
    lots = processus * LOTS_PAR_PROCESSUS
    total = 0
    with mp.Pool(
        processus, initializer=_init_paires,
        initargs=(source, limite, en_flux, str(dossier_travail), vocab, reglages),
    ) as pool:
        for n in _barre(
            pool.imap_unordered(_travail_paires, [(i, lots) for i in range(lots)]),
            lots, "3.2 paires", barre,
        ):
            total += n
    return total


class TranchesReparties:
    """Vue unifiée sur les tranches écrites par tous les travailleurs."""

    def __init__(self, dossier_travail: Path, total_paires: int) -> None:
        self.dossier = dossier_travail
        self.dossiers = sorted(dossier_travail.glob("p*"))
        self.total_paires = total_paires

    def lire_tranche(self, t: int) -> np.ndarray:
        morceaux = [
            np.fromfile(d / f"tranche_{t:03d}.bin", dtype=np.int64)
            for d in self.dossiers
            if (d / f"tranche_{t:03d}.bin").exists()
        ]
        if not morceaux:
            return np.empty(0, dtype=np.int64)
        return np.concatenate(morceaux)


_CONTEXTE_AGREGATION: dict = {}


def _init_agregation(dossier: str, compte_min: int) -> None:
    _CONTEXTE_AGREGATION["tranches"] = TranchesReparties(Path(dossier), 0)
    _CONTEXTE_AGREGATION["compte_min"] = compte_min


def _travail_agregation(t: int):
    tranches = _CONTEXTE_AGREGATION["tranches"]
    compte_min = _CONTEXTE_AGREGATION["compte_min"]
    brut = tranches.lire_tranche(t)
    if brut.size == 0:
        return None
    brut.sort()
    codes, comptes = np.unique(brut, return_counts=True)
    garde = comptes >= compte_min
    if not garde.any():
        return None
    return codes[garde], comptes[garde].astype(np.int64)


def agreger(
    dossier_travail: Path, reglages: edges.ReglagesAretes,
    processus: int, barre: bool = True,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Regroupe les paires identiques — réparti sur les cœurs.

    Les 256 tranches sont indépendantes par construction : une paire donnée ne
    peut se trouver que dans une seule d'entre elles. Chacune se traite donc dans
    son coin, sans aucune synchronisation.

    C'était la phase la plus coûteuse restée séquentielle, et celle qui se dégrade
    le plus quand le vocabulaire grandit.
    """
    resultats = []
    with mp.Pool(
        processus, initializer=_init_agregation,
        initargs=(str(dossier_travail), reglages.compte_min),
    ) as pool:
        for r in _barre(
            pool.imap_unordered(_travail_agregation, range(edges.N_TRANCHES)),
            edges.N_TRANCHES, "3.2 agrégation", barre,
        ):
            if r is not None:
                resultats.append(r)
    return resultats


def memoire_libre_go() -> float:
    """Mémoire réellement disponible, en gigaoctets.

    `MemAvailable` et non `MemFree` : le noyau sait quelle part du cache disque
    il peut rendre. C'est le chiffre qui compte pour décider combien de
    processus lourds on peut lancer.
    """
    try:
        for ligne in open("/proc/meminfo"):
            if ligne.startswith("MemAvailable:"):
                return int(ligne.split()[1]) / 1048576
    except OSError:
        pass
    return 8.0        # défaut prudent si l'information est indisponible


def processus_pour_analyse(
    demande: int | None = None, cout_go: float = 1.8, marge_go: float = 14.0,
) -> int:
    """Combien de processus d'analyse lancer, selon la mémoire disponible.

    `cout_go` = 1,8 Go depuis le 25 octobre 2026 : le pic mesuré d'un ouvrier avec le lot borné à 100 000 caractères
    (`analyse.CARACTERES_PAR_LOT`) est de 1,6 Go sur les 200 articles les plus longs de Wikipédia anglais (3,3 Go sans la borne,
    d'où l'ancien 2,4 Go, qui était d'ailleurs trop bas pour ces articles-là). Sur 62 Go avec 14 Go de marge : 26 processus.

    **Compter les cœurs ne suffit pas.** Un processus de comptage est léger ; un
    processus d'analyse charge le modèle grammatical (0,73 Go mesuré) et alloue
    en plus de la mémoire par document traité. Sur cette machine, le serveur
    d'inférence local en occupe déjà une vingtaine de gigaoctets en permanence.

    Constaté en vrai : seize processus d'analyse ont saturé la mémoire et fait
    redémarrer la machine. Le garde-fou est donc la mémoire, pas les cœurs.

    `cout_go` couvre le modèle plus les pics par lot ; `marge_go` laisse de quoi
    respirer au reste du système.

    **Les valeurs viennent d'un échec.** Un premier calcul à 1,6 Go et 8 Go de
    marge donnait 27 processus pour 52 Go disponibles — soit 51 Go alloués,
    **zéro tolérance à un pic**. La mémoire est tombée à 6 Go libres en deux
    minutes. Les valeurs actuelles laissent environ un tiers de la mémoire
    inutilisée, et c'est voulu : une analyse qui dure six heures ne doit pas
    dépendre d'une estimation juste au gramme près.
    """
    # Pas de plafond à 16 ici : celui du comptage vient de la contention sur le
    # disque, alors que l'analyse est bornée par le calcul. Sur une machine à
    # 80 cœurs, se limiter à 16 multipliait le temps par quatre.
    plafond_cpu = max(1, (os.cpu_count() or 2) - 4)
    libre = max(0.0, memoire_libre_go() - marge_go)
    plafond_ram = max(1, int(libre / cout_go))
    retenu = min(plafond_cpu, plafond_ram) if demande is None else demande
    return max(1, retenu)


def coeurs_disponibles(demande: int | None = None, documents: int | None = None) -> int:
    """Combien de processus lancer.

    Plafonné par défaut : chaque travailleur reçoit une copie du vocabulaire, et
    au-delà d'un certain point la contention mémoire et disque annule le gain.
    La valeur retenue vient de la mesure, pas d'une règle générale — voir le
    journal de SPEC-POC.md.
    """
    if demande is not None and demande > 0:
        plafond = demande
    else:
        plafond = min(16, max(1, (os.cpu_count() or 2) - 2))   # mesuré : voir SPEC-POC 6
    if documents is not None:
        plafond = min(plafond, max(1, documents // 2000))
    return max(1, plafond)
