"""P3-b de PLAN-INTELLIGENCE (2 novembre 2026) : la copie de FORME comme action du pilote sur les trous.

À quoi ça sert : F4 (`code_trous.py`) fait deviner au pilote le squelette d'un trou décision par décision — le type de la racine, ses
attributs, chaque enfant rôle par rôle jusqu'à FIN — et ce squelette deviné est le maillon faible (43 % justes au dev, au plus 8 % dès 7
nœuds). Ici le squelette peut aussi être COPIÉ : on propose au pilote des FORMES déjà écrites, et il en pointe une.

Une **forme** est le squelette typé d'un sous-arbre, sans ses textes : le type de chaque nœud, ses attributs non textuels, et pour chaque
partie son rôle (rang compris) et la forme de l'enfant — l'empreinte de `mesures.couverture_code.formes`, celle de l'index des formes de
P2. Exemple réel (dev, `EmilStenstrom__nephele/providers/output/terminal.py`) : le trou `print("\\n".join(text))` a la forme
`appel{fonction: nom{lecture}, argument#1: appel{fonction: attribut{lecture}{objet: littéral{str}}, argument#1: nom{lecture}}}` ; tout
autre sous-arbre `f(s.m(x))` de même forme — `print(", ".join(noms))`, `log(" ".join(args))` — a le même squelette et ne diffère que par ses
4 feuilles de texte.

Les **candidats de forme** d'un trou, dans cet ordre (une forme n'y est qu'une fois) :
- **fichier** : les formes des nœuds du fichier du trou hors du trou — hors du sous-arbre retiré ET hors de ses ancêtres (qui contiennent le
  texte retiré) — dont la racine est d'un type que le rôle du site accepte ; d'abord les nœuds au même site (même type de parent, même rôle :
  pour le trou `argument#1` d'un `appel`, les autres premiers arguments d'appels du fichier), puis les autres, du plus proche au plus loin ;
- **corpus** : les formes les plus fréquentes à ce site dans les trous du côté train (`TableDesSites` : « appel / argument#1 » → `nom{lecture}`
  41 %, `littéral{str}` 14 %, `attribut{lecture}{objet: nom}` 8 %…).

Ce module : la forme d'une cible, la table des sites (`python -m pilote.code_trous_formes sites`), les formes d'un fichier, les candidats, et
le plafond (`… plafond --cote dev`) : la part des trous dont la forme du corrigé est parmi les candidats, par provenance, sorte et taille.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
from collections import Counter, OrderedDict, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from mesures.couverture_code import CLES_TEXTE, FEUILLES_MAX  # noqa: E402

DOSSIER_P3B = RACINE_POC / "data" / "jeux" / "pilote" / "trous-p3b"
MESURES = RACINE_POC / "data" / "mesures"
SITES = DOSSIER_P3B / "sites.json.gz"
FORMES_PAR_SITE = 64               # formes gardées par site dans la table
NOEUDS_MAX_FORME = 16              # une forme de plus de 16 nœuds n'est pas proposée (le squelette interactif s'arrête aussi à 16)
CANDIDATS_FICHIER = 12             # formes du fichier proposées au plus
CANDIDATS_CORPUS = 16              # formes de la table des sites proposées au plus


def tranche_de_taille(n: int) -> str:
    return "1–3" if n <= 3 else "4–6" if n <= 6 else "7–12"


# ═══════════════════════════════ la forme d'une cible ═══════════════════════════════

def formes_de_cible(cible: list[dict]) -> list[str]:
    """L'empreinte de forme de chaque nœud d'une cible du jeu (ordre préfixe : type, rôle, attributs non textuels, enfants), calculée
    comme `mesures.couverture_code.formes` : blake2b de repr((type, attributs triés en repr, ((rôle de l'enfant, forme de l'enfant)…))).
    Exemple : la cible d'un trou `nom movie_data` au rôle `cible#1` → une forme, celle de `nom{contexte: écriture}`."""
    sortie: list[str | None] = [None] * len(cible)
    for i in reversed(range(len(cible))):
        n = cible[i]
        attrs = tuple(sorted((k, repr(v)) for k, v in n["attributs"].items() if k not in CLES_TEXTE))
        enfants = tuple((cible[e]["rôle"], sortie[e]) for e in n["enfants"])
        sortie[i] = hashlib.blake2b(repr((n["type"], attrs, enfants)).encode(), digest_size=8).hexdigest()
    return sortie  # type: ignore[return-value]


def cle_de_site(type_parent: str, role: str) -> str:
    """Le site d'un trou : le type du parent et le rôle de base (sans le rang : `argument#2` → `argument`)."""
    return f"{type_parent}|{role.split('#')[0]}"


def squelette_vide(cible: list[dict]) -> list[dict]:
    """Une cible sans ses valeurs de feuilles : ce qui définit une forme (type, rôle, attributs, enfants, clés des feuilles)."""
    return [{"type": n["type"], "rôle": n["rôle"], "attributs": dict(n["attributs"]), "enfants": list(n["enfants"]),
             "feuilles": [fe["clé"] for fe in n["feuilles"]]} for n in cible]


# ═══════════════════════════════ la table des sites (côté train) ═══════════════════════════════

class TableDesSites:
    """Pour chaque site (type du parent | rôle), les formes de la racine du trou les plus fréquentes dans les trous du côté train (tous rangs :
    1 014 046 trous), avec un squelette de chacune. `top(site)` → [(forme, compte)] ; `squelette(forme)` → la liste en ordre préfixe ;
    `part(site, forme)` → la fréquence. Construite une fois (`construire`), relue de `SITES`."""

    def __init__(self, sites: dict, squelettes: dict, totaux: dict):
        self.sites, self.squelettes, self.totaux = sites, squelettes, totaux

    @classmethod
    def construire(cls, jeu, journal=print, limite: int | None = None) -> "TableDesSites":
        compte: dict[str, Counter] = defaultdict(Counter)
        exemple: dict[str, list] = {}
        n, t0 = 0, time.perf_counter()
        for lot in jeu.lots("train", 1024, melanger=False):
            for t in lot:
                cible = t["cible"]
                f = formes_de_cible(cible)[0]
                compte[cle_de_site(t["trou"]["type_parent"], t["trou"]["rôle"])][f] += 1
                if f not in exemple:
                    exemple[f] = squelette_vide(cible)
                n += 1
            if n and n % 102_400 == 0:
                journal(f"  table des sites : {n} trous, {len(compte)} sites, {len(exemple)} formes, {time.perf_counter() - t0:.0f} s")
            if limite and n >= limite:
                break
        sites = {s: c.most_common(FORMES_PAR_SITE) for s, c in compte.items()}
        gardees = {f for v in sites.values() for f, _ in v}
        totaux = {s: sum(c.values()) for s, c in compte.items()}
        journal(f"table des sites : {n} trous, {len(sites)} sites, {len(exemple)} formes vues, {len(gardees)} gardées, {time.perf_counter() - t0:.0f} s")
        return cls(sites, {f: exemple[f] for f in gardees}, totaux)

    def ecrire(self, chemin: Path = SITES) -> None:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(chemin, "wt", encoding="utf-8") as f:
            json.dump({"sites": self.sites, "squelettes": self.squelettes, "totaux": self.totaux}, f, ensure_ascii=False)

    @classmethod
    def lire(cls, chemin: Path = SITES) -> "TableDesSites":
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            d = json.load(f)
        return cls({s: [tuple(x) for x in v] for s, v in d["sites"].items()}, d["squelettes"], d["totaux"])

    def top(self, site: str, k: int = CANDIDATS_CORPUS) -> list[tuple[str, int]]:
        return self.sites.get(site, [])[:k]

    def squelette(self, forme: str) -> list[dict] | None:
        return self.squelettes.get(forme)


# ═══════════════════════════════ les formes d'un fichier ═══════════════════════════════

class FormesDuFichier:
    """Le fichier d'un trou réanalysé (`trous.generer.arbre_du_texte` sur le texte lu dans la base : les mêmes nœuds et étendues que
    l'ingestion de P2), et pour chaque nœud qui n'est pas un calque : sa forme, son nombre de feuilles, son nombre de nœuds, son site
    (type du parent | rôle), son étendue. Exemple : un fichier de 300 lignes → ~2 000 nœuds, ~600 formes distinctes."""

    def __init__(self, base, fi: int):
        from mesures.couverture_code import formes
        from trous.generer import arbre_du_texte
        f = base.fichiers[fi]
        texte = base.a.source(f["calque"]) or ""
        self.arbre = arbre_du_texte(f["chemin"], texte)
        N = self.arbre.noeuds
        fo = formes(self.arbre)
        self.noeuds: list[tuple] = []          # (x, forme, feuilles, taille, site, début, fin, type)
        taille: dict[int, int] = {}
        for x in reversed(self.arbre.prefixe):
            n = N[x]
            taille[x] = 1 + sum(taille.get(e, 0) for _, e in n.parties if not N[e].est_calque)
        role_de = {e: r for x in self.arbre.prefixe for r, e in N[x].parties}
        for x in self.arbre.prefixe:
            n = N[x]
            if n.est_calque or n.parent is None:
                continue
            forme, k = fo[x]
            site = cle_de_site(N[n.parent].type, role_de.get(x, ""))
            self.noeuds.append((x, forme, k, taille[x], site, n.debut, n.fin, n.type))
        self.taille = taille
        self.role_de = role_de

    def exclus_du_trou(self, debut: int, fin: int, type_: str) -> tuple[int | None, set[int]]:
        """La racine du trou dans l'arbre (le nœud de ce type à cette étendue), et l'ensemble à exclure : son sous-arbre et ses ancêtres."""
        N = self.arbre.noeuds
        racine = next((x for x, _, _, _, _, d, f, t in self.noeuds if d == debut and f == fin and t == type_), None)
        if racine is None:
            return None, set()
        exclus = set()
        pile = [racine]
        while pile:
            y = pile.pop()
            exclus.add(y)
            pile.extend(e for _, e in N[y].parties)
        p = N[racine].parent
        while p is not None:
            exclus.add(p)
            p = N[p].parent
        return racine, exclus

    def squelette(self, x: int, role_racine: str) -> list[dict]:
        """Le squelette (forme de `squelette_vide`) du sous-arbre de x, la racine au rôle du site."""
        N = self.arbre.noeuds
        ordre, pile = [], [x]
        while pile:
            y = pile.pop()
            ordre.append(y)
            pile.extend(e for _, e in reversed(N[y].parties))
        indice = {y: i for i, y in enumerate(ordre)}
        sortie = []
        for y in ordre:
            n = N[y]
            sortie.append({"type": n.type, "rôle": role_racine if y == x else self.role_de[y],
                           "attributs": {k: v for k, v in n.attributs.items() if k not in CLES_TEXTE},
                           "enfants": [indice[e] for _, e in n.parties],
                           "feuilles": [k for k in CLES_TEXTE if k in n.attributs]})
        return sortie


# ═══════════════════════════════ les candidats de forme d'un trou ═══════════════════════════════

def candidats_de_forme(trou: dict, ff: FormesDuFichier | None, table: TableDesSites, regles, n_fichier: int = CANDIDATS_FICHIER,
                       n_corpus: int = CANDIDATS_CORPUS) -> list[dict]:
    """Les formes proposées pour un trou (voir l'en-tête) : [{forme, provenance (« fichier » | « corpus »), squelette, rang (dans sa
    provenance), même_site, compte}] ; le type de la racine accepté par le rôle du site, au plus `NOEUDS_MAX_FORME` nœuds."""
    role = trou["trou"]["rôle"]
    site = cle_de_site(trou["trou"]["type_parent"], role)
    acceptes = set(regles.types_acceptes(role.split("#")[0]))
    sortie, vues = [], set()
    if ff is not None and n_fichier > 0:
        _, exclus = ff.exclus_du_trou(trou["trou"]["début"], trou["trou"]["fin"], trou["trou"]["type"])
        debut = trou["trou"]["début"]
        par_forme: dict[str, list] = {}
        for x, forme, k, taille, s, d, f, t in ff.noeuds:
            if x in exclus or t not in acceptes or taille > NOEUDS_MAX_FORME or k > FEUILLES_MAX:
                continue
            cle_ = (0 if s == site else 1, abs(d - debut))
            if forme not in par_forme or cle_ < par_forme[forme][0]:
                par_forme[forme] = (cle_, x, s == site)
        for forme, (cle_, x, meme) in sorted(par_forme.items(), key=lambda p: p[1][0])[:n_fichier]:
            sortie.append({"forme": forme, "provenance": "fichier", "rang": len(sortie), "même_site": meme, "x": x,
                           "squelette": ff.squelette(x, role), "compte": 0})
            vues.add(forme)
    r = 0
    for forme, compte in table.top(site, FORMES_PAR_SITE):
        if r >= n_corpus:
            break
        if forme in vues:
            continue
        sq = table.squelette(forme)
        if sq is None or len(sq) > NOEUDS_MAX_FORME or sq[0]["type"] not in acceptes:
            continue
        sq = [dict(n) for n in sq]
        sq[0]["rôle"] = role
        sortie.append({"forme": forme, "provenance": "corpus", "rang": r, "même_site": True, "x": None, "squelette": sq, "compte": compte})
        vues.add(forme)
        r += 1
    return sortie


# ═══════════════════════════════ le plafond ═══════════════════════════════

class CacheDeFichiers:
    """Les `FormesDuFichier` gardés (les `taille` derniers) : les trous d'un même fichier ne réanalysent pas le fichier."""

    def __init__(self, corpus, taille: int = 64):
        self.corpus, self.taille, self.d = corpus, taille, OrderedDict()

    def __call__(self, base: str, fi: int) -> FormesDuFichier | None:
        k = (base, fi)
        if k in self.d:
            self.d.move_to_end(k)
            return self.d[k]
        try:
            ff = FormesDuFichier(self.corpus.par_nom[base], fi)
        except Exception:  # noqa: BLE001
            ff = None
        self.d[k] = ff
        if len(self.d) > self.taille:
            self.d.popitem(last=False)
        return ff


def presence_dans_l_index(monde, trou: dict, forme: str, L: int) -> dict:
    """La forme du corrigé dans l'index des formes de P2, hors du fichier du trou : dans un autre fichier du même dépôt (« projet ») ou du
    corpus d'entraînement (« corpus » ; le masque des sources de P3 : côté train, pas un talon, pas une autre version d'un fichier de dev
    ou de test). Seulement pour un nœud composé de 1 à 12 feuilles (ce que l'index garde)."""
    from connaissance.ingerer import cle
    sortie = {"projet": 0, "corpus": 0}
    prep = monde.prep
    mon_fi = trou["fichier"]
    mon_emp = prep[trou["base"]]["empreinte"][mon_fi]
    ma_fam = prep[trou["base"]]["famille"][mon_fi]
    for b in monde.corpus.bases:
        if "formes" not in b.index or b.nom not in prep:
            continue
        lo, hi = monde.corpus._plage(b.index["formes"], cle(("s", forme, L)))
        if hi <= lo:
            continue
        fich = np.asarray(b.index["fichiers_formes"][lo:hi]).astype(np.int64)
        p = prep[b.nom]
        garde = p["autorise"][fich] & (p["cote"][fich] == 0) & (p["empreinte"][fich] != mon_emp) & (p["famille"][fich] != ma_fam)
        if b.nom == trou["base"]:
            garde &= fich != mon_fi
        fich = fich[garde]
        if not len(fich):
            continue
        if b.nom == trou["base"]:
            projets = {b.fichiers[int(f)]["projet"] for f in np.unique(fich)[:2000]}
            if trou["projet"] in projets:
                sortie["projet"] += 1
        sortie["corpus"] += int(len(fich))
    return sortie


def plafond_d_un_trou(monde, table: TableDesSites, cache: CacheDeFichiers, trou: dict) -> dict:
    cible = trou["cible"]
    forme = formes_de_cible(cible)[0]
    L = sum(len(n["feuilles"]) for n in cible)
    taille = len(cible)
    ff = cache(trou["base"], trou["fichier"])
    r = {"id": trou["id"], "sorte": trou["trou"]["sorte"], "taille": taille, "base": trou["base"], "feuilles": L}
    # 1. la forme calculée depuis la cible = celle de l'arbre réanalysé (contrôle)
    racine, exclus = (ff.exclus_du_trou(trou["trou"]["début"], trou["trou"]["fin"], trou["trou"]["type"]) if ff else (None, set()))
    r["contrôle"] = bool(ff and racine is not None and next(fo for x, fo, *_ in ff.noeuds if x == racine) == forme)
    # 2. présence dans le fichier (hors du trou et de ses ancêtres), au même site ou non
    fichier, meme_site = False, False
    if ff:
        site = cle_de_site(trou["trou"]["type_parent"], trou["trou"]["rôle"])
        for x, fo, k, t, s, d, f, ty in ff.noeuds:
            if fo == forme and x not in exclus:
                fichier = True
                meme_site |= s == site
    r["fichier"], r["fichier même site"] = fichier, meme_site
    # 3. dans le dépôt et le corpus (index des formes de P2, nœuds composés de 1 à 12 feuilles)
    indexable = taille > 1 and 0 < L <= FEUILLES_MAX
    r["indexable"] = indexable
    pres = presence_dans_l_index(monde, trou, forme, L) if indexable else {"projet": 0, "corpus": 0}
    r["projet"] = pres["projet"] > 0
    r["corpus"] = pres["corpus"] > 0
    # 4. le rang dans la table des sites
    site = cle_de_site(trou["trou"]["type_parent"], trou["trou"]["rôle"])
    top = [f for f, _ in table.top(site, FORMES_PAR_SITE)]
    r["rang table"] = top.index(forme) if forme in top else None
    r["table (toutes formes)"] = forme in table.squelettes
    # 5. dans la liste des candidats de l'action
    cands = candidats_de_forme(trou, ff, table, monde.regles)
    pos = next((k for k, c in enumerate(cands) if c["forme"] == forme), None)
    r["candidats"] = len(cands)
    r["rang candidat"] = pos
    r["provenance candidat"] = cands[pos]["provenance"] if pos is not None else None
    return r


def _ouvrier_plafond(args) -> list[dict]:
    cote, numeros = args
    from pilote.code_trous import Monde
    monde = Monde()
    table = TableDesSites.lire()
    cache = CacheDeFichiers(monde.corpus)
    trous = []
    for debut in range(0, len(numeros), 256):
        trous += monde.jeu.lire(numeros[debut:debut + 256])
    trous.sort(key=lambda t: (t["base"], t["fichier"]))
    sortie = []
    for t in trous:
        try:
            sortie.append(plafond_d_un_trou(monde, table, cache, t))
        except Exception as e:  # noqa: BLE001
            sortie.append({"id": t["id"], "sorte": t["trou"]["sorte"], "taille": len(t["cible"]), "erreur": repr(e)[:200]})
    return sortie


def pc(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


def resumer_plafond(rs: list[dict]) -> dict:
    def bloc(rs: list[dict]) -> dict:
        n = len(rs)
        cand = [r for r in rs if "erreur" not in r]
        d = {"trous": n, "erreurs": n - len(cand),
             "contrôle (forme de la cible = forme de l'arbre)": pc(sum(r["contrôle"] for r in cand), n),
             "fichier (hors trou et ancêtres)": pc(sum(r["fichier"] for r in cand), n),
             "fichier, même site": pc(sum(r["fichier même site"] for r in cand), n),
             "dépôt (autre fichier)": pc(sum(r["projet"] for r in cand), n),
             "corpus d'entraînement (index)": pc(sum(r["corpus"] for r in cand), n),
             "quelque part (fichier, dépôt, corpus, table)": pc(sum(r["fichier"] or r["projet"] or r["corpus"] or r["table (toutes formes)"] for r in cand), n),
             "table du site : 1er": pc(sum(r["rang table"] is not None and r["rang table"] < 1 for r in cand), n),
             "table du site : 4 premiers": pc(sum(r["rang table"] is not None and r["rang table"] < 4 for r in cand), n),
             "table du site : 16 premiers": pc(sum(r["rang table"] is not None and r["rang table"] < 16 for r in cand), n),
             "table du site : 64 premiers": pc(sum(r["rang table"] is not None for r in cand), n),
             "candidats de l'action (≤ 12 fichier + 16 corpus)": pc(sum(r["rang candidat"] is not None for r in cand), n),
             "  dont par le fichier": pc(sum(r["provenance candidat"] == "fichier" for r in cand), n),
             "  dont par la table": pc(sum(r["provenance candidat"] == "corpus" for r in cand), n),
             "candidats en médiane": float(np.median([r["candidats"] for r in cand])) if cand else 0}
        return d
    sortie = {"tout": bloc(rs)}
    for cle_, nom, f in (("sorte", "par sorte", str), ("taille", "par taille", tranche_de_taille), ("base", "par base", str)):
        g = defaultdict(list)
        for r in rs:
            g[f(r[cle_]) if cle_ in r else "?"].append(r)
        sortie[nom] = {k: bloc(v) for k, v in sorted(g.items())}
    g = defaultdict(list)
    for r in rs:
        g[(r["sorte"], tranche_de_taille(r["taille"]))].append(r)
    cle_c, cle_q = "candidats de l'action (≤ 12 fichier + 16 corpus)", "quelque part (fichier, dépôt, corpus, table)"
    sortie["par sorte et taille (candidats de l'action / quelque part)"] = {
        f"{s} {t}": f"{bloc(v)[cle_c]} / {bloc(v)[cle_q]} ({len(v)})" for (s, t), v in sorted(g.items())}
    return sortie


def plafond(cote: str, ouvriers: int = 4, nombre: int | None = None, journal=print) -> dict:
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    numeros = jeu.selection(cote, rang_max=3)
    if nombre:
        numeros = numeros[:nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        resultats = [r for part in pool.map(_ouvrier_plafond, [(cote, p) for p in parts if p]) for r in part]
    resume = resumer_plafond(resultats)
    resume["secondes"] = round(time.perf_counter() - t0, 1)
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"pilote.trous-p3b-plafond.{cote}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    with gzip.open(MESURES / f"pilote.trous-p3b-plafond.{cote}.jsonl.gz", "wt", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    journal(json.dumps(resume, ensure_ascii=False, indent=1))
    return resume


# ═══════════════════════════════ l'action `copier_forme` dans les trois pas du trou ═══════════════════════════════
#
# Le pas 1 de F4 commence par une décision de plus, « forme » : ses candidats sont les racines des formes proposées (chacune posée dans le
# calque comme un petit sous-arbre de nœuds de genre 5, les types, attributs et rôles de la forme, avec les textes de leur source quand elle
# vient du fichier) et ⟨construire⟩. Une forme pointée EST le squelette : le pas 1 s'arrête là. ⟨construire⟩ : les décisions de F4 suivent
# (type, attributs, enfants jusqu'à FIN). Aux pas 2 et 3, la forme choisie reste dans le calque, reliée nœud à nœud au squelette posé
# (`même_forme`) : ses textes — `print` et `x` de la source `print(x)` — sont voisins des feuilles à remplir.
# Le pilote reste celui de F4 (`code_trous_reseau.PiloteTrous`) avec un genre de nœud de plus (`genres=6`) et quatre symboles d'arête de plus.

G_FORME = 5
GENRES_P3B = 6
CONSTRUIRE = "⟨construire⟩"
ARETES_P3B = ("forme:fichier", "forme:corpus", "forme_de", "même_forme")


def vocabulaire_p3b(regles):
    """Le vocabulaire de F4 (`code_trous.Vocabulaire`) avec ⟨construire⟩, `décision:forme` et les arêtes de la forme (et leurs inverses),
    ajoutés à la fin : les ids de F4 ne bougent pas."""
    from pilote.code_trous import INVERSE, Vocabulaire
    v = Vocabulaire(regles)
    v.ajouter(CONSTRUIRE)
    v.ajouter("décision:forme")
    for r in ARETES_P3B:
        v.ajouter(f"arête:{r}")
        v.ajouter(f"arête:{r}{INVERSE}")
    v.roles_d_arete = ["<inconnu>"] + [s for s in v.symboles if s.startswith("arête:")]
    v.index_d_arete = {s: k for k, s in enumerate(v.roles_d_arete)}
    return v


def monde_p3b(dossier: Path = DOSSIER_P3B):
    """Le monde de F4 (bases, jeu, règles) avec le vocabulaire de P3-b (écrit dans `dossier/vocabulaire.json`), la table des sites et le cache
    des fichiers réanalysés."""
    from pilote.code_trous import DOSSIER, Monde
    m = Monde(DOSSIER)
    m.vocabulaire = vocabulaire_p3b(m.regles)
    chemin = Path(dossier) / "vocabulaire.json"
    if not chemin.exists():
        chemin.parent.mkdir(parents=True, exist_ok=True)
        inv = json.loads((DOSSIER / "vocabulaire.json").read_text(encoding="utf-8"))
        inv["symboles"] = m.vocabulaire.symboles
        inv["genres"] = GENRES_P3B
        chemin.write_text(json.dumps(inv, ensure_ascii=False), encoding="utf-8")
    m.table_des_sites = TableDesSites.lire()
    m.fichiers = CacheDeFichiers(m.corpus, taille=32)
    return m


def _classe_calque():
    from pilote.code_trous import CalqueDeTrou

    class CalqueFormes(CalqueDeTrou):
        """Le calque de F4, plus les formes proposées (`ajouter_formes`) ; après chaque `poser_squelette`, la forme choisie (`forme_choisie` :
        ses lignes en ordre préfixe) est reliée nœud à nœud au squelette par `même_forme`."""

        forme_choisie: list[int] | None = None

        def poser_squelette(self, squelette):
            super().poser_squelette(squelette)
            fc = getattr(self, "forme_choisie", None)
            if fc and len(fc) == len(squelette):
                for k, n in zip(fc, squelette):
                    self._arete(k, n["ligne"], "même_forme")

        def cloner(self):
            c = super().cloner()
            c.__class__ = CalqueFormes
            c.forme_choisie = list(self.forme_choisie) if getattr(self, "forme_choisie", None) else None
            return c

    return CalqueFormes


_CALQUE_FORMES = None


def calque_formes(monde, trou):
    global _CALQUE_FORMES
    if _CALQUE_FORMES is None:
        _CALQUE_FORMES = _classe_calque()
    return _CALQUE_FORMES(monde, trou)


def _spans_du_calque(calque) -> dict[tuple[int, int], int]:
    """(début, fin) → ligne, pour les nœuds de la base dans le calque (la fonction du trou) : relier une forme du fichier à son nœud source."""
    from pilote.code_trous import G_BASE
    sortie = {}
    for k, n in enumerate(calque.noeuds):
        if n.gid is None or n.ligne[0] != G_BASE:
            continue
        try:
            e = calque.a.span(n.gid & ((1 << 40) - 1))
        except Exception:  # noqa: BLE001
            e = None
        if e is not None:
            sortie[(e[1], e[2])] = k
    return sortie


def ajouter_formes(calque, cands: list[dict], ff: FormesDuFichier | None, spans: dict | None = None) -> list[list[int]]:
    """Pose chaque forme proposée dans le calque : ses nœuds (genre 5 : type, rôle, attribut, rang, profondeur sous la marque, nombre de
    parties ; drapeau racine ; le nom et le texte de la source quand elle vient du fichier), ses arêtes de structure, une arête
    `forme:<provenance>` de la marque vers sa racine (rang = rang dans la provenance) et, pour une forme du fichier dont la source est dans le
    calque, `forme_de` de la racine vers ce nœud. Rend les lignes de chaque forme en ordre préfixe."""
    from pilote.code_trous import C_PROF, D_RACINE, Noeud
    sortie = []
    prof0 = calque.noeuds[calque.marque].ligne[C_PROF]
    N = ff.arbre.noeuds if ff is not None else None
    for c in cands:
        sq = c["squelette"]
        # les textes de la source (fichier) : ordre préfixe du sous-arbre, aligné sur le squelette
        textes: list[tuple[str | None, str | None]] = [(None, None)] * len(sq)
        if c["x"] is not None and N is not None:
            ordre, pile = [], [c["x"]]
            while pile:
                y = pile.pop()
                ordre.append(y)
                pile.extend(e for _, e in reversed(N[y].parties))
            textes = []
            for y in ordre:
                at = N[y].attributs
                if N[y].type == "littéral":
                    textes.append((None, str(at.get("texte")) if at.get("texte") is not None else None))
                else:
                    nom = next((str(at[k]) for k in CLES_TEXTE if k in at), None)
                    textes.append((nom, at.get("opérateur") if isinstance(at.get("opérateur"), str) else None))
        prof = [0] * len(sq)
        for i, n in enumerate(sq):
            for e in n["enfants"]:
                prof[e] = prof[i] + 1
        lignes = []
        for i, n in enumerate(sq):
            role, rang = calque._role_et_rang(n["rôle"])
            nom, texte = textes[i] if i < len(textes) else (None, None)
            ligne = calque._ligne(G_FORME, n["type"], role, calque._attr_symbole(n["type"], n["attributs"]), rang, prof0 + prof[i],
                                  len(n["enfants"]), D_RACINE if i == 0 else 0, nom, texte)
            lignes.append(calque._ajouter(Noeud(ligne, None, nom if n["type"] != "littéral" else texte, n["type"], dict(n["attributs"]))))
        for i, n in enumerate(sq):
            for e in n["enfants"]:
                role, rang = calque._role_et_rang(sq[e]["rôle"])
                calque._arete(lignes[i], lignes[e], role, rang)
        calque._arete(calque.marque, lignes[0], f"forme:{c['provenance']}", c["rang"])
        if c["x"] is not None and spans and N is not None:
            k = spans.get((N[c["x"]].debut, N[c["x"]].fin))
            if k is not None:
                calque._arete(lignes[0], k, "forme_de")
        sortie.append(lignes)
    return sortie


def squelette_de_forme(sq_vide: list[dict], role_site: str) -> list[dict]:
    """Une forme (format `squelette_vide`) en squelette à poser (format de `code_trous.squelette_de_la_cible`, feuilles vides), la racine au
    rôle du site."""
    sortie = []
    for i, n in enumerate(sq_vide):
        sortie.append({"type": n["type"], "rôle": role_site if i == 0 else n["rôle"], "attributs": dict(n["attributs"]),
                       "enfants": list(n["enfants"]), "feuilles": [{"clé": k, "valeur": None, "ligne": None} for k in n["feuilles"]],
                       "profondeur": 0})
    def prof(i, p):
        sortie[i]["profondeur"] = p
        for e in sortie[i]["enfants"]:
            prof(e, p + 1)
    if sortie:
        prof(0, 0)
    return sortie


def decision_de_forme(v, role_site: str, marque: int, racines: list[int], justes: list[int]) -> dict:
    cands = [(k, 0, min(r, 63)) for r, k in enumerate(racines)] + [(-1, v.id(CONSTRUIRE), 0)]
    return {"sorte": v.id("décision:forme"), "contexte": v.id(f"rôle:{role_site.split('#')[0]}"), "noeud": marque, "candidats": cands,
            "corrects": justes or [len(racines)], "attendu": "forme" if justes else CONSTRUIRE}


def pas_du_trou_formes(monde, trou: dict) -> tuple[list[dict], dict]:
    """Les pas d'une démonstration avec l'action de forme : (1) la décision « forme » (justes : les formes égales à celle du corrigé ; sinon
    ⟨construire⟩ puis les décisions de F4), (2) les feuilles visibles, (3) la copie — comme `code_trous.pas_du_trou`, la forme juste reliée
    au squelette."""
    from pilote.code_trous import decisions_de_copie, decisions_des_feuilles, decisions_du_squelette, squelette_de_la_cible
    t0 = time.perf_counter()
    v = monde.vocabulaire
    calque = calque_formes(monde, trou)
    ff = monde.fichiers(trou["base"], trou["fichier"])
    cands = candidats_de_forme(trou, ff, monde.table_des_sites, monde.regles)
    spans = _spans_du_calque(calque)
    c1 = calque.cloner()
    racines = [l[0] for l in ajouter_formes(c1, cands, ff, spans)]
    forme = formes_de_cible(trou["cible"])[0]
    justes = [k for k, c in enumerate(cands) if c["forme"] == forme]
    role_site = trou["trou"]["rôle"]
    sq = squelette_de_la_cible(trou["cible"])
    d1 = [decision_de_forme(v, role_site, calque.marque, racines, justes)]
    if not justes:
        d1 += decisions_du_squelette(monde.regles, v, role_site, calque.marque, sq)
    pas = [{"phase": 1, "lignes": c1.lignes(), "aretes": c1.aretes_tableau(), "decisions": d1}]
    if justes:
        calque.forme_choisie = ajouter_formes(calque, [cands[justes[0]]], ff, spans)[0]
    calque.poser_squelette(sq)
    d2 = decisions_des_feuilles(calque, v, forcer=True)
    if d2:
        pas.append({"phase": 2, "lignes": calque.lignes(), "aretes": calque.aretes_tableau(), "decisions": d2})
    comptes = {"formes": len(cands), "forme juste": bool(justes), "nœuds pas 1": len(c1.noeuds), "copies": 0, "membres": 0}
    if any(fe.get("valeur") is None for n in sq for fe in n["feuilles"]):
        c = calque.ajouter_copies(avec_copie=True)
        comptes.update({"copies": c["candidats"], "membres": c["membres"]})
        calque.poser_squelette(sq)
        d3 = decisions_de_copie(calque, v)
        if d3:
            pas.append({"phase": 3, "lignes": calque.lignes(), "aretes": calque.aretes_tableau(), "decisions": d3})
    comptes["nœuds"] = len(calque.noeuds)
    comptes["ms"] = (time.perf_counter() - t0) * 1e3
    return pas, comptes


def _ouvrier_demonstrations(args) -> dict:
    """Un ouvrier : ses trous rangés par fichier (une réanalyse par fichier), écrits par tranches de 256 trous en tableaux compacts, le
    fichier final compressé."""
    import os
    from pilote.code_trous import compacter, concatener
    numeros, chemin = args
    monde = monde_p3b()
    trous_par_fichier = []
    for debut in range(0, len(numeros), 2048):
        for t in monde.jeu.lire(numeros[debut:debut + 2048]):
            trous_par_fichier.append((t["base"], t["fichier"], t["numéro"]))
    trous_par_fichier.sort()
    ordre = [n for _, _, n in trous_par_fichier]
    morceaux, pas_par_trou = [], []
    comptes, exclus, ms = Counter(), Counter(), []
    for debut in range(0, len(ordre), 256):
        for trou in monde.jeu.lire(ordre[debut:debut + 256]):
            try:
                pas, c = pas_du_trou_formes(monde, trou)
            except Exception as e:  # noqa: BLE001
                exclus[type(e).__name__ + ": " + str(e)[:60]] += 1
                continue
            if any(not d["corrects"] for p in pas for d in p["decisions"]):
                exclus["décision sans candidat juste"] += 1
                continue
            pas_par_trou.append((trou["numéro"], pas))
            comptes["trous"] += 1
            comptes["pas"] += len(pas)
            comptes["décisions"] += sum(len(p["decisions"]) for p in pas)
            comptes["forme juste"] += int(c["forme juste"])
            comptes["formes proposées"] += c["formes"]
            comptes["nœuds"] += c["nœuds"]
            comptes["avec pas 3"] += int(any(p["phase"] == 3 for p in pas))
            ms.append(c["ms"])
        morceaux.append(compacter(pas_par_trou))
        pas_par_trou = []
    tableaux = concatener(morceaux) if morceaux else compacter([])
    np.savez_compressed(chemin, **tableaux)
    return {"chemin": str(chemin), "comptes": dict(comptes), "exclus": dict(exclus), "ms_mediane": float(np.median(ms)) if ms else 0.0,
            "pid": os.getpid()}


def demonstrations(cote: str, nombre: int, ouvriers: int, nom: str, debut: int = 0, dossier: Path = DOSSIER_P3B, rang_max: int = 3,
                   graine: int = 20261101, journal=print) -> dict:
    """Les démonstrations d'un côté, le même tirage que F4 (`code_trous.demonstrations` : rang ≤ 3, mélangés à la graine 20261101, à partir
    de `debut`) : les 100 000 premiers du train sont les trous de F4. Un fichier `<nom>-<k>.npz` par ouvrier."""
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    monde_p3b(dossier)                                       # écrit le vocabulaire une fois, avant les ouvriers
    jeu = JeuDeTrous()
    numeros = jeu.selection(cote, rang_max=rang_max)
    np.random.RandomState(graine).shuffle(numeros)
    numeros = numeros[debut:debut + nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    taches = [(parts[k], Path(dossier) / f"{nom}-{k}.npz") for k in range(ouvriers) if parts[k]]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(len(taches)) as pool:
        resultats = pool.map(_ouvrier_demonstrations, taches)
    total, exclus = Counter(), Counter()
    for r in resultats:
        total.update(r["comptes"])
        exclus.update(r["exclus"])
    resume = {"côté": cote, "demandés": int(len(numeros)), "début": debut, "fichiers": [r["chemin"] for r in resultats], "comptes": dict(total),
              "exclus": dict(exclus), "ms_mediane_par_ouvrier": [r["ms_mediane"] for r in resultats],
              "secondes": round(time.perf_counter() - t0, 1), "ouvriers": len(taches)}
    (Path(dossier) / f"{nom}.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(resume, ensure_ascii=False, indent=1))
    return resume


# ═══════════════════════════════ la variante « scindée » : la forme et la construction en deux suites ═══════════════════════════════
#
# Dans les démonstrations ci-dessus, la construction (les décisions de F4) ne suit la décision « forme » que pour les trous dont la forme n'est
# pas proposée (21 %) : le constructeur n'apprend que sur les trous les plus gros. La variante scindée (trait `scinde`) pose deux suites de
# décisions sur le même calque du pas 1 : (1a) la décision « forme » seule ; (1b) les décisions de F4, pour TOUS les trous, comme une suite à
# part (le décodeur repart de zéro). En boucle fermée : si la forme pointée est ⟨construire⟩, la suite (1b) est jouée par un décodeur neuf.

def scinder(fichier_entree: Path, fichier_sortie: Path, monde) -> dict:
    """Réécrit un fichier de démonstrations (`compacter`) en variante scindée : chaque pas 1 devient deux pas 1 (mêmes lignes et arêtes) —
    la décision « forme » seule, puis les décisions de construction de F4 (recalculées depuis la cible du trou : elles ne dépendent que des
    règles et de la ligne de la marque)."""
    from pilote.code_trous import C_DRAP, C_GENRE, D_RACINE, G_SQUELETTE, compacter, decisions_du_squelette, squelette_de_la_cible
    from pilote.code_trous_reseau import Demonstrations
    z = dict(np.load(fichier_entree))
    n_pas = len(z["phases"])
    trous = sorted({int(x) for x in z["trous"]})
    cibles = {}
    for k in range(0, len(trous), 4096):
        for t in monde.jeu.lire(trous[k:k + 4096]):
            cibles[int(t["numéro"])] = t
    v = monde.vocabulaire
    morceaux, tampon = [], []
    for i in range(n_pas):
        p = Demonstrations.pas(z, i)
        decs = [{"sorte": int(d[0]), "contexte": int(d[1]), "noeud": int(d[2]),
                 "candidats": [(int(c[0]), int(c[1]), int(c[2])) for c in cs], "corrects": [j for j, c in enumerate(cs) if c[3]]}
                for d, cs in p["decisions"]]
        sortie = []
        if p["phase"] == 1:
            t = cibles[p["trou"]]
            lignes = p["lignes"]
            marque = int(np.flatnonzero((lignes[:, C_GENRE] == G_SQUELETTE) & ((lignes[:, C_DRAP] & D_RACINE) > 0))[0])
            construction = decisions_du_squelette(monde.regles, v, t["trou"]["rôle"], marque, squelette_de_la_cible(t["cible"]))
            sortie.append({"phase": 1, "lignes": lignes, "aretes": p["aretes"], "decisions": decs[:1]})
            sortie.append({"phase": 1, "lignes": lignes, "aretes": p["aretes"], "decisions": construction})
        else:
            sortie.append({"phase": p["phase"], "lignes": p["lignes"], "aretes": p["aretes"], "decisions": decs})
        tampon.append((p["trou"], sortie))
        if len(tampon) >= 2048:
            morceaux.append(compacter(tampon))
            tampon = []
    if tampon:
        morceaux.append(compacter(tampon))
    from pilote.code_trous import concatener
    tableaux = concatener(morceaux)
    np.savez_compressed(fichier_sortie, **tableaux)
    return {"entrée": str(fichier_entree), "pas avant": n_pas, "pas après": int(len(tableaux["phases"]))}


def _ouvrier_scinder(args):
    entree, sortie = args
    return scinder(Path(entree), Path(sortie), monde_p3b())


def scinder_tout(noms: list[str], ouvriers: int = 4, dossier: Path = DOSSIER_P3B, journal=print) -> list[dict]:
    """`<nom>-k.npz` → `<nom>s-k.npz` (ex. `train-a-0` → `train-as-0`, `dev-0` → `devs-0`) pour chaque fichier des noms donnés."""
    import multiprocessing as mp
    taches = []
    for nom in noms:
        for f in sorted(Path(dossier).glob(f"{nom}-[0-9]*.npz")):
            k = f.stem.rsplit("-", 1)[1]
            taches.append((str(f), str(Path(dossier) / f"{nom}s-{k}.npz")))
    with mp.get_context("spawn").Pool(min(ouvriers, len(taches))) as pool:
        r = pool.map(_ouvrier_scinder, taches)
    journal(json.dumps(r, ensure_ascii=False, indent=1))
    return r


# ═══════════════════════════════ la boucle fermée avec l'action de forme ═══════════════════════════════

def jouer_trou_formes(monde, reseau, trou: dict, roles_max: int, appareil="cpu", oracle: bool = True, scinde: bool = False,
                      apres_formes=None) -> dict:
    """Le pilote joue seul : la décision « forme » (une forme proposée, ou ⟨construire⟩ puis le squelette de F4 décision par décision), puis
    les pas 2 et 3 de F4 (`code_trous_mesurer.jouer_feuilles` : variantes « modèle », « sans copie », « règle ») ; avec `oracle`, les pas 2 et
    3 aussi au squelette du corrigé (la forme juste reliée si elle est proposée). Rend le verdict au format de `code_trous_mesurer`, plus la
    voie du squelette (« forme » / « construire ») et le témoin « première forme proposée ». `apres_formes(c1, cands, racines, ff)` : appelé
    une fois les formes posées dans le calque du pas 1 (P3-c y ajoute les arêtes de traits)."""
    from pilote.code_trous_mesurer import comparer_squelettes, jouer_decisions, jouer_feuilles, squelette_interactif
    from pilote.code_trous import squelette_de_la_cible
    from pilote.code_trous_reseau import Decodeur
    v, regles = monde.vocabulaire, monde.regles
    t0 = time.perf_counter()
    calque = calque_formes(monde, trou)
    ff = monde.fichiers(trou["base"], trou["fichier"])
    cands = candidats_de_forme(trou, ff, monde.table_des_sites, regles)
    spans = _spans_du_calque(calque)
    initial = calque.cloner()
    c1 = calque.cloner()
    racines = [l[0] for l in ajouter_formes(c1, cands, ff, spans)]
    if apres_formes is not None:                       # P3-c : les traits des formes posés dans le calque du pas 1
        apres_formes(c1, cands, racines, ff)
    t_construction = time.perf_counter() - t0
    cible = trou["cible"]
    forme = formes_de_cible(cible)[0]
    justes = [k for k, c in enumerate(cands) if c["forme"] == forme]
    role_site = trou["trou"]["rôle"]
    t1 = time.perf_counter()
    dec = Decodeur(reseau, c1.lignes(), c1.aretes_tableau(), roles_max, appareil)
    d = decision_de_forme(v, role_site, calque.marque, racines, [])
    k = dec.choisir(d["sorte"], d["contexte"], d["noeud"], d["candidats"])
    if k < len(racines):
        voie = "forme"
        sq = squelette_de_forme(cands[k]["squelette"], role_site)
        calque.forme_choisie = ajouter_formes(calque, [cands[k]], ff, spans)[0]
    else:
        voie = "construire"
        if scinde:                                      # variante scindée : la construction est une suite à part, décodeur neuf
            dec = Decodeur(reseau, c1.lignes(), c1.aretes_tableau(), roles_max, appareil)
        sq = jouer_decisions(dec, squelette_interactif(regles, v, role_site, calque.marque))
    t_pas1 = time.perf_counter() - t1
    sq_juste, sq_strict = comparer_squelettes(sq, cible, regles)
    comptes = {"copies": 0, "membres": 0, "nœuds": len(calque.noeuds), "arêtes": len(calque.aretes), "ms_copies": 0.0, "formes": len(cands),
               "nœuds pas 1": len(c1.noeuds)}
    verdicts, temps, sq_final = jouer_feuilles(monde, reseau, calque, sq, cible, roles_max, appareil, sq_juste, sq_strict, comptes)
    if oracle:
        sq_o = squelette_de_la_cible(cible)
        for n in sq_o:
            for fe in n["feuilles"]:
                fe.pop("cible", None)
        if justes:
            initial.forme_choisie = ajouter_formes(initial, [cands[justes[0]]], ff, spans)[0]
        verdicts_o, temps_o, _ = jouer_feuilles(monde, reseau, initial, sq_o, cible, roles_max, appareil, True, True, dict(comptes))
        for nom, vd in verdicts_o.items():
            verdicts[f"oracle : {nom}"] = vd
    return {"id": trou["id"], "sorte": trou["trou"]["sorte"], "taille": trou["trou"]["taille"], "base": trou["base"],
            "reconstructible": trou["reconstructible"], "squelette juste": sq_juste, "squelette strict": sq_strict, "voie": voie,
            "forme proposée": bool(justes), "témoin première forme": bool(cands) and cands[0]["forme"] == forme,
            "verdicts": verdicts, "squelette": sq_final, "comptes": comptes,
            "ms": {"construction": t_construction * 1e3, "pas 1": t_pas1 * 1e3, **temps, "total": (time.perf_counter() - t0) * 1e3}}


def _ouvrier_mesure(args) -> list[dict]:
    chemin_modele, numeros, oracle, scinde = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous_mesurer import VARIANTES
    from pilote.code_trous_reseau import charger_modele
    monde = monde_p3b()
    reseau, _ = charger_modele(Path(chemin_modele), "cpu")
    roles_max = reseau.config["roles_d_arete"] - 1
    trous = []
    for debut in range(0, len(numeros), 512):
        trous += monde.jeu.lire(numeros[debut:debut + 512])
    trous.sort(key=lambda t: (t["base"], t["fichier"]))
    sortie = []
    for trou in trous:
        try:
            r = jouer_trou_formes(monde, reseau, trou, roles_max, "cpu", oracle, scinde)
        except Exception as e:  # noqa: BLE001
            r = {"id": trou["id"], "sorte": trou["trou"]["sorte"], "taille": trou["trou"]["taille"], "base": trou["base"], "erreur": repr(e)[:200],
                 "reconstructible": trou["reconstructible"], "squelette juste": False, "squelette strict": False, "voie": "erreur",
                 "forme proposée": False, "témoin première forme": False,
                 "verdicts": {k: {"strict": False, "sans lettre libre": False, "feuilles justes": 0, "feuilles": 0, "par origine": {}} for k in VARIANTES},
                 "comptes": {}, "ms": {}}
        r["numéro"] = int(trou["numéro"])
        sortie.append(r)
    return sortie


def resumer_mesure(resultats: list[dict]) -> dict:
    """Le résumé de F4 (`code_trous_mesurer.resumer`) plus : la voie du squelette, squelette juste par voie et par tranche de taille, le
    témoin « première forme »."""
    from pilote.code_trous_mesurer import VARIANTES, pourcent, resumer
    for r in resultats:
        for k in VARIANTES:
            r["verdicts"].setdefault(k, {"strict": False, "sans lettre libre": False, "feuilles justes": 0, "feuilles": 0, "par origine": {}})
    s = resumer(resultats)
    n = len(resultats)
    voies = Counter(r["voie"] for r in resultats)
    s["voie du squelette"] = {k: pourcent(c, n) for k, c in voies.items()}
    s["squelette juste par voie"] = {k: pourcent(sum(r["squelette juste"] for r in resultats if r["voie"] == k), c) for k, c in voies.items()}
    s["forme juste proposée (plafond)"] = pourcent(sum(r["forme proposée"] for r in resultats), n)
    s["témoin première forme : squelette juste"] = pourcent(sum(r["témoin première forme"] for r in resultats), n)
    g = defaultdict(list)
    for r in resultats:
        g[tranche_de_taille(int(r["taille"]))].append(r)
    s["par tranche de taille"] = {t: {"trous": len(rs), "squelette juste": pourcent(sum(r["squelette juste"] for r in rs), len(rs)),
                                      "arbre identique": pourcent(sum(r["verdicts"]["modèle"]["strict"] for r in rs), len(rs)),
                                      "règle : arbre identique": pourcent(sum(r["verdicts"]["règle"]["strict"] for r in rs), len(rs)),
                                      "forme proposée": pourcent(sum(r["forme proposée"] for r in rs), len(rs)),
                                      "voie forme": pourcent(sum(r["voie"] == "forme" for r in rs), len(rs))}
                                  for t, rs in sorted(g.items())}
    return s


def mesurer(chemin_modele: Path, cote: str, ouvriers: int = 4, nombre: int | None = None, nom: str | None = None, oracle: bool = True, scinde: bool = False,
            journal=print) -> dict:
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    numeros = jeu.selection(cote)
    if nombre:
        numeros = numeros[:nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        morceaux = pool.map(_ouvrier_mesure, [(str(chemin_modele), p, oracle, scinde) for p in parts if p])
    resultats = sorted((r for m in morceaux for r in m), key=lambda r: r["numéro"])
    resume = resumer_mesure(resultats)
    resume["secondes"] = round(time.perf_counter() - t0, 1)
    resume["modèle"] = str(chemin_modele)
    resume["côté"] = cote
    nom = nom or f"pilote.trous-p3b-{Path(chemin_modele).stem.removeprefix('pilote-trous-p3b-')}.{cote}"
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    allege = [{k: v for k, v in r.items() if k != "squelette"} | {"feuilles": [(fe["clé"], fe.get("valeur"), fe.get("voie")) for n in r.get("squelette", []) for fe in n["feuilles"]]}
              for r in resultats]
    with gzip.open(MESURES / f"{nom}.trous.jsonl.gz", "wt", encoding="utf-8") as f:
        for r in allege:
            f.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    journal(json.dumps({k: v for k, v in resume.items() if k in ("tout", "voie du squelette", "squelette juste par voie", "forme juste proposée (plafond)",
                                                                  "témoin première forme : squelette juste", "par tranche de taille", "secondes")},
                       ensure_ascii=False, indent=1, default=str))
    return resume


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="commande")
    s = sp.add_parser("sites")
    s.add_argument("--limite", type=int, default=None)
    pl = sp.add_parser("plafond")
    pl.add_argument("--cote", default="dev")
    pl.add_argument("--ouvriers", type=int, default=4)
    pl.add_argument("--nombre", type=int, default=None)
    d = sp.add_parser("demonstrations")
    d.add_argument("--cote", default="train")
    d.add_argument("--nombre", type=int, default=100_000)
    d.add_argument("--debut", type=int, default=0)
    d.add_argument("--ouvriers", type=int, default=4)
    d.add_argument("--nom", required=True)
    me = sp.add_parser("mesurer")
    me.add_argument("--modele", type=Path, required=True)
    me.add_argument("--cote", default="dev")
    me.add_argument("--ouvriers", type=int, default=4)
    me.add_argument("--nombre", type=int, default=None)
    me.add_argument("--nom", default=None)
    me.add_argument("--sans-oracle", action="store_true")
    me.add_argument("--scinde", action="store_true", help="modèle entraîné sur les démonstrations scindées (forme, puis construction à part)")
    sc = sp.add_parser("scinder")
    sc.add_argument("noms", nargs="+")
    sc.add_argument("--ouvriers", type=int, default=4)
    a = p.parse_args()
    if a.commande == "sites":
        from trous.jeu import JeuDeTrous
        TableDesSites.construire(JeuDeTrous(), limite=a.limite).ecrire()
    elif a.commande == "plafond":
        plafond(a.cote, a.ouvriers, a.nombre)
    elif a.commande == "demonstrations":
        demonstrations(a.cote, a.nombre, a.ouvriers, a.nom, a.debut)
    elif a.commande == "mesurer":
        mesurer(a.modele, a.cote, a.ouvriers, a.nombre, a.nom, not a.sans_oracle, a.scinde)
    elif a.commande == "scinder":
        scinder_tout(a.noms, a.ouvriers)


if __name__ == "__main__":
    main()
