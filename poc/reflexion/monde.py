"""Le monde d'une tâche : une base takalaya V3 du code, le calque où la version du code se pose, les fichiers, la copie où les tests tournent.

À quoi ça sert : une tâche de réflexion modifie du code dans une version de takalaya ; elle a besoin de la base de ce code, du chemin de
chaque fichier, et d'une copie du dépôt où lancer pytest sur les textes que la version rend. Le dépôt `poc/` change pendant que d'autres
agents y travaillent : on ne travaille jamais dessus, mais sur un **instantané**, `git archive <sha> poc` dépaqueté dans
`data/reflexion/instantanes/<sha court>/poc` (les octets d'un commit, pas l'arbre de travail : deux lancements sur le même sha voient la même
base, id pour id).

Deux sortes de monde :
- `monde_du_poc` : tout `poc/` à un commit (≈ 480 000 ids, ≈ 30 s d'analyse et de traduction) ; la version du code est posée sur le
  calque du projet (`cortex-poc`) ; les tâches fabriquées y vivent ;
- `monde_d_un_fichier_de_commit` : le fichier d'avant d'un commit seul (la base de `differences.base_d_avant`), la version posée sur le
  calque du fichier ; les tâches tirées des commits y vivent, avec les opérations que `differences.rejouer` a calculées.

Exemple : `sha, dossier = instantane()` ; `monde = monde_du_poc(tk, dossier, sha)` ; `monde.fichiers["poc/ingestion/dates.py"]` → le calque
du fichier ; `monde.chemin_de(est_date)` → ["poc", "ingestion", "dates.py", "est_date"].
"""

from __future__ import annotations

import subprocess
import tarfile
import io
import time
from dataclasses import dataclass, field
from pathlib import Path

from code_python.analyseur import RACINE_POC, Projet
from code_python.convention import parties_de
from code_python.vers_v3 import RepondeurV3, construire

DEPOT = RACINE_POC.parent
DOSSIER = RACINE_POC / "data" / "reflexion"
TYPES_CALQUES = {"projet", "dossier", "fichier", "fonction", "classe", "lambda", "compréhension", "natifs", "externes"}


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=DEPOT, capture_output=True, text=True, check=True).stdout


def instantane(sha: str | None = None, dossier: Path = DOSSIER / "instantanes") -> tuple[str, Path]:
    """L'instantané de `poc/` à un commit : `git archive <sha> poc` dépaqueté une seule fois ; rend (sha complet, dossier qui contient `poc/`).

    Exemple : `instantane()` → (« fb9ad4e… », data/reflexion/instantanes/fb9ad4e1b2c3/) ; un second appel ne refait rien.
    """
    sha = git("rev-parse", sha or "HEAD").strip()
    cible = dossier / sha[:12]
    if not (cible / "poc").exists():
        provisoire = cible.with_name(cible.name + ".provisoire")
        provisoire.mkdir(parents=True, exist_ok=True)
        archive = subprocess.run(["git", "archive", sha, "poc"], cwd=DEPOT, capture_output=True, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(provisoire, filter="data")
        provisoire.rename(cible)
    return sha, cible


@dataclass
class Monde:
    """Une base V3 du code et ce qu'il faut autour (voir l'en-tête).

    `attache` : le calque où la version du code est posée ; `fichiers` : chemin (« poc/ingestion/dates.py ») → calque du fichier ;
    `copie` : le dossier qui contient `poc/` (pour pytest), ou rien ; `nom` : « poc@fb9ad4e1b2c3 » ou « commit 3f2a1b0 poc/x.py ».
    """

    t: object
    repondeur: RepondeurV3
    attache: int | None
    fichiers: dict[str, int]
    copie: Path | None
    nom: str
    mesure: dict = field(default_factory=dict)
    _parents: dict[int, tuple[int, str]] | None = None
    _chemins: dict[int, list[str]] = field(default_factory=dict)
    _parents_faits: set[int] = field(default_factory=set)

    @property
    def m(self):
        return self.t.m

    @property
    def racine(self) -> int:
        return self.repondeur.racine

    def chemin_du_fichier(self, fichier: int) -> str:
        """Le chemin d'un calque fichier (« poc/ingestion/dates.py »)."""
        if not hasattr(self, "_chemin_par_fichier"):
            self._chemin_par_fichier = {f: c for c, f in self.fichiers.items()}
        return self._chemin_par_fichier.get(fichier, "?")

    def chemin_de(self, noeud: int) -> list[str]:
        """Les noms des calques qui contiennent un nœud, du plus haut (sous le projet) au plus proche ; le nœud lui-même s'il est un calque.

        Exemple : un appel dans `rattacher_detail` → ["poc", "ingestion", "identite.py", "rattacher_detail"].
        """
        if noeud not in self._chemins:
            noms = []
            for calque in self.m.calque_path(noeud):
                if calque == self.racine:
                    break
                if calque == noeud and self.t.type_de(noeud) not in TYPES_CALQUES:
                    continue
                nom = self.m.name(calque)
                if nom is not None:
                    noms.append(nom)
            self._chemins[noeud] = list(reversed(noms))
        return self._chemins[noeud]

    def parent(self, noeud: int) -> tuple[int, str] | None:
        """Le parent de structure d'un nœud et le rôle par lequel il le contient (takalaya n'a pas de lecture « le parent d'un nœud » : voir
        les APIs manquantes de PLAN-REFLEXION §10) ; l'index est calculé fichier par fichier, au premier besoin (≈ 0,1 s par fichier)."""
        fichier = self.t.calque_fichier(noeud)
        if fichier is None:
            return None
        if self._parents is None:
            self._parents = {}
        if fichier not in self._parents_faits:
            debut = time.perf_counter()
            for n in sorted(self.t.noeuds_du_fichier[fichier]):
                for role, enfant in parties_de(self.t, n):
                    self._parents.setdefault(enfant, (n, role))
            self._parents_faits.add(fichier)
            self.mesure["index des parents (s)"] = round(self.mesure.get("index des parents (s)", 0) + time.perf_counter() - debut, 2)
        return self._parents.get(noeud)

    def figer(self, chemin: Path) -> None:
        """Sauve la base telle qu'elle est (avant toute tâche) : `recharger` la remet avant chaque tâche, pour que la même tâche rende les
        mêmes ids quel que soit ce qui a tourné avant dans le processus (takalaya ne rend pas les ids d'une version jetée)."""
        chemin.parent.mkdir(parents=True, exist_ok=True)
        self.m.save(str(chemin))
        self._fige = chemin

    def recharger(self, tk) -> None:
        """La base d'avant toute tâche (`figer`), rechargée (≈ 0,6 s pour `poc/` entier) ; les lectures du traducteur suivent."""
        if getattr(self, "_fige", None) is None:
            return
        self.t.m = tk.Takalaya.load(str(self._fige))
        self.repondeur.m = self.t.m
        self.t._schema_reflexion = None

    def octets(self, fichier: int) -> bytes:
        """Le texte source d'un calque fichier en octets (gardé : `m.source` recopie le texte à chaque appel)."""
        if not hasattr(self, "_octets"):
            self._octets = {}
        if fichier not in self._octets:
            self._octets[fichier] = (self.m.source(fichier) or "").encode("utf-8")
        return self._octets[fichier]

    def indexer_les_parents(self) -> None:
        """L'index des parents de tous les fichiers, d'un coup (≈ 20 s pour `poc/`) : hors du coût des pas."""
        for f in sorted(self.fichiers.values()):
            noeuds = self.t.noeuds_du_fichier[f]
            if noeuds:
                self.parent(min(noeuds))

    def fichier_de(self, noeud: int) -> int | None:
        return self.t.calque_fichier(noeud)


def monde_du_poc(tk, dossier: Path, sha: str = "") -> Monde:
    """La base V3 de tout `poc/` d'un instantané (`dossier/poc`, sans `data/`) ; la version du code se pose sur le calque du projet."""
    debut = time.perf_counter()
    config = {"racine": dossier, "dossier": "poc", "modules": "poc", "exclus": ["poc/data"]}
    projet = Projet("cortex-poc", config).analyser()
    t, mesure = construire(tk, {"cortex-poc": projet.operations()})
    repondeur = RepondeurV3(t, "cortex-poc")
    fichiers = {chemin: repondeur.fichier_par_chemin(chemin) for chemin in projet.fichiers}
    mesure["analyse et base (s)"] = round(time.perf_counter() - debut, 1)
    return Monde(t, repondeur, repondeur.racine, fichiers, dossier, f"poc@{sha[:12]}", mesure)


def monde_modifie(tk, dossier: Path, sha: str, textes: dict[str, str]) -> Monde:
    """La base V3 de tout `poc/` d'un instantané où des fichiers ont un autre texte (chemin « poc/… » → texte) : une faute injectée, deux
    arguments inversés (PLAN-REFLEXION §11). La faute est dans la base, comme dans un dépôt réel : la vue, le texte court, le rendu la
    montrent tous ; la version du code part de là. Rend un monde dont `copie` est l'instantané d'origine (pytest y écrit les textes rendus :
    l'empreinte d'un résultat se calcule par rapport à l'original, donc deux tâches qui rendent les mêmes textes partagent leur verdict).

    Ce qu'elle fait : copie `dossier/poc` (≈ 5 Mo) dans un dossier provisoire, y écrit les textes, analyse (≈ 15 s pour `poc/`), efface.
    Exemple : `monde_modifie(tk, instantane()[1], sha, {"poc/ingestion/dates.py": texte_fautif})`.
    """
    import shutil
    import tempfile
    (DOSSIER / "tmp").mkdir(parents=True, exist_ok=True)
    provisoire = Path(tempfile.mkdtemp(prefix="monde-", dir=DOSSIER / "tmp"))
    try:
        shutil.copytree(dossier / "poc", provisoire / "poc", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        for chemin, texte in textes.items():
            (provisoire / chemin).write_text(texte, encoding="utf-8")
        monde = monde_du_poc(tk, provisoire, sha)
    finally:
        shutil.rmtree(provisoire, ignore_errors=True)
    monde.copie = dossier
    monde.nom = f"poc@{sha[:12]} modifié ({', '.join(sorted(textes))})"
    return monde


def monde_d_un_fichier_de_commit(tk, paquet: dict):
    """La base du fichier d'avant d'un commit (`differences.rejouer` : schéma, projet « avant », le fichier), et la modification rejouée
    (ses opérations, son niveau). Rend (monde, modification)."""
    from code_python.differences import Modification, rejouer
    modification = rejouer(tk, Modification(paquet["chemin"], paquet["avant"], paquet["apres"]))
    t, fichier = modification.base
    repondeur = RepondeurV3(t, "avant")
    monde = Monde(t, repondeur, fichier, {paquet["chemin"]: fichier}, None, f"commit {paquet['sha'][:7]} {paquet['chemin']}")
    return monde, modification
