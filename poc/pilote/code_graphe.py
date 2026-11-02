"""L'encodeur par propagation du pilote sur le code (PLAN-FUSION F2, 1ᵉʳ novembre 2026) : le réseau lit un CALQUE DE TRAVAIL — des
nœuds de takalaya reliés par leurs arêtes réelles — au lieu d'une liste d'éléments aplatis à traits.

À quoi ça sert : jusqu'ici (`code_etat.Etat`), chaque nœud de la fenêtre devenait une ligne d'entiers faite de traits écrits à la main
(« cible du cadre courant », « dans le fichier de la racine », « son nom est une valeur du but », « nommé par un retour en échec »…), et
rien ne reliait les lignes entre elles : « l'appel n° 7 est dans la fonction n° 3 qui est dans le fichier n° 1 » était trois traits
séparés. Ici :

1. **le calque de travail** d'un pas (`EtatGraphe`) = les éléments pointables d'avant, dans le même ordre (les nœuds de la fenêtre, les
   nœuds neufs cachés, le but de chaque cadre et ses valeurs, l'état, les sites à faire, les résultats, les retours), PLUS leurs voisins
   dans takalaya (le parent de structure, les parties, le calque qui les range, le fichier, les appelants d'une fonction, la chaîne des
   calques jusqu'au fichier) — 50 à 600 nœuds — et **les arêtes réelles** entre eux : `argument#2` (parent → partie, avec le rang), `dans`
   (nœud → calque), `fichier`, `appelle` (site d'appel → fonction), et les liens de la tâche lus dans son calque (`cible` : but → nœud
   visé, `site`, `symbole`, `valeur_de` : valeur → but, `courant` : état → nœud en cours, `nomme` / `échec` : retour → nœuds qu'il nomme,
   `à_faire`, `résultat`). Chaque arête a son inverse (`⁻¹`) : l'information monte et descend.
2. **chaque nœud porte un vecteur de base** calculé depuis ce que takalaya en dit et rien d'autre : son type, son rôle de structure sous
   son parent, son rang dans ce rôle, sa profondeur de calque, le nombre de ses parties et d'appelants, son nom et son texte court (la
   forme) ; neuf, calque, remplacé. Aucun des traits de contexte d'avant.
3. **le réseau** (`PiloteGraphe`) : k tours de propagation (`Propagation`) — à chaque tour, le vecteur d'un nœud reçoit les messages de
   ses voisins entrants, chacun pondéré par une attention qui lit le rôle de l'arête (le plongement du rôle entre dans la clé et dans la
   valeur du message) ; puis les têtes de décision d'avant (`PiloteCode` : la sorte, le pointeur par produit scalaire requête · vecteur du
   nœud, le type accepté, les valeurs, le texte) sur les vecteurs propagés. Un nœud « résumé » (position 0, comme le CLS d'avant) reçoit
   tous les nœuds et n'émet rien : le décodeur le lit par attention croisée avec le reste.
4. **entre deux pas, seul le voisinage modifié est repropagé** (`Vecteurs` : les vecteurs de chaque tour par nœud, gardés d'un pas à
   l'autre ; un nœud dont la ligne et les arêtes entrantes n'ont pas changé et dont aucune source n'a changé au tour d'avant garde son
   vecteur) ; `rembobiner` oublie les vecteurs des nœuds d'une étape jetée.

**Les corrections de la boucle de contrôle (2 novembre 2026, rapport `2026-11-02-plan-fusion-f2-corrections.md`)**, chacune derrière un
trait de l'état pour que les modèles d'avant (F2, F3, F4) voient exactement ce qu'ils ont appris :
- trait `controle` : (a) un drapeau `D_ECRIT` sur la ligne de tout nœud que la version a écrit (créé, remplacé, lié ou délié — une partie ou son
  porteur, renommé, déplacé) ; (b) des arêtes `écrit` (rang 1 : l'étape ouverte, 2 : une étape gardée) de la ligne d'état vers ces nœuds et des
  arêtes `vu` (rang = âge, 1 à 12) vers les derniers nœuds visités ; (c) l'historique du cadre sur la ligne d'état : le symbole de la dernière
  sorte jouée (`sorte:op:délier`), le nombre de fois qu'elle vient d'être jouée d'affilée et son total dans le cadre (catégories 8 et 9) — après
  quatre `délier` identiques, l'état d'avant était un point fixe (les quatre retours lus ne changeaient plus) ;
- trait `noms` : (d) des arêtes `même_nom` entre les nœuds du calque qui portent le même nom (ou, pour un littéral, le même texte) — au plus
  `MEME_NOM_MAX` nœuds par nom — ; pour les commits, les arêtes `message` d'un mot du message vont vers TOUS les nœuds du calque qui portent ce
  nom (plus seulement ceux de la fenêtre : le mot-clé `version=` d'un appel `setup(…)` est une partie, pas un élément) ; la jointure est celle
  de takalaya D151 (`name_keys` / `same_name_edges`, par `VoisinageTakalaya.memes_noms`) ou son équivalent Python sur le nom et le texte court.
Le masque (`code_etat.Constructeur` : sources de `lier` / `délier` / `remplacer` / `renommer` et calque de `créer` dans le sous-arbre où la version
est posée ; rôles déjà à `au_plus` retirés de `lier`) n'est derrière aucun trait : il ne retire que ce que l'environnement refusait après coup.

Interfaces (en Python aujourd'hui ; takalaya D147–D149 — `vectors_get` / `vectors_set`, `neighbors(ids, …)` par lots — les remplaceront
sans toucher au reste) : `Voisinage.arcs(ids)` → les arêtes structurelles de ces nœuds ; `Vecteurs.get / set / rembobiner`.

Exemple : `etat = EtatGraphe(env, obs, vocabulaire, jetons, traits)` ; `etat.lignes()` → les lignes de tous les nœuds (les E premières
sont les éléments pointables) ; `etat.aretes()` → [(source, cible, « arête:argument », rang), …] ; `r = PiloteGraphe(symboles, jetons,
roles_d_arete, d=128, tours=3)` ; `H = r.encoder(lignes, masque, aretes)`.
"""

from __future__ import annotations

import math
from collections import Counter
from pathlib import Path

import numpy as np
import torch
from torch import nn

from pilote.code_demande import EtatDemande
from pilote.code_etat import (CATEGORIES, D_CACHE, D_CALQUE, D_DANS_LA_TACHE, D_NEUF, D_REMPLACE, G_AFAIRE, G_BUT, G_CACHE, G_ETAT, G_NOEUD,
                              G_RESULTAT, G_RETOUR, G_VALEUR, RESULTATS_LUS, SYMBOLES_PAR_ELEMENT, Element, Etat, caches_du_pilote, neufs_par_nom,
                              role_et_rang, seau, sorte_d_une_action)
from pilote.code_modele import RANGS, PiloteCode

NOEUDS_MAX = 600               # nœuds du calque de travail (éléments compris) ; au-delà, les voisins ne sont plus ajoutés
APPELANTS_MAX = 16             # sites d'appel ajoutés par fonction visible
PARTIES_MAX_PAR_NOEUD = 64     # parties ajoutées par nœud visible (toutes celles que `lire` peut ouvrir : un fichier en a 30 à 60)
# les arêtes de la tâche (lues dans le calque de la tâche) et de la structure hors des rôles du schéma
ROLES_DE_TACHE = ("dans", "fichier", "appelle", "cible", "site", "symbole", "valeur_de", "sous_but", "courant", "nomme", "échec",
                  "à_faire", "résultat", "remplace", "message", "écrit", "vu", "même_nom")
# les corrections de la boucle de contrôle (en-tête) : le drapeau « la version a écrit ce nœud » (un bit libre des lignes du calque : les
# drapeaux de contexte d'avant y sont tous à zéro), les derniers nœuds visités reliés à l'état, la borne des nœuds reliés par un même nom
D_ECRIT = D_DANS_LA_TACHE
VUS_LUS = 12
MEME_NOM_MAX = 8
C_REPETITIONS, C_TOTAL_SORTE = 8, 9       # les catégories de la ligne d'état qui portent l'historique du cadre (les 8 premières sont prises)
INVERSE = "⁻¹"
RENVOIS = {"référence", "appelle", "attribut_de", "importe", "hérite"}      # des liens, pas des parties (`convention.parties_de`)
SOI, RESUME = "arête:soi", "arête:résumé"           # ajoutées par l'encodeur, jamais stockées


def ecrits_de_la_version(env) -> dict[int, int]:
    """Les nœuds que la version du code a écrits, avec 1 pour l'étape ouverte (l'essai en cours) et 2 pour une étape gardée : les nœuds créés
    (`$k` vivants), les deux bouts d'un lien lié ou délié (le fichier dont on retire une instruction est écrit, l'instruction aussi), l'ancien
    et le nouveau d'un remplacement, les calques renommés ou déplacés.

    Exemple : après `<op> délier #2472 corps#7 #2542 </op>` dans l'essai en cours → {2472: 1, 2542: 1}."""
    sortie: dict[int, int] = {}
    neufs = neufs_par_nom(env)
    for etape in env.etapes():                         # les gardées d'abord, l'ouverte en dernier : elle l'emporte
        rang = 1 if etape is env.ouvert else 2
        for (de, _, vers), n in etape.liens.items():
            if n:
                sortie[de] = rang
                sortie[vers] = rang
        for ancien, nouveau in etape.remplaces.items():
            sortie[ancien] = rang
            sortie[nouveau] = rang
        for nom in etape.neufs:
            n = neufs.get(nom)
            if n is not None:
                sortie[n] = rang
        for n in (*getattr(etape, "renommes", ()), *getattr(etape, "deplaces", ())):      # absents de l'environnement gelé du jeu v2
            sortie[n] = rang
    return sortie


def historique_du_cadre(env) -> tuple[str | None, int, int]:
    """(la sorte de la dernière action du cadre courant, le nombre de fois qu'elle vient d'être jouée d'affilée, son total dans le cadre),
    lus dans les faits `retour` du calque du cadre ; incrémental (gardé sur l'environnement, seuls les retours nouveaux sont lus).

    Exemple : après `lire #12`, `délier …`, `délier …`, `délier …` → ("op:délier", 3, 3)."""
    cadre = env.cadre
    caches = caches_du_pilote(env).setdefault("historique", {})
    h = caches.setdefault(cadre.calque, {"lus": 0, "dernière": None, "série": 0, "comptes": {}})
    faits = env.journal.membres(cadre.calque, "retour")
    if h["lus"] > len(faits):                          # un retour arrière a effacé des retours : on relit tout
        h.update(lus=0, dernière=None, série=0, comptes={})
    for fait in faits[h["lus"]:]:
        sorte = sorte_d_une_action(env.journal.valeur(fait, "action") or "")
        h["série"] = h["série"] + 1 if sorte == h["dernière"] else 1
        h["dernière"] = sorte
        h["comptes"][sorte] = h["comptes"].get(sorte, 0) + 1
    h["lus"] = len(faits)
    return h["dernière"], h["série"], h["comptes"].get(h["dernière"], 0)


def amorcer_graphe(vocabulaire, env) -> None:
    """Les symboles des arêtes du calque de travail : un par rôle de structure du schéma et par rôle de tâche, avec son inverse."""
    g = env.grammaire
    roles = sorted({r for roles in g.roles.values() for r in roles if not r.startswith("attribut:")} | set(ROLES_DE_TACHE))
    for r in roles:
        vocabulaire.id(f"arête:{r}")
        vocabulaire.id(f"arête:{r}{INVERSE}")
    vocabulaire.id(SOI)
    vocabulaire.id(RESUME)


def roles_d_arete_du_vocabulaire(symboles: list[str]) -> list[str]:
    """La liste compacte des rôles d'arête d'un vocabulaire (ceux qui commencent par « arête: »), dans l'ordre du vocabulaire ; l'indice 0
    est réservé à l'inconnu."""
    return ["<inconnu>"] + [s for s in symboles if s.startswith("arête:")]


# ═══════════════════════════════ le voisinage (interface, puis la version Python sur l'environnement) ═══════════════════════════════

class Voisinage:
    """Ce que takalaya sait des arêtes d'un nœud. `parent(n)` → (parent, rôle « argument#2 ») ou rien ; `parties(n)` → [(rôle, nœud)] ;
    `calque(n)` → le calque qui range n ; `fichier(n)` ; `appelants(f)` → les sites d'appel d'une fonction (bornés). Un autre module
    (takalaya D148, `neighbors(ids, …)` par lots) peut remplacer celui-ci."""

    def parent(self, n: int):
        raise NotImplementedError

    def parties(self, n: int) -> list[tuple[str, int]]:
        raise NotImplementedError

    def calque(self, n: int) -> int | None:
        raise NotImplementedError

    def fichier(self, n: int) -> int | None:
        raise NotImplementedError

    def appelants(self, f: int) -> list[int]:
        raise NotImplementedError


class VoisinageEnvironnement(Voisinage):
    """Le voisinage lu dans l'environnement de la réflexion (`reflexion/environnement.py`, takalaya V3 à travers la version). Ce qui ne
    change pas pour un nœud de la base (parent, calque, fichier, appelants) est gardé sur l'environnement pour toute la tâche ; les
    parties sont relues à chaque pas (la version peut en lier ou délier)."""

    def __init__(self, env, etat: Etat):
        self.env, self.etat = env, etat
        self.c = caches_du_pilote(env).setdefault("graphe", {"parent": {}, "calque": {}, "fichier": {}, "appelants": {}})

    def _base(self, n: int) -> bool:
        return not self.etat.lu(n)[0] and n < caches_du_pilote(self.env)["seuil"]

    def parent(self, n: int):
        if n in self.c["parent"]:
            return self.c["parent"][n]
        try:
            p = self.env.parent(n)
        except Exception:  # noqa: BLE001 — un fait visible, une notion
            p = None
        if p is not None and not isinstance(p[1], str):     # un rôle sans nom (`Monde.parent` rend alors son id) : rôle inconnu
            p = (p[0], "")
        if self._base(n):
            self.c["parent"][n] = p
        return p

    def parties(self, n: int) -> list[tuple[str, int]]:
        garde = self._base(n) and n not in self.etat._sources_des_liens
        if garde and n in self.c.setdefault("parties", {}):
            return self.c["parties"][n]
        try:
            p = self.env.parties(n)
        except Exception:  # noqa: BLE001
            p = []
        if garde:
            self.c["parties"][n] = p
        return p

    def calque(self, n: int) -> int | None:
        if n in self.c["calque"]:
            return self.c["calque"][n]
        try:
            c = self.env.calque_de(n)
        except Exception:  # noqa: BLE001
            c = None
        if self._base(n):
            self.c["calque"][n] = c
        return c

    def fichier(self, n: int) -> int | None:
        return self.etat.lu(n)[8]

    def appelants(self, f: int) -> list[int]:
        if f in self.c["appelants"]:
            return self.c["appelants"][f]
        env = self.env
        try:
            sites = sorted(env.m.sources_in_family(f, env.t.stats, env.t.role("appelle")))[:APPELANTS_MAX]
        except Exception:  # noqa: BLE001
            sites = []
        self.c["appelants"][f] = sites
        return sites


class LigneLue:
    """Ce que takalaya dit d'un nœud de la BASE en une ligne (D150 + D157), colonne par colonne égal à ce que `Etat._lire`,
    `EtatGraphe.role_structurel` et `EtatGraphe.profondeur` lisent nœud par nœud : `type` (le nom du type, ou rien), `calque`, `parent` (le
    parent de structure, ou rien), `role` (le rôle général sous ce parent : « argument ») et `rang` (2 pour `argument#2`), `profondeur` (0 le
    fichier, 1 dessous… ; rien si le nœud n'est pas sous un fichier : un dossier), `parties` (le nombre de parties de structure),
    `appelants` (rien si le module ne rend pas les entrantes par rôle), `nom` (celui que `env.nom_de` rend : un calque ou un nœud nommé),
    `court` (la première ligne de l'étendue, 60 caractères ; rien sans étendue ou sans `short_texts`), `fichier` (le fichier de l'étendue ;
    rien sans étendue), `etendue` (fichier, début, fin) ou rien.

    Exemple (`code-cortex`, la fonction `valeur_en_texte`) : LigneLue("fonction", True, 19815, "corps", 12, 1, 7, 3, "valeur_en_texte",
    "def valeur_en_texte(valeur) -> str:", 19815, (19815, 1240, 1710))."""
    __slots__ = ("type", "calque", "parent", "role", "rang", "profondeur", "parties", "appelants", "nom", "court", "fichier", "etendue")

    def __init__(self, type_, calque, parent, role, rang, profondeur, parties, appelants, nom, court, fichier, etendue):
        self.type, self.calque, self.parent, self.role, self.rang, self.profondeur = type_, calque, parent, role, rang, profondeur
        self.parties, self.appelants, self.nom, self.court, self.fichier, self.etendue = parties, appelants, nom, court, fichier, etendue

    def role_vu(self) -> str:
        """Le rôle tel que `Monde.parent` l'écrit : « argument#2 », « corps » (rang 0)."""
        return f"{self.role}#{self.rang}" if self.rang else self.role


class LecteurTakalaya:
    """Les lectures PAR LOTS de takalaya pour le calque de travail, à la place des six à dix appels Python par nœud et par pas :
    D148 `neighbors_packed` (les arêtes sortantes : parties, calque), D150 + D157 `node_lines` + `names` + `short_texts` (la ligne d'un nœud,
    `LigneLue`), D155 `version_neighbors` (les faits de la version de la tâche : notes, erreurs, cadres, valeurs locales — leurs parties et
    les faits qui les visent), D151 + D156 `name_keys` / `name_key_of_text` (la clé « même nom »). La source : la `Takalaya` CHARGÉE de
    l'environnement (`env.m`) quand son module a ces lectures — le module D155–D159 chargé à la place du module gelé par
    `CORTEX_TAKALAYA_REFLEXION` (`reflexion/module.py`, `code_gel.module_de_la_reflexion`) —, sinon une archive mmap de la base du monde
    ouverte par le module `takalaya` importé (D148 ; sans les faits de la version, sans la clé des nœuds neufs). `disponible(env)` dit si
    l'une des deux voies existe ; `de(env)` rend le lecteur de la tâche (un par environnement, dans `caches_du_pilote`).

    Ce que `precharger(ids)` fait, en quatre appels pour tout le lot : les arêtes sortantes des nœuds donnés, puis `node_lines` des nœuds,
    de leurs cibles et de leurs parents (ceux qui ne sont pas encore lus), `names` des nœuds de nom, `short_texts` ; chaque `LigneLue` est
    gardée pour la tâche (`lignes[n]`) — un nœud de la base ne change pas, sauf ce que la version y touche, que `EtatGraphe` relit en Python
    (`_sources_des_liens`, `etendues_touchees`). Exemple : `L = LecteurTakalaya.de(env)` ; `L.precharger([19818])` ; `L.lignes[19818].court`
    → « def valeur_en_texte(valeur) -> str: » ; `L.arcs[19818]` → [(19818, rôle, cible, famille), …]."""

    NOMMABLES = ("nom", "paramètre", "variable", "nom_importé", "natif", "attribut", "argument_nommé")       # `Environnement.nom_de`
    LARGEUR_DU_COURT = 60
    archives: dict[int, object] = {}            # id(monde.m) → Archive (par processus) : la voie sans la Takalaya chargée

    @staticmethod
    def disponible(env) -> str | None:
        """« chargée » si `env.m` a `node_lines` et `neighbors_packed` (le module D150+ charge la base), « archive » si le module `takalaya`
        importé les a (l'archive mmap de la base, D148), rien sinon."""
        if hasattr(env.m, "node_lines") and hasattr(env.m, "neighbors_packed"):
            return "chargée"
        try:
            import takalaya
        except ImportError:
            return None
        return "archive" if hasattr(takalaya.Archive, "node_lines") and hasattr(takalaya.Archive, "neighbors_packed") else None

    @classmethod
    def de(cls, env) -> "LecteurTakalaya | None":
        caches = caches_du_pilote(env)
        if "lecteur" not in caches:
            voie = cls.disponible(env)
            caches["lecteur"] = cls(env, voie) if voie else None
        return caches["lecteur"]

    def __init__(self, env, voie: str):
        self.env, self.voie = env, voie
        self.src = env.m if voie == "chargée" else self.archive_du_monde(env.monde)
        self.m_version = env.m if voie == "chargée" and hasattr(env.m, "version_neighbors") else None     # D155 : les faits de la version
        self.courts_lus = hasattr(self.src, "short_texts")                                                # D157
        self.cles_lues = self.m_version is not None and hasattr(env.m, "name_key_of_text")                # D151 + D156
        t = env.t
        self.seuil = caches_du_pilote(env)["seuil"]
        self.noms_de_role = env.noms_de_role
        self.noms_de_type = t.noms_de_type
        self.structure = sorted({t.roles[r] for roles in env.grammaire.roles.values() for r in roles
                                 if not r.startswith("attribut:") and role_et_rang(r)[0] not in RENVOIS and r in t.roles})
        self.noms = [t.roles["attribut:nom"]]
        self.fichier_t = t.types["fichier"]
        self.appelle = t.roles.get("appelle")
        self.entrantes = self.appelle is not None                        # `incoming_roles` (D157) ; faux si le module rend trois `bytes`
        self.arcs: dict[int, list] = {}                                   # nœud → ses arêtes sortantes (source, rôle, cible, famille)
        self.lignes: dict[int, LigneLue] = {}
        self.parties_de_fait: dict[int, list[tuple[int, int]]] = {}      # fait → [(rôle, cible)] (D155)
        self.entrantes_de_fait: dict[int, set[tuple[int, int]]] = {}     # fait → {(source, rôle)} : les faits qui le visent
        self.appels = Counter()                                           # le nombre d'appels à takalaya, par lecture (mesure)

    @classmethod
    def archive_du_monde(cls, monde):
        """L'archive mmap de la base du monde (sauvée une fois par monde dans le dossier de travail, 0,4 s pour 158 Mo ; ouverte en 23 µs,
        0 octet résident), par le module `takalaya` importé."""
        import atexit
        import os
        import takalaya
        from pilote.code_gel import RACINE_POC
        try:
            taille = monde.m.allocated()
        except Exception:  # noqa: BLE001 — un module sans `allocated`
            taille = 0
        # l'archive est accrochée au monde lui-même (une clé `id(monde.m)` renaissait pour un autre monde une fois le premier libéré : le
        # calque d'un petit projet lu dans la base d'un autre) ; un monde rechargé (`recharger`) change de taille et se resauve
        garde = getattr(monde, "_archive_du_pilote", None)
        if garde is not None and garde[0] == taille:
            return garde[1]
        dossier = RACINE_POC / "data" / "jeux" / "pilote" / "code-v2-graphe" / "archives"
        dossier.mkdir(parents=True, exist_ok=True)
        chemin = dossier / f"base-{os.getpid()}-{len(cls.archives)}.rkyv"       # un fichier par monde et par processus, effacé à la sortie
        monde.m.save(str(chemin))
        a = takalaya.Archive.open(str(chemin))
        if not cls.archives:
            atexit.register(cls.effacer_les_archives)
        cls.archives[str(chemin)] = a
        try:
            monde._archive_du_pilote = (taille, a)
        except Exception:  # noqa: BLE001 — un monde qui n'accepte pas d'attribut
            pass
        return a

    @classmethod
    def effacer_les_archives(cls) -> None:
        """À la sortie du processus : les fichiers d'archive qu'il a écrits (160 Mo chacun) sont effacés."""
        for chemin in list(cls.archives):
            cls.archives.pop(chemin, None)
            try:
                Path(chemin).unlink()
            except OSError:
                pass

    # ── les nœuds de la base ──
    def precharger(self, ids) -> None:
        """Les arêtes sortantes des nœuds de la base donnés qui ne sont pas encore lus, et les lignes de ces nœuds, de leurs cibles et de
        leurs parents."""
        voulus = [n for n in dict.fromkeys(ids) if n is not None and n < self.seuil and n not in self.arcs]
        if not voulus:
            return
        self.appels["neighbors_packed"] += 1
        brut = np.frombuffer(self.src.neighbors_packed(voulus, None, None, False), dtype=np.uint32).reshape(-1, 4)
        for n in voulus:
            self.arcs[n] = []
        for arc in brut.tolist():
            self.arcs[arc[0]].append(tuple(arc))
        cibles = {arc[2] for n in voulus for arc in self.arcs[n] if arc[2] < self.seuil}
        self.lire_lignes(voulus + [c for c in cibles if c not in self.lignes])
        parents = {x.parent for n in voulus if (x := self.lignes.get(n)) is not None and x.parent is not None}
        self.lire_lignes([p for p in parents if p not in self.lignes and p < self.seuil])

    def ligne(self, n: int) -> LigneLue | None:
        """La ligne d'un nœud de la base (lue si elle ne l'est pas encore) ; rien pour un nœud de la version ou un id inconnu."""
        if n is None or n >= self.seuil:
            return None
        if n not in self.lignes:
            self.lire_lignes([n])
        return self.lignes.get(n)

    def lire_lignes(self, ids: list[int]) -> None:
        ids = [n for n in dict.fromkeys(ids) if n not in self.lignes]
        if not ids:
            return
        self.appels["node_lines"] += 1
        if self.entrantes:
            try:
                sortie = self.src.node_lines(ids, structure_roles=self.structure, name_roles=self.noms, depth_type=self.fichier_t,
                                             incoming_roles=[self.appelle])
            except TypeError:                                   # le module D150–D154 : trois `bytes`, sans `incoming_roles`
                self.entrantes = False
                sortie = None
        if not self.entrantes:
            sortie = self.src.node_lines(ids, structure_roles=self.structure, name_roles=self.noms, depth_type=self.fichier_t)
        L = np.frombuffer(sortie[0], dtype=np.uint32).reshape(-1, 14).tolist()
        I = np.frombuffer(sortie[3], dtype=np.uint32).reshape(-1, 1).tolist() if self.entrantes and len(sortie) > 3 else None
        self.appels["names"] += 1
        noms = self.src.names([ligne[10] for ligne in L])
        courts = None
        if self.courts_lus:
            self.appels["short_texts"] += 1
            courts = self.src.short_texts(ids, width=self.LARGEUR_DU_COURT)
        for k, n in enumerate(ids):
            ligne = L[k]
            drapeaux = ligne[2]
            if not drapeaux & 1:                                # un id qui n'existe pas
                self.lignes[n] = LigneLue(None, False, None, "", 0, None, 0, 0, None, None, None, None)
                continue
            type_ = self.noms_de_type.get(ligne[1])
            calque = bool(drapeaux & 2)
            etendue = (ligne[11], ligne[12], ligne[13]) if drapeaux & 8 else None
            self.lignes[n] = LigneLue(
                type_, calque, ligne[3] or None, self.noms_de_role.get(ligne[4]) or "", ligne[5],
                min(ligne[6], 15) if drapeaux & 16 else None, ligne[8],
                (I[k][0] if type_ in ("fonction", "classe") else 0) if I is not None else None,
                noms[k] if (calque or type_ in self.NOMMABLES) else None,
                courts[k] if (courts is not None and etendue is not None) else None,
                (ligne[11] or None) if etendue is not None else None, etendue)

    # ── les faits de la version de la tâche (D155) ──
    def precharger_faits(self, faits) -> None:
        """Les parties des faits donnés et les faits qui les visent (`cadre_d_erreur{erreur: X}` est une ENTRANTE de l'erreur X), en une
        lecture `version_neighbors` de la version de la tâche sur la base chargée ; rien si le module ne l'a pas."""
        if self.m_version is None:
            return
        voulus = [f for f in dict.fromkeys(faits) if f not in self.parties_de_fait]
        if not voulus:
            return
        self.appels["version_neighbors"] += 1
        brut = np.frombuffer(self.m_version.version_neighbors_packed(self.env.journal.v, voulus, None, None, True), dtype=np.uint32).reshape(-1, 4)
        for f in voulus:
            self.parties_de_fait[f] = []
            self.entrantes_de_fait.setdefault(f, set())
        for s_, r_, c_, f_ in brut.tolist():
            if f_ != 0:                                      # la famille structure seule : pas les projections comptées (D44 : `erreur → type`)
                continue
            if s_ in self.parties_de_fait and (r_, c_) not in self.parties_de_fait[s_]:
                self.parties_de_fait[s_].append((r_, c_))
            if c_ != s_ and c_ >= self.seuil:                # la même arête vue depuis le fait visé et depuis le fait qui le vise : une fois
                self.entrantes_de_fait.setdefault(c_, set()).add((s_, r_))

    def partie_de_fait(self, fait: int, role: int):
        """La partie d'un fait sous un rôle (un id de rôle de `schéma:réflexion`), ou rien ; rien aussi si le fait n'est pas lu."""
        parties = self.parties_de_fait.get(fait)
        if parties is None:
            return None
        return next((c for r, c in parties if r == role), None)

    # ── la clé « même nom » (D151, D156) ──
    def cles_de_nom(self, noeuds: list[int], version) -> list[int] | None:
        """Les clés de nom des nœuds (base et version confondues : `name_keys(…, version=)`), ou rien si le module ne l'a pas."""
        if not self.cles_lues:
            return None
        self.appels["name_keys"] += 1
        roles = [r for r in (self.env.t.roles.get("attribut:nom"), self.env.t.roles.get("attribut:texte")) if r is not None]
        return list(self.m_version.name_keys(noeuds, roles or None, version=version))

    def cle_du_texte(self, texte: str) -> int:
        return type(self.m_version).name_key_of_text(texte)


class VoisinageTakalaya(VoisinageEnvironnement):
    """Le voisinage lu par lots dans takalaya (`LecteurTakalaya` : D148 les arêtes, D150 + D157 les lignes, D155 les faits de la version) :
    une lecture par pas pour tous les nœuds de départ (`precharger`), au lieu d'une dizaine d'appels Python par nœud. Ce qu'on lit par
    nœud : les arêtes de structure sortantes (rôle du schéma sans `attribut:`) → les parties ; l'arête `dans` → le calque ; la colonne
    parent de `node_lines` → le parent de structure et son rôle ; les appelants d'une fonction par `sources_in_family` (gardés par tâche,
    comme le voisinage Python). Les nœuds neufs (ids de la version) et les nœuds dont une étape a lié ou délié une partie passent par
    l'environnement (`VoisinageEnvironnement`) : ce que la version a changé n'est pas dans la base. Les faits de P4 (`env.visibles`) passent
    par `version_neighbors` quand la base chargée l'a (`parties_de_fait`), sinon par l'environnement."""

    def __init__(self, env, etat: Etat, lecteur: LecteurTakalaya | None = None):
        super().__init__(env, etat)
        self.L = lecteur or LecteurTakalaya.de(env)
        if self.L is None:
            raise RuntimeError("VoisinageTakalaya : ni la Takalaya chargée ni le module takalaya importé n'ont node_lines / neighbors_packed")
        self.noms = env.noms_de_role
        self.dans = env.t.role("dans")
        # les rôles de structure : ceux du schéma, sans les attributs ni les renvois (comme `code_python.convention.parties_de`)
        self.structure = {r for roles in env.grammaire.roles.values() for r in roles if not r.startswith("attribut:")} - RENVOIS
        self.table = self.L.arcs
        self.visibles = getattr(env, "visibles", {})                 # les faits de P4 (absents de l'environnement gelé du jeu v2)

    @property
    def a(self):
        """La source des lectures (la `Takalaya` chargée ou l'archive) ; `memes_noms` et les tests la lisent."""
        return self.L.src

    def precharger(self, ids: list[int]) -> None:
        """Une lecture par lots des arêtes et des lignes des nœuds de la base donnés (`LecteurTakalaya.precharger`) ; les faits visibles
        donnés passent par `precharger_faits`."""
        self.L.precharger([n for n in ids if n is not None and n < self.L.seuil])
        self.precharger_faits([n for n in ids if n is not None and n >= self.L.seuil])

    def precharger_faits(self, faits: list[int]) -> None:
        """Les parties des faits visibles donnés, puis celles des faits qui les visent (les `cadre_d_erreur` et `valeur_locale` d'une
        erreur, par leur partie `erreur`) : deux lectures `version_neighbors` au plus par pas (D155) ; rien sans la base chargée."""
        L = self.L
        if L.m_version is None:
            return
        visibles = self.visibles
        faits = [f for f in dict.fromkeys(faits) if f in visibles]
        L.precharger_faits(faits)
        L.precharger_faits([s for f in faits for s, _ in L.entrantes_de_fait.get(f, []) if s in visibles])

    def _lisible(self, n: int) -> bool:
        return self._base(n) and n not in self.etat._sources_des_liens

    def _arcs(self, n: int) -> list:
        if n not in self.table:
            self.L.precharger([n])
        return self.table.get(n, [])

    def parent(self, n: int):
        if not self._lisible(n) or self.etat.lu(n)[1]:              # un calque (fonction, classe) n'a pas de parent de structure ici
            return super().parent(n)
        if n in self.c["parent"]:                                     # gardé par tâche, comme le voisinage Python
            return self.c["parent"][n]
        x = self.L.ligne(n)
        if x is None or x.type is None:
            return super().parent(n)
        p = None if x.parent is None else (x.parent, x.role_vu())
        self.c["parent"][n] = p
        return p

    def parties(self, n: int) -> list[tuple[str, int]]:
        if n in self.L.parties_de_fait and n in self.visibles:
            return self.parties_de_fait(n)
        if not self._lisible(n):
            return super().parties(n)
        gardees = self.c.setdefault("parties", {})                  # les parties d'un nœud de la base ne changent pas : gardées par tâche
        if n in gardees:
            return gardees[n]
        sortie = []
        for s_, r_, c_, f_ in self._arcs(n):
            nom = self.noms.get(r_)
            if s_ == n and nom and role_et_rang(nom)[0] in self.structure and self.etat.lu(c_)[3] is not None:
                if nom == "fonction" and self.etat.lu(c_)[3] == "appel":
                    continue                                            # la projection « f est la fonction d'appels » : un appelant, pas une partie
                sortie.append((nom, c_))
        gardees[n] = sortie = sorted(sortie, key=self._place)
        return sortie

    def _place(self, paire: tuple[str, int]) -> tuple:
        """L'ordre du texte, comme `code_python.convention.parties_de` : une partie à étendue par son début, une partie sans étendue après,
        par rôle et rang."""
        x = self.L.ligne(paire[1])
        if x is not None and x.etendue is not None:
            return (0, x.etendue[1], 0, 0)
        base, rang = role_et_rang(paire[0])
        return (1, 0, base, rang)

    def parties_de_fait(self, n: int) -> list[tuple[str, int]]:
        """Les parties d'un fait visible comme `Environnement.parties_visibles` les rend : `cible`, `site`, puis les `cadre#k` et `locale#k`
        d'une erreur (les faits `cadre_d_erreur` / `valeur_locale` dont la partie `erreur` est ce fait, dans l'ordre d'écriture = des ids)."""
        env, L = self.env, self.L
        roles = env.s.roles
        morts = getattr(env, "morts", ())                       # D159 : une partie dont la cible a été rembobinée n'est plus rendue
        sortie = [(r, x) for r in ("cible", "site") if (n, roles[r]) not in morts and (x := L.partie_de_fait(n, roles[r])) is not None]
        if env.visibles[n][0] == "erreur_de_test":
            erreur = roles["erreur"]
            sources = sorted(s for s, r in L.entrantes_de_fait.get(n, []) if r == erreur)
            for sorte, prefixe in (("cadre_d_erreur", "cadre"), ("valeur_locale", "locale")):
                faits = [f for f in sources if env.visibles.get(f, (None, None))[0] == sorte]
                sortie += [(f"{prefixe}#{k}", f) for k, f in enumerate(faits, 1)]
        return sortie

    def valeur_de_fait(self, n: int, role: str) -> str | None:
        """La valeur en texte d'une partie d'un fait visible (`Journal.valeur`), lue dans les parties préchargées quand elles le sont."""
        if n in self.L.parties_de_fait:
            x = self.L.partie_de_fait(n, self.env.s.roles[role])
            return None if x is None else self.env.m.name(x)
        return self.env.journal.valeur(n, role)

    def calque(self, n: int) -> int | None:
        if not self._lisible(n):
            return super().calque(n)
        if n in self.c["calque"]:
            return self.c["calque"][n]
        c = next((c_ for s_, r_, c_, f_ in self._arcs(n) if s_ == n and r_ == self.dans), None)
        if c is None:
            return super().calque(n)
        self.c["calque"][n] = c
        return c

    def memes_noms(self, etat: "EtatGraphe", lignes: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Les paires d'indices de ligne (a < b) de même nom, au plus `MEME_NOM_MAX` lignes par clé. Par takalaya D151 + D156 quand la base
        chargée a `name_keys(…, version=)` et `name_key_of_text` : une seule partition pour les nœuds de la base, les nœuds neufs (la clé à
        travers la version du code) et les faits (la clé de leur texte : `cle_de_nom`) ; sinon `name_keys` sur l'archive pour les nœuds de la
        base et `cle_de_nom` pour les autres (deux partitions : une empreinte et une chaîne ne se comparent pas)."""
        groupes: dict[object, list[int]] = {}
        if self.L.cles_lues:
            visibles = self.visibles
            noeuds = [(k, n) for k, n in lignes if n not in visibles and (self._base(n) or self.env.est_neuf(n))]
            if noeuds:
                for (k, n), cle in zip(noeuds, self.L.cles_de_nom([n for _, n in noeuds], self.env.v_code)):
                    if cle:
                        groupes.setdefault(cle, []).append(k)
            for k, n in lignes:
                if n in visibles:
                    cle = etat.cle_de_nom(n)
                    if cle:
                        groupes.setdefault(self.L.cle_du_texte(cle), []).append(k)
        else:                                        # sans la clé à travers la version : la partition Python (`cle_de_nom`), la même que
            for k, n in lignes:                      # `EtatGraphe._lier_les_memes_noms` sans voisinage takalaya
                cle = etat.cle_de_nom(n)
                if cle:
                    groupes.setdefault(cle, []).append(k)
        sortie = []
        for ks in groupes.values():
            ks = sorted(ks)[:MEME_NOM_MAX]
            for i, a in enumerate(ks):
                for b in ks[i + 1:]:
                    sortie.append((a, b))
        return sortie


def voisinage_de(env, etat: Etat) -> Voisinage:
    """Le voisinage choisi par `CORTEX_VOISINAGE` : « python » (`VoisinageEnvironnement`, nœud par nœud), « takalaya » (`VoisinageTakalaya`
    par la Takalaya chargée ou, à défaut, l'archive mmap de la base) ; sans la variable, « takalaya » si la Takalaya chargée de
    l'environnement a les lectures par lots (le module D150+ : aucune archive à écrire), « python » sinon."""
    import os
    choix = os.environ.get("CORTEX_VOISINAGE")
    if choix == "python":
        return VoisinageEnvironnement(env, etat)
    if choix == "takalaya" or LecteurTakalaya.disponible(env) == "chargée":
        return VoisinageTakalaya(env, etat)
    return VoisinageEnvironnement(env, etat)


# ═══════════════════════════════ les vecteurs d'activation (interface, puis la version Python) ═══════════════════════════════

class Vecteurs:
    """Les vecteurs d'un nœud, par tour de propagation, gardés d'un pas à l'autre : `get(cles)` → (matrice [n, tours + 1, d] ou rien par
    clé) ; `set(cles, matrice)` ; `marquer(etape)` note l'étape courante ; `rembobiner(etape)` oublie ce qui a été écrit depuis. Clé d'un
    nœud : (« n », id) pour un nœud de takalaya, (« f », genre, k) pour un fait de la tâche montré comme élément. En Python aujourd'hui ;
    takalaya D147 (`vectors_get` / `vectors_set` / `version_vectors_*`) le remplacera."""

    def __init__(self):
        self.table: dict[tuple, list] = {}           # clé → [octets de la ligne, arêtes entrantes, vecteurs, pas où l'entrée a été vue]
        self.etape = 0
        self.pas = 0
        self.ecrits: dict[int, set] = {}

    def get(self, cle: tuple):
        """L'entrée d'un nœud si elle a été vue au pas précédent (un nœud absent du calque pendant un pas n'a pas vu ses sources
        changer : son entrée ne vaut plus) ; rien sinon."""
        x = self.table.get(cle)
        return x if x is not None and x[3] == self.pas - 1 else None

    def set(self, cle: tuple, ligne: bytes, entrantes: tuple, vecteurs: np.ndarray) -> None:
        self.table[cle] = [ligne, entrantes, vecteurs, self.pas]
        self.ecrits.setdefault(self.etape, set()).add(cle)

    def toucher(self, cle: tuple) -> None:
        """L'entrée d'un nœud propre, revue à ce pas : elle vaut encore au pas suivant."""
        self.table[cle][3] = self.pas

    def avancer(self) -> None:
        self.pas += 1

    def marquer(self, etape: int) -> None:
        self.etape = etape

    def rembobiner(self, etape: int) -> int:
        """Oublie les vecteurs écrits aux étapes > `etape` ; rend le nombre de clés oubliées."""
        n = 0
        for e in [e for e in self.ecrits if e > etape]:
            for cle in self.ecrits.pop(e):
                if self.table.pop(cle, None) is not None:
                    n += 1
        self.etape = etape
        return n

    def __len__(self) -> int:
        return len(self.table)


# ═══════════════════════════════ l'état en calque de travail ═══════════════════════════════

class EtatGraphe(Etat):
    """L'état du pilote comme calque de travail (voir l'en-tête) : `elements` sont les éléments pointables d'avant (mêmes indices : le
    `Constructeur` ne change pas) avec des lignes STRUCTURELLES ; `noeuds` les nœuds ajoutés (voisins) ; `lignes()` rend toutes les lignes
    (éléments puis voisins) ; `aretes()` les arêtes (indices de ligne, rôle, rang) ; `cles` la clé de chaque ligne pour `Vecteurs`."""

    def __init__(self, env, obs: dict, vocabulaire, jetons, traits: frozenset = frozenset(), voisinage: Voisinage | None = None):
        self._voisinage_donne = voisinage
        self._roles: dict[int, tuple[str, int]] = {}
        self._profondeurs: dict[int | None, int] = {None: 0}
        self.voisins: list[Element] = []
        self.index_du_voisin: dict[int, int] = {}
        self._aretes: list[tuple[int, int, str, int]] = []
        self._aretes_vues: set = set()
        self._cles_de_faits: dict[int, tuple] = {}         # indice d'élément → clé d'un fait identifié (retour, résultat)
        self._ecrits = ecrits_de_la_version(env) if "controle" in traits else {}
        super().__init__(env, obs, vocabulaire, jetons, traits)

    # ── la ligne structurelle d'un nœud ──
    def ligne_de_noeud(self, n: int, genre: int = G_NOEUD, position: int = 0, role: str = "", drapeaux: int = 0) -> list[int]:
        """Type, rôle de structure sous le parent et rang, profondeur de calque, nombre de parties, nombre d'appelants, neuf / calque /
        remplacé / caché, nom, texte court. Rien du contexte du pas : le contexte passe par les arêtes."""
        neuf, calque, remplace, type_, appelants, nombre_de_parties, nom, court, fichier = self.lu(n)
        d = drapeaux & D_CACHE
        if neuf:
            d |= D_NEUF
        if calque:
            d |= D_CALQUE
        if remplace:
            d |= D_REMPLACE
        if n in self._ecrits:
            d |= D_ECRIT
        base, rang = self.role_structurel(n, role)
        return self.ligne(genre, [f"type:{type_}" if type_ else None, f"rôle:{base}" if base else None],
                          [rang, self.profondeur(n), seau(nombre_de_parties), seau(appelants)], d, nom, court)

    def role_structurel(self, n: int, role_vu: str = "") -> tuple[str, int]:
        """Le rôle par lequel le parent de structure contient n, et son rang (« argument#2 » → (« argument », 2)) ; à défaut (un nœud
        neuf, un calque), le rôle que la vue donne."""
        if n not in self._roles:
            self._precharger_la_fenetre()
            p = self.voisinage.parent(n)
            self._roles[n] = role_et_rang(p[1]) if p else role_et_rang(role_vu.split("/")[-1] if role_vu else "")
        return self._roles[n]

    def _precharger_la_fenetre(self) -> None:
        """À la première ligne : les arêtes et les lignes de tous les nœuds de la fenêtre (et les parties de ses faits) en une lecture."""
        if hasattr(self.voisinage, "precharger") and not getattr(self, "_precharge", False):
            self._precharge = True
            self.voisinage.precharger([self.env.noeud_du_repere(e["repère"]) for e in self.obs["éléments"]])

    def profondeur(self, n: int | None) -> int:
        """La profondeur de calque : 0 pour un fichier, 1 pour ce qu'il range, 2 sous une classe ou une fonction du fichier… Lue dans la
        ligne de takalaya (D150, `depth_type` = fichier) quand elle est ancrée sur un fichier ; par la chaîne des calques sinon (un dossier)."""
        if n is None:
            return 0
        if n not in self._profondeurs:
            x = self._ligne_lue(n)
            if x is not None and x.profondeur is not None:
                self._profondeurs[n] = x.profondeur
            else:
                self._profondeurs[n] = 0 if self.lu(n)[3] == "fichier" else 1 + self.profondeur(self.voisinage.calque(n))
        return min(self._profondeurs[n], 15)

    # ── les lectures par lots de takalaya (D150 + D157, `LecteurTakalaya`) ──
    def _ligne_lue(self, n: int) -> LigneLue | None:
        """La ligne de takalaya d'un nœud de la BASE que la version n'a pas touché, ou rien (un nœud neuf, un fait, une partie liée ou déliée
        par la version, un voisinage sans lecteur)."""
        L = self._L
        if L is None or n is None or n >= L.seuil or n in self._sources_des_liens or n in self._visibles:
            return None
        return L.ligne(n)

    def _lire(self, n: int) -> tuple:
        """`Etat._lire`, précédé de la ligne lue par lots : pour un nœud de la base qu'elle connaît, ce qui ne change jamais (type, calque,
        appelants, fichier, nom, parties) entre dans `caches_du_pilote(env)["base"]` — `Etat._lire` ne relit alors rien nœud par nœud — et le
        texte court entre dans le cache de l'environnement quand aucune étendue touchée par la version n'est dans la sienne (la règle de
        `Environnement.court`). Un calque renommé par la version garde la lecture Python (son nom est celui de la version)."""
        env = self.env
        caches = self._caches
        courts = self._courts_env
        if self._L is None or (n in caches["base"] and (courts is None or n in courts)):      # tout est déjà lu : rien à faire ici
            return super()._lire(n)
        x = self._ligne_lue(n)
        if x is not None and x.type is not None:
            if n not in caches["base"] and not (x.calque and any(n in getattr(e, "renommes", ()) for e in env.etapes())):
                appelants = x.appelants if x.appelants is not None else (env.nombre_d_appelants(n) if x.type in ("fonction", "classe") else 0)
                fichier = x.fichier if x.etendue is not None else self._fichier_lu(n)
                caches["base"][n] = (x.calque, x.type, appelants, fichier, x.nom, x.parties)
            touchees = getattr(env, "etendues_touchees", None)
            if x.court is not None and courts is not None and touchees is not None and n not in courts:
                f, d, fin = x.etendue
                if not any(f == tf and d <= td and tfin <= fin for tf, td, tfin in touchees()):
                    courts[n] = x.court
        return super()._lire(n)

    # ── la construction ──
    def _construire(self) -> None:
        self.voisinage = self._voisinage_donne or voisinage_de(self.env, self)
        self._L = getattr(self.voisinage, "L", None)                 # le lecteur par lots, ou rien (voisinage Python)
        self._visibles = getattr(self.env, "visibles", {})           # les faits de P4 (absents de l'environnement gelé du jeu v2)
        self._caches = caches_du_pilote(self.env)
        self._courts_env = getattr(self.env, "_courts", None)
        self._construire_elements()
        if "controle" in self.traits:
            self._historique()
        self._lier_les_faits()
        if "controle" in self.traits:
            self._lier_l_etat()
        self._etendre()
        if "noms" in self.traits:
            self._lier_les_memes_noms()
            self._lier_la_demande()
        # un candidat qui désigne un voisin (une partie à ouvrir par `lire`) pointe sur sa ligne propagée, plus sur une ligne à part
        for n, k in self.index_du_voisin.items():
            self.index_du_noeud.setdefault(n, len(self.elements) + k)

    def _construire_elements(self) -> None:
        """Les éléments pointables (ceux de `Etat`) ; `EtatDemandeGraphe` y ajoute les mots du message."""
        super()._construire()

    # ── les corrections de la boucle de contrôle (en-tête) ──
    def _indice_de_l_etat(self) -> int:
        return next((k for k, e in enumerate(self.elements) if e.ligne[0] == G_ETAT), -1)

    def _historique(self) -> None:
        """La ligne d'état porte la dernière sorte jouée dans le cadre, sa série et son total (`historique_du_cadre`)."""
        k = self._indice_de_l_etat()
        if k < 0:
            return
        derniere, serie, total = historique_du_cadre(self.env)
        ligne = self.elements[k].ligne
        ligne[1] = self.v.id(f"sorte:{derniere}") if derniere else 0
        ligne[1 + SYMBOLES_PAR_ELEMENT + C_REPETITIONS] = seau(serie)
        ligne[1 + SYMBOLES_PAR_ELEMENT + C_TOTAL_SORTE] = seau(total)

    def _vivant(self, n: int) -> bool:
        """Un nœud de la base, ou un nœud neuf encore vivant (un id de version rendu par un retour arrière n'est plus lisible)."""
        return n < caches_du_pilote(self.env)["seuil"] or self.env.est_neuf(n)

    def _lier_l_etat(self) -> None:
        """L'état → les nœuds écrits par la version (`écrit`, rang 1 ouvert / 2 gardé) et les derniers nœuds visités (`vu`, rang = âge)."""
        k = self._indice_de_l_etat()
        if k < 0:
            return
        for n, rang in self._ecrits.items():
            if self._vivant(n):
                self._arete(k, self._ajouter_voisin(n), "écrit", rang)
        for age, n in enumerate(reversed(self.env.vus[-VUS_LUS:]), 1):
            if self._vivant(n):
                self._arete(k, self._ajouter_voisin(n), "vu", age)

    def cle_de_nom(self, n: int) -> str | None:
        """Ce qui fait « le même nom » entre deux nœuds du calque : le nom d'un nœud nommé (calque, `nom`, paramètre, variable, mot-clé) ; le
        texte d'un littéral (`'/login'`) ; rien sinon. La clé de takalaya D151 (`name_keys` : l'empreinte du texte de `attribut:nom`, puis de
        `attribut:texte`) partage cette partition (`VoisinageTakalaya.memes_noms`, vérifié par le test)."""
        lu = self.lu(n)
        if lu[6]:
            return lu[6]
        if lu[3] == "littéral" and lu[7]:
            return lu[7]
        return None

    def noeuds_du_calque(self) -> list[int]:
        """Les nœuds de takalaya des lignes du calque (éléments puis voisins), avec leur indice de ligne : [(k, n)]."""
        sortie = [(k, e.noeud) for k, e in enumerate(self.elements) if e.noeud is not None]
        n0 = len(self.elements)
        sortie += [(n0 + k, e.noeud) for k, e in enumerate(self.voisins)]
        return sortie

    def _lier_les_memes_noms(self) -> None:
        """Des arêtes `même_nom` entre les nœuds du calque de même clé de nom (au plus `MEME_NOM_MAX` par clé : `self` relierait tout) ; par
        takalaya D151 quand le voisinage le sait (`memes_noms`), par `cle_de_nom` sinon."""
        lignes = self.noeuds_du_calque()
        paires = getattr(self.voisinage, "memes_noms", None)
        if paires is not None:
            for a, b in paires(self, lignes):
                self._arete(a, b, "même_nom")
            return
        groupes: dict[str, list[int]] = {}
        for k, n in lignes:
            cle = self.cle_de_nom(n)
            if cle:
                groupes.setdefault(cle, []).append(k)
        for ks in groupes.values():
            ks = ks[:MEME_NOM_MAX]
            for i, a in enumerate(ks):
                for b in ks[i + 1:]:
                    self._arete(a, b, "même_nom")

    def _lier_la_demande(self) -> None:
        """Rien ici : `EtatDemandeGraphe` relie les mots du message aux nœuds du calque."""

    def noeud_de_la_ligne(self, k: int) -> int | None:
        """Le nœud de takalaya qu'une ligne désigne (rien pour un fait de la tâche)."""
        e = self.elements[k] if k < len(self.elements) else self.voisins[k - len(self.elements)]
        return e.noeud

    def _rang(self, n: int) -> int:
        """L'indice de ligne d'un nœud (élément ou voisin), ou -1."""
        k = self.index_du_noeud.get(n)
        if k is not None:
            return k
        k = self.index_du_voisin.get(n)
        return -1 if k is None else len(self.elements) + k

    def _ajouter_voisin(self, n: int, role_vu: str = "") -> int:
        """Un nœud de takalaya ajouté au calque de travail (s'il n'y est pas) ; rend son indice de ligne, ou -1 si la borne est atteinte."""
        k = self._rang(n)
        if k >= 0:
            return k
        if len(self.elements) + len(self.voisins) >= NOEUDS_MAX or self.lu(n)[3] is None:
            return -1
        self.index_du_voisin[n] = len(self.voisins)
        self.voisins.append(Element(self.ligne_de_noeud(n, G_NOEUD, 0, role_vu), noeud=n))
        return len(self.elements) + len(self.voisins) - 1

    def _arete(self, s: int, t: int, role: str, rang: int = 0) -> None:
        if s >= 0 and t >= 0 and s != t:
            a = (s, t, role, min(rang, RANGS - 1))
            if a not in self._aretes_vues:                 # la même arête vue depuis le parent et depuis la partie : une fois
                self._aretes_vues.add(a)
                self._aretes.append(a)

    def _lier_les_faits(self) -> None:
        """Les arêtes des faits de la tâche vers les nœuds du code : but → cible / site / symbole ; valeur → but ; sous-but → but ; état →
        courant ; à faire → sites restants ; résultat → site ; retour → nœuds nommés (échec si le détail d'un échec les nomme)."""
        env, c = self.env, self._contexte
        buts = [k for k, e in enumerate(self.elements) if e.ligne[0] == G_BUT]
        for k_cadre, cadre in enumerate(env.pile):
            if k_cadre >= len(buts):
                break
            b = buts[k_cadre]
            if cadre.cible is not None:
                self._arete(b, self._ajouter_voisin(cadre.cible), "cible", cadre.profondeur + 1)
            if cadre.site is not None and cadre.site != cadre.cible:
                self._arete(b, self._ajouter_voisin(cadre.site), "site")
            x = cadre.args.get("symbole")
            if isinstance(x, int):
                self._arete(b, self._ajouter_voisin(x), "symbole")
            if k_cadre:
                self._arete(b, buts[k_cadre - 1], "sous_but")
        for k, e in enumerate(self.elements):
            if e.ligne[0] == G_VALEUR:                  # la valeur du but dont la ligne précède (les valeurs suivent leur but)
                b = max((x for x in buts if x < k), default=-1)
                self._arete(k, b, "valeur_de")
        # le nœud en cours : une arête depuis le but du cadre courant (sa ligne ne change qu'au changement de cadre ; celle de l'état
        # change à chaque pas et rendrait tout le voisinage à repropager)
        if env.courant is not None and buts:
            self._arete(buts[min(len(buts), len(env.pile)) - 1], self._ajouter_voisin(env.courant), "courant")
        a_faire = next((k for k, e in enumerate(self.elements) if e.ligne[0] == G_AFAIRE), -1)
        if a_faire >= 0:
            for site, rang in c["a_faire"].items():
                self._arete(a_faire, self._ajouter_voisin(site), "à_faire", rang)
        resultats = [k for k, e in enumerate(self.elements) if e.ligne[0] == G_RESULTAT]
        for rang, (k, fait) in enumerate(zip(resultats, reversed(c["resultats"][-RESULTATS_LUS:])), 1):
            site = env.journal.partie(fait, "site")
            self.elements[k].ligne[1 + SYMBOLES_PAR_ELEMENT] = 0               # le rang parmi les résultats montrés : dans l'arête
            self.elements[k].ligne[1 + SYMBOLES_PAR_ELEMENT + 1] = 0           # l'indice d'élément du site : remplacé par l'arête
            self._cles_de_faits[k] = ("r", fait)
            if site is not None:
                self._arete(k, self._ajouter_voisin(site), "résultat", rang)
        retours = [k for k, e in enumerate(self.elements) if e.ligne[0] == G_RETOUR]
        faits = env.journal.membres(env.cadre.calque, "retour")[-len(retours):] if retours else []
        for k, fait in zip(retours, reversed(faits)):
            self.elements[k].ligne[1 + SYMBOLES_PAR_ELEMENT] = 0               # l'âge du retour : dans l'arête
            self._cles_de_faits[k] = ("r", fait)
        for n, (age, verdict) in c["retours"].items():
            if age - 1 < len(retours):
                self._arete(retours[age - 1], self._ajouter_voisin(n), "échec" if n in c["echecs"] else "nomme", age)
        for ancien, nouveau in ((a, env.remplacant(a)) for a in list(self.index_du_noeud)):
            if nouveau is not None:
                self._arete(self._rang(ancien), self._ajouter_voisin(nouveau), "remplace")

    def _etendre(self) -> None:
        """Les voisins de structure de chaque nœud du code : parent (→ partie), parties, calque (dans), fichier, appelants ; puis la chaîne
        des calques de chaque calque ajouté jusqu'au fichier."""
        v = self.voisinage
        depart = [e.noeud for e in self.elements if e.noeud is not None] + [e.noeud for e in self.voisins]
        if hasattr(v, "precharger"):
            v.precharger(depart)
        vus = set()
        for n in depart:
            if n in vus:
                continue
            vus.add(n)
            k = self._rang(n)
            p = v.parent(n)
            if p is not None:
                base, rang = role_et_rang(p[1])
                self._arete(self._ajouter_voisin(p[0]), k, base or "partie", rang)
            for role, x in v.parties(n)[:PARTIES_MAX_PAR_NOEUD]:
                base, rang = role_et_rang(role)
                self._arete(k, self._ajouter_voisin(x, role), base or "partie", rang)
            calque = v.calque(n)
            if calque is not None and calque != n:
                self._arete(k, self._ajouter_voisin(calque), "dans")
            fichier = v.fichier(n)
            if fichier is not None and fichier not in (n, calque):
                self._arete(k, self._ajouter_voisin(fichier), "fichier")
            if self.lu(n)[3] in ("fonction", "classe") and not self.lu(n)[0]:
                for a in v.appelants(n):
                    self._arete(self._ajouter_voisin(a), k, "appelle")
        # la chaîne des calques des voisins ajoutés (une fonction ajoutée comme appelant : son calque, puis le fichier)
        if hasattr(v, "precharger"):
            v.precharger([e.noeud for e in self.voisins if e.noeud not in vus])
        for e in list(self.voisins):
            n = e.noeud
            if n in vus:
                continue
            k = self._rang(n)
            calque = v.calque(n)
            if calque is not None and calque != n:
                self._arete(k, self._ajouter_voisin(calque), "dans")

    # ── ce que le réseau lit ──
    def lignes(self) -> list[list[int]]:
        return [e.ligne for e in self.elements] + [e.ligne for e in self.voisins]

    def aretes(self) -> list[tuple[int, int, str, int]]:
        """Les arêtes (indice source, indice cible, symbole du rôle, rang), avec leurs inverses."""
        sortie = []
        for s, t, role, rang in self._aretes:
            sortie.append((s, t, f"arête:{role}", rang))
            sortie.append((t, s, f"arête:{role}{INVERSE}", rang))
        return sortie

    def aretes_tableau(self, role_id) -> np.ndarray:
        """Les arêtes en tableau int32 [M, 4] (source, cible, rôle en entier par `role_id(symbole)`, rang)."""
        a = self.aretes()
        if not a:
            return np.zeros((0, 4), dtype=np.int32)
        return np.array([(s, t, role_id(r), g) for s, t, r, g in a], dtype=np.int32)

    @property
    def cles(self) -> list[tuple]:
        """La clé de chaque ligne pour `Vecteurs` : (« n », id) pour un nœud de takalaya ; (« f », genre, k) pour un fait."""
        sortie, k_par_genre = [], {}
        for k, e in enumerate(self.elements):
            if e.noeud is not None:
                sortie.append(("n", e.noeud))
            elif k in self._cles_de_faits:
                sortie.append(self._cles_de_faits[k])
            else:
                g = e.ligne[0]
                k_par_genre[g] = k_par_genre.get(g, 0) + 1
                sortie.append(("f", g, k_par_genre[g]))
        sortie += [("n", e.noeud) for e in self.voisins]
        return sortie



class EtatDemandeGraphe(EtatDemande, EtatGraphe):
    """L'état des commits (`code_demande.EtatDemande` : les mots du message comme éléments) en calque de travail. Le trait « son nom est
    dans le message » (catégorie 11, écrit à la main) disparaît ; à sa place, une arête `message` du mot vers le nœud que `resolve_name`
    trouve pour lui depuis le fichier (rang 0) et vers chaque nœud visible qui porte exactement ce nom (rang 1)."""

    def __init__(self, env, obs: dict, vocabulaire, jetons, traits: frozenset = frozenset(), voisinage: Voisinage | None = None):
        self._voisinage_donne = voisinage
        self._roles, self._profondeurs = {}, {None: 0}
        self.voisins, self.index_du_voisin, self._aretes, self._aretes_vues, self._cles_de_faits = [], {}, [], set(), {}
        self._ecrits = ecrits_de_la_version(env) if "controle" in traits else {}
        EtatDemande.__init__(self, env, obs, vocabulaire, jetons, traits)

    def ligne_de_noeud(self, n: int, *args, **kwargs) -> list[int]:
        return EtatGraphe.ligne_de_noeud(self, n, *args, **kwargs)            # sans la catégorie « nom dans le message »

    def _construire(self) -> None:
        EtatGraphe._construire(self)

    def _construire_elements(self) -> None:
        Etat._construire(self)
        self._ajouter_pieces()

    def _lier_les_faits(self) -> None:
        super()._lier_les_faits()
        if not self.pieces or "noms" in self.traits:        # avec le trait `noms`, après l'extension : `_lier_la_demande`
            return
        noms = {}
        for n in self.visibles:
            nom = self.lu(n)[6]
            if nom:
                noms.setdefault(nom, []).append(n)
        for k, e in enumerate(self.elements):
            if e.cle != "message":
                continue
            n = self.resolues.get(e.texte)
            if n is not None:
                self._arete(k, self._ajouter_voisin(n), "message", 0)
            for x in noms.get(e.texte, []):
                self._arete(k, self._rang(x), "message", 1)

    def _lier_la_demande(self) -> None:
        """Les arêtes `message` d'un mot du message vers le nœud que `resolve_name` lui trouve (rang 0) et vers TOUS les nœuds du calque — la
        fenêtre et ses voisins — qui portent ce nom ou ce texte (rang 1 ; un littéral `'1.0.3'` s'apparie au mot `1.0.3` sans ses guillemets).
        Au plus `MEME_NOM_MAX` nœuds par mot."""
        if not self.pieces:
            return
        cles: dict[str, list[int]] = {}
        for k, n in self.noeuds_du_calque():
            cle = self.cle_de_nom(n)
            if cle:
                cles.setdefault(cle, []).append(k)
                nu = cle.strip("'\"")
                if nu != cle and nu:
                    cles.setdefault(nu, []).append(k)
        for k, e in enumerate(self.elements):
            if e.cle != "message":
                continue
            n = self.resolues.get(e.texte)
            if n is not None:
                self._arete(k, self._ajouter_voisin(n), "message", 0)
            for x in (cles.get(e.texte) or cles.get(e.texte.strip("'\"")) or [])[:MEME_NOM_MAX]:
                self._arete(k, x, "message", 1)


def etat_de(env, obs: dict, vocabulaire, jetons, traits: frozenset = frozenset(), demande: bool = False) -> Etat:
    """L'état pour ces traits : `EtatGraphe` avec le trait `graphe`, `Etat` sinon ; avec `demande` (les commits), `EtatDemandeGraphe` ou
    `EtatDemande`."""
    if demande:
        return (EtatDemandeGraphe if "graphe" in traits else EtatDemande)(env, obs, vocabulaire, jetons, traits)
    if "graphe" in traits and "erreurs" in traits:        # PLAN-FUSION F3 : les faits de P4 (notes, erreurs) comme nœuds du calque
        from pilote.code_graphe_erreurs import EtatGrapheErreurs
        return EtatGrapheErreurs(env, obs, vocabulaire, jetons, traits)
    if "graphe" in traits:
        return EtatGraphe(env, obs, vocabulaire, jetons, traits)
    return Etat(env, obs, vocabulaire, jetons, traits)


# ═══════════════════════════════ le réseau ═══════════════════════════════

class Propagation(nn.Module):
    """Un tour de propagation avec attention par rôle d'arête : pour chaque arête s → t de rôle r et de rang g, la clé est
    Wk·x_s + e_r + e_g, la valeur Wv·x_s + e'_r, la requête Wq·x_t ; les poids sont normalisés sur les arêtes entrantes de t (par tête) ;
    x_t += Wo·Σ a·valeur ; puis un bloc dense. Un nœud sans arête entrante garde son vecteur (l'arête `soi` en donne une à chacun)."""

    def __init__(self, d: int, roles: int, tetes: int):
        super().__init__()
        self.d, self.tetes = d, tetes
        self.norme1 = nn.LayerNorm(d)
        self.q = nn.Linear(d, d)
        self.k = nn.Linear(d, d)
        self.v = nn.Linear(d, d)
        self.o = nn.Linear(d, d)
        self.role_k = nn.Embedding(roles, d)
        self.role_v = nn.Embedding(roles, d)
        self.rang = nn.Embedding(RANGS, d)
        self.norme2 = nn.LayerNorm(d)
        self.dense = nn.Sequential(nn.Linear(d, 4 * d), nn.GELU(), nn.Linear(4 * d, d))

    def forward(self, h: torch.Tensor, src: torch.Tensor, dst: torch.Tensor, role: torch.Tensor, rang: torch.Tensor,
                cibles: torch.Tensor | None = None) -> torch.Tensor:
        """h [T, d] ; src, dst, role, rang [M] → h' [T, d]. Avec `cibles` (indices), seules ces lignes sont recalculées (les arêtes données
        doivent être toutes celles qui y entrent) ; les autres gardent h."""
        T, d, n_t = h.shape[0], self.d, self.tetes
        hd = d // n_t
        M = src.shape[0]
        if cibles is None:
            x = self.norme1(h)
            q, k, v = self.q(x)[dst], self.k(x)[src], self.v(x)[src]
        else:                                   # seules les lignes utiles sont projetées : les cibles et les sources de leurs arêtes
            noeuds, inv = torch.unique(torch.cat([src, dst]), return_inverse=True)
            x = self.norme1(h[noeuds])
            qs, ks, vs = self.q(x), self.k(x), self.v(x)
            q, k, v = qs[inv[M:]], ks[inv[:M]], vs[inv[:M]]
        k = k + self.role_k(role) + self.rang(rang)
        v = v + self.role_v(role)
        s = (q * k).reshape(-1, n_t, hd).sum(-1) / math.sqrt(hd)                      # [M, têtes]
        plus_haut = torch.full((T, n_t), -1e9, device=h.device, dtype=s.dtype).scatter_reduce(0, dst.unsqueeze(-1).expand_as(s), s, "amax")
        e = torch.exp(s - plus_haut[dst])
        z = torch.zeros((T, n_t), device=h.device, dtype=s.dtype).index_add(0, dst, e)
        a = e / z[dst].clamp(min=1e-9)
        agg = torch.zeros((T, n_t, hd), device=h.device, dtype=h.dtype).index_add(0, dst, a.unsqueeze(-1) * v.reshape(-1, n_t, hd))
        if cibles is None:
            y = h + self.o(agg.reshape(T, d))
            y = y + self.dense(self.norme2(y))
            return y
        yc = h[cibles] + self.o(agg.reshape(T, d)[cibles])
        yc = yc + self.dense(self.norme2(yc))
        y = h.clone()
        y[cibles] = yc
        return y


class PiloteGraphe(PiloteCode):
    """`PiloteCode` dont l'encodeur est la propagation sur le calque de travail (voir l'en-tête) ; le décodeur et les têtes sont ceux de
    `PiloteCode`, inchangés. `roles_d_arete` : la liste compacte des symboles d'arête (`roles_d_arete_du_vocabulaire`), gardée dans la
    configuration : l'indice 0 est l'inconnu, les deux derniers sont ajoutés ici (`soi`, `résumé`)."""

    def __init__(self, symboles: int, jetons: int, roles_d_arete: list[str], d: int = 128, tours: int = 3, couches_decodeur: int = 2,
                 tetes: int = 4, abandon: float = 0.0, **_):
        super().__init__(symboles, jetons, d=d, couches=1, couches_decodeur=couches_decodeur, tetes=tetes, abandon=abandon)
        del self.encodeur                                   # l'encodeur transformeur d'avant : remplacé
        self.config = {"symboles": symboles, "jetons": jetons, "roles_d_arete": list(roles_d_arete), "d": d, "tours": tours,
                       "couches_decodeur": couches_decodeur, "tetes": tetes, "abandon": abandon, "graphe": True}
        self.roles_d_arete = list(roles_d_arete)
        self.index_d_arete = {r: k for k, r in enumerate(self.roles_d_arete)}
        self.SOI, self.RESUME = len(self.roles_d_arete), len(self.roles_d_arete) + 1
        self.tours = nn.ModuleList([Propagation(d, len(self.roles_d_arete) + 2, tetes) for _ in range(tours)])

    def role_id(self, symbole: str) -> int:
        return self.index_d_arete.get(symbole, 0)

    # ── l'encodeur ──
    def arcs_complets(self, aretes: torch.Tensor, masque: torch.Tensor) -> tuple[torch.Tensor, ...]:
        """Les arêtes du lot [M, 4] (source, cible, rôle, rang : indices GLOBAUX dans [B × (1 + N)], le résumé en position 0 de chaque lot)
        plus `soi` sur chaque nœud et `résumé` de chaque nœud vers le résumé de son lot → (src, dst, role, rang)."""
        B, N = masque.shape
        dev = masque.device
        pleins = torch.cat([torch.ones_like(masque[:, :1]), masque], 1).reshape(-1)        # [B (1 + N)]
        idx = torch.arange(B * (1 + N), device=dev)[pleins]
        lots = idx // (1 + N)
        noeuds = idx[idx % (1 + N) > 0]
        src = torch.cat([aretes[:, 0], idx, noeuds])
        dst = torch.cat([aretes[:, 1], idx, lots[idx % (1 + N) > 0] * (1 + N)])
        role = torch.cat([aretes[:, 2], torch.full_like(idx, self.SOI), torch.full_like(noeuds, self.RESUME)])
        rang = torch.cat([aretes[:, 3], torch.zeros_like(idx), torch.zeros_like(noeuds)])
        return src, dst, role.clamp(max=self.RESUME), rang.clamp(0, RANGS - 1)

    def encoder(self, lignes: torch.Tensor, masque: torch.Tensor, aretes: torch.Tensor | None = None) -> torch.Tensor:
        """lignes [B, N, L], masque [B, N], aretes [M, 4] (indices globaux) → H [B, 1 + N, d] (la position 0 est le résumé)."""
        B, N = masque.shape
        if aretes is None:
            aretes = torch.zeros((0, 4), dtype=torch.long, device=lignes.device)
        x = self.lignes(lignes)
        x = torch.cat([self.cls.expand(B, 1, -1), x], 1).reshape(B * (1 + N), -1)
        src, dst, role, rang = self.arcs_complets(aretes.long(), masque)
        for tour in self.tours:
            x = tour(x, src, dst, role, rang)
        return self.fin_encodeur(x).reshape(B, 1 + N, -1)

    def tours_de_propagation(self, x: torch.Tensor, src, dst, role, rang) -> list[torch.Tensor]:
        """Les vecteurs après chaque tour (le premier élément est l'entrée) pour un seul calque [T, d] ; sert au cache incrémental."""
        sortie = [x]
        for tour in self.tours:
            x = tour(x, src, dst, role, rang)
            sortie.append(x)
        return sortie

    def scores_du_lot(self, lot: dict) -> tuple[torch.Tensor, torch.Tensor]:
        H = self.encoder(lot["lignes"], lot["masque"], lot.get("aretes"))
        masque_h = torch.cat([torch.ones_like(lot["masque"][:, :1]), lot["masque"]], 1)
        Hhors = self.hors(self.lignes(lot["hors"])) if lot["hors"].shape[0] else lot["hors"].new_zeros((0, self.d), dtype=H.dtype)
        V = self.vecteurs_des_candidats(H, Hhors, lot["lot_du_candidat"], lot["candidats"])
        B, D = lot["sortes"].shape
        choisis = torch.zeros(B, D, self.d, device=H.device, dtype=V.dtype)
        choisis[:, 0] = self.debut
        if D > 1:
            precedents = V[lot["choisi"][:, :-1].clamp(min=0)] * (lot["choisi"][:, :-1] >= 0).unsqueeze(-1)
            choisis[:, 1:] = precedents
        x = self.entrees_du_decodeur(H, lot["sortes"], lot["contextes"], choisis)
        Q = self.decoder(x, H, masque_h, lot["masque_d"])
        g = lot["groupe"]
        scores = (Q.reshape(B * D, -1)[g] * self.cle(V)).sum(-1) / math.sqrt(self.d)
        return scores, H

    @torch.no_grad()
    def preparer(self, lignes: torch.Tensor, hors: torch.Tensor, aretes: torch.Tensor | None = None) -> tuple[torch.Tensor, torch.Tensor]:
        masque = torch.ones(1, lignes.shape[0], dtype=torch.bool, device=lignes.device)
        a = None
        if aretes is not None and aretes.shape[0]:
            a = aretes.long().clone()
            a[:, :2] += 1                                   # le résumé en 0 ; un seul lot : indices globaux = indices + 1
        H = self.encoder(lignes.unsqueeze(0), masque, a)
        Hhors = self.hors(self.lignes(hors)) if hors.shape[0] else H.new_zeros((0, self.d))
        return H, Hhors


CONFIGURATIONS_GRAPHE = {
    "g04m": {"d": 48, "tours": 3, "couches_decodeur": 1, "tetes": 4},        # la taille du pilote de référence (0,41 M, d = 48)
    "g05m": {"d": 64, "tours": 3, "couches_decodeur": 1, "tetes": 4},
    "g1m": {"d": 96, "tours": 3, "couches_decodeur": 1, "tetes": 4},
    "g2m": {"d": 128, "tours": 3, "couches_decodeur": 2, "tetes": 4},
}


def construire_graphe(symboles: int, jetons: int, roles_d_arete: list[str], taille: str = "g2m", tours: int | None = None) -> PiloteGraphe:
    c = dict(CONFIGURATIONS_GRAPHE[taille])
    if tours is not None:
        c["tours"] = tours
    return PiloteGraphe(symboles, jetons, roles_d_arete, **c)


def aretes_du_lot(pas: list[dict], N: int, appareil) -> torch.Tensor:
    """Les arêtes des pas d'un lot en indices globaux (b × (1 + N) + 1 + indice) → [M, 4] long."""
    morceaux = []
    for b, p in enumerate(pas):
        a = p.get("aretes")
        if a is None or not len(a):
            continue
        a = np.asarray(a, dtype=np.int64).copy()
        a[:, :2] += b * (1 + N) + 1
        morceaux.append(a)
    if not morceaux:
        return torch.zeros((0, 4), dtype=torch.long, device=appareil)
    return torch.as_tensor(np.concatenate(morceaux)).to(appareil, non_blocking=True)


# ═══════════════════════════════ l'inférence pas à pas, avec le cache des vecteurs ═══════════════════════════════

class RapideGraphe:
    """L'inférence d'un `PiloteGraphe` en boucle fermée : l'état d'un pas encodé par propagation (en entier, ou seulement le voisinage
    modifié grâce à `Vecteurs`), puis le décodeur pas à pas de `code_rapide.Pas` (clés gardées). `incremental` : repropager seulement
    les nœuds dont la ligne, les arêtes entrantes ou une source au tour d'avant ont changé."""

    def __init__(self, r: PiloteGraphe, incremental: bool = True):
        from pilote.code_rapide import Rapide
        r.eval()
        self.r = r
        self.d = r.d
        self.rapide = Rapide.__new__(Rapide)
        Rapide.__init__(self.rapide, r)
        self.incremental = incremental
        self.vecteurs = Vecteurs()
        self.compteurs = {"nœuds": 0, "recalculés": 0, "pas": 0, "rembobinés": 0}

    def rembobiner(self, etape: int) -> None:
        self.compteurs["rembobinés"] += self.vecteurs.rembobiner(etape)

    @torch.inference_mode()
    def pas(self, lignes: np.ndarray, etat: EtatGraphe | None = None, etape: int = 0):
        """L'état encodé (H [1 + T, d]) et les clés / valeurs de l'attention croisée ; rend un `code_rapide.Pas`."""
        from pilote.code_rapide import Pas
        r = self.r
        T = lignes.shape[0]
        aretes = etat.aretes_tableau(r.role_id) if etat is not None else np.zeros((0, 4), dtype=np.int32)
        a = torch.as_tensor(aretes.astype(np.int64)) if len(aretes) else torch.zeros((0, 4), dtype=torch.long)
        a_ = a.clone()
        if a_.shape[0]:
            a_[:, :2] += 1
        masque = torch.ones(1, T, dtype=torch.bool)
        src, dst, role, rang = r.arcs_complets(a_, masque)
        x = torch.cat([r.cls.unsqueeze(0), self.rapide.plonger(lignes)], 0)
        cles = etat.cles if etat is not None else [("l", k) for k in range(T)]
        self.compteurs["pas"] += 1
        self.compteurs["nœuds"] += T
        if self.incremental and etat is not None:
            tours = self._propager_incremental(x, src, dst, role, rang, cles, lignes, etape)
        else:
            tours = r.tours_de_propagation(x, src, dst, role, rang)
            self.compteurs["recalculés"] += T
        H = r.fin_encodeur(tours[-1])
        memoire = []
        h, hd = self.rapide.tetes, self.d // self.rapide.tetes
        for c in self.rapide.couches:
            kv = torch.nn.functional.linear(H, *c["ca_kv"])
            k, v = kv.split(self.d, -1)
            memoire.append((k.reshape(-1, h, hd).transpose(0, 1), v.reshape(-1, h, hd).transpose(0, 1)))
        return Pas(self.rapide, H, memoire)

    def _propager_incremental(self, x, src, dst, role, rang, cles, lignes, etape) -> list[torch.Tensor]:
        """Les tours de propagation en ne recalculant que les nœuds sales : au tour 0, ceux dont la ligne ou les arêtes entrantes ont
        changé (ou nouveaux) ; au tour l, ceux-là, plus ceux dont une source est sale au tour l − 1. Le résumé (0) est toujours
        recalculé. Les vecteurs sont lus et écrits dans `Vecteurs` par clé de nœud."""
        r = self.r
        T = x.shape[0]
        self.vecteurs.marquer(etape)
        self.vecteurs.avancer()
        # les arêtes entrantes de chaque nœud (hors soi / résumé, qui ne changent pas) : une signature par nœud, en clés de nœud
        M = src.shape[0]
        entrantes: list[list] = [[] for _ in range(T)]
        s_, d_, r_, g_ = src.tolist(), dst.tolist(), role.tolist(), rang.tolist()
        for m in range(M):
            if r_[m] in (r.SOI, r.RESUME):
                continue
            entrantes[d_[m]].append((cles[s_[m] - 1] if s_[m] else ("cls",), r_[m], g_[m]))
        signatures = [tuple(sorted(e)) for e in entrantes]
        octets = [b""] + [l.tobytes() for l in lignes]
        anciens = [None] + [self.vecteurs.get(c) for c in cles]
        sale = torch.zeros(T, dtype=torch.bool)
        sale[0] = True
        for t in range(1, T):
            a = anciens[t]
            if a is None or a[0] != octets[t] or a[1] != signatures[t]:
                sale[t] = True
        tours = [x]
        h = x
        for l, tour in enumerate(r.tours):
            if l:
                voisins_sales = torch.zeros(T, dtype=torch.bool).index_fill_(0, dst[sale[src]], True)
                sale = sale | voisins_sales
            # les vecteurs gardés du tour l + 1 pour les nœuds propres
            h_suivant = torch.empty_like(h)
            propres = (~sale).nonzero().flatten()
            if propres.numel():
                h_suivant[propres] = torch.stack([torch.as_tensor(anciens[t][2][l + 1]) for t in propres.tolist()])
            cibles = sale.nonzero().flatten()
            arcs = sale[dst]
            y = tour(h, src[arcs], dst[arcs], role[arcs], rang[arcs], cibles)
            h_suivant[cibles] = y[cibles]
            h = h_suivant
            tours.append(h)
        self.compteurs["recalculés"] += int(sale.sum())
        pile = torch.stack(tours, 1).numpy()                    # [T, tours + 1, d]
        for t in range(1, T):
            if sale[t] or anciens[t] is None:
                self.vecteurs.set(cles[t - 1], octets[t], signatures[t], pile[t].copy())
            else:
                self.vecteurs.toucher(cles[t - 1])
        return tours


# ═══════════════════════════════ la même inférence en numpy ═══════════════════════════════

class RapideGrapheNumpy:
    """`RapideGraphe` en numpy (voir `code_rapide.RapideNumpy` : pour un petit réseau, un appel torch coûte 5 à 30 µs, le calcul moins d'une) :
    les lignes plongées et le décodeur de `RapideNumpy` (`PasNumpy`), la propagation complète écrite en numpy (segment-softmax par
    `np.maximum.at` / `np.add.at`). Mêmes nombres que `PiloteGraphe` aux arrondis près (vérifié à 1e-4 par le test)."""

    def __init__(self, r: PiloteGraphe):
        from pilote.code_rapide import RapideNumpy
        self.r = r
        self.q = RapideNumpy(r)                              # les lignes, `hors`, le décodeur, les candidats
        self.d = r.d
        n = lambda t: t.detach().float().numpy().copy()  # noqa: E731
        lin = lambda m: (n(m.weight).T.copy(), n(m.bias))  # noqa: E731
        ln = lambda m: (n(m.weight), n(m.bias), m.eps)  # noqa: E731
        self.tours = [{"n1": ln(t.norme1), "q": lin(t.q), "k": lin(t.k), "v": lin(t.v), "o": lin(t.o), "role_k": n(t.role_k.weight),
                       "role_v": n(t.role_v.weight), "rang": n(t.rang.weight), "n2": ln(t.norme2), "l1": lin(t.dense[0]), "l2": lin(t.dense[2]),
                       "tetes": t.tetes} for t in r.tours]
        self.compteurs = {"nœuds": 0, "recalculés": 0, "pas": 0, "rembobinés": 0}

    def rembobiner(self, etape: int) -> None:
        pass

    def pas(self, lignes: np.ndarray, etat: EtatGraphe | None = None, etape: int = 0):
        from pilote.code_rapide import PasNumpy, _gelu, _ln
        r, q = self.r, self.q
        T = lignes.shape[0] + 1
        d = self.d
        x = np.concatenate([q.cls[None], q.plonger(lignes)], 0).astype(np.float32)
        a = etat.aretes_tableau(r.role_id).astype(np.int64) if etat is not None else np.zeros((0, 4), dtype=np.int64)
        # les arêtes du calque (indices + 1 : le résumé en 0), `soi` sur chaque nœud, `résumé` de chaque nœud vers 0
        idx = np.arange(T)
        src = np.concatenate([a[:, 0] + 1, idx, idx[1:]])
        dst = np.concatenate([a[:, 1] + 1, idx, np.zeros(T - 1, dtype=np.int64)])
        role = np.concatenate([np.minimum(a[:, 2], r.RESUME), np.full(T, r.SOI), np.full(T - 1, r.RESUME)])
        rang = np.concatenate([np.clip(a[:, 3], 0, RANGS - 1), np.zeros(T, dtype=np.int64), np.zeros(T - 1, dtype=np.int64)])
        M = src.shape[0]
        # les arêtes triées par cible : chaque nœud a au moins son arête `soi`, donc chaque segment est non vide et `reduceat` (par
        # segments) remplace `np.add.at` / `np.maximum.at` (lents : une écriture par élément)
        ordre = np.argsort(dst, kind="stable")
        src, dst, role, rang = src[ordre], dst[ordre], role[ordre], rang[ordre]
        debuts = np.searchsorted(dst, np.arange(T))
        for t in self.tours:
            h = t["tetes"]
            hd = d // h
            xn = _ln(x, *t["n1"])
            qd = (xn @ t["q"][0] + t["q"][1])[dst]
            ks = (xn @ t["k"][0] + t["k"][1])[src] + t["role_k"][role] + t["rang"][rang]
            vs = (xn @ t["v"][0] + t["v"][1])[src] + t["role_v"][role]
            s = (qd * ks).reshape(M, h, hd).sum(-1) * np.float32(1.0 / math.sqrt(hd))
            mx = np.maximum.reduceat(s, debuts, axis=0)                                   # [T, h]
            e = np.exp(s - mx[dst])
            z = np.add.reduceat(e, debuts, axis=0)
            al = e / np.maximum(z[dst], 1e-9)
            agg = np.add.reduceat(al[:, :, None] * vs.reshape(M, h, hd), debuts, axis=0)   # [T, h, hd]
            x = x + agg.reshape(T, d) @ t["o"][0] + t["o"][1]
            x = x + _gelu(_ln(x, *t["n2"]) @ t["l1"][0] + t["l1"][1]) @ t["l2"][0] + t["l2"][1]
        H = _ln(x, *q.fin_encodeur).astype(np.float32)
        self.compteurs["pas"] += 1
        self.compteurs["nœuds"] += T
        self.compteurs["recalculés"] += T
        memoire = []
        h = q.tetes
        hd = d // h
        for c in q.dec:
            kv = H @ c["kv"][0] + c["kv"][1]
            k, v = kv[:, :d], kv[:, d:]
            memoire.append((k.reshape(T, h, hd).transpose(1, 0, 2).copy(), v.reshape(T, h, hd).transpose(1, 0, 2).copy()))
        return PasNumpy(q, H, memoire)
