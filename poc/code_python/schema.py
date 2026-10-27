"""Le schéma `schéma:python`, écrit comme données : les types, les rôles, les règles de contenance et les règles de résolution des noms.

À quoi ça sert : takalaya V3 range chaque corpus avec son propre vocabulaire (V3 F3) et vérifie les écritures contre des règles écrites
en nœuds (F4). Ce module écrit ce vocabulaire et ces règles pour Python, sous forme d'opérations `declarer_*` (operations.py) ; il donne
aussi la classe `Schema`, qui relit ces opérations : l'analyseur (`portee.py`) résout les noms en lisant ses règles DANS le schéma, et le
vérificateur (`verifier.py`) contrôle chaque nœud écrit contre les mêmes règles.

Exemple de ce qui est déclaré :
- le type `appel` (famille expression ; classe `ast.Call`) accepte la partie `fonction` (une, vers une expression), les parties
  `argument#1, argument#2…` (ordonnées, vers une expression) et `mot_clé#1…` (ordonnées, vers un `argument_nommé`) ;
- la règle `invisible_depuis_l_interieur {type: classe}` : un nom écrit dans le corps d'une classe n'est pas vu depuis ses méthodes ;
- la règle `evalue_dans_l_englobant {type: fonction, parties: [décorateur, défaut, annotation, retour]}` : le défaut `b=X` d'une
  fonction se lit dans le calque qui contient la fonction, pas dans la fonction.
"""

from __future__ import annotations

import ast
import typing
from dataclasses import dataclass, field

from code_python.operations import base_du_role

NOM_DU_SCHEMA = "schéma:python"

# Les types qui sont des calques : ils portent une portée (sauf projet et dossier, qui ne sont que des contenants)
CALQUES = {
    "projet": "le dépôt entier (racine des calques)",
    "dossier": "un dossier du dépôt ; un paquet Python quand il a un __init__.py",
    "fichier": "un fichier .py = un module Python (ast.Module)",
    "classe": "une classe (ast.ClassDef)",
    "fonction": "une fonction ou une méthode (ast.FunctionDef, ast.AsyncFunctionDef)",
    "lambda": "une fonction anonyme (ast.Lambda)",
    "compréhension": "une compréhension de liste, d'ensemble, de dictionnaire, ou un générateur (portée propre)",
    "natifs": "le calque `python:natifs` : les noms natifs de Python (module builtins) que le dépôt emploie",
    "externes": "le calque des modules hors du dépôt et de leurs noms",
}

# La table de passage ast → schéma. Pour chaque classe d'`ast` : (type, famille, {champ: rôle}). Un champ qui est une liste devient un
# rôle ordonné (`corps#1, corps#2…`, F5) ; un champ simple (identifiant, constante, opérateur) devient un attribut ; un champ absent de
# la table fait échouer l'analyse (aucun morceau de syntaxe n'est perdu sans le savoir).
TABLE_AST: dict[str, tuple[str, str, dict[str, str]]] = {
    # les calques
    "Module": ("fichier", "structure", {"body": "corps"}),
    "FunctionDef": ("fonction", "instruction", {"decorator_list": "décorateur", "args": "paramètre", "returns": "retour",
                                                "body": "corps"}),
    "AsyncFunctionDef": ("fonction", "instruction", {"decorator_list": "décorateur", "args": "paramètre", "returns": "retour",
                                                     "body": "corps"}),
    "ClassDef": ("classe", "instruction", {"decorator_list": "décorateur", "bases": "base", "keywords": "mot_clé", "body": "corps"}),
    "Lambda": ("lambda", "expression", {"args": "paramètre", "body": "valeur"}),
    "ListComp": ("compréhension", "expression", {"elt": "élément", "generators": "clause"}),
    "SetComp": ("compréhension", "expression", {"elt": "élément", "generators": "clause"}),
    "GeneratorExp": ("compréhension", "expression", {"elt": "élément", "generators": "clause"}),
    "DictComp": ("compréhension", "expression", {"key": "clé", "value": "valeur", "generators": "clause"}),
    # les instructions
    "Return": ("renvoi", "instruction", {"value": "valeur"}),
    "Delete": ("suppression", "instruction", {"targets": "cible"}),
    "Assign": ("affectation", "instruction", {"targets": "cible", "value": "valeur"}),
    "AugAssign": ("affectation_augmentée", "instruction", {"target": "cible", "value": "valeur"}),
    "AnnAssign": ("affectation_annotée", "instruction", {"target": "cible", "annotation": "annotation", "value": "valeur"}),
    "For": ("boucle_pour", "instruction", {"target": "cible", "iter": "source", "body": "corps", "orelse": "sinon"}),
    "AsyncFor": ("boucle_pour", "instruction", {"target": "cible", "iter": "source", "body": "corps", "orelse": "sinon"}),
    "While": ("boucle_tant_que", "instruction", {"test": "condition", "body": "corps", "orelse": "sinon"}),
    "If": ("si", "instruction", {"test": "condition", "body": "corps", "orelse": "sinon"}),
    "With": ("avec", "instruction", {"items": "élément", "body": "corps"}),
    "AsyncWith": ("avec", "instruction", {"items": "élément", "body": "corps"}),
    "withitem": ("élément_avec", "structure", {"context_expr": "contexte", "optional_vars": "cible"}),
    "Match": ("filtrage", "instruction", {"subject": "sujet", "cases": "cas"}),
    "match_case": ("cas", "structure", {"pattern": "motif", "guard": "garde", "body": "corps"}),
    "Raise": ("lever", "instruction", {"exc": "exception", "cause": "cause"}),
    "Try": ("essai", "instruction", {"body": "corps", "handlers": "gestionnaire", "orelse": "sinon", "finalbody": "finalement"}),
    "TryStar": ("essai", "instruction", {"body": "corps", "handlers": "gestionnaire", "orelse": "sinon", "finalbody": "finalement"}),
    "ExceptHandler": ("gestionnaire", "structure", {"type": "type_exception", "body": "corps"}),
    "Assert": ("assertion", "instruction", {"test": "condition", "msg": "message"}),
    "Import": ("import", "instruction", {"names": "importé"}),
    "ImportFrom": ("import_depuis", "instruction", {"names": "importé"}),
    "alias": ("nom_importé", "structure", {}),
    "Global": ("déclaration_globale", "instruction", {}),
    "Nonlocal": ("déclaration_nonlocale", "instruction", {}),
    "Expr": ("instruction_expression", "instruction", {"value": "valeur"}),
    "Pass": ("passer", "instruction", {}),
    "Break": ("interrompre", "instruction", {}),
    "Continue": ("continuer", "instruction", {}),
    "TypeAlias": ("alias_de_type", "instruction", {"name": "cible", "value": "valeur"}),
    # les expressions
    "BoolOp": ("opération_booléenne", "expression", {"values": "opérande"}),
    "NamedExpr": ("affectation_expression", "expression", {"target": "cible", "value": "valeur"}),
    "BinOp": ("opération_binaire", "expression", {"left": "gauche", "right": "droite"}),
    "UnaryOp": ("opération_unaire", "expression", {"operand": "opérande"}),
    "IfExp": ("expression_conditionnelle", "expression", {"test": "condition", "body": "alors", "orelse": "autrement"}),
    "Dict": ("dictionnaire", "expression", {"keys": "clé", "values": "valeur"}),
    "Set": ("ensemble", "expression", {"elts": "élément"}),
    "comprehension": ("clause_pour", "structure", {"target": "cible", "iter": "source", "ifs": "filtre"}),
    "Await": ("attente", "expression", {"value": "valeur"}),
    "Yield": ("produire", "expression", {"value": "valeur"}),
    "YieldFrom": ("produire_depuis", "expression", {"value": "valeur"}),
    "Compare": ("comparaison", "expression", {"left": "gauche", "comparators": "comparé"}),
    "Call": ("appel", "expression", {"func": "fonction", "args": "argument", "keywords": "mot_clé"}),
    "keyword": ("argument_nommé", "structure", {"value": "valeur"}),
    "FormattedValue": ("valeur_formatée", "expression", {"value": "valeur", "format_spec": "format"}),
    "JoinedStr": ("chaîne_formatée", "expression", {"values": "partie"}),
    "Constant": ("littéral", "expression", {}),
    "Attribute": ("attribut", "expression", {"value": "objet"}),
    "Subscript": ("accès_indicé", "expression", {"value": "objet", "slice": "indice"}),
    "Starred": ("étoilé", "expression", {"value": "valeur"}),
    "Name": ("nom", "expression", {}),
    "List": ("liste", "expression", {"elts": "élément"}),
    "Tuple": ("n_uplet", "expression", {"elts": "élément"}),
    "Slice": ("tranche", "expression", {"lower": "début", "upper": "fin", "step": "pas"}),
    "arg": ("paramètre", "structure", {"annotation": "annotation"}),
    # les motifs de `match`
    "MatchValue": ("motif_valeur", "motif", {"value": "valeur"}),
    "MatchSingleton": ("motif_singleton", "motif", {}),
    "MatchSequence": ("motif_séquence", "motif", {"patterns": "motif"}),
    "MatchMapping": ("motif_dictionnaire", "motif", {"keys": "clé", "patterns": "motif"}),
    "MatchClass": ("motif_classe", "motif", {"cls": "classe_motif", "patterns": "motif", "kwd_patterns": "motif_nommé"}),
    "MatchStar": ("motif_étoile", "motif", {}),
    "MatchAs": ("motif_capture", "motif", {"pattern": "motif"}),
    "MatchOr": ("motif_ou", "motif", {"patterns": "motif"}),
}

# Les champs simples rangés en attributs (le reste des champs de chaque classe ast est dans TABLE_AST ou traité à part)
ATTRIBUTS_AST = {
    "FunctionDef": {"name": "nom", "type_comment": None, "type_params": None},
    "AsyncFunctionDef": {"name": "nom", "type_comment": None, "type_params": None},
    "ClassDef": {"name": "nom", "type_params": None},
    "ImportFrom": {"module": "module", "level": "niveau"},
    "alias": {"name": "nom", "asname": "alias"},
    "Global": {"names": None}, "Nonlocal": {"names": None},
    "ExceptHandler": {"name": None},
    "AugAssign": {"op": "opérateur"}, "AnnAssign": {"simple": "simple"},
    "BoolOp": {"op": "opérateur"}, "BinOp": {"op": "opérateur"}, "UnaryOp": {"op": "opérateur"}, "Compare": {"ops": "opérateurs"},
    "keyword": {"arg": "nom"}, "FormattedValue": {"conversion": "conversion"},
    "Constant": {"value": None, "kind": None},
    "Attribute": {"attr": "nom", "ctx": "contexte"}, "Subscript": {"ctx": "contexte"}, "Starred": {"ctx": "contexte"},
    "Name": {"id": "nom", "ctx": "contexte"}, "List": {"ctx": "contexte"}, "Tuple": {"ctx": "contexte"},
    "arg": {"arg": "nom", "type_comment": None},
    "Assign": {"type_comment": None}, "For": {"type_comment": None}, "AsyncFor": {"type_comment": None},
    "With": {"type_comment": None}, "AsyncWith": {"type_comment": None},
    "comprehension": {"is_async": "asynchrone"},
    "MatchSingleton": {"value": "valeur"}, "MatchStar": {"name": None}, "MatchAs": {"name": None},
    "MatchMapping": {"rest": None}, "MatchClass": {"kwd_attrs": "attributs_nommés"},
    "TypeAlias": {"type_params": None},
}

# Les types qui ne viennent pas d'une classe ast
TYPES_HORS_AST = {
    "nom": ("expression", "une occurrence d'identifiant : un `ast.Name`, ou le nom d'une définition, d'un import, d'un `except … as`, "
                          "d'un `global`, d'un paramètre ; sa partie `référence` va vers le symbole qu'il désigne"),
    "variable": ("structure", "le symbole d'un nom lié plusieurs fois, ou par une affectation, dans une portée (sans étendue : il ne vient "
                              "pas d'un endroit du texte, ses occurrences en viennent)"),
    "commentaire": ("structure", "un commentaire `# …` (lu par tokenize)"),
    "natif": ("structure", "un nom natif de Python (len, print, Exception…), dans le calque `python:natifs`"),
    "module_externe": ("structure", "un module hors du dépôt (bibliothèque standard, paquet installé, module compilé)"),
    "membre_externe": ("structure", "un nom d'un module externe (`re.compile`, `torch.nn.Module`)"),
}

# Les rôles de renvoi (sorte « renvoi », F8) : ils vont vers un nœud qui n'est pas une partie de l'arbre de syntaxe
ROLES_RENVOI = {
    "référence": "d'une occurrence `nom` vers le symbole qu'elle désigne (paramètre, variable, fonction, classe, nom importé, natif)",
    "appelle": "d'un `appel` vers la fonction ou la classe appelée, quand elle est connue statiquement",
    "importe": "d'un `nom_importé` (ou d'un calque, pour `import *`) vers ce qu'il importe : un fichier, un dossier, un symbole, un "
               "module externe",
    "attribut_de": "d'un `attribut` dont l'objet est connu (un module, une classe) vers le membre désigné",
    "hérite": "d'une classe vers une classe de base connue",
}

# Les rôles de structure qui ne viennent pas d'un champ ast
ROLES_HORS_AST = {
    "nom": "l'occurrence d'identifiant d'une définition (`def f`, `class C`), d'un paramètre, d'un import, d'un `except … as e`",
    "défaut": "la valeur par défaut d'un paramètre",
    "commentaire": "un commentaire contenu dans le nœud",
    "membre": "un calque contenu dans un dossier ou un projet",
}

# Les attributs de contexte et d'opérateur, en mots
CONTEXTES = {"Load": "lecture", "Store": "écriture", "Del": "suppression"}
OPERATEURS = {"Add": "+", "Sub": "-", "Mult": "*", "MatMult": "@", "Div": "/", "Mod": "%", "Pow": "**", "LShift": "<<", "RShift": ">>",
              "BitOr": "|", "BitXor": "^", "BitAnd": "&", "FloorDiv": "//", "And": "and", "Or": "or", "Invert": "~", "Not": "not",
              "UAdd": "+", "USub": "-", "Eq": "==", "NotEq": "!=", "Lt": "<", "LtE": "<=", "Gt": ">", "GtE": ">=", "Is": "is",
              "IsNot": "is not", "In": "in", "NotIn": "not in"}

# Une partie est ordonnée (F5 : `corps#1, corps#2…`) quand le champ ast est une liste (`ast.Call._field_types["args"]` = list[expr]) ;
# `args` d'une fonction (un `ast.arguments`) est mis à plat en paramètres ordonnés. Un même rôle peut être simple dans un type et ordonné
# dans un autre : `cible` est simple dans `boucle_pour`, ordonnée dans `affectation` (`a = b = 1` a deux cibles).
ORDONNES_HORS_AST = {("déclaration_globale", "nom"), ("déclaration_nonlocale", "nom")}


def champ_ordonne(classe: str, champ: str) -> bool:
    """Le champ `champ` de la classe ast `classe` est-il une liste ?

    Exemple : (« Call », « args ») → vrai ; (« Call », « func ») → faux ; (« FunctionDef », « args ») → vrai (mis à plat).
    """
    if champ == "args" and classe in ("FunctionDef", "AsyncFunctionDef", "Lambda"):
        return True
    annotation = getattr(ast, classe)._field_types.get(champ)
    return typing.get_origin(annotation) is list


# Les familles visées par chaque partie (règle `partie`) ; « tout » quand la partie peut viser n'importe quel nœud
FAMILLE_VISEE = {"corps": "instruction", "sinon": "instruction", "finalement": "instruction", "valeur": "expression",
                 "cible": "expression", "condition": "expression", "argument": "expression", "fonction": "expression",
                 "base": "expression", "décorateur": "expression", "retour": "expression", "annotation": "expression",
                 "défaut": "expression", "élément": "tout", "clé": "expression", "source": "expression", "filtre": "expression",
                 "gauche": "expression", "droite": "expression", "opérande": "expression", "comparé": "expression",
                 "objet": "expression", "indice": "expression", "alors": "expression", "autrement": "expression",
                 "exception": "expression", "cause": "expression", "message": "expression", "type_exception": "expression",
                 "sujet": "expression", "garde": "expression", "début": "expression", "fin": "expression", "pas": "expression",
                 "partie": "expression", "format": "expression", "contexte": "expression", "classe_motif": "expression",
                 "motif": "motif", "motif_nommé": "motif", "nom": "expression", "commentaire": "structure", "membre": "tout",
                 "paramètre": "structure", "mot_clé": "structure", "clause": "structure", "importé": "structure",
                 "gestionnaire": "structure", "cas": "structure"}

# Les règles de résolution des noms (portée LEGB de Python), écrites comme données ; `portee.py` les lit dans le schéma
REGLES_DE_RESOLUTION = [
    {"regle": "portee", "types": ["fichier", "classe", "fonction", "lambda", "compréhension"],
     "doc": "un calque de ces types porte une portée : les noms qui y sont liés y sont dénotés"},
    {"regle": "fonctionnelle", "types": ["fonction", "lambda", "compréhension"],
     "doc": "portées dont les noms se voient depuis les portées internes (variables libres) ; `nonlocal` y cherche"},
    {"regle": "invisible_depuis_l_interieur", "types": ["classe"],
     "doc": "un nom lié dans le corps d'une classe n'est pas vu depuis ses méthodes, ses lambdas ni ses compréhensions"},
    {"regle": "arret", "type": "fichier", "puis": "python:natifs",
     "doc": "la recherche s'arrête au fichier (le dossier et le projet ne sont pas des portées), puis va aux natifs"},
    {"regle": "evalue_dans_l_englobant", "type": "fonction", "parties": ["décorateur", "défaut", "annotation_de_paramètre", "retour"],
     "doc": "les décorateurs, défauts, annotations des paramètres et du retour sont lus dans le calque qui contient la fonction"},
    {"regle": "evalue_dans_l_englobant", "type": "lambda", "parties": ["défaut"], "doc": "les défauts d'une lambda"},
    {"regle": "evalue_dans_l_englobant", "type": "classe", "parties": ["décorateur", "base", "mot_clé"],
     "doc": "les décorateurs, bases et mots-clés d'une classe sont lus dans le calque qui la contient"},
    {"regle": "evalue_dans_l_englobant", "type": "compréhension", "parties": ["source de la clause 1"],
     "doc": "la source de la première clause `for` est lue dans le calque qui contient la compréhension"},
    {"regle": "lie_dans_l_englobant", "type": "affectation_expression", "depuis": "compréhension",
     "doc": "`(x := …)` dans une compréhension lie x dans la première portée englobante qui n'est pas une compréhension (PEP 572)"},
    {"regle": "liaison", "constructions": ["cible d'affectation, d'affectation augmentée ou annotée, de boucle `for`, de `with … as`",
                                           "`del x`", "paramètre", "`def` et `class` (dans le calque englobant)",
                                           "`import` et `from … import` (le premier nom de `import a.b`, l'alias sinon)",
                                           "`except … as e`", "`(x := …)`", "capture d'un motif de `match`"],
     "doc": "un nom lié dans une portée par l'une de ces constructions est local à cette portée (où qu'elle soit dans le calque)"},
    {"regle": "declaration", "type": "déclaration_globale", "vise": "fichier",
     "doc": "`global x` : dans ce calque, x dénote le symbole du fichier (les liaisons de x vont au fichier)"},
    {"regle": "declaration", "type": "déclaration_nonlocale", "vise": "fonctionnelle_englobante",
     "doc": "`nonlocal x` : dans ce calque, x dénote le symbole de la portée fonctionnelle englobante la plus proche qui lie x"},
    {"regle": "ordre_de_resolution",
     "etapes": ["dénotation du calque courant (liaison locale ou déclaration global / nonlocal)",
                "calques englobants, du plus proche au plus lointain, en sautant les calques `invisible_depuis_l_interieur`",
                "le fichier", "les fichiers importés par `import *`", "python:natifs"],
     "doc": "un nom lu depuis un calque se résout dans cet ordre ; s'il n'est nulle part, il est non résolu (compté)"},
    {"regle": "implicite", "type": "fichier", "noms": ["__name__", "__file__", "__doc__", "__spec__", "__loader__", "__package__",
                                                       "__builtins__", "__path__", "__cached__", "__annotations__", "__dict__"],
     "doc": "les noms qu'un module a sans les lier"},
    {"regle": "implicite", "type": "classe", "noms": ["__module__", "__qualname__", "__class__"],
     "doc": "les noms qu'un corps de classe a sans les lier ; `__class__` est vu des méthodes (pour super())"},
]

# La contenance (règle `contient`) : quels types un calque d'un type peut contenir
CONTENANCE = {
    "projet": ["dossier", "fichier", "natifs", "externes"],
    "natifs": ["natif"],
    "externes": ["module_externe", "membre_externe"],
    "dossier": ["dossier", "fichier"],
    "fichier": ["instruction", "expression", "structure", "motif", "classe", "fonction", "lambda", "compréhension"],
    "classe": ["instruction", "expression", "structure", "motif", "classe", "fonction", "lambda", "compréhension"],
    "fonction": ["instruction", "expression", "structure", "motif", "classe", "fonction", "lambda", "compréhension"],
    "lambda": ["expression", "structure", "lambda", "compréhension"],
    "compréhension": ["expression", "structure", "lambda", "compréhension"],
}


def types_du_schema() -> dict[str, tuple[str, str, list[str], str]]:
    """Tous les types : nom → (sorte, famille, classes ast, doc).

    Exemple : « appel » → (« nœud », « expression », [« Call »], « … »).
    """
    types: dict[str, tuple[str, str, list[str], str]] = {}
    for classe, (nom, famille, _) in TABLE_AST.items():
        sorte = "calque" if nom in CALQUES else "nœud"
        ancien = types.get(nom)
        types[nom] = (sorte, famille, (ancien[2] if ancien else []) + [classe], CALQUES.get(nom, ""))
    for nom, doc in CALQUES.items():
        if nom not in types:
            types[nom] = ("calque", "structure", [], doc)
    for nom, (famille, doc) in TYPES_HORS_AST.items():
        ancien = types.get(nom)
        types[nom] = ("nœud", famille, ancien[2] if ancien else [], doc)
    return types


def parties_du_schema() -> dict[str, dict[str, bool]]:
    """Pour chaque type, ses parties de structure : rôle → ordonnée (vrai) ou une au plus (faux).

    Exemple : « appel » → {« fonction »: faux, « argument »: vrai, « mot_clé »: vrai, « commentaire »: vrai}.
    """
    parties: dict[str, dict[str, bool]] = {}
    for classe, (nom, _, champs) in TABLE_AST.items():
        roles = parties.setdefault(nom, {})
        for champ, role in champs.items():
            roles[role] = roles.get(role, False) or champ_ordonne(classe, champ)
    for nom in ("fonction", "classe", "paramètre", "nom_importé", "gestionnaire", "motif_capture", "motif_étoile",
                "motif_dictionnaire"):
        parties.setdefault(nom, {})["nom"] = False
    for nom, role in ORDONNES_HORS_AST:
        parties.setdefault(nom, {})[role] = True
    parties["paramètre"]["défaut"] = False
    for nom in ("projet", "dossier"):
        parties.setdefault(nom, {})["membre"] = True
    for nom in list(parties):
        if nom not in ("nom", "littéral", "commentaire", "projet", "dossier"):
            parties[nom]["commentaire"] = True
    return parties


def operations_du_schema(rangs: dict[str, int] | None = None) -> list[dict]:
    """Les opérations qui déclarent `schéma:python` : le schéma, ses types, ses rôles (avec les rôles de rang utilisés), ses règles.

    Exemple : `operations_du_schema({"argument": 3})` contient `{"op": "declarer_role", "role": "argument#3", "base": "argument",
    "rang": 3, …}`. `rangs` = le plus grand rang utilisé par rôle (l'analyseur le compte) ; les rôles de rang sont créés à la demande (F5).
    """
    s = NOM_DU_SCHEMA
    operations: list[dict] = [{"op": "declarer_schema", "schema": s, "sous_calques": ["types", "rôles"],
                               "doc": "le vocabulaire de Python : types de nœuds, rôles, règles de contenance et de résolution"}]
    for nom, (sorte, famille, classes, doc) in sorted(types_du_schema().items()):
        operations.append({"op": "declarer_type", "schema": s, "type": nom, "sorte": sorte, "famille": famille, "ast": classes,
                           "doc": doc})
    roles_structure = sorted({r for champs in parties_du_schema().values() for r in champs} | set(ROLES_HORS_AST))
    for role in roles_structure:
        operations.append({"op": "declarer_role", "schema": s, "role": role, "sorte": "structure", "doc": ROLES_HORS_AST.get(role, "")})
    for role, doc in ROLES_RENVOI.items():
        operations.append({"op": "declarer_role", "schema": s, "role": role, "sorte": "renvoi", "doc": doc})
    for role, plus_grand in sorted((rangs or {}).items()):
        for rang in range(1, plus_grand + 1):
            operations.append({"op": "declarer_role", "schema": s, "role": f"{role}#{rang}", "sorte": "structure", "base": role,
                               "rang": rang})
    for calque, contenus in CONTENANCE.items():
        operations.append({"op": "declarer_regle", "schema": s, "regle": "contient", "type": calque, "contenus": contenus})
    for nom, roles in sorted(parties_du_schema().items()):
        for role, ordonne in sorted(roles.items()):
            operations.append({"op": "declarer_regle", "schema": s, "regle": "partie", "type": nom, "role": role,
                               "nombre": "ordonné" if ordonne else "une au plus", "vers": FAMILLE_VISEE.get(role, "tout")})
    for regle in REGLES_DE_RESOLUTION:
        operations.append({"op": "declarer_regle", "schema": s, **regle})
    return operations


@dataclass
class Schema:
    """Le schéma relu depuis ses opérations : ce que l'analyseur et le vérificateur consultent.

    À quoi ça sert : les règles de portée de Python ne sont pas écrites dans le code de la résolution mais lues ici (F4 : les règles sont
    des données). Changer la règle `invisible_depuis_l_interieur` dans les opérations change ce que la résolution fait.

    Exemple : `Schema.depuis(operations_du_schema()).invisibles` → {« classe »}.
    """

    types: dict[str, dict] = field(default_factory=dict)
    roles: dict[str, dict] = field(default_factory=dict)
    contient: dict[str, set[str]] = field(default_factory=dict)
    parties: dict[str, dict[str, dict]] = field(default_factory=dict)
    portees: set[str] = field(default_factory=set)
    fonctionnelles: set[str] = field(default_factory=set)
    invisibles: set[str] = field(default_factory=set)
    evalue_dans_l_englobant: dict[str, set[str]] = field(default_factory=dict)
    lie_dans_l_englobant: dict[str, str] = field(default_factory=dict)
    implicites: dict[str, set[str]] = field(default_factory=dict)
    arret: str = "fichier"

    @classmethod
    def depuis(cls, operations: list[dict]) -> "Schema":
        """Relit les opérations `declarer_*` (les autres sont ignorées)."""
        schema = cls()
        for o in operations:
            if o["op"] == "declarer_type":
                schema.types[o["type"]] = o
            elif o["op"] == "declarer_role":
                schema.roles[o["role"]] = o
            elif o["op"] == "declarer_regle":
                regle = o["regle"]
                if regle == "contient":
                    schema.contient[o["type"]] = set(o["contenus"])
                elif regle == "partie":
                    schema.parties.setdefault(o["type"], {})[o["role"]] = o
                elif regle == "portee":
                    schema.portees |= set(o["types"])
                elif regle == "fonctionnelle":
                    schema.fonctionnelles |= set(o["types"])
                elif regle == "invisible_depuis_l_interieur":
                    schema.invisibles |= set(o["types"])
                elif regle == "evalue_dans_l_englobant":
                    schema.evalue_dans_l_englobant.setdefault(o["type"], set()).update(o["parties"])
                elif regle == "lie_dans_l_englobant":
                    schema.lie_dans_l_englobant[o["type"]] = o["depuis"]
                elif regle == "implicite":
                    schema.implicites.setdefault(o["type"], set()).update(o["noms"])
                elif regle == "arret":
                    schema.arret = o["type"]
        return schema

    def famille(self, type_: str) -> str:
        """La famille d'un type (instruction, expression, motif, structure) ; un calque est aussi accepté sous son propre nom."""
        return self.types[type_]["famille"]

    def accepte_partie(self, type_: str, role: str) -> tuple[bool, str]:
        """La partie `role` est-elle permise sur un nœud de `type_` ? Rend (oui/non, raison).

        Exemple : (« appel », « argument#2 ») → (vrai, « ») ; (« littéral », « argument#1 ») → (faux, « rôle non permis … »).
        """
        base, rang = base_du_role(role)
        regle = self.parties.get(type_, {}).get(base)
        if regle is None:
            return False, f"rôle {base!r} non permis sur {type_!r}"
        if rang is not None and regle["nombre"] != "ordonné":
            return False, f"rôle {base!r} non ordonné sur {type_!r} mais rangé ({role})"
        if rang is None and regle["nombre"] == "ordonné":
            return False, f"rôle {base!r} ordonné sur {type_!r} mais sans rang"
        if role not in self.roles:
            return False, f"rôle {role!r} non déclaré"
        return True, ""

    def vise_bien(self, type_: str, role: str, type_cible: str) -> bool:
        """La cible d'une partie est-elle de la famille que la règle demande ?

        Exemple : (« appel », « fonction », « nom ») → vrai ; (« si », « corps#1 », « littéral ») → faux (le corps est fait d'instructions).
        """
        regle = self.parties[type_][base_du_role(role)[0]]
        voulu = regle["vers"]
        if voulu == "tout":
            return True
        famille = self.famille(type_cible)
        # une fonction, une classe sont des instructions ; une lambda, une compréhension sont des expressions ; un nom est une expression
        return famille == voulu

    def contient_type(self, type_calque: str, type_membre: str) -> bool:
        """Un calque de `type_calque` peut-il contenir un nœud de `type_membre` ? (règle `contient`, par type ou par famille ; une
        famille ne donne que ses types de sorte `nœud` : un calque contenu se nomme — sinon la famille `structure` laisserait ranger un
        dossier, un fichier ou le projet dans une fonction, takalaya D79)"""
        permis = self.contient.get(type_calque, set())
        par_famille = self.famille(type_membre) in permis and self.types[type_membre].get("sorte") == "nœud"
        return type_membre in permis or par_famille
