"""La portée des nœuds neufs d'une version (PLAN-AGENT §11.9) : les noms qu'une version écrit sont liés et résolus comme l'analyseur
l'aurait fait, à travers la version (takalaya D108).

À quoi ça sert : en monde B, le modèle crée des nœuds dans une version (`créer $3 nom nom=total contexte=écriture …`) ; l'analyseur n'a
jamais vu ce texte, donc aucune occurrence neuve n'a de renvoi `référence→` vers son symbole, et une variable neuve n'est dénotée nulle
part : `total` lu plus bas ne se résout pas, et une lecture existante de `total` (le `total` du fichier) devrait désormais viser la
variable locale. Ce module refait, pour les seuls nœuds neufs, ce que l'analyseur fait (`analyseur.py`, `portee.py`) :
1. **les liaisons** : chaque `nom` neuf de contexte liant (écriture, paramètre, annotation, capture, importation, suppression) dont le nom
   n'est pas déjà lié dans son calque reçoit un symbole — le `paramètre` ou le `nom_importé` qui le porte, sinon une `variable{nom}` du
   calque — dénoté dans
   ce calque par `version_denote_in_calque` (lu par la version, écrit dans la portée à `fold_into`) ;
2. **les renvois** : chaque `nom` neuf reçoit `référence→` le symbole que `version_resolve_name` trouve depuis son calque (les règles du
   schéma comprises : la classe invisible depuis ses méthodes, puis les natifs) ;
3. **l'ombre** : une occurrence EXISTANTE du même nom, dans le calque de la liaison neuve ou un calque qu'il contient, est résolue de
   nouveau ; si son symbole change (le `total` lu dans la fonction visait le `total` du fichier, il vise maintenant la variable
   locale), son renvoi est réécrit dans la version.

Exemple : `def f():` / `    return total` dans un fichier qui a `total = 0` ; la version ajoute `total = 1` en tête de `f` : la
variable `total` de `f` est créée et dénotée ; le `total` neuf (écriture) et le `total` existant (lecture du `return`) renvoient tous
deux à elle ; après `fold_into`, `resolve_name("total", f)` la rend.
"""

from __future__ import annotations

from collections import Counter

# Les contextes d'une occurrence `nom` qui lient le nom dans son calque (les sortes de liaison de `portee.py`)
CONTEXTES_LIANTS = {"écriture", "paramètre", "annotation", "capture", "importation", "suppression"}


class PorteeNeuve:
    """Les liaisons et renvois des nœuds neufs d'une version.

    Exemple : `PorteeNeuve(t, version).lier(executeur.types_neufs)` rend le bilan {liaisons, renvois, ombres, non résolus}.
    """

    def __init__(self, t, version: int):
        self.t, self.m, self.v = t, t.m, version
        self.dans = self.m.vocabulary_id("dans")
        self.attribut_nom, self.attribut_contexte = t.role("attribut:nom"), t.role("attribut:contexte")
        self.reference = t.role("référence")
        self.types_neufs: dict[int, str] = {}
        self.parents_neufs: dict[int, int] = {}
        self.bilan = Counter()

    def parties(self, noeud: int) -> list[tuple[int, int]]:
        return self.m.version_parts(self.v, noeud)

    def calque_de(self, noeud: int) -> int | None:
        return next((c for r, c in self.parties(noeud) if r == self.dans), None)

    def texte(self, noeud: int, role: int) -> str | None:
        valeur = next((c for r, c in self.parties(noeud) if r == role), None)
        return None if valeur is None else self.m.name(valeur)

    def type_de(self, noeud: int) -> str | None:
        if noeud in self.types_neufs:
            return self.types_neufs[noeud]
        return self.t.type_de(noeud)

    def local(self, symbole: int, calque: int) -> bool:
        """Le symbole est-il lié dans ce calque même (une variable, un paramètre, un nom importé de ce calque ; un calque enfant) ? Un
        nœud neuf se lit à travers la version (la base ne le connaît pas)."""
        if symbole in self.parents_neufs:
            return self.parents_neufs[symbole] == calque
        if symbole in self.types_neufs or self.m.is_compound(symbole):
            return self.calque_de(symbole) == calque
        return self.m.calque_parent(symbole) == calque

    @property
    def implicites(self) -> set[str]:
        """Les noms implicites d'un fichier (`__name__`, `__file__`… : la règle `implicite` de `schéma:python`)."""
        from code_python.analyseur import schema_du_style
        return schema_du_style(getattr(self.t, "style", None) or "unparse").implicites.get("fichier", set())

    def fichier_de(self, calque: int) -> int | None:
        """Le calque fichier qui contient ce calque (lu à travers la version : un calque neuf a son parent dans la version)."""
        courant = calque
        for _ in range(64):
            if courant is None:
                return None
            if self.type_de(courant) == "fichier":
                return courant
            courant = self.parents_neufs.get(courant) or self.m.calque_parent(courant)
        return None

    def implicite(self, nom: str, calque: int) -> int | None:
        """La variable implicite `nom` du fichier de ce calque : créée et dénotée dans le fichier si elle n'y est pas (comme l'analyseur
        crée `variable{nom: __file__, implicite: True}` au premier usage)."""
        fichier = self.fichier_de(calque)
        if fichier is None:
            return None
        attributs = {"nom": nom, "implicite": True}
        try:
            symbole, _ = self.m.version_compound_in(self.v, fichier, self.t.types["variable"], self.t.parties_d_attributs(attributs), 1)
        except Exception:  # noqa: BLE001 — l'attribut `implicite` sans règle dans cette base : la variable sans lui
            symbole, _ = self.m.version_compound_in(self.v, fichier, self.t.types["variable"], self.t.parties_d_attributs({"nom": nom}), 1)
        self.types_neufs.setdefault(symbole, "variable")
        if self.m.version_resolve_name(self.v, nom, fichier) != symbole:
            self.m.version_denote_in_calque(self.v, fichier, nom, symbole)
            self.bilan["variables implicites neuves"] += 1
        return symbole

    def globales_des_calques(self, neufs: list[int]) -> dict[int, set[str]]:
        """Les noms déclarés `global` dans chaque calque où un nœud neuf est rangé (déclarations neuves et existantes)."""
        if "déclaration_globale" not in self.t.types:
            return {}
        type_globale = self.t.types["déclaration_globale"]
        calques = {self.calque_de(n) for n in neufs if self.type_de(n) == "nom"} - {None}
        globales: dict[int, set[str]] = {}
        for calque in calques:
            for declaration in self.m.version_calque_members(self.v, calque, type_globale):
                for _, partie in self.parties(declaration):
                    nom = self.texte(partie, self.attribut_nom)
                    if nom is not None and self.type_de(partie) == "nom":
                        globales.setdefault(calque, set()).add(nom)
        return globales

    def lier(self, types_neufs: dict[int, str], parents_neufs: dict[int, int] | None = None) -> dict:
        """Les trois étapes de l'en-tête sur les nœuds neufs (nœud → type, `Executeur.types_neufs` : la base ne connaît pas encore leur
        type ; calque neuf → parent, `Executeur.parents_neufs`) ; rend le bilan."""
        m, v = self.m, self.v
        self.types_neufs = dict(types_neufs)
        self.parents_neufs = dict(parents_neufs or {})
        neufs = list(types_neufs)
        noms = [n for n in neufs if self.type_de(n) == "nom"]
        porteur: dict[int, int] = {}                     # nom neuf → le paramètre (ou le nom importé) neuf qui l'a pour partie `nom`
        role_nom = self.t.role("nom")
        for n in neufs:
            if self.type_de(n) in ("paramètre", "nom_importé"):
                for r, c in self.parties(n):
                    if r == role_nom:
                        porteur[c] = n
        # un paramètre existant dont le nom change (`renommer` : le paramètre est reconstruit par takalaya D78, un nœud que l'exécuteur n'a
        # pas créé) : son porteur est le composé qui a le nom neuf pour partie, lu à travers la version (579 occurrences de CommitPackFT
        # visaient une `variable` au lieu du paramètre)
        for n in noms:
            if n not in porteur and self.texte(n, self.attribut_contexte) in ("paramètre", "importation"):
                type_ = "paramètre" if self.texte(n, self.attribut_contexte) == "paramètre" else "nom_importé"
                trouves = m.version_matching(v, self.t.types[type_], [(role_nom, n)]) if type_ in self.t.types else []
                if trouves:
                    porteur[n] = trouves[0]
                    self.types_neufs.setdefault(trouves[0], type_)
        globales = self.globales_des_calques(neufs)
        liaisons: list[tuple[int, str]] = []
        # les paramètres d'abord : ils lient leur nom avant toute affectation du corps (`def f(x=None): … x = …` : `x` est le paramètre,
        # pas une variable, comme pour l'analyseur)
        for n in sorted(noms, key=lambda n: self.texte(n, self.attribut_contexte) != "paramètre"):
            contexte, nom, calque = self.texte(n, self.attribut_contexte), self.texte(n, self.attribut_nom), self.calque_de(n)
            if contexte not in CONTEXTES_LIANTS or nom is None or calque is None:
                continue
            if nom in globales.get(calque, set()):
                calque = self.fichier_de(calque) or calque      # `global x` dans la fonction : la liaison va au fichier (portee.py)
            existant = m.version_resolve_name(v, nom, calque)
            if existant is not None and self.local(existant, calque):
                continue                                 # déjà lié dans ce calque : la liaison neuve s'y ajoute
            if n in porteur:
                symbole = porteur[n]
            else:
                symbole, _ = m.version_compound_in(v, calque, self.t.types["variable"], [(self.attribut_nom, self.t.valeur(nom))], 1)
                self.types_neufs.setdefault(symbole, "variable")
            m.version_denote_in_calque(v, calque, nom, symbole)
            liaisons.append((calque, nom))
            self.bilan["liaisons neuves"] += 1
        for n in noms:
            nom, calque = self.texte(n, self.attribut_nom), self.calque_de(n)
            if nom is None or calque is None:
                continue
            symbole = m.version_resolve_name(v, nom, calque)
            if (symbole is None or self.type_de(symbole) == "natif") and nom in self.implicites:
                symbole = self.implicite(nom, calque)   # `__file__`, `__name__` : la variable implicite du fichier (portee.py, règle implicite)
            if symbole is None or self.type_de(symbole) is None:
                self.bilan["noms neufs non résolus"] += 1
                continue
            m.version_accumulate(v, n, self.reference, symbole, 1)
            self.bilan["renvois neufs"] += 1
        neufs_set = set(neufs)
        tete_nom = self.t.types["nom"]
        for calque, nom in liaisons:
            for occurrence in m.version_matching(v, tete_nom, [(self.attribut_nom, self.t.valeur(nom))]):
                if occurrence in neufs_set:
                    continue
                ici = self.calque_de(occurrence)
                if ici is None or calque not in m.calque_path(ici):
                    continue
                anciens = [s for s, compte in m.links_in_family(occurrence, self.t.stats, self.reference) if compte > 0]
                nouveau = m.version_resolve_name(v, nom, ici)
                if nouveau is None or anciens == [nouveau]:
                    continue
                for ancien in anciens:
                    m.version_set(v, occurrence, self.reference, ancien, 0)
                m.version_accumulate(v, occurrence, self.reference, nouveau, 1)
                self.bilan["occurrences existantes résolues de nouveau (ombre)"] += 1
        return dict(self.bilan)


# ═══════════════════════════════ la mesure, sur le jeu des modifications ═══════════════════════════════

def decrire_dans_la_base(t, symbole: int) -> tuple:
    """Un symbole de la base V3 décrit sans id : (type, nom, chemin des calques par leur nom) — pour le comparer à l'analyseur."""
    m = t.m
    type_ = t.type_de(symbole)
    sans_suffixe = lambda x: x.split("@", 1)[0] if isinstance(x, str) else x      # noqa: E731 — `<listcomp>@5120` : le nom de l'analyseur
    nom = sans_suffixe(t.attribut(symbole, "nom") or m.name(symbole))
    chemin = tuple(sans_suffixe(m.name(c)) for c in m.calque_path(symbole)[1:]
                   if t.type_de(c) not in ("projet", "dossier") and not (m.name(c) or "").startswith("schéma:"))
    return (type_, nom, chemin)


def decrire_dans_l_analyse(projet, symbole: int) -> tuple:
    """Le même, pour un symbole de l'analyseur (`analyseur.Noeud`)."""
    n = projet.noeuds[symbole]
    chemin, courant = [], n.calque
    while courant is not None:
        c = projet.noeuds[courant]
        if c.type in ("projet", "dossier"):
            break
        chemin.append(c.attributs.get("nom"))
        courant = c.calque
    return (n.type, n.attributs.get("nom"), tuple(chemin))


def comparer(paquet: dict) -> dict:
    """`comparer_une` ; une erreur est comptée par sa classe (le message sans les ids)."""
    import re
    try:
        return comparer_une(paquet)
    except Exception as erreur:  # noqa: BLE001 — un refus de takalaya est un résultat, compté
        return {f"erreur : {re.sub(r'#?[0-9]+', 'N', str(erreur))[:90]}": 1}


def comparer_une(paquet: dict) -> dict:
    """Une modification : les opérations du jeu rejouées dans une version, la portée des nœuds neufs (`PorteeNeuve`), `fold_into` ; puis
    chaque occurrence `nom` du fichier consolidé comparée à l'analyse du texte d'après (même étendue) : même symbole ?"""
    from code_python.analyseur import analyser_sources
    from code_python.differences import Executeur, Modification, rejouer
    from code_python.jeu_operations import _module
    bilan = Counter()
    try:
        modification = rejouer(_module(), Modification(paquet["chemin"], paquet["avant"], paquet["apres"]))
    except SyntaxError:
        return {"non analysable": 1}
    except Exception:  # noqa: BLE001
        return {"erreur": 1}
    if modification.niveau not in ("règles", "textes des nœuds neufs", "mise en forme"):
        return {"écart": 1}
    if modification.niveau != "règles":
        # un nœud qui reçoit un texte (niveaux 2 et 3) est écrit tel quel : ses descendants n'ont pas d'étendue après `fold_into` et ne
        # se comparent pas ; on ne mesure que les modifications rejouées par les seules règles
        return {f"fichiers non mesurés ({modification.niveau})": 1}
    t, fichier = modification.base
    m = t.m
    version = m.open_version(fichier)
    executeur = Executeur(t, version)
    executeur.appliquer(modification.ops)
    sans_portee = dict(executeur.types_neufs)
    if not paquet.get("sans_portee"):
        bilan.update(PorteeNeuve(t, version).lier(executeur.types_neufs, executeur.parents_neufs))
    neufs = set(sans_portee)
    m.fold_into(version)
    if m.source(fichier) != paquet["apres"]:
        return {"texte consolidé différent": 1}
    projet = analyser_sources({paquet["chemin"]: paquet["apres"]}, modules="poc")
    analyse = projet.fichiers[paquet["chemin"]]
    attendus = {}
    for identifiant in range(analyse.id, projet.prochain):
        n = projet.noeuds.get(identifiant)
        if n is None or n.type != "nom" or n.debut is None:
            continue
        cible = next((v for r, v in n.renvois if r == "référence"), None)
        attendus[(n.debut, n.fin)] = decrire_dans_l_analyse(projet, cible) if cible is not None else None
    vus = {}
    a_voir = [fichier]
    while a_voir:
        c = a_voir.pop()
        for membre in m.calque_members(c, None):
            if not m.is_compound(membre):
                a_voir.append(membre)
            elif t.type_de(membre) == "nom":
                e = m.span(membre)
                if e is not None and e[0] == fichier:
                    vus[(e[1], e[2])] = membre
    reference = t.role("référence")
    for etendue, attendu in attendus.items():
        noeud = vus.get(etendue)
        sorte = "neuves" if noeud in neufs else "existantes"
        if noeud is None:
            bilan["occurrences sans nœud à cette étendue"] += 1
            continue
        cibles = [s for s, compte in m.links_in_family(noeud, t.stats, reference) if compte > 0]
        obtenu = decrire_dans_la_base(t, cibles[0]) if len(cibles) == 1 else None
        bilan[f"occurrences {sorte}"] += 1
        bilan[f"accords {sorte}"] += obtenu == attendu
        if obtenu != attendu and attendu is not None and attendu[0] == "natif" and obtenu is None:
            bilan[f"désaccords {sorte} : natif absent du calque des natifs"] += 1
    return dict(bilan)


def main() -> None:
    import argparse
    import json
    import multiprocessing
    from code_python.jeu_operations import JEUX, paquets_commitpackft, paquets_git
    parser = argparse.ArgumentParser(description="la portée des nœuds neufs, mesurée sur le jeu des modifications (PLAN-AGENT §11.9)")
    parser.add_argument("--source", choices=["git", "commitpackft"], default="git")
    parser.add_argument("--limite", type=int, default=0)
    parser.add_argument("--processus", type=int, default=16)
    parser.add_argument("--sans-portee", action="store_true", help="le témoin : les nœuds neufs sans leurs liaisons ni leurs renvois")
    arguments = parser.parse_args()
    paquets = paquets_git() if arguments.source == "git" else paquets_commitpackft()[0]
    if arguments.limite:
        paquets = paquets[:arguments.limite]
    for paquet in paquets:
        paquet["sans_portee"] = arguments.sans_portee
    total = Counter()
    with multiprocessing.get_context("fork").Pool(arguments.processus, maxtasksperchild=100) as pool:
        for bilan in pool.imap_unordered(comparer, paquets, chunksize=4):
            total.update(bilan)
            total["fichiers"] += 1
    resume = dict(sorted(total.items()))
    suffixe = ".sans_portee" if arguments.sans_portee else ""
    (JEUX / f"portee_neuve_{arguments.source}{suffixe}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
