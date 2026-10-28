#!/usr/bin/env python3
"""L'exécuteur des requêtes en texte du modèle d'interaction (PLAN-AGENT §3.2, §6 ; `takalaya/V3.md` F12 : « une requête = un appel de
l'API, écrit en texte »).

    cd poc && ../.venv/bin/python intellect/requetes.py --base data/takalaya/2wiki-contextes.rkyv \\
        'resolve("Polish-Russian War (Film)")' 'follow(#317, "director")' 'follow(#57, "mother")'

À quoi ça sert : le modèle d'interaction (`interaction_modele.py`) écrit dans son propre flux une requête entre `<q>` et `</q>` ; la boucle
d'inférence s'arrête, ce module exécute la requête sur la base takalaya et rend le texte que la boucle insère entre `<r>` et `</r>`.
Le modèle n'apprend jamais un fait : il apprend à demander (écrire la requête) et à dire (recopier ce que `<r>` contient).

**La liste fermée des appels** (cinq ; toute autre forme rend `error: …`). La forme écrite par le modèle est séparée par des blancs —
`resolve Polish-Russian War (Film)`, `follow #317 director`, `compare #12 #34` — parce qu'un nom recopié de la question doit se découper
en jetons comme dans la question : `resolve("Brown Sugar")` collerait le guillemet au nom (« ("Br », « own ») alors que la question écrit
« ␣Brown » ; la forme d'appel (`resolve("…")`, `follow(#317, "director")`) est acceptée aussi.

1. `resolve("texte")` — les nœuds que le texte d'une entité désigne, au plus 4, le meilleur d'abord. Mêmes règles que la mesure de
   couverture (`mesures.couverture.Resolveur` : la clé d'article avec sa parenthèse, la forme du titre, les lemmes, puis les canoniques
   dont le nœud est l'alias), plus les clés d'articles homonymes de la même forme (« Fame » → `fame`, puis `fame (1936 film)` et
   `fame (2009 film)` quand le corpus a ces titres). Exemple : `resolve("Polish-Russian War (Film)")` → `#317 Polish-Russian War`.
2. `follow(#id, "relation")` — les valeurs de la relation pour ce nœud, avec leur compte (le nombre de lectures qui l'ont écrite), triées
   du plus compté au moins compté, au plus 5. Les relations sont celles de 2Wiki (Wikidata), traduites en rôles de takalaya par la table
   du banc d'ingestion (`mesures.banc_extracteur.RELATIONS_TAKALAYA`) : `director` → l'événement `direct{patient: film, agent: X}`,
   `date of birth` → le lien `naissance` ou `bear{…, moment}`, `mother` → `parent{enfant: S, mere: X}`… Le nœud est étendu à ses
   graphies (liens `alias` dans les deux sens, englobant `dans`, filtrés par la ressemblance des noms : `Banc.etendre`). Exemple :
   `follow(#317, "director")` → `#57 Xawery Żuławski (1)`.
3. `compare(#a, #b)` — l'ordre de deux dates (ou de deux durées) : `#a 2003 > #b 1932`, `<`, ou `=` quand on ne peut pas trancher (même
   année et l'une sans mois). Pourquoi un appel et pas une lecture par le modèle : comparer « 12 June 1516 » et « 1517 » est un calcul ;
   le faire faire au réseau coûterait des paramètres et des erreurs pour un geste que dix lignes font exactement. Le modèle apprend
   seulement quoi comparer et que « first / earlier / older » prend le côté `<`.
4. `same(#a, #b)` — deux valeurs désignent-elles la même chose : `yes` / `no` (même nœud, une graphie de l'autre, ou le même pays —
   gentilés et noms anciens compris, `compose.meme_pays` : « American » et « United States »). Pourquoi un appel : la table des gentilés
   est un savoir, le modèle n'a pas à la porter.
5. `duration(#a, #b)` — la durée entre deux dates (pour « Who lived longer »), un nombre d'années rendu sous un repère de session `$k` :
   `$1 79 years`. Le repère s'emploie ensuite dans `compare($1, $2)`.

**Le rendu** : chaque valeur est `#id graphie (compte)` ; une date s'écrit en anglais (« 28 August 1921 », « 1932 » pour une année seule) ;
la graphie d'un nom est celle du corpus ingéré (`Graphies` : le titre de l'article, sinon la forme la plus fréquente du texte, sinon le
nom de la base) — la base garde les noms en minuscules. Rien : `none`. Une erreur : `error: unknown relation "x"`, `error:
unknown #123` (un id qui n'est apparu dans aucun résultat précédent de la conversation : le modèle ne peut citer que ce qu'il a lu),
`error: malformed query`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from ingestion.entites import cle_d_article, forme_du_titre  # noqa: E402
from mesures.banc_extracteur import RELATIONS_TAKALAYA, Banc  # noqa: E402

APPELS = ("resolve", "follow", "compare", "same", "duration")
RELATIONS = tuple(RELATIONS_TAKALAYA)
CANDIDATS_MAX = 4
VALEURS_MAX = 5
MOIS_ANGLAIS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
# les relations dont un rôle non strict (`parent{enfant: S, parent: X}`, sexe inconnu) ne remplace jamais le rôle strict : la mère n'est
# pas « un parent quelconque » ; pour les autres (publication par `moment`, compositeur par `write`), le rôle non strict sert quand le
# strict manque. (Mesuré le 27 octobre : les `parent` privés de l'autre parent écrit, en repli, donnent +29 justes et +22 faux sur le dev
# de référence — gardé hors de la politique.)
SANS_REPLI = frozenset({"father", "mother"})
REQUETE = re.compile(r"^\s*([a-z_]+)\s*\((.*)\)\s*$", re.S)
ARGUMENT = re.compile(r'\s*(?:"((?:[^"\\]|\\.)*)"|(#\d+)|(\$\d+))\s*(?:,|$)')


PARTICULES = frozenset("of and the de von van der den du des di da del la le".split())


def sans_particules(cle: str) -> str:
    """Une clé de mots sans ses particules : « princess victoria melita of saxe coburg » → « princess victoria melita saxe coburg » (les
    noms fusionnés par l'ingestion perdent parfois le « of »)."""
    return " ".join(m for m in cle.split() if m not in PARTICULES)


def cle_de_mots(texte: str) -> str:
    """La clé de comparaison d'un nom : ses mots en minuscules, sans ponctuation ni accents. « Missoula, Montana » → « missoula montana » ;
    « Gwenc'hlan Le Scouëzec » → « gwenc hlan le scouezec »."""
    t = unicodedata.normalize("NFKD", texte.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", t))


class Graphies:
    """La graphie d'affichage d'un nœud : la base écrit « xawery żuławski », la phrase doit écrire « Xawery Żuławski ».

    Ce qu'elle fait : à la construction, lit les titres du corpus ingéré (`<corpus>.titres.txt`) : clé de mots de la forme du titre →
    le titre sans sa parenthèse finale, et clé d'article (avec parenthèse) → le titre entier. Puis, sur demande (`indexer_texte`), lit le
    texte du corpus et garde pour chaque nom de la base la forme écrite la plus fréquente parmi les suites de mots qui commencent par une
    majuscule (« Missoula, Montana » pour `missoula montana`). Sans rien : le nom de la base tel quel (un nom jamais écrit avec une
    majuscule dans le corpus est un nom commun : « film director »).
    Exemple : `Graphies.depuis_corpus("data/corpus/2wiki-contextes")` puis `g.graphie("polish russian war")` → « Polish-Russian War ».
    """

    def __init__(self, formes: dict[str, str] | None = None) -> None:
        self.formes: dict[str, str] = formes or {}

    @classmethod
    def depuis_fichier(cls, chemin: Path) -> "Graphies":
        return cls(json.loads(Path(chemin).read_text(encoding="utf-8")))

    @classmethod
    def depuis_titres(cls, titres: list[str]) -> "Graphies":
        formes: dict[str, str] = {}
        for t in titres:
            t = t.strip()
            if not t:
                continue
            court = re.sub(r"\s*\([^)]*\)\s*$", "", t).strip() or t
            formes.setdefault(cle_de_mots(forme_du_titre(t)), court)
            cle = cle_d_article(t)
            if cle != forme_du_titre(t):
                formes.setdefault(cle_de_mots(cle), t)
        return cls(formes)

    def indexer_texte(self, lignes, noms_de_la_base: set[str], longueur_max: int = 8) -> int:
        """Ajoute la forme la plus fréquente du texte pour les noms de la base qui n'ont pas de titre. Rend le nombre de noms ajoutés.

        Exemple : la ligne « … born 22 December 1971 in Warsaw … son of actress Małgorzata Braunek … » donne `małgorzata braunek` →
        « Małgorzata Braunek » et `warsaw` → « Warsaw ».

        Déterministe : les noms sont parcourus triés. Avant (jusqu'au 28 octobre 2026), l'ordre était celui du `set` de chaînes, qui
        change d'un processus à l'autre (le hachage des chaînes est tiré au lancement de Python) ; quand deux noms de la base ont la même
        clé sans particules (`maria of molina` et `maria molina`), le premier rencontré était gardé, et la graphie de l'un des deux
        changeait d'une construction à l'autre (1 026 clés sur 267 150 pour 2wiki-contextes, rapport de la bascule V3 §3). Trié, le
        premier dans l'ordre des chaînes est gardé : `maria molina` avant `maria of molina`."""
        vus: dict[str, Counter] = {}
        sans: dict[str, str] = {}
        for n in sorted(noms_de_la_base):
            if n not in self.formes:
                sans.setdefault(sans_particules(n), n)
        motif = re.compile(r"[\w][\w'’.\-]*|[,&]")
        for ligne in lignes:
            jetons = [(m.group(), m.start(), m.end()) for m in motif.finditer(ligne)]
            for i, (mot, debut, _) in enumerate(jetons):
                if not mot[:1].isupper():
                    continue
                for j in range(i, min(len(jetons), i + longueur_max)):
                    dernier = jetons[j][0]
                    if dernier in (",", "&") or not (dernier[:1].isupper() or dernier[:1].isdigit()):
                        continue
                    forme = ligne[debut:jetons[j][2]].rstrip(".")
                    cle = cle_de_mots(forme)
                    if cle in noms_de_la_base and cle not in self.formes:
                        vus.setdefault(cle, Counter())[forme] += 1
                    else:
                        autre = sans.get(sans_particules(cle))
                        if autre is not None and autre not in self.formes:
                            vus.setdefault(autre, Counter())[forme] += 1
        for cle, c in vus.items():
            self.formes[cle] = c.most_common(1)[0][0]
        return len(vus)

    def sauver(self, chemin: Path) -> None:
        Path(chemin).write_text(json.dumps(self.formes, ensure_ascii=False), encoding="utf-8")

    def graphie(self, nom: str) -> str:
        return self.formes.get(cle_de_mots(nom)) or nom


def construire_graphies(base, corpus: Path, sortie: Path | None = None) -> Graphies:
    """Les graphies d'une base depuis son corpus (`<corpus>.titres.txt` et `<corpus>.txt`), écrites dans `sortie` (json). Exemple :
    `construire_graphies(base, Path("data/corpus/2wiki-tout"), Path("data/takalaya/2wiki-tout.graphies.json"))`."""
    titres = Path(f"{corpus}.titres.txt").read_text(encoding="utf-8").splitlines()
    g = Graphies.depuis_titres(titres)
    noms = set()
    for i in range(1, base.allocated()):
        if not base.is_compound(i):
            n = base.name(i)
            if n:
                noms.add(cle_de_mots(n))
    with open(f"{corpus}.txt", encoding="utf-8") as f:
        g.indexer_texte(f, noms)
    if sortie:
        g.sauver(sortie)
    return g


# ── la nature d'une valeur (monde B des égalités, décision de l'utilisateur du 28 octobre 2026 ; PLAN-AGENT §9.10) ──
# Une égalité : `follow #42510 director` rend « #42499 Julian Richards (1) ; #42514 Fangoria (1) », deux valeurs au même compte. Le monde B
# départage SEULEMENT par la nature des valeurs : la question attend une personne (un réalisateur), Julian Richards est une personne,
# Fangoria n'en est pas une connue → Julian Richards. « #614 China (1) ; #258787 Eastern Jin Dynasty (1) » pour une nationalité : deux pays
# → refus, comme avant.
NATURES = ("person", "country", "place", "organization", "award", "work")
TETES_DE_NATURE: dict[str, frozenset[str]] = {
    "country": frozenset({"country", "kingdom", "empire", "dynasty", "republic", "sultanate", "caliphate", "khanate", "principality",
                          "duchy", "confederation", "federation", "emirate", "shogunate", "nation", "monarchy", "realm", "commonwealth"}),
    "place": frozenset({"city", "town", "village", "hamlet", "municipality", "commune", "county", "province", "district", "region",
                        "prefecture", "borough", "parish", "suburb", "neighbourhood", "neighborhood", "settlement", "locality", "capital",
                        "island", "river", "lake", "mountain", "valley", "peninsula", "oblast", "raion", "canton", "department",
                        "territory", "cemetery", "port", "metropolis", "voivodeship", "governorate", "arrondissement", "townland",
                        "state"}),
    "organization": frozenset({"university", "college", "academy", "institute", "school", "conservatory", "seminary", "company",
                               "corporation", "studio", "studios", "records", "label", "club", "team", "party", "society", "association",
                               "foundation", "agency", "firm", "band", "group", "orchestra", "network", "publisher", "museum", "library",
                               "hospital", "polytechnic", "gymnasium", "lyceum", "conglomerate", "enterprise", "inc", "ltd", "airline",
                               "bank", "army", "navy", "ministry", "council", "church", "abbey", "monastery"}),
    "award": frozenset({"award", "awards", "prize", "medal", "trophy", "cross", "order", "honour", "honor", "decoration", "fellowship",
                        "laureate", "oscar", "grammy", "emmy"}),
    "work": frozenset({"film", "movie", "song", "single", "album", "novel", "book", "magazine", "series", "show", "play", "opera",
                       "poem", "painting", "game", "newspaper", "journal", "comic", "episode", "soundtrack", "ep", "documentary",
                       "sitcom", "musical", "symphony", "anthology", "manga", "telenovela"}),
}
TETES_DE_PERSONNE = frozenset({"king", "queen", "prince", "princess", "duke", "duchess", "earl", "count", "countess", "baron", "baroness",
                               "lord", "lady", "emperor", "empress", "sultan", "pope", "saint", "bishop", "archbishop", "marquess",
                               "marquis", "viscount", "margrave", "landgrave", "elector", "infante", "infanta", "tsar", "shah", "khan",
                               "pharaoh", "son", "daughter", "wife", "husband", "man", "woman", "person", "consort", "heir", "regent",
                               "caliph", "chieftain", "chief", "nobleman", "noblewoman", "knight", "sir", "dame", "mother", "father",
                               "brother", "sister", "boy", "girl", "child", "jr", "sr"})
# les rôles de profil que seule une personne porte (sa naissance, sa mort, sa parenté, son mariage)
ROLES_DE_PERSONNE = ("naissance", "mort", "lieu_naissance", "lieu_mort", "pere", "mere", "enfant", "epoux")
# la nature que chaque relation attend de ses valeurs ; une relation absente (cause of death, occupation) ne départage pas
NATURES_ATTENDUES: dict[str, frozenset[str]] = {
    **{r: frozenset({"person"}) for r in ("director", "father", "mother", "spouse", "child", "sibling", "composer", "producer",
                                          "editor", "creator")},
    "performer": frozenset({"person", "organization"}),          # un chanteur ou un groupe
    "founded by": frozenset({"person", "organization"}),
    "publisher": frozenset({"organization", "person"}),
    **{r: frozenset({"country"}) for r in ("country of citizenship", "country of origin", "country")},
    **{r: frozenset({"place", "country"}) for r in ("place of birth", "place of death", "place of burial")},
    **{r: frozenset({"organization"}) for r in ("educated at", "employer")},
    "award received": frozenset({"award"}),
}


def tete_du_nom(nom: str) -> str:
    """Le mot qui dit ce qu'est une chose nommée : le dernier mot, ou le dernier mot avant « of » / « in » (« university of bergen » →
    « university » ; « order of the british empire » → « order » ; « mervyn tuchet 2nd earl of castlehaven » → « earl » ; « eastern jin
    dynasty » → « dynasty » ; « academy of performing arts in bratislava » → « academy » ; « grammy award for best new artist » →
    « award »)."""
    mots = cle_de_mots(nom).split()
    for k, m in enumerate(mots):
        if m in ("of", "in", "for", "de", "von") and k > 0:
            return mots[k - 1]
    return mots[-1] if mots else ""


def nature_d_une_tete(tete: str, metiers: bool = True) -> str | None:
    """La nature que dit un mot de tête : « dynasty » → country, « magazine » → work, « earl » → person ; avec `metiers` (la tête d'un
    lien `identite`, « american film director »), aussi un nom de métier ou de fonction (`lieux.designe_une_fonction` : « director »,
    « singer », « politician ») ; sans (la tête d'un nom propre), non : « Mannerist », « Palestinian », « Officer of the » ne sont pas des
    personnes."""
    for nature, tetes in TETES_DE_NATURE.items():
        if tete in tetes:
            return nature
    if tete in TETES_DE_PERSONNE:
        return "person"
    if not metiers:
        return None
    from ingestion.regles.lieux import designe_une_fonction
    return "person" if designe_une_fonction(tete) else None


@dataclass
class Valeur:
    """Une valeur rendue dans un résultat : son repère (`#81234` ou `$1`), le nœud (ou None pour une durée), son texte affiché, sa forme
    ISO pour une date (« 1921-08-28 », « 1932 »), le nombre d'années pour une durée, son compte."""
    repere: str
    noeud: int | None
    texte: str
    iso: str | None = None
    annees: float | None = None
    compte: int | None = None
    nature: str | None = None
    chemin: str | None = None           # le chemin de calque affiché (plan 2) : « 2wiki », « poc › ingestion › dates.py »

    def rendu(self, avec_compte: bool = True) -> str:
        """« #57 Xawery Żuławski (3) », avec la nature quand l'exécuteur la donne : « #57 Xawery Żuławski (3) person » ; avec le chemin
        de calque quand l'exécuteur l'affiche (plan 2) : « #57 [2wiki] Xawery Żuławski (3) person »."""
        chemin = f" [{self.chemin}]" if self.chemin else ""
        return f"{self.repere}{chemin}" + (f" {self.texte}" if self.texte else "") + (f" ({self.compte})" if avec_compte and self.compte is not None else "") + \
            (f" {self.nature}" if avec_compte and self.nature else "")


@dataclass
class Resultat:
    """Le résultat d'une requête : le texte inséré entre `<r>` et `</r>`, et ce qu'il contient pour qui construit des trajectoires."""
    texte: str
    appel: str = ""
    arguments: list = field(default_factory=list)
    valeurs: list[Valeur] = field(default_factory=list)
    erreur: str = ""
    decision: str = ""          # compare : « < », « > », « = » ; same : « yes », « no »


@dataclass
class Session:
    """Ce que la conversation a lu : les repères vus (le modèle ne peut citer qu'eux) et les durées calculées (`$k`) ; et, au plan 2, la
    conversation rangée dans takalaya (`intellect.conversation.Conversation`) : chaque résultat y est écrit comme fait, `recall` et
    `note` y lisent et y écrivent."""
    reperes: dict[str, Valeur] = field(default_factory=dict)
    durees: int = 0
    conversation: object | None = None

    def nouveau_tour(self) -> None:
        """Le tour suivant d'une conversation (plan 2) : la fenêtre ne garde pas le tour précédent, donc les repères lus (que le modèle ne
        voit plus) sont oubliés ; ce que le tour a établi reste dans le calque de la conversation, et `recall` le rend citable."""
        self.reperes = {}
        if self.conversation is not None:
            self.conversation.nouveau_tour()


class Executeur:
    """Exécute une requête en texte sur une base takalaya (voir le docstring du module).

    Exemple : `ex = Executeur(base, graphies)` ; `s = Session()` ; `ex.executer('resolve("Blind Shaft")', s).texte` → « #767 Blind Shaft » ;
    `ex.executer('follow(#767, "director")', s).texte` → « #3120 Li Yang (1) »."""

    def __init__(self, base, graphies: Graphies | None = None, banc: Banc | None = None, titres: list[str] | None = None,
                 natures: bool = False, chemins: bool = False, generiques: bool = False, nom_de_base: str = "2wiki") -> None:
        self.base = base
        self.natures = natures              # vrai : chaque valeur de `follow` porte sa nature (monde B des égalités, `nature`)
        # plan 2 (PLAN-REFLEXION §12) : `chemins` — chaque nœud rendu porte son chemin de calque (« #317 [2wiki] Polish-Russian War ») ;
        # `generiques` — les requêtes génériques (`exits`, `members`, `parts`…, `follow` d'une sortie quelconque) et celles de la
        # conversation (`recall`, `note`, `facts`) ; faux tous les deux : les sorties d'avant, caractère pour caractère (le pilote les lit)
        self.chemins, self.generiques, self.nom_de_base = chemins, generiques, nom_de_base
        self._lecteur = None
        self.cache_nature: dict[int, str | None] = {}
        self.roles_de_personne = [r for r in (base.vocabulary_id(n) for n in ROLES_DE_PERSONNE) if r is not None]
        self.roles_dates_de_personne = [r for r in (base.vocabulary_id(n) for n in ("naissance", "mort")) if r is not None]
        self.role_identite = base.vocabulary_id("identite")
        self.banc = banc or Banc(base)
        self.graphies = graphies or Graphies()
        self.id_date = base.id("date")
        self.role_valeur = base.vocabulary_id("valeur")
        self.role_precise, self.role_generalise = base.vocabulary_id("precise"), base.vocabulary_id("generalise")
        # forme du titre → clés d'articles homonymes (« fame » → [« fame (1936 film) », « fame (2009 film) »])
        self.homonymes: dict[str, list[str]] = {}
        for t in titres or []:
            cle = cle_d_article(t)
            forme = forme_du_titre(t)
            if cle != forme:
                self.homonymes.setdefault(forme, []).append(cle)
        self.cache_follow: dict[tuple[int, str], list[tuple[int, int]]] = {}

    # ── le rendu ──
    def date_iso(self, noeud: int) -> str | None:
        """« 1921-08-28 », « 1932-05 » ou « 1932 » pour une quantité `date{valeur: AAAAMMJJ}` ; rien pour un autre nœud."""
        if self.id_date is None or not self.base.is_compound(noeud) or self.base.head(noeud) != self.id_date:
            return None
        n = self.base.part(noeud, self.role_valeur)
        v = None if n is None else self.base.numeric(n)
        if v is None:
            return None
        entier = int(v)
        signe = "-" if entier < 0 else ""
        entier = abs(entier)
        annee, mois, jour = entier // 10000, entier // 100 % 100, entier % 100
        return f"{signe}{annee:04d}" + (f"-{mois:02d}" if mois else "") + (f"-{jour:02d}" if mois and jour else "")

    @staticmethod
    def date_en_anglais(iso: str) -> str:
        avant_jc = iso.startswith("-")
        morceaux = iso.lstrip("-").split("-")
        annee = str(int(morceaux[0])) + (" BC" if avant_jc else "")
        if len(morceaux) == 3:
            return f"{int(morceaux[2])} {MOIS_ANGLAIS[int(morceaux[1]) - 1]} {annee}"
        if len(morceaux) == 2:
            return f"{MOIS_ANGLAIS[int(morceaux[1]) - 1]} {annee}"
        return annee

    def texte_de(self, noeud: int) -> tuple[str, str | None]:
        """Le texte affiché d'un nœud et sa date ISO s'il en est une."""
        iso = self.date_iso(noeud)
        if iso is not None:
            return self.date_en_anglais(iso), iso
        nom = self.base.name(noeud)
        if nom is None:
            return self.base.render(noeud), None
        return self.graphies.graphie(nom), None

    def valeur(self, noeud: int, compte: int | None = None, avec_nature: bool = False) -> Valeur:
        texte, iso = self.texte_de(noeud)
        return Valeur(f"#{noeud}", noeud, texte, iso, None, compte, self.nature(noeud) if avec_nature and iso is None else None,
                      self.lecteur.chemin(noeud) if self.chemins else None)

    @property
    def lecteur(self) -> "Lecteur":
        """Les lectures génériques sur la même base (plan 2), les noms affichés par les graphies de cet exécuteur."""
        if self._lecteur is None:
            self._lecteur = Lecteur(self.base, self.nom_de_base, nommer=lambda n: self.texte_de(n)[0], executeur_prose=self)
        return self._lecteur

    def nature(self, noeud: int) -> str | None:
        """Ce qu'est une valeur, lu dans la base : « person », « country », « place », « organization », « award », « work », ou rien.

        Ce qu'elle fait, dans l'ordre (le premier signal qui répond gagne) :
        1. une date → rien (le texte le dit déjà ; une égalité entre deux dates n'est pas départagée) ;
        2. un pays connu de la table des pays (`compose.pays_canonique` : « china », « pakistan », « united states ») → country ;
        3. la tête de son nom (`tete_du_nom`, `nature_d_une_tete` sans les métiers) : « eastern jin dynasty » → country, « university of
           bergen » → organization, « river indus » → place, « mervyn tuchet 2nd earl of castlehaven » → person ;
        4. les têtes de ses liens `identite` (« X is a Y » lu par l'ingestion), la nature la plus comptée si elle est seule en tête :
           « bob seger →identite→ musician, singer » → person ; « bengal →identite→ region » → place ;
        5. un rôle de profil que seule une personne porte (`ROLES_DE_PERSONNE` : une naissance, une mort, un lieu de naissance, une
           parenté, un mariage) → person, à condition d'au plus 2 dates de naissance et 2 dates de mort distinctes : l'ingestion écrit
           parfois la naissance d'une personne sur le lieu de la phrase (« montevideo » porte 6 dates de naissance, celles des gens nés là ;
           lu sur 30 départages faux du train, 28 octobre 2026), et ce signal vient donc en dernier.
        Rien sinon : « fangoria » (seul `identite → version`), « the horizontal bop », « bob wills » n'ont pas de nature lisible."""
        if noeud in self.cache_nature:
            return self.cache_nature[noeud]
        nature = self._nature(noeud)
        self.cache_nature[noeud] = nature
        return nature

    def _nature(self, noeud: int) -> str | None:
        from intellect.compose import pays_canonique
        b = self.base
        if b.is_compound(noeud) or self.date_iso(noeud) is not None:
            return None
        nom = b.name(noeud) or ""
        if pays_canonique(nom) is not None or pays_canonique(cle_de_mots(nom)) is not None:   # « american- » : le tiret de la base
            return "country"
        nature = nature_d_une_tete(tete_du_nom(nom), metiers=False)
        if nature is not None:
            return nature
        if self.role_identite is not None:
            votes: Counter = Counter()
            for cible, n in b.links(noeud, self.role_identite):
                if n > 0 and not b.is_compound(cible):
                    v = nature_d_une_tete(tete_du_nom(b.name(cible) or ""))
                    if v is not None:
                        votes[v] += n
            if votes:
                (premier, n1), *reste = votes.most_common(2)
                if not reste or reste[0][1] < n1:
                    return premier
        dates = {r: {c for c, n in b.links(noeud, r) if n > 0} for r in self.roles_dates_de_personne}
        if all(len(v) <= 2 for v in dates.values()):
            for r in self.roles_de_personne:
                if any(n > 0 for _, n in b.links(noeud, r)):
                    return "person"
        return None

    # ── les appels ──
    def resoudre(self, texte: str) -> list[int]:
        ids, _ = self.banc.resolveur.resoudre(texte)
        sortie = list(dict.fromkeys(ids))
        if "(" not in texte:
            for cle in self.homonymes.get(forme_du_titre(texte), []):
                i = self.base.id(cle)
                if i is not None and i not in sortie:
                    sortie.append(i)
        return sortie[:CANDIDATS_MAX]

    def suivre(self, noeud: int, relation: str) -> list[tuple[int, int]]:
        """Les valeurs de la relation pour le nœud et ses graphies : [(id de la valeur, compte)], du plus compté au moins compté."""
        cle = (noeud, relation)
        if cle in self.cache_follow:
            return self.cache_follow[cle]
        nom = self.base.name(noeud) if not self.base.is_compound(noeud) else None
        sujets = self.banc.etendre([noeud], nom)
        faits = self.banc.faits_du_role(sujets, relation)
        if not faits and nom is not None:
            # le nœud n'a rien : ses noms plus longs ou plus courts reliés par `precise` / `generalise` (PLAN-INTELLECT §8.8 étape 2 ;
            # « princess victoria melita saxe coburg » → l'article « victoria melita of saxe coburg and gotha »), un pas, comme un alias
            voisins = set()
            for role in (self.role_precise, self.role_generalise):
                if role is not None:
                    voisins |= {c for c, n in self.base.links(noeud, role) if n > 0}
            if voisins:
                sujets = self.banc.etendre(sorted(voisins))
                faits = self.banc.faits_du_role(sujets, relation)
        stricts: Counter = Counter()
        autres: Counter = Counter()
        for cible, _, _, strict, compte in faits:
            if cible in sujets:
                continue
            (stricts if strict else autres)[cible] += max(1, compte)
        comptes = stricts if stricts or relation in SANS_REPLI else autres
        sortie = self.regrouper(sorted(comptes.items(), key=lambda x: (-x[1], x[0])))
        self.cache_follow[cle] = sortie
        return sortie

    def meme_valeur(self, a: int, b: int) -> bool:
        """Deux valeurs d'une même relation sont-elles deux graphies d'une même chose ? Deux dates de la même année dont l'une est moins
        précise (« 1971 » et « 22 December 1971 ») ; deux noms dont l'un est une graphie de l'autre (alias, englobant `dans`) ou dont les
        mots porteurs de l'un sont tous dans l'autre (`marcheur.ressemblance_de_noms` : « Xi'an » et « Xi'an, Shaanxi », « Stefan
        Nemanja » et « stefan nemanja r. ») ; deux rangs différents ne se confondent pas (« 1st Earl » / « 2nd Earl »)."""
        from intellect.marcheur import ressemblance_de_noms
        ia, ib = self.date_iso(a), self.date_iso(b)
        if ia is not None or ib is not None:
            if ia is None or ib is None:
                return False
            court, long = sorted((ia, ib), key=len)
            return court != long and long.startswith(court)
        if self.base.is_compound(a) or self.base.is_compound(b):
            return False
        if b in self.banc.etendre([a]) or a in self.banc.etendre([b]):
            return True
        return ressemblance_de_noms(self.base.name(a) or "", self.base.name(b) or "") >= 1

    def regrouper(self, valeurs: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Les graphies d'une même valeur en une seule, comptes additionnés (`meme_valeur`) : sans cela, « Xi'an, Shaanxi (1) ; Xi'an (1) »
        se lirait comme deux lieux de naissance à égalité (un refus à tort, §8.5.7 cas 3). Le représentant : la plus comptée, à égalité la
        plus précise (la date complète, le nom le plus long). Exemple : [(xi'an shaanxi, 1), (xi'an, 1)] → [(xi'an shaanxi, 2)] ;
        [(arcadi gaydamak, 2), (beitar jerusalem, 2)] → inchangé (deux choses)."""
        groupes: list[list[tuple[int, int]]] = []
        for v, n in valeurs:
            for g in groupes:
                if any(self.meme_valeur(v, w) for w, _ in g):
                    g.append((v, n))
                    break
            else:
                groupes.append([(v, n)])

        def precision(v: int) -> int:
            iso = self.date_iso(v)
            return len(iso) if iso is not None else len(self.base.name(v) or "")
        sortie = []
        for g in groupes:
            representant = max(g, key=lambda x: (x[1], precision(x[0])))[0]
            sortie.append((representant, sum(n for _, n in g)))
        return sorted(sortie, key=lambda x: (-x[1], x[0]))

    def oublier(self) -> None:
        """Vide les caches (après une modification de la base : le test d'éditabilité)."""
        self.cache_follow.clear()
        self.banc.cache_gratuits.clear()
        self.banc.chemins.cache_gratuits.clear()
        self.banc.chemins.cache.clear()

    @staticmethod
    def annees(iso: str) -> float:
        """Une date ISO en années décimales ; un mois ou un jour manquant compte pour le milieu (« 1932 » → 1932,5)."""
        signe = -1 if iso.startswith("-") else 1
        m = [int(x) for x in iso.lstrip("-").split("-")]
        a = signe * m[0]
        if len(m) == 1:
            return a + 0.5
        if len(m) == 2:
            return a + (m[1] - 0.5) / 12
        return a + (m[1] - 1) / 12 + (m[2] - 0.5) / 365.25

    @staticmethod
    def ordre_des_dates(a: str, b: str) -> str:
        """« < », « > » ou « = » (même date, ou même année et l'une sans mois, même mois et l'une sans jour)."""
        ta = [int(x) * (-1 if a.startswith("-") and k == 0 else 1) for k, x in enumerate(a.lstrip("-").split("-"))]
        tb = [int(x) * (-1 if b.startswith("-") and k == 0 else 1) for k, x in enumerate(b.lstrip("-").split("-"))]
        for k in range(min(len(ta), len(tb))):
            if ta[k] != tb[k]:
                return "<" if ta[k] < tb[k] else ">"
        return "="

    def executer(self, requete: str, session: Session) -> Resultat:
        """Exécute une requête et met à jour la session ; ne lève jamais d'exception (une erreur est un résultat)."""
        try:
            return self._executer(requete, session)
        except Exception as erreur:          # un nœud qui ne se rend pas, une date illisible : le modèle lit l'erreur
            return Resultat(f"error: {type(erreur).__name__}", erreur="exception")

    def lire_requete(self, requete: str, session: Session) -> tuple[str, list, str]:
        """(appel, arguments [(« texte », str) ou (« repere », Valeur)], erreur) d'une requête, sous l'une des deux formes admises :
        la forme écrite par le modèle, séparée par des blancs (`resolve Polish-Russian War (Film)`, `follow #317 director`,
        `compare #12 #34`), et la forme d'appel (`resolve("Polish-Russian War (Film)")`, `follow(#317, "director")`)."""
        texte = requete.strip()
        m = REQUETE.match(texte)
        if m and m.group(1) not in APPELS:
            return m.group(1), [], "appel inconnu"
        if m:
            appel, reste = m.group(1), m.group(2)
            morceaux = []
            position = 0
            while position < len(reste):
                a = ARGUMENT.match(reste, position)
                if not a or a.end() == position:
                    return appel, [], "malformed"
                morceaux.append(("texte", re.sub(r"\\(.)", r"\1", a.group(1))) if a.group(1) is not None else ("repere", a.group(2) or a.group(3)))
                position = a.end()
        else:
            mots = texte.split(None, 1)
            if not mots:
                return "", [], "malformed"
            appel, reste = mots[0], (mots[1] if len(mots) > 1 else "").strip()
            if appel not in APPELS:
                return appel, [], "appel inconnu" if re.fullmatch(r"[a-z_]+", appel) else "malformed"
            if appel == "resolve":
                morceaux = [("texte", reste)] if reste else []
            elif appel == "follow":
                f = re.fullmatch(r"([#$]\d+)\s+(.+)", reste)
                morceaux = [("repere", f.group(1)), ("texte", f.group(2).strip())] if f else []
            else:
                f = re.fullmatch(r"([#$]\d+)\s+([#$]\d+)", reste)
                morceaux = [("repere", f.group(1)), ("repere", f.group(2))] if f else []
            if not morceaux:
                return appel, [], "malformed"
        arguments = []
        for genre, valeur in morceaux:
            if genre == "repere":
                if valeur not in session.reperes:
                    return appel, [valeur], "repère inconnu"
                arguments.append(("repere", session.reperes[valeur]))
            else:
                arguments.append(("texte", valeur))
        return appel, arguments, ""

    def _executer(self, requete: str, session: Session) -> Resultat:
        if self.generiques and self.lecteur.est_generique(requete, prose=True):
            return self.lecteur._executer(requete, session)
        r = self._executer_prose(requete, session)
        if session.conversation is not None and not r.erreur and r.appel in ("follow", "compare", "same", "duration"):
            ecrire_resultat(session.conversation, r, requete, self.nom_de_base)
        return r

    def _executer_prose(self, requete: str, session: Session) -> Resultat:
        appel, arguments, erreur = self.lire_requete(requete, session)
        if erreur == "appel inconnu":
            return Resultat(f'error: unknown call "{appel}"', appel=appel, erreur=erreur)
        if erreur == "repère inconnu":
            return Resultat(f"error: unknown {arguments[0]}", appel=appel, erreur=erreur)
        if erreur:
            return Resultat("error: malformed query", appel=appel, erreur="malformed")
        genres = [g for g, _ in arguments]
        if appel == "resolve":
            if genres != ["texte"]:
                return Resultat("error: malformed query", appel=appel, erreur="malformed")
            texte = arguments[0][1]
            valeurs = [self.valeur(i) for i in self.resoudre(texte)]
            for v in valeurs:
                session.reperes[v.repere] = v
            return Resultat(" ; ".join(v.rendu(False) for v in valeurs) or "none", appel, [texte], valeurs)
        if appel == "follow":
            if genres != ["repere", "texte"] or arguments[0][1].noeud is None:
                return Resultat("error: malformed query", appel=appel, erreur="malformed")
            sujet, relation = arguments[0][1], arguments[1][1]
            if relation not in RELATIONS_TAKALAYA:
                return Resultat(f'error: unknown relation "{relation}"', appel=appel, erreur="relation inconnue")
            valeurs = [self.valeur(i, n, self.natures) for i, n in self.suivre(sujet.noeud, relation)[:VALEURS_MAX]]
            for v in valeurs:
                session.reperes[v.repere] = v
            return Resultat(" ; ".join(v.rendu() for v in valeurs) or "none", appel, [sujet, relation], valeurs)
        if genres != ["repere", "repere"]:
            return Resultat("error: malformed query", appel=appel, erreur="malformed")
        a, b = arguments[0][1], arguments[1][1]
        if appel == "compare":
            if a.annees is not None and b.annees is not None:
                d = "<" if a.annees < b.annees else ">" if a.annees > b.annees else "="
            elif a.iso is not None and b.iso is not None:
                d = self.ordre_des_dates(a.iso, b.iso)
            else:
                return Resultat("error: not comparable", appel=appel, arguments=[a, b], erreur="non comparable")
            return Resultat(f"{a.repere} {a.texte} {d} {b.repere} {b.texte}", appel, [a, b], [a, b], decision=d)
        if appel == "same":
            d = "yes" if self.meme_chose(a, b) else "no"
            return Resultat(d, appel, [a, b], [a, b], decision=d)
        # duration
        if a.iso is None or b.iso is None:
            return Resultat("error: not dates", appel=appel, arguments=[a, b], erreur="non comparable")
        session.durees += 1
        annees = self.annees(b.iso) - self.annees(a.iso)
        v = Valeur(f"${session.durees}", None, f"{int(annees)} years", None, annees)
        session.reperes[v.repere] = v
        return Resultat(v.rendu(False), appel, [a, b], [v])

    def meme_chose(self, a: Valeur, b: Valeur) -> bool:
        """Même nœud, une graphie de l'autre (alias), ou le même pays (`compose.meme_pays`)."""
        from intellect.compose import meme_pays
        if a.noeud is not None and a.noeud == b.noeud:
            return True
        if a.iso is not None or b.iso is not None:
            return a.iso == b.iso
        if a.noeud is not None and b.noeud is not None:
            if b.noeud in self.banc.etendre([a.noeud]) or a.noeud in self.banc.etendre([b.noeud]):
                return True
        if cle_de_mots(a.texte) == cle_de_mots(b.texte):
            return True
        return bool(meme_pays(a.texte, b.texte))


# ═══════════════════════ plan 2 : les requêtes génériques et la conversation (PLAN-REFLEXION §12) ═══════════════════════
# Les requêtes de 2Wiki (`follow #317 director`) passent par une table figée de relations (`RELATIONS_TAKALAYA`). Celles-ci lisent
# takalaya tel qu'il est, pour tout schéma : la prose de 2Wiki, le code de `poc/` (`schéma:python`), les résultats de tests
# (`schéma:exécution`), la conversation (`schéma:conversation`). La table de 2Wiki reste un raccourci, pas une limite.
#
#   exits #n                  les sorties réelles du nœud : ses rôles de lien (comptés, rangs regroupés : `corps 53`) et les composés où il
#                             tient un rôle (`direct/patient/agent 1 (3)` : patient d'un `direct` qui a un agent, compte 3)
#   follow #n <sortie>        une sortie quelconque : un rôle de lien (`follow #99932 paramètre`) ou `tête/rôle/autre`
#                             (`follow #317 direct/patient/agent`) ; `[in #c]` garde les valeurs rangées sous le calque c
#   members #c [type]         les nœuds rangés dans le calque c (d'un type)          parts #n     les parties d'un composé
#   path #n                   les calques qui contiennent n, du plus haut au plus proche
#   type_of #n                le type du nœud (de calque, ou la tête d'un composé)    rules_of #t  les règles-nœuds d'un type (D79–D86)
#   callers #f [in #c]        les fonctions qui appellent f (liens `appelle`, rangés par l'appelant englobant), 4 au plus
#   readers #s [in #c]        les fonctions qui lisent le nom s (liens `référence` en lecture, imports suivis), 4 au plus
#                             (`in` prend un repère lu, `in #3255`, ou un chemin de calque, `in poc/tests`, `in résultats pytest`)
#   resolve <nom> in #c       le nœud que le nom désigne depuis le calque c (la portée, `resolve_name`)
#   resolve <a/b/c.py>        un calque par son chemin de noms depuis une racine de la base (une base de code)
#   facts #n in #c            les faits du calque c où n tient une partie, rendus par la règle de rendu de leur type (takalaya D87)
#   recall <mots>             les faits de la conversation dont la clé contient ces mots, du plus récent au plus ancien (conversation.py)
#   note <clé> = <valeur>     ce que l'utilisateur affirme, écrit comme fait du tour en cours
#   facts                     les derniers faits de la conversation
#
# Le rendu d'un nœud : `#99932 [poc › ingestion › dates.py › est_date] fonction` (un calque : son chemin le comprend), `#98901
# [poc › ingestion › dates.py] variable FORME_DATE` (un nœud rangé dans un calque : chemin, type, nom), `#317 [2wiki] Polish-Russian War`
# (la prose de 2Wiki n'a pas de calque : le chemin est le nom de la base).

APPELS_GENERIQUES = ("exits", "members", "parts", "path", "type_of", "callers", "readers", "rules_of", "facts", "recall", "note")
SORTIES_MAX = 12
NOEUDS_MAX = 8
LISTE_MAX = 4                   # les fonctions montrées par `callers` / `readers` (« (+k) » pour le reste) : un appelant rendu coûte ~40 jetons
PARTIES_MAX = 12
TYPES_ANONYMES = frozenset({"lambda", "compréhension"})      # des calques sans nom propre : un appel dedans compte pour la fonction autour
ROLES_SANS_SORTIE = frozenset({"dans", "octet"})              # l'ancrage d'un membre et sa place dans le texte ne sont pas des sorties
DANS_LE_CALQUE = re.compile(r"^(.*?)\s+in\s+([#$]\d+)\s*$", re.S)
DANS_LE_CHEMIN = re.compile(r"^([#$]\d+(?:\s+\S+)?)\s+in\s+([^#$\s][^#$]*?)\s*$", re.S)   # `callers #f in poc/tests` : la portée par son chemin


def role_de_base(nom: str) -> str:
    """Le rôle sans son rang : « corps#3 » → « corps » ; « agent » → « agent »."""
    return nom.split("#", 1)[0]


def rang_du_role(nom: str) -> int:
    """Le rang d'un rôle rangé : « corps#3 » → 3 ; « agent » → 0."""
    _, _, rang = nom.partition("#")
    return int(rang) if rang.isdigit() else 0


class Lecteur:
    """Les lectures génériques d'une base takalaya (archive ou base chargée), pour tout schéma, et les requêtes de la conversation (voir le
    tableau au-dessus).

    Exemple (base du code de `poc/`) : `lec = Lecteur(base, "poc", racines_muettes={"cortex-poc"})` ; `s = Session()` ;
    `lec.executer("resolve poc/ingestion/dates.py", s).texte` → « #98871 [poc › ingestion › dates.py] fichier » ;
    `lec.executer("resolve FORME_DATE in #98871", s).texte` → « #98901 [poc › ingestion › dates.py] variable FORME_DATE » ;
    `lec.executer("readers #98901", s).texte` → « #99932 [poc › ingestion › dates.py › est_date] fonction ».
    """

    def __init__(self, base, nom_de_base: str, nommer=None, racines_muettes=(), executeur_prose: "Executeur | None" = None) -> None:
        self.b = base
        self.nom_de_base = nom_de_base
        self.nommer = nommer or (lambda n: base.name(n) or "")
        self.racines_muettes = set(racines_muettes)
        self.prose = executeur_prose
        self._roles: dict[str, int] | None = None
        self._racines: list[int] | None = None
        self.cache_chemin: dict[int, str] = {}
        self.cache_conteneur: dict[int, bool] = {}
        self.cache_type: dict[int, str | None] = {}

    # ── les noms ──
    @property
    def roles(self) -> dict[str, int]:
        """Nom → id de chaque rôle de la base (`roles()` ; les rôles d'un schéma n'ont pas d'id dans le vocabulaire)."""
        if self._roles is None:
            self._roles = {}
            for r in self.b.roles():
                nom = self.b.name(r)
                if nom and nom not in self._roles:
                    self._roles[nom] = r
        return self._roles

    def nom_du_role(self, r: int) -> str:
        return self.b.name(r) or f"#{r}"

    def type_de(self, n: int) -> str | None:
        """Le nom du type d'un nœud : son type de calque, sinon la tête d'un composé ; rien pour un mot de la prose."""
        if n not in self.cache_type:
            t = self.b.calque_type(n)
            if t is None and self.b.is_compound(n):
                t = self.b.head(n)
            self.cache_type[n] = self.b.name(t) if t is not None else None
        return self.cache_type[n]

    def est_conteneur(self, n: int) -> bool:
        """Un calque qui a des membres (un fichier, une fonction, une conversation) : son chemin le comprend."""
        if n not in self.cache_conteneur:
            self.cache_conteneur[n] = bool(self.b.calque_members(n, None))
        return self.cache_conteneur[n]

    def chemin(self, n: int) -> str:
        """Le chemin de calque affiché : les calques qui contiennent n, du plus haut au plus proche, séparés par « › », sans les racines
        muettes (le projet `cortex-poc`) ; n lui-même s'il est un calque à membres. Rien au-dessus (la prose de 2Wiki) : le nom de la base.
        Exemple : est_date → « poc › ingestion › dates.py › est_date » ; FORME_DATE → « poc › ingestion › dates.py » ; Polish-Russian War →
        « 2wiki »."""
        if n not in self.cache_chemin:
            noms = []
            for k, c in enumerate(self.b.calque_path(n)):
                if k == 0 and not self.est_conteneur(c):
                    continue
                nom = self.b.name(c)
                if nom is None or (nom in self.racines_muettes and self.b.calque_parent(c) is None):
                    continue
                noms.append(nom)
            self.cache_chemin[n] = " › ".join(reversed(noms)) or self.nom_de_base
        return self.cache_chemin[n]

    def nom_affiche(self, n: int) -> str:
        """Le nom d'un nœud tel qu'affiché (les graphies de 2Wiki, le nom d'un symbole) ; vide s'il n'en a pas (un appel)."""
        return self.nommer(n) if self.b.name(n) is not None or self.prose is not None else ""

    def valeur(self, n: int, compte: int | None = None) -> Valeur:
        """Le nœud rendu : `#99932 [poc › ingestion › dates.py › est_date] fonction`, `#98901 [poc › ingestion › dates.py] variable
        FORME_DATE`, `#317 [2wiki] Polish-Russian War`."""
        if self.prose is not None:
            v = self.prose.valeur(n, compte)
            v.chemin = self.chemin(n)
            return v
        type_ = self.type_de(n)
        nom = "" if self.est_conteneur(n) else (self.b.name(n) or "")
        texte = " ".join(x for x in (type_, nom) if x) or (self.b.render(n) if self.b.is_compound(n) else "")
        return Valeur(f"#{n}", n, texte, None, None, compte, None, self.chemin(n))

    def rendre(self, valeurs: list[Valeur], session: Session, total: int | None = None, avec_compte: bool = False) -> str:
        """Les valeurs rendues, séparées par « ; », chacune devenue citable ; « (+k) » quand il y en a plus que montré."""
        for v in valeurs:
            session.reperes[v.repere] = v
        texte = " ; ".join(v.rendu(avec_compte) for v in valeurs) or "none"
        if total is not None and total > len(valeurs):
            texte += f" ; (+{total - len(valeurs)})"
        return texte

    # ── les lectures ──
    def sorties(self, n: int) -> list[tuple[str, int, int]]:
        """Les sorties réelles d'un nœud : [(nom de la sortie, nombre de cibles, compte)], la plus comptée d'abord. Une sortie est un
        rôle de lien (les rangs regroupés : `corps#1…#53` → `corps`) ou `tête/rôle/autre` pour les composés où n tient `rôle` à côté
        d'une partie `autre`. Le même calcul que `exits` de takalaya (D116, ede3324 ; le module du `.venv` est à 6d9d00b, qui ne l'a pas)."""
        b = self.b
        liens: dict[str, list[int]] = {}
        for r, cible, compte in b.links_typed(n):
            if compte <= 0:
                continue
            nom = role_de_base(self.nom_du_role(r))
            if nom in ROLES_SANS_SORTIE:
                continue
            x = liens.setdefault(nom, [0, 0])
            x[0] += 1
            x[1] += compte
        composes: dict[str, list[int]] = {}
        for c in b.occurrences_all(n):
            if not b.is_compound(c):
                continue
            parties = b.parts(c)
            mes_roles = [r for r, x in parties if x == n]
            if not mes_roles:
                continue
            tete = b.name(b.head(c)) or "?"
            compte = max(1, b.compound_count(c) or 1)
            for r in mes_roles:
                nom_r = role_de_base(self.nom_du_role(r))
                if nom_r in ROLES_SANS_SORTIE:
                    continue
                for autre, x in parties:
                    nom_a = role_de_base(self.nom_du_role(autre))
                    if x == n or nom_a in ROLES_SANS_SORTIE:
                        continue
                    y = composes.setdefault(f"{tete}/{nom_r}/{nom_a}", [0, 0])
                    y[0] += 1
                    y[1] += compte
        tout = [(k, v[0], v[1]) for k, v in {**liens, **composes}.items()]
        return sorted(tout, key=lambda x: (-x[2], -x[1], x[0]))

    def suivre_generique(self, n: int, sortie: str) -> list[tuple[int, int]] | None:
        """Les valeurs d'une sortie (voir `sorties`) : [(nœud, compte)] ; rien si la sortie n'existe pas sous cette forme. Un rôle rangé
        rend ses cibles dans l'ordre des rangs (`paramètre` → paramètre#1, paramètre#2) ; sinon la plus comptée d'abord."""
        b = self.b
        morceaux = sortie.split("/")
        if len(morceaux) == 3:
            tete, role, autre = morceaux
            r = self.roles.get(role) if self.prose is None else (b.vocabulary_id(role) or self.roles.get(role))
            if r is None:
                return None
            comptes: Counter = Counter()
            for c in b.occurrences(n, r) if hasattr(b, "occurrences") else []:
                if not b.is_compound(c) or (b.name(b.head(c)) or "") != tete:
                    continue
                for ra, x in b.parts(c):
                    if x != n and role_de_base(self.nom_du_role(ra)) == autre:
                        comptes[x] += max(1, b.compound_count(c) or 1)
            return sorted(comptes.items(), key=lambda x: (-x[1], x[0]))
        if len(morceaux) != 1:
            return None
        trouves = []
        for r, cible, compte in b.links_typed(n):
            nom = self.nom_du_role(r)
            if compte > 0 and role_de_base(nom) == sortie and cible is not None:
                trouves.append((rang_du_role(nom), -compte, cible, compte))
        if not trouves and sortie not in self.roles:
            return None
        return [(c, k) for _, _, c, k in sorted(trouves)]

    def dans(self, n: int, calque: int | None) -> bool:
        return calque is None or calque in self.b.calque_path(n)

    def englobant(self, n: int) -> int | None:
        """Le calque nommé qui contient un nœud (une fonction, une classe, un fichier), en sautant les calques anonymes (lambda,
        compréhension)."""
        for c in self.b.calque_path(n)[1:]:
            if self.type_de(c) not in TYPES_ANONYMES:
                return c
        return None

    def sources(self, cible: int, role: str) -> list[int]:
        """Les nœuds qui pointent vers `cible` par le rôle `role`, dans toutes les familles."""
        r = self.roles.get(role)
        if r is None:
            return []
        sortie: list[int] = []
        for famille in self.b.families().values():
            sortie += self.b.sources_in_family(cible, famille, r)
        return sorted(set(sortie))

    def appelants(self, f: int) -> list[int]:
        """Les fonctions (calques nommés) qui contiennent un appel vers f."""
        return sorted({e for o in self.sources(f, "appelle") if (e := self.englobant(o)) is not None})

    def lecteurs(self, s: int) -> list[int]:
        """Les fonctions qui lisent le nom s : les occurrences `référence` de contexte « lecture », de s et de ses noms importés."""
        contexte = self.roles.get("attribut:contexte")
        symboles, file = {s}, [s]
        while file:
            for alias in self.sources(file.pop(), "importe"):
                if self.type_de(alias) == "nom_importé" and alias not in symboles:
                    symboles.add(alias)
                    file.append(alias)
        sortie = set()
        for x in symboles:
            for o in self.sources(x, "référence"):
                valeur = self.b.part(o, contexte) if contexte is not None and self.b.is_compound(o) else None
                if valeur is not None and self.b.name(valeur) == "lecture" and (e := self.englobant(o)) is not None:
                    sortie.add(e)
        return sorted(sortie)

    @property
    def racines(self) -> list[int]:
        """Les calques sans parent qui ont des membres (le projet, le calque des résultats), lus une fois."""
        if self._racines is None:
            b = self.b
            self._racines = [i for i in range(1, b.allocated()) if b.calque_type(i) is not None and b.calque_parent(i) is None
                             and not b.is_compound(i) and b.name(i) and self.est_conteneur(i)]
        return self._racines

    def par_chemin(self, chemin: str) -> int | None:
        """Un calque par son chemin de noms (« poc/ingestion/dates.py », « résultats pytest ») : depuis une racine nommée comme le
        premier morceau, ou sous une racine (le projet est implicite) ; chaque pas par `resolve_name`, gardé si le parent est le bon."""
        morceaux = [m for m in chemin.strip().split("/") if m]
        if not morceaux:
            return None
        for r in self.racines:
            essais = [morceaux[1:]] if self.b.name(r) == morceaux[0] else []
            essais.append(morceaux)
            for suite in essais:
                courant = r
                for m in suite:
                    trouve = self.b.resolve_name(m, courant)
                    if trouve is None or self.b.calque_parent(trouve) != courant:
                        courant = None
                        break
                    courant = trouve
                if courant is not None:
                    return courant
        return None

    def faits_dans(self, n: int, calque: int) -> list[int]:
        """Les composés rangés sous `calque` où n tient une partie (hors ancrage)."""
        return sorted({c for c in self.b.occurrences_all(n) if self.b.is_compound(c) and calque in self.b.calque_path(c)[1:]})

    def ligne_de_fait(self, f: int) -> str:
        """La ligne d'un fait, écrite par takalaya (la règle de rendu de son type, D87) ; sans règle (ou sur une archive, qui n'a pas
        `render_rules`) : ses parties."""
        if hasattr(self.b, "render_rules"):
            try:
                ligne = self.b.render_rules(f, None)
                if ligne:
                    return ligne
            except Exception:
                pass
        return " · ".join(f"{role_de_base(self.nom_du_role(r))}={self.b.name(x) or '#' + str(x)}" for r, x in self.b.parts(f)
                          if role_de_base(self.nom_du_role(r)) not in ROLES_SANS_SORTIE)

    # ── l'exécution ──
    def est_generique(self, requete: str, prose: bool = False) -> bool:
        """Cette requête est-elle pour ce lecteur ? Toujours, sans exécuteur de prose ; avec lui (2Wiki), les appels génériques, `resolve
        … in #c` et `follow` d'une sortie hors de la table de 2Wiki."""
        mots_ = requete.strip().split(None, 1)
        if not mots_:
            return not prose
        appel, reste = mots_[0], (mots_[1] if len(mots_) > 1 else "")
        if not prose:
            return True
        if appel in APPELS_GENERIQUES:
            return True
        if appel == "resolve":
            return bool(DANS_LE_CALQUE.match(reste))
        if appel == "follow":
            f = re.fullmatch(r"([#$]\d+)\s+(.+?)(?:\s+in\s+[#$]\d+)?\s*", reste)
            return bool(f) and f.group(2).strip() not in RELATIONS_TAKALAYA
        return False

    def executer(self, requete: str, session: Session) -> Resultat:
        try:
            return self._executer(requete, session)
        except Exception as erreur:
            return Resultat(f"error: {type(erreur).__name__}", erreur="exception")

    def noeud(self, repere: str, session: Session) -> int | None:
        v = session.reperes.get(repere)
        return None if v is None else v.noeud

    def _executer(self, requete: str, session: Session) -> Resultat:
        texte = requete.strip()
        mots_ = texte.split(None, 1)
        if not mots_:
            return Resultat("error: malformed query", erreur="malformed")
        appel, reste = mots_[0], (mots_[1].strip() if len(mots_) > 1 else "")
        conv = session.conversation
        if appel in ("recall", "note") or (appel == "facts" and not reste):
            if conv is None:
                return Resultat("error: no conversation", appel=appel, erreur="sans conversation")
            if appel == "note":
                cle, egal, valeur = reste.partition("=")
                if not egal or not cle.strip() or not valeur.strip():
                    return Resultat("error: malformed query", appel=appel, erreur="malformed")
                f = conv.affirmer(cle.strip(), valeur.strip())
                return Resultat(f.rendu(), appel, [cle.strip(), valeur.strip()])
            faits = conv.rappeler(reste) if appel == "recall" else conv.derniers()
            valeurs = []                # la valeur (`nœud`) de chaque `résultat` relu, dans l'ordre ; le sujet devient citable aussi
            for f in faits:
                for cle in ("nœud_sujet", "nœud"):
                    if f.parties.get(cle) is not None:
                        v = self.valeur(int(f.parties[cle]))
                        session.reperes[v.repere] = v
                        if cle == "nœud":
                            valeurs.append(v)
            return Resultat(" ; ".join(f.rendu() for f in faits) or "none", appel, [reste, faits], valeurs)
        portee = None
        m = DANS_LE_CALQUE.match(reste)
        if m and appel in ("follow", "callers", "readers", "resolve", "facts", "members"):
            reste, repere_portee = m.group(1).strip(), m.group(2)
            portee = self.noeud(repere_portee, session)
            if portee is None:
                return Resultat(f"error: unknown {repere_portee}", appel=appel, erreur="repère inconnu")
        elif appel in ("follow", "callers", "readers", "facts") and (m := DANS_LE_CHEMIN.match(reste)):
            # la portée écrite par son chemin de noms (« in poc/tests », « in résultats pytest ») : un calque connu par son nom, pas un id
            # lu ; un chemin qui ne mène à aucun calque est une erreur
            portee = self.par_chemin(m.group(2))
            if portee is None:
                return Resultat(f'error: unknown calque "{m.group(2)}"', appel=appel, erreur="calque inconnu")
            reste = m.group(1).strip()
        if appel == "resolve":
            if not reste:
                return Resultat("error: malformed query", appel=appel, erreur="malformed")
            n = self.b.resolve_name(reste, portee) if portee is not None else self.par_chemin(reste)
            valeurs = [self.valeur(n)] if n is not None else []
            return Resultat(self.rendre(valeurs, session), appel, [reste], valeurs)
        if appel not in APPELS_GENERIQUES and appel != "follow":
            return Resultat(f'error: unknown call "{appel}"', appel=appel, erreur="appel inconnu")
        f = re.fullmatch(r"([#$]\d+)(?:\s+(.+))?", reste)
        if not f:
            return Resultat("error: malformed query", appel=appel, erreur="malformed")
        n = self.noeud(f.group(1), session)
        if n is None:
            return Resultat(f"error: unknown {f.group(1)}", appel=appel, erreur="repère inconnu")
        argument = (f.group(2) or "").strip()
        b = self.b
        if appel == "exits":
            sorties = self.sorties(n)
            texte = " ; ".join(f"{k} {c} ({w})" for k, c, w in sorties[:SORTIES_MAX]) or "none"
            if len(sorties) > SORTIES_MAX:
                texte += f" ; (+{len(sorties) - SORTIES_MAX})"
            return Resultat(texte, appel, [n])
        if appel == "follow":
            valeurs_ = self.suivre_generique(n, argument)
            if valeurs_ is None:
                return Resultat(f'error: unknown relation "{argument}"', appel=appel, erreur="relation inconnue")
            valeurs_ = [(x, k) for x, k in valeurs_ if self.dans(x, portee)]
            valeurs = [self.valeur(x, k) for x, k in valeurs_[:NOEUDS_MAX]]
            r = Resultat(self.rendre(valeurs, session, len(valeurs_), avec_compte=True), appel, [self.valeur(n), argument], valeurs)
            if session.conversation is not None and valeurs:
                ecrire_resultat(session.conversation, r, requete, self.nom_de_base)
            return r
        if appel == "members":
            membres = [x for x in b.calque_members(n, None) if not argument or self.type_de(x) == argument]
            valeurs = [self.valeur(x) for x in membres[:NOEUDS_MAX]]
            return Resultat(self.rendre(valeurs, session, len(membres)), appel, [n], valeurs)
        if appel == "parts":
            if not b.is_compound(n):
                return Resultat("none", appel, [n])
            morceaux, valeurs = [], []
            for r, x in b.parts(n):
                nom = self.nom_du_role(r)
                if role_de_base(nom) in ROLES_SANS_SORTIE:
                    continue
                v = self.valeur(x)
                session.reperes[v.repere] = v
                valeurs.append(v)
                morceaux.append(f"{nom}: {v.rendu(False)}")
            return Resultat(" ; ".join(morceaux[:PARTIES_MAX]) or "none", appel, [n], valeurs)
        if appel == "path":
            valeurs = [self.valeur(c) for c in reversed(b.calque_path(n)[1:])
                       if not (b.name(c) in self.racines_muettes and b.calque_parent(c) is None)]
            return Resultat(self.rendre(valeurs, session), appel, [n], valeurs)
        if appel == "type_of":
            t = b.calque_type(n)
            if t is None and b.is_compound(n):
                t = b.head(n)
            valeurs = [self.valeur(t)] if t is not None else []
            return Resultat(self.rendre(valeurs, session), appel, [n], valeurs)
        if appel == "rules_of":
            morceaux = []
            for r in b.rules_of(n)[:PARTIES_MAX]:
                d = b.rule(r)
                bornes = (f" au_moins {d['au_moins']}" if d.get("au_moins") is not None else "") + \
                    (f" au_plus {d['au_plus']}" if d.get("au_plus") is not None else "")
                cible = b.name(d["cible"]) if d.get("cible") is not None else ""
                morceaux.append(f"#{r} {b.name(d['sorte'])} {cible}{bornes}".strip())
            total = len(b.rules_of(n))
            texte = " ; ".join(morceaux) or "none"
            return Resultat(texte + (f" ; (+{total - len(morceaux)})" if total > len(morceaux) else ""), appel, [n])
        if appel in ("callers", "readers"):
            trouves = [x for x in (self.appelants(n) if appel == "callers" else self.lecteurs(n)) if self.dans(x, portee)]
            valeurs = [self.valeur(x) for x in trouves[:LISTE_MAX]]
            return Resultat(self.rendre(valeurs, session, len(trouves)), appel, [n], valeurs)
        if appel == "facts":
            if portee is None:
                return Resultat("error: malformed query", appel=appel, erreur="malformed")
            faits = self.faits_dans(n, portee)
            morceaux = []
            for x in faits[:NOEUDS_MAX]:
                v = self.valeur(x)
                session.reperes[v.repere] = v
                morceaux.append(f"#{x} [{self.chemin(x)}] {self.ligne_de_fait(x)}")
            texte = " ; ".join(morceaux) or "none"
            return Resultat(texte + (f" ; (+{len(faits) - len(morceaux)})" if len(faits) > len(morceaux) else ""), appel, [n])
        return Resultat(f'error: unknown call "{appel}"', appel=appel, erreur="appel inconnu")


def ecrire_resultat(conversation, r: Resultat, requete: str, base: str) -> None:
    """Le résultat d'un exécuteur écrit comme fait de la conversation, dans le tour en cours (plan 2) : un `résultat` par valeur d'un
    `follow` (sujet, relation, valeur, leurs nœuds, la base), un `calcul` pour `compare`, `same`, `duration` (la requête et le texte rendu)."""
    if r.appel == "follow":
        sujet, relation = r.arguments[0], r.arguments[1]
        for k, v in enumerate(r.valeurs):
            if v.noeud is None:
                continue
            conversation.ecrire("résultat", "follow", sujet=sujet.texte, nœud_sujet=sujet.noeud, relation=relation, valeur=v.texte,
                                nœud=v.noeud, base=base, requête=requete.strip())
    else:
        conversation.ecrire("calcul", r.appel, requête=requete.strip(), résultat=r.texte)


def charger_executeur(chemin_base: Path, corpus: Path | None = None, graphies: Path | None = None, natures: bool = False,
                      archive: bool = False):
    """La base, ses graphies (le json `<base>.graphies.json`, construit depuis le corpus s'il manque) et l'exécuteur. Exemple :
    `charger_executeur(Path("data/takalaya/2wiki-contextes.rkyv"), Path("data/corpus/2wiki-contextes"))`.
    `archive=True` : la base ouverte par `Archive.open` (lecture seule, projetée en mémoire, sans copie : 0,0 s au lieu de 1 à 6 s de
    `load`, plan 1 §4.3) — pour qui ne fait que lire ; par défaut `load`, une copie en mémoire que l'appelant peut modifier
    (`interaction_mesurer.py editabilite`, `pilote/mesurer.py`)."""
    import takalaya
    base = takalaya.Archive.open(str(chemin_base)) if archive else takalaya.Takalaya.load(str(chemin_base))
    chemin_g = graphies or chemin_base.with_suffix(".graphies.json")
    if Path(chemin_g).exists():
        g = Graphies.depuis_fichier(chemin_g)
    elif corpus is not None:
        g = construire_graphies(base, corpus, chemin_g)
    else:
        g = Graphies()
    titres = Path(f"{corpus}.titres.txt").read_text(encoding="utf-8").splitlines() if corpus else []
    return base, Executeur(base, g, titres=titres, natures=natures)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("requetes", nargs="+")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--corpus", type=Path, default=None, help="data/corpus/<nom> (sans extension) : titres et texte pour les graphies")
    args = p.parse_args(argv)
    _, ex = charger_executeur(args.base, args.corpus, archive=True)
    s = Session()
    for q in args.requetes:
        print(f"<q> {q} </q> <r> {ex.executer(q, s).texte} </r>")


if __name__ == "__main__":
    main()
