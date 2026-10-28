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
import os
import re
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
    "commentaire": ("mise_en_forme", "un commentaire `# …` seul sur sa ligne (lu par tokenize) : un élément du bloc où il est écrit (corps, "
                                     "sinon, finalement), à son rang ; dans une expression écrite sur plusieurs lignes, une partie "
                                     "`commentaire#k` du plus petit nœud qui le contient (qu'aucun gabarit n'écrit)"),
    "commentaire_de_fin": ("mise_en_forme", "un commentaire en fin de ligne (`x = 1  # un`) : l'élément du bloc qui suit l'instruction de "
                                            "cette ligne ; sur la ligne d'un en-tête (`if x:  # un`), le premier élément du bloc qu'il ouvre"),
    "ligne_vide": ("mise_en_forme", "une suite de lignes vides entre deux éléments d'un bloc (attribut `lignes`, et `texte` si elles portent "
                                    "des blancs) ; son étendue est son texte (les sauts de ligne et les blancs, takalaya D107) ; `lignes: 0` avant une "
                                    "définition dit « pas de ligne vide ici » quand le style en mettrait une"),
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
    "commentaire": "un commentaire contenu dans une expression écrite sur plusieurs lignes (les autres sont des éléments du bloc)",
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


# Les familles visées par chaque partie (règle `partie`) ; « tout » quand la partie peut viser n'importe quel nœud ; un bloc (corps, sinon,
# finalement) contient des instructions et des nœuds de mise en forme (commentaires, lignes vides : PLAN-AGENT §11.7)
BLOC = ["instruction", "mise_en_forme"]
FAMILLE_VISEE = {"corps": BLOC, "sinon": BLOC, "finalement": BLOC, "valeur": "expression",
                 "cible": "expression", "condition": "expression", "argument": "expression", "fonction": "expression",
                 "base": "expression", "décorateur": "expression", "retour": "expression", "annotation": "expression",
                 "défaut": "expression", "élément": "tout", "clé": "expression", "source": "expression", "filtre": "expression",
                 "gauche": "expression", "droite": "expression", "opérande": "expression", "comparé": "expression",
                 "objet": "expression", "indice": "expression", "alors": "expression", "autrement": "expression",
                 "exception": "expression", "cause": "expression", "message": "expression", "type_exception": "expression",
                 "sujet": "expression", "garde": "expression", "début": "expression", "fin": "expression", "pas": "expression",
                 "partie": "expression", "format": "expression", "contexte": "expression", "classe_motif": "expression",
                 "motif": "motif", "motif_nommé": "motif", "nom": "expression", "commentaire": "mise_en_forme", "membre": "tout",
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
    "fichier": ["instruction", "expression", "structure", "motif", "mise_en_forme", "classe", "fonction", "lambda", "compréhension"],
    "classe": ["instruction", "expression", "structure", "motif", "mise_en_forme", "classe", "fonction", "lambda", "compréhension"],
    "fonction": ["instruction", "expression", "structure", "motif", "mise_en_forme", "classe", "fonction", "lambda", "compréhension"],
    "lambda": ["expression", "structure", "mise_en_forme", "lambda", "compréhension"],
    "compréhension": ["expression", "structure", "mise_en_forme", "lambda", "compréhension"],
}


# Les gabarits de rendu (takalaya D87, D88) : comment s'écrit un nœud de chaque type à partir de ses parties, en données — le moteur
# de takalaya ne connaît pas Python. Les choix d'écriture sont ceux d'`ast.unparse` (Python 3.13) : mêmes espaces, mêmes priorités
# (`_Precedence` : NAMED_EXPR 1, TUPLE 2, YIELD 3, TEST 4, OR 5, AND 6, NOT 7, CMP 8, BOR 9, BXOR 10, BAND 11, SHIFT 12, ARITH 13,
# TERM 14, FACTOR 15, POWER 16, AWAIT 17, ATOM 18), `elif` pour un `si` seul dans un `sinon`. Un littéral s'écrit par son texte
# (`attribut:texte`, tel qu'écrit dans la source), pas par sa valeur. Les commentaires et les lignes vides sont des éléments du bloc
# (PLAN-AGENT §11.7) : `commentaire` écrit `\n# …` à l'indentation du bloc (ou à sa `colonne`), `commentaire_de_fin` écrit `  # …` après
# l'élément qui le précède, `ligne_vide` écrit ses sauts de ligne. Une définition (`def`, `class`) met devant elle les lignes vides du
# style (`STYLES`) quand l'élément qui la précède n'est ni une ligne vide ni un commentaire (takalaya D106 : `{?←~ligne_vide}`) ; les
# commentaires d'une expression sur plusieurs lignes (des parties `commentaire#k`) ne sont nommés par aucun gabarit.
# Exemple : `paramètre` écrit `strict: bool=False` ; `opération_binaire` écrit `(a + b) * c` (la priorité de `+` est 13, le contexte
# de l'opérande gauche de `*` 14 : parenthèses).
_OPERANDES_BINAIRES = "+=13 -=13 *=14 @=14 /=14 %=14 //=14 <<=12 >>=12 |=9 ^=10 &=11 **=16"


def _coupee(ouvrant: str, une_ligne: str, eclatee: str, alignee: str, fermant: str, sur_une_ligne: tuple[str, str] | None = None) -> str:
    """Les formes d'une liste entre parenthèses (PLAN-AGENT §11.12, takalaya D127), en données : sur une ligne si elle tient dans la
    largeur du style (`{largeur}`) ; sinon coupée selon la `coupure` du style (`gabarits_du_style` garde l'une des deux) :
    - `accrochée` : le contenu sur une ligne à lui, un pas plus loin, s'il tient ; sinon un élément par ligne, une virgule après le
      dernier — `f(\n    a, b\n)`, `f(\n    a,\n    b,\n)` ;
    - `alignée` : les éléments à la suite, ceux qui ne tiennent plus continuent sous le premier — `f(a, b,\n  c)`.
    `sur_une_ligne` : l'ouvrant et le fermant de la forme sur une ligne s'ils diffèrent (`from m import a, b` sans parenthèses).

    Exemple : `_coupee("(", "{argument*, }", "{argument¶    ¶,},", "{argument⇥, }", ")")`.
    """
    o1, f1 = sur_une_ligne or (ouvrant, fermant)
    accrochee = (r"{?≤{largeur}}" + ouvrant + r"\n    " + une_ligne + r"\n" + fermant + r"{:}" + ouvrant + eclatee + r"\n" + fermant
                 + r"{;}")
    return (r"{?≤{largeur}}" + o1 + une_ligne + f1 + r"{:}⟦accrochée⟧" + accrochee + r"⟦alignée⟧" + ouvrant + r"{⇤}" + alignee + fermant
            + r"⟦fin⟧{;}")


def sans_coupure(gabarit: str) -> str:
    """Le gabarit sans ses conditions de largeur (takalaya D131) : de `{?≤L}A{:}B{;}`, il ne garde que A — la forme sur une ligne, pour un
    module de takalaya d'avant D131 (qui refuse `≤`, `¶`, `⇥`, `{⇤}`).

    Exemple : `sans_coupure("f{?≤79+}(a){:}({⇤}{a⇥, }){;}")` → `f(a)`.
    """
    sortie, i = [], 0
    while i < len(gabarit):
        if gabarit.startswith("{?≤", i):
            fin_condition = gabarit.index("}", i)
            j, profondeur, alors = fin_condition + 1, 0, None
            while j < len(gabarit):
                if gabarit.startswith("\\", j):
                    j += 2
                    continue
                if gabarit.startswith("{?", j):
                    profondeur += 1
                elif gabarit.startswith("{;}", j):
                    if profondeur == 0:
                        break
                    profondeur -= 1
                elif gabarit.startswith("{:}", j) and profondeur == 0 and alors is None:
                    alors = gabarit[fin_condition + 1:j]
                j += 1
            sortie.append(sans_coupure(alors if alors is not None else gabarit[fin_condition + 1:j]))
            i = j + 3
            continue
        if gabarit.startswith("\\", i):
            sortie.append(gabarit[i:i + 2])
            i += 2
            continue
        sortie.append(gabarit[i])
        i += 1
    return "".join(sortie)


_ARGUMENTS = r"{argument*, }{?argument&mot_clé}, {;}{mot_clé*, }"
_ARGUMENTS_ECLATES = r"{argument¶    ¶,}{?argument&mot_clé},{;}{mot_clé¶    ¶,},"
_ARGUMENTS_ALIGNES = r"{argument⇥, }{?argument&mot_clé}, {;}{mot_clé⇥, }"
GABARITS: dict[str, str] = {
    # les calques
    "fichier": r"{corps»module*}{?!attribut:sans_saut_final}\N{;}",
    "fonction": r"{@4}{lignes_avant}{décorateur%\n@{.}}\n{?attribut:asynchrone=True}async {;}def {nom}{?paramètre}"
                + _coupee("(", "{paramètre*, }", "{paramètre¶    ¶,},", "{paramètre⇥, }", ")") + r"{:}(){;}[ -> {retour}]:{corps/    }",
    "classe": r"{@4}{lignes_avant}{décorateur%\n@{.}}\nclass {nom}{?base|mot_clé}({base*, }{?base&mot_clé}, {;}{mot_clé*, })"
              r"{:}{?attribut:parenthèses=True}(){;}{;}:{corps/    }",
    "lambda": r"{@4}{#4}lambda[ {paramètre*, }]: {valeur@4}",
    "compréhension": r"{@4}{?attribut:sorte=liste}\[{élément}{clause*}\]{;}{?attribut:sorte=ensemble}\{{élément}{clause*}\}{;}"
                     r"{?attribut:sorte=générateur}({élément}{clause*}){;}{?attribut:sorte=dictionnaire}\{{clé}: {valeur}{clause*}\}{;}",
    "projet": r"{$}", "dossier": r"{$}", "natifs": r"{$}", "externes": r"{$}",
    # les instructions (chacune commence par `\n` : un saut de ligne et l'indentation du bloc)
    "renvoi": r"{@4}\nreturn[ {valeur}]",
    "suppression": r"{@4}\ndel {cible*, }",
    "affectation": r"{@4}\n{cible%{.@2} = }{valeur}",
    "affectation_augmentée": r"{@4}\n{cible} {attribut:opérateur}= {valeur}",
    "affectation_annotée": r"{@4}\n{?attribut:simple=0&cible~nom}({cible}){:}{cible}{;}: {annotation}[ = {valeur}]",
    "boucle_pour": r"{@4}\n{?attribut:asynchrone=True}async {;}for {cible@2} in {source}:{corps/    }[\nelse:{sinon/    }]",
    "boucle_tant_que": r"{@4}\nwhile {condition}:{corps/    }[\nelse:{sinon/    }]",
    "si": r"{@4}\n{?»elif}elif{:}if{;} {condition}:{corps/    }{?sinon~si&!attribut:sinon_bloc}{sinon»elif*}{:}[\nelse:{sinon/    }]{;}",
    "avec": r"{@4}\n{?attribut:asynchrone=True}async {;}with {élément*, }:{corps/    }",
    "élément_avec": r"{@4}{contexte}[ as {cible}]",
    "filtrage": r"{@4}\nmatch {sujet}:{cas/    }",
    "cas": r"{@4}\ncase {motif}[ if {garde}]:{corps/    }",
    "lever": r"{@4}\nraise[ {exception}[ from {cause}]]",
    "essai": r"{@4}\ntry:{corps/    }{?attribut:étoile=True}{gestionnaire»étoile*}{:}{gestionnaire*}{;}[\nelse:{sinon/    }]"
             r"[\nfinally:{finalement/    }]",
    "gestionnaire": r"{@4}\nexcept{?»étoile}*{;}[ {type_exception}][ as {nom}]:{corps/    }",
    "assertion": r"{@4}\nassert {condition}[, {message}]",
    "import": r"{@4}\nimport {importé*, }",
    "import_depuis": r"{@4}\nfrom {attribut:niveau×.}{attribut:module} import {?attribut:parenthèses=True}"
                     + _coupee("(", "{importé*, }", "{importé¶    ¶,},", "{importé⇥, }", ")") + r"{:}"
                     + r"{?#importé=1}{importé*, }{:}"   # un seul nom (`*` compris) : jamais entre parenthèses ajoutées
                     + _coupee("(", "{importé*, }", "{importé¶    ¶,},", "{importé⇥, }", ")", sur_une_ligne=("", "")) + r"{;}{;}",
    "nom_importé": r"{attribut:nom}[ as {attribut:alias}]",
    "déclaration_globale": r"\nglobal {nom*, }",
    "déclaration_nonlocale": r"\nnonlocal {nom*, }",
    "instruction_expression": r"{@4}\n{valeur@3}",
    "passer": r"\npass", "interrompre": r"\nbreak", "continuer": r"\ncontinue",
    "alias_de_type": r"{@4}\ntype {cible} = {valeur}",
    # les expressions
    "opération_booléenne": r"{?attribut:opérateur=and}{#6}{opérande@#+* and }{:}{#5}{opérande@#+* or }{;}",
    "affectation_expression": r"{#1}{cible@18} := {valeur@18}",
    "opération_binaire": r"{#attribut:opérateur " + _OPERANDES_BINAIRES + r"}{?attribut:opérateur=**}{gauche@#+1} ** {droite@#}"
                         r"{:}{gauche@#} {attribut:opérateur} {droite@#+1}{;}",
    "opération_unaire": r"{#attribut:opérateur not=7 ~=15 +=15 -=15}{attribut:opérateur}{?attribut:opérateur=not} {;}{opérande@#}",
    "expression_conditionnelle": r"{#4}{alors@5} if {condition@5} else {autrement@4}",
    "dictionnaire": r"{@4}\{{valeur%{?clé#.}{clé#.}: {.}{:}**{.@9}{;}%, }\}",
    "ensemble": r"{@4}{?élément}\{{élément*, }\}{:}\{*()\}{;}",
    "attente": r"{#17}await[ {valeur@18}]",
    "produire": r"{#3}yield[ {valeur@18}]",
    "produire_depuis": r"{#3}yield from {valeur@18}",
    "comparaison": r"{#8}{gauche@9}{comparé% {attribut:opérateurs#.} {.@9}}",
    "appel": r"{@4}{fonction@18}{?#argument=1&!mot_clé&argument.attribut:parenthèses_de_l_appel=True}{argument}{:}{?argument|mot_clé}"
             + _coupee("(", _ARGUMENTS, _ARGUMENTS_ECLATES, _ARGUMENTS_ALIGNES, ")") + r"{:}(){;}{;}",
    "argument_nommé": r"{@4}{?attribut:nom}{attribut:nom}={valeur}{:}**{valeur}{;}",
    # une f-string (PLAN-AGENT §11.11) : ses morceaux bruts (`texte_fstring` d'un littéral, `avant` / `après` d'une valeur formatée),
    # les blancs, le `=` et les parenthèses d'une valeur formatée ; une valeur qui commence par `{` (un dictionnaire) prend un blanc
    # devant elle (sinon `{{` est une accolade échappée) ; un `lambda` et un `:=` entre parenthèses (leur `:` ouvrirait le format)
    "valeur_formatée": r"{?attribut:avant}{attribut:avant}{;}\{{?attribut:ouverture}{attribut:ouverture}{:}"
                       r"{?valeur~dictionnaire|valeur~ensemble|valeur.attribut:sorte=dictionnaire|valeur.attribut:sorte=ensemble} {;}{;}"
                       r"{?attribut:entre_parenthèses=True}({valeur@0}){:}{?valeur~lambda|valeur~affectation_expression}{valeur@5}{:}"
                       r"{valeur@2}{;}{;}{?attribut:après_valeur}{attribut:après_valeur}{;}{?!attribut:conversion_implicite}"
                       r"{?attribut:conversion=114}!r{;}{?attribut:conversion=115}!s{;}{?attribut:conversion=97}!a{;}{;}"
                       r"[:{format}]\}{?attribut:après}{attribut:après}{;}",
    "chaîne_formatée": r"{?attribut:multiligne=True}({attribut:préfixe}{attribut:guillemet}{partie*}{?attribut:guillemet_fin}"
                       r"{attribut:guillemet_fin}{:}{attribut:guillemet}{;}){:}{attribut:préfixe}{attribut:guillemet}{partie*}"
                       r"{?attribut:guillemet_fin}{attribut:guillemet_fin}{:}{attribut:guillemet}{;}{;}",
    "littéral": r"{?attribut:texte_fstring_vide=True}{:}{?attribut:texte_fstring}{attribut:texte_fstring}{:}{?attribut:multiligne=True}"
                r"({attribut:texte}){:}{attribut:texte}{;}{;}{;}",
    "attribut": r"{objet@18}{?objet~littéral&objet.attribut:sorte=int} {;}.{attribut:nom}",
    "accès_indicé": r"{@4}{objet@18}\[{indice»indice}\]",
    "étoilé": r"*{valeur@9}",
    "nom": r"{attribut:texte|attribut:nom}",
    "liste": r"{@4}{?élément}" + _coupee(r"\[", "{élément*, }", "{élément¶    ¶,},", "{élément⇥, }", r"\]") + r"{:}\[\]{;}",
    "n_uplet": r"{@4}{?attribut:parenthèses=True}({élément*, }{?#élément=1},{;}){:}{?élément&»indice}{élément*, }{?#élément=1},{;}"
               r"{:}{?élément}{#2}{élément*, }{?#élément=1},{;}{:}(){;}{;}{;}",
    "tranche": r"{@4}{début}:{fin}[:{pas}]",
    # les structures
    "paramètre": r"{@4}{?attribut:sorte=étoile}*{;}{?attribut:sorte=double_étoile}**{;}"
                 r"{?attribut:sorte=mot_clé_seul&←attribut:sorte≠mot_clé_seul&←attribut:sorte≠étoile}*, {;}"
                 r"{nom}[: {annotation}][={défaut}]{?attribut:sorte=positionnel_seul&→attribut:sorte≠positionnel_seul}, /{;}",
    "clause_pour": r"{?attribut:asynchrone=True} async for {:} for {;}{cible@2} in {source@5}{filtre% if {.@5}}",
    "commentaire": r"{?attribut:retrait}\N{attribut:retrait}{:}{?attribut:colonne}\N{attribut:colonne× }{:}\n{;}{;}{attribut:texte}",
    "commentaire_de_fin": r"{?attribut:retrait}{attribut:retrait}{:}{?attribut:espaces}{attribut:espaces× }{:}  {;}{;}{attribut:texte}",
    "ligne_vide": r"{?attribut:texte}{attribut:texte}{:}{attribut:lignes×" + "\n" + r"}{;}",
    "variable": r"{attribut:nom}", "natif": r"{attribut:nom}", "module_externe": r"{attribut:nom}", "membre_externe": r"{attribut:nom}",
    # les motifs de `match`
    "motif_valeur": r"{valeur}",
    "motif_singleton": r"{?attribut:valeur}{attribut:valeur}{:}None{;}",
    "motif_séquence": r"\[{motif*, }\]",
    "motif_dictionnaire": r"\{{motif%{clé#.}: {.}%, }{?motif&nom}, {;}[**{nom}]\}",
    "motif_classe": r"{classe_motif@18}({motif*, }{?motif&motif_nommé}, {;}{motif_nommé%{attribut:attributs_nommés#.}={.}%, })",
    "motif_étoile": r"*{?nom}{nom}{:}_{;}",
    "motif_capture": r"{?!nom}_{:}{?!motif}{nom}{:}{#4}{motif@9} as {nom}{;}{;}",
    "motif_ou": r"{#9}{motif@10* | }",
}


# Les styles d'écriture (PLAN-AGENT §11.8 — un choix de l'utilisateur, `🔸`) : deux jeux de données, le moteur ne change pas. Un style
# dit (1) les lignes vides qu'une définition (`def`, `class`) met devant elle quand l'élément qui la précède dans son bloc n'est ni une
# ligne vide ni un commentaire (et qu'elle n'est pas le premier élément du bloc) : `module` au premier niveau d'un fichier, `bloc`
# ailleurs ; l'analyseur ne range une `ligne_vide` devant une définition que si elle diffère de ce nombre (`ligne_vide{lignes: 0}` si
# le style en mettrait et qu'il n'y en a pas) ; (2) les gabarits qui changent. `unparse` (le défaut) suit `ast.unparse` : une ligne vide,
# `strict: bool=False` ; `pep8` : deux lignes vides au premier niveau, une dans une classe, `strict: bool = False`.
# Exemple : `def a(): …` puis, deux lignes vides plus bas, `def b(): …` au premier niveau : en `pep8`, aucun nœud `ligne_vide` entre les
# deux ; en `unparse`, `ligne_vide{lignes: 2}`.
# (3) PLAN-AGENT §11.12 (takalaya D127) : la `largeur` au-delà de laquelle un appel, une liste, des paramètres, un import NEUFS sont
# coupés (`79` : 79 colonnes ; `79+` : la plus longue ligne du fichier, au moins 79 ; None : jamais) et la `coupure` (`alignée` : les
# éléments continués sous le premier, la forme du code de poc/ ; `accrochée` : le contenu sur une ligne à lui, sinon un par ligne).
_LIGNES_AVANT = r"{?←~ligne_vide|←~commentaire|←!}{:}{?»module}" + "{module}" + r"{:}" + "{bloc}" + r"{;}{;}"
STYLES: dict[str, dict] = {
    "unparse": {"lignes_avant_définition": {"module": 1, "bloc": 1}, "largeur": "79+", "coupure": "alignée", "gabarits": {}},
    "pep8": {"lignes_avant_définition": {"module": 2, "bloc": 1}, "largeur": "79", "coupure": "alignée",
             "gabarits": {"paramètre": GABARITS["paramètre"].replace(r"[={défaut}]", r"{?annotation}[ = {défaut}]{:}[={défaut}]{;}")}},
}
STYLE_PAR_DEFAUT = os.environ.get("CORTEX_STYLE_PYTHON", "unparse")


def gabarits_du_style(style: str = STYLE_PAR_DEFAUT) -> dict[str, str]:
    """Les gabarits d'un style : ceux de `GABARITS`, les lignes vides d'avant une définition écrites selon le style, et ses gabarits propres.

    Exemple : `gabarits_du_style("pep8")["paramètre"]` écrit `strict: bool = False` ; en `unparse`, `strict: bool=False`.
    """
    regle = STYLES[style]
    lignes = regle["lignes_avant_définition"]
    avant = _LIGNES_AVANT.replace("{module}", r"\N" * lignes["module"]).replace("{bloc}", r"\N" * lignes["bloc"])
    gabarits = {nom: gabarit.replace("{lignes_avant}", avant) for nom, gabarit in GABARITS.items()}
    gabarits.update(regle["gabarits"])
    garde = 1 if regle["coupure"] == "accrochée" else 2
    largeur = regle["largeur"] or "1000000"         # None : jamais coupée (une ligne, comme avant takalaya D127)
    return {nom: re.sub(r"⟦accrochée⟧(.*?)⟦alignée⟧(.*?)⟦fin⟧", lambda m: m.group(garde), gabarit, flags=re.S).replace("{largeur}", largeur)
            for nom, gabarit in gabarits.items()}

# Les règles statiques simples de typage (PLAN-AGENT §11.5), en données : le type de la valeur d'une expression quand sa forme le dit,
# sans exécuter. Les noms de type sont ceux qu'écrit la trace d'exécution (`module.Classe`), pour comparer les deux exécuteurs.
# Exemple : le receveur de `"-".join(x)` est un littéral de sorte `str` → `builtins.str` ; celui de `[].append(x)` une `liste` →
# `builtins.list` ; `noms = sorted(…)` puis `noms.index(x)` → `builtins.list` (une seule affectation, un natif qui rend une liste).
TYPES_STATIQUES: dict[str, dict] = {
    "par_type": {"liste": "builtins.list", "dictionnaire": "builtins.dict", "ensemble": "builtins.set", "n_uplet": "builtins.tuple",
                 "chaîne_formatée": "builtins.str"},
    "littéral_par_sorte": {"str": "builtins.str", "bytes": "builtins.bytes", "int": "builtins.int", "float": "builtins.float"},
    "compréhension_par_sorte": {"liste": "builtins.list", "ensemble": "builtins.set", "dictionnaire": "builtins.dict",
                                "générateur": "builtins.generator"},
    "natifs_qui_rendent": {"str": "builtins.str", "list": "builtins.list", "dict": "builtins.dict", "set": "builtins.set",
                           "tuple": "builtins.tuple", "sorted": "builtins.list", "frozenset": "builtins.frozenset",
                           "bytes": "builtins.bytes", "int": "builtins.int", "float": "builtins.float", "repr": "builtins.str",
                           "open": "_io.TextIOWrapper", "enumerate": "builtins.enumerate", "zip": "builtins.zip"},
    "annotations": {"str": "builtins.str", "list": "builtins.list", "dict": "builtins.dict", "set": "builtins.set",
                    "tuple": "builtins.tuple", "int": "builtins.int", "float": "builtins.float", "bytes": "builtins.bytes",
                    "frozenset": "builtins.frozenset", "Path": "pathlib._local.PosixPath", "Counter": "collections.Counter"},
    "méthodes_qui_rendent": {
        "builtins.str": {m: "builtins.str" for m in ("strip", "lstrip", "rstrip", "lower", "upper", "replace", "join", "format",
                                                     "casefold", "title", "capitalize", "removeprefix", "removesuffix", "zfill")}
        | {"split": "builtins.list", "rsplit": "builtins.list", "splitlines": "builtins.list", "encode": "builtins.bytes"},
        "builtins.bytes": {"decode": "builtins.str"},
        "builtins.dict": {"items": "builtins.dict_items", "keys": "builtins.dict_keys", "values": "builtins.dict_values",
                          "copy": "builtins.dict"},
        "builtins.list": {"copy": "builtins.list"},
        "pathlib._local.PosixPath": {"read_text": "builtins.str", "read_bytes": "builtins.bytes",
                                     "with_suffix": "pathlib._local.PosixPath"},
    },
}


def roles_des_gabarits() -> list[str]:
    """Les rôles d'attribut que les gabarits nomment (`attribut:asynchrone`, `attribut:texte_fstring`…) : à déclarer avant d'écrire les
    gabarits, même si aucun nœud ne les porte (takalaya D87 vérifie chaque nom à l'écriture de la règle).

    Exemple : → [« attribut:alias », « attribut:asynchrone », …].
    """
    import re
    return sorted({m.group(0) for gabarit in gabarits_du_style().values()
                   for m in re.finditer(r"attribut:[^\s{}|»@*%/×=≠~&#.\[\]←→!]+", gabarit)})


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


_MORCEAUX_DU_SCHEMA: dict[str, tuple[list[dict], list[dict]]] = {}


def operations_du_schema(rangs: dict[str, int] | None = None, style: str = STYLE_PAR_DEFAUT) -> list[dict]:
    """Les opérations qui déclarent `schéma:python` : le schéma, ses types, ses rôles (avec les rôles de rang utilisés), ses règles.

    Exemple : `operations_du_schema({"argument": 3})` contient `{"op": "declarer_role", "role": "argument#3", "base": "argument",
    "rang": 3, …}`. `rangs` = le plus grand rang utilisé par rôle (l'analyseur le compte) ; les rôles de rang sont créés à la demande (F5).
    Ce qu'elle fait : ce qui précède et ce qui suit les rôles de rang ne dépend que du style : calculé une fois par style
    (`morceaux_du_schema`, 0,4 ms par appel, deux appels par fichier analysé), recopié (un dict neuf par opération) ; les rôles de rang
    entre les deux.
    """
    if style not in _MORCEAUX_DU_SCHEMA:
        _MORCEAUX_DU_SCHEMA[style] = morceaux_du_schema(style)
    avant, apres = _MORCEAUX_DU_SCHEMA[style]
    operations = [dict(o) for o in avant]
    for role, plus_grand in sorted((rangs or {}).items()):
        for rang in range(1, plus_grand + 1):
            operations.append({"op": "declarer_role", "schema": NOM_DU_SCHEMA, "role": f"{role}#{rang}", "sorte": "structure",
                               "base": role, "rang": rang})
    operations += [dict(o) for o in apres]
    return operations


def morceaux_du_schema(style: str) -> tuple[list[dict], list[dict]]:
    """Les opérations du schéma d'un style, sans les rôles de rang : celles d'avant (schéma, types, rôles) et celles d'après (règles)."""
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
    avant, operations = operations, []
    for calque, contenus in CONTENANCE.items():
        operations.append({"op": "declarer_regle", "schema": s, "regle": "contient", "type": calque, "contenus": contenus})
    for nom, roles in sorted(parties_du_schema().items()):
        for role, ordonne in sorted(roles.items()):
            operations.append({"op": "declarer_regle", "schema": s, "regle": "partie", "type": nom, "role": role,
                               "nombre": "ordonné" if ordonne else "une au plus", "vers": FAMILLE_VISEE.get(role, "tout")})
    for regle in REGLES_DE_RESOLUTION:
        operations.append({"op": "declarer_regle", "schema": s, **regle})
    for nom, gabarit in sorted(gabarits_du_style(style).items()):
        operations.append({"op": "declarer_regle", "schema": s, "regle": "rendu", "type": nom, "gabarit": gabarit})
    operations.append({"op": "declarer_regle", "schema": s, "regle": "lignes_avant_définition", "style": style,
                       **STYLES[style]["lignes_avant_définition"],
                       "doc": "les lignes vides qu'une définition met devant elle, au premier niveau (module) et ailleurs (bloc)"})
    return avant, operations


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
    lignes_avant_definition: dict[str, int] = field(default_factory=lambda: dict(STYLES["unparse"]["lignes_avant_définition"]))
    style: str = "unparse"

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
                elif regle == "lignes_avant_définition":
                    schema.lignes_avant_definition = {"module": o["module"], "bloc": o["bloc"]}
                    schema.style = o["style"]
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
        # une fonction, une classe sont des instructions ; une lambda, une compréhension sont des expressions ; un nom est une expression ;
        # un bloc vise plusieurs familles (instructions et mise en forme)
        return famille in voulu if isinstance(voulu, list) else famille == voulu

    def contient_type(self, type_calque: str, type_membre: str) -> bool:
        """Un calque de `type_calque` peut-il contenir un nœud de `type_membre` ? (règle `contient`, par type ou par famille ; une
        famille ne donne que ses types de sorte `nœud` : un calque contenu se nomme — sinon la famille `structure` laisserait ranger un
        dossier, un fichier ou le projet dans une fonction, takalaya D79)"""
        permis = self.contient.get(type_calque, set())
        par_famille = self.famille(type_membre) in permis and self.types[type_membre].get("sorte") == "nœud"
        return type_membre in permis or par_famille
