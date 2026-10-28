"""La différence de deux versions d'un fichier, en opérations sur les nœuds (monde B, PLAN-AGENT §11.3), et leur rejeu dans takalaya.

À quoi ça sert : le modèle de Cortex apprendra à écrire des opérations (créer un nœud, le ranger, remplacer, retirer, renommer) dans
une version, et takalaya rendra le texte (takalaya D87 à D91). Ce module fabrique ces opérations depuis des modifications réelles :
chaque fichier d'un commit, analysé avant et après (`analyseur.py`), donne deux arbres ; on apparie leurs nœuds (à la GumTree :
d'abord les calques par leur nom, puis les sous-arbres identiques, puis les parents par leurs descendants appariés, puis les enfants
restants par leur rôle) ; ce qui n'est pas apparié est créé ou retiré ; ce qui est apparié et a changé est remplacé. Puis on rejoue
les opérations dans une version posée sur le fichier d'avant et on compare `render_source` au texte d'après, octet pour octet.

Les opérations (une liste de dicts ; les nœuds existants par leur id V3, les nœuds neufs par `"$k"`) :
- `{"op": "créer_calque", "id": "$1", "type": "fonction", "parent": 4123, "nom": "g", "attributs": {...}}` ;
- `{"op": "créer", "id": "$2", "type": "nom", "calque": "$1", "parties": [["argument#1", 4130], …], "attributs": {"nom": "x", …}}` ;
- `{"op": "renommer", "id": "$3", "nœud": 4131, "nom": "nombre"}` : une occurrence neuve, même forme, autre nom, qui remplace ;
- `{"op": "remplacer", "ancien": 4140, "nouveau": "$2"}` : à la place de 4140 (takalaya reconstruit les composés qui le contenaient,
  D78) ;
- `{"op": "déplacer", "calque": 4123, "parent": 3001}` : un calque existant rangé sous un autre parent (une méthode sortie de sa classe :
  son `dans→` et son nom suivent, takalaya D108) ;
- `{"op": "renommer_calque", "calque": 4123, "nom": "print_bag"}` : un calque existant qui change de nom (takalaya D123 : la portée suit) ;
- `{"op": "lier", "de": 4123, "rôle": "corps#3", "vers": "$4"}`, `{"op": "délier", …}` : une partie d'un calque (D62) ;
- `{"op": "texte", "nœud": 4123 | "$4", "texte": "…"}` : la mise en forme exacte d'un nœud, quand la règle de rendu ne la redonne pas
  (pour la preuve octet pour octet ; le modèle n'en écrira pas : c'est la part de la mise en forme que les règles perdent).

Exemple : `x = f(a)` → `x = f(a, b)` : l'appel est apparié mais a changé (un argument de plus) : `créer $1 = nom{b, lecture}`,
`créer $2 = appel{fonction: f, argument#1: a, argument#2: $1}`, `remplacer appel → $2` ; le rendu écrit `x = f(a, b)`, le reste du
fichier inchangé.
"""

from __future__ import annotations

import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from code_python.analyseur import analyser_sources
from code_python.operations import base_du_role

# Les attributs que l'analyseur calcule (la résolution, le chemin) : ils ne font pas partie de ce que le texte dit d'un nœud
DERIVES = {"résolution", "raison", "module_résolu", "lie", "chemin", "catégorie"}


@dataclass
class Noeud:
    """Un nœud d'un arbre de fichier : type, attributs écrits, parties (rôle, enfant), calque, étendue."""

    id: int
    type: str
    attributs: dict
    parties: list
    calque: int | None
    debut: int | None
    fin: int | None
    est_calque: bool
    parent: int | None = None
    hachage: str = ""
    taille: int = 1


@dataclass
class Arbre:
    """L'arbre d'un fichier lu par l'analyseur : ses nœuds (depuis le calque du fichier), l'ordre préfixe, le texte."""

    racine: int
    noeuds: dict[int, Noeud]
    texte: str
    prefixe: list[int] = field(default_factory=list)
    etiquettes: dict[int, tuple] = field(default_factory=dict)      # calculées une fois (le hachage, l'appariement, les opérations)
    _octets: bytes | None = None

    @property
    def octets(self) -> bytes:
        """Le texte en UTF-8, encodé une fois (les étendues sont en octets)."""
        if self._octets is None:
            self._octets = self.texte.encode("utf-8")
        return self._octets

    def etiquette(self, identifiant: int) -> tuple:
        etiquette = self.etiquettes.get(identifiant)
        if etiquette is None:
            noeud = self.noeuds[identifiant]
            etiquette = self.etiquettes[identifiant] = (noeud.type, tuple(sorted((k, repr(v)) for k, v in noeud.attributs.items())))
        return etiquette

    def segment(self, identifiant: int) -> str:
        noeud = self.noeuds[identifiant]
        return self.octets[noeud.debut:noeud.fin].decode("utf-8")

    def nom_qualifie(self, identifiant: int) -> tuple:
        """Le chemin de noms d'un calque depuis le fichier (`(classe, C), (fonction, m)`)."""
        chemin = []
        courant: int | None = identifiant
        while courant is not None and courant != self.racine:
            noeud = self.noeuds[courant]
            if noeud.est_calque:
                chemin.append((noeud.type, noeud.attributs.get("nom")))
            courant = noeud.parent
        return tuple(reversed(chemin))


def arbre_du_fichier(chemin: str, texte: str, modules: str = "poc", style: str | None = None) -> tuple[Arbre, list[dict]]:
    """Le fichier analysé seul (un dépôt d'un fichier) : son arbre et les opérations de l'analyseur (pour la base V3).

    Exemple : `arbre_du_fichier("poc/m.py", "x = 1\\n")` → l'arbre (fichier → affectation → nom, littéral) et ses opérations.
    """
    projet = analyser_sources({chemin: texte}, modules=modules, style=style)
    if chemin not in projet.fichiers:
        raise SyntaxError(projet.echecs.get(chemin, "fichier non analysé"))
    analyse = projet.fichiers[chemin]
    noeuds: dict[int, Noeud] = {}
    a_voir = [analyse.id]
    while a_voir:
        identifiant = a_voir.pop()
        n = projet.noeuds[identifiant]
        attributs = {k: v for k, v in n.attributs.items() if k not in DERIVES and not (n.est_calque and k == "nom" and n.type == "fichier")}
        noeuds[identifiant] = Noeud(identifiant, n.type, attributs, list(n.parties), n.calque, n.debut, n.fin, n.est_calque)
        for _, enfant in n.parties:
            if enfant not in noeuds:
                a_voir.append(enfant)
    for noeud in noeuds.values():
        for _, enfant in noeud.parties:
            noeuds[enfant].parent = noeud.id
    arbre = Arbre(analyse.id, noeuds, texte)
    pile = [analyse.id]
    while pile:
        identifiant = pile.pop()
        arbre.prefixe.append(identifiant)
        pile.extend(enfant for _, enfant in reversed(noeuds[identifiant].parties))
    for identifiant in reversed(arbre.prefixe):           # post-ordre : hachage et taille des sous-arbres
        noeud = noeuds[identifiant]
        h = hashlib.blake2b(repr(arbre.etiquette(identifiant)).encode(), digest_size=12)
        for role, enfant in noeud.parties:
            h.update(role.encode())
            h.update(noeuds[enfant].hachage.encode())
            noeud.taille += noeuds[enfant].taille
        noeud.hachage = h.hexdigest()
    return arbre, projet.operations()


# ═══════════════════════════════ l'appariement ═══════════════════════════════

def apparier(avant: Arbre, apres: Arbre, taille_min: int = 2, dice_min: float = 0.5) -> dict[int, int]:
    """L'appariement des nœuds : id d'après → id d'avant. Déterministe (tout est parcouru dans l'ordre du texte).

    Ce qu'elle fait (à la GumTree, Falleri 2014, simplifié) :
    1. les racines ; les calques de même type et de même nom qualifié (`classe C` / `fonction m`), quand il y en a un seul de chaque côté ;
    2. de haut en bas, les sous-arbres identiques (même hachage) d'au moins `taille_min` nœuds, appariés en entier ; à plusieurs
       candidats, celui dont le parent est apparié au parent, sinon le premier dans le texte ;
    3. de bas en haut, un nœud non apparié avec le nœud d'avant de même type qui contient le plus de ses descendants appariés, si le
       coefficient de Dice atteint `dice_min` ;
    4. de haut en bas, sous chaque paire, les enfants restants de même rôle (rang compris) et de même type, puis de même rôle général
       dans l'ordre ;
    5. un parent non apparié dont un enfant l'est, avec le parent de son partenaire s'il est libre et de même type.
    """
    paires: dict[int, int] = {}
    pris: set[int] = set()

    def lier(a: int, b: int) -> None:
        paires[a] = b
        pris.add(b)

    lier(apres.racine, avant.racine)
    calques_avant = defaultdict(list)
    for b in avant.prefixe:
        if avant.noeuds[b].est_calque and b != avant.racine:
            calques_avant[avant.nom_qualifie(b)].append(b)
    calques_apres = defaultdict(list)
    for a in apres.prefixe:
        if apres.noeuds[a].est_calque and a != apres.racine:
            calques_apres[apres.nom_qualifie(a)].append(a)
    for cle, liste in calques_apres.items():
        if len(liste) == 1 and len(calques_avant.get(cle, [])) == 1:
            lier(liste[0], calques_avant[cle][0])
    # 2. les sous-arbres identiques
    par_hachage = defaultdict(list)
    for b in avant.prefixe:
        par_hachage[avant.noeuds[b].hachage].append(b)

    def meme_calque(a: int, b: int) -> bool:
        """Un nœud qui n'est pas un calque ne s'apparie qu'à un nœud du calque apparié au sien : une occurrence est ancrée dans son
        calque (son `dans→`) ; gardée, elle resterait dans l'ancien (le `self` d'une méthode neuve apparié au `self` d'une autre
        méthode : il resterait dénoté dans l'autre, et la méthode neuve ne trouverait pas son paramètre)."""
        na, nb = apres.noeuds[a], avant.noeuds[b]
        if na.est_calque or nb.est_calque or na.calque is None or nb.calque is None:
            return True
        return paires.get(na.calque) == nb.calque

    def lier_le_sous_arbre(a: int, b: int) -> None:
        if a not in paires and b not in pris and meme_calque(a, b):
            lier(a, b)
        for (_, ea), (_, eb) in zip(apres.noeuds[a].parties, avant.noeuds[b].parties):
            if ea not in paires and eb not in pris:
                lier_le_sous_arbre(ea, eb)

    ordre_apres = {a: i for i, a in enumerate(apres.prefixe)}
    for a in sorted(apres.prefixe, key=lambda x: (-apres.noeuds[x].taille, ordre_apres[x])):
        noeud = apres.noeuds[a]
        if a in paires or noeud.taille < taille_min:
            continue
        candidats = [b for b in par_hachage.get(noeud.hachage, []) if b not in pris]
        if not candidats:
            continue
        candidats = [b for b in candidats if meme_calque(a, b)]
        if not candidats:
            continue
        parent_partenaire = paires.get(noeud.parent) if noeud.parent is not None else None
        choisi = next((b for b in candidats if avant.noeuds[b].parent == parent_partenaire), candidats[0])
        lier_le_sous_arbre(a, choisi)
    # 3. de bas en haut, par les descendants appariés
    descendants_avant: dict[int, set[int]] = {}
    for b in reversed(avant.prefixe):
        ensemble = set()
        for _, e in avant.noeuds[b].parties:
            ensemble.add(e)
            ensemble |= descendants_avant[e]
        descendants_avant[b] = ensemble
    descendants_apres: dict[int, set[int]] = {}
    for a in reversed(apres.prefixe):
        ensemble = set()
        for _, e in apres.noeuds[a].parties:
            ensemble.add(e)
            ensemble |= descendants_apres[e]
        descendants_apres[a] = ensemble
    for a in reversed(apres.prefixe):
        noeud = apres.noeuds[a]
        if a in paires or not noeud.parties:
            continue
        compte = Counter()
        for d in descendants_apres[a]:
            p = paires.get(d)
            courant = avant.noeuds[p].parent if p is not None else None
            while courant is not None:
                if avant.noeuds[courant].type == noeud.type and courant not in pris:
                    compte[courant] += 1
                courant = avant.noeuds[courant].parent
        meilleur = None
        for b, n in sorted(compte.items(), key=lambda x: (-x[1], x[0])):
            dice = 2 * n / max(1, len(descendants_apres[a]) + len(descendants_avant[b]))
            if dice >= dice_min:
                meilleur = b
            break
        if meilleur is not None and meme_calque(a, meilleur):
            lier(a, meilleur)
    # 4. les enfants restants, sous chaque paire
    for a in apres.prefixe:
        b = paires.get(a)
        if b is None:
            continue
        enfants_b = avant.noeuds[b].parties
        libres_b = [(r, e) for r, e in enfants_b if e not in pris]
        enfants_a = apres.noeuds[a].parties
        place_b = {e: j for j, (_, e) in enumerate(enfants_b)}

        def voisins(i: int, e: int) -> int:
            """Combien des deux voisins de l'enfant d'après (rang i) sont appariés aux voisins du candidat d'avant `e` : entre plusieurs
            enfants identiques (deux `ligne_vide{lignes: 2}`, deux `# ---`), celui qui est à la même place (PLAN-AGENT §11.7)."""
            j = place_b[e]
            score = 0
            if i > 0 and j > 0 and paires.get(enfants_a[i - 1][1]) == enfants_b[j - 1][1]:
                score += 1
            if i + 1 < len(enfants_a) and j + 1 < len(enfants_b) and paires.get(enfants_a[i + 1][1]) == enfants_b[j + 1][1]:
                score += 1
            return score

        def le_mieux_place(i: int, candidats: list[int], seuil: int = 0) -> int | None:
            if not candidats:
                return None
            meilleur = max(candidats, key=lambda e: (voisins(i, e), -place_b[e]))
            return meilleur if voisins(i, meilleur) >= seuil else None

        # d'abord les enfants identiques (même hachage : un commentaire, un nom inchangés ont gardé leur texte, même si leur rang a bougé) :
        # ceux dont les deux voisins sont appariés aux voisins du candidat, puis un voisin, puis aucun (`a, [vide], c, [vide], b` après
        # `a, [vide], b` : la ligne vide d'avant reste entre a et c, celle d'entre c et b est neuve) ; puis même rôle exact et même
        # type, puis même rôle général dans l'ordre
        for seuil in (2, 1, 0):
            for i, (role, ea) in enumerate(enfants_a):
                if ea in paires:
                    continue
                hachage = apres.noeuds[ea].hachage
                general = base_du_role(role)[0]
                identique = le_mieux_place(i, [e for r, e in libres_b if e not in pris and avant.noeuds[e].hachage == hachage
                                               and base_du_role(r)[0] == general], seuil)
                if identique is not None and meme_calque(ea, identique):
                    lier_le_sous_arbre(ea, identique)
        for i, (role, ea) in enumerate(enfants_a):
            if ea in paires:
                continue
            type_a = apres.noeuds[ea].type
            exact = next((e for r, e in libres_b if r == role and e not in pris and avant.noeuds[e].type == type_a), None)
            if exact is None:
                general = base_du_role(role)[0]
                exact = le_mieux_place(i, [e for r, e in libres_b if base_du_role(r)[0] == general and e not in pris
                                           and avant.noeuds[e].type == type_a])
            if exact is not None and meme_calque(ea, exact):
                lier(ea, exact)
    # 5. les parents d'enfants appariés
    for a in reversed(apres.prefixe):
        if a in paires:
            continue
        for _, ea in apres.noeuds[a].parties:
            b = paires.get(ea)
            parent = avant.noeuds[b].parent if b is not None else None
            if parent is not None and parent not in pris and avant.noeuds[parent].type == apres.noeuds[a].type and meme_calque(a, parent):
                lier(a, parent)
                break
    return paires


# ═══════════════════════════════ les opérations ═══════════════════════════════

def operations(avant: Arbre, apres: Arbre, paires: dict[int, int], v3: dict[int, int]) -> list[dict]:
    """Les opérations qui transforment l'arbre d'avant en celui d'après (sans texte : ce que le modèle écrirait).

    `v3` : id de l'analyseur (avant) → id V3 du nœud dans la base d'avant. Ce qu'elle fait :
    1. de haut en bas, un `créer_calque` pour chaque calque d'après non apparié (son parent avant lui) ;
    2. de bas en haut, chaque nœud d'après qui n'est pas un calque : apparié et inchangé (même étiquette, mêmes enfants appariés aux
       mêmes rangs), il garde le nœud d'avant ; sinon un `créer` (ou un `renommer` pour une occurrence `nom` dont seul le nom change) ;
       s'il est apparié et que son parent est gardé (un composé inchangé, ou un calque), un `remplacer` à sa place ;
    3. pour chaque calque d'après : les parties (liens) voulues comparées à celles d'avant, chacune ramenée à son remplaçant : `délier`
       ce qui n'y est plus, `lier` ce qui manque ; de même pour ses attributs.
    """
    ops: list[dict] = []
    ref: dict[int, int | str] = {}
    compteur = [0]
    remplacements: dict[int, int | str] = {}       # id V3 d'avant → sa référence neuve

    def neuf() -> str:
        compteur[0] += 1
        return f"${compteur[0]}"

    def ref_calque(identifiant: int | None):
        return None if identifiant is None else ref[identifiant]

    # 1. les calques neufs, parent d'abord ; un calque apparié dont le parent n'est plus le même est déplacé (son `dans→`, takalaya
    #    D108 : une méthode sortie de sa classe)
    for a in apres.prefixe:
        noeud = apres.noeuds[a]
        if not noeud.est_calque:
            continue
        if a in paires:
            ref[a] = v3[paires[a]]
            parent_apres = noeud.calque
            if parent_apres is not None and a != apres.racine and paires.get(parent_apres) != avant.noeuds[paires[a]].calque:
                ops.append({"op": "déplacer", "calque": ref[a], "parent": ref[parent_apres]})
            nom_avant, nom_apres = avant.noeuds[paires[a]].attributs.get("nom"), noeud.attributs.get("nom")
            if a != apres.racine and nom_apres and nom_avant != nom_apres and not nom_apres.startswith("<") and noeud.type != "fichier":
                ops.append({"op": "renommer_calque", "calque": ref[a], "nom": nom_apres})     # takalaya D123
            continue
        ref[a] = neuf()
        attributs = {k: v for k, v in noeud.attributs.items() if k != "nom"}
        ops.append({"op": "créer_calque", "id": ref[a], "type": noeud.type, "parent": ref_calque(noeud.calque),
                    "nom": noeud.attributs.get("nom", "?"), "attributs": attributs, "_après": a})
    # 2. les composés, de bas en haut
    change: dict[int, bool] = {}
    for a in reversed(apres.prefixe):
        noeud = apres.noeuds[a]
        if noeud.est_calque:
            continue
        b = paires.get(a)
        parties_voulues = [(role, ref[e]) for role, e in noeud.parties]
        if b is not None:
            enfants_avant = [(r, e) for r, e in avant.noeuds[b].parties]
            memes_enfants = [(role, paires.get(e)) for role, e in noeud.parties] == enfants_avant
            if memes_enfants and apres.etiquette(a) == avant.etiquette(b):
                change[a] = False
                ref[a] = v3[b]
                continue
        change[a] = True
        ref[a] = neuf()
        if (b is not None and noeud.type == "nom" and not noeud.parties and avant.noeuds[b].type == "nom"
                and {k: v for k, v in noeud.attributs.items() if k not in ("nom", "texte")}
                == {k: v for k, v in avant.noeuds[b].attributs.items() if k not in ("nom", "texte")}):
            ops.append({"op": "renommer", "id": ref[a], "nœud": v3[b], "nom": noeud.attributs["nom"], "_après": a})
        else:
            ops.append({"op": "créer", "id": ref[a], "type": noeud.type, "calque": ref_calque(noeud.calque),
                        "parties": [[r, x] for r, x in parties_voulues], "attributs": dict(noeud.attributs), "_après": a})
        if b is not None:
            remplacements[v3[b]] = ref[a]
    # le remplacement en place : le nœud d'avant reste à sa place sous un parent gardé (décidé une fois tous les parents vus) ; écrit APRÈS
    # les liens des calques (3) : takalaya reconstruit les composés qui contenaient l'ancien nœud et déplace sur le reconstruit les liens
    # de calque qui visent l'ancien (D78) — un `for` dont un appel intérieur change et qui passe de corps#14 à corps#15 doit déjà être
    # lié en corps#15, sinon le `for` reconstruit resterait en corps#14 et l'ancien, lié en corps#15, serait écrit une seconde fois
    a_remplacer: list[dict] = []
    renommes = {o["id"] for o in ops if o["op"] == "renommer"}
    for a in reversed(apres.prefixe):
        noeud = apres.noeuds[a]
        if noeud.est_calque or not change.get(a) or a not in paires:
            continue
        parent = noeud.parent
        if parent is not None and (apres.noeuds[parent].est_calque or not change.get(parent, True)):
            if ref[a] not in renommes:
                a_remplacer.append({"op": "remplacer", "ancien": v3[paires[a]], "nouveau": ref[a]})
    # 3. les liens des calques
    for a in apres.prefixe:
        noeud = apres.noeuds[a]
        if not noeud.est_calque:
            continue
        voulues = [(role, ref[e]) for role, e in noeud.parties]
        if a in paires:
            b = paires[a]
            # (rôle, ce que la version y voit — le remplaçant d'un nœud remplacé —, le nœud lié dans la base)
            liees = [(role, remplacements.get(v3[e], v3[e]), v3[e]) for role, e in avant.noeuds[b].parties]
            attributs_avant = {k: v for k, v in avant.noeuds[b].attributs.items() if k != "nom"}
        else:
            liees, attributs_avant = [], {}
        actuelles = [(role, x) for role, x, _ in liees]
        for role, x, lie in liees:
            if (role, x) not in voulues:
                # le lien de la base vise le nœud d'avant, pas son remplaçant : un `for` remplacé dont le rang passe de corps#9 à
                # corps#10 délie corps#9 → l'ancien `for` (sinon le lien resterait, rendu par le remplaçant, et le `for` serait écrit
                # deux fois)
                ops.append({"op": "délier", "de": ref[a], "rôle": role, "vers": lie})
        for role, x in voulues:
            if (role, x) not in actuelles:
                ops.append({"op": "lier", "de": ref[a], "rôle": role, "vers": x})
        if a in paires:
            attributs_apres = {k: v for k, v in noeud.attributs.items() if k != "nom"}
            for cle in sorted(set(attributs_avant) | set(attributs_apres)):
                if attributs_avant.get(cle) != attributs_apres.get(cle):
                    ops.append({"op": "attribut", "de": ref[a], "clé": cle, "avant": attributs_avant.get(cle),
                                "après": attributs_apres.get(cle)})
    return ops + a_remplacer


# ═══════════════════════════════ le rejeu ═══════════════════════════════

class Executeur:
    """Applique des opérations dans une version d'une base V3 (le traducteur de `vers_v3.py`), et rend le fichier.

    Exemple : `Executeur(t, version).appliquer(ops)` puis `t.m.render_source(fichier, version)`.
    """

    def __init__(self, t, version: int):
        self.t, self.m, self.v = t, t.m, version
        self.neufs: dict[str, int] = {}
        self.types_neufs: dict[int, str] = {}           # nœud neuf → son type (la base ne le connaît pas avant `fold_into`)
        self.parents_neufs: dict[int, int] = {}         # calque neuf → son parent

    def noeud(self, x):
        return self.neufs[x] if isinstance(x, str) else x

    def nom_pris(self, nom: str, parent: int) -> bool:
        """Le nom désigne-t-il déjà, dans la portée du parent même (vue par la version), un symbole ?"""
        symbole = self.m.version_resolve_name(self.v, nom, parent)
        if symbole is None:
            return False
        dans = self.m.vocabulary_id("dans")
        if self.m.is_compound(symbole):
            return next((c for r, c in self.m.version_parts(self.v, symbole) if r == dans), None) == parent
        return self.m.calque_parent(symbole) == parent

    def appliquer(self, ops: list[dict]) -> None:
        for o in ops:
            self.appliquer_une(o)

    def appliquer_une(self, o: dict) -> int | None:
        t, m, v = self.t, self.m, self.v
        sorte = o["op"]
        if sorte == "créer_calque":
            parent, nom = self.noeud(o["parent"]), o["nom"]
            if nom.startswith("<") or self.nom_pris(nom, parent):
                # une compréhension, une lambda (`<listcomp>` : plusieurs par fonction), ou un nom qui désigne déjà un autre symbole du
                # parent (`lg_max = …` puis `def lg_max`) : le calque est nommé par son nom suivi de son identifiant dans les opérations,
                # comme `vers_v3.py` le fait avec l'octet (le texte ne change pas : le nom écrit est la partie `nom`)
                nom = f"{nom}@{o['id']}"
            calque = m.version_create_calque(v, parent, t.types[o["type"]], nom)
            for cle, valeur in (o.get("attributs") or {}).items():
                m.version_accumulate(v, calque, t.role("attribut:" + cle), t.valeur(valeur), 1)
            if o.get("texte") is not None:
                m.version_set_text(v, calque, o["texte"])
            self.neufs[o["id"]] = calque
            self.types_neufs[calque] = o["type"]
            self.parents_neufs[calque] = parent
            return calque
        if sorte == "créer":
            parties = [(t.role(r), self.noeud(x)) for r, x in o["parties"]] + t.parties_d_attributs(o.get("attributs") or {})
            noeud = m.version_occurrence_in(v, self.noeud(o["calque"]), t.types[o["type"]], parties)
            if o.get("texte") is not None:
                m.version_set_text(v, noeud, o["texte"])
            self.neufs[o["id"]] = noeud
            self.types_neufs[noeud] = o["type"]
            return noeud
        if sorte == "renommer":
            ancien = self.noeud(o["nœud"])
            attribut_nom, attribut_texte = t.role("attribut:nom"), t.role("attribut:texte")
            octet, dans = m.vocabulary_id("octet"), m.vocabulary_id("dans")
            parties = [(r, p) for r, p in m.parts(ancien) if r not in (octet, dans, attribut_nom, attribut_texte)]
            parties.append((attribut_nom, t.valeur(o["nom"])))
            noeud = m.version_occurrence_in(v, m.calque_parent(ancien), m.head(ancien), parties)
            if o.get("texte") is not None:
                m.version_set_text(v, noeud, o["texte"])
            m.version_replace(v, ancien, noeud)
            self.neufs[o["id"]] = noeud
            self.types_neufs[noeud] = self.t.type_de(ancien) or "nom"
            return noeud
        if sorte == "remplacer":
            m.version_replace(v, self.noeud(o["ancien"]), self.noeud(o["nouveau"]))
        elif sorte == "déplacer":                            # le `dans→` et le nom d'un calque déplacé (takalaya D108)
            calque, parent = self.noeud(o["calque"]), self.noeud(o["parent"])
            nom = m.name(calque) or ""
            libre = f"{nom.split('@', 1)[0]}@{calque}"      # une compréhension déplacée près d'une autre, un nom déjà pris : un nom libre
            if nom.startswith("<") or self.nom_pris(nom, parent):
                m.version_move_calque(v, calque, parent, libre)
            else:
                try:
                    m.version_move_calque(v, calque, parent)
                except Exception:  # noqa: BLE001 — le nom pris par un calque déplacé plus tôt dans la même version
                    m.version_move_calque(v, calque, parent, libre)
        elif sorte == "renommer_calque":                     # le nom d'un calque apparié qui change (takalaya D123)
            calque = self.noeud(o["calque"])
            try:
                m.version_rename_calque(v, calque, o["nom"])
            except Exception:  # noqa: BLE001 — le nom pris dans le parent (deux définitions du même nom) : un nom libre, comme vers_v3
                m.version_rename_calque(v, calque, f"{o['nom']}@{calque}")
        elif sorte == "lier":
            m.version_accumulate(v, self.noeud(o["de"]), t.role(o["rôle"]), self.noeud(o["vers"]), 1)
        elif sorte == "délier":
            de, role, vers = self.noeud(o["de"]), t.role(o["rôle"]), self.noeud(o["vers"])
            m.version_set(v, de, role, vers, 0)
            # le nœud lié a pu être reconstruit plus tôt dans la version (takalaya D78 : un `renommer` à l'intérieur de l'élément d'une
            # compréhension reconstruit l'élément, et le lien du calque passe au reconstruit, qui a l'étendue de l'ancien) : délier aussi
            # le reconstruit, sinon le calque garderait deux éléments (takalaya D114 : « au plus 1 », 6 fichiers des deux jeux)
            if isinstance(vers, int) and hasattr(m, "version_links_typed"):
                etendue = m.span(vers)
                for r, cible, compte in m.version_links_typed(v, de):
                    if r == role and cible != vers and compte > 0 and etendue is not None and m.version_span(v, cible) == etendue \
                            and m.span(cible) is None:
                        m.version_set(v, de, role, cible, 0)
        elif sorte == "attribut":
            role = t.role("attribut:" + o["clé"])
            if o.get("avant") is not None:
                m.version_set(v, self.noeud(o["de"]), role, t.valeur(o["avant"]), 0)
            if o.get("après") is not None:
                m.version_accumulate(v, self.noeud(o["de"]), role, t.valeur(o["après"]), 1)
        elif sorte == "texte":
            m.version_set_text(v, self.noeud(o["nœud"]), o["texte"])
        else:
            raise ValueError(f"opération inconnue : {sorte}")
        return None


@dataclass
class Modification:
    """Un fichier modifié : son chemin, ses deux textes ; ce que le rejeu a mesuré."""

    chemin: str
    avant: str
    apres: str
    ops: list[dict] = field(default_factory=list)
    niveau: str = ""                    # « règles », « textes des nœuds neufs », « mise en forme », ou l'erreur
    textes: int = 0                     # le nombre d'opérations qui portent un texte
    octets_de_texte: int = 0
    base: tuple | None = None           # (traducteur, calque du fichier) : la base d'avant, pour rejouer encore (en texte, §11.4)
    style: str | None = None            # le style d'écriture (schema.STYLES) ; None : le défaut


def base_d_avant(tk, chemin: str, texte_avant: str, texte_apres: str, style: str | None = None):
    """La base V3 du fichier d'avant seul (schéma, projet, fichier), avec les règles d'attributs des deux côtés (un nœud neuf peut porter
    un attribut que le fichier d'avant n'a nulle part). Rend (traducteur, calque du fichier, arbre d'avant, arbre d'après, table des ids).
    """
    from code_python.vers_v3 import Traducteur
    avant, ops_avant = arbre_du_fichier(chemin, texte_avant, style=style)
    apres, ops_apres = arbre_du_fichier(chemin, texte_apres, style=style)
    t = Traducteur(tk)
    t.traduire_operations("avant", ops_avant)
    t.regles_d_attributs(ops_apres)
    t.regles_d_attributs_des_calques(ops_avant + ops_apres)
    v3 = t.ids["avant"]
    return t, v3[avant.racine], avant, apres, v3


def segment_avec_commentaire(arbre: Arbre, identifiant: int) -> str:
    """Le texte d'un nœud, avec le commentaire qui le suit sur la même ligne (`x = 1;  # un`) quand ce commentaire n'est pas un nœud
    `commentaire_de_fin` du bloc (PLAN-AGENT §11.7 : il l'est presque toujours) : il est alors hors de l'étendue du nœud (dans le texte de
    son parent), et la règle ne l'écrit pas."""
    octets = arbre.octets
    noeud = arbre.noeuds[identifiant]
    if not hasattr(arbre, "_commentaires_ranges"):
        arbre._commentaires_ranges = {n.debut for n in arbre.noeuds.values() if n.type == "commentaire_de_fin"}
    fin = noeud.fin
    i = fin
    while i < len(octets) and octets[i] in b" \t":
        i += 1
    if i < len(octets) and octets[i:i + 1] == b"#" and i not in arbre._commentaires_ranges:
        while i < len(octets) and octets[i:i + 1] != b"\n":
            i += 1
        fin = i
    return octets[noeud.debut:fin].decode("utf-8")


def nouveaux_hauts(ops: list[dict]) -> set[str]:
    """Les nœuds neufs qu'aucun autre nœud neuf ne contient (le haut de chaque morceau neuf)."""
    contenus = {x for o in ops if o["op"] == "créer" for _, x in o["parties"] if isinstance(x, str)}
    contenus |= {o["vers"] for o in ops if o["op"] == "lier" and isinstance(o["de"], str) and isinstance(o["vers"], str)}
    contenus |= {o["id"] for o in ops if o["op"] == "créer_calque" and isinstance(o["parent"], str)}
    return {o["id"] for o in ops if o["op"] in ("créer", "renommer", "créer_calque") and o["id"] not in contenus}


def premier_ecart(a: str, b: str) -> int:
    """L'octet (dans b) où deux textes commencent à différer."""
    ab, bb = a.encode("utf-8"), b.encode("utf-8")
    n = min(len(ab), len(bb))
    i = 0
    while i < n and ab[i:i + 4096] == bb[i:i + 4096]:       # par blocs (comparés en C), puis octet par octet dans le bloc qui diffère
        i += 4096
    i = min(i, n)
    while i < n and ab[i] == bb[i]:
        i += 1
    return i


def rejouer(tk, modification: Modification, essais_mise_en_forme: int = 40, journal: list | None = None) -> Modification:
    """Calcule les opérations d'une modification et les rejoue ; le niveau atteint dit ce qu'il a fallu pour retrouver le texte d'après
    octet pour octet : « règles » (les opérations seules, chaque nœud neuf écrit par sa règle), « textes des nœuds neufs » (le haut de
    chaque morceau neuf porte son texte d'après), « mise en forme » (des nœuds existants reçoivent leur texte d'après, du plus petit qui
    contient le premier écart vers le fichier entier).
    """
    t, fichier, avant, apres, v3 = base_d_avant(tk, modification.chemin, modification.avant, modification.apres, modification.style)
    modification.base = (t, fichier)
    paires = apparier(avant, apres)
    ops = operations(avant, apres, paires, v3)
    modification.ops = ops

    def rendre(liste: list[dict], textes_utiles: dict | None = None) -> str:
        version = t.m.open_version(fichier)
        try:
            executeur = Executeur(t, version)
            executeur.appliquer(liste)
            if textes_utiles is not None:                 # ce que les règles écrivent pour chaque haut de morceau neuf
                for o in liste:
                    if o["op"] in ("créer", "renommer", "créer_calque") and o["id"] in hauts:
                        textes_utiles[o["id"]] = t.m.render_rules(executeur.neufs[o["id"]], version)
            return t.m.render_source(fichier, version)
        finally:
            t.m.drop_version(version)

    hauts = nouveaux_hauts(ops)
    regles: dict[str, str] = {}
    rendu = rendre(ops, regles)
    if rendu == modification.apres:
        modification.niveau = "règles"
        return modification
    # les textes des nœuds neufs : le haut d'un morceau neuf que la règle n'écrit pas comme le texte d'après, ou dont les blancs qui le
    # précèdent (lignes vides, indentation) ne sont pas ceux que la règle met — le texte porte alors ces blancs
    ids_apres = {o["id"]: o["_après"] for o in ops if "_après" in o}
    octets = modification.apres.encode("utf-8")
    # les lignes vides rangées en nœuds `ligne_vide` (PLAN-AGENT §11.7) : leur texte est le leur, pas celui de l'instruction qui suit
    fins_de_vides = {n.fin for n in apres.noeuds.values() if n.type == "ligne_vide" and n.fin is not None}
    avec_textes = []
    for o in ops:
        o = dict(o)
        a = ids_apres.get(o["id"]) if o["op"] in ("créer", "renommer", "créer_calque") and o["id"] in hauts else None
        if a is not None and apres.noeuds[a].debut is not None:
            segment = segment_avec_commentaire(apres, a)
            debut = apres.noeuds[a].debut
            blancs = debut
            while blancs > 0 and octets[blancs - 1] in b" \t\n":
                blancs -= 1
            gap = octets[blancs:debut].decode("utf-8")
            indentation = gap.rsplit("\n", 1)[-1] if "\n" in gap else None
            if "\n" in gap and gap != "\n" + indentation and blancs + gap.index("\n") not in fins_de_vides:
                segment = gap + segment                 # les lignes vides avant une instruction neuve (sans nœud `ligne_vide`)
            if segment != regles.get(o["id"]):
                o["texte"] = segment
        avec_textes.append(o)
    rendu = rendre(avec_textes)
    if rendu == modification.apres:
        modification.ops, modification.niveau = avec_textes, "textes des nœuds neufs"
        return _compter_textes(modification)
    # la mise en forme : le plus petit nœud (apparié ou neuf) qui contient le premier écart reçoit son texte d'après ; s'il l'a déjà,
    # son parent, jusqu'au fichier entier
    inverse = {v: k for k, v in ids_apres.items()}
    deja: set[int] = set()
    for _ in range(essais_mise_en_forme):
        position = premier_ecart(rendu, modification.apres)
        if journal is not None:
            journal.append((modification.apres.encode()[max(0, position - 80):position + 40].decode("utf-8", "replace"),
                            rendu.encode()[max(0, position - 80):position + 40].decode("utf-8", "replace")))
        cible = apres.racine
        for a in apres.prefixe:
            n = apres.noeuds[a]
            if n.debut is not None and n.debut <= position < max(n.fin, n.debut + 1) and (a in paires or a in inverse):
                cible = a
        while cible in deja and cible != apres.racine:
            cible = apres.noeuds[cible].parent
            while cible != apres.racine and cible not in paires and cible not in inverse:
                cible = apres.noeuds[cible].parent
        deja.add(cible)
        noeud = inverse[cible] if cible in inverse else v3[paires[cible]]
        texte = modification.apres if cible == apres.racine else segment_avec_commentaire(apres, cible)
        avec_textes = [o for o in avec_textes if not (o["op"] == "texte" and o["nœud"] == noeud)]
        avec_textes.append({"op": "texte", "nœud": noeud, "texte": texte})
        rendu = rendre(avec_textes)
        if rendu == modification.apres or cible == apres.racine:
            break
    modification.ops = avec_textes
    modification.niveau = "mise en forme" if rendu == modification.apres else "écart"
    return _compter_textes(modification)


def _garde(a: int, apres: Arbre, avant: Arbre, paires: dict[int, int]) -> bool:
    """Le nœud d'après garde-t-il le nœud d'avant (apparié, même étiquette, mêmes enfants appariés) ?"""
    b = paires.get(a)
    if b is None:
        return False
    return ([(r, paires.get(e)) for r, e in apres.noeuds[a].parties] == list(avant.noeuds[b].parties)
            and apres.etiquette(a) == avant.etiquette(b))


def _compter_textes(modification: Modification) -> Modification:
    textes = [o.get("texte") for o in modification.ops if o.get("texte") is not None]
    modification.textes = len(textes)
    modification.octets_de_texte = sum(len(x.encode("utf-8")) for x in textes)
    return modification
