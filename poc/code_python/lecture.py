"""L'affichage lisible des opérations d'un fichier, pour la relecture à la main (étape 6 du chantier de l'analyseur).

À quoi ça sert : relire que la portée et les renvois sont justes en regardant, pour chaque élément, la ligne de source où il est écrit et
la ligne où vit ce qu'il désigne. Tout vient des opérations (l'index), rien de l'arbre `ast`.

Ce qu'il affiche pour un fichier :
1. les calques (classe, fonction, lambda, compréhension) avec leurs lignes et les noms qu'ils dénotent ;
2. chaque import → ce qu'il importe ;
3. un échantillon d'occurrences lues qui ne sont pas locales (variable d'une fonction englobante, du fichier, d'un import, d'une
   déclaration `global`/`nonlocal`, d'une classe), chacune avec sa ligne et la ligne de sa cible ;
4. un échantillon d'appels avec leur cible (ou la raison de la non-résolution) ;
5. l'étendue de quelques nœuds tirés au hasard (le texte qu'elle couvre).

Lancement : `cd poc && ../.venv/bin/python -m code_python.lecture --tirage 30` (30 fichiers tirés avec la graine 20261027).
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

from code_python.analyseur import SORTIE
from code_python.operations import Index, lire_dossier

GRAINE = 20261027


class Lecture:
    def __init__(self, index: Index, fichier: int, hasard: random.Random):
        self.index, self.fichier, self.hasard = index, fichier, hasard
        self.source = index.textes[fichier]
        self.lignes = self.source.decode("utf-8").split("\n")

    def ligne_de(self, noeud: int) -> int | None:
        e = self.index.etendues.get(noeud)
        return e[3] if e else None

    def chemin_lisible(self, calque: int) -> str:
        idx = self.index
        noms = []
        while idx.types.get(calque) in ("fonction", "classe", "lambda", "compréhension"):
            noms.append(idx.noms_de_calque[calque])
            calque = idx.calque_de[calque]
        fichier = idx.attributs.get(calque, {}).get("chemin", idx.noms_de_calque.get(calque, "?"))
        return fichier + (("::" + ".".join(reversed(noms))) if noms else "")

    def decrire(self, noeud: int) -> str:
        """Un symbole ou une cible : sa sorte, son nom, où il vit, sa ligne de définition."""
        idx = self.index
        type_ = idx.types.get(noeud, "?")
        if type_ in ("natif", "module_externe", "membre_externe"):
            return f"{type_} {idx.attributs[noeud]['nom']}"
        if noeud in idx.est_calque:
            maison = noeud
        else:
            maison = idx.calque_de.get(noeud)
        nom = idx.attributs.get(noeud, {}).get("nom", "")
        ligne = self.ligne_de(noeud)
        if ligne is None:                # une variable : la ligne de sa première liaison
            liaisons = [o for o in idx.entrants.get(noeud, {}).get("référence", [])
                        if idx.attributs[o].get("contexte") not in ("lecture", "déclaration")]
            ligne = min((self.ligne_de(o) for o in liaisons), default=None)
        fichier = idx.fichier_de(noeud)
        ici = "" if fichier == self.fichier else f" [{idx.attributs[fichier]['chemin']}]"
        return f"{type_} {nom} de {self.chemin_lisible(maison if type_ not in ('fonction', 'classe') else idx.calque_de[noeud])}" \
               f" (l. {ligne}){ici}"

    def texte_ligne(self, ligne: int | None) -> str:
        return self.lignes[ligne - 1].strip()[:110] if ligne else ""

    def afficher(self, occurrences: int = 14, appels: int = 8, etendues: int = 3) -> str:
        idx = self.index
        sortie = [f"=== {idx.attributs[self.fichier]['chemin']} ({len(self.lignes)} lignes)"]
        calques = sorted((c for c in idx.est_calque if idx.fichier_de(c) == self.fichier and c != self.fichier),
                         key=lambda c: idx.etendues[c][1])
        sortie.append(f"-- calques ({len(calques)}) ; fichier dénote : {', '.join(sorted(idx.denotations.get(self.fichier, {})))[:300]}")
        for c in calques[:12]:
            e = idx.etendues[c]
            sortie.append(f"   {idx.types[c]:13} {self.chemin_lisible(c).split('::')[-1]:40} l. {e[3]}-{e[4]} : "
                          f"{', '.join(sorted(idx.denotations.get(c, {})))[:120]}")
        imports = [n for n, t in idx.types.items() if t == "nom_importé" and idx.fichier_de(n) == self.fichier]
        sortie.append(f"-- imports ({len(imports)})")
        for n in sorted(imports, key=lambda n: idx.etendues[n][1])[:10]:
            cibles = idx.sortants.get(n, {}).get("importe", [])
            sortie.append(f"   l. {self.ligne_de(n)} {idx.attributs[n].get('nom')} (module {idx.attributs[n].get('module_résolu')}) → "
                          f"{self.decrire(cibles[0]) if cibles else 'NON RÉSOLU'}")
        noms = [n for n, t in idx.types.items() if t == "nom" and idx.etendues.get(n, (None,))[0] == self.fichier]
        non_locales = [n for n in noms if idx.attributs[n]["contexte"] in ("lecture", "écriture")
                       and idx.sortants.get(n, {}).get("référence")
                       and idx.types[idx.sortants[n]["référence"][0]] != "natif"
                       and self.maison(idx.sortants[n]["référence"][0]) != idx.calque_de[n]]
        non_resolues = [n for n in noms if not idx.sortants.get(n, {}).get("référence")]
        sortie.append(f"-- occurrences : {len(noms)} ; non locales (hors natifs) : {len(non_locales)} ; non résolues : {len(non_resolues)}")
        for n in sorted(self.hasard.sample(non_locales, min(occurrences, len(non_locales))), key=lambda n: idx.etendues[n][1]):
            cible = idx.sortants[n]["référence"][0]
            sortie.append(f"   l. {self.ligne_de(n)} {idx.attributs[n]['nom']} ({idx.attributs[n]['contexte']}, dans "
                          f"{self.chemin_lisible(idx.calque_de[n]).split('::')[-1] or '<fichier>'}) → {self.decrire(cible)}")
            sortie.append(f"        | {self.texte_ligne(self.ligne_de(n))}")
        for n in non_resolues[:3]:
            sortie.append(f"   NON RÉSOLU l. {self.ligne_de(n)} {idx.attributs[n]['nom']} | {self.texte_ligne(self.ligne_de(n))}")
        liste_appels = [n for n, t in idx.types.items() if t == "appel" and idx.fichier_de(n) == self.fichier]
        sortie.append(f"-- appels : {len(liste_appels)}")
        for n in sorted(self.hasard.sample(liste_appels, min(appels, len(liste_appels))), key=lambda n: idx.etendues[n][1]):
            cibles = idx.sortants.get(n, {}).get("appelle", [])
            _, d, f, _, _ = idx.etendues[n]
            texte = self.source[d:f].decode("utf-8").split("\n")[0][:70]
            sortie.append(f"   l. {self.ligne_de(n)} {texte} → " + (self.decrire(cibles[0]) if cibles else
                                                                     f"non résolu ({idx.attributs[n].get('raison')})"))
        tous = [n for n, e in idx.etendues.items() if e[0] == self.fichier and idx.types[n] not in ("nom", "littéral", "commentaire")]
        for n in self.hasard.sample(tous, min(etendues, len(tous))):
            _, d, f, l1, l2 = idx.etendues[n]
            sortie.append(f"   étendue {idx.types[n]} l. {l1}-{l2} : {self.source[d:f].decode('utf-8')[:90]!r}")
        return "\n".join(sortie)

    def maison(self, symbole: int) -> int | None:
        idx = self.index
        if symbole in idx.est_calque and idx.types[symbole] in ("fonction", "classe"):
            return idx.calque_de[symbole]
        return idx.calque_de.get(symbole)


def main() -> None:
    parser = argparse.ArgumentParser(description="relecture à la main : les opérations de fichiers tirés au hasard, en clair")
    parser.add_argument("--operations", type=Path, default=SORTIE / "cortex-poc")
    parser.add_argument("--tirage", type=int, default=30)
    parser.add_argument("--graine", type=int, default=GRAINE)
    parser.add_argument("--debut", type=int, default=0)
    parser.add_argument("--fin", type=int, default=None)
    arguments = parser.parse_args()
    index = Index(lire_dossier(arguments.operations))
    fichiers = sorted((c for c, t in index.types.items() if t == "fichier"), key=lambda c: index.attributs[c]["chemin"])
    hasard = random.Random(arguments.graine)
    tires = hasard.sample(fichiers, min(arguments.tirage, len(fichiers)))
    for fichier in tires[arguments.debut:arguments.fin]:
        print(Lecture(index, fichier, hasard).afficher())
        print()


if __name__ == "__main__":
    main()
