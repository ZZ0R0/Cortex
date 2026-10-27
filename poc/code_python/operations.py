"""Le format des opérations : ce que l'analyseur écrit, ce que takalaya V3 rangera, une opération par ligne de jsonl.

À quoi ça sert : l'API de takalaya V3 (calques imbriqués, takalaya/V3.md) n'existe pas encore. L'analyseur écrit donc vers une liste
d'opérations neutre ; chaque opération se traduit en UN appel de l'API V3 (la table ci-dessous). Le branchement réel = un traducteur qui
lit ces lignes et appelle l'API, rien d'autre à changer.

Exemple (les premières lignes des opérations de `poc/ingestion/dates.py`) :
    {"op": "creer_calque", "id": 913, "parent": 905, "type": "fichier", "nom": "dates.py"}
    {"op": "texte_source", "calque": 913, "texte": "\"\"\"Les dates dans l'ingestion ..."}
    {"op": "creer_noeud", "id": 914, "calque": 913, "type": "littéral", "attributs": {"texte": "\"\"\"Les dates ...", "sorte": "str"}}
    {"op": "etendue", "noeud": 914, "fichier": 913, "debut": 0, "fin": 2451, "ligne": 1, "ligne_fin": 22}
    {"op": "creer_noeud", "id": 915, "calque": 913, "type": "instruction_expression", "parties": [["valeur", 914]]}

# Les opérations de déclaration (le schéma, F3 et F4)

- `declarer_schema {schema, doc}` : crée le calque de schéma (`schéma:python`), avec ses deux sous-calques `types` et `rôles` (un type
  et un rôle peuvent porter le même nom, `paramètre` par exemple : deux nœuds, un dans chaque sous-calque).
- `declarer_type {schema, type, sorte, famille, ast, doc}` : un type de nœud. `sorte` = « calque » (le nœud est un calque : fichier,
  classe, fonction…) ou « nœud » ; `famille` = instruction / expression / motif / structure ; `ast` = les classes du module `ast` qu'il
  range (`["FunctionDef", "AsyncFunctionDef"]`).
- `declarer_role {schema, role, sorte, doc}` : un rôle. `sorte` = « structure » (une partie de l'arbre de syntaxe : `valeur`, `corps`)
  ou « renvoi » (une référence vers un nœud ailleurs : `référence`, `appelle`, `importe`). Un rôle de rang (F5) porte en plus
  `{base, rang}` : `{"role": "argument#2", "base": "argument", "rang": 2}` (V3 : le rôle `argument#2` lié à `argument` par `rang→`).
- `declarer_regle {schema, regle, ...}` : une règle, en données. Les règles : `contient` (quels types un calque d'un type contient),
  `partie` (quels rôles un type accepte, vers quelle famille, combien de fois, ordonné ou non), et les règles de résolution des noms
  (`portee`, `invisible_depuis_l_interieur`, `evalue_dans_l_englobant`, `lie_dans_l_englobant`, `ordre_de_resolution`, `arret`).

# Les opérations d'écriture (le contenu d'un fichier)

- `creer_calque {id, parent, type, nom}` : un calque (F1), membre du calque `parent` (V3 : le nœud `est→ calque ; dans→ parent ;
  type→ … ; nom: …`). Les calques Python : projet, dossier, fichier, classe, fonction, lambda, compréhension.
- `creer_noeud {id, calque, type, attributs?, parties?}` : un nœud du calque `calque`. `parties` = la liste ordonnée `[[rôle, id], …]`
  de ses parties de structure, toutes créées avant lui (les opérations d'un fichier sont en post-ordre) : c'est le composé V3
  `type{rôle: id, …}`. `attributs` = les valeurs simples (un nom, le texte d'un littéral, un opérateur) : en V3, des parties vers une
  étiquette ou un nombre (D45, D48).
- `lier {de, role, vers}` : une arête. Deux usages : (1) les parties d'un calque (un calque n'est pas un composé hash-consé :
  `fonction —corps#1→ instruction`), (2) les renvois (F8) : `nom —référence→ symbole`, `appel —appelle→ fonction`,
  `nom_importé —importe→ cible`. `vers` peut être dans un autre fichier (les ids sont globaux, un seul `IdSpace`).
- `denoter {etiquette, noeud, calque}` : l'étiquette dénote ce nœud DANS ce calque (F2, la portée). `global x` dans une fonction s'écrit
  comme une dénotation de `x` dans la fonction vers le symbole du fichier.
- `etendue {noeud, fichier, debut, fin, ligne, ligne_fin}` : les octets `[debut, fin)` du texte source du fichier (F7) ; les lignes
  sont données pour citer (« ligne 14 ») et se recalculent des octets.
- `texte_source {calque, texte}` : le texte source du fichier (F7 : le calque fichier garde son texte dans une colonne).

# Les opérations de modification (une version posée sur un calque, F10 ; lues par `rendu.py`)

- `remplacer {noeud, texte}` : le nœud est rendu par ce texte au lieu de ses octets d'origine.
- `renommer {noeud, etiquette}` : le symbole change d'étiquette ; toutes ses occurrences (les nœuds `nom` qui le référencent) suivent.

# L'ordre de chargement

Les ids sont des entiers globaux, attribués dans l'ordre des fichiers (triés par chemin). Un traducteur charge (1) les déclarations du
schéma, (2) `_projet.jsonl` (projet, dossiers, natifs, modules externes), (3) les `creer_calque` et `creer_noeud` de tous les fichiers,
(4) les `lier`, `denoter`, `etendue`, `texte_source` de tous les fichiers — parce qu'un `lier` peut viser un nœud d'un fichier suivant.

# La table de passage vers l'API V3 (takalaya/V3.md, F11 : le pont Python)

| opération        | appel V3                                                        | feature |
|------------------|-----------------------------------------------------------------|---------|
| declarer_schema  | `declare_schema(nom)` : calque de schéma + sous-calques         | F3      |
| declarer_type    | nœud du sous-calque `types`                                     | F3      |
| declarer_role    | nœud du sous-calque `rôles` (+ `rang→ base` pour `argument#k`)  | F3, F5  |
| declarer_regle   | nœuds et arêtes du calque de schéma                             | F4      |
| creer_calque     | créer un calque (nœud `est→ calque`, `dans→`, `type→`)           | F1      |
| creer_noeud      | `compound(type, parties)` écrit dans le calque                  | F1, F5  |
| lier             | `link(de, rôle, vers)`                                          | F8      |
| denoter          | dénotation écrite dans un calque (index `portee`)               | F2      |
| etendue          | colonne `span`                                                  | F7      |
| texte_source     | colonne du texte source du calque fichier                       | F7      |
| remplacer, renommer | écritures dans une version posée sur le calque du fichier    | F10     |
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

DECLARATIONS = ("declarer_schema", "declarer_type", "declarer_role", "declarer_regle")
CREATIONS = ("creer_calque", "creer_noeud")
LIENS = ("lier", "denoter", "etendue", "texte_source")
MODIFICATIONS = ("remplacer", "renommer")
TOUTES = DECLARATIONS + CREATIONS + LIENS + MODIFICATIONS


def role_de_rang(role: str, rang: int) -> str:
    """Le nom du rôle de rang (F5).

    Exemple : `role_de_rang("argument", 2)` → « argument#2 ».
    """
    return f"{role}#{rang}"


def base_du_role(role: str) -> tuple[str, int | None]:
    """Le rôle sans son rang, et le rang.

    Exemple : « argument#2 » → (« argument », 2) ; « valeur » → (« valeur », None).
    """
    if "#" in role:
        base, rang = role.rsplit("#", 1)
        if rang.isdigit():
            return base, int(rang)
    return role, None


def ecrire_jsonl(chemin: Path, operations: list[dict]) -> None:
    """Écrit les opérations, une par ligne, en UTF-8 lisible (sans échappement des accents).

    Exemple : `ecrire_jsonl(Path("dates.jsonl"), [{"op": "lier", "de": 1, "role": "référence", "vers": 2}])`.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8") as sortie:
        for operation in operations:
            sortie.write(json.dumps(operation, ensure_ascii=False) + "\n")


def lire_jsonl(chemin: Path) -> list[dict]:
    """Relit un fichier d'opérations.

    Exemple : `lire_jsonl(Path("dates.jsonl"))[0]["op"]` → « creer_calque ».
    """
    with chemin.open(encoding="utf-8") as entree:
        return [json.loads(ligne) for ligne in entree if ligne.strip()]


def lire_dossier(dossier: Path) -> list[dict]:
    """Toutes les opérations d'un dossier de sortie, dans l'ordre de chargement (schéma, projet, fichiers triés par chemin).

    Exemple : `lire_dossier(Path("data/code_python/cortex-poc"))` → les opérations du schéma, de `_projet.jsonl`, puis de chaque fichier.
    """
    operations = []
    for nom in ("schema_python.jsonl", "_projet.jsonl"):
        if (dossier / nom).exists():
            operations += lire_jsonl(dossier / nom)
    for chemin in sorted((dossier / "fichiers").rglob("*.jsonl")):
        operations += lire_jsonl(chemin)
    return operations


class Index:
    """Les opérations chargées en mémoire, indexées pour la lecture : c'est ce qu'un lecteur de takalaya V3 verrait, sans takalaya.

    À quoi ça sert : le rendu, le vérificateur et le répondeur direct lisent les opérations seulement (jamais l'arbre `ast`) ; cet index
    leur donne les lectures de V3 : le type et les attributs d'un nœud, ses parties, les arêtes sortantes et entrantes (le miroir `in`,
    D57), le parent d'un calque, les dénotations, les étendues, le texte source d'un fichier.

    Exemple : `idx = Index(lire_dossier(d))` ; `idx.entrants[est_date]["appelle"]` → les appels qui visent `est_date`.
    """

    def __init__(self, operations: list[dict]):
        self.types: dict[int, str] = {}
        self.attributs: dict[int, dict] = {}
        self.calque_de: dict[int, int] = {}          # nœud → calque qui le contient (pour un calque : son parent)
        self.est_calque: set[int] = set()
        self.noms_de_calque: dict[int, str] = {}
        self.parties: dict[int, list[tuple[str, int]]] = defaultdict(list)
        self.sortants: dict[int, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
        self.entrants: dict[int, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
        self.denotations: dict[int, dict[str, int]] = defaultdict(dict)     # calque → étiquette → nœud
        self.etiquettes_de: dict[int, list[tuple[str, int]]] = defaultdict(list)   # nœud → [(étiquette, calque)]
        self.etendues: dict[int, tuple[int, int, int, int, int]] = {}     # nœud → (fichier, début, fin, ligne, ligne_fin)
        self.textes: dict[int, bytes] = {}
        self.declarations: list[dict] = []
        self.roles_structure: set[str] = set()
        self.roles_renvoi: set[str] = set()
        for operation in operations:
            self.ajouter(operation)

    def ajouter(self, o: dict) -> None:
        """Range une opération dans l'index (les opérations de modification ne sont pas rangées : `rendu.py` les lit)."""
        nature = o["op"]
        if nature in DECLARATIONS:
            self.declarations.append(o)
            if nature == "declarer_role":
                (self.roles_renvoi if o["sorte"] == "renvoi" else self.roles_structure).add(o["role"])
        elif nature == "creer_calque":
            self.types[o["id"]] = o["type"]
            self.est_calque.add(o["id"])
            self.noms_de_calque[o["id"]] = o["nom"]
            self.attributs[o["id"]] = dict(o.get("attributs", {}), nom=o["nom"])
            if o.get("parent") is not None:
                self.calque_de[o["id"]] = o["parent"]
        elif nature == "creer_noeud":
            self.types[o["id"]] = o["type"]
            self.attributs[o["id"]] = o.get("attributs", {})
            self.calque_de[o["id"]] = o["calque"]
            for role, cible in o.get("parties", []):
                self.parties[o["id"]].append((role, cible))
                self.sortants[o["id"]][role].append(cible)
                self.entrants[cible][role].append(o["id"])
        elif nature == "lier":
            if o["role"] in self.roles_structure:     # une partie d'un calque (les rôles de rang sont tous déclarés)
                self.parties[o["de"]].append((o["role"], o["vers"]))
            self.sortants[o["de"]][o["role"]].append(o["vers"])
            self.entrants[o["vers"]][o["role"]].append(o["de"])
        elif nature == "denoter":
            self.denotations[o["calque"]][o["etiquette"]] = o["noeud"]
            self.etiquettes_de[o["noeud"]].append((o["etiquette"], o["calque"]))
        elif nature == "etendue":
            self.etendues[o["noeud"]] = (o["fichier"], o["debut"], o["fin"], o["ligne"], o["ligne_fin"])
        elif nature == "texte_source":
            self.textes[o["calque"]] = o["texte"].encode("utf-8", "surrogateescape")

    def chemin_de_calques(self, noeud: int) -> list[int]:
        """Le nœud puis ses calques, du plus proche à la racine (V3 F1 : `path`).

        Exemple : pour le paramètre `base` de `est_date` → [base, est_date, dates.py, ingestion, poc, projet].
        """
        chemin = [noeud]
        while chemin[-1] in self.calque_de:
            chemin.append(self.calque_de[chemin[-1]])
        return chemin

    def fichier_de(self, noeud: int) -> int | None:
        """Le calque fichier qui contient le nœud (ou le nœud lui-même s'il est un fichier)."""
        for calque in self.chemin_de_calques(noeud):
            if self.types.get(calque) == "fichier":
                return calque
        return None

    def forme(self, noeud: int, sans_rang: bool = False) -> tuple:
        """La forme d'un nœud par étiquettes : son type, ses attributs simples, et la forme de ses parties, les noms remplacés par leur
        étiquette — ce que le hash-consing et `matching` de V3 comparent (V3 F2, F5).

        Exemple : `b = a * 2` dans `calcul` et dans `double` ont la même forme (les deux lignes se retrouvent par `matching`) alors que
        leurs symboles diffèrent ; `f(a, b)` et `f(b, a)` ont deux formes (le rang est dans le rôle : `argument#1` ≠ `argument#2`) ;
        avec `sans_rang=True` (le rôle `argument` sans rang), leurs ensembles de parties se recouvrent.
        """
        type_ = self.types[noeud]
        attributs = self.attributs.get(noeud, {})
        if type_ == "nom":
            return ("nom", attributs["nom"])
        if type_ == "littéral":
            return ("littéral", attributs["texte"])
        simples = tuple(sorted((k, str(v)) for k, v in attributs.items() if k not in ("résolution", "raison", "texte")))
        parties = tuple(sorted((base_du_role(role)[0] if sans_rang else role, self.forme(partie, sans_rang))
                               for role, partie in self.parties.get(noeud, []) if not role.startswith("commentaire")))
        return (type_, simples, parties)

    def fichier_par_chemin(self, chemin: str) -> int:
        """Le calque fichier d'un chemin relatif (« poc/ingestion/dates.py »)."""
        for noeud, attributs in self.attributs.items():
            if self.types.get(noeud) == "fichier" and attributs.get("chemin") == chemin:
                return noeud
        raise KeyError(chemin)

    def calque(self, chemin: str, qualifie: str = "") -> int:
        """Le calque désigné par un chemin de fichier et un nom qualifié pointé (« Classe.methode », « f.g ») ; le premier trouvé dans
        l'ordre d'écriture quand deux calques portent le même nom.

        Exemple : `calque("poc/ingestion/dates.py", "est_date")` → le calque de la fonction est_date.
        """
        courant = self.fichier_par_chemin(chemin)
        for nom in [n for n in qualifie.split(".") if n]:
            enfants = [c for c in self.est_calque if self.calque_de.get(c) == courant and self.noms_de_calque[c] == nom]
            if not enfants:
                raise KeyError(f"{nom} dans {self.noms_de_calque[courant]}")
            courant = min(enfants, key=lambda c: self.etendues.get(c, (0, 0))[1])
        return courant
