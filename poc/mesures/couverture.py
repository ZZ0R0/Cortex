#!/usr/bin/env python3
"""Phase 4 — la couverture de la base, sans aucun modèle de langage (PLAN-INTELLECT §4.1, §2.3).

    .venv/bin/python poc/mesures/couverture.py --base poc/data/takalaya/simple.rkyv --jeu poc/data/jeux/2wiki/dev.json

À quoi ça sert : savoir quelle part des faits que les questions de 2WikiMultihopQA demandent existe dans takalaya après
l'ingestion. Si la base ne contient que 40 % des chemins, aucun intellect ne dépassera 40 % de bonnes réponses : la mesure dit
où porter l'effort (extracteur ou intellect).

Deux mesures, pour chaque question :
1. **les triplets de preuve** : chaque question vient avec ses `evidences`, par exemple `(Polish-Russian War, director, Xawery
   Żuławski)`. On résout les deux entités en notions (les mêmes règles que le corpus : minuscules, lemmes, les groupes nominaux
   retenus d'abord, sinon le mot de tête), puis on cherche un chemin court dans la base : une arête directe (un saut), ou un
   chemin par des notions ou des composés intermédiaires, tous rôles confondus, dans les deux sens (« X →identité→ film ←qualifie←
   direct ←agent← Y » fait trois sauts ; passer par l'événement `direct{agent: Y}` compte un saut par traversée). Un triplet est
   **couvert** s'il y a un chemin d'au plus `--sauts` (défaut 2) ; le rapport donne la répartition par longueur. La résolution est
   **stricte** par défaut : un nom de plusieurs mots doit être une notion entière (« xawery żuławski ») ; avec `--souple`, il peut se
   rabattre sur son mot de tête (« colorado » pour « Del Norte, Colorado »), ce qui gonfle la mesure par les mots communs. **Les alias
   comptent pour zéro saut** (décidé le 26 octobre 2026, quatrième campagne de l'extracteur) : l'ingestion écrit chaque fait sous UNE graphie
   canonique (`X →nationalite→ ireland`, `parent{…, pere: king edward iv of england}`) et les autres graphies en liens `alias` de la
   canonique (`ireland →alias→ irish`, `king edward iv of england →alias→ edward iv`), l'englobant d'un lieu en lien `dans` (`plainfield new
   jersey →dans→ new jersey`). Le résolveur ramène donc « Irish » à `irish` ET à sa canonique `ireland` (`alias` à rebours, transitivement ;
   toutes les canoniques s'il y en a plusieurs), et `Chemins` traverse `alias` (dans les deux sens) et `dans` sans compter de saut : « irish »
   et « ireland » sont la même chose écrite autrement, pas deux notions à un saut l'une de l'autre. `--sans-alias` mesure comme avant ;
2. **les ancres** (§2.3) : la réponse est-elle à portée des entités de la question ? On part des sujets des preuves, on avance de
   `--sauts` pas en suivant les `--largeur` liens les plus forts de chaque nœud (le pas `step` de takalaya), et on regarde si la
   notion de la réponse est atteinte.

Chaque triplet manqué reçoit une **cause** : « entité absente » (aucun mot d'une des deux entités n'est une notion), « sans
chemin » (les deux sont là, aucun chemin court ne les relie), « valeur numérique » (la cible est une date ou un nombre : l'extracteur
du POC écarte les chiffres, voir `comptage.forme_utile`). Le rapport : les deux pourcentages, les pourcentages par relation et par
cause, et les 100 triplets manqués les plus fréquents avec la phrase du contexte qui les porte, pour la relecture à la main.

Ce qu'il écrit : `<base>.couverture.json` (tout) et `<base>.couverture.txt` (le lisible).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex.analyse import analyseur  # noqa: E402
from cortex.extraction import CATEGORIES_NOTION  # noqa: E402
from cortex.transition_v3 import premieres_sources  # noqa: E402
from ingestion.dates import analyser_date_texte, valeur_de_date  # noqa: E402
from ingestion.entites import cle_d_article, forme_du_titre  # noqa: E402

CHIFFRES = re.compile(r"\d")
PARENTHESE_FINALE = re.compile(r"\s*\([^)]*\)\s*$")
LOT_SPACY = 256                                       # textes par lot de `nlp.pipe` (audit d'optimisation n° 1 : 2,27 → 0,22 ms par nom)
DOSSIER_CACHE_LEMMES = RACINE_POC / "data" / "cache" / "lemmes"


def texte_pour_lemmes(texte: str) -> str:
    """Le texte que `Resolveur.lemmes` passe à spaCy : sans la parenthèse finale, le tiret remplacé par une espace (entites.py).
    Exemple : « Fame (1936 film) » → « Fame » ; « Weston-super-Mare » → « Weston super Mare »."""
    return PARENTHESE_FINALE.sub("", texte).replace("-", " ")


class CacheLemmes:
    """Les jetons de spaCy (lemme en minuscules, catégorie `pos_`, ponctuation) de chaque texte déjà analysé, gardés sur le disque.

    À quoi ça sert : `Resolveur.lemmes` passait chaque nom dans le modèle complet, un à la fois, à chaque lancement : 60 s sur 75 s du banc
    (26 272 noms distincts du dev de 2Wiki, 2,27 ms chacun, mesuré le 28 octobre 2026). Le dev est rejoué à chaque mesure : les mêmes noms
    reviennent. Avec ce cache, un nom déjà vu ne repasse plus par spaCy, d'un lancement à l'autre et d'un programme à l'autre (le banc,
    `compose.py`, l'exécuteur des requêtes).
    Exemple : « The Uninvited Guest » → [("the", "DET", False), ("uninvited", "ADJ", False), ("guest", "PROPN", False)], lu dans
    `data/cache/lemmes/<empreinte>.jsonl` à la ligne `["The Uninvited Guest", [["the", "DET", 0], …]]`.
    Ce qu'il fait : la clé est le texte exact passé à spaCy ; le fichier est propre à un modèle (nom, version, version de spaCy, composants
    actifs : `empreinte`) — un autre modèle écrit dans un autre fichier. Les jetons gardés sont ceux de spaCy, pas le résultat filtré : un
    changement de `CATEGORIES_NOTION` ne rend pas le cache faux. Les textes nouveaux sont ajoutés en fin de fichier (`O_APPEND`, une
    écriture par lot : plusieurs processus peuvent écrire en même temps sans mêler leurs lignes) ; une ligne coupée (processus tué en
    pleine écriture) est ignorée à la lecture. `nlp.pipe` par lots de 256 rend les mêmes lemmes et les mêmes `pos_` que l'appel isolé sur
    les 26 272 noms du banc (vérifié le 28 octobre 2026) ; sans l'analyseur syntaxique, 130 diffèrent (« a » PRON → DET) : il reste actif.
    `CORTEX_CACHE_LEMMES=0` coupe l'écriture et la lecture du disque (le cache en mémoire reste).
    Le modèle n'est chargé qu'au premier texte absent du cache (`nlp` peut être une fonction qui le charge) : l'empreinte se lit dans le
    `meta.json` du paquet installé et la version de spaCy dans ses métadonnées, sans importer spaCy (2 s) ni charger le modèle (1,2 s,
    1,2 Go) ; elle est revérifiée sur le modèle une fois chargé.
    """

    def __init__(self, nlp, dossier: Path = DOSSIER_CACHE_LEMMES) -> None:
        import os
        self._nlp = nlp
        meta, pipes = (nlp.meta, list(nlp.pipe_names)) if hasattr(nlp, "pipe_names") else meta_du_modele()
        self.identite = identite_du_modele(meta, pipes)
        import hashlib
        self.empreinte = hashlib.blake2b(self.identite.encode(), digest_size=6).hexdigest()
        self.disque = os.environ.get("CORTEX_CACHE_LEMMES", "1") != "0"
        self.chemin = dossier / f"{meta.get('name', 'modele')}-{meta.get('version', '?')}-{self.empreinte}.jsonl"
        self.jetons: dict[str, tuple[tuple[str, str, bool], ...]] = {}
        self.lu = False
        self.appels_spacy = 0   # textes passés à spaCy par ce processus (le reste vient du cache)

    @property
    def nlp(self):
        """Le modèle spaCy, chargé au premier besoin ; son empreinte doit être celle du fichier de cache."""
        if not hasattr(self._nlp, "pipe_names"):
            self._nlp = self._nlp()
            reelle = identite_du_modele(self._nlp.meta, list(self._nlp.pipe_names))
            if reelle != self.identite:
                raise RuntimeError(f"cache des lemmes : le modèle chargé ({reelle}) n'est pas celui de l'empreinte ({self.identite})")
        return self._nlp

    def _lire(self) -> None:
        self.lu = True
        if not self.disque or not self.chemin.exists():
            return
        with open(self.chemin, "rb") as f:
            for ligne in f:
                if not ligne.endswith(b"\n"):
                    continue
                try:
                    texte, jetons = json.loads(ligne)
                except ValueError:
                    continue
                self.jetons[texte] = tuple((l, p, bool(q)) for l, p, q in jetons)

    def _ecrire(self, nouveaux: list[tuple[str, tuple]]) -> None:
        if not self.disque or not nouveaux:
            return
        import os
        donnees = "".join(json.dumps([t, [[l, p, int(q)] for l, p, q in j]], ensure_ascii=False) + "\n" for t, j in nouveaux).encode()
        try:
            self.chemin.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(self.chemin, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            try:
                os.write(fd, donnees)
            finally:
                os.close(fd)
        except OSError:
            self.disque = False   # disque plein ou dossier en lecture seule : le cache reste en mémoire

    @staticmethod
    def _jetons(doc) -> tuple[tuple[str, str, bool], ...]:
        return tuple((t.lemma_.lower(), t.pos_, t.is_punct) for t in doc)

    def jetons_de(self, texte: str) -> tuple[tuple[str, str, bool], ...]:
        """Les jetons d'un texte (déjà prétraité, `texte_pour_lemmes`) : du cache, sinon d'un appel isolé à spaCy, aussitôt gardé."""
        if not self.lu:
            self._lire()
        j = self.jetons.get(texte)
        if j is None:
            j = self._jetons(self.nlp(texte))
            self.appels_spacy += 1
            self.jetons[texte] = j
            self._ecrire([(texte, j)])
        return j

    def prechauffer(self, textes) -> int:
        """Analyse d'un coup, par lots de `LOT_SPACY` (`nlp.pipe`), les textes (prétraités) qui ne sont pas encore dans le cache ; rend leur
        nombre. Exemple : 26 272 noms du banc en 5,6 s au lieu de 58 s un par un, mêmes jetons."""
        if not self.lu:
            self._lire()
        a_faire = [t for t in dict.fromkeys(textes) if t not in self.jetons]
        for debut in range(0, len(a_faire), LOT_SPACY * 16):
            morceau = a_faire[debut:debut + LOT_SPACY * 16]
            nouveaux = [(t, self._jetons(d)) for t, d in zip(morceau, self.nlp.pipe(morceau, batch_size=LOT_SPACY))]
            self.jetons.update(nouveaux)
            self.appels_spacy += len(nouveaux)
            self._ecrire(nouveaux)
        return len(a_faire)


def identite_du_modele(meta: dict, pipes: list[str]) -> str:
    """Ce qui distingue un modèle d'un autre pour le cache des lemmes : « en_core_web_lg-3.8.0|spacy-3.8.16|tok2vec,tagger,… »."""
    import importlib.metadata
    return (f"{meta.get('lang', '?')}_{meta.get('name', '?')}-{meta.get('version', '?')}|spacy-{importlib.metadata.version('spacy')}"
            f"|{','.join(pipes)}")


def meta_du_modele() -> tuple[dict, list[str]]:
    """Le `meta.json` du modèle de l'analyse (`cortex.analyse.MODELE`) et ses composants actifs (le pipeline moins
    `cortex.analyse.DESACTIVES`), lus dans le paquet installé sans charger le modèle."""
    import importlib.util
    import os
    from cortex.analyse import DESACTIVES, MODELE
    spec = importlib.util.find_spec(MODELE)
    meta = json.loads(Path(os.path.dirname(spec.origin), "meta.json").read_text(encoding="utf-8"))
    return meta, [c for c in meta.get("pipeline", []) if c not in DESACTIVES]


_CACHE_LEMMES: dict[str, CacheLemmes] = {}


def cache_lemmes(nlp=None) -> CacheLemmes:
    """Le cache des lemmes du modèle de l'analyse, un par processus (partagé par tous les `Resolveur`). `nlp` : le modèle déjà chargé, ou
    rien (il sera chargé par `cortex.analyse.analyseur` au premier texte absent du cache)."""
    if "modele" not in _CACHE_LEMMES:
        _CACHE_LEMMES["modele"] = CacheLemmes(nlp if nlp is not None else analyseur)
    return _CACHE_LEMMES["modele"]


def est_lien_d_homonyme(nom_court: str | None, nom_cle: str | None) -> bool:
    """Le lien `alias` va-t-il d'une forme courte partagée vers la clé d'UN de ses articles (`vers_takalaya.operations_a_la_cle`) ?

    À quoi ça sert : « fame →alias→ fame (1936 film) » et « fame →alias→ fame (2009 film) » relient des homonymes, pas deux graphies d'une
    même chose ; un lecteur qui traverse `alias` gratuitement (`Chemins.gratuits`, `Resolveur.canoniques`) referait des deux films un seul nœud.
    Exemple : (« fame », « fame (1936 film) ») → vrai ; (« charles saunders », « charles joel saunders ») → faux.
    """
    return bool(nom_court and nom_cle) and nom_cle.startswith(nom_court + " (") and nom_cle.endswith(")")


def cles_du_contexte(texte: str, titres: list[str] | None, question: str | None = None, autre_que_la_question: bool = False) -> list[str]:
    """Les clés d'articles qu'un nom désigne, lues dans le nom lui-même, puis dans la question, puis dans les titres des paragraphes donnés
    avec la question.

    À quoi ça sert : 2Wiki écrit souvent la preuve sous le nom court (« The Uninvited Guest », director, « George Dewhurst ») alors que la
    question dit « The Uninvited Guest (1923 Film) » et que le paragraphe s'intitule ainsi ; la base écrit les faits de cet article sous sa clé
    `the uninvited guest (1923 film)` (`entites.cle_du_sujet`), et le nœud court est partagé par les quatre films.
    Exemple : (« Fame (1936 film) », …) → [« fame (1936 film) »] ; (« Follow Your Heart », [« Follow Your Heart (1996 film) », « Follow Your
    Heart », « Follow Your Heart (1936 film) »], « … director of film Follow Your Heart (1936 Film)? ») → [« follow your heart (1936 film) »] ;
    sans la question → le titre nu seul : [« follow your heart »] ; (« Joan of Navarre », [« Joan of Navarre (nun) », « Joan of Navarre
    (regent) »]) → les deux ; un nom qu'aucun titre à parenthèse ne partage → []. `autre_que_la_question` : le nom est une entité intermédiaire, pas celle que la question
    cite (« When was Gerald Drummond (Athlete)'s father born? », preuve « Gerald Drummond », date of birth : le père) → les homonymes que la
    question ne cite pas, [« gerald drummond »].
    Ce qu'elle fait : la clé du nom s'il a une parenthèse ; sinon les titres du contexte de même forme courte que le nom ; s'il n'y en a
    aucun à parenthèse, rien (la forme courte est la clé) ; si la question écrit l'un d'eux en entier (casse ignorée), lui seul ; sinon le
    titre nu s'il est dans le contexte (sa clé est la forme courte), sinon tous.
    Le titre nu seul, décidé le 26 octobre 2026 : la question nomme l'article sans sa parenthèse ; sur les 267 faits du dev dont le sujet a
    un titre nu et des titres à parenthèse non cités, la bonne valeur est sur le titre nu pour 255, sur une parenthèse seule pour 1 ; prendre
    tous les homonymes faisait lire au banc les faits de l'autre film (98 faits « juste ambigu / non lu », « naked hearts (1916 film) » de
    Rupert Julian pour « Naked Hearts » d'Édouard Luntz).
    """
    cle = cle_d_article(texte)
    forme = forme_du_titre(texte)
    if cle != forme:
        return [cle]
    homonymes = [t for t in dict.fromkeys(titres or []) if forme_du_titre(t) == forme]
    if not any(cle_d_article(t) != forme for t in homonymes):
        return []
    if question:
        q = re.sub(r"\s+", " ", question.lower())
        cites = [t for t in homonymes if cle_d_article(t) != forme and re.sub(r"\s+", " ", t.lower()) in q]
        if cites and autre_que_la_question:
            autres = [t for t in homonymes if t not in cites]
            if autres:
                return list(dict.fromkeys(cle_d_article(t) for t in autres))
        elif cites:
            return [cle_d_article(t) for t in cites]
    # le titre nu seul s'il est là (« Fast Five » plutôt que « Fast Five (soundtrack) ») : c'est l'article que la question nomme
    if any(cle_d_article(t) == forme for t in homonymes):
        return [forme]
    return list(dict.fromkeys(cle_d_article(t) for t in homonymes))


DETERMINANTS_DE_TETE = ("the ", "a ", "an ")


def lemmes_autre_chose(ecrite: str, lemmes: str) -> bool:
    """La suite des lemmes d'un nom désigne-t-elle une autre chose que sa forme écrite, quand la forme écrite est déjà une notion ?

    À quoi ça sert : les lemmes ne gardent que les mots porteurs ; pour un titre, ce qui reste est souvent un autre nom de la base. Le banc
    lisait alors les faits de cette autre chose pour le sujet (47 faits « juste ambigu / non lu » du dev, 26 octobre 2026).
    Exemple : (« a dream or two ago », « dream ») → vrai (un seul mot reste d'un nom de cinq) ; (« james i », « james ») → vrai ; (« the iron
    man », « iron man ») → vrai (l'article de tête perdu : un autre film) ; (« philip ii count of nevers », « philip ii count never ») → faux
    (une autre graphie, que l'ingestion écrit aussi) ; (« u.s », « u.s. ») → faux.
    """
    if " " not in lemmes and " " in ecrite:
        return True
    return ecrite.startswith(DETERMINANTS_DE_TETE) and not lemmes.startswith(DETERMINANTS_DE_TETE)


class Resolveur:
    """Résout un nom d'entité en notions de la base, avec les mêmes règles que le corpus.

    Exemple : « Xawery Żuławski » → si la notion « xawery żuławski » existe (un groupe retenu), elle ; sinon « żuławski » (le mot
    de tête : la fin du groupe en anglais) ; sinon n'importe quel mot du nom qui est une notion. « 28 August 1921 » → valeur
    numérique, pas de notion.
    Ce qu'il fait : passe le nom dans spaCy (le même modèle que l'ingestion) pour obtenir les lemmes en minuscules des mots porteurs
    de sens (noms, noms propres, verbes, adjectifs, adverbes) ; essaie le groupe entier, puis les suffixes de plus en plus courts,
    puis chaque mot. Rend la liste des ids trouvés (le meilleur d'abord) et la cause si rien n'est trouvé.
    """

    def __init__(self, base, souple: bool = False, alias: bool = True) -> None:
        self.base = base
        self.souple = souple  # vrai : un nom de plusieurs mots peut se rabattre sur son mot de tête (« colorado » pour « Del Norte, Colorado »)
        self.alias = alias    # vrai : une notion est aussi résolue en ses canoniques (« irish » → « ireland », par `alias` à rebours)
        self.role_alias = base.vocabulary_id("alias")
        self.cache: dict[str, tuple[list[int], str]] = {}

    def canoniques(self, ids: list[int]) -> list[int]:
        """Les notions dont `ids` sont des alias, transitivement : « irish » → [« ireland »] ; « edward iv » → [« king edward iv of england »,
        et tout autre nom long dont « edward iv » est l'alias] ; une notion sans alias → rien.

        Ce qu'elle fait : pour chaque id, ses sources (`sources_all`, les 200 plus comptées) qui portent un lien `alias` vers lui ; puis les
        sources de ces sources ; sans doublon, sans les ids de départ.
        """
        if not self.alias or self.role_alias is None:
            return []
        vus = set(ids)
        trouves: list[int] = []
        frontiere = list(ids)
        while frontiere:
            n = frontiere.pop()
            for source, _ in premieres_sources(self.base, n, 200):
                if source not in vus and self.base.weight(source, self.role_alias, n) \
                        and not est_lien_d_homonyme(self.base.name(source), self.base.name(n)):   # « fame » n'est pas une graphie de « fame (1936 film) »
                    vus.add(source)
                    trouves.append(source)
                    frontiere.append(source)
        return trouves

    def quantite_date(self, texte: str) -> int | None:
        """L'id de la quantité d'une date écrite en texte : « 28 August 1921 » → `date{valeur: 19210828}` s'il existe dans la base."""
        base_date = analyser_date_texte(texte)
        if base_date is None:
            return None
        unite, nombre = self.base.id("date"), self.base.id(valeur_de_date(base_date))
        if unite is None or nombre is None:
            return None
        return self.base.find(unite, [(self.base.vocabulary_id("valeur"), nombre)])

    def lemmes(self, texte: str) -> list[str]:
        """Les lemmes en minuscules des mots porteurs de sens d'un nom (sans la parenthèse finale ; le tiret sépare, entites.py).
        Exemple : « Tangled Destinies (1932 film) » → ["tangle", "destiny"]. Les jetons de spaCy viennent du cache (`CacheLemmes`)."""
        jetons = cache_lemmes().jetons_de(texte_pour_lemmes(texte))
        return [lemme for lemme, pos, ponctuation in jetons if pos in CATEGORIES_NOTION and not ponctuation]

    def prechauffer(self, textes) -> int:
        """Passe d'un coup dans spaCy, par lots (`CacheLemmes.prechauffer`), les noms qu'un appelant va résoudre : `resoudre` les trouvera
        ensuite dans le cache. Rend le nombre de textes analysés. Les noms qui ne passent pas par les lemmes (un chiffre : une date, ou un
        titre à chiffre) sont sautés. Exemple : le banc prépare les sujets, objets et titres apparentés de ses 31 120 faits avant de juger."""
        return cache_lemmes().prechauffer(texte_pour_lemmes(t) for t in textes if t and not CHIFFRES.search(t))

    @property
    def nlp(self):
        """Le modèle spaCy, chargé au premier nom absent du cache des lemmes (avant le 28 octobre 2026 : à la construction, 1,2 Go et ~3 s
        même quand tous les noms étaient dans le cache)."""
        return cache_lemmes().nlp

    def resoudre_dans_le_contexte(self, texte: str, titres: list[str] | None = None, question: str | None = None,
                                  autre_que_la_question: bool = False) -> tuple[list[int], str]:
        """`resoudre`, mais d'abord les clés d'articles que le nom désigne dans le contexte (`cles_du_contexte`) quand la base les a.

        Exemple : (« The Uninvited Guest », [« The Uninvited Guest (1923 film) », …], « … The Uninvited Guest (1923 Film) … ») → [id de `the
        uninvited guest (1923 film)`] ; sur une base sans clés à parenthèse (le témoin), aucune clé n'existe et le nom est résolu comme avant
        (`resoudre`).
        """
        cles = cles_du_contexte(texte, titres, question, autre_que_la_question)
        if not any(self.base.id(k) is not None for k in cles if k != forme_du_titre(texte)):
            return self.resoudre(texte)
        ids = [i for i in (self.base.id(k) for k in cles) if i is not None]
        return ids + [c for c in self.canoniques(ids) if c not in ids], ""

    def resoudre(self, texte: str) -> tuple[list[int], str]:
        if texte in self.cache:
            return self.cache[texte]
        cle = cle_d_article(texte) if texte else ""
        if cle and cle != forme_du_titre(texte) and self.base.id(cle) is not None:
            # « Fame (1936 film) » : la clé complète de l'article d'abord (entites.cle_du_sujet), puis la forme courte (le nœud partagé)
            ids = [self.base.id(cle)]
            resultat = (ids + [c for c in self.canoniques(ids) if c not in ids], "")
            self.cache[texte] = resultat
            return resultat
        titre = self.base.id(forme_du_titre(texte)) if texte else None
        if titre is not None and CHIFFRES.search(texte):
            # « 45 Fathers », « Blanche of Portugal (1259–1321) », « Red 2 (film) » : un nom qui contient un chiffre mais qui est une notion
            resultat = ([titre], "")
        elif CHIFFRES.search(texte):
            # une date : sa quantité `date{valeur: AAAAMMJJ}` si l'ingestion l'a posée (dates.py) ; sinon la cause reste « valeur numérique »
            quantite = self.quantite_date(texte)
            resultat: tuple[list[int], str] = ([quantite], "") if quantite is not None else ([], "valeur numérique")
        else:
            lemmes = self.lemmes(texte)
            trouves: list[int] = []
            # la forme écrite d'abord (c'est elle que `fusionner_titre` et la fusion des noms propres ont posée : « tangled destinies »),
            # puis la suite des lemmes (« tangle destiny » serait un autre mot) — sauf si elle nomme une autre chose (`lemmes_autre_chose`)
            ecrite = forme_du_titre(texte)
            for forme in (ecrite, " ".join(lemmes)):
                entier = self.base.id(forme) if forme else None
                if entier is not None and entier not in trouves:
                    if forme != ecrite and trouves and lemmes_autre_chose(ecrite, forme):
                        continue
                    trouves.append(entier)
            if self.souple and len(lemmes) > 1:
                for taille in range(len(lemmes) - 1, 1, -1):       # ses suffixes, puis le mot de tête
                    node_id = self.base.id(" ".join(lemmes[-taille:]))
                    if node_id is not None and node_id not in trouves:
                        trouves.append(node_id)
                for lemme in reversed(lemmes):
                    node_id = self.base.id(lemme)
                    if node_id is not None and node_id not in trouves:
                        trouves.append(node_id)
            resultat = (trouves, "" if trouves else "entité absente")
        if resultat[0]:
            resultat = (resultat[0] + self.canoniques(resultat[0]), resultat[1])   # les canoniques APRÈS les notions directes : le premier id reste le même
        self.cache[texte] = resultat
        return resultat


class Chemins:
    """Les chemins courts dans la base, par les liens de profil, tous rôles confondus.

    Exemple : `relies(x, y, 2)` est vrai s'il existe un lien x → y ou y → x, ou une notion z avec x → z et z → y (dans un sens ou
    l'autre). `voisinage(ids, 2, 50)` rend tout ce qu'on atteint en deux pas en suivant, à chaque nœud, ses 50 liens les plus forts.
    Ce qu'il fait : `links_all` donne les cibles d'un nœud, triées par compte ; `sources_in_family` donne qui pointe vers lui ; les
    deux sens sont suivis parce qu'un fait lu s'écrit `mot →rôle→ verbe` et que la question peut partir de l'un ou de l'autre.
    """

    def __init__(self, base, largeur: int, alias: bool = True) -> None:
        self.base = base
        self.largeur = largeur
        self.alias = alias    # vrai : `alias` (dans les deux sens) et `dans` se traversent sans compter de saut
        self.role_alias, self.role_dans = base.vocabulary_id("alias"), base.vocabulary_id("dans")
        self.stats = base.families()["stats"]
        self.cache: dict[int, set[int]] = {}
        self.cache_gratuits: dict[int, set[int]] = {}

    def gratuits(self, node_id: int) -> set[int]:
        """La notion et tout ce qui est la même chose écrite autrement : ses alias et ce dont elle est l'alias (`alias`, les deux sens,
        transitivement), et les lieux qui l'englobent (`dans`, vers l'englobant seulement : « plainfield new jersey » vaut « new jersey »
        pour une question sur le New Jersey, l'inverse serait faux).

        Exemple : pour « irish » → {irish, ireland} ; pour « plainfield new jersey » → {plainfield new jersey, plainfield, new jersey} ; pour
        « paris france » → {paris france, paris, france}, sans « paris texas » (alias de « paris » lui aussi : on ne redescend pas).
        """
        if not self.alias:
            return {node_id}
        g = self.cache_gratuits.get(node_id)
        if g is None:
            # deux remontées qui ne se croisent pas (corrigé le 26 octobre 2026) : vers le haut (alias sortants et `dans`, transitivement)
            # et vers le bas (alias entrants, transitivement), toutes deux depuis la notion seule. Avant, un alias sortant puis un alias
            # entrant faisaient de deux chaînes de lieux la même chose par leur maillon commun : « paris france →alias→ paris ←alias←
            # paris texas » rendait les deux villes identiques.
            g = {node_id}
            haut = [node_id]
            while haut:
                n = haut.pop()
                if self.base.is_compound(n):
                    continue
                for role in (self.role_alias, self.role_dans):
                    if role is None:
                        continue
                    for cible, compte in self.base.links(n, role):
                        if compte <= 0:
                            continue    # un lien remis à 0 (`ingestion.homonymes`, la consolidation) n'est plus un fait : takalaya le liste encore (D15)
                        if role == self.role_alias and est_lien_d_homonyme(self.base.name(n), self.base.name(cible)):
                            continue    # « fame →alias→ fame (1936 film) » : un homonyme, pas une graphie
                        if cible not in g:
                            g.add(cible)
                            haut.append(cible)
            if self.role_alias is not None and not self.base.is_compound(node_id):
                bas, vus = [node_id], {node_id}
                while bas:
                    n = bas.pop()
                    for source, _ in premieres_sources(self.base, n, 200):
                        if source not in vus and self.base.weight(source, self.role_alias, n) \
                                and not est_lien_d_homonyme(self.base.name(source), self.base.name(n)):
                            vus.add(source)
                            g.add(source)
                            bas.append(source)
            self.cache_gratuits[node_id] = g
        return g

    def voisins(self, node_id: int) -> set[int]:
        """Les voisins à UN saut : ceux de la notion et de tout ce qui est la même chose écrite autrement (`gratuits`)."""
        v = self.cache.get(node_id)
        if v is None:
            v = set()
            for g in self.gratuits(node_id):
                v |= self._voisins_directs(g)
            self.cache[node_id] = v
        return v

    def _voisins_directs(self, node_id: int) -> set[int]:
        """Les voisins d'un nœud, dans les deux sens, à travers les événements aussi.

        Pour une notion : ses `largeur` cibles les plus comptées (`links_all`), ses `largeur` sources les plus comptées
        (`sources_all`), et les composés où elle est une partie (`occurrences_all`). Pour un composé : sa tête et ses parties.
        Exemple : pour `cat`, après « the cat ate the mouse » : `eat` (lien de profil), `eat{agent: cat, patient: mouse}` (le composé) ;
        de ce composé : `eat`, `cat`, `mouse`.
        """
        if self.base.is_compound(node_id):
            v = {part for _, part in self.base.parts(node_id)}
            tete = self.base.head(node_id)
            if tete is not None:
                v.add(tete)
        else:
            v = {cible for cible, _ in self.base.links_all(node_id)[: self.largeur]}
            v.update(source for source, _ in premieres_sources(self.base, node_id, self.largeur))
            v.update(self.base.occurrences_all(node_id)[: self.largeur])
        return v

    def voisinage(self, departs: list[int], sauts: int) -> set[int]:
        atteints = set(departs)
        frontiere = set(departs)
        for _ in range(sauts):
            suivante = set()
            for n in frontiere:
                for v in self.voisins(n):
                    if v not in atteints:
                        atteints.add(v)
                        suivante.add(v)
            frontiere = suivante
            if not frontiere:
                break
        return atteints

    def relies(self, gauche: list[int], droite: list[int], sauts: int) -> int:
        """Le nombre de sauts du plus court chemin entre un id de gauche et un id de droite (0 si une même notion, ou la même chose
        écrite autrement : `gratuits`), ou -1."""
        droite_set: set[int] = set()
        for d in droite:
            droite_set |= self.gratuits(d)
        gauche_set: set[int] = set()
        for g in gauche:
            gauche_set |= self.gratuits(g)
        if droite_set & gauche_set:
            return 0
        atteints = set(gauche_set)
        frontiere = set(gauche_set)
        for pas in range(1, sauts + 1):
            suivante = set()
            for n in frontiere:
                for v in self.voisins(n):
                    # atteindre « plainfield new jersey » c'est atteindre « new jersey » (`dans`) et « plainfield » (`alias`) : zéro saut de plus
                    if v in droite_set or (self.alias and self.gratuits(v) & droite_set):
                        return pas
                    if v not in atteints:
                        atteints.add(v)
                        suivante.add(v)
            frontiere = suivante
        return -1


def phrase_porteuse(question: dict, sujet: str, objet: str) -> str:
    """La phrase du contexte qui contient (à peu près) les deux entités, pour la relecture d'un triplet manqué."""
    mots_objet = [m for m in re.findall(r"\w+", objet) if len(m) > 2][:2]
    for titre, phrases in question.get("context", []):
        if titre.lower().split(" (")[0] != sujet.lower().split(" (")[0]:
            continue
        for phrase in phrases:
            if all(m.lower() in phrase.lower() for m in mots_objet):
                return f"[{titre}] {phrase}"
        return f"[{titre}] {phrases[0] if phrases else ''}"
    return ""


# Les ouvriers de la couverture (second audit d'optimisation §1.7, 28 octobre 2026) : le résultat d'une question ne dépend que de la base
# et de la question (les caches du `Resolveur` et de `Chemins` ne gardent que des résultats de fonctions pures). Les tranches de questions
# sont calculées par des processus « fork » qui héritent du résolveur préchauffé et des chemins (base ouverte par `Archive.open`, partagée
# sans copie), relues DANS L'ORDRE (`imap`) et comptées par le principal comme le faisait la boucle unique : rapport identique.
_TRAVAIL_COUVERTURE: dict = {}

PROCESSUS_DEFAUT = 16
QUESTIONS_PAR_TRANCHE = 200


def couverture_des_questions(resolveur: Resolveur, chemins: Chemins, questions: list[dict], debut: int, fin: int,
                             sauts: int) -> list[tuple[list[tuple], int | None]]:
    """Le résultat des questions `debut` à `fin` (exclue), dans l'ordre : pour chaque question, ses faits de preuve (relation, sujet,
    objet, couvert, cause, sauts trouvés, phrase porteuse si manqué) et l'ancre (None : non mesurée ; 0 ou 1 : atteinte ou non).

    À quoi ça sert : le calcul de `mesurer`, séparé des comptes, pour être fait par tranches sur plusieurs cœurs.
    Exemple : (« Blind Shaft », director, « Li Yang ») relié en un saut → [("director", "Blind Shaft", "Li Yang", True, "", 1, None)].
    Ce qu'elle fait : résout sujet et objet dans le contexte de la question, cherche un chemin de `sauts` pas au plus, puis les ancres
    (des sujets des preuves à la réponse), exactement comme la boucle de `mesurer` avant le 28 octobre 2026.
    """
    sortie = []
    for q in questions[debut:fin]:
        faits = []
        for sujet, relation, objet in q.get("evidences", []):
            titres = [t for t, _ in q.get("context", [])]
            ids_s, cause_s = resolveur.resoudre_dans_le_contexte(sujet, titres, q.get("question"))
            ids_o, cause_o = resolveur.resoudre_dans_le_contexte(objet, titres, q.get("question"))
            pas = None
            if not ids_s or not ids_o:
                cause = cause_o if cause_o == "valeur numérique" else (cause_s or cause_o)
                couvert = False
            else:
                pas = chemins.relies(ids_s, ids_o, sauts)
                couvert = pas >= 0
                cause = "" if couvert else "sans chemin"
            faits.append((relation, sujet, objet, couvert, cause, pas, None if couvert else phrase_porteuse(q, sujet, objet)))
        ids_reponse, _ = resolveur.resoudre(q.get("answer", ""))
        departs = [i for e in q.get("evidences", []) for i in resolveur.resoudre(e[0])[0]]
        ancre = None
        if ids_reponse and departs:
            ancre = int(bool(set(ids_reponse) & chemins.voisinage(departs, sauts)))
        sortie.append((faits, ancre))
    return sortie


def _couverture_de_tranche(tranche: tuple[int, int]) -> list[tuple[list[tuple], int | None]]:
    t = _TRAVAIL_COUVERTURE
    return couverture_des_questions(t["resolveur"], t["chemins"], t["questions"], tranche[0], tranche[1], t["sauts"])


def couverture_en_parallele(resolveur: Resolveur, chemins: Chemins, questions: list[dict], sauts: int, processus: int):
    """Les résultats de toutes les questions, calculés par `processus` ouvriers, rendus dans l'ordre des questions.

    Exemple : `list(couverture_en_parallele(r, c, questions, 2, 16))` = `couverture_des_questions(r, c, questions, 0, len(questions), 2)`.
    Ce qu'elle fait : avec 1 processus (ou sans `fork` sur le système), la boucle unique ; sinon des tranches de 200 questions passées à
    un `Pool` « fork » (`execution.pool_fork`), relues par `imap` dans l'ordre des tranches.
    """
    import multiprocessing as mp
    from cortex import execution
    if processus <= 1 or len(questions) <= QUESTIONS_PAR_TRANCHE or "fork" not in mp.get_all_start_methods():
        yield from couverture_des_questions(resolveur, chemins, questions, 0, len(questions), sauts)
        return
    tranches = [(i, min(i + QUESTIONS_PAR_TRANCHE, len(questions))) for i in range(0, len(questions), QUESTIONS_PAR_TRANCHE)]
    _TRAVAIL_COUVERTURE.update(resolveur=resolveur, chemins=chemins, questions=questions, sauts=sauts)
    try:
        with execution.pool_fork(min(processus, len(tranches))) as pool:
            for morceau in pool.imap(_couverture_de_tranche, tranches):
                yield from morceau
    finally:
        _TRAVAIL_COUVERTURE.clear()


def mesurer(base, questions: list[dict], sauts: int, largeur: int, souple: bool = False, alias: bool = True,
            processus: int = 1) -> dict:
    """La couverture des faits de preuve des questions : résolus et reliés en `sauts` pas au plus. Avec `processus` > 1, les questions
    sont calculées par tranches sur plusieurs cœurs (`couverture_en_parallele`) et comptées ici dans le même ordre : rapport identique."""
    resolveur = Resolveur(base, souple, alias)
    resolveur.prechauffer([n for q in questions for s, _, o in q.get("evidences", []) for n in (s, o)])   # spaCy par lots, une fois
    chemins = Chemins(base, largeur, alias)
    par_relation: dict[str, Counter] = defaultdict(Counter)
    causes: Counter = Counter()
    manques: Counter = Counter()
    exemples: dict[tuple, str] = {}
    sauts_trouves: Counter = Counter()
    total = couverts = 0
    ancres_total = ancres_atteintes = 0
    questions_entierement_couvertes = 0
    for q, (faits, ancre) in zip(questions, couverture_en_parallele(resolveur, chemins, questions, sauts, processus)):
        tout_couvert = True
        for relation, sujet, objet, couvert, cause, pas, phrase in faits:
            total += 1
            if couvert:
                sauts_trouves[pas] += 1
            par_relation[relation]["total"] += 1
            if couvert:
                couverts += 1
                par_relation[relation]["couverts"] += 1
            else:
                tout_couvert = False
                causes[cause] += 1
                par_relation[relation][cause] += 1
                cle = (sujet, relation, objet, cause)
                manques[cle] += 1
                if cle not in exemples:
                    exemples[cle] = phrase
        if q.get("evidences") and tout_couvert:
            questions_entierement_couvertes += 1
        # les ancres : des sujets des preuves à la réponse
        if ancre is not None:
            ancres_total += 1
            ancres_atteintes += ancre
    return {
        "questions": len(questions), "sauts": sauts, "largeur": largeur, "resolution": "souple" if souple else "stricte",
        "alias_gratuits": alias,
        "triplets": total, "triplets_couverts": couverts,
        "couverture_triplets": round(couverts / total, 4) if total else 0.0,
        "couverture_par_sauts": {str(k): v for k, v in sorted(sauts_trouves.items())},
        "questions_entierement_couvertes": questions_entierement_couvertes,
        "couverture_questions": round(questions_entierement_couvertes / len(questions), 4) if questions else 0.0,
        "ancres_mesurees": ancres_total, "ancres_atteintes": ancres_atteintes,
        "couverture_ancres": round(ancres_atteintes / ancres_total, 4) if ancres_total else 0.0,
        "causes": dict(causes.most_common()),
        "par_relation": {r: dict(c) for r, c in sorted(par_relation.items(), key=lambda kv: -kv[1]["total"])},
        "manques_frequents": [
            {"sujet": s, "relation": r, "objet": o, "cause": c, "fois": n, "phrase": exemples[(s, r, o, c)]}
            for (s, r, o, c), n in manques.most_common(100)
        ],
    }


def lisible(rapport: dict) -> str:
    l = [f"questions {rapport['questions']:,} · triplets {rapport['triplets']:,} · sauts ≤ {rapport['sauts']} · largeur {rapport['largeur']}",
         f"COUVERTURE DES TRIPLETS : {rapport['couverture_triplets']:.1%} ({rapport['triplets_couverts']:,} / {rapport['triplets']:,}) — par longueur : {rapport['couverture_par_sauts']}",
         f"questions dont TOUS les triplets sont couverts : {rapport['couverture_questions']:.1%}",
         f"ANCRES (réponse à portée des entités de la question) : {rapport['couverture_ancres']:.1%} ({rapport['ancres_atteintes']:,} / {rapport['ancres_mesurees']:,})",
         "", "causes des manques :"]
    for c, n in rapport["causes"].items():
        l.append(f"  {n:>7,}  {c}")
    l += ["", f"{'relation':<24} {'total':>7} {'couverts':>9} {'%':>6}   absente  numérique  sans chemin"]
    for r, c in rapport["par_relation"].items():
        l.append(f"{r:<24} {c['total']:>7,} {c.get('couverts', 0):>9,} {c.get('couverts', 0) / c['total']:>6.0%}   {c.get('entité absente', 0):>7,}  {c.get('valeur numérique', 0):>9,}  {c.get('sans chemin', 0):>11,}")
    l += ["", "les 100 triplets manqués les plus fréquents :"]
    for m in rapport["manques_frequents"]:
        l.append(f"  ×{m['fois']} ({m['cause']}) {m['sujet']} —{m['relation']}→ {m['objet']}")
        if m["phrase"]:
            l.append(f"        {m['phrase'][:220]}")
    return "\n".join(l)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True, help="le fichier .rkyv de takalaya")
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json")
    p.add_argument("--limite", type=int, default=None, help="n'évaluer que les N premières questions")
    p.add_argument("--sauts", type=int, default=2)
    p.add_argument("--souple", action="store_true", help="un nom de plusieurs mots peut se rabattre sur son mot de tête (mesure large)")
    p.add_argument("--largeur", type=int, default=50)
    p.add_argument("--sans-alias", action="store_true", help="ne pas traverser alias et dans gratuitement (la mesure d'avant le 26 octobre 2026)")
    p.add_argument("--sortie", type=Path, default=None, help="défaut : <base>.couverture.json / .txt")
    p.add_argument("--processus", type=int, default=PROCESSUS_DEFAUT,
                   help=f"ouvriers (défaut {PROCESSUS_DEFAUT}) ; le rapport est le même quel que soit le nombre")
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    # `Archive.open` (second audit §1.6) : la base est lue sur le disque par mmap, sans copie en mémoire, et partagée par les ouvriers.
    # La couverture ne fait que lire. L'archive n'a pas `global_links_count` : le nombre de liens n'est plus écrit à l'ouverture.
    base = takalaya.Archive.open(str(args.base))
    print(f"base ouverte en {time.time() - t0:.1f} s : {base.notion_count():,} notions")
    with open(args.jeu, encoding="utf-8") as f:
        questions = json.load(f)
    if args.limite:
        questions = questions[: args.limite]
    t0 = time.time()
    rapport = mesurer(base, questions, args.sauts, args.largeur, args.souple, not args.sans_alias, args.processus)
    rapport["base"] = str(args.base)
    rapport["jeu"] = str(args.jeu)
    rapport["duree_s"] = round(time.time() - t0)
    sortie = args.sortie or args.base.with_suffix(".couverture")
    Path(str(sortie) + ".json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    texte = lisible(rapport)
    Path(str(sortie) + ".txt").write_text(texte, encoding="utf-8")
    print(texte[:6000])
    print(f"\n→ {sortie}.json / .txt ({rapport['duree_s']} s)")


if __name__ == "__main__":
    main()
