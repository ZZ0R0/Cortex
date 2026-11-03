"""I2 suite : les valeurs aussi À L'INTÉRIEUR des blocs, et la valeur d'un `return` encore incomplet.

À quoi ça sert : la recherche par les valeurs (`recherche_valeurs.py`) n'exécute un début de programme que quand aucun bloc n'est ouvert
(le trou suivant est une instruction du corps). Deux choses lui échappent :
1. **le corps d'une boucle en cours d'écriture** : pour `v1 = []` / `for v2 in nums:` / `v1.append(v2 * v2)` / ⟨suite du corps⟩, rien
   n'est mesuré avant que la boucle soit fermée ; ici le début est exécuté tel quel, la boucle tournant avec son corps partiel sur
   chaque entrée, et les valeurs des variables APRÈS la boucle (l'accumulateur `v1` = `[1, 4, 9]` pour `nums = [1, 2, 3]`) sont
   comparées à la sortie attendue (même proximité, même V que `recherche_valeurs`) ;
2. **un `return` dont il ne manque que des mots-clés** : `return sorted(M, key=⟨?⟩)` est évalué sans le mot-clé, `sorted(M)` ; sa
   proximité à l'attendu (MBPP 12 : 0,95 en moyenne, même contenu, deux entrées sur trois déjà dans l'ordre) devient la valeur de la
   branche, avant d'avoir choisi la clé ; `return max(M, key=⟨?⟩)` (une ligne, pas une liste de lignes : proximité 0,1) passe derrière.

Ce qu'il fait : `solveur_blocs` sous-classe le solveur de `recherche_valeurs.solveur_valeurs` ; deux réglages en plus, `dans_blocs` et
`sous_expr`. Un début exécuté dans un bloc est rendu tel quel (un bloc encore vide reçoit `pass`), suivi de `return __Cap(locals())` au
niveau du corps. Couper sur exception n'est sûr que hors d'une boucle (dans une boucle, une instruction écrite plus tard peut sortir
avant le tour qui lève) : la coupe n'est faite que dans un `if` du corps (profondeur 1, place `si.*`) ; jamais de dédoublonnage dans un
bloc (les valeurs après la boucle ne disent pas l'état à chaque tour). Une boucle `while` n'est pas exécutée avec son corps partiel
(elle ne finit presque jamais). La valeur d'un `return` incomplet ne coupe rien (un mot-clé ajouté change la valeur).

Commande (depuis `poc/`) :
    ./lancer.sh ../.venv/bin/python -m code_sachable.recherche_blocs lancer --cote test --budget 1000 --ouvriers 2
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.listes import DEBUT  # noqa: E402
from code_sachable.recherche_valeurs import AIDE, DELAI_PARTIEL, REGLAGES_DEFAUT, solveur_valeurs  # noqa: E402

PH_NOM = re.compile(r"__h\d+__")
REGLAGES_BLOCS = {"dans_blocs": True, "sous_expr": True}


def fermer_les_blocs(corps: str) -> str:
    """Un corps rendu dont le dernier bloc est encore vide (`for v1 in xs:` sans ligne dessous) reçoit `pass` à l'indentation du bloc."""
    lignes = corps.rstrip("\n").split("\n") if corps.strip() else []
    if lignes and lignes[-1].rstrip().endswith(":"):
        retrait = len(lignes[-1]) - len(lignes[-1].lstrip())
        lignes.append(" " * (retrait + 4) + "pass")
    return "\n".join(lignes) + ("\n" if lignes else "")


def sans_mots_cles_a_trou(ligne: str) -> str | None:
    """`return sorted(M, key=__h9__)` → `return sorted(M)` ; None s'il reste un trou hors d'un mot-clé (`return __h4__(M)`), ou si
    aucun trou n'a été retiré (la ligne est complète : c'est un programme, testé comme tel)."""
    try:
        arbre = ast.parse(ligne.strip())
    except SyntaxError:
        return None
    if not arbre.body or not isinstance(arbre.body[0], ast.Return) or arbre.body[0].value is None:
        return None
    retire = [False]

    class Retirer(ast.NodeTransformer):
        def visit_Call(self, n):
            self.generic_visit(n)
            garde = []
            for k in n.keywords:
                texte = ast.unparse(k)
                if PH_NOM.search(texte):
                    retire[0] = True
                else:
                    garde.append(k)
            n.keywords = garde
            return n

    arbre = Retirer().visit(arbre)
    texte = ast.unparse(arbre)
    if not retire[0] or PH_NOM.search(texte):
        return None
    return texte


def solveur_blocs(T, budget: int = 10_000, temps_max: float = 90.0, **reglages):
    """Le solveur par les valeurs, plus l'exécution dans les blocs (`dans_blocs`) et la valeur d'un `return` incomplet (`sous_expr`)."""
    blocs = {k: reglages.pop(k, v) for k, v in REGLAGES_BLOCS.items()}
    base = solveur_valeurs(T, budget, temps_max, **reglages)
    Base = type(base)

    class SolveurBlocs(Base):
        reglages_blocs = blocs

        def _sorte_partielle(self, n):
            """« bloc » (début exécutable dans un bloc ouvert), « retour » (un `return` du corps à qui ne manquent que des mots-clés)
            ou None."""
            if not self.reglages["evaluer"] or not n.pile:
                return None
            t = n.pile[0]
            if t.sorte == "instr":
                if not self.reglages_blocs["dans_blocs"] or t.profondeur < 1 or t.f1 == DEBUT:
                    return None
                if isinstance(t.f1, str) and (t.f1.startswith("renvoi") or t.f1 in ("interrompre", "continuer")):
                    return None
                if t.place.startswith("boucle_tant_que"):
                    return None
                return "bloc"
            if self.reglages_blocs["sous_expr"] and t.sorte in ("nom", "attr", "lit", "kw", "expr", "op"):
                return "retour"
            return None

        def a_evaluer(self, n) -> bool:
            if super().a_evaluer(n):
                return True
            s = self._sorte_partielle(n)
            if s == "retour":
                return self._source_retour(n) is not None
            return s == "bloc"

        def _source_retour(self, n) -> str | None:
            prog = self.rendre(n)
            lignes = prog.rstrip("\n").split("\n")
            if len(lignes) < 2:
                return None
            derniere = lignes[-1]
            if not derniere.startswith("    return ") or derniere.startswith("     "):
                return None
            reduite = sans_mots_cles_a_trou(derniere)
            if reduite is None:
                return None
            return "\n".join(lignes[1:-1] + ["    " + reduite]) + "\n"

        def evaluer(self, etats: list, bac) -> list:
            corps0 = [e for e in etats if super().a_evaluer(e)]
            autres = [e for e in etats if not super().a_evaluer(e)]
            sortie = super().evaluer(corps0, bac) if corps0 else []
            if autres:
                sortie += self._evaluer_partiels(autres, bac)
            return sortie

        def _evaluer_partiels(self, etats: list, bac) -> list:
            but = self.but
            n_vis = len(but["entrees"])
            defs, gardes = [], []
            for k, e in enumerate(etats):
                s = self._sorte_partielle(e)
                if s == "bloc":
                    prog = self.rendre(e)
                    corps = fermer_les_blocs(prog.split("\n", 1)[1] if "\n" in prog else "")
                    coupe_permise = e.pile[0].profondeur == 1 and e.pile[0].place.startswith("si")
                else:
                    corps = self._source_retour(e)
                    coupe_permise = False
                if corps is None:
                    gardes.append((None, e, False, s))
                    continue
                src = f"def __p{k}({', '.join(self.tache['parametres'])}):\n{corps}    return __Cap(locals())\n"
                try:
                    compile(src, "<début>", "exec")
                except (SyntaxError, ValueError):
                    gardes.append((None, e, False, s))
                    continue
                defs.append(src)
                gardes.append((k, e, coupe_permise, s))
            valides = [g for g in gardes if g[0] is not None]
            if not valides:
                return [e for _, e, _, _ in gardes]
            attendus = [f"__A{j} = {a}" for j, a in enumerate(but["attendus"]) if a is not None]
            programme = (self.tache.get("setup") or "") + "\n" + AIDE + "\n" + "\n".join(attendus) + "\n" + "\n".join(defs)
            appels = []
            for k, _, _, _ in valides:
                for j, args in enumerate(but["entrees"]):
                    att = f", __A{j}, True" if but["attendus"][j] is not None else ""
                    appels.append(f"__eval(lambda: __p{k}{args}{att})")
            ancien = bac.delai
            bac.delai = DELAI_PARTIEL
            try:
                res = bac.appels(programme, appels, delai_programme=3.0)
            finally:
                bac.delai = ancien
            self.stats["exécutions dans les blocs"] += sum(1 for g in valides if g[3] == "bloc")
            self.stats["exécutions de retours incomplets"] += sum(1 for g in valides if g[3] == "retour")
            if isinstance(res, str):
                self.stats["lots inconnus (blocs)"] += 1
                return [e for _, e, _, _ in gardes]
            resultats = {}
            for i, (k, e, coupe_permise, s) in enumerate(valides):
                resultats[k] = res[i * n_vis:(i + 1) * n_vis]
            sortie = []
            for k, e, coupe_permise, s in gardes:
                if k is None:
                    sortie.append(e)
                    continue
                r = resultats[k]
                parts, coupe = [], False
                for j, (sorte, texte) in enumerate(r):
                    if sorte != "valeur":
                        if coupe_permise and self.reglages["coupe_exec"]:
                            coupe = True
                        parts = None
                        break
                    if but["attendus"][j] is None:
                        continue
                    try:
                        v = json.loads(ast.literal_eval(texte))
                    except (ValueError, SyntaxError, MemoryError, RecursionError, TypeError):
                        parts = None
                        break
                    if v[0] == "ret":
                        parts.append(max(v[2], 0.0))
                    else:
                        parts.append(max((x[2] for x in v[1]), default=0.0))
                if coupe:
                    self.stats["coupés exception (blocs)"] += 1
                    continue
                if parts:
                    e.bonus = sum(parts) / len(parts)
                sortie.append(e)
            return sortie

    return SolveurBlocs(T, "tuteurs", budget, temps_max)


# ═══════════════════════════════ le lancement : celui de recherche_valeurs, avec ce solveur ═══════════════════════════════

def main() -> None:
    import argparse
    import code_sachable.recherche_valeurs as rv
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("lancer")
    x.add_argument("--jeu", default="mbpp-full")
    x.add_argument("--cote", default="test")
    x.add_argument("--limite", type=int, default=None)
    x.add_argument("--ids", default=None)
    x.add_argument("--budget", type=int, default=1000)
    x.add_argument("--temps", type=float, default=90.0)
    x.add_argument("--ouvriers", type=int, default=2)
    x.add_argument("--sortie", default=None)
    x.add_argument("--reprendre", action="store_true")
    for cle, v in {**REGLAGES_DEFAUT, **REGLAGES_BLOCS}.items():
        if isinstance(v, bool):
            x.add_argument(f"--sans-{cle.replace('_', '-')}", dest=cle, action="store_false", default=True)
        else:
            x.add_argument(f"--{cle.replace('_', '-')}", dest=cle, type=type(v), default=v)
    a = vars(p.parse_args())
    a["reglages"] = {k: a.pop(k) for k in list({**REGLAGES_DEFAUT, **REGLAGES_BLOCS})}
    a["ids"] = a["ids"].split(",") if a["ids"] else None
    a["temoin"] = False
    a["moteur"] = "blocs"
    if not a["sortie"]:
        r = a["reglages"]
        a["sortie"] = (f"blocs-{a['jeu']}-{a['cote']}-b{a['budget']}-lam{r['lam']:g}"
                       + "".join(f"-sans-{k}" for k, v in r.items() if v is False)
                       + (f"-effets{r['effets']}" if r["effets"] else "") + (f"-n{a['limite']}" if a["limite"] else ""))
    rv.lancer(a)


if __name__ == "__main__":
    main()
