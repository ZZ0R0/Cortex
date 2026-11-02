"""PLAN-FUSION F4 (2 novembre 2026) : un trou de P3 posé comme une tâche du pilote à graphe, avec les candidats de copie dans le calque.

À quoi ça sert : le jeu de trous (`trous/jeu.py` : une fonction du corpus dont un sous-arbre de 1 à 12 nœuds a été retiré, la cible typée
nœud par nœud, l'origine de chaque feuille) donne un million de tâches à cible exacte. Ici, chaque trou devient TROIS pas d'un pilote à
graphe (`code_graphe.Propagation` : le réseau lit un calque de travail — des nœuds de takalaya et leurs arêtes réelles — par propagation,
puis pointe un candidat par décision) :

1. **le squelette** : le calque = la fonction à trou (ses nœuds et arêtes lus dans l'archive, les nœuds retirés remplacés par une marque
   `⟨TROU⟩` attachée au parent par le rôle du site), le fichier, la classe, les noms visibles au site (`visible_names`, le sous-arbre du trou
   exclu) ; décisions : pour chaque nœud de la cible en ordre préfixe, son TYPE parmi ceux que la famille du rôle accepte, chacun de ses
   ATTRIBUTS (contexte, opérateur, sorte…), puis ses ENFANTS rôle par rôle jusqu'à FIN — les règles du schéma (`parties_du_schema`,
   `FAMILLE_VISEE`) sont le masque ;
2. **les feuilles visibles** : le squelette est posé dans le calque (nœuds neufs, arêtes de structure) ; pour chaque feuille de texte (un
   nom, le texte d'un littéral), le pilote POINTE un nœud visible qui porte la valeur — une définition de la portée (paramètre, variable,
   fonction du fichier, membre de la classe, natif), un littéral du fichier, une feuille déjà remplie du squelette — ou répond `⟨ailleurs⟩` ;
3. **la copie** : les feuilles `⟨ailleurs⟩` restent ; le calque reçoit les CANDIDATS DE COPIE — les sous-arbres du corpus de même forme que le
   squelette (ou qu'un de ses sous-arbres), ancrés sur les feuilles déjà remplies (`Corpus.egalites`), venus du fichier, du dépôt ou du
   corpus (`copie:fichier`, `copie:projet`, `copie:corpus`), chacun avec ses nœuds, ses arêtes et ses feuilles, reliés place à place au
   squelette (`même_place`) — et, pour un attribut dont l'objet est un module importé, les membres de ce module (`membre`) ; le pilote
   pointe la feuille du candidat à copier, ou répond `⟨texte⟩` (il faudrait écrire des lettres : hors de ce pas).

Exemple (dev, `EmilStenstrom__nephele/providers/output/terminal.py`, `Provider.output`, trou `print("\\n".join(text))`) : pas 1, 13
décisions (appel ; enfant fonction → nom {contexte=lecture} ; enfant argument → appel ; fonction → attribut {lecture} ; objet → littéral
{sorte=str} ; argument → nom {lecture} ; FIN…) ; pas 2, 4 feuilles : `print` → le natif `print` (calque `python:natifs`), `join` →
⟨ailleurs⟩, `"\\n"` → ⟨ailleurs⟩, `text` → la variable `text` de la fonction ; pas 3 : les candidats `X.Y(Z)` ancrés sur `print` et `text`,
`join` et `"\\n"` pointés dans un candidat.

Ce module : l'état (`CalqueDeTrou`), le vocabulaire des symboles, la traduction de la cible en décisions, et les démonstrations par lots
(`python -m pilote.code_trous demonstrations …`). Le réseau et l'entraînement : `code_trous_reseau.py` ; la mesure : `code_trous_mesurer.py`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_python.schema import FAMILLE_VISEE, parties_du_schema, types_du_schema  # noqa: E402
from connaissance.ingerer import cle as cle_index  # noqa: E402
from connaissance.recherche import Corpus, compose, decompose  # noqa: E402
from mesures.couverture_code import CLES_TEXTE, FEUILLES_MAX  # noqa: E402
from trous.jeu import JeuDeTrous  # noqa: E402

DOSSIER = RACINE_POC / "data" / "jeux" / "pilote" / "trous-graphe"
TOKENISEUR = RACINE_POC / "data" / "modeles" / "pilote-code.tokeniseur.json"
MARQUE = "⟨TROU⟩"

# ─── la ligne d'un nœud : 8 colonnes d'entiers puis les jetons du nom et du texte ───
NOM_MAX, TEXTE_MAX = 6, 8
C_GENRE, C_TYPE, C_ROLE, C_ATTR, C_RANG, C_PROF, C_PARTIES, C_DRAP = range(8)
C_NOM = slice(8, 8 + NOM_MAX)
C_TEXTE = slice(8 + NOM_MAX, 8 + NOM_MAX + TEXTE_MAX)
LARGEUR = 8 + NOM_MAX + TEXTE_MAX
GENRES = 5                       # 0 nœud de la base, 1 trou / squelette, 2 candidat de copie, 3 membre de module, 4 littéral du fichier
G_BASE, G_SQUELETTE, G_COPIE, G_MEMBRE, G_LITTERAL = range(GENRES)
D_CALQUE, D_NEUF, D_REMPLI, D_HORS_BASE, D_NATIF, D_SITE, D_RACINE, D_FONCTION = (1 << k for k in range(8))
DRAPEAUX = 8
RANG_MAX, PROF_MAX, PARTIES_MAX = 63, 15, 7

# ─── les bornes du calque ───
NOEUDS_FONCTION_MAX = 320        # nœuds de la fonction gardés (les plus proches du trou, en octets)
VISIBLES_MAX = {"fonction": 400, "englobante": 160, "classe": 160, "fichier": 160, "natif": 160}   # définitions visibles ajoutées, par provenance
ATTRIBUTS_EXCLUS = {"texte_fstring", "texte", "nom", "alias", "module", "lignes", "colonne"}       # des textes ou des positions, pas des choix
PART_MIN_ATTRIBUT, VALEURS_MAX_ATTRIBUT = 0.02, 40      # un attribut est décidé s'il est porté par ≥ 2 % des nœuds du type et a ≤ 40 valeurs
LITTERAUX_MAX = 48               # littéraux du fichier hors de la fonction, comme pseudo-nœuds
COPIES_PAR_FORME = {"fichier": 6, "projet": 6, "corpus": 8}
COPIES_MAX = 24                  # candidats de copie au plus par trou
MEMBRES_MAX = 96                 # membres d'un module importé ajoutés
PLAFOND_EGALITES = 5000
PLAFOND_SANS_ANCRE = 400         # nœuds lus par base quand aucune feuille n'est connue (le corpus n'est alors qu'un échantillon, par id)

SPECIAUX = ["<pad>", "<inconnu>", "FIN", "⟨ailleurs⟩", "⟨texte⟩", "⟨absent⟩"]
PAD, INCONNU, FIN, AILLEURS, TEXTE, ABSENT = range(6)
ROLES_RENVOI_LUS = ("référence", "appelle", "attribut_de")
ROLES_IGNORES = {"dans", "kind", "octet", "est", "type"}
ROLES_D_ARETE_PROPRES = ["site", "visible:fonction", "visible:englobante", "visible:classe", "visible:fichier", "visible:natif",
                         "visible:littéral", "copie:fichier", "copie:projet", "copie:corpus", "même_place", "rempli", "membre", "module"]
INVERSE = "⁻¹"
TYPES_EXCLUS = {"lambda", "compréhension", "projet", "dossier", "fichier", "natifs", "externes", "natif", "module_externe",
                "membre_externe", "variable", "fonction", "classe"}
TYPES_DE_MEMBRE = {"fonction", "classe", "variable"}


def h64(texte: str) -> int:
    return int.from_bytes(hashlib.blake2b(texte.encode("utf-8"), digest_size=8).digest(), "little")


def seau(n: int) -> int:
    """Le nombre de parties en tranches : 0, 1, 2, 3, 4–5, 6–8, 9–15, 16+."""
    return n if n <= 3 else 4 if n <= 5 else 5 if n <= 8 else 6 if n <= 15 else 7


# ═══════════════════════════════ le schéma vu par le pilote : les règles comme masque ═══════════════════════════════

class Regles:
    """Ce que le schéma Python permet : les types qu'un rôle accepte (par la famille visée), les rôles d'un type (ordonnés ou non), les
    attributs et leurs valeurs vues dans le train (`inventaire`), les clés de feuille de chaque type. Exemple : `types_acceptes("argument")`
    → les 22 types d'expression hors calques ; `roles_de("appel")` → {fonction: non ordonné, argument: ordonné, mot_clé: ordonné,
    commentaire: ordonné}."""

    def __init__(self, inventaire: dict):
        self.types = types_du_schema()
        self.parties = parties_du_schema()
        self.par_famille: dict[str, list[str]] = defaultdict(list)
        for nom, (sorte, famille, _, _) in sorted(self.types.items()):
            if nom not in TYPES_EXCLUS:
                self.par_famille[famille].append(nom)
        self.attributs: dict[str, list[str]] = {t: list(cles) for t, cles in inventaire["attributs"].items()}          # type → clés
        self.valeurs: dict[str, list[str]] = {k: list(v) for k, v in inventaire["valeurs"].items()}                   # "type|clé" → reprs
        self.feuilles: dict[str, list[list[str]]] = {t: [list(x) for x in v] for t, v in inventaire["feuilles"].items()}  # type → variantes

    def types_acceptes(self, role: str) -> list[str]:
        base = role.split("#")[0]
        vise = FAMILLE_VISEE.get(base, "tout")
        if vise == "tout":
            familles = ["expression", "instruction", "structure", "motif", "mise_en_forme"]
        elif isinstance(vise, list):
            familles = vise
        else:
            familles = [vise]
        return [t for f in familles for t in self.par_famille[f]]

    def roles_de(self, type_: str) -> dict[str, bool]:
        return self.parties.get(type_, {})

    def cles_de_feuille(self, type_: str) -> list[list[str]]:
        return self.feuilles.get(type_, [[]])


def inventorier(jeu: JeuDeTrous, trous_max: int = 50_000) -> dict:
    """Les attributs non textuels (type → clés, « type|clé » → valeurs en `repr`), les variantes de clés de feuille par type, vus sur les
    premiers trous du train (rang ≤ 3, lots mélangés à la graine du jeu) : le vocabulaire des décisions d'attribut, déterministe."""
    attributs: dict[str, Counter] = defaultdict(Counter)
    valeurs: dict[str, Counter] = defaultdict(Counter)
    feuilles: dict[str, Counter] = defaultdict(Counter)
    par_type: Counter = Counter()
    n = 0
    for lot in jeu.lots("train", 512, rang_max=3):
        for t in lot:
            n += 1
            for noeud in t["cible"]:
                par_type[noeud["type"]] += 1
                for k, v in noeud["attributs"].items():
                    if k in CLES_TEXTE or k in ATTRIBUTS_EXCLUS:
                        continue
                    attributs[noeud["type"]][k] += 1
                    valeurs[f"{noeud['type']}|{k}"][repr(v)] += 1
                feuilles[noeud["type"]][tuple(fe["clé"] for fe in noeud["feuilles"])] += 1
        if n >= trous_max:
            break
    gardes = {t: [k for k, c_ in c.most_common() if c_ >= PART_MIN_ATTRIBUT * par_type[t] and len(valeurs[f"{t}|{k}"]) <= VALEURS_MAX_ATTRIBUT]
              for t, c in sorted(attributs.items())}
    return {"trous": n,
            "attributs": {t: ks for t, ks in gardes.items() if ks},
            "valeurs": {f"{t}|{k}": [v for v, _ in valeurs[f"{t}|{k}"].most_common(VALEURS_MAX_ATTRIBUT)] for t, ks in gardes.items() for k in ks},
            "feuilles": {t: [list(x) for x, _ in c.most_common()] for t, c in sorted(feuilles.items())}}


# ═══════════════════════════════ le vocabulaire des symboles ═══════════════════════════════

class Vocabulaire:
    """Les symboles que le réseau plonge : spéciaux, `type:*`, `rôle:*`, `attr:<clé>=<repr>`, `clé:*`, `décision:*`, `arête:*` (avec
    inverses). Fixé par le schéma et l'inventaire : le même d'une exécution à l'autre."""

    def __init__(self, regles: Regles):
        self.symboles: list[str] = list(SPECIAUX)
        self.index: dict[str, int] = {s: k for k, s in enumerate(self.symboles)}
        for t in sorted(regles.types):
            self.ajouter(f"type:{t}")
        roles = set(FAMILLE_VISEE) | {r for p in regles.parties.values() for r in p} | {"membre", "nom"}
        for r in sorted(roles):
            self.ajouter(f"rôle:{r}")
        for k, vs in regles.valeurs.items():
            t, c = k.split("|", 1)
            self.ajouter(f"attrclé:{c}")
            for v in vs:
                self.ajouter(f"attr:{c}={v}")
        for c in CLES_TEXTE:
            self.ajouter(f"clé:{c}")
        for variantes in regles.feuilles.values():
            for v in variantes:
                self.ajouter("feuilles:" + ",".join(v))
        for d in ("type", "attr", "enfant", "feuilles", "feuille", "copie"):
            self.ajouter(f"décision:{d}")
        aretes = sorted(roles | set(ROLES_RENVOI_LUS) | set(ROLES_D_ARETE_PROPRES))
        self.premiere_arete = len(self.symboles)
        for r in aretes:
            self.ajouter(f"arête:{r}")
            self.ajouter(f"arête:{r}{INVERSE}")
        self.roles_d_arete = ["<inconnu>"] + [s for s in self.symboles if s.startswith("arête:")]
        self.index_d_arete = {s: k for k, s in enumerate(self.roles_d_arete)}

    def ajouter(self, s: str) -> int:
        if s not in self.index:
            self.index[s] = len(self.symboles)
            self.symboles.append(s)
        return self.index[s]

    def id(self, s: str) -> int:
        return self.index.get(s, INCONNU)

    def arete(self, role: str) -> int:
        return self.index_d_arete.get(f"arête:{role}", 0)

    def __len__(self) -> int:
        return len(self.symboles)


# ═══════════════════════════════ les jetons ═══════════════════════════════

class Jetons:
    """Le BPE du pilote sur le code (`pilote/jetons.py`), n premiers jetons d'un texte, complétés par 0 ; les découpages sont gardés."""

    def __init__(self, chemin: Path = TOKENISEUR):
        from tokenizers import Tokenizer
        self.tok = Tokenizer.from_file(str(chemin))
        self.taille = self.tok.get_vocab_size()
        self.cache: dict[tuple, list[int]] = {}

    def __call__(self, texte: str | None, n: int) -> list[int]:
        if not texte:
            return [0] * n
        k = (texte, n)
        ids = self.cache.get(k)
        if ids is None:
            ids = self.tok.encode(texte[:4 * n + 16]).ids[:n]
            ids = self.cache[k] = ids + [0] * (n - len(ids))
            if len(self.cache) > 200_000:
                self.cache.clear()
        return ids


# ═══════════════════════════════ le monde : les bases, le jeu, le schéma ═══════════════════════════════

class Monde:
    """Tout ce qu'un ouvrier ouvre une fois : les six bases de code (archives mmap, index des formes), le jeu de trous, le tokeniseur, les
    règles et le vocabulaire (relus depuis `DOSSIER/vocabulaire.json` s'il existe, sinon inventoriés et écrits)."""

    def __init__(self, dossier: Path = DOSSIER, jeu: JeuDeTrous | None = None):
        self.dossier = Path(dossier)
        self.corpus = Corpus(["stdlib", "tiers", "commitpackft"])
        self.jeu = jeu or JeuDeTrous()
        self.jetons = Jetons()
        chemin = self.dossier / "vocabulaire.json"
        if chemin.exists():
            inv = json.loads(chemin.read_text(encoding="utf-8"))["inventaire"]
        else:
            inv = inventorier(self.jeu)
        self.regles = Regles(inv)
        self.vocabulaire = Vocabulaire(self.regles)
        if not chemin.exists():
            self.dossier.mkdir(parents=True, exist_ok=True)
            chemin.write_text(json.dumps({"inventaire": inv, "symboles": self.vocabulaire.symboles, "jetons": self.jetons.taille},
                                         ensure_ascii=False), encoding="utf-8")
        from trous.generer import preparer
        self.prep = preparer(self.corpus, journal=lambda *_: None)
        self.bases_par_nom = {b.nom: k for k, b in enumerate(self.corpus.bases)}
        self._noms: dict[tuple[int, int], str] = {}

    # ── lectures d'un nœud dans une base ──
    def nom(self, bn: int, n: int) -> str:
        k = (bn, n)
        if k not in self._noms:
            self._noms[k] = self.corpus.bases[bn].a.name(n) or ""
            if len(self._noms) > 500_000:
                self._noms.clear()
        return self._noms[k]

    def valeur_de(self, bn: int, n: int, type_: str | None, attributs: dict[str, str]) -> str | None:
        """La valeur qu'un nœud donnerait s'il était pointé pour une feuille : le texte d'un littéral, sinon son nom (attribut `nom`, ou le
        nom du calque)."""
        if type_ == "littéral":
            return attributs.get("texte")
        if "nom" in attributs:
            return attributs["nom"]
        b = self.corpus.bases[bn]
        if b.est_calque(n):
            return self.nom(bn, n) or None
        return None


# ═══════════════════════════════ le calque de travail d'un trou ═══════════════════════════════

class Noeud:
    __slots__ = ("ligne", "gid", "valeur", "type", "attributs", "squelette")

    def __init__(self, ligne: list[int], gid: int | None, valeur: str | None, type_: str | None, attributs: dict | None = None,
                 squelette: int | None = None):
        self.ligne, self.gid, self.valeur, self.type, self.attributs, self.squelette = ligne, gid, valeur, type_, attributs or {}, squelette


class CalqueDeTrou:
    """Le calque de travail d'un trou (voir l'en-tête du module) : `noeuds` (lignes), `aretes` [(source, cible, rôle, rang)], l'index des
    nœuds de la base (`par_gid`), les candidats visibles, puis le squelette posé (`poser_squelette`) et les candidats de copie
    (`ajouter_copies`). Construit depuis l'archive de la base du trou (`neighbors_packed`, `visible_names`, `parts`) et les tables du jeu."""

    def __init__(self, monde: Monde, trou: dict):
        self.m = monde
        self.trou = trou
        self.bn = monde.bases_par_nom[trou["base"]]
        self.b = monde.corpus.bases[self.bn]
        self.a = self.b.a
        self.v = monde.vocabulaire
        self.noeuds: list[Noeud] = []
        self.aretes: list[tuple[int, int, str, int]] = []
        self._aretes_vues: set = set()
        self.par_gid: dict[int, int] = {}
        self.visibles: list[tuple[int, str]] = []          # (ligne, sous-origine)
        self.litteraux: list[int] = []                     # lignes des pseudo-nœuds littéraux du fichier
        self.squelette: list[dict] = []                    # les nœuds du squelette posés (pas 2 / 3)
        self.marque: int | None = None
        self.copies: list[dict] = []
        self.membres: dict[int, list[int]] = {}            # ligne de la feuille → lignes des membres de module candidats
        self._construire()

    # ── outils ──
    def _ligne(self, genre: int, type_: str | None, role: str | None, attr: str | None, rang: int, prof: int, parties: int, drap: int,
               nom: str | None, texte: str | None) -> list[int]:
        v, j = self.v, self.m.jetons
        return [genre, v.id(f"type:{type_}") if type_ else 0, v.id(f"rôle:{role}") if role else 0, v.id(attr) if attr else 0,
                min(rang, RANG_MAX), min(prof, PROF_MAX), seau(parties), drap] + j(nom, NOM_MAX) + j(texte, TEXTE_MAX)

    def _arete(self, s: int, t: int, role: str, rang: int = 0) -> None:
        if s < 0 or t < 0 or s == t:
            return
        k = (s, t, role, min(rang, RANG_MAX))
        if k not in self._aretes_vues:
            self._aretes_vues.add(k)
            self.aretes.append(k)

    def _ajouter(self, noeud: Noeud) -> int:
        self.noeuds.append(noeud)
        if noeud.gid is not None:
            self.par_gid[noeud.gid] = len(self.noeuds) - 1
        return len(self.noeuds) - 1

    @staticmethod
    def _role_et_rang(nom: str) -> tuple[str, int]:
        if "#" in nom:
            base, r = nom.rsplit("#", 1)
            return base, int(r) if r.isdigit() else 0
        return nom, 0

    def _attr_symbole(self, type_: str | None, attributs: dict) -> str | None:
        for k in self.m.regles.attributs.get(type_ or "", []):
            if k in attributs:
                return f"attr:{k}={attributs[k]!r}"
        return None

    # ── lecture d'un lot de nœuds d'une base : types, attributs, arêtes de structure ──
    def _lire(self, bn: int, ids: list[int], aretes: bool = True) -> tuple[dict[int, str | None], dict[int, dict], list[tuple[int, str, int, int]]]:
        """Pour des nœuds d'une base : type, attributs (nom, texte, contexte…, en texte), et les arêtes (source, rôle, cible, rang) de
        structure et de renvoi entre eux — une lecture `neighbors_packed` des arêtes SORTANTES seulement (un natif ou une fonction reçoit
        des milliers de `référence` / `appelle` entrants : inutiles ici, les parties d'un parent sont ses arêtes sortantes)."""
        b = self.m.corpus.bases[bn]
        a = b.a
        if not ids:
            return {}, {}, []
        brut = np.frombuffer(a.neighbors_packed(list(ids), None, None, False), dtype=np.uint32).reshape(-1, 4)
        types = {n: b.type_de(n) for n in ids}
        attributs: dict[int, dict] = {n: {} for n in ids}
        sortie: list[tuple[int, str, int, int]] = []
        if not len(brut):
            return types, attributs, sortie
        roles_uniques, inverse = np.unique(brut[:, 1], return_inverse=True)
        noms_r = [b.nom_de_role(int(r)) for r in roles_uniques.tolist()]
        est_attribut = np.array([x.startswith("attribut:") for x in noms_r], dtype=bool)[inverse]
        f0 = brut[:, 3] == 0
        for s_, c_, k in zip(brut[f0 & est_attribut, 0].tolist(), brut[f0 & est_attribut, 2].tolist(), inverse[f0 & est_attribut].tolist()):
            attributs[s_][noms_r[k][9:]] = self.m.nom(bn, c_)
        if not aretes:
            return types, attributs, sortie
        ens = set(ids)
        garde = (f0 & ~est_attribut) | ((brut[:, 3] == 1) & np.isin(inverse, [k for k, x in enumerate(noms_r) if x in ROLES_RENVOI_LUS]))
        for s_, c_, k, f_ in zip(brut[garde, 0].tolist(), brut[garde, 2].tolist(), inverse[garde].tolist(), brut[garde, 3].tolist()):
            nom_r = noms_r[k]
            if c_ not in ens:
                continue
            if f_ == 0:
                if nom_r in ROLES_IGNORES:
                    continue
                base, rang = self._role_et_rang(nom_r)
                if base == "fonction" and types.get(s_) == "appel" and types.get(c_) in ("fonction", "classe"):
                    continue                                                  # la projection appelant → fonction, pas une partie
                sortie.append((s_, base, c_, rang))
            else:
                sortie.append((s_, nom_r, c_, 0))
        return types, attributs, sortie

    # ── la construction ──
    def _construire(self) -> None:
        t, m = self.trou, self.m
        a, b, bn = self.a, self.b, self.bn
        fonction, fichier = t["fonction"]["calque"], t["fonction"]["fichier_calque"]
        trou_ids = set(t["ids_base"])
        site_parent = t["trou"]["parent"]
        # 1. les nœuds de la fonction (les plus proches du trou si elle est grande), hors du trou
        membres = [n for n in a.calque_members(fonction) if n not in trou_ids]
        if len(membres) > NOEUDS_FONCTION_MAX:
            debut = t["trou"]["début"]
            def distance(n):
                e = a.span(n)
                return abs((e[1] if e else debut) - debut)
            membres = sorted(membres, key=distance)[:NOEUDS_FONCTION_MAX]
        if site_parent not in membres and site_parent not in trou_ids:
            membres.append(site_parent)
        classe = a.calque_parent(fonction)
        classe = classe if classe is not None and b.type_de(classe) == "classe" else None
        calques = [fonction] + ([classe] if classe is not None else []) + [fichier]
        ids = list(dict.fromkeys(membres + calques))
        types, attributs, aretes = self._lire(bn, ids)
        # la profondeur : la fonction à 1, ses parties à 2…, par la chaîne des parents de structure
        parent_de = {c_: s_ for s_, r, c_, _ in aretes if r not in ROLES_RENVOI_LUS}
        prof_cache: dict[int, int] = {fichier: 0, fonction: 1}
        if classe is not None:
            prof_cache[classe] = 1
            prof_cache[fonction] = 2
        def prof(n, garde=0):
            if n in prof_cache:
                return prof_cache[n]
            p = parent_de.get(n)
            prof_cache[n] = (prof(p, garde + 1) + 1) if p is not None and garde < 40 else prof_cache[fonction] + 1
            return prof_cache[n]
        role_de: dict[int, tuple[str, int]] = {c_: (r, g) for s_, r, c_, g in aretes if r not in ROLES_RENVOI_LUS}
        nb_parties = Counter(s_ for s_, r, _, _ in aretes if r not in ROLES_RENVOI_LUS)
        for n in ids:
            ty = types.get(n)
            at = attributs.get(n, {})
            d = 0
            est_calque = b.est_calque(n)
            if est_calque:
                d |= D_CALQUE
            if n == site_parent:
                d |= D_SITE
            if n == fonction:
                d |= D_FONCTION
            role, rang = role_de.get(n, (None, 0))
            nom = self.m.nom(bn, n) if est_calque else at.get("nom")
            texte = at.get("texte") or at.get("opérateur")
            ligne = self._ligne(G_BASE, ty, role, self._attr_symbole(ty, at), rang, prof(n), nb_parties.get(n, 0), d, nom, texte)
            self._ajouter(Noeud(ligne, compose(bn, n), m.valeur_de(bn, n, ty, at), ty, at))
        for s_, r, c_, g in aretes:
            self._arete(self.par_gid[compose(bn, s_)], self.par_gid[compose(bn, c_)], r, g)
        k_f = self.par_gid[compose(bn, fonction)]
        for n in membres:
            if parent_de.get(n) is None and n != fonction:
                self._arete(self.par_gid[compose(bn, n)], k_f, "dans")
        if classe is not None:
            self._arete(k_f, self.par_gid[compose(bn, classe)], "dans")
            self._arete(self.par_gid[compose(bn, classe)], self.par_gid[compose(bn, fichier)], "dans")
        else:
            self._arete(k_f, self.par_gid[compose(bn, fichier)], "dans")
        # 2. la marque du trou, attachée au parent par le rôle du site
        role_site, rang_site = self._role_et_rang(t["trou"]["rôle"])
        ligne = self._ligne(G_SQUELETTE, None, role_site, None, rang_site, prof(site_parent) + 1 if site_parent in prof_cache or site_parent in parent_de else 2,
                            0, D_NEUF | D_RACINE, None, None)
        self.marque = self._ajouter(Noeud(ligne, None, None, None))
        self.site_ligne = self.par_gid.get(compose(bn, site_parent), k_f)
        self._arete(self.site_ligne, self.marque, "site", rang_site)
        self._arete(self.site_ligne, self.marque, role_site, rang_site)
        # 3. les noms visibles au site (le sous-arbre du trou exclu), par provenance
        try:
            visibles = a.visible_names(fonction, list(trou_ids))
        except Exception:  # noqa: BLE001
            visibles = []
        englobantes = set()
        c = a.calque_parent(fonction)
        while c is not None and c != fichier:
            englobantes.add(c)
            c = a.calque_parent(c)
        natifs = None
        groupes: dict[str, list[tuple[str, int]]] = {"fonction": [], "englobante": [], "classe": [], "fichier": [], "natif": []}
        for nom, n, cal in visibles:
            if n in trou_ids:
                continue
            if cal == fonction:
                sous = "fonction"
            elif cal == classe:
                sous = "classe"
            elif cal in englobantes:
                sous = "englobante"
            elif cal == fichier:
                sous = "fichier"
            else:
                if natifs is None:
                    natifs = b.type_de(cal) == "natifs"
                sous = "natif" if b.type_de(cal) == "natifs" else "fichier"
            groupes[sous].append((nom, n))
        # les membres de la classe (pour `self.x`) : les définitions du calque de la classe
        if classe is not None:
            for n in a.calque_members(classe):
                if n not in trou_ids and (b.est_calque(n) or b.type_de(n) == "variable"):
                    nom = self.m.nom(bn, n)
                    if nom:
                        groupes["classe"].append((nom, n))
        a_lire = []
        for sous in ("fonction", "englobante", "classe", "fichier", "natif"):
            for nom, n in groupes[sous][:VISIBLES_MAX[sous]]:
                g = compose(bn, n)
                if g not in self.par_gid:
                    a_lire.append((n, sous, nom))
                else:
                    self.visibles.append((self.par_gid[g], sous))
                    self._arete(self.marque, self.par_gid[g], f"visible:{sous}")
        if a_lire:
            types2, attributs2, _ = self._lire(bn, [n for n, _, _ in a_lire], aretes=False)
            for n, sous, nom in a_lire:
                ty = types2.get(n)
                at = attributs2.get(n, {})
                d = (D_CALQUE if b.est_calque(n) else 0) | (D_NATIF if sous == "natif" else 0)
                nom_ = nom or self.m.nom(bn, n) or at.get("nom")
                k = self._ajouter(Noeud(self._ligne(G_BASE, ty, None, self._attr_symbole(ty, at), 0, 0 if sous in ("fichier", "natif") else 1,
                                                    0, d, nom_, at.get("texte")), compose(bn, n), nom_, ty, at))
                self.visibles.append((k, sous))
                self._arete(self.marque, k, f"visible:{sous}")
        # 4. les littéraux du fichier hors de la fonction (pseudo-nœuds : leur texte est leur valeur)
        table = m.jeu.table(t["base"], t["fichier"]) or {}
        dans_fonction = {n.valeur for n in self.noeuds if n.type == "littéral" and n.valeur}
        debut_f, fin_f = t["fonction"]["début"], t["fonction"]["fin"]
        vus = set()
        for texte, octet in sorted(table.get("littéraux", ()), key=lambda p: abs(p[1] - t["trou"]["début"])):
            if texte in vus or texte in dans_fonction or debut_f <= octet < fin_f or (t["trou"]["début"] <= octet < t["trou"]["fin"]):
                continue
            vus.add(texte)
            k = self._ajouter(Noeud(self._ligne(G_LITTERAL, "littéral", None, None, 0, 0, 0, 0, None, texte), None, texte, "littéral",
                                    {"texte": texte}))
            self.litteraux.append(k)
            self._arete(self.marque, k, "visible:littéral")
            if len(self.litteraux) >= LITTERAUX_MAX:
                break
        self.imports: dict[str, str] = table.get("imports", {})

    def cloner(self) -> "CalqueDeTrou":
        """Une copie indépendante de l'état mutable (nœuds, arêtes, index, squelette, copies), les bases et le monde partagés."""
        import copy as _copy
        c = CalqueDeTrou.__new__(CalqueDeTrou)
        c.__dict__.update(self.__dict__)
        c.noeuds = [Noeud(list(n.ligne), n.gid, n.valeur, n.type, dict(n.attributs), n.squelette) for n in self.noeuds]
        c.aretes = list(self.aretes)
        c._aretes_vues = set(self._aretes_vues)
        c.par_gid = dict(self.par_gid)
        c.visibles = list(self.visibles)
        c.litteraux = list(self.litteraux)
        c.squelette = _copy.deepcopy(self.squelette)
        c.copies = _copy.deepcopy(self.copies)
        c.membres = {k: list(v) for k, v in self.membres.items()}
        return c

    # ── les tableaux que le réseau lit ──
    def lignes(self) -> np.ndarray:
        return np.array([n.ligne for n in self.noeuds], dtype=np.int32)

    def aretes_tableau(self) -> np.ndarray:
        if not self.aretes:
            return np.zeros((0, 4), dtype=np.int32)
        sortie = []
        for s, t, r, g in self.aretes:
            sortie.append((s, t, self.v.arete(r), g))
            sortie.append((t, s, self.v.arete(r + INVERSE), g))
        return np.array(sortie, dtype=np.int32)

    # ── pas 2 : poser le squelette ──
    def poser_squelette(self, squelette: list[dict]) -> None:
        """Le squelette (liste en ordre préfixe de {type, rôle, attributs, enfants: [indices], feuilles: [{clé, valeur}]}) prend la place de
        la marque : sa racine garde la ligne de la marque (type et attributs renseignés), chaque autre nœud est un nœud neuf ; les arêtes de
        structure parent → enfant portent le rôle et le rang ; une feuille remplie porte sa valeur dans son nom et une arête `rempli` vers
        le nœud pointé (`feuille["ligne"]`)."""
        self.squelette = squelette
        prof_marque = self.noeuds[self.marque].ligne[C_PROF]
        lignes: list[int] = []
        for i, n in enumerate(squelette):
            role, rang = self._role_et_rang(n["rôle"])
            prof = prof_marque + n.get("profondeur", 0)
            valeur = next((fe.get("valeur") for fe in n["feuilles"] if fe.get("valeur") is not None), None)
            at = dict(n["attributs"])
            d = D_NEUF | (D_RACINE if i == 0 else 0) | (D_REMPLI if valeur is not None else 0)
            texte = valeur if n["type"] == "littéral" else at.get("opérateur")
            nom = valeur if n["type"] != "littéral" else None
            ligne = self._ligne(G_SQUELETTE, n["type"], role, self._attr_symbole(n["type"], at), rang, prof, len(n["enfants"]), d, nom, texte)
            if i == 0:
                self.noeuds[self.marque] = Noeud(ligne, None, valeur, n["type"], at, 0)
                k = self.marque
            else:
                k = self._ajouter(Noeud(ligne, None, valeur, n["type"], at, i))
            lignes.append(k)
            n["ligne"] = k
        for i, n in enumerate(squelette):
            for e in n["enfants"]:
                role, rang = self._role_et_rang(squelette[e]["rôle"])
                self._arete(lignes[i], lignes[e], role, rang)
            for fe in n["feuilles"]:
                if fe.get("ligne") is not None and fe["ligne"] >= 0:
                    self._arete(lignes[i], fe["ligne"], "rempli")
        self.lignes_du_squelette = lignes

    # ── pas 3 : les candidats de copie et les membres de module ──
    def ajouter_copies(self, avec_copie: bool = True, avec_membres: bool = True) -> dict:
        """Pour chaque nœud composé du squelette (0 < feuilles ≤ 12), les sous-arbres de même forme dans les bases d'entraînement, ancrés sur
        les feuilles déjà remplies (`Corpus.egalites` : au moins les places connues égales ; sans place connue, le fichier et le dépôt seuls),
        hors du trou, hors des fichiers de dev et de test ; chaque candidat est ajouté avec ses nœuds et ses arêtes, relié au nœud du
        squelette par `copie:<provenance>` (rang = places égales) et feuille à feuille par `même_place`. Puis, pour une feuille `nom` d'un
        attribut dont l'objet est un nom rempli par un import du fichier, les membres du module (`membre`). Rend des comptes."""
        comptes = {"formes": 0, "candidats": 0, "membres": 0, "ms_egalites": 0.0}
        sq = self.squelette
        feuilles_de: dict[int, list[tuple[int, dict]]] = {}        # nœud du squelette → ses feuilles (indice du nœud, feuille) en préfixe
        def feuilles_sous(i: int) -> list[tuple[int, dict]]:
            if i in feuilles_de:
                return feuilles_de[i]
            s = [(i, fe) for fe in sq[i]["feuilles"]]
            for e in sq[i]["enfants"]:
                s += feuilles_sous(e)
            feuilles_de[i] = s
            return s
        formes = self._formes_du_squelette()
        a_remplir = {(i, fe["clé"]) for i, n in enumerate(sq) for fe in n["feuilles"] if fe.get("valeur") is None}
        if avec_copie and a_remplir:
            budget = COPIES_MAX
            for i, n in enumerate(sq):
                if budget <= 0:
                    break
                if not n["enfants"]:
                    continue
                fs = feuilles_sous(i)
                L = len(fs)
                if not (0 < L <= FEUILLES_MAX) or not any((j, fe["clé"]) in a_remplir for j, fe in fs):
                    continue
                forme = formes[i]
                vecteur = tuple(fe["valeur"] if fe.get("valeur") is not None else "\0" for _, fe in fs)
                connues = sum(1 for _, fe in fs if fe.get("valeur") is not None)
                comptes["formes"] += 1
                t0 = time.perf_counter()
                candidats = self._candidats_de_forme(forme, vecteur, connues, L)
                comptes["ms_egalites"] += (time.perf_counter() - t0) * 1e3
                for cand in candidats[:min(budget, sum(COPIES_PAR_FORME.values()))]:
                    if self._ajouter_candidat(cand, n["ligne"], fs):
                        budget -= 1
                        comptes["candidats"] += 1
        if avec_membres:
            comptes["membres"] = self._ajouter_membres(a_remplir)
        return comptes

    def _formes_du_squelette(self) -> list[str]:
        """L'empreinte de forme (`mesures.couverture_code.formes` : type, attributs non textuels, (rôle, forme de l'enfant)…) de chaque
        nœud du squelette, et le nombre de feuilles sous lui."""
        sq = self.squelette
        formes: list[str | None] = [None] * len(sq)
        def f(i: int) -> str:
            if formes[i] is not None:
                return formes[i]
            n = sq[i]
            attrs = tuple(sorted((k, repr(v)) for k, v in n["attributs"].items() if k not in CLES_TEXTE))
            enfants = tuple((sq[e]["rôle"], f(e)) for e in n["enfants"])
            formes[i] = hashlib.blake2b(repr((n["type"], attrs, enfants)).encode(), digest_size=8).hexdigest()
            return formes[i]
        for i in range(len(sq)):
            f(i)
        return formes

    def _candidats_de_forme(self, forme: str, vecteur: tuple, connues: int, L: int) -> list[dict]:
        """Les nœuds de même forme « s » dans les bases d'entraînement : avec au moins `connues` places égales (sans place connue : les
        premiers nœuds de la forme par id, `PLAFOND_SANS_ANCRE` par base — un échantillon, pas un choix), hors du trou, hors des fichiers non autorisés (dev, test, talons,
        autre version du fichier), rangés par (provenance : fichier, projet, corpus ; places égales décroissantes ; nœud) et bornés par
        provenance (`COPIES_PAR_FORME`)."""
        m, t = self.m, self.trou
        c = m.corpus
        mon_fi = t["fichier"]
        trou_ids = set(t["ids_base"])
        prep = m.prep
        mon_emp = prep[t["base"]]["empreinte"][mon_fi]
        ma_fam = prep[t["base"]]["famille"][mon_fi]
        mon_projet = t["projet"]
        sortie: dict[str, list] = {"fichier": [], "projet": [], "corpus": []}
        for b in c.bases:
            if "places" not in b.index or b.nom not in prep:
                continue
            cand, compte, fich = c.egalites(b, "s", forme, vecteur, max(connues, 0), plafond=PLAFOND_EGALITES if connues else PLAFOND_SANS_ANCRE)
            if not len(cand):
                continue
            fich = fich.astype(np.int64)
            p = prep[b.nom]
            soi = mon_fi if b.nom == t["base"] else -1
            garde = p["autorise"][fich] & ((p["cote"][fich] == 0) | (fich == soi))
            garde &= (p["empreinte"][fich] != mon_emp) | (fich == soi)
            garde &= (p["famille"][fich] != ma_fam) | (fich == soi)
            if b.nom == t["base"]:
                garde &= ~np.isin(cand, list(trou_ids))
            cand, compte, fich = cand[garde], compte[garde], fich[garde]
            for n, k, f in zip(cand.tolist(), compte.tolist(), fich.tolist()):
                if b.nom == t["base"] and f == mon_fi:
                    prov = "fichier"
                elif b.nom == t["base"] and b.fichiers[f]["projet"] == mon_projet:
                    prov = "projet"
                else:
                    prov = "corpus"
                sortie[prov].append((-int(k), b.numero, int(n), {"gid": compose(b.numero, int(n)), "égales": int(k), "provenance": prov}))
        resultat = []
        for prov in ("fichier", "projet", "corpus"):
            for _, _, _, d in sorted(sortie[prov], key=lambda x: x[:3])[:COPIES_PAR_FORME[prov]]:
                resultat.append(d)
        return resultat

    def _ajouter_candidat(self, cand: dict, ligne_squelette: int, fs: list[tuple[int, dict]]) -> bool:
        """Le sous-arbre d'un candidat lu dans sa base (`arbre_du_noeud`), ajouté nœud par nœud (lignes, arêtes de structure), relié au nœud
        du squelette par `copie:<provenance>` et feuille à feuille (ordre préfixe, mêmes clés) par `même_place` ; faux si la forme ne
        s'aligne pas (un calque dedans) ou si le candidat est déjà là."""
        gid = cand["gid"]
        if gid in self.par_gid:
            return False
        try:
            arbre, exact = self.m.corpus.arbre_du_noeud(gid)
        except Exception:  # noqa: BLE001
            return False
        bn = gid >> 40
        b = self.m.corpus.bases[bn]
        from mesures.couverture_code import feuilles as feuilles_arbre
        fc = feuilles_arbre(arbre, arbre.racine)
        if len(fc) != len(fs) or any(k != fe["clé"] for (_, k, _), (_, fe) in zip(fc, fs)):
            return False
        racine_prof = self.noeuds[ligne_squelette].ligne[C_PROF]
        prof: dict[int, int] = {arbre.racine: racine_prof}
        lignes: dict[int, int] = {}
        for x in arbre.prefixe:
            n = arbre.noeuds[x]
            if n.parent is not None:
                prof[x] = prof.get(n.parent, racine_prof) + 1
            role, rang = (self._role_et_rang(next(r for r, e in arbre.noeuds[n.parent].parties if e == x)) if n.parent is not None
                          else (self.squelette[0]["rôle"].split("#")[0] if ligne_squelette == self.marque else None, 0))
            at = {k: (str(v) if not isinstance(v, (list, dict)) else repr(v)) for k, v in n.attributs.items()}
            valeur = at.get("texte") if n.type == "littéral" else at.get("nom")
            d = D_HORS_BASE if bn != self.bn else 0
            ligne = self._ligne(G_COPIE, n.type, role, self._attr_symbole(n.type, at), rang, prof[x], len(n.parties), d,
                                valeur if n.type != "littéral" else None, valeur if n.type == "littéral" else at.get("opérateur"))
            lignes[x] = self._ajouter(Noeud(ligne, compose(bn, x), valeur, n.type, at))
        for x in arbre.prefixe:
            for r, e in arbre.noeuds[x].parties:
                role, rang = self._role_et_rang(r)
                self._arete(lignes[x], lignes[e], role, rang)
        self._arete(ligne_squelette, lignes[arbre.racine], f"copie:{cand['provenance']}", cand["égales"])
        paires = []
        for (x, k, v), (j, fe) in zip(fc, fs):
            self._arete(lignes[x], self.squelette[j]["ligne"], "même_place")
            paires.append((j, fe["clé"], lignes[x]))
        self.copies.append({"gid": gid, "provenance": cand["provenance"], "égales": cand["égales"], "racine": lignes[arbre.racine],
                            "paires": paires, "squelette": ligne_squelette})
        return True

    def _ajouter_membres(self, a_remplir: set) -> int:
        """Pour chaque feuille `nom` d'un `attribut` dont l'objet est un `nom` rempli par un nom importé du fichier (`imports` de la table :
        nom local → chemin pointé), les membres du module (fonctions, classes, variables nommées, `MEMBRES_MAX` au plus) ; rend le compte."""
        sq = self.squelette
        n_ajoutes = 0
        for i, n in enumerate(sq):
            if n["type"] != "attribut" or (i, "nom") not in a_remplir:
                continue
            objet = next((e for e in n["enfants"] if sq[e]["rôle"] == "objet"), None)
            if objet is None or sq[objet]["type"] != "nom":
                continue
            valeur = next((fe.get("valeur") for fe in sq[objet]["feuilles"] if fe["clé"] == "nom"), None)
            if not valeur or valeur not in self.imports:
                continue
            chemin = self.imports[valeur]
            depot = self.trou["projet"] if self.trou["base"] == "commitpackft" else None
            try:
                gid = self.m.corpus.module(chemin, depot)
            except Exception:  # noqa: BLE001
                gid = None
            if gid is None:
                continue
            bn, mod = decompose(gid)
            b = self.m.corpus.bases[bn]
            if gid in self.par_gid:
                k_mod = self.par_gid[gid]
            else:
                k_mod = self._ajouter(Noeud(self._ligne(G_MEMBRE, b.type_de(mod), None, None, 0, 0, 0, D_CALQUE | (D_HORS_BASE if bn != self.bn else 0),
                                                        self.m.nom(bn, mod), None), gid, self.m.nom(bn, mod), b.type_de(mod)))
                objet_ligne = sq[objet]["ligne"]
                self._arete(objet_ligne, k_mod, "module")
            try:
                membres = b.a.calque_members(mod)
            except Exception:  # noqa: BLE001
                membres = []
            lignes_membres = []
            vus = set()
            for x in membres:
                ty = b.type_de(x)
                if ty not in TYPES_DE_MEMBRE:
                    continue
                nom = self.m.nom(bn, x)
                if not nom or nom in vus or nom.startswith("__"):
                    continue
                vus.add(nom)
                g = compose(bn, x)
                if g in self.par_gid:
                    k = self.par_gid[g]
                else:
                    k = self._ajouter(Noeud(self._ligne(G_MEMBRE, ty, None, None, 0, 1, 0, (D_CALQUE if ty != "variable" else 0) | (D_HORS_BASE if bn != self.bn else 0),
                                                        nom, None), g, nom, ty))
                    self._arete(k_mod, k, "membre")
                lignes_membres.append(k)
                n_ajoutes += 1
                if len(lignes_membres) >= MEMBRES_MAX:
                    break
            if lignes_membres:
                self.membres[n["ligne"]] = lignes_membres
        return n_ajoutes

    # ── les candidats d'une feuille ──
    def candidats_visibles(self, remplies: list[int]) -> list[int]:
        """Les lignes pointables au pas 2 : les définitions visibles, les littéraux de la fonction et du fichier, les feuilles déjà remplies
        du squelette (`remplies` : lignes)."""
        litteraux_fonction = [k for k, n in enumerate(self.noeuds) if n.type == "littéral" and n.ligne[C_GENRE] == G_BASE and n.valeur]
        return list(dict.fromkeys([k for k, _ in self.visibles] + litteraux_fonction + self.litteraux + remplies))

    def candidats_de_copie(self, i: int, cle_: str) -> list[tuple[int, int]]:
        """Les lignes des feuilles de candidats à la même place que la feuille (i, clé) du squelette, avec le nombre de places égales du
        candidat ; puis les membres de module pour cette feuille."""
        sortie = []
        for c in self.copies:
            for j, k, ligne in c["paires"]:
                if j == i and k == cle_:
                    sortie.append((ligne, c["égales"]))
        ligne_sq = self.squelette[i]["ligne"]
        for k in self.membres.get(ligne_sq, []):
            sortie.append((k, 0))
        return sortie


# ═══════════════════════════════ la cible en décisions ═══════════════════════════════

def squelette_de_la_cible(cible: list[dict]) -> list[dict]:
    """La cible du jeu (ordre préfixe : type, rôle, attributs, enfants, feuilles avec valeur et origine) recopiée en squelette, les valeurs
    des feuilles retirées (`valeur: None`), la profondeur de chaque nœud posée."""
    sq = []
    for n in cible:
        sq.append({"type": n["type"], "rôle": n["rôle"], "attributs": dict(n["attributs"]), "enfants": list(n["enfants"]),
                   "feuilles": [{"clé": fe["clé"], "valeur": None, "ligne": None, "cible": fe["valeur"], "origine": fe["origine"],
                                 "sous": fe.get("sous", "")} for fe in n["feuilles"]], "profondeur": 0})
    def prof(i, p):
        sq[i]["profondeur"] = p
        for e in sq[i]["enfants"]:
            prof(e, p + 1)
    if sq:
        prof(0, 0)
    return sq


def decisions_du_squelette(regles: Regles, v: Vocabulaire, site_role: str, site_ligne: int, squelette: list[dict] | None,
                           ) -> list[dict]:
    """Les décisions du pas 1 pour un squelette donné (démonstration) : pour chaque nœud en ordre préfixe, `type` (candidats : les types
    acceptés par la famille du rôle), chaque `attr` (valeurs vues pour (type, clé) + ⟨absent⟩), `feuilles` (si le type a plusieurs variantes
    de clés), puis `enfant` rôle par rôle (les rôles du type non épuisés + FIN). Chaque décision : {sorte, contexte, noeud, candidats:
    [(ligne, symbole, rang)], corrects: [indices]}. Avec `squelette` None : seulement la première décision (l'inférence les déroule)."""
    decisions = []
    def noeud(i: int, role: str) -> None:
        n = squelette[i]
        base = role.split("#")[0]
        types = regles.types_acceptes(base) or regles.par_famille["expression"]
        cands = [(-1, v.id(f"type:{t}"), 0) for t in types]
        decisions.append({"sorte": v.id("décision:type"), "contexte": v.id(f"rôle:{base}"), "noeud": site_ligne, "candidats": cands,
                          "corrects": [k for k, t in enumerate(types) if t == n["type"]], "attendu": n["type"]})
        for cle_ in regles.attributs.get(n["type"], []):
            valeurs = regles.valeurs.get(f"{n['type']}|{cle_}", [])
            cands = [(-1, v.id(f"attr:{cle_}={x}"), 0) for x in valeurs] + [(-1, ABSENT, 0)]
            voulu = repr(n["attributs"][cle_]) if cle_ in n["attributs"] else None
            corrects = [k for k, x in enumerate(valeurs) if x == voulu] if voulu is not None else [len(valeurs)]
            decisions.append({"sorte": v.id("décision:attr"), "contexte": v.id(f"attrclé:{cle_}"), "noeud": site_ligne, "candidats": cands,
                              "corrects": corrects, "attendu": voulu})
        variantes = regles.cles_de_feuille(n["type"])
        if len(variantes) > 1:
            cands = [(-1, v.id("feuilles:" + ",".join(x)), 0) for x in variantes]
            voulu = [fe["clé"] for fe in n["feuilles"]]
            decisions.append({"sorte": v.id("décision:feuilles"), "contexte": v.id(f"type:{n['type']}"), "noeud": site_ligne,
                              "candidats": cands, "corrects": [k for k, x in enumerate(variantes) if x == voulu], "attendu": voulu})
        roles = regles.roles_de(n["type"])
        uses: Counter = Counter()
        for e in n["enfants"] + [None]:
            permis = [r for r, ordonne in roles.items() if ordonne or uses[r] == 0]
            cands = [(-1, v.id(f"rôle:{r}"), 0) for r in permis] + [(-1, FIN, 0)]
            if e is None:
                corrects = [len(permis)]
                attendu = "FIN"
            else:
                attendu = squelette[e]["rôle"].split("#")[0]
                corrects = [k for k, r in enumerate(permis) if r == attendu]
                uses[attendu] += 1
            decisions.append({"sorte": v.id("décision:enfant"), "contexte": v.id(f"type:{n['type']}"), "noeud": site_ligne, "candidats": cands,
                              "corrects": corrects, "attendu": attendu})
            if e is not None:
                noeud(e, squelette[e]["rôle"])
    if squelette:
        noeud(0, site_role)
    return decisions


def decisions_des_feuilles(calque: CalqueDeTrou, v: Vocabulaire, forcer: bool = True) -> list[dict]:
    """Les décisions du pas 2 : pour chaque feuille du squelette (ordre préfixe), pointer un nœud visible qui porte la valeur, ou
    ⟨ailleurs⟩. En démonstration (`forcer`), les feuilles déjà décidées sont tenues pour remplies de la valeur de la cible quand un nœud
    visible la porte (et proposées aux suivantes)."""
    decisions = []
    remplies: list[int] = []
    for i, n in enumerate(calque.squelette):
        for fe in n["feuilles"]:
            cands_lignes = calque.candidats_visibles(remplies)
            cands = [(k, 0, 0) for k in cands_lignes] + [(-1, AILLEURS, 0)]
            voulu = fe.get("cible")
            corrects = [j for j, k in enumerate(cands_lignes) if calque.noeuds[k].valeur is not None and calque.noeuds[k].valeur == voulu]
            if not corrects:
                corrects = [len(cands_lignes)]
            decisions.append({"sorte": v.id("décision:feuille"), "contexte": v.id(f"clé:{fe['clé']}"), "noeud": n["ligne"], "candidats": cands,
                              "corrects": corrects, "attendu": voulu, "feuille": (i, fe["clé"])})
            if forcer and corrects[0] < len(cands_lignes):
                fe["valeur"] = voulu
                fe["ligne"] = cands_lignes[corrects[0]]
                remplies.append(n["ligne"])
    return decisions


def decisions_de_copie(calque: CalqueDeTrou, v: Vocabulaire, sans_copie: bool = False) -> list[dict]:
    """Les décisions du pas 3 : pour chaque feuille encore vide, pointer la feuille d'un candidat de copie à la même place (ou un membre de
    module), ou ⟨texte⟩."""
    decisions = []
    for i, n in enumerate(calque.squelette):
        for fe in n["feuilles"]:
            if fe.get("valeur") is not None:
                continue
            paires = [] if sans_copie else calque.candidats_de_copie(i, fe["clé"])
            if sans_copie:
                paires = [(k, 0) for k in calque.membres.get(n["ligne"], [])]
            cands = [(k, 0, min(e, RANG_MAX)) for k, e in paires] + [(-1, TEXTE, 0)]
            voulu = fe.get("cible")
            corrects = [j for j, (k, _) in enumerate(paires) if calque.noeuds[k].valeur is not None and calque.noeuds[k].valeur == voulu]
            if not corrects:
                corrects = [len(paires)]
            decisions.append({"sorte": v.id("décision:copie"), "contexte": v.id(f"clé:{fe['clé']}"), "noeud": n["ligne"], "candidats": cands,
                              "corrects": corrects, "attendu": voulu, "feuille": (i, fe["clé"])})
    return decisions


# ═══════════════════════════════ les trois pas d'un trou, en démonstration ═══════════════════════════════

def pas_du_trou(monde: Monde, trou: dict, sans_copie: bool = False) -> tuple[list[dict], dict]:
    """Les pas d'une démonstration : (1) le squelette, (2) les feuilles visibles, (3) la copie si une feuille reste vide. Chaque pas :
    {phase, lignes [T, L], aretes [M, 4], decisions} ; rend aussi des comptes (nœuds, arêtes, candidats de copie, temps)."""
    t0 = time.perf_counter()
    calque = CalqueDeTrou(monde, trou)
    v = monde.vocabulaire
    sq = squelette_de_la_cible(trou["cible"])
    role_site = trou["trou"]["rôle"]
    pas = []
    d1 = decisions_du_squelette(monde.regles, v, role_site, calque.marque, sq)
    pas.append({"phase": 1, "lignes": calque.lignes(), "aretes": calque.aretes_tableau(), "decisions": d1})
    calque.poser_squelette(sq)
    d2 = decisions_des_feuilles(calque, v, forcer=True)
    if d2:
        pas.append({"phase": 2, "lignes": calque.lignes(), "aretes": calque.aretes_tableau(), "decisions": d2})
    comptes = {"nœuds": len(calque.noeuds), "arêtes": len(calque.aretes), "copies": 0, "membres": 0, "ms_egalites": 0.0}
    if any(fe.get("valeur") is None for n in sq for fe in n["feuilles"]):
        c = calque.ajouter_copies(avec_copie=not sans_copie)
        comptes.update({"copies": c["candidats"], "membres": c["membres"], "ms_egalites": c["ms_egalites"]})
        calque.poser_squelette(sq)                       # les lignes des feuilles remplies portent leur valeur et l'arête `rempli`
        d3 = decisions_de_copie(calque, v, sans_copie=sans_copie)
        if d3:
            pas.append({"phase": 3, "lignes": calque.lignes(), "aretes": calque.aretes_tableau(), "decisions": d3})
    comptes["nœuds"] = len(calque.noeuds)
    comptes["arêtes"] = len(calque.aretes)
    comptes["ms"] = (time.perf_counter() - t0) * 1e3
    return pas, comptes


# ═══════════════════════════════ l'écriture compacte des démonstrations ═══════════════════════════════

def compacter(pas_par_trou: list[tuple[int, list[dict]]]) -> dict:
    """Les pas de plusieurs trous en tableaux plats : lignes (int16), arêtes (int32), décisions (sorte, contexte, nœud), candidats (ligne,
    symbole, rang, correct), avec les décalages ; `trous` et `phases` par pas."""
    lignes, aretes, dec, cands = [], [], [], []
    d_lignes, d_aretes, d_dec, d_cands = [0], [0], [0], [0]
    trous, phases = [], []
    for numero, pas in pas_par_trou:
        for p in pas:
            lignes.append(p["lignes"].astype(np.int16))
            aretes.append(p["aretes"].astype(np.int32))
            d_lignes.append(d_lignes[-1] + len(p["lignes"]))
            d_aretes.append(d_aretes[-1] + len(p["aretes"]))
            for d in p["decisions"]:
                dec.append((d["sorte"], d["contexte"], d["noeud"]))
                corr = set(d["corrects"])
                for j, (l, s, g) in enumerate(d["candidats"]):
                    cands.append((l, s, g, 1 if j in corr else 0))
                d_cands.append(len(cands))
            d_dec.append(len(dec))
            trous.append(numero)
            phases.append(p["phase"])
    return {"lignes": np.concatenate(lignes) if lignes else np.zeros((0, LARGEUR), np.int16),
            "aretes": np.concatenate(aretes) if aretes else np.zeros((0, 4), np.int32),
            "decisions": np.array(dec, dtype=np.int32).reshape(-1, 3), "candidats": np.array(cands, dtype=np.int32).reshape(-1, 4),
            "d_lignes": np.array(d_lignes, np.int64), "d_aretes": np.array(d_aretes, np.int64), "d_decisions": np.array(d_dec, np.int64),
            "d_candidats": np.array(d_cands, np.int64), "trous": np.array(trous, np.int64), "phases": np.array(phases, np.int8)}


def concatener(morceaux: list[dict]) -> dict:
    """Plusieurs tableaux compacts (`compacter`) mis bout à bout, décalages recalés."""
    if len(morceaux) == 1:
        return morceaux[0]
    sortie = {}
    for k in ("lignes", "aretes", "decisions", "candidats", "trous", "phases"):
        sortie[k] = np.concatenate([m[k] for m in morceaux])
    for k, base in (("d_lignes", "lignes"), ("d_aretes", "aretes"), ("d_decisions", "decisions"), ("d_candidats", "candidats")):
        parts, total = [morceaux[0][k]], int(morceaux[0][k][-1])
        for m in morceaux[1:]:
            parts.append(m[k][1:] + total)
            total += int(m[k][-1])
        sortie[k] = np.concatenate(parts)
    return sortie


def _ouvrier_demonstrations(args) -> dict:
    cote, numeros, chemin, sans_copie = args
    import os
    monde = Monde()
    pas_par_trou, morceaux, comptes, exclus = [], [], Counter(), Counter()
    ms = []
    for lot_debut in range(0, len(numeros), 256):
        for trou in monde.jeu.lire(numeros[lot_debut:lot_debut + 256]):
            try:
                pas, c = pas_du_trou(monde, trou, sans_copie=sans_copie)
            except Exception as e:  # noqa: BLE001
                exclus[type(e).__name__ + ": " + str(e)[:60]] += 1
                continue
            if not pas or not pas[0]["decisions"]:
                exclus["sans décision"] += 1
                continue
            if any(not d["corrects"] for p in pas for d in p["decisions"]):
                exclus["décision sans candidat juste (type ou rôle hors masque)"] += 1
                continue
            pas_par_trou.append((trou["numéro"], pas))
            comptes["trous"] += 1
            comptes["pas"] += len(pas)
            comptes["décisions"] += sum(len(p["decisions"]) for p in pas)
            comptes["nœuds"] += c["nœuds"]
            comptes["arêtes"] += c["arêtes"]
            comptes["copies"] += c["copies"]
            comptes["membres"] += c["membres"]
            comptes["avec pas 3"] += int(any(p["phase"] == 3 for p in pas))
            ms.append(c["ms"])
        morceaux.append(compacter(pas_par_trou))          # en tableaux tout de suite : les listes Python de candidats pèsent 300 Ko par trou
        pas_par_trou = []
    tableaux = concatener(morceaux) if morceaux else compacter([])
    np.savez(chemin, **tableaux)
    return {"chemin": str(chemin), "comptes": dict(comptes), "exclus": dict(exclus), "ms_mediane": float(np.median(ms)) if ms else 0.0,
            "pid": os.getpid()}


def demonstrations(cote: str, nombre: int, ouvriers: int, dossier: Path = DOSSIER, rang_max: int | None = 3, sans_copie: bool = False,
                   graine: int = 20261101, nom: str | None = None, debut: int = 0, journal=print) -> dict:
    """Les démonstrations d'un côté du jeu : `nombre` trous (lots mélangés du jeu, rang ≤ `rang_max`), traités par `ouvriers` processus,
    chacun écrivant son fichier `<nom>-<k>.npz` ; rend le résumé (écrit aussi dans `<nom>.resume.json`)."""
    import multiprocessing as mp
    dossier.mkdir(parents=True, exist_ok=True)
    jeu = JeuDeTrous()
    Monde(dossier, jeu)                                                     # écrit le vocabulaire une fois, avant les ouvriers
    numeros = jeu.selection(cote, rang_max=rang_max)
    hasard = np.random.RandomState(graine)
    hasard.shuffle(numeros)
    numeros = numeros[debut:debut + nombre]
    nom = nom or f"{cote}{'-sans-copie' if sans_copie else ''}"
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    taches = [(cote, parts[k], dossier / f"{nom}-{k}.npz", sans_copie) for k in range(ouvriers) if parts[k]]
    debut = time.perf_counter()
    ctx = mp.get_context("spawn")
    with ctx.Pool(len(taches)) as pool:
        resultats = pool.map(_ouvrier_demonstrations, taches)
    total, exclus = Counter(), Counter()
    for r in resultats:
        total.update(r["comptes"])
        exclus.update(r["exclus"])
    resume = {"côté": cote, "demandés": int(len(numeros)), "fichiers": [r["chemin"] for r in resultats], "comptes": dict(total),
              "exclus": dict(exclus), "ms_mediane_par_ouvrier": [r["ms_mediane"] for r in resultats],
              "secondes": round(time.perf_counter() - debut, 1), "ouvriers": len(taches), "sans_copie": sans_copie}
    (dossier / f"{nom}.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(resume, ensure_ascii=False, indent=1))
    return resume


# ═══════════════════════════════ montrer un trou ═══════════════════════════════

def montrer(monde: Monde, trou: dict, journal=print) -> None:
    """L'état complet d'un trou : le texte, le calque (nœuds / arêtes), les candidats visibles, la cible, les décisions des trois pas."""
    v = monde.vocabulaire
    pas, comptes = pas_du_trou(monde, trou)
    journal(f"── trou {trou['id']} ({trou['base']}, {trou['chemin']}, {trou['fonction']['nom']} l. {trou['trou']['ligne']}), sorte "
            f"{trou['trou']['sorte']}, taille {trou['trou']['taille']}, rôle {trou['trou']['rôle']} de {trou['trou']['type_parent']}")
    journal(trou["texte_avec_trou"])
    journal(f"texte supprimé : {trou['texte_supprimé']!r}")
    journal(f"cible : " + " ; ".join(f"{n['type']}@{n['rôle']}" + (f" {n['attributs']}" if n["attributs"] else "") +
                                     "".join(f" [{fe['clé']}={fe['valeur']!r} ← {fe['origine']}/{fe.get('sous', '')}]" for fe in n["feuilles"])
                                     for n in trou["cible"]))
    for p in pas:
        L, A = len(p["lignes"]), len(p["aretes"])
        genres = Counter(int(x) for x in p["lignes"][:, C_GENRE])
        journal(f"pas {p['phase']} : {L} nœuds ({dict(sorted(genres.items()))} par genre : 0 base, 1 squelette, 2 copie, 3 membre, 4 littéral), "
                f"{A // 2} arêtes (+ inverses), {len(p['decisions'])} décisions")
        for d in p["decisions"]:
            sorte = v.symboles[d["sorte"]]
            ctx = v.symboles[d["contexte"]]
            noms = []
            for j, (l, s, g) in enumerate(d["candidats"]):
                if l >= 0:
                    ty = v.symboles[int(p["lignes"][l][C_TYPE])] if p["lignes"][l][C_TYPE] else "?"
                    nom = monde.jetons.tok.decode([int(x) for x in p["lignes"][l][C_NOM] if x]) or monde.jetons.tok.decode([int(x) for x in p["lignes"][l][C_TEXTE] if x])
                    noms.append(f"#{l}:{ty.split(':')[-1]}:{nom.strip()}" + ("*" if j in d["corrects"] else ""))
                else:
                    noms.append(v.symboles[s] + ("*" if j in d["corrects"] else ""))
            journal(f"   {sorte.split(':')[-1]:9s} ({ctx.split(':', 1)[-1]:>14s}, nœud #{d['noeud']}) attendu {d['attendu']!r} ; "
                    f"{len(d['candidats'])} candidats : {', '.join(noms[:14])}{' …' if len(noms) > 14 else ''}")
    journal(f"comptes : {comptes}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="commande")
    d = sp.add_parser("demonstrations")
    d.add_argument("--cote", default="train")
    d.add_argument("--nombre", type=int, default=100_000)
    d.add_argument("--ouvriers", type=int, default=6)
    d.add_argument("--rang-max", type=int, default=3)
    d.add_argument("--sans-copie", action="store_true")
    d.add_argument("--nom", default=None)
    d.add_argument("--debut", type=int, default=0, help="décalage dans l'ordre mélangé (une seconde tranche : --debut 50000)")
    d.add_argument("--dossier", default=str(DOSSIER))
    mo = sp.add_parser("montrer")
    mo.add_argument("--cote", default="dev")
    mo.add_argument("--numero", type=int, default=None)
    mo.add_argument("--id", default=None)
    args = p.parse_args()
    if args.commande == "demonstrations":
        demonstrations(args.cote, args.nombre, args.ouvriers, Path(args.dossier), rang_max=args.rang_max, sans_copie=args.sans_copie, nom=args.nom,
                       debut=args.debut)
    elif args.commande == "montrer":
        monde = Monde()
        if args.id:
            for lot in monde.jeu.lots(args.cote, 512, melanger=False):
                t = next((x for x in lot if x["id"] == args.id), None)
                if t:
                    break
        else:
            numero = args.numero if args.numero is not None else int(monde.jeu.selection(args.cote)[0])
            t = monde.jeu.lire([numero])[0]
        montrer(monde, t)


if __name__ == "__main__":
    main()
