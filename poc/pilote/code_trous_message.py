"""P3-c, levier 3 (3 novembre 2026) : les mots du message de commit donnés au pilote de trous.

À quoi ça sert : sur un vrai commit, le bon endroit donné, le pilote de trous de P3-b (`code_trous_commits`) produit 127 des 6 941 valeurs
neuves de Cortex et 52 des 2 651 de CommitPackFT. Ce qui manque est la VALEUR : une chaîne, un attribut, un nom neuf, que ni la portée ni
la copie ne contiennent. Le pilote de trous ne lit pas le message du commit ; or le message écrit parfois la valeur. Cas réel (CommitPackFT,
`wafer/sponsors/views.py`, message « Use order in all sponsors view query ») : `order_by('packages', 'id')` devient
`order_by('packages', 'order', 'id')`. Le pilote pose la bonne forme (un `littéral {str}`) mais n'écrit aucun texte : `'order'` n'est ni
un nom visible ni dans un candidat de copie. Le mot `order` est dans le message.

**Les candidats du message** (`CandidatsDuMessage`) : des textes fabriqués depuis le message, chacun avec un score.
- noms (feuille `nom` d'un `nom` ou d'un `attribut`, `alias`…) : les identifiants écrits tels quels (`load_config`, `getConfig`, entre
  accents graves), les mots tels qu'écrits (casse gardée, accents retirés), en minuscules, et deux ou trois mots consécutifs joints dans
  le style du fichier (`retry_timeout` ou `retryTimeout`) ;
- chaînes (feuille `texte` d'un `littéral {str}`) : les segments entre guillemets du message, puis les mots tels qu'écrits (accents gardés),
  entourés des guillemets majoritaires du fichier d'avant (`'order'`) ;
- nombres (`littéral {int|float}`) : les nombres écrits dans le message.
Le score décroît avec la place dans le message ; un identifiant ou un segment entre guillemets passe devant un mot.

**Trois façons de les donner au pilote, sans le réentraîner** (le réseau est celui de P3-b, inchangé) :
- **M1, la feuille pointée favorisée** (pas 2) : quand le réseau choisit une feuille parmi les noms visibles, un candidat dont le nom est
  un candidat du message reçoit un bonus λ sur sa log-probabilité. Le réseau ne voit pas le message : c'est une information neuve pour
  lui (la leçon de G2b : un tuteur n'aide que s'il apporte ce que le réseau ne voit pas).
- **M2, la feuille vide remplie** (après le pas 3) : une feuille que le pilote laisse vide (⟨ailleurs⟩ puis ⟨texte⟩ : il faudrait écrire
  des lettres) reçoit le premier candidat du message de sa sorte qui n'est pas déjà écrit dans le trou. Une feuille vide est fausse de
  toute façon : la règle ne peut que gagner.
- **M3, les chaînes du message posées comme littéraux du fichier** : avant le pas 2, les chaînes du message entrent dans le calque comme
  les littéraux du fichier (pseudo-nœuds de genre 4, arête `visible:littéral`), au plus près du trou : le réseau peut les pointer.

La mesure (`python -m pilote.code_trous_message --source commitpackft|cortex --split dev,test`) reprend le protocole de
`code_trous_commits` (mêmes trous, même juge) et compte, par variante, les valeurs neuves produites à leur place et les trous entièrement
produits.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import json
import keyword
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.code_trous_formes import MESURES  # noqa: E402

RE_MOT = re.compile(r"[A-Za-zÀ-ÿ_][A-Za-zÀ-ÿ0-9_]*")
RE_NOMBRE = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])")
RE_VERSION = re.compile(r"v?\d+(?:\.\d+)+(?:[.\-]?(?:dev|a|b|rc|post)\d*)?")
RE_JETON_COMPOSE = re.compile(r"(?<![\w-])-{0,2}[A-Za-z0-9_][A-Za-z0-9_.\-/]*[A-Za-z0-9_]")     # un jeton avec ses séparateurs : `fuel-download`, `0.2.1`, `--parts-max`
SEPARATEURS = "/._-:"
RE_GUILLEMETS = re.compile(r"[\"'`«“]([^\"'`»”\n]{1,60})[\"'`»”]")
MOTS_VIDES = {"the", "a", "an", "of", "to", "and", "or", "for", "in", "on", "is", "be", "this", "that", "with", "if", "it", "as", "by",
              "from", "le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en", "à", "au", "aux", "pour", "par", "sur",
              "dans", "qui", "que", "est", "not", "no", "use", "add", "fix", "remove", "update", "change", "make", "set", "get",
              "rename", "renamed", "store", "move", "allow", "ensure", "handle", "improve", "refactor", "cleanup", "clean", "bump", "avoid",
              "implement", "create", "delete", "all", "some", "any", "more", "less", "now", "when", "then", "also", "only", "into", "via",
              "after", "before", "instead", "using", "used", "should", "can", "will", "don", "vs", "fixed", "added", "removed", "updated",
              "changed", "uses", "adds", "fixes", "removes", "updates", "changes", "ajout", "ajoute", "corrige", "retire", "mesure"}
MOTIFS_VIDES_RENOMMAGE = {"the", "a", "an", "it", "this", "that", "them", "use", "to", "of", "and", "or", "in", "on"}
MOTS_MAX = 12                      # mots du message gardés (les premiers)
SORTES_DE_FEUILLE = ("nom", "chaîne", "nombre")
_JETON = r"[`'\"]?([A-Za-zÀ-ÿ_][\w.]*)[`'\"]?"
MOTIFS_DE_RENOMMAGE = (            # (motif, groupe de l'ancien nom, groupe du nouveau)
    (re.compile(r"\b(?:rename[sd]?|change[sd]?|replace[sd]?|switch(?:ed)?|renomm\w*|remplac\w*)\s+(?:the\s+|a\s+|le\s+|la\s+|les\s+)?"
                + _JETON + r"(?:\s+(?:argument|variable|parameter|param|field|attribute|method|function|class|key|option|column))?"
                + r"\s+(?:to|->|→|into|with|by|en|par)\s+" + _JETON, re.I), 1, 2),
    (re.compile(_JETON + r"\s+(?:instead\s+of|rather\s+than|au\s+lieu\s+de)\s+(?:just\s+|the\s+|a\s+|an\s+)?" + _JETON, re.I), 2, 1),
    (re.compile(_JETON + r"\s*(?:->|→|=>)\s*" + _JETON), 1, 2),
)


def sans_accents(mot: str) -> str:
    """`modèle` → `modele` (un identifiant de Cortex s'écrit sans accents)."""
    return "".join(c for c in unicodedata.normalize("NFKD", mot) if not unicodedata.combining(c))


def decouper(nom: str) -> list[str]:
    """Les mots d'un identifiant en minuscules. Exemple : `getConfigFile` → [get, config, file] ; `charger_base` → [charger, base]."""
    morceaux = []
    for p in nom.strip("_").split("_"):
        morceaux += [m.lower() for m in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-zà-ÿ]+|[A-Z]+|\d+", p)]
    return [m for m in morceaux if m]


def style_du_fichier(texte: str) -> tuple[str, str]:
    """(style des noms, guillemet) du fichier d'avant : « serpent » (`charger_base`) ou « chameau » (`chargerBase`) selon les identifiants
    majoritaires ; `'` ou `"` selon les chaînes majoritaires. Exemple : un fichier Django → (« serpent », `'`)."""
    ids = RE_MOT.findall(texte[:200_000])
    chameau = sum(1 for n in ids if re.search(r"[a-z][A-Z]", n) and "_" not in n.strip("_"))
    serpent = sum(1 for n in ids if "_" in n.strip("_"))
    simples = len(re.findall(r"(?<![\w\"'])'[^'\n]{0,40}'", texte[:200_000]))
    doubles = len(re.findall(r'(?<![\w"\'])"[^"\n]{0,40}"', texte[:200_000]))
    return ("chameau" if chameau > serpent else "serpent"), ("'" if simples >= doubles else '"')


def joindre(mots: list[str], style: str) -> str:
    """Des mots en un identifiant du style du fichier. Exemple : [retry, timeout] → `retry_timeout` (serpent), `retryTimeout` (chameau)."""
    if style == "chameau":
        return mots[0] + "".join(m.capitalize() for m in mots[1:])
    return "_".join(mots)


class CandidatsDuMessage:
    """Les textes fabriqués depuis le message d'un commit, par sorte de feuille (« nom », « chaîne », « nombre »), chacun avec un score
    (voir l'en-tête du module).

    Exemple : message « Use order in all sponsors view query », fichier serpent à guillemets simples →
    noms {order: 1,5, sponsors: 1,4, view: 1,4, query: 1,3, order_sponsors: 0,75…} ; chaînes {'order': 1,5, 'all': …} ; nombres {}.
    Ce qu'elle fait : lit la première ligne puis le reste ; retire les mots vides (`the`, `de`, `use`, `fix`…) des mots seuls, pas des
    segments entre guillemets ; garde les `MOTS_MAX` premiers mots."""

    def __init__(self, message: str, texte_avant: str = ""):
        self.style, self.guillemet = style_du_fichier(texte_avant)
        message = message or ""
        premiere, _, reste = message.strip().partition("\n")
        par_sorte: dict[str, dict[str, float]] = {s: {} for s in SORTES_DE_FEUILLE}

        def ajouter(sorte: str, texte: str, score: float) -> None:
            if not texte:
                return
            d = par_sorte[sorte]
            d[texte] = max(d.get(texte, 0.0), score)

        guillemets = [m.strip() for m in RE_GUILLEMETS.findall(message)]
        for k, seg in enumerate(guillemets[:6]):
            ajouter("chaîne", self.citer(seg), 3.0 - 0.1 * k)
            for x in RE_MOT.findall(seg):
                xs = sans_accents(x)
                if xs.isidentifier() and not keyword.iskeyword(xs):
                    ajouter("nom", xs, 3.0 - 0.1 * k)
        mots_bruts: list[str] = []
        for bloc in (premiere, reste):
            for x in RE_MOT.findall(bloc):
                mots_bruts.append(x)
        # les identifiants écrits tels quels (`load_config`, `getConfig`)
        for x in mots_bruts:
            xs = sans_accents(x)
            if ("_" in xs.strip("_") or re.search(r"[a-z][A-Z]", xs)) and xs.isidentifier():
                ajouter("nom", xs, 3.0)
        # les mots seuls, puis joints
        mots, vus = [], set()
        for x in mots_bruts:
            if x.lower() in MOTS_VIDES or len(x) < 2 or x.lower() in vus:
                continue
            vus.add(x.lower())
            mots.append(x)
        mots = mots[:MOTS_MAX]
        for k, x in enumerate(mots):
            rang = 1.0 - 0.05 * k
            xs = sans_accents(x)
            if xs.isidentifier() and not keyword.iskeyword(xs):
                ajouter("nom", xs, 1.5 * rang)
                if x[:1].isupper() and x[1:].islower():            # une majuscule de début de phrase
                    ajouter("nom", xs.lower(), 1.45 * rang)
            ajouter("chaîne", self.citer(x), 1.5 * rang)
            if x[:1].isupper() and x[1:].islower():
                ajouter("chaîne", self.citer(x.lower()), 1.45 * rang)
        decoupes = [w for x in mots for w in decouper(sans_accents(x)) if w not in MOTS_VIDES]
        for k in range(len(decoupes)):
            rang = 1.0 - 0.05 * k
            if k + 1 < len(decoupes):
                ajouter("nom", joindre(decoupes[k:k + 2], self.style), 0.75 * rang)
            if k + 2 < len(decoupes):
                ajouter("nom", joindre(decoupes[k:k + 3], self.style), 0.5 * rang)
        for k, n in enumerate(RE_NOMBRE.findall(message)[:6]):
            ajouter("nombre", n, 2.0 - 0.1 * k)
            ajouter("chaîne", self.citer(n), 1.0 - 0.1 * k)
        # les jetons composés du message (`fuel-download`, `0.2.1`, `bin/x`) : une chaîne telle quelle ; une version passe en tête
        self.jetons_composes: list[str] = []
        for x in RE_JETON_COMPOSE.findall(message):
            if x not in self.jetons_composes and (len(x) > 1):
                self.jetons_composes.append(x)
        self.jetons_composes = self.jetons_composes[:MOTS_MAX]
        for k, x in enumerate(self.jetons_composes):
            if RE_VERSION.fullmatch(x):
                ajouter("chaîne", self.citer(x), 3.0 - 0.1 * k)
            elif any(c in x for c in "-./"):
                ajouter("chaîne", self.citer(x), 0.9 - 0.02 * k)
        # les renommages écrits dans le message (« Rename column -> col », « Use shutil instead of os.rename ») : le nouveau nom passe en
        # tête, l'ancien sort des candidats (M4 le remplace là où le pilote l'a écrit)
        self.renommages: list[tuple[str, str]] = []
        for motif, ga, gn in MOTIFS_DE_RENOMMAGE:
            for m in motif.finditer(premiere):
                ancien, nouveau = m.group(ga).strip("."), m.group(gn).strip(".")
                if ancien and nouveau and ancien != nouveau and ancien.lower() not in MOTIFS_VIDES_RENOMMAGE \
                        and nouveau.lower() not in MOTIFS_VIDES_RENOMMAGE and (ancien, nouveau) not in self.renommages:
                    self.renommages.append((ancien, nouveau))
        for ancien, nouveau in self.renommages:
            for a_, n_ in ((ancien, nouveau), (ancien.split(".")[0], nouveau.split(".")[0])):
                for so in ("nom", "chaîne"):
                    d = par_sorte[so]
                    for x in (a_, self.citer(a_)):
                        d.pop(x, None)
                ajouter("nom", sans_accents(n_), 5.0)
                ajouter("chaîne", self.citer(n_), 5.0)
        self.par_sorte = {s: dict(sorted(d.items(), key=lambda p: -p[1])) for s, d in par_sorte.items()}
        self.mots_du_fichier = set(RE_MOT.findall(texte_avant)) if texte_avant else set()
        self.chaines_du_fichier = set(re.findall(r"[\"']([^\"'\n]{1,40})[\"']", texte_avant)) if texte_avant else set()
        premier = RE_MOT.search(premiere)
        self.premier_mot = premier.group(0) if premier else None

    def citer(self, texte: str) -> str:
        g = self.guillemet
        if g in texte:
            g = '"' if g == "'" else "'"
        return f"{g}{texte}{g}"

    def options(self, sorte: str, type_noeud: str | None = None) -> list[tuple[str, float]]:
        """Les candidats d'une sorte, par score décroissant. Pour une feuille vide (M2), deux corrections : un nom déjà écrit dans le
        fichier d'avant compte ×0,6 (s'il était visible, le pilote l'aurait pointé) ; sous un `attribut`, un nom en majuscule (une classe)
        compte ×0,3. Exemple : « Store a timeout value on the TaskWrapper », feuille `self.⟨?⟩` → `timeout` passe devant `TaskWrapper`.
        Pour une chaîne : un mot déjà écrit entre guillemets ailleurs dans le fichier (une clé du vocabulaire du code : `"alias"`, `"pays"`)
        compte ×2 ; le premier mot du message (souvent le composant ou le verbe : « Extracteur, … », « Use … ») ×0,5."""
        d = self.par_sorte.get(sorte, {})
        if sorte == "chaîne" and d:
            sortie = []
            for x, sc in d.items():
                nu = x[1:-1]
                if sc < 5.0 and nu in self.chaines_du_fichier:
                    sc *= 2.0
                if self.premier_mot and nu.lower() == self.premier_mot.lower():
                    sc *= 0.5
                sortie.append((x, sc))
            return sorted(sortie, key=lambda p: -p[1])
        if sorte != "nom" or not d:
            return list(d.items())
        sortie = []
        for x, sc in d.items():
            if x in self.mots_du_fichier and sc < 5.0:
                sc *= 0.6
            if type_noeud == "attribut" and x[:1].isupper():
                sc *= 0.3
            sortie.append((x, sc))
        return sorted(sortie, key=lambda p: -p[1])

    def composes(self, soeurs: list[str]) -> list[tuple[str, float]]:
        """Les chaînes COMPOSÉES d'un morceau des chaînes sœurs et d'un jeton du message : le préfixe commun des sœurs (coupé au dernier
        séparateur `/._-:`) et leur suffixe commun (coupé au premier séparateur), autour de chaque jeton du message. Les sœurs sont les
        chaînes écrites près du trou dans le fichier d'avant (la même liste, le même appel).

        Exemple réel (`setup.py`, « Add fuel-download to installed scripts ») : sœurs `bin/fuel-convert`, `bin/fuel-info` → préfixe `bin/`
        → `'bin/fuel-download'` (score 1,58, juste devant les mots seuls ; une version ou un segment entre guillemets du message passent devant). Rien si les sœurs n'ont ni préfixe ni suffixe commun."""
        soeurs = [s for s in soeurs if s]
        if len(soeurs) < 2:
            return []
        # le plus long préfixe (fini par un séparateur) partagé par au moins deux sœurs ; de même le suffixe (commencé par un séparateur)
        prefixes, suffixes = Counter(), Counter()
        for s in set(soeurs):
            for i, ch in enumerate(s[:-1]):
                if ch in SEPARATEURS:
                    prefixes[s[:i + 1]] += 1
            for i, ch in enumerate(s):
                if ch in SEPARATEURS and i > 0:
                    suffixes[s[i:]] += 1
        pre = sorted((p for p, n in prefixes.items() if n >= 2), key=lambda p: -len(p))[:3] or [""]
        suf = sorted((p for p, n in suffixes.items() if n >= 2), key=lambda p: -len(p))[:2] or [""]
        if pre == [""] and suf == [""]:
            return []

        def coller(a: str, b: str) -> str:
            """`bin/fuel-` + `fuel-download` → `bin/fuel-download` (le recouvrement n'est écrit qu'une fois)."""
            for k in range(min(len(a), len(b)), 1, -1):
                if a.endswith(b[:k]):
                    return a + b[k:]
            return a + b
        sortie, vus = [], set()
        jetons = self.jetons_composes + [m for m in RE_MOT.findall(" ".join(self.jetons_composes)) if m.lower() not in MOTS_VIDES]
        for k, x in enumerate(jetons):
            if x.lower() in MOTS_VIDES or len(x) < 2:
                continue
            for i, p in enumerate(pre):
                for j, s in enumerate(suf):
                    corps = coller(p, x)
                    t = self.citer(corps if not s or corps.endswith(s) else corps + s)
                    if t not in vus:
                        vus.add(t)
                        sortie.append((t, 1.58 - 0.01 * k - 0.1 * (i + j)))
        return sortie

    def noms(self) -> dict[str, float]:
        return self.par_sorte["nom"]

    def chaines(self) -> list[str]:
        return list(self.par_sorte["chaîne"])


def sorte_de_la_feuille(noeud: dict, cle: str) -> str | None:
    """La sorte de candidats du message qui peut remplir une feuille du squelette. Exemple : la feuille `texte` d'un `littéral {sorte: str}`
    → « chaîne » ; `texte` d'un `littéral {int}` → « nombre » ; `nom` d'un `nom` ou d'un `attribut` → « nom » ; un `littéral {bool}` → None."""
    if noeud["type"] == "littéral":
        s = noeud["attributs"].get("sorte")
        if s == "str":
            return "chaîne"
        if s in ("int", "float"):
            return "nombre"
        return None
    if cle in ("nom", "alias", "nom_neuf", "lie", "nom_cherché"):
        return "nom"
    return None


def chaines_soeurs(texte_avant: str, octet: int, fenetre: int = 300) -> list[str]:
    """Les chaînes écrites dans le fichier d'avant à moins de `fenetre` octets de l'octet du trou (les voisines d'une liste, d'un appel).
    Exemple : le trou inséré dans `scripts=['bin/fuel-convert', 'bin/fuel-info']` → [`bin/fuel-convert`, `bin/fuel-info`]."""
    b = texte_avant.encode("utf-8")
    morceau = b[max(0, octet - fenetre):octet + fenetre].decode("utf-8", "ignore")
    return [m[1] for m in re.findall(r"(['\"])([^'\"\n]{1,80})\1", morceau)]


def remplir_les_feuilles_vides(sq: list[dict], cands: CandidatsDuMessage, soeurs: list[str] | None = None) -> int:
    """M2 : chaque feuille vide du squelette (valeur None) reçoit le premier candidat du message de sa sorte qui n'est pas déjà écrit dans
    le trou ; rend le nombre de feuilles remplies. Pour une chaîne, les chaînes composées (`CandidatsDuMessage.composes` sur les `soeurs`)
    entrent dans la liste.

    Exemple : le squelette `littéral {str}` du trou de « Use order in all sponsors view query », feuille vide → `'order'`.
    Ce qu'elle fait : parcourt les feuilles en ordre préfixe ; marque la feuille remplie `voie = "message"`."""
    ecrites = {fe.get("valeur") for n in sq for fe in n["feuilles"] if fe.get("valeur") is not None}
    composes = cands.composes(soeurs or [])
    n_remplies = 0
    for n in sq:
        for fe in n["feuilles"]:
            if fe.get("valeur") is not None:
                continue
            sorte = sorte_de_la_feuille(n, fe["clé"])
            if sorte is None:
                continue
            options = cands.options(sorte, n["type"])
            if sorte == "chaîne" and composes:
                options = options + composes          # les composées après les autres : mesurées, elles coûtent plus qu'elles rapportent (§1.4 du rapport)
            for texte, _ in options:
                if texte not in ecrites:
                    fe["valeur"] = texte
                    fe["voie"] = "message"
                    ecrites.add(texte)
                    n_remplies += 1
                    break
    return n_remplies


def appliquer_les_renommages(sq: list[dict], cands: CandidatsDuMessage) -> int:
    """M4 : un renommage écrit dans le message (« Rename column -> col ») remplace, dans les feuilles écrites par le pilote, l'ancien nom
    par le nouveau (une chaîne `'check'` devient `'passes'` pour « Change 'check' to 'passes' ») ; rend le nombre de feuilles changées.

    Exemple : « Rename paths variable to fnames » ; le pilote pointe le nom visible `paths` → la feuille devient `fnames`.
    Ce qu'elle fait : compare aussi le premier segment d'un nom pointé (`os` pour `os.rename`)."""
    if not cands.renommages:
        return 0
    table = {}
    for ancien, nouveau in cands.renommages:
        paires = [(ancien, nouveau), (ancien.split(".")[0], nouveau.split(".")[0])]
        if ancien[:1].isupper() and nouveau[:1].isupper():            # « an Interface instead of just Source » → `source` → `interface`
            paires.append((ancien.lower(), nouveau.lower()))
        for a_, n_ in paires:
            table.setdefault(a_, sans_accents(n_))
            table.setdefault(cands.citer(a_), cands.citer(n_))
            table.setdefault(f'"{a_}"', f'"{n_}"')
            table.setdefault(f"'{a_}'", f"'{n_}'")
    n_changees = 0
    for n in sq:
        for fe in n["feuilles"]:
            v = fe.get("valeur")
            if v is not None and v in table:
                fe["valeur"] = table[v]
                fe["voie"] = "renommage"
                n_changees += 1
    return n_changees


# ═══════════════════════════════ M1 : la feuille pointée favorisée (installé dans un ouvrier) ═══════════════════════════════

class _Contexte:
    """Ce que le décodeur modifié lit pendant qu'un trou est joué : le calque du pas 2 en cours, les candidats du message, λ."""
    calque = None
    cands: CandidatsDuMessage | None = None
    lam: float = 0.0
    favorisees: int = 0


def installer_m1() -> None:
    """Remplace, dans ce processus, le décodeur de `code_trous_reseau` par un décodeur qui ajoute λ · score du message à la log-probabilité
    d'un candidat de feuille (décision « feuille » du pas 2) dont le nom est un candidat du message, et `jouer_feuilles` par une enveloppe
    qui fait connaître le calque. Le pas 1 et le pas 3 sont inchangés."""
    import pilote.code_trous_mesurer as mes
    import pilote.code_trous_reseau as res
    if getattr(res.Decodeur, "_p3c", False):
        return
    Base = res.Decodeur

    class DecodeurMessage(Base):
        _p3c = True

        def choisir(self, sorte, contexte, noeud, candidats):
            c = _Contexte
            v = getattr(c.calque, "v", None)
            if c.cands is None or c.lam <= 0 or v is None or sorte != v.id("décision:feuille"):
                return super().choisir(sorte, contexte, noeud, candidats)
            s, V = self.scores(sorte, contexte, noeud, candidats)
            s = np.asarray(s, dtype=np.float64)
            logp = s - (np.log(np.sum(np.exp(s - s.max()))) + s.max())
            noms = c.cands.noms()
            bonus = np.zeros_like(logp)
            for j, (ligne, _, _) in enumerate(candidats):
                if ligne is None or ligne < 0:
                    continue
                val = c.calque.noeuds[ligne].valeur
                if val in noms:
                    bonus[j] = c.lam * noms[val]
            k = int(np.argmax(logp + bonus))
            if bonus.any() and k != int(np.argmax(logp)):
                c.favorisees += 1
            self.precedents.append(V[k])          # comme `Decodeur.choisir` : le choix entre dans l'historique du décodeur
            return k

    res.Decodeur = DecodeurMessage
    jouer = mes.jouer_feuilles

    def jouer_feuilles_message(monde, reseau, calque, *a, **kw):
        _Contexte.calque = calque
        return jouer(monde, reseau, calque, *a, **kw)
    mes.jouer_feuilles = jouer_feuilles_message


# ═══════════════════════════════ la mesure sur les commits ═══════════════════════════════

def litteraux_du_message(cands: CandidatsDuMessage, octet: int, max_: int = 12) -> list[list]:
    """M3 : les chaînes du message en entrées de la table des littéraux du fichier ([texte, octet]), posées à l'octet du trou (au plus près :
    `CalqueDeTrou` range les littéraux par distance au trou)."""
    return [[t, octet] for t in cands.chaines()[:max_]]


def _verdict_apres_remplissage(trou: dict, res: dict, sq: list[dict]) -> dict:
    from pilote.code_trous_commits import compter
    from pilote.code_trous_mesurer import verdict
    v = verdict(sq, trou["cible"], bool(res.get("squelette juste")), bool(res.get("squelette strict")))
    r2 = dict(res)
    r2["squelette"] = sq
    r2["verdicts"] = {"modèle": v}
    return compter(trou, r2)


def _ouvrier(args) -> list[dict]:
    source, paquets, chemin_modele, scinde, variante, lam = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous_commits import JeuAvecTables, ajouter_base_cortex, compter, trous_d_un_fichier
    from pilote.code_trous_formes import jouer_trou_formes, monde_p3b
    from pilote.code_trous_reseau import charger_modele
    if variante in ("m1", "m1m3"):
        installer_m1()
    monde = monde_p3b()
    monde.jeu = JeuAvecTables(monde.jeu)
    if source == "cortex":
        ajouter_base_cortex(monde)
    reseau, _ = charger_modele(Path(chemin_modele), "cpu")
    rmax = reseau.config["roles_d_arete"] - 1
    base = "cortex-avant" if source == "cortex" else "commitpackft"
    b = monde.corpus.par_nom[base]
    par_cle = {(f["numero"] if source == "commitpackft" else f["chemin"]): i for i, f in enumerate(b.fichiers)}
    sortie = []
    for p in paquets:
        stats = Counter()
        cle_ = p["numero"] if source == "commitpackft" else f"{p['sha'][:7]}/{p['chemin']}"
        fi = par_cle.get(cle_)
        enreg = {"paquet": cle_, "split": p["split"], "message": p.get("message", "")[:300], "trous": []}
        if fi is None:
            stats["fichier absent de la base"] += 1
            enreg["stats"] = dict(stats)
            sortie.append(enreg)
            continue
        try:
            trous = trous_d_un_fichier(monde, base, fi, p, stats)
        except Exception as e:  # noqa: BLE001
            stats["échec de l'analyse : " + type(e).__name__] += 1
            trous = []
        cands = CandidatsDuMessage(p.get("message", ""), p.get("avant", ""))
        _Contexte.cands, _Contexte.lam = cands, lam
        table0 = monde.jeu.tables.get((base, fi))
        for t in trous:
            r = {"id": t["id"], "nature": t["nature"], "taille": t["trou"]["taille"], "sorte": t["trou"]["sorte"], "avant": t["texte_avant"][:200],
                 "après": t["texte_apres"][:200]}
            if variante in ("m3", "m1m3") and table0 is not None:
                tab = dict(table0)
                tab["littéraux"] = litteraux_du_message(cands, t["trou"]["début"]) + list(table0.get("littéraux", []))
                monde.jeu.tables[(base, fi)] = tab
            try:
                _Contexte.favorisees = 0
                res = jouer_trou_formes(monde, reseau, t, rmax, "cpu", oracle=False, scinde=scinde)
                r["p3b"] = compter(t, res)
                r["p3b"]["écrit"] = [(fe["clé"], fe.get("valeur"), fe.get("voie")) for n in res["squelette"] for fe in n["feuilles"]]
                r["p3b"]["favorisées"] = _Contexte.favorisees
                sq = copy.deepcopy(res["squelette"])
                soeurs = chaines_soeurs(p.get("avant", ""), t["trou"]["début"])
                composes = {x for x, _ in cands.composes(soeurs)}
                r["composés"] = {"candidats": len(composes),
                                 "valeurs couvertes": [v in composes for _, v, _ in t["valeurs"]]}
                n_rempl = remplir_les_feuilles_vides(sq, cands, soeurs)
                n_renom = appliquer_les_renommages(sq, cands)
                r["m2"] = _verdict_apres_remplissage(t, res, sq)
                r["m2"]["remplies"] = n_rempl
                r["m2"]["renommées"] = n_renom
                r["m2"]["écrit"] = [(fe["clé"], fe.get("valeur"), fe.get("voie")) for n in sq for fe in n["feuilles"]]
            except Exception as e:  # noqa: BLE001
                vide = {"erreur": repr(e)[:160], "valeurs": [{"valeur": v, "sorte": s, "à sa place": False, "écrite": False} for _, v, s in t["valeurs"]]}
                r["p3b"], r["m2"] = vide, dict(vide)
            if table0 is not None:
                monde.jeu.tables[(base, fi)] = table0
            enreg["trous"].append(r)
        enreg["stats"] = dict(stats)
        sortie.append(enreg)
    return sortie


def resumer(enregs: list[dict]) -> dict:
    """Le résumé de `code_trous_commits.resumer` pour le pilote seul (« p3b ») et avec la feuille vide remplie (« m2 »), plus le plafond du
    message (valeurs neuves écrites dans un candidat du message, quelle que soit la place)."""
    from pilote.code_trous_commits import resumer as resumer_commits
    s = resumer_commits([{**e, "trous": [{**t, "f4": t["m2"]} for t in e["trous"]]} for e in enregs])
    s["m2"] = s.pop("f4", None)
    plafond, total = Counter(), 0
    for e in enregs:
        cands = CandidatsDuMessage(e["message"])
        tous = {x for so in SORTES_DE_FEUILLE for x, _ in cands.options(so)}
        nus = {x.strip("'\"") for x in tous}
        for t in e["trous"]:
            for v in t["p3b"]["valeurs"]:
                total += 1
                if v["valeur"] in tous or v["valeur"].strip("'\"") in nus:
                    plafond[v["sorte"]] += 1
    s["plafond du message (valeurs écrites parmi les candidats)"] = {"total": sum(plafond.values()), "sur": total, "par sorte": dict(plafond)}
    # les chaînes composées (préfixe / suffixe des sœurs × jeton du message) : combien de valeurs neuves NON produites par le pilote seul elles
    # contiennent, et combien M2 en produit
    comp = Counter()
    for e in enregs:
        for t in e["trous"]:
            couv = t.get("composés", {}).get("valeurs couvertes", [])
            comp["trous avec des chaînes composées"] += int(t.get("composés", {}).get("candidats", 0) > 0)
            for k, v in enumerate(t["p3b"]["valeurs"]):
                if k < len(couv) and couv[k]:
                    comp["valeurs neuves parmi les composées"] += 1
                    if not v["à sa place"]:
                        comp["dont non produites par le pilote seul"] += 1
                        if k < len(t["m2"]["valeurs"]) and t["m2"]["valeurs"][k]["à sa place"]:
                            comp["dont produites par M2"] += 1
    s["chaînes composées"] = dict(comp)
    return s


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--modele", type=Path, default=RACINE_POC / "data" / "modeles" / "pilote-trous-p3b-g2m-300k-s.pt")
    p.add_argument("--source", default="commitpackft", choices=("commitpackft", "cortex"))
    p.add_argument("--split", default="dev")
    p.add_argument("--ops-max", type=int, default=40)
    p.add_argument("--ouvriers", type=int, default=4)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--variante", default="base", choices=("base", "m1", "m3", "m1m3"),
                   help="base : le pilote seul ; m1 : feuilles pointées favorisées ; m3 : chaînes du message en littéraux ; m2 est toujours mesuré en plus")
    p.add_argument("--lambda", dest="lam", type=float, default=1.0)
    p.add_argument("--scinde", action="store_true", default=True)
    p.add_argument("--nom", default=None)
    a = p.parse_args()
    import multiprocessing as mp
    from pilote.code_commits import paquets_de_commitpackft, paquets_de_cortex
    splits = set(a.split.split(","))
    paquets = paquets_de_cortex(splits) if a.source == "cortex" else paquets_de_commitpackft(splits, a.ops_max)
    paquets = [x for x in paquets if x["chemin"].endswith(".py")]
    if a.limite:
        paquets = paquets[: a.limite]
    parts = [paquets[k::a.ouvriers] for k in range(a.ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(a.ouvriers) as pool:
        enregs = [e for m in pool.map(_ouvrier, [(a.source, part, str(a.modele), a.scinde, a.variante, a.lam) for part in parts if part]) for e in m]
    s = resumer(enregs)
    s["secondes"] = round(time.perf_counter() - t0, 1)
    s["modèle"] = str(a.modele)
    s["variante"] = a.variante
    s["lambda"] = a.lam
    nom = a.nom or f"pilote.trous-p3c-message.{a.source}.{a.split.replace(',', '+')}.{a.variante}-l{a.lam:g}.{Path(a.modele).stem}"
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"{nom}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with gzip.open(MESURES / f"{nom}.jsonl.gz", "wt", encoding="utf-8") as f:
        for e in enregs:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
    print(json.dumps({k: v for k, v in s.items() if k != "comptes"}, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
