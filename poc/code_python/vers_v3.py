"""Le traducteur : les opérations de l'analyseur rejouées dans une base takalaya V3, puis les mesures refaites par les lectures de V3.

À quoi ça sert : l'analyseur (`analyseur.py`) écrit vers une liste d'opérations neutre (`operations.py`) parce que l'API de takalaya V3
n'était pas encore là. Ce module branche : il lit ces opérations, appelle le pont Python de takalaya V3 (`code/src/python.rs`) une
opération après l'autre, puis refait sur la base V3 ce que l'analyseur avait mesuré sur ses propres opérations — l'aller-retour octet
pour octet, la portée (`resolve_name` contre les renvois `référence` de l'analyseur), les 300 questions, les deux modifications (le
motif de FORME_DATE, le renommage du `n` d'`est_annee`) par une VERSION posée sur le calque du fichier ; après `fold_into`, l'arbre de
la base suit le texte (takalaya D78 : les composés qui contenaient l'ancien nœud sont reconstruits) — vérifié par le parcours de l'arbre
sans les étendues (`parcours_de_l_arbre`), la portée lue sur l'arbre (`portee_par_l_arbre`) et les 300 questions refaites.

Le module V3 n'est PAS installé dans le `.venv` de Cortex (un autre chantier tourne sur les bases de l'ancien format) : on charge le
`.so` construit (`cargo build --release --features python`) copié dans `poc/data/code_python/v3/takalaya.so`, sans toucher à
`sys.modules` (`charger_takalaya_v3`) ; `import takalaya` depuis le `.venv` rend toujours l'ancien module.

Exemple : la lecture `n` d'`est_annee` (octet 4180 de poc/ingestion/dates.py), opération
    {"op": "creer_noeud", "id": 41799, "calque": 41788, "type": "nom", "attributs": {"nom": "n", "contexte": "lecture"}}
    {"op": "etendue", "noeud": 41799, "fichier": 41611, "debut": 4180, "fin": 4181, ...}
devient `occurrence_in(est_annee, nom, [(attribut:nom, «n»), (attribut:contexte, «lecture»)], dates.py, 4180, 4181)` (D74 : la partie
`octet` la sépare de la lecture de l'octet 4206, sans se projeter).

La table de passage (PLAN-AGENT §10.9, précisée ici) :
- `declarer_schema` → `declare_schema("schéma:python")` ; ses sous-calques `types` et `rôles` ne sont pas créés : la nature (type ou
  rôle) fait partie de l'identité d'une entrée du schéma (D76). Les six noms que l'analyseur donne à un type et à un rôle (cas,
  commentaire, fonction, gestionnaire, nom, paramètre — V3.md F3 range `paramètre` dans les deux) sont deux entrées sous le même nom :
  `schema_type(S, "paramètre")` ≠ `schema_role(S, "paramètre")` ; `resolve_name_in("vocabulaire", "paramètre", S)` est refusé
  (`AmbiguousName`) : une lecture par nom dit la nature (`resolve_name_as`).
- `declarer_type`, `declarer_role` → `declare_type`, `declare_role` ; un rôle de rang (`argument#2`) → `ranked_role(argument, 2)`.
- `declarer_regle` → `add_rule`, une **règle-nœud** (takalaya D79 : `règle{sorte, cible, au_plus, dans: T}` rangée dans le calque du
  type ou du rôle T qu'elle règle — aucune arête réflexive) : `contient` (une famille développée en ses types ; complète, `dossier
  contient dossier` et `fonction contient fonction` compris ; une famille ne donne que ses types de sorte `nœud`, un calque contenu se
  nomme : la famille `structure` ne laisse plus ranger un dossier ni un fichier dans une fonction), `partie` (`ordonné` → `ordonné{cible: R}` dans T, « une au plus » →
  `accepte{cible: R, au_plus: 1}` dans T, la famille visée → `vers{cible: U}` dans R pour chaque type U de la famille),
  `invisible_depuis_l_interieur {classe}` → `invisible_depuis{cible: calque}` dans `classe` (la nature : depuis tout calque qu'elle
  contient), `arret {fichier, puis: python:natifs}` → `puis{cible: python:natifs}` dans `fichier` (D75) ; `rendu {type, gabarit}` →
  `rendu{pour: «gabarit»}` dans le type (D87 : comment s'écrit un nœud de ce type). Le calque `python:natifs` est créé DANS le calque du
  schéma (D75 : les natifs sont ceux du langage). Les autres règles de résolution sont déjà appliquées par l'analyseur (l'endroit où il ancre chaque occurrence).
- `creer_calque` → `create_calque(parent, type, nom)` ; un nom déjà pris dans le parent (deux `<listcomp>` dans une fonction : 562 cas
  sur poc/, jamais un nom que Python lie) devient `<listcomp>@<octet de début>`.
- `creer_noeud` → `occurrence_in` si le nœud a une étendue (D74), `compound_in` sinon (une variable, un natif, un module externe) ;
  chaque attribut est une partie `attribut:<clé>` vers une notion (son texte) ou un nombre (D45, D48) ; une liste (`opérateurs`) donne
  des rangs (`attribut:opérateurs#1`…).
- `lier` → `accumulate(de, rôle, vers, 1)` (D62 : des liens comptés, jamais des parties) ; `denoter` → `denote_in_calque` ;
  `etendue` d'un calque → `set_span` ; `texte_source` → `set_source` ; `from m import *` → `import_calque(fichier, m)`.

Lancement : `cd poc && ../.venv/bin/python -m code_python.vers_v3` (écrit `data/code_python/v3/rapport.json` et la base
`data/code_python/v3/cortex-poc.rkyv`).
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

from code_python.analyseur import RACINE_POC, SORTIE
from code_python.operations import Index, base_du_role, lire_dossier
from code_python.portee import NATIFS
from code_python.questions import GABARITS, LIAISONS, PREFIXES
from code_python.rendu import appliquer, plages_permises, seuls_les_octets_concernes
from code_python.schema import roles_des_gabarits, sans_coupure

DOSSIER_V3 = SORTIE / "v3"
# `CORTEX_TAKALAYA_V3` : un autre .so (un module en cours de construction, essayé sans remplacer celui que les autres chantiers chargent)
CHEMIN_DU_MODULE_V3 = Path(os.environ.get("CORTEX_TAKALAYA_V3") or DOSSIER_V3 / "takalaya.so")
FAMILLES = dict(structure=0, stats=1, nature=2, derived=3)
NOM_DU_SCHEMA = "schéma:python"


def charger_takalaya_v3(chemin: Path = CHEMIN_DU_MODULE_V3):
    """Le module takalaya V3, chargé depuis son fichier `.so`, sans passer par `sys.modules` ; rien s'il manque.

    À quoi ça sert : l'ancien module (installé dans le `.venv`) et le V3 doivent pouvoir vivre dans le même processus — un `pytest` lancé
    sur tout `poc/tests` importe l'ancien pour les autres tests. Exemple : `tk = charger_takalaya_v3()` ; `tk.Takalaya("en", **FAMILLES)
    .vocabulary_id("octet")` → 14 (takalaya D84 : 38 réservés) ; `import takalaya` rend toujours l'ancien.
    Ce qu'elle fait : un `ExtensionFileLoader` sous le nom `takalaya` (le nom de la fonction d'initialisation du `.so`), exécuté dans un
    module neuf ; vérifie que c'est bien la V3 (`occurrence_in`, D74).
    """
    if not chemin.exists():
        return None
    loader = importlib.machinery.ExtensionFileLoader("takalaya", str(chemin))
    spec = importlib.util.spec_from_file_location("takalaya", str(chemin), loader=loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    if not hasattr(module.Takalaya, "occurrence_in"):
        raise ImportError(f"{chemin} n'est pas takalaya V3 (pas d'occurrence_in)")
    return module


def memoire_residente_mo() -> float:
    """La mémoire résidente du processus, en Mo (lue dans /proc/self/statm)."""
    pages = int(Path("/proc/self/statm").read_text().split()[1])
    return pages * resource.getpagesize() / 1e6


def texte_d_attribut(valeur) -> str:
    """Le texte de la notion qui porte un attribut simple : la chaîne elle-même, `True`/`False`, le nombre écrit.

    Exemple : « lecture » → « lecture » ; vrai → « True » ; 3 → « 3 ».
    """
    if isinstance(valeur, bool):
        return "True" if valeur else "False"
    return str(valeur)


class Traducteur:
    """Une base takalaya V3 remplie par les opérations de l'analyseur, avec la table des ids (analyseur → V3) de chaque projet.

    Exemple : `t = Traducteur(tk)` ; `t.traduire(Path("data/code_python/cortex-poc"))` ; `t.ids["cortex-poc"][41788]` → l'id V3 du
    calque `est_annee`.
    """

    def __init__(self, tk, compter_fusions_sans_octet: bool = False):
        self.tk = tk
        self.m = tk.Takalaya("en", **FAMILLES)
        self.stats = self.m.families()["stats"]
        self.schema: int | None = None
        self.types: dict[str, int] = {}                 # nom de type (analyseur) → nœud V3
        self.noms_de_type: dict[int, str] = {}          # et retour
        self.roles: dict[str, int] = {}                 # nom de rôle (analyseur, rang compris) → nœud V3
        self.familles_de_type: dict[str, str] = {}      # type → famille (instruction, expression, motif, structure)
        self.sortes_de_type: dict[str, str] = {}        # type → sorte (calque, nœud)
        self.natifs: int | None = None
        self.ids: dict[str, dict[int, int]] = {}        # projet → id de l'analyseur → id V3
        self.noms_pris: set[tuple[int, str]] = set()    # (calque parent, nom) déjà donnés par create_calque
        self.fichiers: dict[str, dict[int, int]] = {}   # projet → id V3 d'un fichier → id analyseur
        self.compter_fusions_sans_octet = compter_fusions_sans_octet
        self.noeuds_du_fichier: dict[int, set[int]] = defaultdict(set)   # fichier V3 → les nœuds V3 qui y ont une étendue
        self.bilan_schema: dict[str, list] = defaultdict(list)
        self.regles_ecrites: set[int] = set()                  # les ids des règles-nœuds de schéma:python (D79)
        self.bilan = Counter()
        self.valeurs: dict[tuple, int] = {}                     # (type, valeur d'attribut) → son nœud (`valeur`)

    # --- le schéma ---

    def role(self, role: str) -> int:
        """Le nœud V3 d'un rôle de l'analyseur (structure, renvoi ou attribut), déclaré dans le schéma au premier usage, rang compris.

        Exemple : `role("argument#2")` → `ranked_role(argument, 2)` ; `role("attribut:nom")` → un rôle du schéma.
        """
        if role not in self.roles:
            base, rang = base_du_role(role)
            if rang is None:
                self.roles[role] = self.m.declare_role(self.schema, role)
            else:
                self.roles[role] = self.m.ranked_role(self.role(base), rang)
        return self.roles[role]

    def declarer(self, operations: list[dict]) -> None:
        """Les opérations `declarer_*` → le schéma V3 : types, rôles, règles (la table de l'en-tête). Idempotent (deux projets)."""
        r = {nom: self.m.vocabulary_id(nom) for nom in ("contient", "ordonné", "vers", "accepte", "invisible_depuis", "puis")}
        regles = []
        for o in operations:
            if o["op"] == "declarer_schema":
                self.schema = self.m.declare_schema(NOM_DU_SCHEMA)
            elif o["op"] == "declarer_type":
                self.types[o["type"]] = self.m.declare_type(self.schema, o["type"])
                self.noms_de_type[self.types[o["type"]]] = o["type"]
                self.familles_de_type[o["type"]] = o["famille"]
                self.sortes_de_type[o["type"]] = o.get("sorte", "nœud")
            elif o["op"] == "declarer_role":
                self.role(o["role"])
            elif o["op"] == "declarer_regle":
                regles.append(o)
        if self.natifs is None:
            self.natifs = self.m.create_calque(self.schema, self.types["natifs"], "python:natifs")
            # tous les noms natifs du langage (le module builtins), pas seulement ceux que le dépôt emploie : un nœud neuf d'une version
            # (`isinstance` écrit pour la première fois) trouve le sien (PLAN-AGENT §11.9) ; un natif que l'analyseur crée est le même nœud
            # (même composé), sa dénotation la même
            attribut_nom = self.role("attribut:nom")
            for nom in sorted(NATIFS):
                natif, _ = self.m.compound_in(self.natifs, self.types["natif"], [(attribut_nom, self.valeur(nom))], 1)
                self.m.denote_in_calque(self.natifs, nom, natif)
        par_famille = defaultdict(list)                  # pour `vers` : tous les types de la famille
        noeuds_par_famille = defaultdict(list)           # pour `contient` : ses types de sorte `nœud` (un calque contenu se nomme)
        for nom, famille in self.familles_de_type.items():
            par_famille[famille].append(self.types[nom])
            if self.sortes_de_type[nom] == "nœud":
                noeuds_par_famille[famille].append(self.types[nom])
        # les règles écrites par lots (takalaya D111, `add_rules`) : un appel au pont pour toutes, dans le même ordre que des `add_rule` un à
        # un — le lot est vidé avant chaque rôle neuf (un id alloué entre deux règles reste entre elles)
        lot: list[tuple] = []

        def regle(calque: int, sorte: int, cible: int, au_plus: int | None = None) -> None:
            lot.append((calque, sorte, cible, None, au_plus, None))

        def vider() -> None:
            if lot:
                ids = self.m.add_rules(lot) if hasattr(self.m, "add_rules") else \
                    [self.m.add_rule(c, s, x, au_moins=a, au_plus=b, pour=p) for c, s, x, a, b, p in lot]
                self.regles_ecrites.update(ids)
                lot.clear()

        def role(nom: str) -> int:
            if nom not in self.roles:
                vider()
            return self.role(nom)

        for o in regles:
            if o["regle"] == "contient":
                cibles = [c for contenu in o["contenus"] for c in ([self.types[contenu]] if contenu in self.types else noeuds_par_famille[contenu])]
                for cible in cibles:                     # D79 : `dossier contient dossier` est une règle-nœud rangée dans `dossier`
                    regle(self.types[o["type"]], r["contient"], cible)
            elif o["regle"] == "partie":
                if o["nombre"] == "ordonné":
                    regle(self.types[o["type"]], r["ordonné"], role(o["role"]))
                else:                                    # « une au plus » : `accepte{au_plus: 1}` (D82 ; l'ancien `unique`)
                    regle(self.types[o["type"]], r["accepte"], role(o["role"]), au_plus=1)
                if o["vers"] != "tout":
                    for famille in (o["vers"] if isinstance(o["vers"], list) else [o["vers"]]):    # un bloc : instructions et mise en forme
                        for cible in par_famille[famille]:
                            regle(role(o["role"]), r["vers"], cible)
            elif o["regle"] == "invisible_depuis_l_interieur":
                for cache in o["types"]:                 # « depuis tout calque contenu » : la cible `calque` (la nature, D75)
                    regle(self.types[cache], r["invisible_depuis"], self.m.vocabulary_id("calque"))
            elif o["regle"] == "arret":
                assert o["puis"] == "python:natifs", o
                regle(self.types[o["type"]], r["puis"], self.natifs)
        vider()
        # les gabarits de rendu (takalaya D87) : écrits après tous les rôles qu'ils nomment, attributs compris
        for role in roles_des_gabarits():
            self.role(role)
        rendu = self.m.vocabulary_id("rendu")
        for o in regles:
            if o["regle"] == "rendu":
                gabarit = o["gabarit"]
                try:
                    identifiant = self.m.add_rule(self.types[o["type"]], rendu, pour=self.m.intern(gabarit))
                except Exception as erreur:  # noqa: BLE001 — un module d'avant takalaya D131 ne lit pas `{?≤…}` : le gabarit sans coupure
                    if "≤" not in str(erreur) and "¶" not in str(erreur) and "⇥" not in str(erreur):
                        raise
                    identifiant = self.m.add_rule(self.types[o["type"]], rendu, pour=self.m.intern(sans_coupure(gabarit)))
                self.regles_ecrites.add(identifiant)

    def regle(self, calque: int, sorte: int, cible: int, au_plus: int | None = None) -> int:
        """Une règle-nœud (takalaya D79) rangée dans le calque d'un type ou d'un rôle de `schéma:python` ; comptée une fois (la même
        règle écrite deux fois — deux projets — est le même nœud).

        Exemple : `regle(fonction, contient, fonction)` rend l'id de `règle{sorte: contient, cible: fonction, dans: fonction}`.
        """
        identifiant = self.m.add_rule(calque, sorte, cible, au_plus=au_plus)
        self.regles_ecrites.add(identifiant)
        return identifiant

    def regles_d_attributs(self, operations: list[dict]) -> None:
        """Les rôles `attribut:<clé>` acceptés par chaque type qui les porte (une liste : ordonnée) — sinon un type qui a des règles
        `partie` refuserait ses attributs (D68, `RoleNotAccepted`)."""
        accepte, ordonne = self.m.vocabulary_id("accepte"), self.m.vocabulary_id("ordonné")
        vus = set()
        for o in operations:
            if o["op"] in ("creer_noeud",):
                for cle, valeur in (o.get("attributs") or {}).items():
                    vus.add((o["type"], cle, isinstance(valeur, list)))
        for type_, cle, liste in sorted(vus):
            self.regle(self.types[type_], ordonne if liste else accepte, self.role("attribut:" + cle))

    def regles_d_attributs_des_calques(self, operations: list[dict]) -> None:
        """Les rôles `attribut:<clé>` des calques (une `fonction` `asynchrone`, une `compréhension` de `sorte` `liste`) acceptés par leur
        type : un lien écrit dans une version est vérifié par les règles du schéma (takalaya D114) ; sans elles, l'attribut d'une fonction
        neuve est refusé (`fonction` n'accepte pas `attribut:asynchrone` : 503 fichiers du jeu de modifications de CommitPackFT).
        Écrites APRÈS les nœuds des fichiers (`base_d_avant`, `construire`) : les ids de la base ne bougent pas.

        Exemple : `créer_calque fonction {asynchrone: False}` → `règle{sorte: accepte, cible: attribut:asynchrone, dans: fonction}`.
        """
        accepte, ordonne = self.m.vocabulary_id("accepte"), self.m.vocabulary_id("ordonné")
        vus = set()
        for o in operations:
            if o["op"] == "creer_calque" and o["type"] in self.types:
                for cle, valeur in (o.get("attributs") or {}).items():
                    vus.add((o["type"], cle, isinstance(valeur, list)))
        for type_, cle, liste in sorted(vus):
            self.regle(self.types[type_], ordonne if liste else accepte, self.role("attribut:" + cle))

    # --- le contenu ---

    def valeur(self, valeur) -> int:
        """Le nœud d'une valeur d'attribut : un nombre pour un entier (D45), une notion de la langue des textes sinon (D48).

        Gardé dans `valeurs` (clé : le type et la valeur, `True` ≠ `1`) : `number` et `intern` rendent toujours le même nœud pour le
        même texte, et un appel au pont par attribut coûtait 0,9 s sur 60 fichiers du jeu git.
        """
        cle = (type(valeur), valeur)
        try:
            noeud = self.valeurs.get(cle)
        except TypeError:                       # une valeur qu'on ne hache pas : sans mémoire
            cle, noeud = None, None
        if noeud is None:
            if isinstance(valeur, int) and not isinstance(valeur, bool):
                noeud = self.m.number(str(valeur))
            else:
                noeud = self.m.intern(texte_d_attribut(valeur))
            if cle is not None:
                self.valeurs[cle] = noeud
        return noeud

    def parties_d_attributs(self, attributs: dict) -> list[tuple[int, int]]:
        """Les attributs d'un nœud en parties : `(attribut:clé, valeur)`, une liste en rangs.

        Exemple : {"nom": "n", "contexte": "lecture"} → [(attribut:nom, «n»), (attribut:contexte, «lecture»)].
        """
        parties = []
        for cle, valeur in attributs.items():
            if isinstance(valeur, list):
                for rang, element in enumerate(valeur, 1):
                    parties.append((self.role(f"attribut:{cle}#{rang}"), self.valeur(element)))
            else:
                parties.append((self.role("attribut:" + cle), self.valeur(valeur)))
        return parties

    def creer_calque(self, projet: str, o: dict, etendues: dict) -> int:
        """`creer_calque` → `create_calque` (le natifs de chaque projet = le calque `python:natifs` du schéma)."""
        ids = self.ids[projet]
        if o["type"] == "natifs":
            return self.natifs
        parent = ids[o["parent"]] if o.get("parent") is not None else None
        nom = o["nom"]
        if (o.get("parent"), nom) in self.denotes_autrement and self.denotes_autrement[(o.get("parent"), nom)] != o["id"]:
            # le nom du calque dénote un autre symbole dans le parent : une fonction définie deux fois (`@property` puis `@x.setter`),
            # ou liée aussi par un import (`try: from m import f` / `except: def f(…)`) — le symbole est une `variable` qui porte ce
            # nom (create_calque le dénoterait aussi) ; le calque prend son nom suivi de son octet
            nom = f"{nom}@{etendues[o['id']]['debut']}" if o["id"] in etendues else f"{nom}@#{o['id']}"
            self.bilan["calques renommés (nom dénotant un autre symbole)"] += 1
        if (parent, nom) in self.noms_pris:
            nom = f"{nom}@{etendues[o['id']]['debut']}" if o["id"] in etendues else f"{nom}@#{o['id']}"
            self.bilan["calques renommés (nom déjà pris dans le parent)"] += 1
        self.noms_pris.add((parent, nom))
        calque = self.m.create_calque(parent, self.types[o["type"]], nom)
        for cle, valeur in (o.get("attributs") or {}).items():
            self.m.accumulate(calque, self.role("attribut:" + cle), self.valeur(valeur), 1)
        return calque

    def creer_noeud(self, projet: str, o: dict, etendues: dict) -> int:
        """`creer_noeud` → `occurrence_in` (nœud venu du texte, D74) ou `compound_in` (variable, natif, module externe)."""
        ids = self.ids[projet]
        calque = ids[o["calque"]]
        parties = [(self.role(role), ids[cible]) for role, cible in o.get("parties", [])]
        parties += self.parties_d_attributs(o.get("attributs") or {})
        tete = self.types[o["type"]]
        etendue = etendues.get(o["id"])
        if etendue is None:
            noeud, cree = self.m.compound_in(calque, tete, parties, 1)
            self.bilan["nœuds sans étendue (compound_in)"] += 1
            if not cree:
                self.bilan["nœuds sans étendue fusionnés avec un autre"] += 1
            return noeud
        fichier = ids[etendue["fichier"]]
        if self.compter_fusions_sans_octet:
            noeud, cree = self.m.compound_in(calque, tete, parties, 1)
            if not cree:
                self.bilan["fusions sans octet"] += 1
            return noeud
        avant = self.m.allocated()
        noeud = self.m.occurrence_in(calque, tete, parties, fichier, etendue["debut"], etendue["fin"])
        self.noeuds_du_fichier[fichier].add(noeud)
        if self.m.allocated() == avant:
            self.bilan["occurrences fusionnées avec une autre (attendu 0)"] += 1
        self.bilan["occurrences (occurrence_in)"] += 1
        return noeud

    def traduire(self, dossier: Path) -> str:
        """Un dossier de sortie de l'analyseur (un projet) → la base (`traduire_operations`). Rend le nom du projet (le nom du dossier).
        """
        return self.traduire_operations(dossier.name, lire_dossier(dossier))

    def traduire_operations(self, projet: str, operations: list[dict]) -> str:
        """Les opérations d'un projet, dans l'ordre de chargement d'`operations.py` (le schéma, le projet, les fichiers) → la base :
        d'abord le schéma, puis les créations dans l'ordre (un fichier reçoit son texte dès sa création, pour que chaque étendue soit
        vérifiée contre lui), puis les liens, les dénotations et les étendues des calques (un lien peut viser un fichier suivant).
        Rend le nom du projet.
        """
        self.ids[projet] = {}
        self.fichiers[projet] = {}
        ids = self.ids[projet]
        self.declarer([o for o in operations if o["op"].startswith("declarer_")])
        self.regles_d_attributs(operations)
        etendues = {o["noeud"]: o for o in operations if o["op"] == "etendue"}
        self.denotes_autrement = {(o["calque"], o["etiquette"]): o["noeud"] for o in operations if o["op"] == "denoter"}
        textes = {o["calque"]: o["texte"] for o in operations if o["op"] == "texte_source"}
        differes = []
        for o in operations:
            if o["op"] == "creer_calque":
                ids[o["id"]] = self.creer_calque(projet, o, etendues)
                if o["id"] in textes:
                    self.m.set_source(ids[o["id"]], textes[o["id"]])
                    self.fichiers[projet][ids[o["id"]]] = o["id"]
                if o["id"] in etendues:
                    e = etendues[o["id"]]
                    differes.append({"op": "etendue_de_calque", "noeud": o["id"], "fichier": e["fichier"], "debut": e["debut"],
                                     "fin": e["fin"]})
            elif o["op"] == "creer_noeud":
                ids[o["id"]] = self.creer_noeud(projet, o, etendues)
            elif o["op"] in ("lier", "denoter"):
                differes.append(o)
        for o in differes:
            if o["op"] == "lier":
                if ids[o["de"]] == ids[o["vers"]]:      # `from . import *` dans le fichier qu'il importe : un lien réflexif (D13)
                    self.bilan["liens réflexifs sautés"] += 1
                    continue
                self.m.accumulate(ids[o["de"]], self.role(o["role"]), ids[o["vers"]], 1)
                self.bilan["liens (accumulate)"] += 1
            elif o["op"] == "denoter":
                self.m.denote_in_calque(ids[o["calque"]], o["etiquette"], ids[o["noeud"]])
                self.bilan["dénotations"] += 1
            else:
                self.m.set_span(ids[o["noeud"]], ids[o["fichier"]], o["debut"], o["fin"])
                self.noeuds_du_fichier[ids[o["fichier"]]].add(ids[o["noeud"]])
        # `from m import *` : le fichier voit la portée propre de m (D65) — aucun dans poc/ au 27 octobre 2026
        index_de_type = {o["id"]: o for o in operations if o["op"] == "creer_noeud" and o["type"] == "nom_importé"}
        for o in differes:
            if o["op"] == "lier" and o["role"] == "importe" and o["de"] in index_de_type \
                    and index_de_type[o["de"]]["attributs"].get("nom") == "*" and self.m.calque_type(ids[o["vers"]]) is not None \
                    and not self.m.is_compound(ids[o["vers"]]):      # un module externe (un composé) n'est pas un calque à importer
                fichier = self.calque_fichier(ids[index_de_type[o["de"]]["calque"]])
                if fichier == ids[o["vers"]]:            # `from subprocess import *` dans …/subprocess.py lancé en script : lui-même (D13)
                    self.bilan["import * de soi-même sauté"] += 1
                    continue
                self.m.import_calque(fichier, ids[o["vers"]])
                self.bilan["import *"] += 1
        return projet

    # --- les lectures communes ---

    def type_de(self, noeud: int) -> str | None:
        """Le nom du type d'un nœud V3 (son type de calque, ou la tête d'un composé)."""
        type_ = self.m.calque_type(noeud)
        return self.noms_de_type.get(type_) if type_ is not None else None

    def calque_fichier(self, noeud: int) -> int | None:
        """Le calque fichier qui contient un nœud, lu par `calque_path`."""
        for calque in self.m.calque_path(noeud):
            if self.type_de(calque) == "fichier" and self.m.source(calque) is not None:
                return calque
        return None

    def attribut(self, noeud: int, cle: str) -> str | None:
        """Le texte d'un attribut d'un nœud V3 (la notion de sa partie `attribut:clé`)."""
        valeur = self.m.part(noeud, self.role("attribut:" + cle))
        return None if valeur is None else self.m.name(valeur)


# ═══════════════════════════════ l'aller-retour ═══════════════════════════════

FEUILLES = {"nom": "nom", "littéral": "texte", "commentaire": "texte", "commentaire_de_fin": "texte"}


def rendre_par_les_feuilles(t: Traducteur, fichier: int) -> tuple[str, set[int], int]:
    """Le texte d'un fichier refait depuis la base V3 seule : les octets entre les parties (le texte source), et chaque feuille par
    l'attribut qu'elle porte dans la base (`attribut:nom`, `attribut:texte`) — l'algorithme de `rendu.py`, lu dans takalaya. Rend
    (texte, les nœuds atteints, le nombre de défauts d'emboîtement).

    À quoi ça sert : `render_source(f)` sans version rend le texte source posé (il ne prouve rien) ; ceci prouve que chaque occurrence a
    gardé son étendue et sa feuille (fusionnées, deux occurrences n'auraient qu'une étendue et le texte ne se referait pas).
    Ce qu'elle fait : les enfants d'un nœud = ses parties de structure (composé : `parts` hors attributs et noyau ; calque : ses liens
    de structure) qui ont une étendue, triés par début ; récursion, comme `Rendu.rendre_noeud`.
    """
    m = t.m
    source = m.source(fichier).encode("utf-8", "surrogateescape")
    structure = {v for k, v in t.roles.items() if not k.startswith("attribut:")} - {t.roles.get(r) for r in
                                                                                       ("référence", "appelle", "attribut_de", "importe",
                                                                                        "hérite", "membre")}
    atteints, defauts = set(), [0]

    def enfants(noeud: int) -> list[tuple[int, int, int]]:
        if m.is_compound(noeud):
            cibles = [cible for role, cible in m.parts(noeud) if role in structure]
        else:
            cibles = [cible for role, cible, _ in m.links_typed(noeud) if role in structure]
        avec = []
        for c in cibles:
            e = m.span(c)
            if e is not None and e[0] == fichier:
                avec.append((e[1], e[2], c))
        return sorted(avec)

    def rendre(noeud: int, debut: int, fin: int, morceaux: list[bytes]) -> None:
        atteints.add(noeud)
        type_ = t.type_de(noeud)
        if type_ in FEUILLES:
            morceaux.append((t.attribut(noeud, "texte") or t.attribut(noeud, FEUILLES[type_]) or "").encode("utf-8"))
            return
        position = debut
        for d, f, enfant in enfants(noeud):
            if d < position or f > fin:
                defauts[0] += 1
                continue
            morceaux.append(source[position:d])
            rendre(enfant, d, f, morceaux)
            position = f
        morceaux.append(source[position:fin])

    morceaux: list[bytes] = []
    rendre(fichier, 0, len(source), morceaux)
    return b"".join(morceaux).decode("utf-8", "surrogateescape"), atteints, defauts[0]


def aller_retour(t: Traducteur) -> dict:
    """Pour chaque fichier : `render_source(f)` (sans version) et le rendu par les feuilles, comparés au texte d'origine (lu sur le disque
    par l'analyseur, recopié dans `texte_source`)."""
    bilan = {"fichiers": 0, "render_source_identiques": 0, "par_les_feuilles_identiques": 0, "defauts": 0, "non_atteints": 0,
             "differents": []}
    for projet, fichiers in t.fichiers.items():
        for fichier in fichiers:
            original = t.m.source(fichier)
            bilan["fichiers"] += 1
            bilan["render_source_identiques"] += t.m.render_source(fichier) == original
            texte, atteints, defauts = rendre_par_les_feuilles(t, fichier)
            bilan["defauts"] += defauts
            if texte == original:
                bilan["par_les_feuilles_identiques"] += 1
            else:
                bilan["differents"].append(f"{projet}:{t.m.name(fichier)}")
            bilan["non_atteints"] += len(t.noeuds_du_fichier[fichier] - atteints)
    return bilan


# ═══════════════════════════════ la portée ═══════════════════════════════

def comparer_portee(t: Traducteur, projet: str, ops: list[dict]) -> dict:
    """`resolve_name` de V3 contre les renvois `référence` de l'analyseur, pour chaque occurrence `nom` (le nom de l'occurrence lu depuis
    son calque, D75).

    Exemple : `hacher` lu ligne 173 de poc/ingestion/lecteur_paragraphe.py, dans la méthode `Schema.hacher` : l'analyseur le renvoie à la
    fonction importée ligne 50 ; `resolve_name("hacher", <calque de la méthode>)` doit rendre le même nœud (la classe sautée).
    """
    ids = t.ids[projet]
    noms = {o["id"]: o for o in ops if o["op"] == "creer_noeud" and o["type"] == "nom"}
    references = defaultdict(list)
    for o in ops:
        if o["op"] == "lier" and o["role"] == "référence":
            references[o["de"]].append(o["vers"])
    bilan = Counter()
    desaccords = []
    for identifiant, o in noms.items():
        nom = o["attributs"]["nom"]
        occurrence = ids[identifiant]
        depuis = t.m.calque_parent(occurrence)
        trouve = t.m.resolve_name(nom, depuis)
        attendus = references.get(identifiant, [])
        bilan["occurrences"] += 1
        if not attendus:
            bilan["non résolues par l'analyseur"] += 1
            if trouve is not None:
                bilan["désaccords"] += 1
                desaccords.append({"nom": nom, "ligne": t.m.span_line(occurrence), "fichier": t.m.name(t.calque_fichier(occurrence)),
                                   "analyseur": None, "v3": trouve})
            continue
        attendu = ids[attendus[0]]
        sorte = "natif" if t.type_de(attendu) == "natif" else "symbole"
        bilan[f"vers un {sorte}"] += 1
        if trouve == attendu:
            bilan["accords"] += 1
        else:
            bilan["désaccords"] += 1
            if len(desaccords) < 30:
                desaccords.append({"nom": nom, "contexte": o["attributs"].get("contexte"), "ligne": t.m.span_line(occurrence),
                                   "fichier": t.m.name(t.calque_fichier(occurrence)), "depuis": t.m.name(depuis),
                                   "analyseur": t.m.render(attendu)[:80], "v3": None if trouve is None else t.m.render(trouve)[:80]})
    return {**bilan, "exemples_de_desaccords": desaccords}


def portee_sans_les_regles(t: Traducteur, projet: str, ops: list[dict]) -> dict:
    """Le contrôle n'est pas vide : la même comparaison sur une base où les règles de portée D75 manqueraient se lit en retirant leur
    effet — ici, compté sans rien réécrire : les occurrences dont la résolution D65 (toute la remontée, puis la base) diffère.

    Ce qu'elle fait : pour chaque occurrence, la remontée D65 simulée par les lectures V3 (`calque_path`, la portée propre de chaque étage
    par `denotations`), puis la base (`id`), comparée au renvoi de l'analyseur.
    """
    ids = t.ids[projet]
    noms = {o["id"]: o for o in ops if o["op"] == "creer_noeud" and o["type"] == "nom"}
    references = {o["de"]: o["vers"] for o in ops if o["op"] == "lier" and o["role"] == "référence"}
    portee_propre: dict[str, dict[int, int]] = {}
    bilan = Counter()
    for identifiant, o in noms.items():
        if identifiant not in references:
            continue
        nom = o["attributs"]["nom"]
        if nom not in portee_propre:
            portee_propre[nom] = dict(t.m.denotations(nom))
        trouve = None
        for calque in t.m.calque_path(t.m.calque_parent(ids[identifiant])):
            if calque in portee_propre[nom]:
                trouve = portee_propre[nom][calque]
                break
        if trouve is None:
            trouve = t.m.id(nom)
        bilan["occurrences"] += 1
        bilan["désaccords sans les règles D75"] += trouve != ids[references[identifiant]]
    return dict(bilan)


# ═══════════════════════════════ les 300 questions ═══════════════════════════════

class RepondeurV3:
    """Les 300 questions répondues par les lectures de takalaya V3 seules : `resolve_name` pour trouver un calque par son chemin, les
    liens entrants `appelle` et `référence`, les liens `paramètre#k`, `base#k`, `nom` d'un calque, `matching` sur un attribut, `span` et
    `span_line` (le gabarit de chaque question est celui de `questions.py`).

    Exemple : « Which functions call `est_date` (defined in `poc/ingestion/dates.py`)? » → le calque `est_date` (`resolve_name` étage
    par étage depuis le projet) → `sources_in_family(est_date, stats, appelle)` → pour chaque appel, la fonction qui le contient.
    """

    def __init__(self, t: Traducteur, projet: str):
        self.t, self.m = t, t.m
        self.racine = t.ids[projet][1]
        from code_python.repondeur import MOTIFS
        self.motifs = MOTIFS

    def enfant(self, calque: int, nom: str) -> int:
        """Le calque nommé `nom` directement dans `calque` (lu par `resolve_name`, gardé si son parent est bien `calque`)."""
        trouve = self.m.resolve_name(nom, calque)
        if trouve is None or self.m.calque_parent(trouve) != calque:
            raise KeyError(f"{nom} dans #{calque}")
        return trouve

    def fichier_par_chemin(self, chemin: str) -> int:
        courant = self.racine
        for morceau in chemin.split("/"):
            courant = self.enfant(courant, morceau)
        return courant

    def calque(self, chemin: str, qualifie: str = "") -> int:
        courant = self.fichier_par_chemin(chemin)
        for nom in [n for n in qualifie.split(".") if n]:
            courant = self.enfant(courant, nom)
        return courant

    def chemin(self, noeud: int) -> str:
        noms = []
        for calque in self.m.calque_path(self.t.calque_fichier(noeud)):
            if calque == self.racine:
                break
            noms.append(self.m.name(calque))
        return "/".join(reversed(noms))

    def qualifie(self, calque: int) -> str:
        noms = []
        while self.t.type_de(calque) in ("fonction", "classe", "lambda", "compréhension"):
            noms.append(self.m.name(calque).split("@")[0])
            calque = self.m.calque_parent(calque)
        return ".".join(reversed(noms))

    def fonction_englobante(self, noeud: int) -> str:
        calque = self.m.calque_parent(noeud)
        while self.t.type_de(calque) in ("lambda", "compréhension"):
            calque = self.m.calque_parent(calque)
        nom = "<module>" if self.t.type_de(calque) == "fichier" else self.qualifie(calque)
        return f"{self.chemin(noeud)}::{nom}"

    def entrants(self, cible: int, role: str) -> list[int]:
        return self.m.sources_in_family(cible, self.t.stats, self.t.role(role))

    def sortants(self, source: int, role: str) -> list[int]:
        return [c for c, _ in self.m.links_in_family(source, self.t.stats, self.t.role(role))]

    def ranges(self, calque: int, role: str) -> list[int]:
        """Les liens `role#1, role#2…` d'un calque, dans l'ordre des rangs."""
        sortie, rang = [], 1
        while f"{role}#{rang}" in self.t.roles:
            sortie += self.sortants(calque, f"{role}#{rang}")
            rang += 1
        return sortie

    def repondre(self, question: str):
        for sorte, motif in self.motifs.items():
            trouve = motif.match(question)
            if trouve:
                return getattr(self, sorte)(**trouve.groupdict())
        raise ValueError(f"question non reconnue : {question}")

    def callers(self, nom: str, chemin: str) -> list[str]:
        return sorted({self.fonction_englobante(a) for a in self.entrants(self.calque(chemin, nom), "appelle")})

    def callees(self, nom: str, chemin: str) -> list[str]:
        fonction = self.calque(chemin, nom)
        cible = f"{chemin}::{nom}"
        sortie, a_voir = set(), [fonction]
        while a_voir:                       # les membres de la fonction, et ceux de ses lambdas et compréhensions
            calque = a_voir.pop()
            for membre in self.m.calque_members(calque):
                type_ = self.t.type_de(membre)
                if type_ in ("lambda", "compréhension") and self.m.calque_type(membre) is not None and not self.m.is_compound(membre):
                    a_voir.append(membre)
                elif type_ == "appel" and self.fonction_englobante(membre) == cible:
                    for appelee in self.sortants(membre, "appelle"):
                        if self.t.type_de(appelee) in ("fonction", "classe"):
                            sortie.add(f"{self.chemin(appelee)}::{self.qualifie(appelee)}")
        return sorted(sortie)

    def params(self, nom: str, chemin: str) -> list[str]:
        return [PREFIXES.get(self.t.attribut(p, "sorte"), "") + self.t.attribut(p, "nom")
                for p in self.ranges(self.calque(chemin, nom), "paramètre")]

    def assigned(self, variable: str, nom: str, chemin: str) -> list[int]:
        fonction = self.calque(chemin, nom)
        symbole = self.m.resolve_name(variable, fonction)
        return sorted({self.m.span_line(o) for o in self.entrants(symbole, "référence") if self.t.attribut(o, "contexte") in LIAISONS})

    def readers(self, variable: str, chemin: str) -> list[str]:
        symbole = self.m.resolve_name(variable, self.fichier_par_chemin(chemin))
        symboles, file = {symbole}, [symbole]
        while file:
            for alias in self.entrants(file.pop(), "importe"):
                if self.t.type_de(alias) == "nom_importé" and alias not in symboles:
                    symboles.add(alias)
                    file.append(alias)
        return sorted({self.fonction_englobante(o) for s in symboles for o in self.entrants(s, "référence")
                       if self.t.attribut(o, "contexte") == "lecture"})

    def defines(self, nom: str) -> list[str]:
        return sorted({self.chemin(c) for _, c in self.m.denotations(nom)
                       if not self.m.is_compound(c) and self.t.type_de(c) == "classe" and self.t.calque_fichier(c) is not None
                       and self.m.calque_path(c)[-1] == self.racine})

    def importers(self, module: str) -> list[str]:
        valeur = self.m.id(module)
        if valeur is None:
            return []
        noeuds = self.m.matching(self.t.types["nom_importé"], [(self.t.role("attribut:module_résolu"), valeur)], [], [])
        return sorted({self.chemin(n) for n in noeuds if self.m.calque_path(n)[-1] == self.racine})

    def bases(self, nom: str, chemin: str) -> list[str]:
        classe = self.calque(chemin, nom)
        texte = self.m.source(self.t.calque_fichier(classe)).encode("utf-8")
        sortie = []
        for b in self.ranges(classe, "base"):
            _, d, f = self.m.span(b)
            sortie.append(texte[d:f].decode("utf-8"))
        return sortie

    def defline(self, nom: str, chemin: str) -> int:
        return self.m.span_line(self.sortants(self.calque(chemin, nom), "nom")[0])


def repondre_aux_questions(t: Traducteur, questions: list[dict], projet: str = "cortex-poc") -> dict:
    """Les questions répondues par `RepondeurV3`, comparées au corrigé de `questions.py` (calculé sur le modèle de l'analyseur)."""
    repondeur = RepondeurV3(t, projet)
    justes, par_sorte, fausses = 0, Counter(), []
    for q in questions:
        try:
            reponse = repondeur.repondre(q["question"])
        except Exception as erreur:          # noqa: BLE001 — une question sans réponse est comptée fausse, avec la raison
            reponse = f"erreur : {type(erreur).__name__}: {erreur}"
        juste = reponse == q["corrige"]
        justes += juste
        par_sorte[(q["sorte"], juste)] += 1
        if not juste and len(fausses) < 20:
            fausses.append({"id": q["id"], "question": q["question"], "corrige": q["corrige"], "reponse": reponse})
    return {"questions": len(questions), "justes": justes,
            "par_sorte": {s: f"{par_sorte[(s, True)]}/{par_sorte[(s, True)] + par_sorte[(s, False)]}" for s in GABARITS},
            "fausses": fausses}


# ═══════════════════════════════ les modifications par une version ═══════════════════════════════

def motif_de_forme_date_v3(t: Traducteur, dates: int) -> int:
    """Le littéral du motif de FORME_DATE, trouvé par les lectures V3 : le symbole FORME_DATE du fichier (`resolve_name`) → son
    occurrence en écriture (liens entrants `référence`, attribut `contexte`) → l'affectation qui l'a en `cible#1` (`callers`) → sa
    partie `valeur` (l'appel `re.compile(…)`) → sa partie `argument#1`."""
    m = t.m
    symbole = m.resolve_name("FORME_DATE", dates)
    ecriture = next(o for o in m.sources_in_family(symbole, t.stats, t.role("référence")) if t.attribut(o, "contexte") == "écriture")
    affectation = next(c for c, _ in m.callers(ecriture, t.role("cible")) if t.type_de(c) == "affectation")
    appel = m.part(affectation, t.role("valeur"))
    return m.part(appel, t.role("argument#1"))


def nouvelle_occurrence(t: Traducteur, version: int, ancien: int, remplacements: dict[str, str], texte: str) -> int:
    """Dans la version, l'occurrence qui remplace `ancien` : la même forme, les attributs changés (`remplacements` : clé → valeur), et la
    partie `octet` à l'octet où elle sera écrite (D74) ; son texte est donné à la version (`version_set_text`) ; son lien `référence`
    est celui de l'ancienne (takalaya retire les liens sortants de la feuille remplacée, D78 : son contenu a changé, Cortex écrit ceux
    du nœud neuf).

    Exemple : pour la lecture `n` de l'octet 4180, `{"nom": "nombre"}` → `nom{attribut:nom: «nombre», attribut:contexte: «lecture»,
    octet: 4180}` dans la version.
    """
    m = t.m
    octet = m.vocabulary_id("octet")
    parties = []
    for role, partie in m.parts(ancien):
        if role in (octet, m.vocabulary_id("dans")):
            continue
        cle = next((k.removeprefix("attribut:") for k, v in t.roles.items() if v == role and k.startswith("attribut:")), None)
        parties.append((role, m.intern(remplacements[cle]) if cle in remplacements else partie))
    _, debut, _ = m.span(ancien)
    parties.append((octet, m.number(str(debut))))
    neuf, _ = m.version_compound_in(version, m.calque_parent(ancien), m.head(ancien), parties, 1)
    m.version_set_text(version, neuf, texte)
    for symbole, compte in m.links_in_family(ancien, t.stats, t.role("référence")):   # le renvoi de l'occurrence : au nœud neuf
        if compte > 0:
            m.version_accumulate(version, neuf, t.role("référence"), symbole, compte)
    m.version_replace(version, ancien, neuf)    # D78 : takalaya reconstruit les composés qui contenaient l'ancien, jusqu'au calque
    return neuf


def lancer_les_tests(fichiers_rendus: dict[str, str], tests: list[str], temporaire: Path) -> str:
    """Les fichiers rendus écrits dans une copie de `poc/` (sans `data/`), puis pytest sur les tests donnés ; rend sa dernière ligne."""
    from code_python.modification import copier_poc
    dossier = Path(tempfile.mkdtemp(prefix="v3-modification-", dir=temporaire))
    try:
        copie = copier_poc(dossier)
        for chemin, texte in fichiers_rendus.items():
            (copie / chemin.removeprefix("poc/")).write_text(texte, encoding="utf-8")
        processus = subprocess.run([str(RACINE_POC.parent / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                    *tests], cwd=copie, capture_output=True, text=True, timeout=900)
        lignes = processus.stdout.strip().splitlines()
        return lignes[-1] if lignes else processus.stderr[-300:]
    finally:
        shutil.rmtree(dossier)


def parcours_de_l_arbre(t: Traducteur, fichier: int) -> tuple[set[int], int]:
    """Tous les nœuds atteints depuis un fichier en suivant l'arbre (les parties de structure d'un composé, les liens de structure d'un
    calque, comptes > 0), SANS regarder les étendues ; et le nombre d'enfants atteints qui n'ont pas d'étendue dans le fichier.

    À quoi ça sert : `rendre_par_les_feuilles` saute un enfant sans étendue et recopie les octets du texte à sa place — le texte refait
    serait juste même si l'arbre visait encore l'ancien `n` (qui a perdu son étendue). Ce parcours voit l'ancien `n` s'il est encore une
    partie de la comparaison.
    """
    m = t.m
    structure = {v for k, v in t.roles.items() if not k.startswith("attribut:")} - {t.roles.get(r) for r in
                                                                                       ("référence", "appelle", "attribut_de", "importe",
                                                                                        "hérite", "membre")}
    atteints, sans_etendue, a_voir = {fichier}, 0, [fichier]
    while a_voir:
        noeud = a_voir.pop()
        if m.is_compound(noeud):
            enfants = [c for r, c in m.parts(noeud) if r in structure]
        else:
            enfants = [c for r, c, compte in m.links_typed(noeud) if r in structure and compte > 0]
        for enfant in enfants:
            if enfant in atteints:
                continue
            atteints.add(enfant)
            e = m.span(enfant)
            if e is None or e[0] != fichier:
                sans_etendue += 1
            a_voir.append(enfant)
    return atteints, sans_etendue


def arbre_du_fichier(t: Traducteur, fichier: int, anciens: list[int], neufs: list[int]) -> dict:
    """D78 : après `fold_into`, le texte d'un fichier refait DEPUIS LES FEUILLES lues dans la base (`rendre_par_les_feuilles`) égale le
    texte du fichier ; en suivant l'arbre sans les étendues (`parcours_de_l_arbre`), aucun nœud remplacé n'est atteint, chaque nœud neuf
    l'est ; le nombre d'enfants atteints sans étendue est rapporté (un nœud de structure sans texte propre en a, avant comme après). Avant D78 (le binaire du 27 octobre au soir), le texte refait était juste aussi —
    l'ancien `n`, sans étendue, était sauté et ses octets recopiés —, mais l'arbre atteignait les 3 anciens `n` et 0 nœud neuf."""
    texte, _, defauts = rendre_par_les_feuilles(t, fichier)
    atteints, sans_etendue = parcours_de_l_arbre(t, fichier)
    return {"texte par les feuilles = texte du fichier": texte == t.m.source(fichier), "défauts": defauts,
            "anciens atteints": sum(1 for a in anciens if a in atteints), "neufs atteints": sum(1 for n in neufs if n in atteints),
            "enfants sans étendue": sans_etendue}


def portee_par_l_arbre(t: Traducteur, projet: str) -> dict:
    """La portée lue sur l'arbre de la base, telle qu'elle est (après modification comprise) : pour chaque occurrence `nom` atteinte depuis
    les feuilles d'un fichier, `resolve_name` de son attribut `nom` depuis son calque doit rendre la cible de son lien `référence`.

    Exemple : après le renommage, la lecture `nombre` de l'octet 4216 d'`est_annee` a `référence → symbole n` ; `resolve_name("nombre",
    est_annee)` doit rendre ce symbole (la dénotation `nombre` écrite après `fold_into`).
    """
    bilan = Counter()
    exemples = []
    for fichier in t.fichiers[projet]:
        _, atteints, _ = rendre_par_les_feuilles(t, fichier)
        for noeud in atteints:
            if t.type_de(noeud) != "nom":
                continue
            cibles = [c for c, compte in t.m.links_in_family(noeud, t.stats, t.role("référence")) if compte > 0]
            if not cibles:
                continue
            bilan["occurrences"] += 1
            trouve = t.m.resolve_name(t.attribut(noeud, "nom"), t.m.calque_parent(noeud))
            if trouve == cibles[0]:
                bilan["accords"] += 1
            else:
                bilan["désaccords"] += 1
                if len(exemples) < 10:
                    exemples.append({"nom": t.attribut(noeud, "nom"), "ligne": t.m.span_line(noeud), "fichier": t.m.name(fichier)})
    return {**bilan, "exemples_de_desaccords": exemples}


def modifications(t: Traducteur, projet: str, ops: list[dict], temporaire: Path | None, avec_tests: bool = True) -> dict:
    """Le motif de FORME_DATE et le renommage du `n` d'`est_annee`, chacun par une version posée sur le calque de `dates.py` : le rendu
    comparé à celui de l'analyseur (`rendu.appliquer`), seuls les octets visés changés, `rewind_version` → le fichier d'origine, puis
    `fold_into` → le texte de la base modifié et chaque nœud neuf à sa place.
    """
    m = t.m
    index = Index(ops)
    repondeur = RepondeurV3(t, projet)
    dates = repondeur.fichier_par_chemin("poc/ingestion/dates.py")
    dates_analyseur = index.fichier_par_chemin("poc/ingestion/dates.py")
    original = m.source(dates)
    from code_python.modification import motif_de_forme_date
    motif_analyseur = motif_de_forme_date(index)
    nouveau_motif = r'r"d:\d{4}(-\d{2}-\d{2})?"'
    n_annee = index.denotations[index.calque("poc/ingestion/dates.py", "est_annee")]["n"]
    modif_motif = [{"op": "remplacer", "noeud": motif_analyseur, "texte": nouveau_motif}]
    modif_nom = [{"op": "renommer", "noeud": n_annee, "etiquette": "nombre"}]
    bilan: dict = {}

    def un_essai(nom: str, faire, attendu_modifs: list[dict]) -> int:
        attendu = appliquer(index, dates_analyseur, attendu_modifs).decode("utf-8")
        version = m.open_version(dates)
        neufs = faire(version)
        rendu = m.render_source(dates, version)
        essai = {"rendu = rendu de l'analyseur": rendu == attendu,
                 "octets hors des nœuds visés": seuls_les_octets_concernes(original.encode(), rendu.encode(),
                                                                           plages_permises(index, attendu_modifs)),
                 "base inchangée pendant la version": m.render_source(dates) == original,
                 "octets": [len(original.encode()), len(rendu.encode())]}
        try:
            compile(rendu, "dates.py", "exec")
            essai["compile"] = True
        except SyntaxError as erreur:
            essai["compile"] = str(erreur)
        m.rewind_version(version)
        essai["rewind_version : fichier identique"] = m.render_source(dates, version) == original
        m.drop_version(version)
        bilan[nom] = essai
        return len(neufs)

    def motif(version: int) -> list[int]:
        ancien = motif_de_forme_date_v3(t, dates)
        return [nouvelle_occurrence(t, version, ancien, {"texte": nouveau_motif}, nouveau_motif)]

    def renommage(version: int) -> list[int]:
        symbole = m.resolve_name("n", repondeur.calque("poc/ingestion/dates.py", "est_annee"))
        anciens = sorted((o for o in m.sources_in_family(symbole, t.stats, t.role("référence")) if t.type_de(o) == "nom"),
                         key=lambda o: m.span(o)[1])
        return [nouvelle_occurrence(t, version, o, {"nom": "nombre"}, "nombre") for o in anciens]

    un_essai("motif de FORME_DATE", motif, modif_motif)
    occurrences_renommees = un_essai("renommage du n d'est_annee", renommage, modif_nom)
    bilan["renommage du n d'est_annee"]["occurrences renommées"] = occurrences_renommees
    if avec_tests and temporaire is not None:
        attendu_motif = appliquer(index, dates_analyseur, modif_motif).decode("utf-8")
        attendu_nom = appliquer(index, dates_analyseur, modif_nom).decode("utf-8")
        bilan["motif de FORME_DATE"]["tests/test_dates.py"] = lancer_les_tests({"poc/ingestion/dates.py": attendu_motif},
                                                                               ["tests/test_dates.py"], temporaire)
        bilan["renommage du n d'est_annee"]["tests/test_dates.py"] = lancer_les_tests({"poc/ingestion/dates.py": attendu_nom},
                                                                                     ["tests/test_dates.py"], temporaire)
    # les deux, consolidés dans la base l'un après l'autre
    attendu_final = appliquer(index, dates_analyseur, modif_motif + modif_nom).decode("utf-8")
    version = m.open_version(dates)
    ancien_motif = motif_de_forme_date_v3(t, dates)
    neuf_motif = motif(version)[0]
    m.fold_into(version)
    arbre_apres_motif = arbre_du_fichier(t, dates, [ancien_motif], [neuf_motif])
    version = m.open_version(dates)
    est_annee = repondeur.calque("poc/ingestion/dates.py", "est_annee")
    symbole_n = m.resolve_name("n", est_annee)
    anciens_n = [o for o in m.sources_in_family(symbole_n, t.stats, t.role("référence")) if t.type_de(o) == "nom"]
    neufs_nom = renommage(version)
    m.fold_into(version)
    m.denote_in_calque(est_annee, "nombre", symbole_n)      # le nom neuf du symbole : la portée n'est pas versionnée (D78, la limite)
    arbre_apres_nom = arbre_du_fichier(t, dates, anciens_n, neufs_nom)
    texte = m.source(dates)
    octets = texte.encode()
    bilan["arbre après fold_into (D78)"] = {"motif de FORME_DATE": arbre_apres_motif, "renommage du n d'est_annee": arbre_apres_nom}
    bilan["fold_into des deux"] = {
        "texte de la base = rendu de l'analyseur": texte == attendu_final,
        "render_source sans version": m.render_source(dates) == attendu_final,
        "le motif neuf à sa place": octets[m.span(neuf_motif)[1]:m.span(neuf_motif)[2]].decode() == nouveau_motif,
        "les occurrences neuves à leur place": [octets[m.span(n)[1]:m.span(n)[2]].decode() for n in neufs_nom],
        "étendues des occurrences neuves": [m.span(n)[1:] for n in neufs_nom],
    }
    return bilan


# ═══════════════════════════════ le tout ═══════════════════════════════

def construire(tk, operations: dict[str, list[dict]], compter_fusions_sans_octet: bool = False) -> tuple[Traducteur, dict]:
    """La base V3 de ces projets (nom → opérations déjà lues), avec le temps et la mémoire de la traduction seule (la lecture du jsonl
    n'est pas comptée)."""
    memoire_avant = memoire_residente_mo()
    debut = time.perf_counter()
    t = Traducteur(tk, compter_fusions_sans_octet)
    for projet, ops in operations.items():
        t.traduire_operations(projet, ops)
    t.regles_d_attributs_des_calques([o for ops in operations.values() for o in ops])
    duree = time.perf_counter() - debut
    mesure = {"secondes": round(duree, 1), "memoire_residente_mo": round(memoire_residente_mo(), 1),
              "memoire_ajoutee_mo": round(memoire_residente_mo() - memoire_avant, 1),
              "ids_alloues": t.m.allocated(), "bilan": dict(t.bilan), "schema": dict(t.bilan_schema),
              "regles_noeuds": len(t.regles_ecrites)}
    return t, mesure


def main() -> None:
    parser = argparse.ArgumentParser(description="les opérations de l'analyseur rejouées dans takalaya V3, et les mesures refaites")
    parser.add_argument("--projets", type=Path, nargs="*", default=[SORTIE / "cortex-poc", SORTIE / "takalaya-tests"])
    parser.add_argument("--questions", type=Path, default=SORTIE / "questions.jsonl")
    parser.add_argument("--temporaire", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--sans-tests", action="store_true", help="ne pas lancer pytest sur les fichiers modifiés")
    parser.add_argument("--sans-contre-mesure", action="store_true", help="ne pas reconstruire la base sans octet (le défaut D74)")
    arguments = parser.parse_args()
    tk = charger_takalaya_v3()
    if tk is None:
        sys.exit(f"{CHEMIN_DU_MODULE_V3} manque : cargo build --release --features python, puis copier libtakalaya.so")
    operations = {d.name: lire_dossier(d) for d in arguments.projets}
    t, ingestion = construire(tk, operations)
    DOSSIER_V3.mkdir(parents=True, exist_ok=True)
    base = DOSSIER_V3 / "cortex-poc.rkyv"
    debut = time.perf_counter()
    t.m.save(str(base))
    ingestion["sauvegarde_secondes"] = round(time.perf_counter() - debut, 2)
    ingestion["taille_base_mo"] = round(base.stat().st_size / 1e6, 1)
    ingestion["taille_jsonl_mo"] = round(sum(f.stat().st_size for d in arguments.projets for f in d.rglob("*.jsonl")) / 1e6, 1)
    ingestion["operations"] = sum(len(ops) for ops in operations.values())
    debut, avant = time.perf_counter(), memoire_residente_mo()
    rechargee = tk.Takalaya.load(str(base))
    ingestion["load : secondes, mémoire ajoutée (Mo)"] = [round(time.perf_counter() - debut, 2), round(memoire_residente_mo() - avant, 1)]
    del rechargee
    debut, avant = time.perf_counter(), memoire_residente_mo()
    archive = tk.Archive.open(str(base))
    ingestion["Archive.open : microsecondes, mémoire ajoutée (Mo)"] = [round((time.perf_counter() - debut) * 1e6),
                                                                        round(memoire_residente_mo() - avant, 1)]
    del archive
    rapport = {"ingestion": ingestion}
    rapport["aller_retour"] = aller_retour(t)
    rapport["portee"] = {nom: comparer_portee(t, nom, ops) for nom, ops in operations.items()}
    rapport["portee_sans_les_regles_D75"] = {nom: portee_sans_les_regles(t, nom, ops) for nom, ops in operations.items()}
    questions = [json.loads(l) for l in arguments.questions.open(encoding="utf-8")]
    rapport["questions"] = repondre_aux_questions(t, questions)
    rapport["modifications"] = modifications(t, "cortex-poc", operations["cortex-poc"], arguments.temporaire,
                                             avec_tests=not arguments.sans_tests)
    rapport["après modification"] = {"aller_retour": {k: v for k, v in aller_retour(t).items() if k != "differents"},
                                      "portee_par_l_arbre": {nom: portee_par_l_arbre(t, nom) for nom in operations},
                                      "questions": {k: v for k, v in repondre_aux_questions(t, questions).items() if k != "par_sorte"}}
    if not arguments.sans_contre_mesure:
        _, sans_octet = construire(tk, operations, compter_fusions_sans_octet=True)
        rapport["sans_octet (le défaut D74)"] = sans_octet["bilan"]
    (DOSSIER_V3 / "rapport.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rapport, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
