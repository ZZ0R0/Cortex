"""La génération typée du pilote sur le code (PLAN-INTELLIGENCE §2.3, P1) : une valeur neuve n'est plus écrite lettre à lettre, elle
est POINTÉE parmi ce que la portée, le fichier, la bibliothèque et le message offrent ; un littéral se fait en ÉDITANT un littéral
existant ; la prose (commentaires) passe par une tête à part ; le texte libre ne reste qu'en dernier recours.

À quoi ça sert : le pilote crée déjà ses nœuds par la grammaire (`code_etat.Constructeur` : le type parmi ceux que la règle `contient`
du calque accepte, chaque partie parmi les nœuds visibles que la règle `vers` du rôle admet). Ce qui restait libre, c'était la VALEUR
d'un attribut texte (`nom=getLogger`, `texte='0.1.1'`, `module=logging`) : la tête texte (`code_texte.py`) l'assemblait par jetons et
se trompait quatre fois sur cinq (morceau juste 19 % à 0,45 M). Ici, à la décision « valeur », la liste des candidats s'allonge de ce
qui est typé et pointable, chaque candidat portant son ORIGINE :

- `origine:portée` — les symboles visibles depuis le calque où le nœud se crée (ce que `resolve_name` trouverait : les variables, les
  paramètres, les fonctions et classes de chaque calque du chemin jusqu'au fichier, les imports du fichier, les natifs du langage) ;
- `origine:neuf` — les noms que la tâche a déjà créés (le `logging` importé deux pas plus tôt) ;
- `origine:fichier` — les valeurs que les nœuds DU MÊME TYPE du fichier d'avant portent pour cette clé (les noms d'attribut déjà écrits
  dans le fichier pour un `attribut`, les mots-clés d'appel pour un `argument_nommé`, les littéraux de la même `sorte` pour un `littéral`) :
  la copie d'une feuille de même forme ;
- `origine:bibliothèque` — pour l'attribut d'un module de la bibliothèque standard (`logging.getLogger` : `dir(logging)`), et pour un
  `module` ou un `nom_importé`, les modules connus (`code_python/modules_connus.json`) que le message ou le fichier nomment ;
- `clé:message` — les mots du message (déjà des valeurs du but, `code_demande.py`) ; pour un littéral, le mot entre guillemets.

Chaque candidat est filtré par le masque de la clé (`code_texte.fin_permise` : un identifiant pour `nom`, un texte conforme à la
`sorte` pour un littéral). Puis viennent ⟨éditer⟩ (un littéral de même sorte du fichier, coupé après k jetons, la fin écrite par
morceaux : `'0.2.0.dev0'` → `'0.2.0.dev` + `1'`) et ⟨texte⟩ (la tête texte d'avant) ; le `texte` d'un commentaire n'a que ⟨prose⟩ (la
même tête texte, sous un autre contexte : `mot:prose`).

Cas concret : `logger = logging.getLogger(__name__)` après `import logging` = `nom=logging` pointé (origine:neuf), `nom=getLogger`
pointé (origine:bibliothèque, `dir(logging)`), `nom=__name__` pointé (origine:portée, un natif), `nom=logger` écrit par ⟨texte⟩ (le seul
texte libre). Les décisions de type et de rôle ne changent pas.

Exemple : `c = ConstructeurTypee(env, etat, alphabet, tok)` ; `c.commencer("op:créer")` ; … ; `c.valeurs("nom")` → les candidats, chacun
avec `symbole="origine:…"` et `ligne_hors` (sa ligne pour le réseau : l'origine, le type du symbole, les jetons du nom).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from pilote.code_etat import CANDIDATS_MAX, G_VALEUR, Candidat, Decision, caches_du_pilote
from pilote.code_texte import CLES_IDENTIFIANT, CLES_TEXTE_LIBRE, ConstructeurTexte, fin_permise, prefixe_permis, sorte_du_litteral, type_en_cours

RACINE_POC = Path(__file__).resolve().parent.parent
ORIGINES = ("portée", "neuf", "fichier", "bibliothèque", "message")
SYMBOLES_DE_PORTEE = ("variable", "paramètre", "fonction", "classe", "nom_importé")
TYPES_DE_PROSE = ("commentaire", "commentaire_de_fin")
PORTEE_MAX = 160              # candidats de la portée au plus (un gros fichier a des centaines de symboles : les plus proches d'abord)
FICHIER_MAX = 96              # valeurs du fichier d'avant au plus, par type et clé
BIBLIOTHEQUE_MAX = 160
RESERVE_TYPEE = 96            # places gardées aux candidats typés quand les constantes du vocabulaire rempliraient la liste
NATIFS_COURANTS = frozenset(("__name__", "__file__", "__doc__", "None", "True", "False", "len", "str", "int", "float", "bool", "list",
                             "dict", "set", "tuple", "range", "print", "isinstance", "open", "super", "Exception", "ValueError",
                             "TypeError", "KeyError", "enumerate", "zip", "sorted", "min", "max", "sum", "any", "all", "getattr",
                             "setattr", "hasattr", "repr", "format", "object", "type", "id", "hash", "iter", "next", "map", "filter"))
COUPE_MIN_JETONS = 1          # une édition garde au moins un jeton du littéral source…
COUPE_MIN_CARACTERES = 3      # … et au moins 3 caractères (le guillemet et deux lettres)
_MODULES: dict | None = None


# ═══════════════════════════════ la bibliothèque ═══════════════════════════════

def modules_connus() -> dict[str, frozenset]:
    """« bibliothèque standard » et « installés » de `code_python/modules_connus.json` (noms de premier niveau)."""
    global _MODULES
    if _MODULES is None:
        d = json.loads((RACINE_POC / "code_python" / "modules_connus.json").read_text(encoding="utf-8"))
        _MODULES = {k: frozenset(d[k]) for k in ("bibliothèque standard", "installés") if isinstance(d.get(k), list)}
    return _MODULES


def attributs_de_module(chemin: str) -> frozenset | None:
    """`dir()` d'un module de la bibliothèque standard (par `mesures.couverture_code.attributs_natifs`, qui importe le module dans ce
    processus) ; rien pour un paquet tiers ou un chemin qui ne se résout pas."""
    try:
        from mesures.couverture_code import attributs_natifs
        return attributs_natifs(chemin)
    except Exception:  # noqa: BLE001 — un module qui ne s'importe pas ici
        return None


_APPELABLES: dict[str, frozenset] = {}


def appelables_du_module(chemin: str) -> frozenset:
    """Les attributs d'un module de la bibliothèque standard qui sont des fonctions, des classes ou des sous-modules (ce qu'un code
    appelle ou traverse : `os.path`, `logging.getLogger`) ; vide si le module ne se résout pas."""
    if chemin not in _APPELABLES:
        noms: set[str] = set()
        try:
            from mesures.couverture_code import objet_natif
            o = objet_natif(chemin)
            if o is not None:
                import types
                for a in dir(o):
                    try:
                        x = getattr(o, a)
                    except Exception:  # noqa: BLE001
                        continue
                    if callable(x) or isinstance(x, types.ModuleType):
                        noms.add(a)
        except Exception:  # noqa: BLE001
            pass
        _APPELABLES[chemin] = frozenset(noms)
    return _APPELABLES[chemin]


_CORPUS: list = []


def corpus():
    """Les bases de connaissance de code de P2 (`connaissance.recherche.Corpus` : stdlib, tiers, Cortex, CommitPackFT, en mmap), ouvertes
    une fois par processus ; rien si elles manquent."""
    if not _CORPUS:
        try:
            from connaissance.recherche import Corpus
            c = Corpus()
            _CORPUS.append(c if c.bases else None)
        except Exception:  # noqa: BLE001 — bases absentes, module takalaya sans Archive
            _CORPUS.append(None)
    return _CORPUS[0]


_MEMBRES: dict[str, list[tuple[str, str]]] = {}


def membres_du_module(pointe: str) -> list[tuple[str, str]]:
    """(nom, type) des définitions d'un module de la base de connaissance (`Corpus.module(pointe)`) : ses fonctions, classes, variables
    et noms importés de niveau module ; les modules qu'il importe en entier (`from .fields import *`) comptent par leurs fonctions et
    classes. Exemple : `membres_du_module("django.db.models")` contient (« CharField », « classe ») ; vide pour un module inconnu."""
    if pointe in _MEMBRES:
        return _MEMBRES[pointe]
    sortie: list[tuple[str, str]] = []
    c = corpus()
    if c is not None:
        try:
            gid = c.module(pointe)
            if gid is not None:
                b, n = c.bases[gid >> 40], gid & ((1 << 40) - 1)
                if b.type_de(n) == "dossier":
                    init = b.a.resolve_name("__init__.py", n)
                    n = init if init is not None else n
                vus = set()

                def membres(n: int, etoiles: bool) -> None:
                    for m in b.a.calque_members(n, None):
                        if b.est_calque(m):
                            t = b.type_de(m)
                            if t in ("fonction", "classe"):
                                nom = b.a.name(m)
                                if nom and nom not in vus:
                                    vus.add(nom)
                                    sortie.append((nom, t))
                        else:
                            t = b.type_de(m)
                            nom = b.attribut(m, "nom") if t in ("variable", "nom_importé") else None
                            if t == "nom_importé" and nom == "*" and etoiles:
                                for cible in b.sortants(m, "importe"):
                                    if b.est_calque(cible):
                                        membres(cible, False)
                            elif nom and nom not in vus and not nom.startswith("__"):
                                vus.add(nom)
                                sortie.append((nom, t))
                membres(n, True)
        except Exception:  # noqa: BLE001
            pass
    _MEMBRES[pointe] = sortie
    return sortie


# ═══════════════════════════════ les origines ═══════════════════════════════

class Origines:
    """Les valeurs typées qu'une tâche offre, lues dans l'environnement et gardées sur lui (`caches_du_pilote`) : la portée d'un calque
    (par (calque, génération) : les nœuds neufs changent aux retours arrière), les valeurs du fichier par type et clé (la base ne change
    pas), les attributs d'un module."""

    def __init__(self, env):
        self.env = env
        caches = caches_du_pilote(env)
        self.c = caches.setdefault("typée", {"portée": {}, "fichier": {}, "chemins": {}})

    # ── la portée ──
    def portee(self, calque: int, generation) -> list[tuple[str, int, str]]:
        """(nom, nœud, type) des symboles visibles depuis `calque` : ceux de chaque calque du chemin (le plus proche d'abord), puis les
        natifs. Un nom masqué par un plus proche n'apparaît qu'une fois."""
        cle = (calque, generation)
        if cle in self.c["portée"]:
            return self.c["portée"][cle]
        env, m, t = self.env, self.env.m, self.env.t
        sortie: list[tuple[str, int, str]] = []
        vus: set[str] = set()
        chemin = []
        try:
            chemin = [c for c in (m.version_calque_path(env.v_code, calque) if env.est_neuf(calque) and hasattr(m, "version_calque_path")
                                  else m.calque_path(calque)) if c is not None]
        except Exception:  # noqa: BLE001
            chemin = [calque]
        if env.est_neuf(calque) and calque not in chemin:
            # un calque neuf (une fonction que le commit crée) : son chemin passe par son parent de la base
            chemin = [calque] + [c for c in m.calque_path(env.calque_de(calque) or env.pile[0].cible or 0)]
        for c in chemin:
            type_c = env.type_de(c)
            if type_c not in ("fonction", "classe", "fichier", "lambda", "compréhension") and c != calque:
                continue
            for ty in SYMBOLES_DE_PORTEE:
                if ty not in t.types:
                    continue
                try:
                    membres = m.version_calque_members(env.v_code, c, t.types[ty])
                except Exception:  # noqa: BLE001
                    continue
                for n in sorted(membres):
                    nom = env.nom_de(n)
                    if nom and nom not in vus:
                        vus.add(nom)
                        sortie.append((nom, n, ty))
            if type_c == "fichier":
                break
        if t.natifs is not None and "natif" in t.types:
            # les natifs (159 dans `builtins`) : ceux que le fichier emploie déjà et les plus courants, pas la liste entière
            fichier = env.fichier_de(calque) if not env.est_neuf(calque) else env.fichier_de(env.calque_de(calque) or calque)
            employes = set(self.fichier(fichier, "nom", "nom", None)) | set(self.fichier(fichier, "natif", "nom", None))
            try:
                for n in sorted(m.version_calque_members(env.v_code, t.natifs, t.types["natif"])):
                    nom = env.nom_de(n)
                    if nom and nom not in vus and (nom in employes or nom in NATIFS_COURANTS):
                        vus.add(nom)
                        sortie.append((nom, n, "natif"))
            except Exception:  # noqa: BLE001
                pass
        self.c["portée"][cle] = sortie
        return sortie

    # ── les nœuds neufs ──
    def neufs(self) -> list[tuple[str, int, str]]:
        """(nom, nœud, type) des nœuds que la tâche a créés et qui portent un nom."""
        env = self.env
        sortie, vus = [], set()
        for nom_neuf, n in sorted(env.neufs.items(), key=lambda x: int(x[0][1:])):
            if not env.est_neuf(n):
                continue
            nom = env.nom_de(n)
            if nom and nom not in vus:
                vus.add(nom)
                sortie.append((nom, n, env.type_de(n) or ""))
        return sortie

    # ── le fichier d'avant ──
    def fichier(self, fichier: int | None, type_: str, cle: str, sorte: str | None) -> list[str]:
        """Les valeurs de la clé portées par les nœuds de ce type dans le fichier d'avant (pour un littéral, ceux de la même sorte), par
        fréquence décroissante puis par ordre du texte ; au plus `FICHIER_MAX`."""
        if fichier is None:
            return []
        k = (fichier, type_, cle, sorte)
        if k in self.c["fichier"]:
            return self.c["fichier"][k]
        t, m = self.env.t, self.env.m
        comptes: dict[str, list] = {}
        for n in t.noeuds_du_fichier.get(fichier, ()):
            if t.type_de(n) != type_:
                continue
            if sorte is not None and t.attribut(n, "sorte") != sorte:
                continue
            v = t.attribut(n, cle)
            if v is None:
                continue
            e = m.span(n)
            x = comptes.setdefault(v, [0, e[1] if e else 10 ** 9])
            x[0] += 1
        ordre = sorted(comptes, key=lambda v: (-comptes[v][0], comptes[v][1]))[:FICHIER_MAX]
        self.c["fichier"][k] = ordre
        return ordre

    def modules_du_fichier(self, fichier: int | None) -> list[str]:
        """Les modules importés par le fichier d'avant (`import`, `import_depuis` : leur attribut `module` ; `nom_importé` d'un `import`)."""
        if fichier is None:
            return []
        k = (fichier, "*modules*")
        if k in self.c["fichier"]:
            return self.c["fichier"][k]
        t = self.env.t
        sortie: list[str] = []
        for n in sorted(t.noeuds_du_fichier.get(fichier, ())):
            ty = t.type_de(n)
            if ty in ("import", "import_depuis"):
                v = t.attribut(n, "module")
                if v and v not in sortie:
                    sortie.append(v)
        self.c["fichier"][k] = sortie
        return sortie

    def chemin_du_fichier(self, fichier: int | None) -> str:
        if fichier is None:
            return ""
        if fichier not in self.c["chemins"]:
            try:
                self.c["chemins"][fichier] = self.env.monde.chemin_du_fichier(fichier) or ""
            except Exception:  # noqa: BLE001
                self.c["chemins"][fichier] = ""
        return self.c["chemins"][fichier]

    # ── la bibliothèque ──
    def module_d_un_objet(self, objet: int | None, calque: int) -> str | None:
        """Le chemin de module (« logging », « os.path ») que désigne un nœud `nom` objet d'un attribut : son nom résolu depuis le calque
        en un `nom_importé`, lui-même d'un `import` (le nom) ou d'un `import_depuis` (module.nom) ; rien sinon."""
        env = self.env
        if objet is None:
            return None
        if env.type_de(objet) == "attribut":                # `os.path.join` : l'objet est lui-même un attribut d'un module
            dessous = next((x for r, x in env.parties(objet) if r == "objet"), None)
            module = self.module_d_un_objet(dessous, calque)
            nom = env.nom_de(objet)
            return f"{module}.{nom}" if module and nom else None
        if env.type_de(objet) != "nom":
            return None
        nom = env.nom_de(objet)
        if not nom:
            return None
        try:
            symbole = env.m.version_resolve_name(env.v_code, nom, calque) if hasattr(env.m, "version_resolve_name") else env.m.resolve_name(nom, calque)
        except Exception:  # noqa: BLE001
            symbole = None
        if symbole is None:
            return nom if nom in modules_connus().get("bibliothèque standard", ()) else None
        if env.type_de(symbole) != "nom_importé":
            return None
        importe = env.nom_de(symbole) or nom
        if env.est_neuf(symbole):
            parent = env.calque_de(symbole)
            # un nom importé neuf : son parent (l'import) est une partie d'un nœud neuf ; on cherche l'import neuf qui le porte
            for _, n in env.neufs.items():
                if env.est_neuf(n) and env.type_de(n) in ("import", "import_depuis") and any(x == symbole for _, x in env.parties(n)):
                    module = next((v for r, v in env.attributs(n) if r == "module"), None)
                    return f"{module}.{importe}" if env.type_de(n) == "import_depuis" and module else importe
            return importe
        p = env.parent(symbole)
        if p is not None and env.type_de(p[0]) == "import_depuis":
            module = env.t.attribut(p[0], "module")
            return f"{module}.{importe}" if module else importe
        return importe


# ═══════════════════════════════ le constructeur typé ═══════════════════════════════

def _quotes(texte: str) -> tuple[str, ...]:
    return (f"'{texte}'", f'"{texte}"') if "'" not in texte and '"' not in texte else ()


class ConstructeurTypee(ConstructeurTexte):
    """Le constructeur à tête texte (`code_texte.ConstructeurTexte`) dont les valeurs à texte libre sont d'abord TYPÉES et pointées
    (voir l'en-tête), puis éditées, puis écrites. `alphabet` et `tok` peuvent manquer (les tâches fabriquées : aucune valeur libre) : alors
    ni ⟨texte⟩ ni ⟨éditer⟩ ne sont proposés, seules les origines s'ajoutent."""

    def __init__(self, env, etat, alphabet: dict[int, str] | None = None, tok=None):
        super().__init__(env, etat, alphabet or {}, tok)
        self.avec_texte = alphabet is not None and tok is not None
        self.origines = Origines(env)
        self._typees: dict[tuple, list[Candidat]] = {}
        self._sources: dict[tuple, list[Candidat]] = {}

    # ── le contexte de la valeur en cours ──
    def _calque_en_cours(self) -> int | None:
        s = self.sorte
        if s in ("op:créer", "op:créer_calque") and self.choix:
            return self.choix[0].cle[1]
        if s in ("op:copier", "op:renommer") and self.choix:
            return self.env.calque_de(self.choix[0].cle[1])
        return self.env.cadre.cible if self.env.cadre.cible is not None else None

    def _fichier_en_cours(self) -> int | None:
        c = self._calque_en_cours()
        try:
            return self.env.fichier_de(c) if c is not None else None
        except Exception:  # noqa: BLE001
            return None

    def _partie_en_cours(self, role: str) -> int | None:
        for r, c in self.etat_machine.get("parties", []):
            if r.partition("#")[0] == role and c.cle[0] == "noeud":
                return c.cle[1]
        for mode, r, _, c in self.etat_machine.get("changements", []):
            if r == role and c is not None and c.cle[0] == "noeud":
                return c.cle[1]
        if self.sorte == "op:copier" and self.choix:
            return next((x for r, x in self.parties_de(self.choix[0].cle[1]) if r == role), None)
        return None

    def _ligne_valeur(self, origine: str, type_: str | None, texte: str, litteral: bool = False) -> list[int]:
        return self.etat.ligne(G_VALEUR, [f"origine:{origine}", f"type:{type_}" if type_ else None], [], 0, texte,
                               texte if litteral else None)

    # ── les candidats typés ──
    def candidats_types(self, cle: str, type_: str | None, sorte: str | None) -> list[Candidat]:
        """Les candidats typés de la clé pour le type en cours (voir l'en-tête), filtrés par le masque de la clé ; une fois par
        (clé, type, sorte, calque) dans le pas."""
        calque = self._calque_en_cours()
        k = (cle, type_, sorte, calque, len(self.etat_machine.get("parties", [])), len(self.etat_machine.get("changements", [])))
        if k in self._typees:
            return self._typees[k]
        env = self.env
        fichier = self._fichier_en_cours()
        sortie: list[Candidat] = []
        vus: set[str] = set()

        def ajouter(origine: str, texte: str, type_symbole: str | None = None, noeud: int | None = None, litteral: bool = False) -> None:
            if texte in vus or not fin_permise(cle, type_, sorte, texte):
                return
            vus.add(texte)
            element = self.etat.index_du_noeud.get(noeud, -1) if noeud is not None else -1
            sortie.append(Candidat(("valeur", texte), element=element, symbole=f"origine:{origine}", texte=texte,
                                   ligne_hors=self._ligne_valeur(origine, type_symbole, texte, litteral) if element < 0 else None))

        if cle == "texte" and type_ == "littéral" and sorte is not None:
            if sorte not in ("str", "bytes", "int", "float"):
                return self._typees.setdefault(k, [])
            for v in self.origines.fichier(fichier, "littéral", "texte", sorte):
                ajouter("fichier", v, "littéral", litteral=True)
            for _, mot, _ in self.etat.valeurs:
                if not mot or " " in mot:
                    continue
                if sorte == "str":
                    for q in _quotes(mot):
                        ajouter("message", q, "littéral", litteral=True)
                elif sorte in ("int", "float"):
                    ajouter("message", mot, "littéral", litteral=True)
            self._typees[k] = sortie[:CANDIDATS_MAX]
            return self._typees[k]
        if cle == "texte":                                # un commentaire, un texte de calque : rien de typé (la prose)
            return self._typees.setdefault(k, [])
        if cle == "module" or (cle == "nom" and type_ == "nom_importé"):
            connus = modules_connus()
            for v in self.origines.modules_du_fichier(fichier):
                ajouter("fichier", v, type_)
            mots = {m.lower(): m for _, m, _ in self.etat.valeurs if m}
            for ensemble in connus.values():
                for nom in sorted(ensemble):
                    if nom.lower() in mots or nom in mots:
                        ajouter("bibliothèque", nom, "module")
            if cle == "nom":
                for v in self.origines.fichier(fichier, "nom_importé", "nom", None):
                    ajouter("fichier", v, "nom_importé")
            self._typees[k] = sortie[:CANDIDATS_MAX]
            return self._typees[k]
        if cle in CLES_IDENTIFIANT and calque is not None:
            generation = getattr(self.etat, "_generation", 0)
            # la bibliothèque : l'attribut d'un module importé (l'objet est choisi avant le nom : les parties précèdent les attributs)
            if type_ == "attribut":
                objet = self._partie_en_cours("objet")
                module = self.origines.module_d_un_objet(objet, calque)
                if module is not None:
                    attrs = attributs_de_module(module)
                    if attrs:
                        du_fichier = set(self.origines.fichier(fichier, "attribut", "nom", None))
                        mots = {m for _, m, _ in self.etat.valeurs if m}
                        appelables = appelables_du_module(module)
                        # les plus probables d'abord quand `dir()` dépasse la borne (`os` : 300 noms) : ceux que le fichier ou le message
                        # emploient, puis les fonctions, classes et sous-modules, puis le reste ; les noms privés et les constantes après
                        ordre = sorted(attrs, key=lambda a: (a.startswith("_"), a not in du_fichier, a not in mots, a not in appelables,
                                                             a.isupper(), a))
                        for a in ordre[:BIBLIOTHEQUE_MAX]:
                            ajouter("bibliothèque", a, "attribut")
                if module is not None and "corpus" in self.etat.traits:
                    # la base de connaissance de code (P2) : les membres du module, tiers ou du dépôt compris (`models.CharField`)
                    du_fichier = set(self.origines.fichier(fichier, "attribut", "nom", None))
                    mots = {m for _, m, _ in self.etat.valeurs if m}
                    membres = sorted(membres_du_module(module), key=lambda x: (x[0].startswith("_"), x[0] not in du_fichier, x[0] not in mots,
                                                                               x[1] not in ("fonction", "classe"), x[0]))
                    for nom, ty in membres[:BIBLIOTHEQUE_MAX]:
                        ajouter("corpus", nom, ty)
            # les nœuds neufs (ce que le commit a déjà nommé), puis la portée (le plus proche d'abord)
            if type_ in ("nom", "attribut", "argument_nommé", None) or self.sorte in ("op:renommer", "op:copier"):
                for nom, n, ty in self.origines.neufs():
                    ajouter("neuf", nom, ty, n)
                if type_ != "attribut":
                    for nom, n, ty in self.origines.portee(calque, generation)[:PORTEE_MAX]:
                        ajouter("portée", nom, ty, n)
            # le fichier : les valeurs de même type et même clé
            if type_ is not None:
                for v in self.origines.fichier(fichier, type_, "nom", None):
                    ajouter("fichier", v, type_)
            elif self.sorte == "op:renommer":
                for v in self.origines.fichier(fichier, "nom", "nom", None):
                    ajouter("fichier", v, "nom")
        self._typees[k] = sortie[:CANDIDATS_MAX]
        return self._typees[k]

    # ── les valeurs ──
    def valeurs(self, cle: str) -> list[Candidat]:
        """Les valeurs d'une clé : celles du but (les mots du message), les constantes, les noms et attributs visibles qui conviennent à la
        clé, les candidats typés, puis ⟨éditer⟩ et ⟨texte⟩ (ou ⟨prose⟩) ; dans une action d'écriture seulement (ailleurs, la liste
        d'avant)."""
        if cle not in CLES_TEXTE_LIBRE or not self.sorte.startswith("op:"):
            return super().valeurs(cle)
        type_, sorte = type_en_cours(self), sorte_du_litteral(self)
        if self.sorte == "op:renommer":
            type_ = "nom"
        # l'ordre fixe ce qui survit à la borne (`CANDIDATS_MAX`) : les valeurs du but, les noms visibles, les constantes du vocabulaire,
        # les candidats typés ; quand tout ne tient pas, les typés gardent au moins `RESERVE_TYPEE` places et les constantes le reste (242
        # `val:nom=…` dans le vocabulaire des commits : avant elles coupaient les noms visibles ; mises après les typés, elles perdaient
        # `kwargs` et `args`, les noms des enveloppes des tâches fabriquées : 165 pas exclus)
        sortie = [Candidat(("valeur", texte), element=k, texte=texte) for _, texte, k in self.etat.valeurs
                  if fin_permise(cle, type_, sorte, texte)]
        attendus = {"attr:nom", "mot:nom"} if cle in CLES_IDENTIFIANT else {"attr:" + cle}
        for c in self._valeurs_des_visibles():
            if c.symbole in attendus and c.texte is not None and fin_permise(cle, type_, sorte, c.texte):
                sortie.append(c)
        vus = {c.texte for c in sortie}
        constantes, types = [], []
        for texte in self.v.constantes.get(cle, []):
            if texte not in vus and fin_permise(cle, type_, sorte, texte):
                vus.add(texte)
                constantes.append(Candidat(("valeur", texte), symbole=f"val:{cle}={texte}", texte=texte))
        for c in self.candidats_types(cle, type_, sorte):
            if c.texte not in vus:
                vus.add(c.texte)
                types.append(c)
        place = CANDIDATS_MAX - 2 - len(sortie)
        if len(constantes) + len(types) > place:
            n_types = min(len(types), max(RESERVE_TYPEE, place - len(constantes)))
            constantes, types = constantes[:max(0, place - n_types)], types[:n_types]
        sortie = (sortie + constantes + types)[:CANDIDATS_MAX - 2]
        if not self.avec_texte:
            return sortie
        prose = type_ in TYPES_DE_PROSE and cle == "texte"
        if cle == "texte" and type_ == "littéral" and sorte is None:
            return sortie                                  # la sorte d'abord : le masque du texte en dépend
        if cle == "texte" and type_ == "littéral" and sorte in ("str", "bytes", "int", "float") and self.sources_d_edition(type_, sorte):
            sortie.append(Candidat(("éditer",), symbole="mot:éditer"))
        sortie.append(Candidat(("texte_libre",), symbole="mot:prose" if prose else "mot:texte"))
        return sortie

    def valeurs_d_un_mot(self, cle: str) -> list[Candidat]:
        if not self.sorte.startswith("op:"):
            return super().valeurs_d_un_mot(cle)
        return [c for c in self.valeurs(cle) if c.texte is None or not re.search(r"\s", c.texte)]

    def _valeurs_d_attribut(self, type_: str, cle: str) -> list[Candidat]:
        return ConstructeurTexte._valeurs_d_attribut(self, type_, cle)

    # ── l'édition d'un littéral ──
    def sources_d_edition(self, type_: str | None, sorte: str | None) -> list[Candidat]:
        """Les littéraux de la même sorte qu'une édition peut partir : ceux du fichier d'avant (origine fichier) et ceux visibles."""
        k = (type_, sorte, self._calque_en_cours())
        if k in self._sources:
            return self._sources[k]
        sortie, vus = [], set()
        fichier = self._fichier_en_cours()
        for c in self._valeurs_des_visibles():
            if c.symbole == "attr:texte" and c.texte and c.texte not in vus and fin_permise("texte", "littéral", sorte, c.texte):
                vus.add(c.texte)
                sortie.append(Candidat(("source_texte", c.texte), element=c.element, symbole="attr:texte", texte=c.texte))
        for v in self.origines.fichier(fichier, "littéral", "texte", sorte):
            if v not in vus and len(v) >= COUPE_MIN_CARACTERES + 1:
                vus.add(v)
                sortie.append(Candidat(("source_texte", v), symbole="origine:fichier", texte=v,
                                       ligne_hors=self._ligne_valeur("fichier", "littéral", v, True)))
        self._sources[k] = sortie[:CANDIDATS_MAX - 1]
        return self._sources[k]

    def coupes(self, source: str) -> list[tuple[int, str]]:
        """Les coupes possibles d'un littéral source : (k, le préfixe gardé) pour k jetons gardés, du premier jusqu'à l'avant-dernier,
        un préfixe d'au moins `COUPE_MIN_CARACTERES` caractères."""
        if self.tok is None:
            return []
        e = self.tok.encode(source)
        sortie = []
        for k in range(COUPE_MIN_JETONS, len(e.ids)):
            prefixe = source[:e.offsets[k - 1][1]]
            if len(prefixe) >= COUPE_MIN_CARACTERES and (not sortie or sortie[-1][1] != prefixe):
                sortie.append((k, prefixe))
        return sortie

    def _decision_edition(self) -> Decision:
        e = self.etat_machine["édition"]
        if e["phase"] == "source":
            return Decision("source", self.sources_d_edition(e["type"], e["sorte"]), "mot:éditer")
        cands = [Candidat(("rang", k), symbole="mot:coupe", rang=min(k, 63), texte=prefixe,
                          ligne_hors=self._ligne_valeur("fichier", "littéral", prefixe, True)) for k, prefixe in self.coupes(e["source"])]
        return Decision("rang", cands, "mot:coupe")

    def _calculer_decision(self) -> Decision | None:
        if self.etat_machine.get("édition") is not None:
            return self._decision_edition()
        return super()._calculer_decision()

    def choisir(self, i: int) -> None:
        d = self.decision()
        c = d.candidats[i]
        m = self.etat_machine
        if m.get("édition") is not None:
            e = m["édition"]
            self.choix.append(c)
            self._decision_a_jour = False
            if e["phase"] == "source":
                e["source"], e["phase"] = c.texte, "coupe"
                if not self.coupes(e["source"]):      # une source d'un seul jeton : rien à garder, le texte repart de zéro
                    m["édition"] = None
                    m["texte_en_cours"] = {"cle": e["cle"], "type": e["type"], "sorte": e["sorte"], "morceaux": [], "décision": e["décision"]}
                return
            m["édition"] = None
            m["texte_en_cours"] = {"cle": e["cle"], "type": e["type"], "sorte": e["sorte"], "morceaux": [c.texte], "décision": e["décision"]}
            return
        if c.cle == ("éditer",):
            cle = (d.contexte or "").split(":", 1)[-1]
            m["édition"] = {"phase": "source", "cle": cle, "type": type_en_cours(self), "sorte": sorte_du_litteral(self), "décision": d}
            self.choix.append(c)
            self._decision_a_jour = False
            return
        super().choisir(i)

    def _decision_texte(self) -> Decision:
        d = super()._decision_texte()
        t = self.etat_machine["texte_en_cours"]
        if t["type"] in TYPES_DE_PROSE and t["cle"] == "texte":
            return Decision(d.sorte, d.candidats, "mot:prose")
        return d

    def texte(self) -> str:
        c = self.choix
        self.choix = [x for x in c if x.cle[0] not in ("texte_libre", "jeton", "fin_texte", "éditer", "source_texte") and not
                      (x.cle[0] == "rang" and x.symbole == "mot:coupe")]
        try:
            return super(ConstructeurTexte, self).texte()
        finally:
            self.choix = c


# ═══════════════════════════════ une démonstration lue avec la génération typée ═══════════════════════════════

def meilleure_edition(constructeur: ConstructeurTypee, voulu: str, type_: str | None, sorte: str | None) -> tuple[int, int, str] | None:
    """La source et la coupe qui laissent le moins à écrire pour `voulu` : (indice de la source parmi `sources_d_edition`, k jetons
    gardés, préfixe) ; rien si aucune source ne partage un préfixe d'au moins `COUPE_MIN_CARACTERES` caractères avec `voulu`, ou si
    l'édition ne vaut pas mieux que le texte libre (le préfixe gardé doit faire au moins la moitié de `voulu`)."""
    meilleur = None
    for i, s in enumerate(constructeur.sources_d_edition(type_, sorte)):
        if s.texte == voulu:
            continue
        for k, prefixe in constructeur.coupes(s.texte):
            if voulu.startswith(prefixe) and len(prefixe) < len(voulu) and (meilleur is None or len(prefixe) > len(meilleur[2])):
                meilleur = (i, k, prefixe)
    if meilleur is None or 2 * len(meilleur[2]) < len(voulu):
        return None
    return meilleur


def suivre_typee(constructeur: ConstructeurTypee, sorte: str, cles: list[tuple]) -> tuple[list, str | None, dict]:
    """`code_texte.suivre_texte` avec la génération typée : une valeur portée par un candidat (du but, constante, visible, TYPÉE) est
    pointée (tous les candidats de même clé sont cibles) ; sinon, si un littéral source partage un préfixe assez long, ⟨éditer⟩, la source,
    la coupe, puis la fin par morceaux ; sinon ⟨texte⟩ (ou ⟨prose⟩) par morceaux. Rend (décisions et cibles, raison de l'échec ou rien,
    le compte par voie : pointée / éditée / texte / prose)."""
    from code_python.convention import texte_en_valeur
    constructeur.commencer(sorte)
    sortie: list = []
    voies = {"pointée": 0, "éditée": 0, "texte": 0, "prose": 0, "pointée typée": 0}
    k = 0
    while (d := constructeur.decision()) is not None:
        cle = cles[k] if k < len(cles) else ("fin",)
        cibles = [i for i, c in enumerate(d.candidats) if c.cle == cle]
        if cibles:
            if d.sorte == "valeur" and cle[0] == "valeur" and d.contexte and d.contexte.split(":")[0] in ("attr", "clé"):
                if any(d.candidats[i].symbole and d.candidats[i].symbole.startswith("origine:") for i in cibles):
                    voies["pointée typée"] += 1
                voies["pointée"] += 1
            sortie.append((d, cibles))
            constructeur.choisir(cibles[0])
            k += 1
            continue
        libre = next((i for i, c in enumerate(d.candidats) if c.cle == ("texte_libre",)), None)
        if libre is None or cle[0] != "valeur":
            return sortie, f"{d.sorte} : {cle[0]} {str(cle[1:])[:60]} absent des {len(d.candidats)} candidats", voies
        voulu = cle[1]
        texte = texte_en_valeur(voulu) if isinstance(voulu, str) and voulu.startswith('"') else voulu
        if not isinstance(texte, str):
            return sortie, f"valeur non textuelle : {voulu!r}", voies
        prose = d.candidats[libre].symbole == "mot:prose"
        editer = next((i for i, c in enumerate(d.candidats) if c.cle == ("éditer",)), None)
        edition = None
        if editer is not None:
            edition = meilleure_edition(constructeur, texte, type_en_cours(constructeur), sorte_du_litteral(constructeur))
        if edition is not None:
            i_source, k_coupe, prefixe = edition
            sortie.append((d, [editer]))
            constructeur.choisir(editer)
            d_source = constructeur.decision()
            cibles = [i for i, c in enumerate(d_source.candidats) if c.cle == d_source.candidats[i_source].cle]
            sortie.append((d_source, cibles))
            constructeur.choisir(cibles[0])
            d_coupe = constructeur.decision()
            cibles = [i for i, c in enumerate(d_coupe.candidats) if c.cle == ("rang", k_coupe)]
            if not cibles:
                return sortie, f"édition : coupe {k_coupe} absente", voies
            sortie.append((d_coupe, cibles))
            constructeur.choisir(cibles[0])
            reste = texte[len(prefixe):]
            voies["éditée"] += 1
        else:
            sortie.append((d, [libre]))
            constructeur.choisir(libre)
            reste = texte
            voies["prose" if prose else "texte"] += 1
        while True:
            d2 = constructeur.decision()
            if d2 is None or constructeur.etat_machine.get("texte_en_cours") is None:
                return sortie, "texte : la machine a quitté le texte", voies
            if reste == "":
                fins = [i for i, c in enumerate(d2.candidats) if c.cle == ("fin_texte",)]
                if not fins:
                    return sortie, f"texte : FIN interdite après {texte!r}", voies
                sortie.append((d2, fins))
                constructeur.choisir(fins[0])
                break
            meilleur, longueur = [], 0
            for i, c in enumerate(d2.candidats):
                t = c.texte
                if t and reste.startswith(t):
                    if len(t) > longueur:
                        meilleur, longueur = [i], len(t)
                    elif len(t) == longueur:
                        meilleur.append(i)
            if not meilleur:
                return sortie, f"texte : aucun morceau pour {reste[:20]!r} dans {texte!r}", voies
            sortie.append((d2, meilleur))
            constructeur.choisir(meilleur[0])
            reste = reste[longueur:]
        k += 1
    if k < len(cles) and cles[k:] != [("fin",)]:
        return sortie, f"clés en trop : {cles[k:][:3]}", voies
    return sortie, None, voies


# ═══════════════════════════════ la prose en dernier ═══════════════════════════════

def reordonner_prose(ops: list[dict]) -> list[dict]:
    """Les opérations d'une portée avec la prose en dernier : chaque `créer` d'un commentaire que seuls des `lier` consomment est déplacé,
    avec ses `lier`, à la fin de la suite (dans leur ordre) ; le reste ne bouge pas. Les rangs des `lier` sont explicites (`corps#3`) :
    la structure finale est la même ; la prose n'est plus sur le chemin des opérations du code.

    Exemple : [créer $1 commentaire, lier #f corps#2 $1, créer $2 appel …, lier #f corps#3 $2] → [créer $2 appel …, lier #f corps#3 $2,
    créer $1 commentaire, lier #f corps#2 $1]."""
    def mentions(o: dict, k: str) -> bool:
        if o.get("calque") == k or o.get("parent") == k or o.get("de") == k or o.get("ancien") == k or o.get("nouveau") == k \
                or o.get("nœud") == k or o.get("source") == k:
            return True
        return any(x == k for _, x in o.get("parties", [])) or any(x == k for _, _, x in o.get("changements", []))
    fin: list[dict] = []
    deplaces: set[int] = set()
    for i, o in enumerate(ops):
        if o.get("op") != "créer" or o.get("type") not in TYPES_DE_PROSE:
            continue
        k = o["id"]
        consommateurs = [(j, p) for j, p in enumerate(ops) if j != i and (mentions(p, k) or p.get("vers") == k)]
        if all(p.get("op") == "lier" and p.get("vers") == k for _, p in consommateurs):
            deplaces.add(i)
            deplaces.update(j for j, _ in consommateurs)
            fin.append(o)
            fin.extend(p for _, p in consommateurs)
    if not deplaces:
        return ops
    return [o for i, o in enumerate(ops) if i not in deplaces] + fin


def renumeroter(morceaux: list) -> list:
    """Les `$k` d'une tâche renumérotés dans l'ordre de création après `reordonner_prose` (le constructeur nomme le prochain nœud neuf
    `$` + (le plus grand en cours + 1) : un `$2` créé avant `$1` ne serait pas réécrit à l'identique). Toutes les références suivent."""
    table: dict[str, str] = {}
    k = 0
    for _, ops in morceaux:
        for o in ops:
            if o.get("op") in ("créer", "créer_calque", "renommer", "copier") and isinstance(o.get("id"), str):
                k += 1
                table[o["id"]] = f"${k}"
    if all(a == b for a, b in table.items()):
        return morceaux

    def ref(x):
        return table.get(x, x) if isinstance(x, str) else x

    def refaire(o: dict) -> dict:
        n = dict(o)
        for cle in ("id", "calque", "parent", "de", "vers", "ancien", "nouveau", "nœud", "source"):
            if cle in n:
                n[cle] = ref(n[cle])
        if "parties" in n:
            n["parties"] = [[r, ref(x)] for r, x in n["parties"]]
        if "changements" in n:
            n["changements"] = [(m, r, ref(x)) for m, r, x in n["changements"]]
        return n
    return [(p, [refaire(o) for o in ops]) for p, ops in morceaux]
