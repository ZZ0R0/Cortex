"""P3 de PLAN-INTELLIGENCE : le lecteur du jeu de remplissage de trous (écrit par `trous/generer.py`).

À quoi ça sert : le pilote (P1) doit pouvoir itérer les tâches de trou par lots et obtenir, pour chacune, l'état de la tâche — la fonction
avec le trou, ce qui est visible au site, les candidats par origine — sans relire le format des fichiers.

Ce qu'on a sur le disque (`poc/data/jeux/trous/`) : des `.jsonl.gz` faits de membres gzip de 512 lignes ; `index.npy`, une ligne par trou
(côté, base, paquet, décalage et longueur du membre, ligne dans le membre, fichier, sorte, taille, rang, nombre de feuilles,
reconstructible) ; `fichiers-<base>.jsonl.gz`, une ligne par fichier (imports, noms du fichier, littéraux avec leur octet) ;
`manifeste.json`.

Exemple :

    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    for lot in jeu.lots("train", taille=64, rang_max=3):        # 64 tâches à la fois, mélangées (graine 20261101)
        for trou in lot:
            etat = jeu.etat(trou)
            etat["texte"]        # la fonction avec « ⟨TROU⟩ » à la place du sous-arbre retiré
            etat["candidats"]    # {"portée": [...], "membres": [...], "import": {nom local: chemin pointé}, "littéraux": [...]}
            trou["cible"]        # l'arbre à recréer, nœud par nœud, chaque feuille avec son origine
"""

from __future__ import annotations

import bisect
import gzip
import json
import random
import sys
import time
import zlib
from collections import OrderedDict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DOSSIER = RACINE_POC / "data" / "jeux" / "trous"
COTES = ("train", "dev", "test")
GRAINE = 20261101


class JeuDeTrous:
    """Le jeu ouvert : l'index en mémoire (quelques dizaines de Mo), les fichiers de données ouverts à la demande, un cache des derniers
    membres décompressés et des tables de fichiers déjà lues."""

    def __init__(self, dossier: Path = DOSSIER, membres_en_cache: int = 64):
        self.dossier = Path(dossier)
        self.manifeste = json.loads((self.dossier / "manifeste.json").read_text(encoding="utf-8"))
        self.index = np.load(self.dossier / "index.npy")
        self.paquets: list[str] = self.manifeste["paquets"]
        self.sortes: list[str] = self.manifeste["sortes"]
        self.bases: list[str] = self.manifeste["bases_sources"] if "bases_sources" in self.manifeste else [
            "stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft"]
        self._fichiers: dict[int, object] = {}
        self._membres: OrderedDict = OrderedDict()
        self._capacite = membres_en_cache
        self._tables: dict[str, dict[int, dict]] = {}
        self._litteraux: OrderedDict = OrderedDict()      # (base, fichier) → (octets triés, textes, compte, liste triée)

    # ─────────────────────────── la sélection ───────────────────────────

    def selection(self, cote: str | None = "train", rang_max: int | None = None, sortes: list[str] | None = None,
                  bases: list[str] | None = None, reconstructible: bool | None = None, taille_max: int | None = None) -> np.ndarray:
        """Les numéros (lignes de l'index) des trous qui passent les filtres. Exemple : `selection("train", rang_max=3)` → le jeu
        principal d'entraînement ; `selection("dev", sortes=["appel"], reconstructible=True)`."""
        x = self.index
        garde = np.ones(len(x), bool)
        if cote is not None:
            garde &= x["cote"] == COTES.index(cote)
        if rang_max is not None:
            garde &= x["rang"] <= rang_max
        if sortes is not None:
            garde &= np.isin(x["sorte"], [self.sortes.index(s) for s in sortes])
        if bases is not None:
            garde &= np.isin(x["base"], [self.bases.index(b) for b in bases])
        if reconstructible is not None:
            garde &= x["reconstructible"] == int(reconstructible)
        if taille_max is not None:
            garde &= x["taille"] <= taille_max
        return np.flatnonzero(garde)

    # ─────────────────────────── la lecture ───────────────────────────

    def _membre(self, paquet: int, decalage: int, longueur: int) -> list[bytes]:
        cle = (paquet, decalage)
        if cle in self._membres:
            self._membres.move_to_end(cle)
            return self._membres[cle]
        if paquet not in self._fichiers:
            self._fichiers[paquet] = (self.dossier / self.paquets[paquet]).open("rb")
        f = self._fichiers[paquet]
        f.seek(decalage)
        lignes = zlib.decompress(f.read(longueur), 31).split(b"\n")
        self._membres[cle] = lignes
        if len(self._membres) > self._capacite:
            self._membres.popitem(last=False)
        return lignes

    def lire(self, numeros) -> list[dict]:
        """Les trous de ces numéros, dans l'ordre donné ; chaque membre gzip n'est décompressé qu'une fois par appel."""
        numeros = [int(i) for i in numeros]
        ordre = sorted(range(len(numeros)), key=lambda k: (self.index["paquet"][numeros[k]], self.index["decalage"][numeros[k]]))
        sortie: list[dict | None] = [None] * len(numeros)
        for k in ordre:
            r = self.index[numeros[k]]
            lignes = self._membre(int(r["paquet"]), int(r["decalage"]), int(r["longueur"]))
            t = json.loads(lignes[int(r["ligne"])])
            t["numéro"] = numeros[k]
            sortie[k] = t
        return sortie

    def lots(self, cote: str = "train", taille: int = 64, melanger: bool = True, graine: int = GRAINE, **filtres):
        """Les trous par lots de `taille`. Mélangés : l'ordre des membres gzip est tiré, puis l'ordre des lignes dans une fenêtre de 8
        membres (chaque membre n'est décompressé qu'une fois par passe). Exemple : `for lot in jeu.lots("train", 64, rang_max=3): …`."""
        numeros = self.selection(cote, **filtres)
        if not len(numeros):
            return
        cles = self.index["paquet"][numeros].astype(np.int64) << 40 | self.index["decalage"][numeros].astype(np.int64)
        groupes: dict[int, list[int]] = {}
        for c, n in zip(cles.tolist(), numeros.tolist()):
            groupes.setdefault(c, []).append(n)
        membres = list(groupes)
        hasard = random.Random(graine)
        if melanger:
            hasard.shuffle(membres)
        tampon: list[int] = []
        for i in range(0, len(membres), 8):
            fenetre = [n for m in membres[i:i + 8] for n in groupes[m]]
            if melanger:
                hasard.shuffle(fenetre)
            tampon += fenetre
            while len(tampon) >= taille:
                yield self.lire(tampon[:taille])
                tampon = tampon[taille:]
        if tampon:
            yield self.lire(tampon)

    def table(self, base: str, fichier: int) -> dict | None:
        """La ligne de `fichiers-<base>.jsonl.gz` d'un fichier : imports, noms liés au niveau du fichier, littéraux (texte, octet)."""
        if base not in self._tables:
            t = {}
            chemin = self.dossier / f"fichiers-{base}.jsonl.gz"
            if chemin.exists():
                with gzip.open(chemin, "rt", encoding="utf-8") as g:
                    for ligne in g:
                        d = json.loads(ligne)
                        t[d["fichier"]] = d
            self._tables[base] = t
        return self._tables[base].get(fichier)

    # ─────────────────────────── l'état d'une tâche ───────────────────────────

    def etat(self, trou: dict) -> dict:
        """L'état de la tâche, tel que le pilote le voit avant d'agir — rien n'y vient de la cible :

        - `texte` : la fonction avec la marque `⟨TROU⟩` ; `position` : l'indice (en caractères) de la marque ;
        - `site` : la sorte du trou (appel, condition…), le type du parent et le rôle à remplir (`argument#2`), les ids de base de la
          fonction, du parent et du fichier (pour lire takalaya : `Archive.resolve_name(nom, fonction)`, `render_node`) ;
        - `portée` : les noms visibles au site, par provenance : liés dans la fonction hors du trou, lus ailleurs dans la fonction,
          des fonctions englobantes, du fichier, membres de la classe ; les natifs sont implicites (`dir(builtins)`) ;
        - `candidats` : par origine — `portée` (tous les noms visibles ci-dessus), `membres` (pour `self.x`), `import` (nom local →
          chemin pointé, à passer à `connaissance.recherche.Corpus.resoudre_import`), `littéraux` (les littéraux du fichier hors du trou,
          pour l'édition) ; la copie se cherche par `Corpus.formes_proches` sur un nœud en construction (elle dépend de ce qu'on écrit).
        """
        table = self.table(trou["base"], trou["fichier"]) or {}
        t = trou["trou"]
        p = trou["portée"]
        litteraux = self.litteraux_hors_du_trou(trou["base"], trou["fichier"], table, t["début"], t["fin"])
        portee = {"fonction": p["fonction"], "lus": p["lus"], "englobantes": p["englobantes"], "fichier": table.get("noms", []),
                  "membres": p["membres"]}
        return {
            "texte": trou["texte_avec_trou"], "position": trou["position"], "marque": trou["marque"],
            "site": {"sorte": t["sorte"], "rôle": t["rôle"], "type_parent": t["type_parent"], "parent": t["parent"],
                     "fonction": trou["fonction"]["calque"], "fichier": trou["fonction"]["fichier_calque"], "base": trou["base"],
                     "ligne": t["ligne"]},
            "portée": portee,
            "candidats": {"portée": sorted(set(p["fonction"]) | set(p["lus"]) | set(p["englobantes"]) | set(table.get("noms", []))),
                          "membres": p["membres"], "import": table.get("imports", {}), "littéraux": litteraux},
        }

    def litteraux_hors_du_trou(self, base: str, fichier: int, table: dict, debut: int, fin: int) -> list[str]:
        """Les textes distincts des littéraux du fichier, sans ceux qui ne sont écrits QUE dans le trou (octets [début, fin)) : la liste du
        fichier est calculée une fois (cache), le trou n'en retire que ce qu'il contient."""
        cle = (base, fichier)
        if cle not in self._litteraux:
            paires = sorted((octet, texte) for texte, octet in table.get("littéraux", ()))
            compte: dict[str, int] = {}
            for _, texte in paires:
                compte[texte] = compte.get(texte, 0) + 1
            self._litteraux[cle] = ([o for o, _ in paires], [x for _, x in paires], compte, sorted(compte))
            if len(self._litteraux) > 4096:
                self._litteraux.popitem(last=False)
        octets, textes, compte, tous = self._litteraux[cle]
        i, j = bisect.bisect_left(octets, debut), bisect.bisect_left(octets, fin)
        if i == j:
            return tous
        dans = {}
        for x in textes[i:j]:
            dans[x] = dans.get(x, 0) + 1
        retires = {x for x, k in dans.items() if compte[x] == k}
        return [x for x in tous if x not in retires] if retires else tous

    def fermer(self) -> None:
        for f in self._fichiers.values():
            f.close()
        self._fichiers.clear()


def mesurer_vitesse(jeu: JeuDeTrous, cote: str = "train", lots: int = 200, taille: int = 64) -> dict:
    """Trous par seconde : (1) lus seuls, (2) lus et mis en état (`etat`), sur `lots` lots mélangés ; les tables des fichiers sont
    chargées avant (une fois par processus, temps donné à part)."""
    debut = time.perf_counter()
    for b in jeu.bases:
        jeu.table(b, 0)
    sortie = {"chargement des tables de fichiers (s, une fois)": round(time.perf_counter() - debut, 2)}
    for avec_etat in (False, True):
        debut = time.perf_counter()
        n = 0
        for k, lot in enumerate(jeu.lots(cote, taille, graine=GRAINE + int(avec_etat))):
            if avec_etat:
                for t in lot:
                    jeu.etat(t)
            n += len(lot)
            if k + 1 >= lots:
                break
        duree = time.perf_counter() - debut
        sortie["lus et mis en état" if avec_etat else "lus"] = {"trous": n, "secondes": round(duree, 2), "trous par seconde": round(n / duree)}
    return sortie


if __name__ == "__main__":
    jeu = JeuDeTrous()
    print(json.dumps(mesurer_vitesse(jeu), ensure_ascii=False, indent=1))
