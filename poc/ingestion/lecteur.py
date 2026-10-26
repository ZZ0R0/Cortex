"""Le lecteur appris : « phrase + sujet + objet → relation ou aucune » (PLAN-INTELLECT §8.3.2).

À quoi ça sert : les règles de `poc/ingestion/regles/` lisent l'arbre spaCy ; quand l'arbre casse (tirets, casse de titre, fragments sans
verbe) ou que la tournure n'est pas prévue, le fait n'est pas écrit — 22 % des faits de preuve du dev de 2Wiki (`banc_extracteur.txt`).
Le lecteur est un classifieur appris sur le jeu de supervision distante (§8.3.1, `poc/data/jeux/2wiki/supervision/`) : on lui donne la
phrase, le titre de l'article, la position du sujet et celle de l'objet, et il rend l'une des 26 relations typées (director, father,
date of birth…) ou « aucune ». La règle `regles/lecteur_appris.py` l'appelle sur chaque paire (sujet, objet) d'une phrase analysée et
écrit le fait au format des règles (`ECRITURES`), au-dessus d'un seuil de confiance calé pour une précision ≥ 90 %.

Exemple : titre « Pervert! », phrase « Pervert! is a 2005 comedy horror film directed by Jonathan Yudis. », sujet « Pervert! » (caractères
0–7), objet « Jonathan Yudis » (50–64) → « director » à 0,99 ; la règle écrit `direct{agent: jonathan yudis, patient: pervert}`.

Deux modèles, comparés sur dev par `entrainer_lecteur.py` :
- **le petit** (`PetitLecteur`, « à nous », entraîné de zéro) : jetons = les mots en minuscules (`\\w+`) ; pour chaque jeton, une table
  apprise par hachage (`SEAUX` seaux, comme `intellect/marcheur.py`), plus le plongement takalaya du mot quand il est une notion de la
  base (`intellect/plongements.py`, table figée embarquée dans le modèle), plus une marque de position (hors / dans le sujet / dans
  l'objet / entre les deux / titre / titre-sujet) et une position apprise ; `COUCHES` couches d'attention de dimension `D` ; la tête lit le
  jeton de classe, la moyenne du sujet et la moyenne de l'objet ;
- **l'ouvert** (`LecteurOuvert`) : MiniLM-L12-H384-uncased (Microsoft, licence MIT, 33 M de paramètres, via `transformers`) réglé fin, les
  mêmes entités marquées par des jetons spéciaux insérés dans le texte ([S] … [/S], [O] … [/O]).

L'entrée est la même pour les deux (`Entree`) : le titre en jetons, la phrase en jetons, l'étendue du sujet (ou rien : le sujet est le titre,
sous-entendu — `sujet_mode` « titre » du jeu), l'étendue de l'objet. Côté ingestion, la phrase est RECONSTRUITE depuis les mots analysés
(`jetons_des_mots`) : la ponctuation est déjà retirée par l'analyse, un nom fusionné s'écrit par sa base (« jason mewes »), une date par son
texte (« june 12 1974 » pour `d:1974-06-12`), un pronom ramené au titre par le pronom (« he ») ; à l'entraînement, la ponctuation est
ignorée de même, et le sujet explicite est remplacé une fois sur trois par la forme du titre (ce que `ramener_sujet_au_titre` fait à
l'ingestion), pour que le lecteur voie à l'entraînement ce qu'il verra à l'ingestion.
"""

from __future__ import annotations

import json
import os
import re
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from cortex.extraction import Mot  # noqa: E402
from ingestion.dates import MOIS, PREFIXE_DATE, est_date  # noqa: E402
from ingestion.entites import PRONOMS_POSSESSIFS, PRONOMS_SUJETS, forme_du_titre  # noqa: E402

# ── les classes ──
RELATIONS: tuple[str, ...] = ("award received", "cause of death", "child", "composer", "country", "country of citizenship",
                              "country of origin", "date of birth", "date of death", "director", "educated at", "employer", "father",
                              "founded by", "inception", "mother", "occupation", "performer", "place of birth", "place of burial",
                              "place of death", "producer", "publication date", "publisher", "sibling", "spouse")
AUCUNE = "aucune"
CLASSES: tuple[str, ...] = (AUCUNE,) + RELATIONS          # l'indice 0 est « aucune »
INDICE_CLASSE = {c: i for i, c in enumerate(CLASSES)}
RELATIONS_DATE = frozenset({"date of birth", "date of death", "publication date", "inception"})   # l'objet est une date

# ── les marques de position d'un jeton ──
MARQUE_HORS, MARQUE_SUJET, MARQUE_OBJET, MARQUE_ENTRE, MARQUE_TITRE, MARQUE_TITRE_SUJET = range(6)
NB_MARQUES = 6

# ── les dimensions du petit modèle ──
SEAUX = 32768          # la table hachée des mots
D = 256                # la dimension des couches
COUCHES = 4
TETES = 4
DIM_PLONGEMENT = 128   # la dimension des plongements takalaya (plongements.py --dimension 128)
JETONS_TITRE_MAX = 12
JETONS_PHRASE_MAX = 64
JETONS_MAX = 1 + JETONS_TITRE_MAX + 1 + JETONS_PHRASE_MAX   # [CLS] titre [SEP] phrase

MODELE_OUVERT = "microsoft/MiniLM-L12-H384-uncased"   # licence MIT (dépôt Hugging Face microsoft/MiniLM-L12-H384-uncased, lu le 26 octobre 2026)
JETONS_SPECIAUX = ["[S]", "[/S]", "[O]", "[/O]"]

CHEMIN_MODELE_DEFAUT = RACINE_POC / "data" / "modeles" / "lecteur.pt"
MOT = re.compile(r"\w+")
NOM_DU_MOIS = {m: max((n for n, k in MOIS.items() if k == m), key=len) for m in set(MOIS.values())}   # 6 → « june », pas « jun »
PRONOMS = PRONOMS_SUJETS | PRONOMS_POSSESSIFS | {"they", "them", "their", "him", "himself", "herself"}


# ── les jetons ──

def jetons(texte: str) -> list[tuple[str, int, int]]:
    """Les mots d'un texte en minuscules, avec leurs positions en caractères ; la ponctuation n'est pas un jeton (l'analyse spaCy l'a retirée
    du côté de l'ingestion, on fait pareil ici pour que les deux côtés se ressemblent).

    Exemple : « Jason Mewes( born June 12, 1974) is an actor. » → [(jason, 0, 5), (mewes, 6, 11), (born, 13, 17), (june, 18, 22), (12, 23, 25),
    (1974, 27, 31), (is, 33, 35), (an, 36, 38), (actor, 39, 44)] ; « Polish-Russian » → polish, russian (le tiret sépare).
    """
    return [(m.group(0).lower(), m.start(), m.end()) for m in MOT.finditer(texte)]


def etendue_en_jetons(jetons_texte: list[tuple[str, int, int]], debut: int, fin: int) -> tuple[int, int] | None:
    """L'étendue (premier jeton, dernier jeton exclu) qui recouvre les caractères [debut, fin) ; rien si aucun jeton ne la touche.
    Exemple : sur la phrase ci-dessus, (18, 31) → (3, 6) : « june 12 1974 »."""
    indices = [k for k, (_, a, b) in enumerate(jetons_texte) if a < fin and b > debut]
    return (indices[0], indices[-1] + 1) if indices else None


def texte_de_date(base: str) -> str:
    """Une date de l'ingestion sous la forme où le jeu l'écrit : « d:1974-06-12 » → « june 12 1974 » ; « d:1980-06-00 » → « june 1980 » ;
    « d:2003-00-00 » → « 2003 »."""
    annee, mois, jour = base[len(PREFIXE_DATE):].split("-")
    morceaux = []
    if int(mois):
        morceaux.append(NOM_DU_MOIS.get(int(mois), ""))
    if int(jour):
        morceaux.append(str(int(jour)))
    morceaux.append(str(int(annee)))
    return " ".join(m for m in morceaux if m)


def texte_du_mot(m: Mot) -> str:
    """Ce qu'un mot analysé donne à lire au lecteur : un pronom ramené au titre reste le pronom (« he » : c'est ce que le jeu contient) ; une
    date s'écrit en mots (`texte_de_date`) ; un nom fusionné s'écrit par sa base (« jason mewes », la forme écrite ne garde que la tête
    « Mewes ») ; tout autre mot par sa forme écrite en minuscules (« Tangled » plutôt que la base « tangled »)."""
    if m.forme.lower() in PRONOMS and m.base != m.forme.lower():
        return m.forme.lower()
    if est_date(m.base):
        return texte_de_date(m.base)
    if " " in m.base:
        return m.base
    return m.forme.lower() if m.forme else m.base


def jetons_des_mots(mots: list[Mot]) -> tuple[list[str], list[tuple[int, int]]]:
    """La phrase reconstruite depuis les mots analysés : la liste des jetons, et pour chaque mot l'étendue de ses jetons.
    Exemple : [Mewes(base « jason mewes »), born, June(base « d:1974-06-12 »), is] → (["jason", "mewes", "born", "june", "12", "1974", "is"],
    [(0, 2), (2, 3), (3, 6), (6, 7)])."""
    sortie: list[str] = []
    etendues: list[tuple[int, int]] = []
    for m in mots:
        debut = len(sortie)
        sortie.extend(j for j, _, _ in jetons(texte_du_mot(m)))
        etendues.append((debut, len(sortie)))
    return sortie, etendues


# ── l'entrée du lecteur ──

@dataclass
class Entree:
    """Une question posée au lecteur : le titre de l'article et la phrase en jetons, l'étendue du sujet (`None` : le sujet est le titre,
    sous-entendu), l'étendue de l'objet, la classe attendue (à l'entraînement), et un masque facultatif des classes permises (`objet_date` :
    une date ne peut porter qu'une relation de date, et réciproquement)."""
    titre: list[str]
    mots: list[str]
    sujet: tuple[int, int] | None
    objet: tuple[int, int]
    classe: int | None = None
    objet_date: bool | None = None
    infos: dict = field(default_factory=dict)

    def fenetre(self, longueur: int = JETONS_PHRASE_MAX) -> "Entree":
        """La même entrée, la phrase coupée à `longueur` jetons autour des deux entités (les phrases du jeu font 22 mots en moyenne, 1 % en
        font plus de 53 ; une phrase longue est centrée sur le sujet et l'objet)."""
        n = len(self.mots)
        if n <= longueur:
            return self
        bornes = [self.objet[0], self.objet[1]] + ([self.sujet[0], self.sujet[1]] if self.sujet else [])
        a, b = min(bornes), max(bornes)
        marge = max(0, (longueur - (b - a)) // 2)
        debut = max(0, min(a - marge, n - longueur))
        fin = debut + longueur

        def decaler(e: tuple[int, int] | None) -> tuple[int, int] | None:
            if e is None:
                return None
            x, y = max(e[0], debut) - debut, min(e[1], fin) - debut
            return (x, max(y, x + 1)) if x < longueur else (longueur - 1, longueur)

        return Entree(self.titre, self.mots[debut:fin], decaler(self.sujet), decaler(self.objet), self.classe, self.objet_date, self.infos)

    def marques(self) -> tuple[list[str], list[int]]:
        """La suite complète des jetons ([CLS] titre [SEP] phrase) et la marque de chacun.
        Exemple : titre « pervert », phrase « pervert is a film directed by jonathan yudis », sujet (0, 1), objet (6, 8) → les jetons du titre
        marqués TITRE, « pervert » SUJET, « is a film directed by » ENTRE, « jonathan yudis » OBJET."""
        e = self.fenetre()
        titre = e.titre[:JETONS_TITRE_MAX]
        suite = ["[CLS]"] + titre + ["[SEP]"] + e.mots
        marque_titre = MARQUE_TITRE_SUJET if e.sujet is None else MARQUE_TITRE
        marques = [MARQUE_HORS] + [marque_titre] * len(titre) + [MARQUE_HORS] + [MARQUE_HORS] * len(e.mots)
        decalage = 2 + len(titre)
        if e.sujet is not None:
            a, b = e.sujet
            for k in range(a, b):
                marques[decalage + k] = MARQUE_SUJET
            x, y = sorted([e.sujet[1], e.objet[0]]) if e.sujet[0] < e.objet[0] else sorted([e.objet[1], e.sujet[0]])
            for k in range(x, y):
                if marques[decalage + k] == MARQUE_HORS:
                    marques[decalage + k] = MARQUE_ENTRE
        a, b = e.objet
        for k in range(a, b):
            marques[decalage + k] = MARQUE_OBJET
        return suite, marques

    def texte_marque(self) -> str:
        """Le texte pour le modèle ouvert : « titre [SEP] phrase » avec [S] … [/S] autour du sujet (autour du titre s'il est sous-entendu) et
        [O] … [/O] autour de l'objet.
        Exemple : « [S] pervert [/S] [SEP] pervert is a film directed by [O] jonathan yudis [/O] » quand le sujet est le titre sous-entendu."""
        e = self.fenetre()
        mots = list(e.mots)
        inserts: list[tuple[int, int, str]] = [(e.objet[0], 0, "[O]"), (e.objet[1], 1, "[/O]")]
        if e.sujet is not None:
            inserts += [(e.sujet[0], 0, "[S]"), (e.sujet[1], 1, "[/S]")]
        for position, apres, marque in sorted(inserts, key=lambda t: (-t[0], -t[1])):
            mots.insert(position, marque)
        titre = " ".join(e.titre[:JETONS_TITRE_MAX])
        if e.sujet is None:
            titre = f"[S] {titre} [/S]"
        return f"{titre} [SEP] {' '.join(mots)}"


RELATIONS_LIEU = frozenset({"place of birth", "place of death", "place of burial"})
_MOT_DE_LIEU = r"(?:(?:St|Co|Mt|Ft)\.|[A-Z][\w'’\-]*)"
MAILLON_DE_LIEU = re.compile(rf"^,\s*{_MOT_DE_LIEU}(?:\s+(?:{_MOT_DE_LIEU}|of|de|del|upon|on|the|am|an))*")


def fin_de_la_chaine_de_lieux(phrase: str, fin: int, maillons_max: int = 3) -> int:
    """La fin d'un lieu allongée de ses maillons « , Région, Pays » : à l'ingestion, « born in Plainfield, New Jersey » donne UN mot
    `plainfield new jersey` (`entites.fusionner_noms_propres` relie l'apposition), donc le lecteur y voit un seul objet ; à l'entraînement,
    le fait de preuve ne marque que « Plainfield ». Exemple : (« He was born in St Austell, Cornwall, England. », fin de « St Austell ») →
    la fin de « England » ; (« … in Oslo and died in Bergen », fin de « Oslo ») → inchangée."""
    for _ in range(maillons_max):
        m = MAILLON_DE_LIEU.match(phrase[fin:])
        if not m:
            break
        fin += m.end()
    return fin


def entree_du_jeu(ligne: dict, remplacer_sujet_par_le_titre: bool = False) -> Entree | None:
    """Une ligne du jeu de supervision distante → une `Entree` ; rien si l'objet ne tombe sur aucun jeton.

    Exemple : {"phrase": "Pervert! is a 2005 comedy horror film directed by Jonathan Yudis.", "titre_article": "Pervert!", "sujet_mode":
    "explicite", "debut_sujet": 0, "fin_sujet": 7, "debut_objet": 50, "fin_objet": 64, "relation": "director"} → Entree(titre=["pervert"],
    mots=[pervert, is, a, 2005, comedy, horror, film, directed, by, jonathan, yudis], sujet=(0, 1), objet=(9, 11), classe=10).
    Avec `remplacer_sujet_par_le_titre`, les jetons du sujet explicite deviennent ceux de la forme du titre (« jason edward mewes » →
    « jason mewes »), comme `ramener_sujet_au_titre` le fait à l'ingestion.
    """
    jt = jetons(ligne["phrase"])
    fin_objet = ligne["fin_objet"]
    if ligne.get("relation") in RELATIONS_LIEU:
        fin_objet = fin_de_la_chaine_de_lieux(ligne["phrase"], fin_objet)
    objet = etendue_en_jetons(jt, ligne["debut_objet"], fin_objet)
    if objet is None:
        return None
    sujet = None
    if ligne.get("sujet_mode") != "titre" and ligne.get("debut_sujet") is not None:
        sujet = etendue_en_jetons(jt, ligne["debut_sujet"], ligne["fin_sujet"])
        if sujet is None:
            return None
    mots = [j for j, _, _ in jt]
    titre = [j for j, _, _ in jetons(forme_du_titre(ligne["titre_article"]))]
    if remplacer_sujet_par_le_titre and sujet is not None and ligne.get("sujet_mode") == "explicite" and titre:
        a, b = sujet
        if not (objet[0] < b and objet[1] > a):          # jamais quand l'objet chevauche le sujet
            delta = len(titre) - (b - a)
            mots = mots[:a] + titre + mots[b:]
            sujet = (a, a + len(titre))
            if objet[0] >= b:
                objet = (objet[0] + delta, objet[1] + delta)
    relation = ligne.get("relation", AUCUNE)
    classe = INDICE_CLASSE.get(relation)
    return Entree(titre, mots, sujet, objet, classe, relation in RELATIONS_DATE if relation != AUCUNE else None,
                  {"sujet_mode": ligne.get("sujet_mode"), "phrase_de_preuve": ligne.get("phrase_de_preuve")})


def lire_jeu(chemin: Path, limite: int | None = None) -> list[dict]:
    """Les lignes d'un fichier `.jsonl` du jeu de supervision distante."""
    lignes = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            lignes.append(json.loads(ligne))
            if limite and len(lignes) >= limite:
                break
    return lignes


def est_sur(ligne: dict) -> bool:
    """Le sous-ensemble sûr du jeu (§7.4, l'audit) : le sujet écrit en clair dans une phrase de `supporting_facts`. Les positifs y sont justes
    à ≈ 94 % ; un négatif y est pris dans la même phrase qu'un positif sûr."""
    return ligne.get("sujet_mode") == "explicite" and bool(ligne.get("phrase_de_preuve"))


# ── la table des plongements takalaya des mots ──

def hacher(jeton: str) -> int:
    """L'indice d'un jeton dans la table hachée : 1 + crc32 mod (SEAUX − 1) ; 0 est le vide (comme `marcheur.Encodeur.mots`)."""
    return 1 + zlib.crc32(jeton.encode()) % (SEAUX - 1)


class TablePlongements:
    """Les plongements takalaya des mots que le lecteur peut rencontrer : une ligne par mot, la ligne 0 pour les mots inconnus (zéro).

    Construite une fois à l'entraînement (`depuis_la_base`) : pour chaque mot du vocabulaire d'entraînement qui est une notion de la base
    (`base.id(mot)`) et a un plongement (`Plongements.vecteur`), son vecteur ; figée et embarquée dans le fichier du modèle. Exemple : « director »
    → le vecteur de la notion `director` de 2wiki-tout ; « pervert » → aussi (c'est une notion) ; « xyzzy » → la ligne 0.
    """

    def __init__(self, mots: list[str], vecteurs: np.ndarray) -> None:
        self.index = {m: i + 1 for i, m in enumerate(mots)}
        self.mots = mots
        self.vecteurs = np.concatenate([np.zeros((1, vecteurs.shape[1]), np.float16), vecteurs.astype(np.float16)]) if len(mots) \
            else np.zeros((1, DIM_PLONGEMENT), np.float16)

    @classmethod
    def vide(cls) -> "TablePlongements":
        return cls([], np.zeros((0, DIM_PLONGEMENT), np.float16))

    @classmethod
    def depuis_la_base(cls, base, plongements, vocabulaire: list[str]) -> "TablePlongements":
        mots, vecteurs = [], []
        for mot in vocabulaire:
            node_id = base.id(mot)
            v = None if node_id is None else plongements.vecteur(node_id)
            if v is not None:
                mots.append(mot)
                vecteurs.append(np.asarray(v, np.float16))
        return cls(mots, np.stack(vecteurs) if vecteurs else np.zeros((0, DIM_PLONGEMENT), np.float16))

    def indices(self, suite: list[str]) -> list[int]:
        return [self.index.get(j, 0) for j in suite]


# ── les deux modèles ──

def _torch():
    import torch
    return torch


class PetitLecteur:
    """Le petit modèle, à nous : encodeur de phrase entraîné de zéro. Construit par `construire()` (un `nn.Module` torch).

    Entrée : les indices hachés des jetons, les indices dans la table des plongements, les marques, la position ; un jeton = table hachée +
    projection du plongement takalaya + marque + position ; `COUCHES` couches d'attention (pré-normalisation) ; sortie = tête sur [CLS] ⊕
    moyenne du sujet ⊕ moyenne de l'objet → 27 classes. Exemple de taille : 32 768 × 256 (table) + 4 couches (≈ 0,8 M chacune) + tête ≈ 12 M de
    paramètres appris ; la table des plongements (figée) en plus.
    """

    @staticmethod
    def construire(table: TablePlongements, d: int = D, couches: int = COUCHES, tetes: int = TETES, abandon: float = 0.1):
        torch = _torch()
        nn = torch.nn

        class Reseau(nn.Module):
            def __init__(self) -> None:
                super().__init__()
                self.hache = nn.Embedding(SEAUX, d, padding_idx=0)
                self.plongements = nn.Embedding.from_pretrained(torch.tensor(table.vecteurs, dtype=torch.float32), freeze=True, padding_idx=0)
                self.projection = nn.Linear(table.vecteurs.shape[1], d, bias=False)
                self.marques = nn.Embedding(NB_MARQUES, d)
                self.positions = nn.Embedding(JETONS_MAX, d)
                self.norme = nn.LayerNorm(d)
                self.abandon = nn.Dropout(abandon)
                couche = nn.TransformerEncoderLayer(d, tetes, dim_feedforward=4 * d, dropout=abandon, batch_first=True, norm_first=True,
                                                    activation="gelu")
                self.encodeur = nn.TransformerEncoder(couche, couches, enable_nested_tensor=False)
                self.norme_finale = nn.LayerNorm(d)
                self.tete = nn.Sequential(nn.Linear(3 * d, d), nn.GELU(), nn.Dropout(abandon), nn.Linear(d, len(CLASSES)))

            def forward(self, haches, plong, marques, vide):
                """`haches`, `plong`, `marques` : [lot, longueur] ; `vide` : [lot, longueur] booléen, vrai sur le remplissage."""
                positions = torch.arange(haches.shape[1], device=haches.device).unsqueeze(0)
                x = self.hache(haches) + self.projection(self.plongements(plong)) + self.marques(marques) + self.positions(positions)
                x = self.abandon(self.norme(x))
                h = self.norme_finale(self.encodeur(x, src_key_padding_mask=vide))
                sujet = ((marques == MARQUE_SUJET) | (marques == MARQUE_TITRE_SUJET)).unsqueeze(-1).to(h.dtype)
                objet = (marques == MARQUE_OBJET).unsqueeze(-1).to(h.dtype)
                moy_s = (h * sujet).sum(1) / sujet.sum(1).clamp(min=1)
                moy_o = (h * objet).sum(1) / objet.sum(1).clamp(min=1)
                return self.tete(torch.cat([h[:, 0], moy_s, moy_o], dim=-1))

        return Reseau()

    @staticmethod
    def tableaux(entrees: list[Entree], table: TablePlongements) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Les entrées en tableaux rectangulaires (haches, plongements, marques, vide), remplis de 0 à droite."""
        suites = [e.marques() for e in entrees]
        longueur = max(len(s) for s, _ in suites)
        haches = np.zeros((len(entrees), longueur), np.int64)
        plong = np.zeros((len(entrees), longueur), np.int64)
        marques = np.zeros((len(entrees), longueur), np.int64)
        vide = np.ones((len(entrees), longueur), bool)
        for i, (suite, m) in enumerate(suites):
            n = len(suite)
            haches[i, :n] = [hacher(j) for j in suite]
            plong[i, :n] = table.indices(suite)
            marques[i, :n] = m
            vide[i, :n] = False
        return haches, plong, marques, vide


class LecteurOuvert:
    """Le modèle ouvert : MiniLM (`MODELE_OUVERT`) + tête sur [CLS] ⊕ h([S]) ⊕ h([O]). Les quatre jetons spéciaux sont ajoutés au tokenizer."""

    @staticmethod
    def construire(nom: str = MODELE_OUVERT, abandon: float = 0.1):
        torch = _torch()
        nn = torch.nn
        from transformers import AutoModel, AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(nom)
        tokenizer.add_special_tokens({"additional_special_tokens": JETONS_SPECIAUX})
        encodeur = AutoModel.from_pretrained(nom)
        encodeur.resize_token_embeddings(len(tokenizer))
        d = encodeur.config.hidden_size
        id_s, id_o = tokenizer.convert_tokens_to_ids("[S]"), tokenizer.convert_tokens_to_ids("[O]")

        class Reseau(nn.Module):
            def __init__(self) -> None:
                super().__init__()
                self.encodeur = encodeur
                self.tete = nn.Sequential(nn.Dropout(abandon), nn.Linear(3 * d, d), nn.GELU(), nn.Dropout(abandon), nn.Linear(d, len(CLASSES)))

            def forward(self, ids, attention):
                h = self.encodeur(input_ids=ids, attention_mask=attention).last_hidden_state
                def premier(marque):
                    est = (ids == marque)
                    # la position du premier jeton `marque` (ou 0 s'il a été coupé)
                    pos = torch.where(est.any(1), est.float().argmax(1), torch.zeros_like(ids[:, 0]))
                    return h[torch.arange(h.shape[0], device=h.device), pos]
                return self.tete(torch.cat([h[:, 0], premier(id_s), premier(id_o)], dim=-1))

        return Reseau(), tokenizer

    @staticmethod
    def tableaux(entrees: list[Entree], tokenizer, longueur_max: int = 128):
        lot = tokenizer([e.texte_marque() for e in entrees], padding=True, truncation=True, max_length=longueur_max, return_tensors="pt")
        return lot["input_ids"], lot["attention_mask"]


# ── le lecteur prêt à l'emploi ──

class Lecteur:
    """Un modèle entraîné, chargé depuis son fichier, qui prédit par lots.

    `predire(entrees)` rend pour chaque entrée (relation, confiance) : la relation la plus probable parmi les classes permises (les relations
    de date pour une date, les autres sinon, quand `objet_date` est renseigné) et sa probabilité. `lire(entrees)` applique les seuils par
    relation (`seuils`, calés sur la validation pour une précision ≥ 90 %) et rend la relation ou `AUCUNE`.
    Exemple : `Lecteur.charger(CHEMIN_MODELE_DEFAUT).lire([entree])` → ["director"].
    """

    def __init__(self, reseau, genre: str, table: TablePlongements | None, tokenizer, seuils: dict[str, float], appareil: str, infos: dict) -> None:
        self.reseau = reseau
        self.genre = genre
        self.table = table
        self.tokenizer = tokenizer
        self.seuils = seuils
        self.appareil = appareil
        self.infos = infos

    @classmethod
    def charger(cls, chemin: Path | str = CHEMIN_MODELE_DEFAUT, appareil: str | None = None) -> "Lecteur":
        torch = _torch()
        chemin = Path(chemin)
        appareil = appareil or os.environ.get("CORTEX_LECTEUR_APPAREIL") or ("cuda" if torch.cuda.is_available() else "cpu")
        sauve = torch.load(chemin, map_location="cpu", weights_only=False)
        if sauve["genre"] == "petit":
            # `table_vecteurs` est `TablePlongements.vecteurs`, ligne 0 (le vide) comprise : le constructeur la remet
            table = TablePlongements(sauve["table_mots"], np.asarray(sauve["table_vecteurs"], np.float16)[1:])
            reseau = PetitLecteur.construire(table, **sauve.get("config", {}))
            tokenizer = None
        else:
            table = None
            reseau, tokenizer = LecteurOuvert.construire(sauve.get("nom_modele", MODELE_OUVERT))
        reseau.load_state_dict(sauve["etat"])
        reseau.to(appareil).eval()
        return cls(reseau, sauve["genre"], table, tokenizer, sauve.get("seuils", {}), appareil, sauve.get("infos", {}))

    def logits(self, entrees: list[Entree], lot: int = 512):
        """Les logits [n, 27] de toutes les entrées, par lots, sans gradient."""
        torch = _torch()
        sorties = []
        with torch.no_grad():
            for debut in range(0, len(entrees), lot):
                morceau = entrees[debut:debut + lot]
                if self.genre == "petit":
                    tableaux = [torch.as_tensor(t).to(self.appareil) for t in PetitLecteur.tableaux(morceau, self.table)]
                else:
                    tableaux = [t.to(self.appareil) for t in LecteurOuvert.tableaux(morceau, self.tokenizer)]
                with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil.startswith("cuda")):
                    sorties.append(self.reseau(*tableaux).float().cpu())
        return torch.cat(sorties) if sorties else torch.zeros((0, len(CLASSES)))

    def probabilites(self, entrees: list[Entree], lot: int = 512) -> np.ndarray:
        """Les probabilités [n, 27], les classes non permises à zéro (`masque_classes`)."""
        torch = _torch()
        if not entrees:
            return np.zeros((0, len(CLASSES)), np.float32)
        logits = self.logits(entrees, lot)
        masque = torch.as_tensor(np.stack([masque_classes(e.objet_date) for e in entrees]))
        logits = logits.masked_fill(~masque, -1e9)
        return torch.softmax(logits, dim=-1).numpy()

    def probabilites_des_tableaux(self, tableaux: tuple[np.ndarray, ...], masques: np.ndarray, lot: int = 512) -> np.ndarray:
        """Les probabilités depuis les tableaux du petit modèle déjà construits (`PetitLecteur.tableaux`, calculés dans l'ouvrier qui demande :
        le serveur n'a plus que le passage dans le réseau à faire) et les masques de classes [n, 27]."""
        torch = _torch()
        n = tableaux[0].shape[0]
        if n == 0:
            return np.zeros((0, len(CLASSES)), np.float32)
        sorties = []
        with torch.no_grad():
            for debut in range(0, n, lot):
                morceau = [torch.as_tensor(t[debut:debut + lot]).to(self.appareil) for t in tableaux]
                with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil.startswith("cuda")):
                    sorties.append(self.reseau(*morceau).float().cpu())
        logits = torch.cat(sorties).masked_fill(~torch.as_tensor(masques), -1e9)
        return torch.softmax(logits, dim=-1).numpy()

    def predire(self, entrees: list[Entree], lot: int = 512) -> list[tuple[str, float]]:
        p = self.probabilites(entrees, lot)
        return [(CLASSES[int(k)], float(p[i, k])) for i, k in enumerate(p.argmax(1))]

    def lire_les_probabilites(self, p: np.ndarray) -> list[tuple[str, float]]:
        """La relation retenue (ou `AUCUNE`) après les seuils par relation, avec la confiance, pour chaque ligne de `p`."""
        sortie = []
        for i, k in enumerate(p.argmax(1)):
            relation, confiance = CLASSES[int(k)], float(p[i, k])
            if relation != AUCUNE and confiance < self.seuils.get(relation, 2.0):
                relation = AUCUNE
            sortie.append((relation, confiance))
        return sortie

    def lire(self, entrees: list[Entree], lot: int = 512) -> list[tuple[str, float]]:
        """La relation retenue (ou `AUCUNE`) après les seuils, avec la confiance."""
        return self.lire_les_probabilites(self.probabilites(entrees, lot))


def masque_classes(objet_date: bool | None) -> np.ndarray:
    """Les classes permises : toutes si on ne sait pas ; « aucune » + les relations de date pour une date ; « aucune » + les autres sinon."""
    masque = np.ones(len(CLASSES), bool)
    if objet_date is None:
        return masque
    for i, c in enumerate(CLASSES):
        if c != AUCUNE and (c in RELATIONS_DATE) != objet_date:
            masque[i] = False
    return masque


# ── les candidats d'une phrase analysée (côté ingestion) ──

RELATIONS_SUJET = frozenset({"nsubj", "nsubjpass", "ROOT", "appos", "attr"})
PAIRES_MAX_PAR_PHRASE = 60


def phrases_du_paragraphe(mots: list[Mot]) -> list[tuple[int, int]]:
    """Les phrases d'un paragraphe analysé, par plages de positions [debut, fin) : une phrase = les mots qui remontent à la même racine
    (`gouverneur == -1`). Exemple : [the, film, be(ROOT), good, he, die(ROOT)] → [(0, 4), (4, 6)]."""
    n = len(mots)
    racines = [0] * n
    for i in range(n):
        j, vus = i, set()
        while 0 <= mots[j].gouverneur < n and j not in vus:
            vus.add(j)
            j = mots[j].gouverneur
        racines[i] = j
    plages: list[tuple[int, int]] = []
    debut = 0
    for i in range(1, n + 1):
        if i == n or racines[i] != racines[debut]:
            plages.append((debut, i))
            debut = i
    return plages


def phrases_recollees(mots: list[Mot]) -> list[tuple[int, int]]:
    """Les phrases du paragraphe (`phrases_du_paragraphe`), une phrase coupée par l'analyse étant recollée à la précédente : une « phrase »
    dont la précédente finit par un mot à tiret final (« black- ») n'en est pas une (les formes de l'analyse sont en minuscules : la casse
    du premier mot ne dit rien).

    Exemple : 2Wiki écrit « The House on 92nd Street is a 1945 black- and- white American spy film directed by Henry Hathaway. » ; spaCy
    coupe après « black- » : [the house on 92nd street is a 1945 black and] [white american spy film directed by henry hathaway] — la
    seconde n'a pas de sujet, et « Henry Hathaway » n'était le candidat d'aucune paire (le banc du 26 octobre 2026 comptait le fait « écrit
    faux » : seuls les réalisateurs lus ailleurs étaient écrits). Recollées, la paire (the house on 92nd street, henry hathaway) existe.
    """
    plages: list[tuple[int, int]] = []
    for debut, fin in phrases_du_paragraphe(mots):
        if plages and (mots[plages[-1][1] - 1].forme or "").endswith(("-", "–")):
            plages[-1] = (plages[-1][0], fin)
        else:
            plages.append((debut, fin))
    return plages


def est_groupe_nomme(m: Mot) -> bool:
    """Un groupe nominal connu fusionné qui a l'air d'un nom (« University of Oxford » → base « university oxford », forme « University ») :
    plusieurs mots dans la base et une majuscule à la forme écrite."""
    return m.categorie == "NOUN" and " " in m.base and bool(m.forme) and m.forme[:1].isupper() and not est_date(m.base)


def candidats(mots: list[Mot], titre: str | None, adjectifs_pays: dict[str, str] | None = None) -> list[Entree]:
    """Les paires (sujet, objet) d'un paragraphe analysé à soumettre au lecteur, une `Entree` chacune, phrase par phrase.

    Le sujet : une mention du titre (base égale à la forme du titre : le pronom ramené, le sujet ramené, le titre fusionné), ou un nom propre
    (ou un groupe nommé) sujet de sa proposition (`RELATIONS_SUJET`) ; dans la première phrase sans mention du titre, le titre sous-entendu (`sujet=None`). L'objet :
    un nom propre, une date, un groupe nommé (`est_groupe_nomme`), un adjectif de nationalité (`adjectifs_pays` : « american » → « united
    states »), autre que le sujet. Au plus `PAIRES_MAX_PAR_PHRASE` paires par phrase. `infos` porte les positions des deux mots et la
    nature de l'objet, pour l'écriture.
    Exemple : [Mewes(base jason mewes, nsubj), born, June(d:1974-06-12), is, an, American(ADJ), actor] avec le titre « Jason Mewes » →
    2 entrées : (jason mewes → d:1974-06-12, date) et (jason mewes → american, pays).
    """
    adjectifs_pays = adjectifs_pays or {}
    forme = forme_du_titre(titre) if titre else ""
    jetons_tous, etendues = jetons_des_mots(mots)
    titre_jetons = [j for j, _, _ in jetons(forme)] if forme else []
    sortie: list[Entree] = []
    for numero, (debut, fin) in enumerate(phrases_recollees(mots)):
        if not any(mots[k].est_notion() for k in range(debut, fin)):
            continue
        base_jetons = etendues[debut][0]
        fin_jetons = etendues[fin - 1][1]
        phrase = jetons_tous[base_jetons:fin_jetons]
        if not phrase:
            continue

        def etendue(k: int) -> tuple[int, int]:
            a, b = etendues[k]
            return (a - base_jetons, max(b, a + 1) - base_jetons)

        sujets: list[int | None] = []
        mention_titre = False
        for k in range(debut, fin):
            m = mots[k]
            if forme and m.base == forme:
                mention_titre = True
                if k not in sujets:
                    sujets.append(k)
            elif (m.categorie == "PROPN" or est_groupe_nomme(m)) and m.relation in RELATIONS_SUJET and not est_date(m.base) \
                    and k not in sujets and etendues[k][1] > etendues[k][0]:
                sujets.append(k)
        if forme and not mention_titre and numero == 0:
            sujets.append(None)
        if not sujets:
            continue
        objets: list[tuple[int, str]] = []
        for k in range(debut, fin):
            m = mots[k]
            if est_date(m.base):
                objets.append((k, "date"))
            elif m.categorie == "PROPN":
                objets.append((k, "nom"))
            elif est_groupe_nomme(m):
                objets.append((k, "groupe"))
            elif m.categorie == "ADJ" and m.base in adjectifs_pays:
                objets.append((k, "pays"))
        paires = 0
        for s in sujets:
            base_sujet = forme if s is None else mots[s].base
            for o, nature in objets:
                if o == s or mots[o].base == base_sujet or paires >= PAIRES_MAX_PAR_PHRASE:
                    continue
                if etendues[o][1] == etendues[o][0]:
                    continue
                paires += 1
                sortie.append(Entree(titre_jetons, phrase, None if s is None else etendue(s), etendue(o), None, nature == "date",
                                     {"sujet": base_sujet, "objet": mots[o].base, "nature": nature, "position_objet": o,
                                      "position_sujet": s, "phrase": numero}))
    return sortie


def cle_entree(e: Entree) -> str:
    """L'empreinte d'une entrée : ce qui la rend unique pour le lecteur (titre, phrase en jetons, étendues du sujet et de l'objet).

    À quoi ça sert : la passe de lecture (`passe_lecteur.py`) prédit les entrées hors de l'ingestion et les écrit avec cette empreinte ; la
    règle (`regles/lecteur_appris.py`) recalcule les candidats du paragraphe pendant l'ingestion et retrouve chaque prédiction par elle, sans
    dépendre de l'ordre ni du nombre d'appels.
    Exemple : titre [pervert], phrase [pervert, is, a, 2005, …, directed, by, jonathan, yudis], sujet (0, 1), objet (9, 11) → « 3f1c…» (16
    caractères hexadécimaux) ; la même phrase avec l'objet (3, 4) (la date) a une autre empreinte.
    Ce qu'elle fait : blake2b de 8 octets sur le texte « titre \x1f phrase \x1f sujet \x1f objet ».
    """
    import hashlib
    texte = "\x1f".join([" ".join(e.titre), " ".join(e.mots), "-" if e.sujet is None else f"{e.sujet[0]},{e.sujet[1]}",
                          f"{e.objet[0]},{e.objet[1]}"])
    return hashlib.blake2b(texte.encode("utf-8"), digest_size=8).hexdigest()

