"""L'environnement de la réflexion récursive (PLAN-REFLEXION §6, §10) : la tâche est un calque, ses essais sont des étapes d'une version du
code, chaque retour est un fait, chaque sous-problème est un sous-calque ; le pilote voit une fenêtre bornée et choisit une action dans une
liste fermée que le masque restreint.

**Deux versions par tâche**, sur un cas : « ajouter `strict` à `est_date` et mettre à jour ses 45 appelants ».
- la **version du code** (`v_code`, posée sur le calque du projet) reçoit les opérations `<op>` ; chaque essai est son étape ouverte :
  `essayer` la gèle (`commit_version`, l'essai est gardé), `rembobiner` la jette (`rewind_version`). Toutes les sous-tâches écrivent dans
  la même version, l'une après l'autre : la sous-tâche du 3ᵉ appelant voit le paramètre ajouté par la tâche racine.
- la **version de la tâche** (`v_tache`, posée sur le calque `réflexion:tâches`) reçoit le calque `tâche:N`, ses sous-calques
  `sous-tâche:k` et tous les faits : le but, les retours, les sites à faire, les résultats rendus, les résultats de test. Elle n'est
  jamais rembobinée : quand un essai échoue et qu'on rembobine le code, le fait « le contrôle a échoué sur l'essai de l'étape 3 » reste —
  c'est ce que le solveur relit pour corriger. Chaque fait porte sa provenance : le pas, l'étape et le numéro de la version du code, et pour
  les tests l'empreinte des textes rendus.
À la fin, les deux versions sont jetées : la base ne change pas d'une tâche à l'autre (le même pas sur la même base rend les mêmes ids).

**Les actions** (liste fermée, `SORTES`) : `lire #n`, `appelants #f [in #calque]`, `lecteurs #s [in #calque]`, `chercher <nom> in
#calque`, `<op> … </op>` (les opérations de `code_python/convention.py` : créer, créer_calque, lier, délier, remplacer, renommer, attribut,
texte, et `renommer_calque` dans une tâche de commit ; `copier`, écrit par l'environnement), `ouvrir_sous_tâche <sorte de but> #cible clé=valeur…`, `rendre fait|échec`, `essayer`, `rembobiner`, `lancer_tests`. Bornes :
profondeur 3, 80 pas par (sous-)tâche, 1 500 pas en tout. Tout est déterministe (aucun hasard, tout parcours dans l'ordre des ids ou du
texte).

**Le masque** (`permis`) : ce que takalaya permet au pas courant, factorisé par sorte d'action et par élément de la fenêtre. Les règles-nœuds
de `schéma:python` (D79–D86 : `contient` pour ce qu'un calque peut recevoir, `accepte` / `ordonné` pour les rôles d'un type, `vers` pour
les types qu'un rôle vise) donnent la grammaire statique (`Grammaire`, écrite une fois dans `grammaire.json`) ; les règles `contient` de
`schéma:réflexion` disent quelles sous-tâches une tâche peut ouvrir ; l'état de la version dit le reste (essayer et rembobiner exigent un essai non vide, …).

**Le coût d'un pas** (`couts`, en microsecondes, par morceau) : la fenêtre, le masque, la lecture de l'action, son exécution dans takalaya,
l'écriture des faits ; `lancer_tests` à part (contrôle, compilation, pytest).
"""

from __future__ import annotations

import re
import time
from collections import Counter
from dataclasses import dataclass, field

from code_python.convention import ExecuteurTexte, lire_op
from code_python.convention import court as court_convention
from code_python.convention import parties_de
from code_python.executeurs import ROLES_DE_FAITS as ROLES_D_EXECUTION
from code_python.executeurs import SCHEMA_EXECUTION
from code_python.executeurs import TYPES_DE_FAITS as TYPES_D_EXECUTION
from reflexion import fenetre as F
from reflexion.monde import TYPES_CALQUES, Monde

SCHEMA_REFLEXION = "schéma:réflexion"
PREMIER_ID_DE_VERSION = 2 ** 31          # les ids propres d'une version (takalaya D112) : 2³¹ + place·2²⁴
PROFONDEUR_MAX = 3
PAS_MAX = 1500
PAS_MAX_PAR_TACHE = 80
# (les sortes et les verbes ajoutés pour les tâches de recherche — `appelés`, `membres`, `copier` — sont en dernier : les indices des
# sortes du jeu v1 ne bougent pas)
# (`noter`, ajoutée par le volet environnement de P4 — PLAN-INTELLIGENCE §6.1 —, est la dernière : les indices du jeu v2 ne bougent pas)
SORTES = ("lire", "appelants", "lecteurs", "chercher", "op", "ouvrir_sous_tâche", "rendre", "essayer", "rembobiner", "lancer_tests",
          "appelés", "membres", "noter")
# (`déplacer`, takalaya D108 : un calque existant rangé sous un autre parent — une méthode sortie de sa classe ; ajouté en dernier)
VERBES = ("créer", "créer_calque", "lier", "délier", "remplacer", "renommer", "attribut", "texte", "copier", "renommer_calque",
          "déplacer")
# Les sortes d'une note (`noter`, PLAN-INTELLIGENCE §6.1), liste fermée : une hypothèse (« la fonction fautive est decale »), une étape
# de plan (« d'abord l'import, puis l'appel »), une valeur retenue (« nom = strict »), un point à vérifier (« l'appel #1974 »).
SORTES_DE_NOTE = ("hypothèse", "étape", "valeur_retenue", "à_vérifier")
NOTES_MAX = 64                # au plus 64 notes par tâche (sous-tâches comprises) : au-delà, `noter` est refusée
LARGEUR_DE_NOTE = 80          # la valeur d'une note : au plus 80 caractères
# les verdicts de `rendre` : « fait » / « échec » (le but est atteint ou non) ; « lu » / « non_lu » (une vérification de lecteur : ce
# site fait-il vivre le nom ?)
VERDICTS_DE_RENDU = ("fait", "échec", "lu", "non_lu")
FEUILLES = {"nom", "littéral", "natif", "variable", "module_externe", "membre_externe", "commentaire", "ligne_vide"}
SYMBOLES = {"variable", "paramètre", "fonction", "classe", "nom_importé", "natif"}

# Les buts : sorte → gabarit de rendu (une règle `rendu` du type `but:<sorte>` dans schéma:réflexion) et sous-buts permis (règles
# `contient` de ce type). Le repère est un texte calculé à l'ouverture : « #97413 fonction est_date [poc › ingestion › dates.py] ».
BUTS = {
    "ajouter_paramètre": "ajouter le paramètre « {nom} » (mot-clé seul, sans défaut) à {repère} et passer {nom}={valeur} à chacun de "
                         "ses appelants",
    "mettre_à_jour_appel": "passer {nom}={valeur} à l'appel {repère}",
    "renommer_symbole": "renommer « {ancien} » en « {nouveau} » partout où il est lu ou écrit : {repère}",
    "renommer_dans": "renommer « {ancien} » en « {nouveau} » dans {repère}",
    "remplacer_appels": "remplacer chaque appel de {repère} par un appel de son enveloppe « {nouveau} », créée à la fin de son fichier et "
                        "importée où il le faut",
    "créer_enveloppe": "créer à la fin du fichier de {repère} la fonction « {nouveau} » qui appelle « {ancien} » avec les mêmes arguments",
    "remplacer_dans_fichier": "dans {repère}, remplacer les appels de « {ancien} » par « {nouveau} » et importer « {nouveau} » s'il le faut",
    "remplacer_appel": "remplacer « {ancien} » par « {nouveau} » dans l'appel {repère}",
    "appliquer_commit": "appliquer à {repère} le commit « {message} »",
    "modifier_portée": "modifier {repère} selon le commit (partie {partie})",
    # les tâches de recherche (PLAN-REFLEXION §11) : le but ne dit ni où agir ni quoi écrire
    "corriger_test": "le test « {nom} » échoue : trouver la fonction fautive (hors de tests/) et la corriger ; le test : {repère}",
    "examiner_fonction": "chercher la faute dans {repère} : inverser ses opérateurs l'un après l'autre et relancer le test",
    "essayer_correction": "inverser {repère} et relancer le test",
    "retirer_si_mort": "« {nom} » ne serait lu nulle part : vérifier ses lecteurs ; s'il est mort, le retirer avec ses imports ; {repère}",
    "vérifier_lecteur": "ce site fait-il vivre « {nom} » ? {repère}",
    "corriger_ordre": "deux appelants de {repère} passent « {premier} » et « {second} » dans le mauvais ordre : les trouver et les corriger",
    "vérifier_appel": "remettre « {premier} » et « {second} » dans l'ordre de la définition s'ils sont inversés dans {repère}",
    # la réparation (PLAN-INTELLIGENCE §2.4 b) : une modification a cassé un test ; la fonction modifiée est nommée (l'agent sait ce qu'il
    # vient d'écrire), l'endroit et la correction se lisent dans les faits d'erreur
    "réparer": "après une modification de {repère}, le test « {nom} » échoue : lire l'erreur et corriger la fonction",
}
SOUS_BUTS = {
    "ajouter_paramètre": ["mettre_à_jour_appel"],
    "renommer_symbole": ["renommer_dans"],
    "remplacer_appels": ["créer_enveloppe", "remplacer_dans_fichier"],
    "remplacer_dans_fichier": ["remplacer_appel"],
    "appliquer_commit": ["modifier_portée"],
    "corriger_test": ["examiner_fonction"],
    "examiner_fonction": ["essayer_correction"],
    "retirer_si_mort": ["vérifier_lecteur"],
    "vérifier_lecteur": ["vérifier_lecteur"],          # un import : ses propres lecteurs, un cran plus bas
    "corriger_ordre": ["vérifier_appel"],
}
# les nœuds qu'une correction peut inverser (le tableau INVERSES de `taches.py`)
TYPES_INVERSABLES = {"comparaison", "opération_binaire", "opération_booléenne", "littéral"}
CIBLE_DE_BUT = {"mettre_à_jour_appel": {"appel"}, "renommer_dans": TYPES_CALQUES, "créer_enveloppe": {"fonction"},
                "remplacer_dans_fichier": {"fichier"}, "remplacer_appel": {"appel"}, "modifier_portée": None,
                "examiner_fonction": {"fonction"}, "essayer_correction": TYPES_INVERSABLES, "vérifier_lecteur": {"nom", "nom_importé"},
                "vérifier_appel": {"appel"}}
TYPES_DE_FAITS = {
    "retour": "{action} → {verdict}[ : {détail}] (pas {pas})",
    "résultat": "{sous_tâche} : {verdict}[ — {détail}]",
    "à_faire": "{repère}",
    "vérification": "{sorte} : {verdict}[ — {détail}] (étape {étape} de la version {version}[, empreinte {empreinte}])",
    **{f"but:{sorte}": gabarit for sorte, gabarit in BUTS.items()},
    # P4 (PLAN-INTELLIGENCE §6.1, §6.3 b, §2.5) : la note du brouillon, et la trace d'un test rouge en faits
    "note": "{sorte} : {valeur}[ — {repère}]",
    "erreur_de_test": "{test} : {exception}[ « {message} »][ — obtenu {obtenu}][, attendu {attendu}][ — {fichier} l. {ligne}][ dans {fonction}]",
    "cadre_d_erreur": "{rang}. {fichier} l. {ligne}[ dans {fonction}]",
    "valeur_locale": "{nom} = {valeur}",
}
ROLES = ["action", "verdict", "détail", "pas", "étape", "version", "empreinte", "sous_tâche", "repère", "cible", "site", "nom", "valeur",
         "ancien", "nouveau", "message", "partie", "sorte", "symbole", "exécuteur", "premier", "second",
         "test", "fichier", "ligne", "fonction", "exception", "obtenu", "attendu", "comparateur", "rang", "erreur"]
# les faits du calque de la tâche que la fenêtre montre comme des nœuds : pointables, lisibles par `lire` (leur vue : leurs parties et
# leurs valeurs, relues dans la version de la tâche)
TYPES_VISIBLES = ("note", "erreur_de_test", "cadre_d_erreur", "valeur_locale")
ATTRIBUTS_VISIBLES = {"note": ("sorte", "valeur"),
                      "erreur_de_test": ("test", "exception", "message", "comparateur", "obtenu", "attendu", "fichier", "ligne", "fonction"),
                      "cadre_d_erreur": ("rang", "fichier", "ligne", "fonction"),
                      "valeur_locale": ("nom", "valeur")}
# le résultat d'un test est un fait de `schéma:exécution` (code_python/executeurs.py : son type, ses rôles, son gabarit), rangé dans le
# calque d'une tâche de réflexion : `schéma:réflexion` importe `schéma:exécution` (takalaya D115, `import_schema`)
FAITS_D_EXECUTION = ("résultat_de_test",)
NOEUDS = {"cible", "site", "symbole", "erreur"}   # les parties qui visent un nœud (du code, ou un fait : `erreur`) ; les autres sont des valeurs


# ═══════════════════════════════ le schéma et le journal ═══════════════════════════════

class SchemaReflexion:
    """`schéma:réflexion` (données, aucune ligne de Rust) : les types `tâche`, `sous_tâche`, les faits et leurs gabarits (dont
    `résultat_de_test`, le gabarit de `code_python/executeurs.py`), les règles `contient` entre buts. Déclaré une fois par base (gardé
    sur le traducteur)."""

    def __init__(self, t):
        m = t.m
        self.schema = m.declare_schema(SCHEMA_REFLEXION)
        self.types = {nom: m.declare_type(self.schema, nom) for nom in ["tâche", "sous_tâche", "tâches", *TYPES_DE_FAITS]}
        self.roles = {nom: m.declare_role(self.schema, nom) for nom in ROLES}
        rendu, contient = m.vocabulary_id("rendu"), m.vocabulary_id("contient")
        for nom, gabarit in TYPES_DE_FAITS.items():
            if not m.rules_of(self.types[nom]):
                m.add_rule(self.types[nom], rendu, pour=m.intern(gabarit))
        execution = m.declare_schema(SCHEMA_EXECUTION)          # comme `code_python.executeurs.Faits` le déclare
        self.roles_d_execution = {nom: m.declare_role(execution, nom) for nom in ROLES_D_EXECUTION}
        for nom in FAITS_D_EXECUTION:
            self.types[nom] = m.declare_type(execution, nom)
            if not m.rules_of(self.types[nom]):
                m.add_rule(self.types[nom], rendu, pour=m.intern(TYPES_D_EXECUTION[nom]))
        m.import_schema(self.schema, execution)
        for parent, enfants in SOUS_BUTS.items():
            existantes = {m.rule(r)["cible"] for r in m.rules_of(self.types[f"but:{parent}"])}
            for enfant in enfants:
                if self.types[f"but:{enfant}"] not in existantes:
                    m.add_rule(self.types[f"but:{parent}"], contient, self.types[f"but:{enfant}"])
        self.tous = m.create_calque(None, self.types["tâches"], "réflexion:tâches")
        self.contient = contient

    def sous_buts(self, m, sorte: str) -> list[str]:
        """Les sous-buts qu'une tâche de cette sorte peut ouvrir : les règles `contient` du type `but:<sorte>`, lues dans takalaya."""
        noms = {v: k for k, v in self.types.items()}
        return [noms[m.rule(r)["cible"]].removeprefix("but:") for r in m.rules_of(self.types[f"but:{sorte}"])
                if m.rule(r)["sorte"] == self.contient]


def schema_de(t) -> SchemaReflexion:
    if getattr(t, "_schema_reflexion", None) is None:
        t._schema_reflexion = SchemaReflexion(t)
    return t._schema_reflexion


class Journal:
    """Le calque d'une tâche et sa version : les sous-calques et les faits, écrits et relus à travers la version (voir l'en-tête).

    Exemple : `j = Journal(t, "tâche:12")` ; `j.ecrire(j.racine, "retour", action="lire #97413", verdict="ok", pas=1)` ;
    `j.rendre(fait)` → « lire #97413 → ok (pas 1) » (le gabarit du type `retour`, rendu par takalaya).
    """

    def __init__(self, t, nom: str):
        self.t, self.m = t, t.m
        self.s = schema_de(t)
        self.v = self.m.open_version(self.s.tous, own_ids=True)
        self.racine = self.m.version_create_calque(self.v, self.s.tous, self.s.types["tâche"], nom)
        self._membres: dict[tuple[int, str], list[int]] = {}
        self._rendus: dict[int, str] = {}

    def sous_calque(self, parent: int, nom: str) -> int:
        return self.m.version_create_calque(self.v, parent, self.s.types["sous_tâche"], nom)

    def ecrire(self, calque: int, sorte: str, /, **parties) -> int:
        """Un fait dans la version de la tâche : un composé de tête `sorte` rangé dans `calque` ; une partie de `NOEUDS` vise un nœud du
        code, un entier est un nombre, le reste une notion (son texte)."""
        m, roles = self.m, []
        noms = self.s.roles_d_execution if sorte in FAITS_D_EXECUTION else self.s.roles
        for role, x in parties.items():
            if x is None or x == "":
                continue
            if role in NOEUDS:
                noeud = x
            elif isinstance(x, int) and not isinstance(x, bool):
                noeud = m.number(str(x))
            else:
                noeud = m.intern(str(x))
            roles.append((noms[role], noeud))
        fait, _ = m.version_compound_in(self.v, calque, self.s.types[sorte], roles, 1)
        membres = self._membres.setdefault((calque, sorte), [])
        if fait not in membres:            # un fait identique (un second `lancer_tests` qui retrace la même erreur) est le MÊME composé : une fois
            membres.append(fait)
        return fait

    def membres(self, calque: int, sorte: str) -> list[int]:
        """Les faits d'une sorte rangés dans un calque, dans l'ordre d'écriture (lus à travers la version : `version_calque_members` ; la
        liste est gardée à jour à chaque écriture pour que la lecture d'un pas ne coûte pas la relecture de tout le calque)."""
        cle = (calque, sorte)
        if cle not in self._membres:
            self._membres[cle] = sorted(self.m.version_calque_members(self.v, calque, self.s.types[sorte]))
        return self._membres[cle]

    def partie(self, fait: int, role: str):
        identifiant = self.s.roles[role]
        return next((n for r, n in self.m.version_parts(self.v, fait) if r == identifiant), None)

    def valeur(self, fait: int, role: str) -> str | None:
        n = self.partie(fait, role)
        return None if n is None else self.m.name(n)

    def rendre(self, fait: int) -> str:
        """Le texte d'un fait, écrit par takalaya (`render_rules` : le gabarit de son type) ; un fait ne change pas, son texte est gardé."""
        if fait not in self._rendus:
            self._rendus[fait] = self.m.render_rules(fait, self.v)
        return self._rendus[fait]

    def fermer(self) -> None:
        self.m.drop_version(self.v)


# ═══════════════════════════════ la grammaire (les règles-nœuds de schéma:python) ═══════════════════════════════

class Grammaire:
    """Ce que les règles-nœuds de `schéma:python` permettent, par type et par rôle (takalaya D79–D86), lu une fois dans la base :
    `contient[T]` (les types qu'un calque de type T peut recevoir), `roles[T]` (les rôles qu'un nœud de type T accepte, avec leur borne
    `au_plus`, et s'ils sont ordonnés), `vers[R]` (les types que le rôle R peut viser).

    Exemple : `roles["appel"]` → {"fonction": 1, "argument": None (ordonné), "mot_clé": None (ordonné), …} ; `vers["mot_clé"]` ∋
    « argument_nommé » ; `contient["fonction"]` ∋ « appel », « si », « renvoi ».
    """

    def __init__(self, t):
        m = t.m
        sortes = {m.vocabulary_id(n): n for n in ("contient", "accepte", "ordonné", "vers")}
        roles_de_base = {v: k for k, v in t.roles.items() if "#" not in k}
        self.contient: dict[str, list[str]] = {}
        self.roles: dict[str, dict[str, dict]] = {}
        self.vers: dict[str, list[str]] = {}
        for nom, identifiant in sorted(t.types.items()):
            contient, roles = [], {}
            for r in m.rules_of(identifiant):
                regle = m.rule(r)
                sorte = sortes.get(regle["sorte"])
                if sorte == "contient" and regle["cible"] in t.noms_de_type:
                    contient.append(t.noms_de_type[regle["cible"]])
                elif sorte in ("accepte", "ordonné") and regle["cible"] in roles_de_base:
                    roles[roles_de_base[regle["cible"]]] = {"au_plus": regle["au_plus"], "ordonné": sorte == "ordonné"}
            self.contient[nom] = sorted(contient)
            self.roles[nom] = roles
        for identifiant, nom in sorted(roles_de_base.items(), key=lambda x: x[1]):
            cibles = [t.noms_de_type[m.rule(r)["cible"]] for r in m.rules_of(identifiant)
                      if sortes.get(m.rule(r)["sorte"]) == "vers" and m.rule(r)["cible"] in t.noms_de_type]
            if cibles:
                self.vers[nom] = sorted(cibles)
        self.familles = dict(t.familles_de_type)

    def en_json(self) -> dict:
        return {"contient": self.contient, "rôles": self.roles, "vers": self.vers, "familles": self.familles}


def grammaire_de(t) -> Grammaire:
    if getattr(t, "_grammaire", None) is None:
        t._grammaire = Grammaire(t)
    return t._grammaire


# ═══════════════════════════════ l'état ═══════════════════════════════

@dataclass
class Etape:
    """Une étape de la version du code (un essai) : ce que l'environnement y a écrit, pour la vue (takalaya n'a pas de lecture des liens
    à travers une version : APIs manquantes, PLAN-REFLEXION §10) et pour le retour arrière."""
    ecritures: int = 0
    neufs: list[str] = field(default_factory=list)
    liens: Counter = field(default_factory=Counter)          # (de, rôle, vers) → +1 (lier) / −1 (délier)
    remplaces: dict[int, int] = field(default_factory=dict)  # ancien → nouveau
    fichiers: set[int] = field(default_factory=set)
    renommes: set[int] = field(default_factory=set)          # les calques de la base renommés (`renommer_calque`, takalaya D123)
    deplaces: set[int] = field(default_factory=set)          # les calques de la base rangés sous un autre parent (`déplacer`, D108)


@dataclass
class Cadre:
    """Une (sous-)tâche en cours : son calque, son fait-but, sa sorte et ses arguments, sa cible, sa profondeur, ses pas."""
    calque: int
    but: int
    sorte: str
    args: dict
    cible: int | None
    profondeur: int
    nom: str
    pas: int = 0
    site: int | None = None
    teste: int | None = None          # le compteur de modifications au dernier `lancer_tests` de ce cadre
    repere: int = 0                   # le nombre d'étapes gardées de la version du code à son ouverture : `rendre échec` y revient


class Environnement:
    """Une tâche en cours dans un monde (voir l'en-tête). `observer()` rend la fenêtre, ses éléments, le masque et leur coût ; `agir(texte)`
    exécute une action et rend son retour en texte ; `fermer()` jette les deux versions.

    Exemple : `env = Environnement(monde, {"id": 12, "but": {"sorte": "ajouter_paramètre", "cible": 97413, "nom": "strict", "valeur":
    "False"}})` ; `env.agir("lire #97413")` → « ok : fonction est_date » ; `env.agir("lancer_tests")` → « contrôle : échec — … ».
    """

    profondeur_max = PROFONDEUR_MAX
    pas_max = PAS_MAX
    pas_max_par_tache = PAS_MAX_PAR_TACHE
    # la racine n'a que la borne totale (1ᵉʳ novembre 2026) : un commit de 70 portées ouvre 70 sous-tâches depuis la racine, et chaque
    # ouverture, chaque lecture qui mène à la portée suivante, est un pas de la racine — la borne de 80 la coupait au milieu (81 fichiers
    # des 324 de Cortex) ; une sous-tâche garde 80 pas
    pas_max_racine = PAS_MAX

    def __init__(self, monde: Monde, tache: dict, controleur=None, lanceur_de_tests=None):
        self.monde, self.t, self.m = monde, monde.t, monde.m
        self.tache = tache
        self.grammaire = grammaire_de(self.t)
        self.journal = Journal(self.t, f"tâche:{tache['id']}")
        self.s = self.journal.s
        self.v_code = self.m.open_version(monde.attache, own_ids=True)
        self.executeur = ExecuteurTexte(self.t, self.v_code)
        self.etape = 0
        self.ouvert = Etape()
        self.gelees: list[Etape] = []
        self.vus: list[int] = []
        self.pas_total = 0
        self.modifications = 0                # chaque écriture et chaque retour arrière dans la version du code
        self.fini = False
        self.verdict: str | None = None
        self.controleur = controleur
        self.lanceur_de_tests = lanceur_de_tests
        self.noms_de_role = {v: k for k, v in self.t.roles.items()}
        self._courts: dict[int, str] = {}
        self._touchees: list | None = None
        self._appelants: dict[int, int] = {}
        self.couts_tests: list[dict] = []
        self.sous_taches_ouvertes = 0
        # les faits du calque de la tâche montrés comme des nœuds (P4) : id du fait → (type, calque où il est rangé), dans l'ordre
        self.visibles: dict[int, tuple[str, int]] = {}
        self.notes: list[int] = []
        self.erreurs_du_cadre: dict[int, list[int]] = {}       # calque d'un cadre → les faits `erreur_de_test` de son dernier lancer_tests
        self.morts: set[tuple[int, int]] = set()                # (fait, rôle) des parties de faits dont la cible a été rembobinée (D159)
        self.traces_du_pas: list[dict] = []                     # les traces que le lanceur de tests a rendues pendant le `lancer_tests` en cours
        self.avec_traces = tache.get("avec_traces", True)
        but = tache["but"]
        racine = Cadre(self.journal.racine, 0, but["sorte"], dict(but), but.get("cible"), 0, f"tâche:{tache['id']}", site=but.get("cible"))
        racine.but = self.ecrire_but(racine.calque, but)
        self.pile = [racine]
        self.courant = but.get("cible")

    # ── les lectures (à travers la version du code et ce que l'environnement y a écrit) ──
    @property
    def cadre(self) -> Cadre:
        return self.pile[-1]

    def borne(self, cadre: Cadre) -> int:
        """La borne de pas d'un cadre : 80 pour une sous-tâche, la borne totale pour la racine."""
        return self.pas_max_par_tache if cadre.profondeur > 0 else self.pas_max_racine

    @property
    def non_teste(self) -> bool:
        """`lancer_tests` a-t-il quelque chose de neuf à dire dans ce cadre ? (la version a changé depuis son dernier lancement ici)"""
        return self.cadre.teste != self.modifications

    def etapes(self) -> list[Etape]:
        return [*self.gelees, self.ouvert]

    # ── les nœuds neufs : leur nom `$k` est la table de l'exécuteur ; leur type, leur calque, leurs parties se lisent à travers la
    #    version (takalaya D109 : version_head, version_calque_parent, version_parts…) ; leurs ids sont ceux de la version (D112) ──
    @property
    def neufs(self) -> dict[str, int]:
        """Les nœuds créés par la tâche : nom `$k` → id (la table de `code_python.differences.Executeur`)."""
        return self.executeur.executeur.neufs

    def est_neuf(self, n: int) -> bool:
        """Un nœud créé dans la version du code : un id de la plage propre à la version (D112), encore vivant (une étape jetée l'efface)."""
        return n is not None and n >= PREMIER_ID_DE_VERSION and self.m.version_exists(self.v_code, n)

    def type_de(self, n: int) -> str | None:
        if n in self.visibles:
            return self.visibles[n][0]
        if self.est_neuf(n):
            m, v = self.m, self.v_code
            return self.t.noms_de_type.get(m.version_calque_type(v, n) if m.version_is_calque(v, n) else m.version_head(v, n))
        return self.t.type_de(n)

    def est_calque(self, n: int) -> bool:
        if n in self.visibles:
            return False
        if self.est_neuf(n):
            return self.m.version_is_calque(self.v_code, n)
        return self.t.type_de(n) in TYPES_CALQUES and not self.m.is_compound(n)

    def parties_de_version(self, n: int) -> list[tuple[str, int]]:
        """Les parties d'un nœud neuf (composé) lues dans la version, nommées (rôles de structure et `attribut:clé`, sans ancrage ni
        octet)."""
        return [(nom, c) for r, c in self.m.version_parts(self.v_code, n) if (nom := self.noms_de_role.get(r))]

    def nom_de(self, n: int) -> str | None:
        """Le nom d'un nœud qui en a un : un calque (fonction, fichier…), un `nom`, un `paramètre`, une `variable`, un `nom_importé` ; pour
        un fait visible : la sorte d'une note, le test d'une erreur, la fonction d'un cadre d'erreur, le nom d'une valeur locale."""
        if n in self.visibles:
            return self.journal.valeur(n, {"note": "sorte", "erreur_de_test": "test", "cadre_d_erreur": "fonction",
                                           "valeur_locale": "nom"}[self.visibles[n][0]])
        if self.est_neuf(n):
            if self.est_calque(n):                              # le nom demandé (l'exécuteur ajoute « @$k » à un nom déjà pris)
                return (self.m.version_name(self.v_code, n) or "").split("@", 1)[0] or None
            return next((self.m.name(c) for r, c in self.parties_de_version(n) if r == "attribut:nom"), None)
        if self.est_calque(n):
            if any(n in e.renommes for e in self.etapes()):     # renommé dans la version (« @#c » si le nom était pris)
                return (self.m.version_name(self.v_code, n) or "").split("@", 1)[0] or self.m.name(n)
            return self.m.name(n)
        if self.t.type_de(n) in ("nom", "paramètre", "variable", "nom_importé", "natif", "attribut", "argument_nommé"):
            return self.t.attribut(n, "nom")
        return None

    def chemin(self, n: int) -> list[str]:
        if n in self.visibles:                                  # le cadre de la tâche où le fait est rangé
            return [self.m.version_name(self.journal.v, self.visibles[n][1]) or "tâche"]
        if self.est_neuf(n):
            calque = self.calque_de(n)
            dessus = list(self.chemin(calque))
            if self.est_calque(calque) and not (dessus and dessus[-1] == self.nom_de(calque)):
                dessus = dessus + [self.nom_de(calque) or "?"]
            return dessus + ([self.nom_de(n) or "?"] if self.est_calque(n) else [])
        renommes = {c for e in self.etapes() for c in e.renommes}
        if renommes and renommes.intersection(chemin := self.m.calque_path(n)):
            noms = []                     # `Monde.chemin_de`, avec le nom neuf d'un calque renommé dans la version (takalaya D123)
            for calque in chemin:
                if calque == self.monde.racine:
                    break
                if calque == n and self.t.type_de(n) not in TYPES_CALQUES:
                    continue
                if self.m.name(calque) is not None:
                    noms.append(self.nom_de(calque) if calque in renommes else self.m.name(calque))
            return list(reversed(noms))
        return self.monde.chemin_de(n)

    def court(self, n: int) -> str:
        """La première ligne du texte d'un nœud tel que la version le voit (60 caractères au plus) ; gardée jusqu'à la prochaine écriture.

        Un nœud de la base dont l'étendue ne contient aucun nœud que la version a touché a le texte de la base : il est lu dans le texte
        source (une tranche), sans rendre le nœud par la version — rendre un fichier entier pour sa première ligne coûtait jusqu'à 1 s."""
        if n in self.visibles:
            texte = self.journal.rendre(n)
            return texte if len(texte) <= 60 else texte[:59] + "…"
        if n not in self._courts:
            e = None if self.est_neuf(n) else self.m.span(n)
            if e is not None and not any(f == e[0] and e[1] <= d and fin <= e[2] for f, d, fin in self.etendues_touchees()):
                octets = self.monde.octets(e[0])
                texte = octets[e[1]:e[2]].decode("utf-8", "replace").strip()
                ligne = texte.splitlines()[0] if texte else ""
                self._courts[n] = ligne if len(ligne) <= 60 else ligne[:59] + "…"
                return self._courts[n]
            try:
                self._courts[n] = court_convention(self.t, n, self.v_code, 60)
            except Exception:  # noqa: BLE001 — un nœud sans texte (une notion, un nœud mort)
                self._courts[n] = self.m.name(n) or ""
        return self._courts[n]

    def _oublier_les_courts(self) -> None:
        """Après une écriture : seuls les textes courts des nœuds dont l'étendue contient un nœud touché (et ceux des nœuds neufs) sont
        recalculés ; les autres n'ont pas changé."""
        avant = set(self.etendues_touchees())
        self._touchees = None
        neuves = [e for e in self.etendues_touchees() if e not in avant]
        for n in list(self._courts):
            if self.est_neuf(n) or n >= PREMIER_ID_DE_VERSION:
                del self._courts[n]
                continue
            e = self.m.span(n)
            if e is None or any(f == e[0] and e[1] <= d and fin <= e[2] for f, d, fin in neuves):
                del self._courts[n]

    def etendues_touchees(self) -> list[tuple[int, int, int]]:
        """Les étendues des nœuds de la base que la version a touchés (remplacés, ou source d'un lien ajouté ou retiré), gardées jusqu'à
        la prochaine écriture."""
        if self._touchees is None:
            noeuds = set()
            for etape in self.etapes():
                noeuds |= set(etape.remplaces)
                noeuds |= {de for de, _, _ in etape.liens}
                noeuds |= etape.renommes
                noeuds |= etape.deplaces
            self._touchees = [e for x in noeuds if x < PREMIER_ID_DE_VERSION and (e := self.m.span(x)) is not None]
        return self._touchees

    def remplacant(self, n: int) -> int | None:
        for etape in reversed(self.etapes()):
            if n in etape.remplaces:
                return etape.remplaces[n]
        return None

    def attributs(self, n: int) -> list[tuple[str, str]]:
        if n in self.visibles:                                  # les valeurs du fait, relues dans la version de la tâche
            return [(r, v) for r in ATTRIBUTS_VISIBLES[self.visibles[n][0]] if (v := self.journal.valeur(n, r)) is not None]
        if self.est_neuf(n):                                     # par nom (l'ordre de la version est celui des ids de rôle)
            return sorted((r.removeprefix("attribut:"), self.m.name(c) or "?") for r, c in self.parties_de_version(n)
                          if r.startswith("attribut:") and r != "attribut:nom")
        sortie = []
        brutes = self.m.parts(n) if self.m.is_compound(n) else [(r, c) for r, c, k in self.m.links_typed(n) if k > 0]
        for r, c in brutes:
            nom = self.noms_de_role.get(r)
            if nom and nom.startswith("attribut:") and nom != "attribut:nom":
                sortie.append((nom.removeprefix("attribut:"), self.m.name(c) or "?"))
        return sortie

    def calque_de(self, n: int) -> int | None:
        """Le calque où un nœud est rangé (son `dans`) ; rien pour un fait visible (il est rangé dans le calque de la tâche)."""
        if n in self.visibles:
            return None
        if self.est_neuf(n):
            return self.m.version_calque_parent(self.v_code, n)
        return self.m.calque_parent(n)

    def parent(self, n: int) -> tuple[int, str] | None:
        if n in self.visibles or self.est_neuf(n) or self.est_calque(n):
            return None
        return self.monde.parent(n)

    def parties(self, n: int) -> list[tuple[str, int]]:
        """Les parties de structure d'un nœud vues par la version : celles de la base (ou du nœud neuf), plus les liens que la version a
        ajoutés, moins ceux qu'elle a retirés ; dans l'ordre du texte, puis les neuves par rôle et rang. Pour un fait visible : les nœuds
        qu'il vise (la cible d'une note ; la fonction, l'instruction, les cadres et les valeurs locales d'une erreur)."""
        if n in self.visibles:
            return self.parties_visibles(n)
        if self.est_neuf(n):                                     # rôle puis rang (un nœud neuf n'a pas d'étendue)
            base = [] if self.est_calque(n) else sorted(
                [(r, x) for r, x in self.parties_de_version(n) if not r.startswith("attribut:") and self.type_de(x) is not None],
                key=lambda p: (p[0].partition("#")[0], int(p[0].partition("#")[2] or 0)))
        else:
            base = parties_de(self.t, n)
        delta = Counter()
        for etape in self.etapes():
            for (de, role, vers), d in etape.liens.items():
                if de == n:
                    delta[(role, vers)] += d
        if not delta:
            return base
        presentes = Counter((r, x) for r, x in base)
        for cle, d in delta.items():
            presentes[cle] += d
        ordre = {paire: k for k, paire in enumerate(base)}

        def place(paire):
            role, _, rang = paire[0].partition("#")
            return (ordre.get(paire, 10 ** 6), role, int(rang) if rang.isdigit() else 0)
        return sorted([p for p, k in presentes.items() if k > 0], key=place)

    def parties_visibles(self, n: int) -> list[tuple[str, int]]:
        """Les parties d'un fait visible, relues dans la version de la tâche : `cible` (la fonction, ou le nœud d'une note), `site`
        (l'instruction à la ligne de l'échec), puis les cadres (`cadre#k`) et les valeurs locales (`locale#k`) d'une erreur. Une partie
        dont la cible a été rembobinée (`morts`, takalaya D159) n'est plus rendue : la note qui visait `$1` reste, sans sa cible."""
        type_ = self.visibles[n][0]
        sortie = [(r, x) for r in ("cible", "site") if (n, self.s.roles[r]) not in self.morts and (x := self.journal.partie(n, r)) is not None]
        if type_ == "erreur_de_test":
            sortie += [(f"cadre#{k}", f) for k, f in enumerate(self.sous_faits(n, "cadre_d_erreur"), 1)]
            sortie += [(f"locale#{k}", f) for k, f in enumerate(self.sous_faits(n, "valeur_locale"), 1)]
        return sortie

    def faits_morts(self) -> set[tuple[int, int]]:
        """Les (fait, rôle) des parties de faits visibles dont la cible ne vit plus — un nœud de la version du code qu'un retour arrière a
        effacé (takalaya D159 : `version_dead_parts` sur la version de la tâche ; sans cette lecture, chaque partie qui vise un id de version
        est testée par `version_exists`). Exemple : `noter hypothèse $1 x=1` puis `rembobiner` → {(note, rôle cible)}."""
        faits = list(self.visibles)
        if not faits:
            return set()
        if hasattr(self.m, "version_dead_parts"):
            return {(fait, role) for fait, role, _ in self.m.version_dead_parts(self.journal.v, faits)}
        sortie = set()
        for fait in faits:
            for role, cible in self.m.version_parts(self.journal.v, fait):
                if cible >= PREMIER_ID_DE_VERSION and not self.m.version_exists(self.v_code, cible):
                    sortie.add((fait, role))
        return sortie

    def sous_faits(self, erreur: int, sorte: str) -> list[int]:
        """Les faits d'une sorte rattachés à une erreur (leur partie `erreur`), dans l'ordre d'écriture."""
        calque = self.visibles[erreur][1]
        return [f for f in self.journal.membres(calque, sorte) if self.journal.partie(f, "erreur") == erreur]

    def delies(self, n: int) -> list[tuple[str, int]]:
        """Les parties de la base qu'une étape de la version a déliées de n et qui ne sont plus, dans la vue de n, liées sous aucun rôle :
        (le rôle d'origine, le nœud). Un commit qui décale une instruction la délie de `corps#26` avant de la relier à `corps#27` ; entre
        les deux, seule cette ligne la rend pointable (PLAN-REFLEXION §11.6)."""
        if n in self.visibles or self.est_neuf(n):
            return []
        if not any(de == n for etape in self.etapes() for de, _, _ in etape.liens):
            return []
        presents = {x for _, x in self.parties(n)}
        return [(r, x) for r, x in parties_de(self.t, n) if x not in presents]

    def attributs_bruts(self, n: int) -> list[tuple[str, int]]:
        """Les attributs d'un nœud tels qu'ils sont rangés (le nom du rôle `attribut:clé`, le nœud valeur), pour les recopier sans les
        relire en texte (un entier reste un nombre, une notion une notion)."""
        if n in self.visibles:
            return []
        if self.est_neuf(n):
            return [(r, c) for r, c in self.parties_de_version(n) if r.startswith("attribut:")]
        brutes = self.m.parts(n) if self.m.is_compound(n) else [(r, c) for r, c, k in self.m.links_typed(n) if k > 0]
        return [(nom, c) for r, c in brutes if (nom := self.noms_de_role.get(r)) and nom.startswith("attribut:")]

    def nombre_d_appelants(self, f: int) -> int:
        if f not in self._appelants:
            self._appelants[f] = len(self.m.sources_in_family(f, self.t.stats, self.t.role("appelle")))
        return self._appelants[f]

    def noeud_du_repere(self, repere: str) -> int | None:
        if repere.startswith("$"):
            return self.neufs.get(repere)
        return int(repere[1:]) if repere[1:].isdigit() else None

    def a_faire_restants(self, cadre: Cadre) -> tuple[list[int], int]:
        """Les faits `à_faire` du cadre dont le site n'est pas encore traité : ni rendu par une sous-tâche (un fait `résultat` de même
        site), ni remplacé dans la version. Rend (restants, total)."""
        faits = self.journal.membres(cadre.calque, "à_faire")
        if not faits:
            return [], 0
        rendus = {self.journal.partie(r, "site") for r in self.journal.membres(cadre.calque, "résultat")}
        remplaces = set()
        for etape in self.etapes():
            remplaces |= set(etape.remplaces)
        restants = [f for f in faits if (s := self.journal.partie(f, "site")) not in rendus and s not in remplaces]
        return restants, len(faits)

    def repere(self, n: int) -> str:
        """Le texte qui désigne un nœud dans un but ou un fait : « #97413 fonction est_date « def est_date(… » [poc › … › dates.py] »."""
        nom = self.nom_de(n)
        fichier = self.fichier_de(n)
        dans = f" fichier #{fichier}" if fichier is not None and fichier != n else ""
        return (f"#{n} {self.type_de(n)}" + (f" {nom}" if nom else "") + f" « {self.court(n)} » [{' › '.join(self.chemin(n))}]{dans}")

    # ── l'observation ──
    def observer(self) -> dict:
        """La fenêtre du pas courant, ses éléments, sa taille, le masque, et le coût de chacun (µs)."""
        debut = time.perf_counter()
        texte = F.fenetre(self)
        elements = F.elements(self, texte)
        milieu = time.perf_counter()
        permis = self.permis(elements)
        fin = time.perf_counter()
        return {"fenêtre": texte, "éléments": elements, "permis": permis, "caractères": len(texte),
                "coût": {"fenêtre": round((milieu - debut) * 1e6), "masque": round((fin - milieu) * 1e6)}}

    def permis(self, elements: list[dict]) -> dict:
        """Le masque (voir l'en-tête) : par sorte d'action, les éléments (indices dans `elements`) qu'elle peut viser ; pour `remplacer` et
        `délier`, les paires ; pour `ouvrir_sous_tâche`, la sorte de but et ses cibles ; un booléen pour les actions sans argument."""
        g = self.grammaire
        cadre = self.cadre
        budget = self.pas_total < self.pas_max and cadre.pas < self.borne(cadre)
        essai_vide = self.ouvert.ecritures == 0
        p: dict = {"rendre": True, "essayer": not essai_vide, "rembobiner": not essai_vide}
        if not budget:
            p["sortes"] = [s for s in ("rendre", "rembobiner") if p[s]]
            return p
        index = {e["repère"]: k for k, e in enumerate(elements)}
        neufs = [k for k, e in enumerate(elements) if e["neuf"]]
        courant = index.get(f"#{self.courant}") if self.courant is not None else None
        p.update({"lire": list(range(len(elements))),
                  "lire_partie": {courant: [r for r, _ in self.parties(self.courant)]} if courant is not None else {},
                  # `lire #n rôle` depuis un autre élément que le nœud en cours : permis pour tout élément qui a des parties (le rôle
                  # se lit dans la ligne « rangs » de sa vue ; il n'est vérifié qu'à l'exécution)
                  "lire_partie_de": [k for k, e in enumerate(elements) if e["type"] not in FEUILLES and e["type"] is not None],
                  "lire_neuf": sorted(self.neufs, key=lambda x: int(x[1:])), "appelants": [], "lecteurs": [], "chercher": [], "créer": [], "créer_calque": [],
                  "lier": [], "délier": {}, "remplacer": {}, "renommer": [], "attribut": [], "lancer_tests": self.non_teste,
                  "texte": [], "ouvrir_sous_tâche": {}, "copier": [], "appelés": [], "membres": {}})
        avec_texte = self.tache.get("textes_permis", False)
        if avec_texte:           # une tâche de commit : un calque de la base (fonction, classe) peut être renommé (takalaya D123) ou
            p["renommer_calque"] = []      # rangé sous un autre parent (`déplacer`, D108 : une méthode sortie de sa classe)
            p["déplacer"] = {}
        types_calques = {t for t, s in self.t.sortes_de_type.items() if s == "calque"}
        # `noter` (P4) : une sorte de la liste fermée, et une cible parmi les éléments (ou aucune : « - ») ; la borne de notes par tâche
        if len(self.notes) < NOTES_MAX:
            p["noter"] = {"sortes": list(SORTES_DE_NOTE), "cibles": [k for k, e in enumerate(elements) if e["type"] is not None]}
        for k, e in enumerate(elements):
            type_ = e["type"]
            if type_ is None or type_ in TYPES_VISIBLES:        # un fait visible se lit (`lire`, `lire_partie_de`) et se vise par `noter`
                continue
            n = int(e["repère"][1:])
            if not e["neuf"]:
                if type_ in ("fonction", "classe"):
                    p["appelants"].append(k)
                if type_ == "fonction":
                    p["appelés"].append(k)
                if type_ in SYMBOLES:
                    p["lecteurs"].append(k)
            if e["calque"]:
                p["chercher"].append(k)
                if g.contient.get(type_):
                    p["membres"][k] = g.contient[type_]
            elif g.roles.get(type_):
                p["copier"].append(k)             # un nœud qui n'est pas un calque se recopie avec des changements
            if e["calque"]:
                if g.contient.get(type_):
                    p["créer"].append(k)
                    if any(c in types_calques for c in g.contient[type_]):
                        p["créer_calque"].append(k)
                if g.roles.get(type_):
                    p["lier"].append(k)
                liens = [[role, index[f"#{x}"]] for role, x in self.parties(n) if f"#{x}" in index]
                if liens:
                    p["délier"][k] = liens
            elif not e["neuf"] and self.remplacant(n) is None:
                famille = g.familles.get(type_)
                cibles = [j for j in neufs if g.familles.get(elements[j]["type"]) == famille]
                if cibles:
                    p["remplacer"][k] = cibles
                if type_ == "nom":
                    p["renommer"].append(k)
            if any(r.startswith("attribut:") for r in g.roles.get(type_, {})):
                p["attribut"].append(k)
            if avec_texte:
                p["texte"].append(k)
                if e["calque"] and not e["neuf"] and type_ in ("fonction", "classe"):
                    p["renommer_calque"].append(k)
                    parents = [j for j, x in enumerate(elements) if j != k and x["calque"] and x["type"] in ("fichier", "classe", "fonction")]
                    if parents:
                        p["déplacer"][k] = parents
        if cadre.profondeur < self.profondeur_max:
            for sorte in self.s.sous_buts(self.m, cadre.sorte):
                types = CIBLE_DE_BUT.get(sorte)
                cibles = [k for k, e in enumerate(elements) if e["type"] is not None and e["type"] not in TYPES_VISIBLES and not e["neuf"]
                          and (types is None or e["type"] in types)]
                if cibles:
                    p["ouvrir_sous_tâche"][sorte] = cibles
        p["sortes"] = [s for s in SORTES if s != "op" and p.get(s)] + (["op"] if any(p.get(v) for v in VERBES) else [])
        return p

    # ── les écritures ──
    def ecrire_but(self, calque: int, but: dict) -> int:
        parties = {k: v for k, v in but.items() if k in ROLES and k not in ("sorte",)}
        if but.get("cible") is not None:
            parties["repère"] = self.repere(but["cible"])
        for k in ("symbole",):
            if isinstance(parties.get(k), str):
                parties[k] = self.noeud_du_repere(parties[k])
        return self.journal.ecrire(calque, f"but:{but['sorte']}", **parties)

    def retour(self, calque: int, action: str, verdict: str, detail: str) -> int:
        return self.journal.ecrire(calque, "retour", action=F.couper(action, 160), verdict=verdict, détail=F.couper(detail, 240),
                                   pas=self.pas_total, étape=self.etape, version=self.v_code)

    def lisible(self, texte: str) -> str:
        """Un refus de takalaya avec les noms des types et des rôles à la place de leurs ids (« le type argument_nommé n'accepte pas le
        rôle corps »)."""
        def nom(trouve):
            n = int(trouve.group(1))
            return self.t.noms_de_type.get(n) or self.noms_de_role.get(n) or trouve.group(0)
        return re.sub(r"#(\d+)", nom, texte)

    # ── les actions ──
    def agir(self, texte: str) -> str:
        """Exécute une action (voir l'en-tête) ; rend son retour en texte (« ok … », « erreur : … », « échec … »), écrit comme fait
        `retour` dans le calque de la tâche courante. Le coût du pas est gardé dans `self.dernier_cout`."""
        debut = time.perf_counter()
        texte = texte.strip()
        sorte = "op" if texte.startswith("<op>") else (texte.split(None, 1)[0] if texte else "")
        cadre_avant = self.cadre
        cout = {"lecture": 0, "takalaya": 0, "faits": 0}
        self.pas_total += 1
        self.cadre.pas += 1
        if self.fini:
            verdict, detail = "erreur", "la tâche est rendue"
        elif sorte not in SORTES:
            verdict, detail = "erreur", f"action inconnue : {sorte}"
        elif (self.pas_total > self.pas_max or cadre_avant.pas > self.borne(cadre_avant)) and sorte not in ("rendre", "rembobiner"):
            verdict, detail = "erreur", "borne de pas atteinte : rendre ou rembobiner"
        else:
            try:
                verdict, detail = getattr(self, "action_" + sorte)(texte, cout)
            except (ValueError, IndexError, KeyError) as erreur:
                verdict, detail = "erreur", f"action illisible ({erreur})"
        avant_faits = time.perf_counter()
        calque = cadre_avant.calque              # le retour de `rendre` va dans la tâche parente (la sous-tâche est fermée)
        if sorte == "rendre" and verdict == "ok" and not self.fini:
            calque = self.cadre.calque
        self.retour(calque, texte, verdict, detail)
        fin = time.perf_counter()
        cout["faits"] += round((fin - avant_faits) * 1e6)
        cout["total action"] = round((fin - debut) * 1e6)
        self.dernier_cout = cout
        return f"{verdict}" + (f" : {detail}" if detail else "")

    def _pointeur(self, texte: str) -> int:
        n = self.noeud_du_repere(texte)
        if n is None:
            raise ValueError(f"nœud illisible : {texte}")
        return n

    def _vu(self, *noeuds: int) -> None:
        for n in noeuds:
            if n in self.vus:
                self.vus.remove(n)
            self.vus.append(n)
        del self.vus[:-64]

    def action_lire(self, texte: str, cout: dict):
        """`lire #n` : la vue de n devient le nœud en cours ; `lire #n rôle` : la partie de n de ce rôle (descendre d'un cran sans en
        connaître l'id : « lire #42374 corps#30 »)."""
        mots = texte.split()
        n = self._pointeur(mots[1])
        if len(mots) > 2:
            enfant = next((x for r, x in self.parties(n) if r == mots[2]), None)
            if enfant is None:
                return "erreur", f"#{n} n'a pas de partie {mots[2]}"
            n = enfant
        t0 = time.perf_counter()
        type_ = self.type_de(n)
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        if type_ is None and not self.m.is_compound(n) and self.m.calque_type(n) is None:
            return "erreur", f"#{n} n'est pas un nœud du code"
        self.courant = n
        self._vu(n)
        nom = self.nom_de(n)
        return "ok", f"{type_}" + (f" {nom}" if nom else "")

    def _dans(self, mots: list[str]) -> int | None:
        if "in" in mots:
            return self._pointeur(mots[mots.index("in") + 1])
        return None

    def _ecrire_a_faire(self, sites: list[int], dans: int | None, sorte: str) -> int:
        cadre = self.cadre
        deja = {self.journal.partie(f, "site") for f in self.journal.membres(cadre.calque, "à_faire")}
        n = 0
        for site in sites:
            if dans is not None and dans not in self.m.calque_path(site) and dans != site:
                continue
            if site in deja:
                continue
            self.journal.ecrire(cadre.calque, "à_faire", site=site, repère=self.repere(site), sorte=sorte)
            deja.add(site)
            n += 1
        return n

    def action_appelants(self, texte: str, cout: dict):
        mots = texte.split()
        f = self._pointeur(mots[1])
        if self.type_de(f) not in ("fonction", "classe") or self.est_neuf(f):
            return "erreur", f"#{f} n'est ni une fonction ni une classe de la base"
        dans = self._dans(mots)
        t0 = time.perf_counter()
        sites = self.m.sources_in_family(f, self.t.stats, self.t.role("appelle"))
        sites = sorted(sites, key=lambda a: (self.monde.chemin_du_fichier(self.t.calque_fichier(a) or 0), (self.m.span(a) or (0, 0, 0))[1]))
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        if "fichiers" in mots:                         # une ligne par fichier appelant (le découpage d'un remplacement)
            fichiers = list(dict.fromkeys(self.t.calque_fichier(a) for a in sites))
            n = self._ecrire_a_faire(fichiers, None, "fichier")
            return "ok", f"{len(sites)} appelants dans {len(fichiers)} fichiers ; {n} fichiers écrits comme faits à_faire"
        n = self._ecrire_a_faire(sites, dans, "appel")
        return "ok", f"{n} appelants écrits comme faits à_faire" + (f" (dans #{dans})" if dans else "")

    def action_lecteurs(self, texte: str, cout: dict):
        """Les occurrences d'un symbole (liens entrants `référence`) ; à la racine d'un renommage sur plusieurs portées, une seule ligne par
        portée (le calque sous le fichier qui contient l'occurrence, ou le fichier pour une occurrence au niveau du module)."""
        mots = texte.split()
        s = self._pointeur(mots[1])
        if self.type_de(s) not in SYMBOLES or self.est_neuf(s):
            return "erreur", f"#{s} n'est pas un symbole de la base"
        dans = self._dans(mots)
        t0 = time.perf_counter()
        occurrences = sorted(self.m.sources_in_family(s, self.t.stats, self.t.role("référence")), key=lambda o: (self.m.span(o) or (0, 0, 0))[1])
        # les imports qui le nomment (`from x import s` : un `nom_importé` relié à s par `importe`), après les occurrences, par fichier
        importateurs = sorted(self.m.sources_in_family(s, self.t.stats, self.t.role("importe")),
                              key=lambda i: (self.monde.chemin_du_fichier(self.t.calque_fichier(i) or 0), i))
        occurrences += [i for i in importateurs if i not in occurrences]
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        if dans is None and "portées" in mots:
            portees = list(dict.fromkeys(portee_de(self, o) for o in occurrences))
            n = self._ecrire_a_faire(portees, None, "portée")
            return "ok", f"{len(occurrences)} occurrences dans {len(portees)} portées ; {n} portées écrites comme faits à_faire"
        if dans is not None and self.t.type_de(dans) == "fichier":      # la portée du module : ses occurrences hors des fonctions
            occurrences = [o for o in occurrences if portee_de(self, o) == dans]
        n = self._ecrire_a_faire(occurrences, dans, "occurrence")
        return "ok", f"{n} occurrences écrites comme faits à_faire" + (f" (dans #{dans})" if dans else "")

    def action_chercher(self, texte: str, cout: dict):
        mots = texte.split()
        nom, calque = mots[1], self._pointeur(mots[3])
        t0 = time.perf_counter()
        trouve = self.m.resolve_name(nom, calque)
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        if trouve is None:
            return "rien", f"« {nom} » n'est pas visible depuis #{calque}"
        self._vu(trouve)
        return "ok", f"#{trouve} {self.type_de(trouve)} [{' › '.join(self.chemin(trouve))}]"

    def action_appelés(self, texte: str, cout: dict):
        """`appelés #f` : les fonctions que les appels de f désignent (liens `appelle` des appels rangés dans f, ou dans une lambda ou une
        compréhension de f), une par fonction, dans l'ordre de leur premier appel ; une classe appelée compte par son `__init__`. Écrites
        comme faits `à_faire` ; le retour dit combien d'appels de f n'ont pas de cible (une méthode sur une valeur de type inconnu)."""
        mots = texte.split()
        f = self._pointeur(mots[1])
        if self.type_de(f) != "fonction" or self.est_neuf(f):
            return "erreur", f"#{f} n'est pas une fonction de la base"
        t0 = time.perf_counter()
        cibles, sans_cible = appeles(self, f)
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        n = self._ecrire_a_faire(cibles, None, "fonction")
        return "ok", f"{n} fonctions appelées écrites comme faits à_faire ; {sans_cible} appels sans cible connue"

    def action_membres(self, texte: str, cout: dict):
        """`membres #c type [clé=valeur]` : les nœuds de ce type rangés dans le calque c (`version_calque_members`, à travers la version),
        filtrés par un attribut s'il est donné, dans l'ordre du texte ; écrits comme faits `à_faire`.

        Exemple : `membres #2229 opération_binaire opérateur=+` → les additions de la fonction #2229."""
        mots = texte.split()
        c, type_ = self._pointeur(mots[1]), mots[2]
        if type_ not in self.t.types:
            return "erreur", f"type inconnu : {type_}"
        filtre = dict(x.split("=", 1) for x in mots[3:])
        t0 = time.perf_counter()
        noeuds = self.m.version_calque_members(self.v_code, c, self.t.types[type_])
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        noeuds = [n for n in noeuds if all(self.t.attribut(n, k) == v for k, v in filtre.items())]
        noeuds = sorted(noeuds, key=lambda n: ((self.m.span(n) or (0, 10 ** 9, 0))[1], n))
        n = self._ecrire_a_faire(noeuds, None, "membre")
        return "ok", f"{n} {type_} écrits comme faits à_faire" + (f" ({' '.join(mots[3:])})" if filtre else "")

    def action_noter(self, texte: str, cout: dict):
        """`noter <sorte> <#n|$k|-> <valeur>` (PLAN-INTELLIGENCE §6.1) : un fait `note{sorte, cible, valeur}` écrit dans le calque de la
        (sous-)tâche en cours, dans la version de la tâche (jamais rembobinée : une hypothèse reste quand l'essai qu'elle a guidé est jeté).
        La note devient un élément de la fenêtre (section NOTES, son repère `#id`) : pointable, lisible par `lire`. Sortes : `SORTES_DE_NOTE`
        ; cible : un élément de la fenêtre, ou « - » ; valeur : 80 caractères au plus.

        Exemple : `noter hypothèse #383359 fonction_fautive=valeur_en_texte` → « ok : note #2181038081 hypothèse » ; la fenêtre montre
        « #2181038081 note hypothèse : fonction_fautive=valeur_en_texte — #383359 fonction valeur_en_texte « def valeur_en_texte(… » »."""
        mots = texte.split(None, 3)
        if len(mots) < 3:
            return "erreur", "noter <sorte> <#n|$k|-> <valeur>"
        sorte, valeur = mots[1], (mots[3].strip() if len(mots) > 3 else "")
        if sorte not in SORTES_DE_NOTE:
            return "erreur", f"sorte de note inconnue : {sorte} (permises : {', '.join(SORTES_DE_NOTE)})"
        if len(self.notes) >= NOTES_MAX:
            return "erreur", f"{NOTES_MAX} notes au plus par tâche"
        cible = None if mots[2] == "-" else self._pointeur(mots[2])
        if cible is not None and self.type_de(cible) is None and not self.m.is_compound(cible):
            return "erreur", f"#{cible} n'est pas un nœud connu"
        t0 = time.perf_counter()
        repere = F.couper(self.repere(cible), 120) if cible is not None else None
        try:
            fait = self.journal.ecrire(self.cadre.calque, "note", sorte=sorte, valeur=F.couper(valeur, LARGEUR_DE_NOTE), cible=cible, repère=repere)
        except Exception as erreur:  # noqa: BLE001 — un module takalaya d'avant D159 refuse une cible créée par la version du code (`$k`)
            if cible is None or cible < PREMIER_ID_DE_VERSION:
                raise
            return "erreur", f"la cible {mots[2]} est un nœud de la version du code : le module takalaya refuse ({str(erreur)[:80]})"
        cout["faits"] += round((time.perf_counter() - t0) * 1e6)
        self.visibles[fait] = ("note", self.cadre.calque)
        self.notes.append(fait)
        return "ok", f"note #{fait} : {sorte}"

    def notes_visibles(self) -> list[int]:
        """Les notes des cadres de la pile (la tâche et ses sous-tâches ouvertes ; pour un essai de `essais`, aussi les cadres de la tâche
        qui l'a ouvert), dans l'ordre d'écriture."""
        calques = {c.calque for c in self.pile} | getattr(self, "calques_parents", set())
        return [f for f in self.notes if self.visibles[f][1] in calques]

    def action_op(self, texte: str, cout: dict):
        t0 = time.perf_counter()
        if texte.split()[1:2] == ["copier"]:
            return self.copier(texte, cout)
        try:
            o = lire_op(texte)
        except (ValueError, IndexError, KeyError) as erreur:
            return "erreur", f"opération illisible ({erreur})"
        if o["op"] in ("texte", "déplacer") and not self.tache.get("textes_permis"):
            return "erreur", f"l'opération {o['op']} n'est pas permise dans cette tâche"
        t1 = time.perf_counter()
        resultat = self.executeur.executer(texte)
        t2 = time.perf_counter()
        cout["lecture"] += round((t1 - t0) * 1e6)
        cout["takalaya"] += round((t2 - t1) * 1e6)
        if not resultat.startswith("ok"):
            return "erreur", self.lisible(resultat.removeprefix("erreur : "))
        self._noter(o)
        self._oublier_les_courts()
        self.ouvert.ecritures += 1
        self.modifications += 1
        cout["lecture"] += round((time.perf_counter() - t2) * 1e6)
        return "ok", resultat.removeprefix("ok").strip()

    def _noter(self, o: dict) -> None:
        """Ce que l'opération a écrit, gardé par l'environnement (les nœuds neufs, les liens, les remplacements, les fichiers touchés)."""
        e = self.ouvert
        noeud = self.executeur.executeur.noeud
        if o["op"] in ("créer", "créer_calque", "renommer"):
            ident = self.neufs[o["id"]]
            if o["op"] == "renommer":
                e.remplaces[noeud(o["nœud"])] = ident
            e.neufs.append(o["id"])
            e.fichiers.add(self.fichier_de(self.calque_de(ident)))
            self._vu(ident)
        elif o["op"] in ("lier", "délier"):
            de, vers = noeud(o["de"]), noeud(o["vers"])
            e.liens[(de, o["rôle"], vers)] += 1 if o["op"] == "lier" else -1
            e.fichiers.add(self.fichier_de(de))
        elif o["op"] == "remplacer":
            ancien, nouveau = noeud(o["ancien"]), noeud(o["nouveau"])
            e.remplaces[ancien] = nouveau
            e.fichiers.add(self.fichier_de(ancien))
        elif o["op"] in ("attribut",):
            e.fichiers.add(self.fichier_de(noeud(o["de"])))
        elif o["op"] == "texte":
            e.fichiers.add(self.fichier_de(noeud(o["nœud"])))
        elif o["op"] == "renommer_calque":
            calque = noeud(o["calque"])
            e.renommes.add(calque)
            e.fichiers.add(self.fichier_de(calque))
        elif o["op"] == "déplacer":
            calque = noeud(o["calque"])
            e.deplaces.add(calque)
            e.fichiers.add(self.fichier_de(calque))
            e.fichiers.add(self.fichier_de(noeud(o["parent"])))

    def copier(self, texte: str, cout: dict):
        """`<op> copier $k #n [rôle:nœud] [+rôle#r:nœud] [-rôle] [clé=valeur] [texte⁼"…"] </op>` : un nœud neuf du type de n, rangé dans
        le même calque, fait des parties et des attributs de n avec ces changements — `rôle:nœud` remplace (ou ajoute à la suite) la partie
        de ce rôle, `+rôle#r:nœud` l'insère au rang r (les rangs suivants montent d'un cran), `-rôle#r` la retire (ils descendent),
        `clé=valeur` change un attribut. L'opération est écrite en `créer` complet pour l'exécuteur (`code_python/differences.py`) : la
        fenêtre n'a pas à montrer chaque partie recopiée, seulement n et ce qui change (PLAN-REFLEXION §11.6).

        Exemple : `<op> copier $5 #446043 mot_clé#1:$4 </op>` — l'appel #446043 avec un mot-clé de plus ; `<op> copier $1 #2242
        opérateurs#1="<=" </op>` — la comparaison `x < LIMITE` écrite `x <= LIMITE`."""
        t0 = time.perf_counter()
        try:
            o = lire_copie(texte)
            ex = self.executeur.executeur
            for _, _, x in o["changements"]:
                if isinstance(x, str) and x not in ex.neufs:
                    return "erreur", f"{x} inconnu"
            if isinstance(o["source"], str) and o["source"] not in ex.neufs:
                return "erreur", f"{o['source']} inconnu"
            source = ex.noeud(o["source"])
            creation, bruts = self.etendre_copie(o, source)
        except (ValueError, IndexError, KeyError) as erreur:
            return "erreur", f"copie illisible ({erreur})"
        t1 = time.perf_counter()
        try:
            cree = ex.appliquer_une({**creation, "parties": creation["parties"] + [list(b) for b in bruts]})
        except Exception as erreur:  # noqa: BLE001 — un refus du schéma est un résultat
            return "erreur", self.lisible(str(erreur)[:200])
        t2 = time.perf_counter()
        cout["lecture"] += round((t1 - t0) * 1e6)
        cout["takalaya"] += round((t2 - t1) * 1e6)
        self.ouvert.neufs.append(o["id"])
        self.ouvert.fichiers.add(self.fichier_de(creation["calque"]))
        self._vu(cree)
        self._oublier_les_courts()
        self.ouvert.ecritures += 1
        self.modifications += 1
        return "ok", f"{o['id']} = #{cree}"

    def etendre_copie(self, o: dict, source: int) -> tuple[dict, list[tuple[str, int]]]:
        """La copie en `créer` : (l'opération, les attributs recopiés tels quels). Les parties de rang d'un même rôle sont tenues en liste
        (le rang = la place) ; les changements s'appliquent dans l'ordre écrit."""
        if self.est_calque(source):
            raise ValueError(f"#{source} est un calque (un calque se crée par créer_calque)")
        simples: dict[str, object] = {}
        rangs: dict[str, list] = {}
        for role, x in self.parties(source):
            base, _, rang = role.partition("#")
            if rang.isdigit():
                rangs.setdefault(base, []).append((int(rang), x))
            else:
                simples[role] = x
        rangs = {b: [x for _, x in sorted(l)] for b, l in rangs.items()}
        for mode, role, x in o["changements"]:
            base, _, rang = role.partition("#")
            if not rang.isdigit():
                if mode == "-":
                    del simples[role]
                else:
                    simples[role] = x
                continue
            liste, k = rangs.setdefault(base, []), int(rang) - 1
            if mode == "-":
                del liste[k]
            elif mode == "+":
                if k > len(liste):
                    raise IndexError(f"{role} : rang au-delà de {len(liste) + 1}")
                liste.insert(k, x)
            elif k < len(liste):
                liste[k] = x
            elif k == len(liste):
                liste.append(x)
            else:
                raise IndexError(f"{role} : rang au-delà de {len(liste) + 1}")
        parties = [[r, x] for r, x in simples.items()] + [[f"{b}#{k}", x] for b, l in rangs.items() for k, x in enumerate(l, 1)]
        changes = {f"attribut:{c}" for c in o["attributs"]}
        bruts = [(r, c) for r, c in self.attributs_bruts(source) if r not in changes]
        attributs = dict(o["attributs"])
        creation = {"op": "créer", "id": o["id"], "type": self.type_de(source), "calque": self.calque_de(source), "parties": parties,
                    "attributs": attributs}
        if o.get("texte") is not None:
            creation["texte"] = o["texte"]
        return creation, bruts

    def fichier_de(self, n: int) -> int | None:
        if n in self.visibles:
            return None
        if self.est_neuf(n):
            if self.est_calque(n) and self.type_de(n) == "fichier":
                return n
            return self.fichier_de(self.calque_de(n))
        if self.t.type_de(n) == "fichier":
            return n
        return self.t.calque_fichier(n)

    def fichiers_touches(self) -> list[int]:
        return sorted({f for e in self.etapes() for f in e.fichiers if f is not None})

    def action_ouvrir_sous_tâche(self, texte: str, cout: dict):
        mots = texte.split()
        sorte, cible = mots[1], self._pointeur(mots[2])
        cadre = self.cadre
        if cadre.profondeur >= self.profondeur_max:
            return "erreur", f"profondeur {self.profondeur_max} atteinte"
        if sorte not in self.s.sous_buts(self.m, cadre.sorte):
            return "erreur", f"une tâche {cadre.sorte} ne peut pas ouvrir de sous-tâche {sorte}"
        args = {"sorte": sorte, "cible": cible}
        for mot in mots[3:]:
            cle, _, valeur = mot.partition("=")
            args[cle] = self._pointeur(valeur) if cle in NOEUDS else valeur
        self.sous_taches_ouvertes += 1
        nom = f"sous-tâche:{self.sous_taches_ouvertes}"
        t0 = time.perf_counter()
        calque = self.journal.sous_calque(cadre.calque, nom)
        if self.ouvert.ecritures:                          # l'essai en cours est gardé : la sous-tâche part de là (takalaya D113)
            self._garder()
        sous = Cadre(calque, 0, sorte, args, cible, cadre.profondeur + 1, nom, site=cible, repere=self.m.version_step_count(self.v_code))
        sous.but = self.ecrire_but(calque, args)
        cout["faits"] += round((time.perf_counter() - t0) * 1e6)
        self.pile.append(sous)
        self.courant = cible
        self._vu(cible)
        return "ok", f"{nom} ouverte (profondeur {sous.profondeur})"

    def action_rendre(self, texte: str, cout: dict):
        mots = texte.split(None, 2)
        verdict = mots[1] if len(mots) > 1 else "fait"
        if verdict not in VERDICTS_DE_RENDU:
            return "erreur", f"verdict inconnu : {verdict}"
        cadre = self.cadre
        if verdict == "échec":                             # ce que la (sous-)tâche a écrit est jeté : retour à son ouverture (D111)
            if self.ouvert.ecritures or self.m.version_step_count(self.v_code) > cadre.repere:
                self._revenir_a(cadre.repere)
        elif self.ouvert.ecritures:                        # ce qu'elle a écrit est gardé
            self._garder()
        cadre = self.pile.pop()
        resume = F.couper(self.journal.rendre(cadre.but), 90)
        if not self.pile:                                   # la tâche racine : la tâche est rendue
            self.pile.append(cadre)
            self.fini, self.verdict = True, verdict
            self.journal.ecrire(cadre.calque, "résultat", sous_tâche=cadre.nom, verdict=verdict, détail=resume, site=cadre.site)
            return "ok", f"tâche rendue : {verdict}"
        parent = self.cadre
        self.journal.ecrire(parent.calque, "résultat", sous_tâche=cadre.nom, verdict=verdict, détail=resume, site=cadre.site)
        self.courant = parent.cible
        return "ok", f"{cadre.nom} rendue : {verdict}"

    def action_essayer(self, texte: str, cout: dict):
        if not self.ouvert.ecritures:
            return "erreur", "l'essai en cours est vide"
        t0 = time.perf_counter()
        n = self.ouvert.ecritures
        self._garder()
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        return "ok", f"essai gardé ({n} écritures) : étape {self.etape}"

    def action_rembobiner(self, texte: str, cout: dict):
        if not self.ouvert.ecritures:
            return "erreur", "l'essai en cours est vide"
        t0 = time.perf_counter()
        self.m.rewind_version(self.v_code)
        cout["takalaya"] += round((time.perf_counter() - t0) * 1e6)
        n = self.ouvert.ecritures
        self._oublier([self.ouvert])
        return "ok", f"essai jeté ({n} écritures)"

    def _oublier(self, etapes: list[Etape]) -> None:
        """Après un retour arrière : les noms `$k` des nœuds des étapes jetées sont rendus (takalaya a effacé les nœuds), ils sortent des
        VUS ; le nœud en cours revient à la cible du cadre s'il en était un."""
        for etape in etapes:
            for k in etape.neufs:
                ident = self.neufs.pop(k, None)
                if ident in self.vus:
                    self.vus.remove(ident)
                if ident is not None and self.courant == ident:
                    self.courant = self.cadre.cible
        self.ouvert = Etape()
        self._courts.clear()
        self._touchees = None
        self.modifications += 1
        self.morts |= self.faits_morts()                 # D159 : les parties de faits dont la cible vient d'être effacée

    def _garder(self) -> None:
        """L'essai en cours devient une étape gardée de la version du code (`commit_version`)."""
        self.m.commit_version(self.v_code)
        self.gelees.append(self.ouvert)
        self.ouvert = Etape()
        self.etape += 1

    def _revenir_a(self, k: int) -> None:
        """La version du code revient à sa k-ième étape gardée (takalaya D111, `rewind_to`) : les étapes gardées après elle et l'essai en
        cours sont jetés."""
        self.m.rewind_to(self.v_code, k)
        jetees = self.gelees[k:] + [self.ouvert]
        self.gelees = self.gelees[:k]
        self.etape = k
        self._oublier(jetees)

    def action_lancer_tests(self, texte: str, cout: dict):
        """Les vérifications du cadre courant : le contrôle de son but (lu sur le texte rendu par la version), la compilation des fichiers
        touchés, et à la racine pytest si la tâche en a ; chacune écrite comme fait `vérification` (et pytest test par test comme
        `résultat_de_test`)."""
        from reflexion import controles
        debut = time.perf_counter()
        cadre = self.cadre
        self.traces_du_pas = []
        verifs = controles.verifier(self, cadre, racine=len(self.pile) == 1)
        ecrire = time.perf_counter()
        morceaux, tout_ok = [], True
        for v in verifs:
            self.journal.ecrire(cadre.calque, "vérification", sorte=v["sorte"], verdict="ok" if v["ok"] else "échec", détail=F.couper(v["détail"], 200),
                                étape=self.etape, version=self.v_code, empreinte=v.get("empreinte"), exécuteur=v.get("exécuteur"))
            for nom, etat in sorted(v.get("tests", {}).items()):
                self.journal.ecrire(cadre.calque, "résultat_de_test", nom_du_test=nom, verdict=etat, exécuteur="pytest", version=self.v_code,
                                    empreinte=v.get("empreinte"))
            morceaux.append(f"{v['sorte']} : {'ok' if v['ok'] else 'échec'}" + (f" — {v['détail']}" if v["détail"] else ""))
            tout_ok &= v["ok"]
            if v.get("à_faire"):                              # ce qu'une vérification désigne (la trace d'un échec) : des faits à faire
                self._ecrire_a_faire(v["à_faire"], None, "trace")
        avant_traces = time.perf_counter()
        erreurs = self.ecrire_les_traces(cadre) if self.avec_traces else []
        self.erreurs_du_cadre[cadre.calque] = erreurs
        fin = time.perf_counter()
        self.couts_tests.append({**{v["sorte"]: v.get("µs", 0) for v in verifs}, "faits": round((fin - ecrire) * 1e6),
                                 "traces (faits)": round((fin - avant_traces) * 1e6),
                                 "traces (pytest)": sum(t.get("µs", 0) for t in self.traces_du_pas),
                                 "total": round((fin - debut) * 1e6)})
        cadre.teste = self.modifications
        return ("ok" if tout_ok else "échec"), " ; ".join(morceaux)

    def ecrire_les_traces(self, cadre: Cadre) -> list[int]:
        """Les tests rouges du `lancer_tests` en cours, en faits (PLAN-INTELLIGENCE §6.3 b, §2.5) : pour chaque test cassé que le lanceur a
        tracé (`controles.tracer` : pytest relancé sur les tests cassés avec le greffon `trace_reflexion_pytest`, 3 tests au plus), un fait
        `erreur_de_test` (test, exception, message, valeur obtenue et attendue d'une comparaison, fichier, ligne et fonction du point
        d'échec — le cadre le plus profond dans le projet —, et les nœuds de la base qu'ils désignent : `cible` la fonction, `site`
        l'instruction de la ligne) ; un fait `cadre_d_erreur` par cadre de la trace dans le projet (8 au plus, du test vers le point
        d'échec) ; un fait `valeur_locale` par variable locale du point d'échec (20 au plus, 200 caractères par valeur). Rend les ids des
        faits `erreur_de_test`, dans l'ordre des tests.

        Exemple (le projet des tests, `decale` fautive) : « tests/test_calc.py::test_somme : AssertionError « assert 24 == 36 » — obtenu
        24, attendu 36 — poc/tests/test_calc.py l. 5 dans test_somme »."""
        from reflexion import controles
        sortie, vus = [], set()
        for trace in self.traces_du_pas:
            for e in trace.get("erreurs", []):
                if e["test"] in vus or len(sortie) >= controles.TESTS_TRACES:
                    continue
                vus.add(e["test"])
                point = e.get("point") or {}
                cible, site = controles.noeuds_du_point(self, point.get("fichier"), point.get("ligne"))
                comparaison = e.get("comparaison") or {}
                erreur = self.journal.ecrire(
                    cadre.calque, "erreur_de_test", test=e["test"], exception=e.get("exception"), message=F.couper(e.get("message") or "", 160),
                    comparateur=comparaison.get("op"), obtenu=F.couper(comparaison.get("gauche") or "", 120) or None,
                    attendu=F.couper(comparaison.get("droite") or "", 120) or None, fichier=point.get("fichier"), ligne=point.get("ligne"),
                    fonction=point.get("fonction"), cible=cible, site=site, version=self.v_code, étape=self.etape)
                self.visibles[erreur] = ("erreur_de_test", cadre.calque)
                for rang, c in enumerate(e.get("cadres", [])[-controles.CADRES_TRACES:], 1):
                    f, x = controles.noeuds_du_point(self, c["fichier"], c["ligne"])
                    fait = self.journal.ecrire(cadre.calque, "cadre_d_erreur", erreur=erreur, rang=rang, fichier=c["fichier"], ligne=c["ligne"],
                                               fonction=c["fonction"], cible=f, site=x)
                    self.visibles[fait] = ("cadre_d_erreur", cadre.calque)
                for nom, valeur in e.get("locales", [])[:controles.LOCALES_TRACEES]:
                    fait = self.journal.ecrire(cadre.calque, "valeur_locale", erreur=erreur, nom=nom, valeur=valeur)
                    self.visibles[fait] = ("valeur_locale", cadre.calque)
                sortie.append(erreur)
        return sortie

    def fermer(self) -> None:
        """Jette la version du code et celle de la tâche : la base revient à son état d'avant la tâche."""
        self.m.drop_version(self.v_code)
        self.journal.fermer()


def lire_copie(texte: str) -> dict:
    """Le texte d'une copie (`<op> copier $k #n … </op>`, voir `Environnement.copier`) en dict : id, source, changements (mode « = »,
    « + » ou « - », rôle, nœud), attributs, texte. Une forme illisible lève `ValueError`.

    Exemple : `<op> copier $3 #12 +argument#1:$2 -mot_clé#2 niveau=1 </op>` → {"id": "$3", "source": 12, "changements": [("+",
    "argument#1", "$2"), ("-", "mot_clé#2", None)], "attributs": {"niveau": 1}, "texte": None}."""
    import json
    from code_python.convention import ROLE_PARTIE, jetons, lire_reference, texte_en_valeur
    corps = texte.strip().removeprefix("<op>").removesuffix("</op>")
    j = jetons(corps)
    if len(j) < 3 or j[0] != "copier":
        raise ValueError("copie : copier $k #n …")
    o = {"op": "copier", "id": j[1], "source": lire_reference(j[2]), "changements": [], "attributs": {}, "texte": None}
    if not (o["id"].startswith("$") and o["id"][1:].isdigit()):
        raise ValueError(f"nom neuf illisible : {o['id']}")
    for x in j[3:]:
        if x.startswith("texte⁼"):
            o["texte"] = json.loads(x[len("texte⁼"):])
        elif x.startswith("-") and ":" not in x and "=" not in x:
            o["changements"].append(("-", x[1:], None))
        elif x.startswith("+") and ROLE_PARTIE.match(x[1:]):
            r, n = ROLE_PARTIE.match(x[1:]).groups()
            o["changements"].append(("+", r, lire_reference(n)))
        elif ROLE_PARTIE.match(x):
            r, n = ROLE_PARTIE.match(x).groups()
            o["changements"].append(("=", r, lire_reference(n)))
        elif "=" in x:
            k, v = x.split("=", 1)
            o["attributs"][k] = texte_en_valeur(v)
        else:
            raise ValueError(f"argument illisible : {x}")
    return o


def appeles(env: "Environnement", f: int) -> tuple[list[int], int]:
    """Les fonctions que les appels de f désignent (voir `Environnement.action_appelés`) et le nombre d'appels sans cible."""
    return graphe_du_fichier(env.t, env.m, env.t.calque_fichier(f)).get(f, ([], 0))


def graphe_du_fichier(t, m, fichier: int) -> dict[int, tuple[list[int], int]]:
    """Pour chaque fonction ou classe d'un fichier : (les fonctions que ses appels désignent, dans l'ordre du premier appel ; le nombre
    de ses appels sans cible). Un appel est « de f » quand le premier calque fonction ou classe au-dessus de lui est f (une lambda, une
    compréhension de f en font partie) ; une classe appelée compte par son `__init__`. Lu dans la base (un appel neuf de la version n'y
    est pas), gardé sur le traducteur par fichier : la base ne change pas d'une tâche à l'autre (elle est rechargée telle quelle)."""
    cache = t.__dict__.setdefault("_graphe_d_appels", {})
    if fichier in cache:
        return cache[fichier]
    appelle = t.role("appelle")
    table: dict[int, tuple[list[int], int]] = {}
    appels = [a for a in t.noeuds_du_fichier.get(fichier, ()) if t.type_de(a) == "appel"]
    for a in sorted(appels, key=lambda a: ((m.span(a) or (0, 0, 0))[1], a)):
        proprietaire = next((c for c in m.calque_path(a)[1:] if t.type_de(c) in ("fonction", "classe") and not m.is_compound(c)), None)
        if proprietaire is None:
            continue
        cibles, sans_cible = table.get(proprietaire, ([], 0))
        vers = [c for c, k in m.links_in_family(a, t.stats, appelle) if k > 0]
        if not vers:
            sans_cible += 1
        for c in vers:
            if t.type_de(c) == "classe":
                init = m.resolve_name("__init__", c)
                c = init if init is not None and m.calque_parent(init) == c else None
            if c is not None and c != proprietaire and t.type_de(c) == "fonction" and c not in cibles:
                cibles.append(c)
        table[proprietaire] = (cibles, sans_cible)
    cache[fichier] = table
    return table


def portee_de(env: Environnement, occurrence: int) -> int:
    """La portée d'une occurrence pour le découpage d'un renommage : le calque juste sous le fichier qui la contient (une fonction, une
    classe de premier niveau), ou le fichier lui-même pour une occurrence au niveau du module."""
    chemin = env.m.calque_path(occurrence)
    for k, calque in enumerate(chemin):
        if env.t.type_de(calque) == "fichier" and not env.m.is_compound(calque):
            if k == 0:
                return calque
            dessous = chemin[k - 1]
            return dessous if dessous != occurrence else calque
    return chemin[-1]


# ═══════════════════════════════ K versions par tâche (PLAN-INTELLIGENCE §2.4 a, P4) ═══════════════════════════════

def fourche_possible(env: Environnement) -> bool:
    """La version d'un essai peut-elle partir de la tête de celle de la tâche (takalaya D158 `fork_version`) ? Sans cette lecture (le module
    gelé b25387d), un essai part d'une version vide : `essais` exige alors une tâche sans rien d'écrit."""
    return hasattr(env.m, "fork_version")


def copier_etape(e: Etape) -> Etape:
    """Une copie d'une étape (ses compteurs et ses ensembles à elle) pour la version fourchée d'un essai."""
    return Etape(e.ecritures, list(e.neufs), Counter(e.liens), dict(e.remplaces), set(e.fichiers), set(getattr(e, "renommes", ())),
                 set(getattr(e, "deplaces", ())))


def branche(env: Environnement, i: int) -> Environnement:
    """Un essai de `essais` : un environnement qui partage le monde, la tâche et le journal de `env`, avec SA version du code (posée sur le
    même calque, ids propres) et un cadre racine rangé dans le sous-calque `essai:i` du calque de la tâche ; son but est celui de la tâche
    (même contrôle). Les notes de la tâche y sont visibles ; ce que l'essai écrit (retours, notes, erreurs) reste dans `essai:i`."""
    b = object.__new__(Environnement)
    b.__dict__.update({k: v for k, v in env.__dict__.items() if k in (
        "monde", "t", "m", "tache", "grammaire", "journal", "s", "controleur", "lanceur_de_tests", "noms_de_role", "avec_traces")})
    if fourche_possible(env):
        # takalaya D158 : une version posée sur la tête de celle de la tâche, par copie (les étapes gelées partagées, l'ouvert copié,
        # sa plage d'ids propres) : l'essai voit ce que la tâche a déjà écrit dans le code ; les étapes et la table des `$k` suivent
        b.v_code = b.m.fork_version(env.v_code)
        b.executeur = ExecuteurTexte(b.t, b.v_code)
        for table in ("neufs", "types_neufs", "parents_neufs"):
            getattr(b.executeur.executeur, table).update(getattr(env.executeur.executeur, table))
        b.etape, b.ouvert, b.gelees = env.etape, copier_etape(env.ouvert), [copier_etape(e) for e in env.gelees]
    else:
        b.v_code = b.m.open_version(env.monde.attache, own_ids=True)
        b.executeur = ExecuteurTexte(b.t, b.v_code)
        b.etape, b.ouvert, b.gelees = 0, Etape(), []
    b.vus = list(env.vus)
    b.pas_total, b.modifications, b.fini, b.verdict = 0, 0, False, None
    b._courts, b._touchees, b._appelants = {}, None, {}
    b.couts_tests, b.sous_taches_ouvertes = [], 0
    b.visibles = dict(env.visibles)
    b.notes = list(env.notes)
    b.morts = set(env.morts)
    b.erreurs_du_cadre, b.traces_du_pas = {}, []
    b.calques_parents = {c.calque for c in env.pile}
    but = dict(env.tache["but"])
    calque = env.journal.sous_calque(env.cadre.calque, f"essai:{i}")
    racine = Cadre(calque, 0, but["sorte"], dict(but), but.get("cible"), 0, f"essai:{i}", site=but.get("cible"), repere=len(b.gelees))
    racine.but = b.ecrire_but(calque, but)
    b.pile = [racine]
    b.courant = but.get("cible")
    return b


def essais(env: Environnement, joueurs: list, arreter_au_premier: bool = True) -> dict:
    """K versions pour une tâche (PLAN-INTELLIGENCE §2.4 a) : pour chaque joueur (une fonction `joueur(essai)` qui joue une trajectoire
    dans l'environnement qu'on lui donne — un pilote échantillonné, un solveur bruité), un essai `branche(env, i)` ; ses vérifications de
    racine (contrôle du but, compilation, pytest : `controles.verifier`) sont lancées après la trajectoire et écrites en faits dans
    `essai:i` ; un fait `résultat` (« essai:i : fait | échec ») est écrit dans le calque de la tâche. Le premier essai qui passe est
    GARDÉ : sa version du code devient celle de `env` (l'essai en cours y est gelé, `commit_version`) ; les autres sont JETÉS
    (`drop_version`). `arreter_au_premier` : les joueurs suivants ne sont pas joués. Déterministe : les versions s'ouvrent et se jettent
    dans l'ordre des joueurs.

    `env` doit être à la racine. Avec takalaya D158 (`fork_version`, `fourche_possible`), chaque essai part de la TÊTE de la version de
    `env` : ce que la tâche a déjà écrit dans le code (un essai gardé, l'essai en cours) est vu par chaque essai, et le premier essai gardé
    remplace la version de `env` étapes comprises ; sans D158, `env` doit n'avoir rien écrit dans sa version (les versions sont des piles qui
    ne se voient pas). Rend {"retenu": i ou rien, "essais": [{"i", "verdict", "détail", "pas", "µs": {"ouvrir", "jouer", "tester", "jeter"
    ou "garder"}}]}.

    Exemple : `essais(env, [joueur_faux, joueur_juste, joueur_faux])` → {"retenu": 1, …} ; le troisième n'est pas joué ; `env.v_code` est
    la version de l'essai 1, `env.agir("rendre fait")` rend la tâche."""
    from reflexion import controles
    if len(env.pile) != 1 or env.fini or (not fourche_possible(env) and (env.ouvert.ecritures or env.gelees)):
        raise ValueError("essais : la tâche doit être à sa racine" + ("" if fourche_possible(env) else ", sans rien d'écrit dans sa version du code"))
    sortie, retenu = [], None
    for i, joueur in enumerate(joueurs):
        if retenu is not None and arreter_au_premier:
            break
        t0 = time.perf_counter()
        b = branche(env, i)
        t1 = time.perf_counter()
        joueur(b)
        t2 = time.perf_counter()
        b.traces_du_pas = []
        verifs = controles.verifier(b, b.pile[0], racine=True)
        ok = all(v["ok"] for v in verifs)
        detail = " ; ".join(f"{v['sorte']} : {'ok' if v['ok'] else 'échec'}" + (f" — {v['détail']}" if v["détail"] else "") for v in verifs)
        for v in verifs:
            env.journal.ecrire(b.pile[0].calque, "vérification", sorte=v["sorte"], verdict="ok" if v["ok"] else "échec",
                               détail=F.couper(v["détail"], 200), étape=b.etape, version=b.v_code, empreinte=v.get("empreinte"))
        b.ecrire_les_traces(b.pile[0])
        env.journal.ecrire(env.cadre.calque, "résultat", sous_tâche=f"essai:{i}", verdict="fait" if ok else "échec",
                           détail=F.couper(detail, 200), site=env.cadre.site)
        t3 = time.perf_counter()
        couts = {"ouvrir": round((t1 - t0) * 1e6), "jouer": round((t2 - t1) * 1e6), "tester": round((t3 - t2) * 1e6)}
        if ok and retenu is None:
            retenu = i
            if b.ouvert.ecritures:
                b._garder()
            env.m.drop_version(env.v_code)                  # la version de `env` (vide, ou la souche de la fourche) est remplacée par celle de l'essai
            for cle in ("v_code", "executeur", "etape", "ouvert", "gelees", "modifications", "_courts", "_touchees"):
                setattr(env, cle, getattr(b, cle))
            env.modifications += 1
            env.visibles.update(b.visibles)
            env.notes = b.notes
            env.vus = b.vus
            env.morts |= b.morts
            couts["garder"] = round((time.perf_counter() - t3) * 1e6)
        else:
            env.m.drop_version(b.v_code)
            env.visibles.update(b.visibles)
            couts["jeter"] = round((time.perf_counter() - t3) * 1e6)
        sortie.append({"i": i, "verdict": "fait" if ok else "échec", "détail": detail, "pas": b.pas_total, "µs": couts})
    return {"retenu": retenu, "essais": sortie}
