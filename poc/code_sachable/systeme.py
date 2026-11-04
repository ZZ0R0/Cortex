"""Le système Cortex assemblé (3 novembre 2026, pas « assemblage-minuit ») : UN lanceur qui compose, par options, les pièces que les
autres agents ont poussées, et mesure chaque composition dans les mêmes conditions.

À quoi ça sert : chaque pièce a été mesurée seule, contre son propre témoin, à des heures et des charges différentes. Ce module les
branche ensemble sans modifier leurs modules (il les importe) et mesure base et combinaisons côte à côte, même jeu, même budget, même
juge.

La tâche (protocole A de MBPP) : écrire le corps d'une fonction dont on donne l'énoncé, la signature et trois assertions visibles. Cas
réel, MBPP 17 : « Write a function to find the perimeter of a square. », `def square_perimeter(a):`, assertion visible
`square_perimeter(10) == 40`. Un programme **vert** passe les trois assertions ; il est **juste** quand le juge strict de C4c le
déclare juste (même valeur que la référence sur ~260 entrées tirées).

La BASE (aucune option) = la recherche dirigée par les valeurs d'I2 (`recherche_valeurs.solveur_valeurs`, λ = 4, λ_o = 4) : à chaque
instruction complète du corps, le début du programme est exécuté sur les entrées visibles, ses variables comparées à la sortie
attendue, et la file rangée par cet écart ; les débuts qui lèvent une exception sont coupés. MBPP 17 : le début `v1 = 4 * a` vaut 40,
20, 16 (les trois attendus) et passe devant ; `v1 = 4 * a` / `return v1` est le 4ᵉ programme essayé.

Les options (chacune branche une pièce ; elles se combinent) :
- `--effets K` (I1, `effets.py`) : les K premières propositions exactes du calque des effets, filtrées (sans littéral recopié des
  tests, aucune quand les sorties sont booléennes), sont essayées d'abord ; leurs noms d'opération reçoivent `--lam-e` au trou du nom
  appelé de la valeur rendue. MBPP 12 : `return sorted(M, key=sum)` premier programme.
- `--appris` (I3, `abstractions.py`) : les 88 fonctions apprises entrent dans les listes de gabarits comme options `appris:<nom>` ;
  choisir l'une écrit `<nom>(⟨?⟩, …)`. Le branchement est celui de `abstractions.solveur_appris`, refait ici en mélange (`_AvecAppris`)
  pour se poser sur le solveur par les valeurs : les définitions des 88 fonctions sont mises dans le `setup` des EXÉCUTIONS (débuts de
  programme et programmes complets), pas dans celui que lit la portée (sinon leurs noms deviendraient des variables offertes) ; le
  programme rendu commence par les définitions qu'il emploie.
- `--blocs` (suite d'I2, `recherche_blocs.py`) : les valeurs aussi à l'intérieur des blocs (boucle à corps partiel) et la valeur d'un
  `return` dont il ne manque que des mots-clés.
- `--lignes`, `--compositions K` (I5, `lignes.solveur_i5`) : les gabarits de ligne entière au trou d'instruction, et les K premières
  compositions d'effets (1 à 3 opérations) essayées d'abord, après les propositions d'I1 ; avec `--blocs`, la classe d'I5 se pose sur
  le moteur des blocs (`moteur_i5`).
- `--accord` (I6, `accord.py`) : la recherche continue jusqu'au budget en gardant tous les verts ; le vert rendu est choisi par
  l'accord de leurs comportements sur des entrées tirées sans la référence ; la colonne « premier vert » donne la même composition
  sans l'accord (`resoudre_avec_accord`).
- `--verif-lignes` (I7, `verif_lignes.brancher`) : chaque ligne exécutée est notée aussi par l'accord entre la valeur qu'elle produit
  et les propriétés qu'une ligne à cette place devrait produire (prédicteur appris sur les traces des références d'entraînement) ;
  posé en dernier, devant toutes les autres classes.
- `--reseau <modèle>` (C6) : un AUTRE moteur, la recherche à réseau de `boucle.RechercheBoucle` (`moteur_reseau`).
- `--ordre-effets compositions` (lot 2, 4 novembre 2026) : avec `--compositions K --effets K`, les compositions sont essayées AVANT les
  propositions d'I1 (défaut « i1 » : l'ordre de la passe du 4 novembre).
- `--concours` (lot 2, `concours.py`) : les compositions (`--compositions K`), les propositions d'I1 (`--effets K`) et les composés de
  takalaya (`--composes K`, `composes.py`) sont TOUS essayés avant la recherche, et leurs verts départagés sans la référence (batterie
  d'I6, sorte attendue, littéral recopié, exceptions sur 200 entrées tirées, accord de sources distinctes, plus petite composition,
  fréquence du corpus pour l'énoncé) ; le gagnant est rendu, sinon la recherche d'I2 continue. Avec `--accord`, le même départage choisit
  parmi tous les verts (concours et recherche) au lieu de la règle d'I6.
- Lot 3 (4 novembre 2026), avec `--concours` :
  `--departage appris` (`departage.py`) : les classes de verts sont départagées par un score appris sur les classes de MBPP train et de
  la fabrique d'I4 (poids dans `data/raisonnement/lot3/departage.json`) au lieu de l'ordre fixe « relecteur, coût, constantes, masse » ;
  défaut : la règle du lot 2 (`concours.REGLE`), inchangée. Tout autre nom de `concours.REGLES` est accepté aussi.
  `--exemples-a-part` (`exemples.py`) : le concours lit l'énoncé SANS ses exemples (`>>> f(5, 3)` / `7.5` de HumanEval 45) et les
  exemples comme assertions visibles ; un littéral d'exemple n'est plus une constante de l'énoncé. Sans effet sur MBPP (énoncés sans
  exemples).
  `--refus` (`batterie_riche.py`) : un vert qui contredit la batterie riche sur une entrée cohérente avec l'énoncé, ou qui lève sur plus
  de la moitié de ces entrées, n'est pas rendu (concours, recherche d'I2 et accord) ; sans autre vert, la tâche finit sans réponse
  (« refusées » au bilan). `--seuil-refus P` : refuse aussi un gagnant du score appris de P(juste) < P.
- `--base-composes <chemin>` (lot 3) : la base des composés lue par `--composes` (défaut `lot2/composes.rkyv` ; le contrôle de recopie
  prend `lot2/composes-sans-mbpp.rkyv`). `--base-compositions <chemin | aucune>` (lot 3) : la table des compositions justes de MBPP train
  d'I5 (`compositions.rkyv`) ; « aucune » = table vide (le contrôle de recopie : aucune connaissance tirée des références de MBPP train).
- Lot 4 (4 novembre 2026), avec `--concours` :
  `--corps K` (`corps.py`) : les corps ENTIERS des fonctions d'entraînement dont l'énoncé ressemble (calque `lot4/corps.rkyv`), adaptés
  aux paramètres de la tâche, tels quels ou avec une feuille changée (opérateur, entier, méthode, natif), K candidats criblés sur les
  assertions visibles ; leurs verts entrent au concours (source « corps »). MBPP train 682 (« multiply two lists using map and
  lambda ») : le corps de 618 (« divide two lists… ») avec `/` → `*`. `--corps-sources corpus,fabrique` : sans les corps de MBPP train
  (contrôle de recopie).
  `--boucles K` (`boucles.py`) : des boucles à trous (« filtre », « ajout », « somme des tours », « recherche », « pli »…) dont chaque
  trou est rempli contre les valeurs intermédiaires déduites de la sortie, tour par tour ; K verts gardés (source « boucles »).
  `--departage appris4` (`departage_lot4.py`, poids `data/raisonnement/lot4/departage.json`) : le score du lot 3 avec la contrainte
  de signe sur le littéral d'exemple, l'indice littéral, le signe moins d'une constante qui ne coûte plus une opération, et les traits
  des sources neuves.
Une pièce dont le module manque lève `PieceAbsente` avec son nom.

Commandes (depuis `poc/`) :
    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.systeme lancer --cote validation --budget 1000 --appris
    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.systeme lancer --cote test --budget 1000 --ouvriers 2 --sortie base
    ../.venv/bin/python -m code_sachable.systeme bilan <nom>          # relit un .jsonl (même partiel) et écrit son bilan
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

MESURES = RACINE_POC / "data" / "raisonnement" / "assemblage-minuit"   # `--dossier <nom>` : poc/data/raisonnement/<nom>/ (lot 2)
BUDGETS = (10, 100, 1000, 10_000)

# les modules des pièces de ce soir : option → module importé (rien n'est modifié dans ces modules)
PIECES = {"effets": "code_sachable.effets", "appris": "code_sachable.abstractions", "blocs": "code_sachable.recherche_blocs",
          "lignes": "code_sachable.lignes", "compositions": "code_sachable.compositions", "accord": "code_sachable.accord",
          "reseau": "code_sachable.boucle", "verif_lignes": "code_sachable.verif_lignes", "concours": "code_sachable.concours",
          "composes": "code_sachable.composes", "corps": "code_sachable.corps", "boucles": "code_sachable.boucles"}


class PieceAbsente(RuntimeError):
    """Une option demandée dont le module n'est pas (encore) dans le dépôt, ou ne porte pas ce que le lanceur attend."""


def piece(nom: str):
    try:
        return importlib.import_module(PIECES[nom])
    except ImportError as x:
        raise PieceAbsente(f"pièce « {nom} » ({PIECES[nom]}) absente : {x}") from x


# ═══════════════════════════════ 1. les fonctions apprises d'I3 posées sur le solveur par les valeurs ═══════════════════════════════

class _AvecAppris:
    """Mélange posé devant la classe du solveur (par les valeurs ou par les blocs). `_fonctions` (nom → `abstractions.Fonction`) et
    `_setup_appris` (imports + sources des 88 fonctions) sont posés sur l'instance par `construire`."""

    _fonctions: dict = {}
    _setup_appris: str = ""

    def _constructible(self, g, profondeur):
        if isinstance(g, str) and g.startswith("appris:"):
            return profondeur < 2
        return super()._constructible(g, profondeur)

    def _modele(self, valeur, site, profondeur):
        if isinstance(valeur, str) and valeur.startswith("appris:"):
            from code_sachable.solveur import Trou
            f = self._fonctions[valeur[len("appris:"):]]
            n = f.d["parametres"]
            sites = f.d.get("sites_parametres") or ["Call.args"] * n
            trous = tuple(Trou("expr", i + 1, site=sites[i], profondeur=profondeur + 1) for i in range(n))
            return (f"{f.nom}(" + ", ".join(f"__h{i + 1}__" for i in range(n)) + ")", trous, n, 0)
        return super()._modele(valeur, site, profondeur)

    def depart(self, tache: dict):
        # la portée se lit sur la tâche d'origine (sans les définitions apprises) ; les exécutions lisent `self.tache["setup"]`
        e = super().depart(self._tache_origine)
        self.tache = tache
        return e

    def resoudre(self, tache: dict, bac, tests_filtre: list[str], tests_caches: list[str] | None = None) -> dict:
        self._tache_origine = tache
        avec = dict(tache, setup=(tache.get("setup") or "") + "\n" + self._setup_appris)
        r = super().resoudre(avec, bac, tests_filtre, tests_caches)
        if r.get("resolu"):
            prog = r["programme"]
            emplois = [f for nom, f in self._fonctions.items() if nom + "(" in prog]
            if emplois:
                imports = sorted({i for f in emplois for i in f.d["imports"]})
                r["programme"] = "".join(i + "\n" for i in imports) + "".join(f.d["source"] for f in emplois) + prog
                r["emploie_appris"] = sorted(f.nom for f in emplois)
        return r


# ═══════════════════════════════ 2. la composition ═══════════════════════════════

OPTIONS_DEFAUT = {"effets": 0, "lam_e": 2.0, "appris": False, "blocs": False, "lignes": False, "compositions": 0,
                  "accord": False, "verif_lignes": False, "reseau": None, "lam": 4.0, "lam_o": 4.0,
                  "concours": False, "composes": 0, "ordre_effets": "i1",
                  "departage": None, "exemples_a_part": False, "refus": False, "seuil_refus": None,
                  "base_composes": None, "base_compositions": None,
                  "corps": 0, "boucles": 0, "corps_sources": None}


def poser_les_bases(o: dict) -> None:
    """Lot 3 : les bases de connaissance choisies par option, posées dans CE processus (chaque ouvrier de `lancer` appelle `construire`).
    `base_composes` : chemin d'une base de composés (`composes.utiliser_base`) ; `base_compositions` : chemin de la table des compositions
    justes d'I5, ou « aucune » (table vide)."""
    if o.get("base_composes"):
        from code_sachable import composes
        chemin = Path(o["base_composes"])
        if not chemin.is_absolute():
            chemin = RACINE_POC / chemin
        if not chemin.exists():
            raise PieceAbsente(f"base de composés absente : {chemin}")
        composes.utiliser_base(chemin)
        import code_sachable.concours as co
        co._TABLE.clear()
    if o.get("base_compositions"):
        import code_sachable.compositions as cm
        cm._CONNUES.clear()
        if o["base_compositions"] == "aucune":
            cm._CONNUES.append({})
        else:
            chemin = Path(o["base_compositions"])
            if not chemin.is_absolute():
                chemin = RACINE_POC / chemin
            if not chemin.exists():
                raise PieceAbsente(f"table des compositions absente : {chemin}")
            cm.compositions_connues(chemin)
    if o.get("corps_sources"):
        from code_sachable import corps
        corps.utiliser_sources(o["corps_sources"].split(","))
    if o.get("seuil_refus") is not None:
        from code_sachable import departage
        departage.SEUIL_REFUS = float(o["seuil_refus"])


def construire(options: dict, budget: int, temps: float):
    """Le moteur de recherche de la composition `options` (clés de `OPTIONS_DEFAUT`). Rend un objet dont `resoudre(tache, bac,
    tests)` rend le dictionnaire de `recherche_valeurs` (`resolu`, `essayes`, `programme`, `secondes`, `fin`, `stats`)."""
    o = dict(OPTIONS_DEFAUT, **options)
    if o["reseau"]:
        return moteur_reseau(o, budget, temps)
    poser_les_bases(o)
    from code_sachable.enonce import tuteurs_enonce
    T = tuteurs_enonce()
    reglages = {"lam": o["lam"], "lam_o": o["lam_o"]}
    if o["effets"]:
        piece("effets")
        reglages.update(effets=o["effets"], lam_e=o["lam_e"], effets_filtre=True)
    if o["accord"]:
        piece("accord")             # l'accord agit après la recherche (`resoudre_avec_accord`), pas dans le moteur
    if o["verif_lignes"]:
        piece("verif_lignes")       # I7 : vérification ligne par ligne contre des valeurs intermédiaires attendues (posée en dernier)
    fonctions, setup = {}, ""
    if o["appris"]:
        ab = piece("appris")
        donnees = json.loads((ab.SORTIE / "appris.json").read_text(encoding="utf-8"))
        T = ab.ListesAppris(T, donnees)
        fonctions = {f.nom: f for f in T.fonctions}
        imports = sorted({i for f in T.fonctions for i in f.d["imports"]})
        setup = "".join(i + "\n" for i in imports) + "".join(f.d["source"] for f in T.fonctions)
    if o["concours"]:
        moteur = moteur_concours(T, o, budget, temps, reglages)
    elif o["lignes"] or o["compositions"]:
        moteur = moteur_i5(T, o, budget, temps, reglages)
    elif o["blocs"]:
        moteur = piece("blocs").solveur_blocs(T, budget, temps, **reglages)
    else:
        from code_sachable.recherche_valeurs import solveur_valeurs
        moteur = solveur_valeurs(T, budget, temps, **reglages)
    if o["appris"]:
        moteur.__class__ = type("SolveurAssemble", (_AvecAppris, type(moteur)), {})
        moteur._fonctions = fonctions
        moteur._setup_appris = setup
    if o["verif_lignes"]:
        # I7 (`verif_lignes.brancher`) : le mélange `AvecVerifLignes` posé devant toute autre classe, réglages `REGLAGES_I7`
        moteur = piece("verif_lignes").brancher(moteur)
    return moteur


def moteur_i5(T, o: dict, budget: int, temps: float, reglages: dict):
    """Le solveur d'I5 (`lignes.solveur_i5` : la recherche d'I2 avec, au trou d'instruction, les gabarits de ligne à côté des formes
    (`--lignes`), et, avant la recherche, les k premières compositions d'effets (`--compositions k`) après les propositions d'I1
    (`--effets`)). `solveur_i5` construit sa classe sur `recherche_valeurs.solveur_valeurs`, qu'il importe à l'appel ; avec `--blocs`,
    ce nom est remplacé PENDANT l'appel par `recherche_blocs.solveur_blocs` (qui, lui, a lié `solveur_valeurs` à son import et n'est pas
    touché) : la classe d'I5 se pose alors sur le moteur des blocs. Aucun fichier d'I2 ou d'I5 n'est modifié ; le nom est rendu après."""
    li = piece("lignes")
    if o["compositions"]:
        piece("compositions")
    R = {k: v for k, v in reglages.items() if k not in ("effets",)}

    def fabriquer():
        return li.solveur_i5(T, budget, temps, lignes=bool(o["lignes"]), compositions=int(o["compositions"]),
                             effets=int(o["effets"]), ordre_effets=o["ordre_effets"], **R)

    return _sur_les_blocs(o, fabriquer)


def _sur_les_blocs(o: dict, fabriquer):
    """`fabriquer()` (qui construit sa classe sur `recherche_valeurs.solveur_valeurs`) ; avec `--blocs`, ce nom est remplacé PENDANT
    l'appel par `recherche_blocs.solveur_blocs`, puis rendu."""
    if not o["blocs"]:
        return fabriquer()
    import code_sachable.recherche_valeurs as rv
    sb = piece("blocs").solveur_blocs
    avant = rv.solveur_valeurs
    rv.solveur_valeurs = lambda T_, b_, t_, **r_: sb(T_, b_, t_, **r_)
    try:
        return fabriquer()
    finally:
        rv.solveur_valeurs = avant


def moteur_concours(T, o: dict, budget: int, temps: float, reglages: dict):
    """Le solveur du concours (lot 2, `concours.solveur_concours`) : le solveur d'I5 (gabarits de ligne si `--lignes`, sur les blocs si
    `--blocs`) dont les programmes essayés avant la recherche sont les verts départagés des compositions (`--compositions K`), d'I1
    (`--effets K`) et des composés de takalaya (`--composes K`)."""
    co = piece("concours")
    if o["composes"]:
        piece("composes")
    lot4 = {}
    if o.get("corps"):
        c = piece("corps")
        if not c.BASE_ACTIVE[0].exists():
            raise PieceAbsente(f"calque des corps absent : {c.BASE_ACTIVE[0]}")
        lot4["k_corps"] = int(o["corps"])
    if o.get("boucles"):
        b = piece("boucles")
        if not b.CHEMIN_BASE.exists():
            raise PieceAbsente(f"calque des boucles absent : {b.CHEMIN_BASE}")
        lot4["k_boucles"] = int(o["boucles"])
    R = {k: v for k, v in reglages.items() if k not in ("effets",)}

    lot3 = {}
    if o.get("departage"):
        if o["departage"] not in ("appris", "appris4") and not o["departage"].startswith(("appris:", "appris4:")) \
                and o["departage"] not in co.REGLES:
            raise PieceAbsente(f"règle de départage inconnue : {o['departage']}")
        lot3["regle"] = o["departage"]
        if o["departage"].startswith("appris4"):
            from code_sachable import departage_lot4
            if departage_lot4.charger(o["departage"].split(":", 1)[1] if ":" in o["departage"] else None) is None:
                raise PieceAbsente(f"modèle du départage du lot 4 absent : {departage_lot4.MODELE}")
        elif o["departage"].startswith("appris"):
            from code_sachable import departage
            if departage.charger(o["departage"].split(":", 1)[1] if ":" in o["departage"] else None) is None:
                raise PieceAbsente(f"modèle du départage appris absent : {departage.MODELE}")
    if o.get("exemples_a_part"):
        lot3["exemples_a_part"] = True
    if o.get("refus"):
        lot3["refus"] = True

    def fabriquer():
        return co.solveur_concours(T, budget, temps, k_compositions=int(o["compositions"]), k_effets=int(o["effets"]),
                                   k_composes=int(o["composes"]), lignes=bool(o["lignes"]), **lot3, **lot4, **R)

    return _sur_les_blocs(o, fabriquer)


LAM_RESEAU = 1.0     # le réglage de C4 suite / C6 : score log p_tuteur + 1 · log p_réseau


def moteur_reseau(o: dict, budget: int, temps: float):
    """Un AUTRE moteur, pas une option posée sur la base : la recherche à réseau de C6 (`boucle.RechercheBoucle`, meilleur d'abord dans
    les listes du tuteur de l'énoncé, score log p_tuteur + λ · log p_réseau, bornes de C3), avec le marcheur `o["reseau"]` (nom de
    `data/modeles/<nom>.pt`). Elle n'exécute aucun début de programme : rien de la recherche par les valeurs (I2) ne s'y pose ;
    `--appris` s'y branche par `boucle._environnement_et_tuteurs(appris=True)`. Les autres options sont refusées (`PieceAbsente`)."""
    for k in ("effets", "blocs", "lignes", "compositions", "verif_lignes", "accord", "concours", "composes", "corps", "boucles"):
        if o[k]:
            raise PieceAbsente(f"« --{k} » ne se pose pas sur la recherche à réseau de C6 (autre moteur)")
    bo = piece("reseau")
    import torch
    from code_sachable.entrainer import charger
    from code_sachable.marcheur import Politique
    torch.set_num_threads(2)
    T, env = bo._environnement_et_tuteurs(o["appris"])
    dev = torch.device("cpu")        # consigne commune : pas de carte graphique (C6 passait par `entrainer.appareil`, la carte)
    pol = Politique(charger(o["reseau"], dev), dev)
    m = bo.RechercheBoucle(env, pol, LAM_RESEAU, budget, temps, verts_max=1)
    m._tuteurs, m._env = T, env
    return m


def vider_caches(moteur) -> None:
    """Après un `MemoryError` (C6 : la borne de 6 Go atteinte vers la 260ᵉ tâche par les caches des tuteurs qui grossissent) : vide les
    caches connus du moteur et de ses tuteurs (les listes sont recalculées : sans effet sur la recherche)."""
    import gc
    for obj in (moteur, getattr(moteur, "T", None), getattr(getattr(moteur, "T", None), "_b", None),
                getattr(moteur, "_tuteurs", None), getattr(getattr(moteur, "_tuteurs", None), "_b", None), getattr(moteur, "_env", None)):
        if obj is None:
            continue
        for nom in ("_cache", "_listes", "_parse", "_memo"):
            c = getattr(obj, nom, None)
            if isinstance(c, dict):
                c.clear()
    gc.collect()


# ═══════════════════════════════ 2 bis. l'accord d'I6 : continuer jusqu'au budget, choisir le vert par l'accord ═══════════════════════════════

REGLE_ACCORD = None                           # None : la règle par défaut d'I6 (`accord.REGLE_PAR_DEFAUT`, « batterie » depuis 79f378b)
VERTS_MAX_ACCORD = 200                       # au-delà, seuls les 200 premiers verts sont exécutés pour l'accord (borne de temps)


def _bac_qui_continue(bac):
    """`accord.BacQuiContinue` dont l'écriture de `delai` va au vrai bac : la recherche par les valeurs pose `bac.delai = 0,2 s` avant
    d'exécuter ses débuts de programme ; sur l'enveloppe d'I6 telle quelle, ce délai resterait sur l'enveloppe et les débuts
    tourneraient avec le délai du vrai bac (0,5 s)."""
    from code_sachable.accord import BacQuiContinue

    class Continue(BacQuiContinue):
        def __setattr__(self, nom, v):
            if nom == "delai":
                setattr(self._bac, nom, v)
            else:
                object.__setattr__(self, nom, v)

    return Continue(bac)


def resoudre_avec_accord(moteur, t: dict, bac, budget: int, juges) -> dict:
    """La recherche va jusqu'au budget en gardant TOUS les verts (I6, `BacQuiContinue`) ; le vert rendu à chaque budget (10, 100,
    1 000…) est choisi par la règle d'accord d'I6 parmi les verts de rang ≤ ce budget, sans la référence. Le premier vert (ce que la
    même recherche rendrait sans l'accord) est jugé aussi : une mesure avec l'accord donne les deux colonnes.
    Sortie : le dictionnaire de la recherche, où `programme` / `essayes` / `juste_*` sont ceux du vert choisi au budget de la mesure,
    plus `par_budget` {b: {programme, essayes, juste_ancien, juste_strict}} et `premier` (même forme)."""
    from code_sachable.accord import REGLE_PAR_DEFAUT, Choix, comportements
    regle = REGLE_ACCORD or REGLE_PAR_DEFAUT
    juger_reponse, juger_strict, oracle = juges
    b = _bac_qui_continue(bac)
    r = moteur.resoudre(t, b, t["tests"])
    verts = [v for v in b.verts if v["essayes"] <= budget][:VERTS_MAX_ACCORD]
    if hasattr(moteur, "_fonctions"):                    # les fonctions apprises employées : leurs définitions en tête
        for v in verts:
            emplois = [f for nom, f in moteur._fonctions.items() if nom + "(" in v["programme"]]
            if emplois:
                imports = sorted({i for f in emplois for i in f.d["imports"]})
                v["programme"] = "".join(i + "\n" for i in imports) + "".join(f.d["source"] for f in emplois) + v["programme"]
    r["verts"] = len(b.verts)
    for k in ("programme", "logp", "choix"):
        r.pop(k, None)
    if not verts:
        r["resolu"] = False
        return r
    t0 = time.perf_counter()
    if getattr(moteur, "_concours", None) is not None:
        # le concours du lot 2 : le même départage sur tous les verts (ceux du concours et ceux de la recherche)
        from code_sachable.concours import choisir_avec_accord
        choisir = choisir_avec_accord(moteur, t, verts, bac)["choisir"]
        regle = "concours"
    else:
        comp = comportements(t, [v["programme"] for v in verts], bac)
        ch = Choix(t, verts, comp)

        def choisir(bb: int):
            return ch.choisir(regle, bb)
    juges_faits: dict = {}

    def juger(i: int) -> dict:
        p = verts[i]["programme"]
        if p not in juges_faits:
            j = {"programme": p}
            try:
                j["juste_ancien"] = juger_reponse(t, p, bac)["juste"]
                if t["id"] in oracle:
                    js = juger_strict(t, p, bac, oracle[t["id"]])
                    j["verdict_strict"], j["juste_strict"] = js["verdict"], js["juste_strict"]
            except Exception as x:  # noqa: BLE001 — un juge qui lève (MBPP 55, OverflowError avant le lot 2) : compté faux, noté
                j.setdefault("juste_ancien", False)
                j["juste_strict"], j["verdict_strict"] = False, "erreur du juge"
                j["erreur_juge"] = f"{type(x).__name__}: {x}"[:200]
            juges_faits[p] = j
        return dict(juges_faits[p], essayes=verts[i]["essayes"])

    r["par_budget"] = {}
    for bb in BUDGETS:
        if bb > budget:
            break
        i = choisir(bb)
        if i is not None:
            r["par_budget"][str(bb)] = juger(i)
    r["premier"] = juger(0)
    r["secondes accord"] = round(time.perf_counter() - t0, 2)
    r["règle accord"] = regle
    final = r["par_budget"][max(r["par_budget"], key=int)] if r["par_budget"] else None
    r["resolu"] = final is not None
    if final is None and (getattr(moteur, "_options_concours", None) or {}).get("refus"):
        r["refus"] = ["accord : tous les verts refusés"]
    if final:
        r.update(programme=final["programme"], essayes=final["essayes"], juste_ancien=final["juste_ancien"])
        if "juste_strict" in final:
            r["juste_strict"], r["verdict_strict"] = final["juste_strict"], final["verdict_strict"]
        if hasattr(moteur, "_fonctions"):
            # le compteur des fonctions apprises sous l'accord (lot 2) : `_AvecAppris.resoudre` ne le pose que sur le premier vert
            # rendu ; sous l'accord, le vert rendu est choisi ici
            emplois = sorted(nom for nom in moteur._fonctions if nom + "(" in final["programme"])
            if emplois:
                r["emploie_appris"] = emplois
            else:
                r.pop("emploie_appris", None)
    return r


def nom_de_composition(options: dict) -> str:
    o = dict(OPTIONS_DEFAUT, **options)
    parts = []
    if o["effets"]:
        parts.append(f"effets{o['effets']}" + (f"-lame{o['lam_e']:g}" if o["lam_e"] != 2.0 else ""))
    for k in ("appris", "blocs", "lignes", "verif_lignes", "accord", "concours"):
        if o[k]:
            parts.append(k)
    if o["compositions"]:
        parts.append(f"compositions{int(o['compositions'])}")
    if o["composes"]:
        parts.append(f"composes{int(o['composes'])}")
    if o["ordre_effets"] != "i1":
        parts.append(f"ordre-{o['ordre_effets']}")
    if o.get("departage"):
        parts.append("departage-" + o["departage"].split(":", 1)[0])
    if o.get("exemples_a_part"):
        parts.append("exemples-a-part")
    if o.get("refus"):
        parts.append("refus" + (f"{o['seuil_refus']:g}" if o.get("seuil_refus") is not None else ""))
    if o.get("base_composes"):
        parts.append("composes-" + Path(o["base_composes"]).stem)
    if o.get("base_compositions"):
        parts.append("compositions-" + Path(o["base_compositions"]).stem)
    if o.get("corps"):
        parts.append(f"corps{int(o['corps'])}")
    if o.get("boucles"):
        parts.append(f"boucles{int(o['boucles'])}")
    if o.get("corps_sources"):
        parts.append("corps-sources-" + o["corps_sources"].replace(",", "-"))
    if o["reseau"]:
        parts.append("reseau-" + Path(o["reseau"]).stem)
    if (o["lam"], o["lam_o"]) != (4.0, 4.0):
        parts.append(f"lam{o['lam']:g}-lamo{o['lam_o']:g}")
    return "+".join(parts) or "base"


# ═══════════════════════════════ 3. la mesure ═══════════════════════════════

def taches(jeu: str, cote: str, limite: int | None = None, ids: list[str] | None = None) -> list[dict]:
    from code_sachable.recherche_valeurs import _taches
    return _taches(jeu, cote, limite, ids)


def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    from code_sachable.recherche_valeurs import _borner_memoire
    _borner_memoire()
    from code_sachable.bac import Bac
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import juger_strict, lire_oracle
    ts = taches(a["jeu"], a["cote"], a["limite"], a.get("ids"))
    moteur = construire(a["options"], a["budget"], a["temps"])
    oracle = lire_oracle(a["jeu"])
    faits = set(a.get("faits") or ())
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(ts):
            if k % ouvriers != rang or t["id"] in faits:
                continue
            def une_fois():
                if a["options"].get("accord"):
                    return resoudre_avec_accord(moteur, t, bac, a["budget"], juges=(juger_reponse, juger_strict, oracle))
                return moteur.resoudre(t, bac, t["tests"])

            try:
                try:
                    r = une_fois()
                except MemoryError:
                    vider_caches(moteur)              # second essai, caches vidés (incident du tour 0 de C6)
                    r = une_fois()
                    r["second essai"] = "MemoryError"
            except MemoryError:
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": "MemoryError"}
            except Exception as x:  # noqa: BLE001 — une erreur sur une tâche n'arrête pas l'ouvrier
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:300]}
            if r.get("resolu") and "juste_ancien" not in r:
                try:
                    r.update(juger_reponse(t, r["programme"], bac))
                    r["juste_ancien"] = r.pop("juste")
                    if t["id"] in oracle:
                        js = juger_strict(t, r["programme"], bac, oracle[t["id"]])
                        r["verdict_strict"] = js["verdict"]
                        r["juste_strict"] = js["juste_strict"]
                except Exception as x:  # noqa: BLE001
                    r["erreur_juge"] = f"{type(x).__name__}: {x}"[:300]
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


def bilan(resultats: list[dict], n: int) -> dict:
    """Verts, justes (ancien juge, juge strict, strict corrigé par la lecture de C4c) par budget ; temps ; fins."""
    from code_sachable.juge_strict import juste_a_la_lecture
    verts = [r for r in resultats if r.get("resolu")]
    secs = sorted(r.get("secondes", 0) for r in resultats)

    def choix(r: dict, b: int, cle: str | None) -> dict | None:
        """Le vert rendu au budget b (avec l'accord : celui choisi parmi les verts de rang ≤ b ; sinon le premier vert si son rang ≤ b)."""
        if not r.get("resolu"):
            return None
        if cle == "premier":
            x = r.get("premier")
        elif "par_budget" in r:
            ks = [int(k) for k in r["par_budget"] if int(k) <= b]
            x = r["par_budget"][str(max(ks))] if ks else None
        else:
            x = r
        return x if x is not None and x["essayes"] <= b else None

    def compte(juge, cle=None) -> dict:
        out = {}
        for b in BUDGETS:
            k = 0
            for r in resultats:
                x = choix(r, b, cle)
                if x is not None and juge(r, x):
                    k += 1
            out[b] = k
        return out

    j_vert = lambda r, x: True  # noqa: E731
    j_anc = lambda r, x: bool(x.get("juste_ancien"))  # noqa: E731
    j_str = lambda r, x: bool(x.get("juste_strict"))  # noqa: E731
    j_lec = lambda r, x: juste_a_la_lecture({"id": r["id"], "vert": True, "juste_strict": x.get("juste_strict"),  # noqa: E731
                                             "programme": x.get("programme")})
    sortie = {"tâches": n, "faites": len(resultats),
              "verts par budget": compte(j_vert),
              "justes ancien par budget": compte(j_anc),
              "justes strict par budget": compte(j_str),
              "strict corrigé par la lecture par budget": compte(j_lec)}
    if any("premier" in r for r in resultats):
        sortie.update({"premier vert : justes strict par budget": compte(j_str, "premier"),
                       "premier vert : justes ancien par budget": compte(j_anc, "premier"),
                       "premier vert : strict corrigé par la lecture": compte(j_lec, "premier")})
    return dict(sortie, **{
            "secondes par tâche (médiane)": secs[len(secs) // 2] if secs else 0,
            "secondes (total)": round(sum(secs)),
            "fins": dict(Counter(r.get("fin", "?") for r in resultats)),
            "erreurs": sum(1 for r in resultats if "erreur" in r),
            "emploie appris": sum(1 for r in verts if r.get("emploie_appris")),
            "vert par les effets": sum(1 for r in verts if (r.get("stats") or {}).get("vert par les effets")),
            "vert par le concours": sum(1 for r in verts if r.get("par") == "concours"),
            "refusées (sans réponse, lot 3)": sum(1 for r in resultats if r.get("refus") and not r.get("resolu")),
            "justes strict": sorted(r["id"] for r in verts if r.get("juste_strict")),
            "verts": sorted(r["id"] for r in verts)})


def lire(nom: str) -> list[dict]:
    """Les résultats d'une mesure : le `.jsonl` final, sinon les `.part*.jsonl` en cours (mesure partielle)."""
    final = MESURES / f"{nom}.jsonl"
    chemins = [final] if final.exists() else sorted(MESURES.glob(f"{nom}.part*.jsonl"))
    out = {}
    for c in chemins:
        for l in c.open(encoding="utf-8"):
            if l.strip():
                r = json.loads(l)
                out[r["id"]] = r
    return sorted(out.values(), key=lambda r: r["id"])


def lancer(a: dict) -> dict:
    import multiprocessing as mp
    MESURES.mkdir(parents=True, exist_ok=True)
    n = len(taches(a["jeu"], a["cote"], a["limite"], a.get("ids")))
    nom = a["sortie"]
    t0 = time.perf_counter()
    anciens = []
    if a.get("reprendre"):
        anciens = [r for r in lire(nom) if "erreur" not in r]
        a = dict(a, faits=[r["id"] for r in anciens])
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(a["ouvriers"]):
        chemin = str(MESURES / f"{nom}.part{r}.jsonl")
        if a.get("reprendre") and Path(chemin).exists():
            Path(chemin).rename(chemin + f".avant{int(time.time())}")
        chemins.append(chemin)
        p = ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, chemin))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    vus = {r["id"]: r for r in anciens}
    for c in chemins:
        for l in open(c, encoding="utf-8"):
            r = json.loads(l)
            vus[r["id"]] = r
    resultats = sorted(vus.values(), key=lambda r: r["id"])
    with (MESURES / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    b = bilan(resultats, n)
    b.update(options=a["options"], composition=nom_de_composition(a["options"]), budget=a["budget"], temps=a["temps"],
             jeu=a["jeu"], cote=a["cote"], secondes_au_mur=round(time.perf_counter() - t0))
    (MESURES / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(nom, json.dumps({k: v for k, v in b.items() if k not in ("justes strict", "verts")}, ensure_ascii=False), flush=True)
    return b


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("lancer")
    x.add_argument("--jeu", default="mbpp-full")
    x.add_argument("--cote", default="validation")
    x.add_argument("--limite", type=int, default=None)
    x.add_argument("--ids", default=None, help="identifiants séparés par des virgules")
    x.add_argument("--budget", type=int, default=1000)
    x.add_argument("--temps", type=float, default=90.0)
    x.add_argument("--ouvriers", type=int, default=2)
    x.add_argument("--sortie", default=None)
    x.add_argument("--reprendre", action="store_true")
    x.add_argument("--dossier", default=None, help="dossier de sortie sous poc/data/raisonnement/ (défaut : assemblage-minuit)")
    x.add_argument("--effets", type=int, default=0, help="I1 : propositions exactes essayées d'abord (filtrées)")
    x.add_argument("--lam-e", type=float, default=2.0)
    x.add_argument("--lam", type=float, default=4.0)
    x.add_argument("--lam-o", type=float, default=4.0)
    for k in ("appris", "blocs", "lignes", "verif_lignes", "accord", "concours"):
        x.add_argument("--" + k.replace("_", "-"), dest=k, action="store_true")
    x.add_argument("--composes", type=int, default=0, help="lot 2 : k composés de takalaya proposés (avec --concours)")
    x.add_argument("--ordre-effets", default="i1", choices=("i1", "compositions"))
    x.add_argument("--compositions", type=int, default=0, help="I5 : k compositions d'effets essayées d'abord (après I1)")
    x.add_argument("--departage", default=None, help="lot 3 : « appris » (score appris) ou un nom de concours.REGLES (avec --concours)")
    x.add_argument("--exemples-a-part", dest="exemples_a_part", action="store_true",
                   help="lot 3 : le concours lit les exemples de l'énoncé comme assertions, pas comme constantes de l'énoncé")
    x.add_argument("--refus", action="store_true", help="lot 3 : refuser un vert qui contredit la batterie riche (avec --concours)")
    x.add_argument("--seuil-refus", dest="seuil_refus", type=float, default=None,
                   help="lot 3 : refuser aussi un gagnant du score appris de P(juste) plus basse")
    x.add_argument("--base-composes", dest="base_composes", default=None, help="lot 3 : chemin de la base des composés")
    x.add_argument("--base-compositions", dest="base_compositions", default=None,
                   help="lot 3 : chemin de la table des compositions justes d'I5, ou « aucune »")
    x.add_argument("--corps", type=int, default=0, help="lot 4 : k candidats criblés des corps entiers qui ressemblent (avec --concours)")
    x.add_argument("--boucles", type=int, default=0, help="lot 4 : k boucles vertes gardées (ossature à trous, avec --concours)")
    x.add_argument("--corps-sources", dest="corps_sources", default=None,
                   help="lot 4 : sources des corps proposés (« corpus,fabrique » = sans MBPP train, contrôle de recopie)")
    x.add_argument("--reseau", default=None)
    y = sous.add_parser("bilan")
    y.add_argument("nom")
    y.add_argument("--taches", type=int, default=None)
    y.add_argument("--dossier", default=None)
    a = vars(p.parse_args())
    if a.get("dossier"):
        global MESURES
        MESURES = RACINE_POC / "data" / "raisonnement" / a.pop("dossier")
    if a["commande"] == "bilan":
        rs = lire(a["nom"])
        b = bilan(rs, a["taches"] or len(rs))
        print(json.dumps(b, ensure_ascii=False, indent=1))
        return
    a["options"] = {k: a.pop(k) for k in list(OPTIONS_DEFAUT)}
    a["ids"] = a["ids"].split(",") if a["ids"] else None
    if not a["sortie"]:
        a["sortie"] = (f"{nom_de_composition(a['options'])}-{a['jeu']}-{a['cote']}-b{a['budget']}"
                       + (f"-n{a['limite']}" if a["limite"] else ""))
    lancer(a)


if __name__ == "__main__":
    main()
