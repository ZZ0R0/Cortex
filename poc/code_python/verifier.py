"""Les vérifications des opérations : contre le schéma (V3 F4), et la portée contre le code que Python compile lui-même.

À quoi ça sert :
1. **Le schéma** : takalaya V3 refusera une écriture qui viole une règle du schéma (`SchemaError::RoleNotAllowed`). Ce module rejoue
   cette vérification sur les opérations : chaque type et chaque rôle déclarés, chaque partie permise sur son type, vers la bonne
   famille, chaque nœud dans un calque qui peut le contenir. Une violation = un défaut de l'analyseur ou du schéma.
2. **La portée** : l'analyseur résout chaque nom par ses propres règles (portee.py). Python, en compilant le fichier, décide aussi où
   vit chaque nom : `LOAD_FAST` (local), `LOAD_DEREF` (variable d'une fonction englobante, ou locale capturée), `LOAD_GLOBAL` (fichier
   ou natif, lu depuis une fonction), `LOAD_NAME` (fichier ou classe, lu depuis leur propre corps). Pour chaque occurrence résolue, on
   vérifie que la famille d'instruction que Python a émise pour ce nom, dans ce code, est celle qu'implique la résolution.

Exemple : dans `class C: a = 1; b = [a for _ in range(2)]`, l'analyseur résout le `a` de la compréhension vers le fichier (la classe
est sautée) ; Python a émis `LOAD_GLOBAL a` : accord. S'il l'avait résolu vers le `a` de la classe, la famille attendue (NAME dans le
code de C) ne correspondrait pas au code de la compréhension : désaccord compté.
"""

from __future__ import annotations

import argparse
import dis
import json
import types as types_python
from collections import Counter, defaultdict
from pathlib import Path

from code_python.operations import Index, base_du_role, lire_dossier
from code_python.schema import Schema

CODES_PROPRES = {"fichier", "classe", "fonction", "lambda"}       # + la compréhension de sorte « générateur »
FONCTIONNELS = {"fonction", "lambda", "compréhension"}


def verifier_schema(operations: list[dict]) -> list[str]:
    """Les violations du schéma dans une liste d'opérations (vide = tout est conforme).

    Exemple : une partie `argument#1` sur un `littéral` → « nœud 12 (littéral) : rôle 'argument' non permis sur 'littéral' ».
    """
    schema = Schema.depuis(operations)
    types: dict[int, str] = {}
    violations: list[str] = []
    liens_de_structure: list[dict] = []
    for o in operations:
        nature = o["op"]
        if nature == "creer_calque":
            if o["type"] not in schema.types or schema.types[o["type"]]["sorte"] != "calque":
                violations.append(f"calque {o['id']} : type {o['type']!r} non déclaré comme calque")
            elif o.get("parent") is not None and not schema.contient_type(types.get(o["parent"], "?"), o["type"]):
                violations.append(f"calque {o['id']} ({o['type']}) : non permis dans un calque {types.get(o['parent'])!r}")
            types[o["id"]] = o["type"]
        elif nature == "creer_noeud":
            if o["type"] not in schema.types:
                violations.append(f"nœud {o['id']} : type {o['type']!r} non déclaré")
                continue
            if not schema.contient_type(types.get(o["calque"], "?"), o["type"]):
                violations.append(f"nœud {o['id']} ({o['type']}) : non permis dans un calque {types.get(o['calque'])!r}")
            types[o["id"]] = o["type"]
            for role, cible in o.get("parties", []):
                violations += verifier_partie(schema, o["id"], o["type"], role, types.get(cible))
        elif nature == "lier":
            liens_de_structure.append(o)
        elif nature == "denoter" and types.get(o["calque"]) not in {t for t, d in schema.types.items() if d["sorte"] == "calque"}:
            violations.append(f"dénotation de {o['etiquette']!r} dans {o['calque']}, qui n'est pas un calque")
    for o in liens_de_structure:
        role = o["role"]
        if role not in schema.roles:
            violations.append(f"lien {o['de']} → {o['vers']} : rôle {role!r} non déclaré")
        elif schema.roles[role]["sorte"] == "structure":
            violations += verifier_partie(schema, o["de"], types.get(o["de"], "?"), role, types.get(o["vers"]))
        elif o["vers"] not in types:
            violations.append(f"renvoi {o['de']} —{role}→ {o['vers']} : cible inexistante")
    return violations


def verifier_partie(schema: Schema, noeud: int, type_: str, role: str, type_cible: str | None) -> list[str]:
    """Une partie `role` d'un nœud de `type_` vers un nœud de `type_cible` : permise ? vers la bonne famille ?"""
    if type_cible is None:
        return [f"nœud {noeud} ({type_}) : partie {role} vers un nœud non créé avant lui"]
    permis, raison = schema.accepte_partie(type_, role)
    if not permis:
        return [f"nœud {noeud} ({type_}) : {raison}"]
    if not schema.vise_bien(type_, role, type_cible):
        voulu = schema.parties[type_][base_du_role(role)[0]]["vers"]
        return [f"nœud {noeud} ({type_}) : partie {role} vers un {type_cible!r}, famille {schema.famille(type_cible)!r} ≠ {voulu!r}"]
    return []


# --- la portée contre le bytecode ---

def famille_d_instruction(nom_op: str) -> str | None:
    if nom_op in ("LOAD_NAME", "STORE_NAME", "DELETE_NAME"):
        return "NAME"
    if "GLOBAL" in nom_op:
        return "GLOBAL"
    if "DEREF" in nom_op or nom_op in ("MAKE_CELL", "LOAD_CLOSURE"):
        return "DEREF"
    if "FAST" in nom_op:
        return "FAST"
    return None


def codes_du_fichier(source: bytes, chemin: str) -> dict[tuple[str, int], list[types_python.CodeType]]:
    """Tous les objets code d'un fichier compilé, rangés par (nom qualifié, première ligne)."""
    racine = compile(source, chemin, "exec", dont_inherit=True)
    codes: dict[tuple[str, int], list] = defaultdict(list)
    pile = [racine]
    while pile:
        code = pile.pop()
        codes[(code.co_qualname, code.co_firstlineno)].append(code)
        pile += [k for k in code.co_consts if isinstance(k, types_python.CodeType)]
    for liste in codes.values():
        liste.sort(key=position_du_code)       # deux lambdas ou deux générateurs sur la même ligne : dans l'ordre écrit
    return codes


def position_du_code(code: types_python.CodeType) -> tuple[int, int]:
    """La première position (ligne, colonne) que touche un objet code : l'ordre d'écriture de deux codes de la même ligne."""
    prologue = {"RESUME", "RETURN_GENERATOR", "POP_TOP", "COPY_FREE_VARS", "MAKE_CELL", "NOP"}
    positions = [(i.positions.lineno, i.positions.col_offset) for i in dis.get_instructions(code)
                 if i.opname not in prologue and i.positions and i.positions.lineno is not None and i.positions.col_offset is not None]
    return min(positions) if positions else (code.co_firstlineno, 0)


def instructions(code: types_python.CodeType) -> tuple[dict[str, set[str]], dict[tuple, set[str]]]:
    """Les familles d'instructions (FAST, DEREF, GLOBAL, NAME) de ce code : par nom, et par (nom, position exacte de l'instruction).

    Une instruction qui lit un `ast.Name` porte la position de ce nom (ligne, colonne en octets, ligne et colonne de fin) ; une
    super-instruction (`LOAD_FAST_LOAD_FAST`) porte une seule position pour deux noms : pour ceux-là, seul le contrôle par nom vaut.
    """
    par_nom: dict[str, set[str]] = defaultdict(set)
    par_position: dict[tuple, set[str]] = defaultdict(set)
    for instruction in dis.get_instructions(code):
        famille = famille_d_instruction(instruction.opname)
        if famille is None:
            continue
        noms = instruction.argval if isinstance(instruction.argval, tuple) else (instruction.argval,)
        for nom in noms:
            if isinstance(nom, str):
                par_nom[nom].add(famille)
                if len(noms) == 1 and instruction.positions is not None and instruction.positions.lineno is not None:
                    p = instruction.positions
                    par_position[(nom, p.lineno, p.col_offset, p.end_lineno, p.end_col_offset)].add(famille)
    return par_nom, par_position


class VerificationDePortee:
    """La vérification d'un fichier : chaque occurrence résolue comparée aux instructions que Python émet pour ce nom.

    Exemple : `VerificationDePortee(index, fichier).desaccords` → [] quand toutes les résolutions sont confirmées par le bytecode.
    """

    def __init__(self, index: Index, fichier: int):
        self.index = index
        self.fichier = fichier
        source = index.textes[fichier]
        self.codes = codes_du_fichier(source, index.attributs[fichier]["chemin"])
        self.code_de: dict[int, types_python.CodeType | None] = {}
        self.familles: dict[int, dict[str, set[str]]] = {}
        self.familles_par_position: dict[int, dict[tuple, set[str]]] = {}
        self.parent: dict[int, tuple[str, int]] = {}
        for noeud, parties in index.parties.items():
            for role, partie in parties:
                self.parent[partie] = (role, noeud)
        self.annotations_differees = self.a_le_futur_des_annotations()
        self.verifiees = 0
        self.par_position = 0
        self.ignorees: Counter = Counter()
        self.desaccords: list[str] = []
        self.associer_les_codes()
        self.verifier()

    def a_le_futur_des_annotations(self) -> bool:
        idx = self.index
        for noeud, type_ in idx.types.items():
            if type_ == "import_depuis" and idx.attributs[noeud].get("module") == "__future__" and idx.fichier_de(noeud) == self.fichier:
                if any(idx.attributs[p].get("nom") == "annotations" for _, p in idx.parties.get(noeud, [])):
                    return True
        return False

    def a_un_code_propre(self, calque: int) -> bool:
        type_ = self.index.types[calque]
        return type_ in CODES_PROPRES or (type_ == "compréhension" and self.index.attributs[calque].get("sorte") == "générateur")

    def qualifie(self, calque: int) -> str:
        """Le nom qualifié Python d'un calque à code propre (`co_qualname`) : « f.<locals>.g », « C.m », « <genexpr> »."""
        idx = self.index
        nom = idx.noms_de_calque[calque]
        parent = idx.calque_de[calque]
        while idx.types[parent] == "compréhension" and not self.a_un_code_propre(parent):
            parent = idx.calque_de[parent]
        if idx.types[parent] == "fichier":
            return nom
        prefixe = self.qualifie(parent)
        return f"{prefixe}.<locals>.{nom}" if idx.types[parent] in ("fonction", "lambda") else f"{prefixe}.{nom}"

    def associer_les_codes(self) -> None:
        """Chaque calque à code propre ↔ son objet code (par nom qualifié et première ligne, dans l'ordre d'écriture)."""
        idx = self.index
        par_cle: dict[tuple[str, int], list[int]] = defaultdict(list)
        calques = sorted((c for c in idx.est_calque if idx.fichier_de(c) == self.fichier and self.a_un_code_propre(c)),
                         key=lambda c: idx.etendues[c][1])
        for calque in calques:
            if idx.types[calque] == "fichier":
                self.code_de[calque] = self.codes[("<module>", 1)][0] if ("<module>", 1) in self.codes else \
                    next(c[0] for k, c in self.codes.items() if k[0] == "<module>")
                continue
            par_cle[(self.qualifie(calque), idx.etendues[calque][3])].append(calque)
        for cle, liste in par_cle.items():
            codes = self.codes.get(cle, [])
            for i, calque in enumerate(liste):
                self.code_de[calque] = codes[i] if i < len(codes) else None
        for calque, code in self.code_de.items():
            if code is not None:
                self.familles[calque], self.familles_par_position[calque] = instructions(code)

    def calque_de_code(self, calque: int) -> int:
        """Le calque dont le code contient celui-ci (une compréhension de liste est mise dans le code de son englobant, PEP 709)."""
        while not self.a_un_code_propre(calque):
            calque = self.index.calque_de[calque]
        return calque

    def maison(self, symbole: int) -> int | None:
        """Le calque où un symbole est dénoté (sa portée) : le calque du nœud ; pour une fonction ou une classe, son calque parent."""
        idx = self.index
        if idx.types.get(symbole) in ("natif",):
            return None
        if symbole in idx.est_calque and idx.types[symbole] in ("fonction", "classe"):
            return idx.calque_de[symbole]
        return idx.calque_de.get(symbole)

    def sous_une_annotation_non_evaluee(self, noeud: int) -> bool:
        """L'occurrence est-elle dans une annotation que Python ne compile pas (annotations différées, ou annotation d'une variable
        locale de fonction) ?"""
        courant = noeud
        while courant in self.parent:
            role, parent = self.parent[courant]
            role = base_du_role(role)[0]
            if role in ("annotation", "retour"):
                if self.annotations_differees:
                    return True
                if self.index.types[parent] == "affectation_annotée" and \
                        self.index.types[self.calque_de_code(self.index.calque_de[parent])] in FONCTIONNELS:
                    return True
            courant = parent
        return False

    def attendu(self, calque_code: int, maison: int | None, nom: str, sorte: str) -> set[str]:
        """Les familles d'instructions possibles pour ce nom, lu dans le code de `calque_code`, résolu vers `maison`."""
        idx = self.index
        type_code = idx.types[calque_code]
        if sorte == "natif" or (maison is not None and idx.types[maison] == "fichier"):
            return {"GLOBAL"} if type_code in FONCTIONNELS else {"NAME", "GLOBAL"}
        code_maison = self.calque_de_code(maison)
        if code_maison == calque_code:
            if idx.types[maison] in FONCTIONNELS:
                return {"FAST", "DEREF"}
            return {"NAME"}
        if idx.types[maison] in FONCTIONNELS:
            return {"DEREF"}
        if idx.types[maison] == "classe" and nom == "__class__":
            return {"DEREF"}
        return set()          # un nom d'une classe lu depuis un autre code : impossible en Python

    def position(self, noeud: int) -> tuple[int, int, int, int]:
        """La position d'une occurrence comme Python la note : (ligne, colonne en octets, ligne de fin, colonne de fin)."""
        _, debut, fin, ligne, ligne_fin = self.index.etendues[noeud]
        source = self.index.textes[self.fichier]
        return ligne, debut - (source.rfind(b"\n", 0, debut) + 1), ligne_fin, fin - (source.rfind(b"\n", 0, fin) + 1)

    def verifier(self) -> None:
        idx = self.index
        for noeud, type_ in idx.types.items():
            if type_ != "nom" or idx.etendues.get(noeud, (None,))[0] != self.fichier:
                continue
            attributs = idx.attributs[noeud]
            nom, contexte = attributs["nom"], attributs["contexte"]
            if contexte in ("déclaration", "annotation"):
                self.ignorees[contexte] += 1          # `global x`, `x: int` sans valeur : aucune instruction
                continue
            symboles = idx.sortants.get(noeud, {}).get("référence", [])
            if not symboles:
                self.ignorees["non résolu"] += 1
                continue
            if self.sous_une_annotation_non_evaluee(noeud):
                self.ignorees["annotation non compilée"] += 1
                continue
            calque_code = self.calque_de_code(idx.calque_de[noeud])
            familles = self.familles.get(calque_code)
            if familles is None:
                self.ignorees["code non associé"] += 1
                continue
            symbole = symboles[0]
            sorte = "natif" if idx.types[symbole] == "natif" else "symbole"
            if idx.types[symbole] == "variable" and idx.attributs[symbole].get("implicite"):
                if nom == "__class__":
                    sorte = "symbole"
                else:
                    self.ignorees["implicite"] += 1
                    continue
            maison = self.maison(symbole) if sorte == "symbole" else None
            if nom == "__class__" and idx.types[symbole] == "classe":
                maison = symbole
            attendu = self.attendu(calque_code, maison, nom, sorte)
            if contexte == "paramètre":
                code = self.code_de[calque_code]
                ok = nom in code.co_varnames or nom in code.co_cellvars
            else:
                position = self.position(noeud)
                exactes = self.familles_par_position[calque_code].get((nom, *position))
                if exactes is not None:
                    self.par_position += 1
                    ok = bool(attendu & exactes)
                else:
                    ok = bool(attendu & familles.get(nom, set()))
            self.verifiees += 1
            if not ok:
                ligne = idx.etendues[noeud][3]
                self.desaccords.append(f"{idx.attributs[self.fichier]['chemin']}:{ligne} {nom!r} ({contexte}) dans "
                                       f"{idx.noms_de_calque[calque_code]} : résolu vers "
                                       f"{idx.types[symbole]} de {idx.noms_de_calque.get(maison, '-') if maison else 'natifs'}, "
                                       f"attendu {sorted(attendu)}, Python a {sorted(familles.get(nom, set()))}")


def main() -> None:
    parser = argparse.ArgumentParser(description="vérifie les opérations : schéma, puis portée contre le bytecode")
    parser.add_argument("dossier", type=Path, help="le dossier d'un projet analysé (data/code_python/cortex-poc)")
    arguments = parser.parse_args()
    operations = lire_dossier(arguments.dossier)
    violations = verifier_schema(operations)
    print(json.dumps({"operations": len(operations), "violations_du_schema": len(violations)}, ensure_ascii=False))
    for v in violations[:20]:
        print("  ", v)
    index = Index(operations)
    total, exactes, ignorees, desaccords = 0, 0, Counter(), []
    for fichier in sorted(c for c, t in index.types.items() if t == "fichier"):
        v = VerificationDePortee(index, fichier)
        total += v.verifiees
        exactes += v.par_position
        ignorees += v.ignorees
        desaccords += v.desaccords
    print(json.dumps({"occurrences_verifiees": total, "dont_par_position_exacte": exactes, "desaccords": len(desaccords),
                      "ignorees": dict(ignorees)}, ensure_ascii=False))
    for d in desaccords[:40]:
        print("  ", d)


if __name__ == "__main__":
    main()
