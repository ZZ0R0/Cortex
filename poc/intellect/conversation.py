"""La conversation rangée dans takalaya : un calque par conversation, un sous-calque par tour, des faits écrits dans la version de la
conversation (plan 2 de `docs/PLAN-REFLEXION.md`, §5 point 2 ; décision de l'utilisateur, PLAN-AGENT §8.4 point 4).

À quoi ça sert : le modèle d'interaction lit une fenêtre de 640 jetons. Au tour 20 d'une conversation, le tour 1 n'y est plus. Ici, ce que
le tour 1 a établi n'est pas dans la fenêtre : c'est un FAIT de takalaya, rangé dans le sous-calque `tour:1` du calque `conversation:N`,
écrit dans la version ouverte sur ce calque. Le modèle le relit par une requête (`recall my sister`), comme il lit un fait de la base.

Exemple réel (`tests/test_conversation.py`) :
- tour 1, l'utilisateur : « My sister is called Paule. » ; le modèle écrit `<q> note my sister = Paule </q>` ; ce module écrit le fait
  `affirmation{clé: «my sister», valeur: «Paule», tour: 1, exécuteur: «user»}` dans le calque `tour:1` ;
- tour 2 : « Who directed Polish-Russian War? » ; `follow #317 director` rend `#57 Xawery Żuławski` ; l'exécuteur écrit le fait
  `résultat{sujet: «Polish-Russian War», nœud_sujet: 317, relation: «director», valeur: «Xawery Żuławski», nœud: 57, base: «2wiki», tour: 2,
  exécuteur: «follow»}` dans `tour:2` ;
- tour 20 : « What is my sister called? » ; `recall my sister` rend
  `@1 [conversation › tour 1 · user] my sister = Paule` — la ligne est écrite par takalaya (`render_rules`, le gabarit du type de fait),
  le chemin de calque et l'exécuteur lus dans la version.

**Le schéma** (`schéma:conversation`, en données : aucune ligne de Rust ; la conversation est un conteneur de faits et de tours, pas une
structuration de phrases, PLAN-AGENT §8.4 point 3) :
- les types de calque `conversations` (la racine), `conversation`, `tour` ;
- les types de fait, chacun avec sa règle de rendu (takalaya D87) :
  - `affirmation{clé, valeur, tour, exécuteur}` — ce que l'utilisateur affirme : « {clé} = {valeur} » ;
  - `résultat{sujet, nœud_sujet, relation, valeur, nœud, base, tour, exécuteur, requête}` — une valeur lue par `follow` :
    « #{nœud_sujet} [{base}] {sujet} · {relation} · #{nœud} [{base}] {valeur} » ;
  - `calcul{requête, résultat, tour, exécuteur}` — le résultat de `compare`, `same`, `duration` : « {requête} → {résultat} ».

**La version** : une par conversation, ouverte sur son calque (`open_version(conversation:N)`). Un tour = une étape : `nouveau_tour`
garde l'étape du tour précédent (`commit_version`) et crée le sous-calque du tour dans la version (`version_create_calque`). `rembobiner(k)`
revient à la fin du tour k (`rewind_to`) : les tours suivants et leurs faits disparaissent, la base n'a jamais rien vu. `fermer` jette la
version (le cas des trajectoires d'entraînement : 167 000 conversations, rien à garder) ; `verser` la verse dans la base (`fold_into`).

**Les repères** : un fait se désigne par `@k`, son rang dans la conversation (1, 2, 3…), pas par son id de takalaya (dix chiffres que le
modèle recopierait pour rien). La table `@k` → id est relue dans les calques des tours, pas gardée à part : `faits()` parcourt
`version_calque_members` de chaque tour.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

SCHEMA = "schéma:conversation"
TYPES_DE_CALQUE = ("conversations", "conversation", "tour")
GABARITS = {
    "affirmation": "{clé} = {valeur}",
    # (un crochet est une partie facultative pour le gabarit de takalaya, D87 : il s'échappe par une barre oblique inverse)
    "résultat": "#{nœud_sujet} \\[{base}\\] {sujet} · {relation} · #{nœud} \\[{base}\\] {valeur}",
    "calcul": "{requête} → {résultat}",
}
ROLES = ("clé", "valeur", "sujet", "nœud_sujet", "relation", "nœud", "base", "tour", "exécuteur", "requête", "résultat", "rang")
ROLES_NOMBRES = frozenset({"nœud_sujet", "nœud", "tour", "rang"})
RAPPELS_MAX = 3
FAITS_MAX = 5


def mots(texte: str) -> list[str]:
    """Les mots d'un texte pour la recherche d'un fait : minuscules, sans accents ni ponctuation. « My Sister » → [« my », « sister »]."""
    t = unicodedata.normalize("NFKD", texte.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.findall(r"\w+", t)


@dataclass
class Fait:
    """Un fait de la conversation, relu dans la version : son repère `@k`, son id, son type, son tour, son exécuteur, ses parties (rôle →
    texte ou nombre), sa ligne rendue par takalaya."""
    rang: int
    id: int
    sorte: str
    tour: int
    executeur: str
    parties: dict
    ligne: str

    def texte_cherche(self) -> list[str]:
        """Les mots où une requête `recall` cherche : la clé d'une affirmation ; le sujet et la relation d'un résultat ; la requête d'un
        calcul."""
        if self.sorte == "affirmation":
            return mots(str(self.parties.get("clé", "")))
        if self.sorte == "résultat":
            return mots(f"{self.parties.get('sujet', '')} {self.parties.get('relation', '')}")
        return mots(str(self.parties.get("requête", "")))

    def rendu(self) -> str:
        """« @1 [conversation › tour 1 · user] my sister = Paule »."""
        return f"@{self.rang} [conversation › tour {self.tour} · {self.executeur}] {self.ligne}"


class Memoire:
    """La base des conversations (une base takalaya neuve, en mémoire), son schéma et sa racine. Une `Memoire` sert plusieurs
    conversations, chacune dans sa version.

    Exemple : `mem = Memoire()` ; `c = mem.ouvrir()` ; `c.nouveau_tour()` ; `c.affirmer("my sister", "Paule")` ; `c.nouveau_tour()` ;
    `c.rappeler("my sister")[0].rendu()` → « @1 [conversation › tour 1 · user] my sister = Paule ».
    """

    def __init__(self, base=None) -> None:
        import takalaya
        if base is None:
            from ingestion.vers_takalaya import FAMILLES
            base = takalaya.Takalaya("en", **FAMILLES)
        self.m = m = base
        self.schema = m.declare_schema(SCHEMA)
        self.types = {n: m.declare_type(self.schema, n) for n in (*TYPES_DE_CALQUE, *GABARITS)}
        self.roles = {n: m.declare_role(self.schema, n) for n in ROLES}
        self.nom_de_role = {v: k for k, v in self.roles.items()}
        self.sorte_de_type = {self.types[s]: s for s in GABARITS}
        rendu = m.vocabulary_id("rendu")
        for sorte, gabarit in GABARITS.items():
            if not m.rules_of(self.types[sorte]):
                m.add_rule(self.types[sorte], rendu, None, None, None, m.intern(gabarit))
        self.racine = m.create_calque(None, self.types["conversations"], "conversations")
        self.nombre = 0
        self.cache_valeurs: dict[str, int] = {}

    def valeur(self, role: str, x) -> int:
        """Le nœud d'une partie : un nombre pour les rôles numériques (`tour`, `nœud`…), une notion (le texte interné) sinon."""
        cle = f"{role in ROLES_NOMBRES}\0{x}"
        if cle not in self.cache_valeurs:
            self.cache_valeurs[cle] = self.m.number(str(int(x))) if role in ROLES_NOMBRES else self.m.intern(str(x))
        return self.cache_valeurs[cle]

    def ouvrir(self, nom: str | None = None) -> "Conversation":
        """Une conversation neuve : son calque `conversation:N` (dans la base, sous la racine) et sa version."""
        self.nombre += 1
        calque = self.m.create_calque(self.racine, self.types["conversation"], nom or f"conversation:{self.nombre}")
        return Conversation(self, calque, self.m.open_version(calque))


class Conversation:
    """Une conversation : son calque, sa version, le tour en cours (voir l'en-tête du module)."""

    def __init__(self, memoire: Memoire, calque: int, version: int) -> None:
        self.mem, self.calque, self.version = memoire, calque, version
        self.tour = 0
        self.calque_du_tour: int | None = None
        self.ecrits = 0                 # le nombre de faits écrits (le rang du suivant)
        self.etapes_au_debut: dict[int, int] = {}      # tour k → le nombre d'étapes gardées quand il s'est ouvert (tours 1…k-1)

    @property
    def m(self):
        return self.mem.m

    def nouveau_tour(self) -> int:
        """Ferme le tour en cours (son étape est gardée) et ouvre le suivant : un sous-calque `tour:k` dans la version. Rend k."""
        if self.calque_du_tour is not None:
            self.m.commit_version(self.version)
        self.tour += 1
        self.etapes_au_debut[self.tour] = self.m.version_step_count(self.version)
        self.calque_du_tour = self.m.version_create_calque(self.version, self.calque, self.mem.types["tour"], f"tour:{self.tour}")
        return self.tour

    def ecrire(self, sorte: str, executeur: str, **parties) -> Fait:
        """Un fait de cette sorte dans le calque du tour en cours, écrit dans la version ; rend le fait relu."""
        if self.calque_du_tour is None:
            self.nouveau_tour()
        self.ecrits += 1
        mem = self.mem
        roles = [(mem.roles["tour"], mem.valeur("tour", self.tour)), (mem.roles["exécuteur"], mem.valeur("exécuteur", executeur)),
                 (mem.roles["rang"], mem.valeur("rang", self.ecrits))]
        roles += [(mem.roles[r], mem.valeur(r, x)) for r, x in parties.items() if x is not None]
        fait, _ = self.m.version_compound_in(self.version, self.calque_du_tour, mem.types[sorte], roles, 1)
        return self.relire(fait)

    def affirmer(self, cle: str, valeur: str) -> Fait:
        """Ce que l'utilisateur affirme (`note my sister = Paule`)."""
        return self.ecrire("affirmation", "user", clé=cle, valeur=valeur)

    def relire(self, fait: int) -> Fait:
        """Un fait relu dans la version : ses parties (`version_parts`), sa ligne (`render_rules` à travers la version)."""
        m, mem = self.m, self.mem
        parties = {}
        for role, noeud in m.version_parts(self.version, fait):
            nom = mem.nom_de_role.get(role)
            if nom is None:
                continue
            parties[nom] = int(m.numeric(noeud)) if nom in ROLES_NOMBRES else m.name(noeud)
        sorte = mem.sorte_de_type.get(m.version_head(self.version, fait), "?")
        return Fait(parties.pop("rang", 0), fait, sorte, parties.pop("tour", 0), parties.pop("exécuteur", "?"), parties,
                    m.render_rules(fait, self.version))

    def faits(self) -> list[Fait]:
        """Tous les faits de la conversation, relus dans les calques de ses tours (dans la version), du plus ancien au plus récent."""
        sortie = []
        for tour in self.m.version_calque_members(self.version, self.calque, self.mem.types["tour"]):
            for fait in self.m.version_calque_members(self.version, tour, None):
                if (self.m.version_compound_count(self.version, fait) or 0) > 0:
                    sortie.append(self.relire(fait))
        return sorted(sortie, key=lambda f: f.rang)

    def rappeler(self, requete: str, nombre: int = RAPPELS_MAX) -> list[Fait]:
        """Les faits dont les mots cherchés (`Fait.texte_cherche`) contiennent tous les mots de la requête, du tour le plus récent au plus
        ancien et, dans un tour, dans l'ordre où ils ont été écrits (les valeurs d'un `follow` de la plus comptée à la moins comptée), au plus
        `nombre`. Exemple : `rappeler("director")` → les `résultat` du dernier tour qui a lu un réalisateur."""
        voulus = mots(requete)
        if not voulus:
            return []
        trouves = [f for f in self.faits() if all(w in f.texte_cherche() for w in voulus)]
        return sorted(trouves, key=lambda f: (-f.tour, f.rang))[:nombre]

    def derniers(self, nombre: int = FAITS_MAX) -> list[Fait]:
        """Les derniers faits écrits, du plus récent au plus ancien."""
        return sorted(self.faits(), key=lambda f: -f.rang)[:nombre]

    def rembobiner(self, tour: int) -> None:
        """Revient à la fin du tour `tour` : les tours suivants et leurs faits disparaissent de la version (`rewind_to`) ; le tour en cours
        redevient `tour` (le suivant s'ouvrira par `nouveau_tour`)."""
        if tour >= self.tour:
            return
        self.m.rewind_to(self.version, self.etapes_au_debut[tour + 1])
        self.etapes_au_debut = {k: e for k, e in self.etapes_au_debut.items() if k <= tour}
        self.tour = tour
        self.calque_du_tour = None
        self.ecrits = max((f.rang for f in self.faits()), default=0)

    def fermer(self) -> None:
        """Jette la version (rien de la conversation ne reste dans la base)."""
        self.m.drop_version(self.version)

    def verser(self) -> int:
        """Verse la version dans la base (`fold_into`) : les tours et leurs faits deviennent des calques et des faits de la base."""
        self.m.commit_version(self.version)
        return self.m.fold_into(self.version)
