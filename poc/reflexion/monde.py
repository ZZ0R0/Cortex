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
    _chemins: dict[int, list[str]] = field(default_factory=dict)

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
        """Le parent de structure d'un nœud de la base et le rôle par lequel il le contient (takalaya D110, `structure_parent`).

        `structure_parent` ne voit pas les parties qu'un calque vise alors qu'elles sont rangées dans le calque au-dessus de lui : le nom
        d'une fonction (`def f` : le `nom` est rangé dans le fichier), son annotation de retour, ses décorateurs, les bases d'une classe
        (5 225 nœuds sur les 374 408 de `poc/`, PLAN-REFLEXION §11.6) : pour eux, le calque qui les vise par l'un de ces rôles (un lien
        entrant). Un fichier ou un dossier n'a pas de parent ici (la vue ne monte pas au-dessus d'un fichier)."""
        t, m = self.t, self.m
        if t.type_de(noeud) in ("fichier", "dossier", "projet"):
            return None
        trouve = m.structure_parent(noeud)
        if trouve is not None:
            return trouve[0], self.noms_de_role.get(trouve[1], trouve[1])
        for role, identifiant in self.roles_de_calque:
            for source in m.sources_in_family(noeud, t.stats, identifiant):
                if t.type_de(source) in TYPES_CALQUES and not m.is_compound(source):
                    return source, role
        return None

    @property
    def noms_de_role(self) -> dict[int, str]:
        if "_noms_de_role" not in self.__dict__:
            self._noms_de_role = {v: k for k, v in self.t.roles.items()}
        return self._noms_de_role

    @property
    def roles_de_calque(self) -> list[tuple[str, int]]:
        """Les rôles par lesquels un calque vise une partie rangée au-dessus de lui : `nom`, `retour`, `décorateur#k`, `base#k`."""
        if "_roles_de_calque" not in self.__dict__:
            self._roles_de_calque = sorted((nom, i) for nom, i in self.t.roles.items()
                                           if nom.partition("#")[0] in ("nom", "retour", "décorateur", "base"))
        return self._roles_de_calque

    def octets(self, fichier: int) -> bytes:
        """Le texte source d'un calque fichier en octets (gardé : `m.source` recopie le texte à chaque appel)."""
        if not hasattr(self, "_octets"):
            self._octets = {}
        if fichier not in self._octets:
            self._octets[fichier] = (self.m.source(fichier) or "").encode("utf-8")
        return self._octets[fichier]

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
