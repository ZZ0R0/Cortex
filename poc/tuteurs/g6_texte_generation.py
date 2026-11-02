"""Les tuteurs du groupe G6 — texte, génération et dialogue (docs/PLAN-TUTEUR.md §3, cas 6, 7, 8, 9, 10, 11, 12, 13, 20, 21, 22, 25, 26).

De quoi on parle. Un tuteur rend, à un pas de l'écriture d'une réponse ou d'un tour de dialogue, une liste FERMÉE d'options avec un score ;
le réseau (l'interface générative, le modèle d'interaction) choisirait dans cette liste au lieu de produire librement. Exemple (cas 8, le mot
suivant) : faits (Lothar Späth, place of birth, Sigmaringen), phrase commencée « Lothar Späth was born » → options « in » 0,93, « on »
0,02, « . » 0,01… — « Paris » ou « 1950 » ne sont pas dans la liste : ils ne sont dans aucun fait, l'interface ne peut pas les écrire.

Les scores viennent de comptes faits UNE fois sur les données d'entraînement (`construire_tables`, rangés dans
`poc/data/tuteurs/g6_texte_generation/tables.pkl`) : le jeu faits → phrase de l'interface générative (partage train, 527 600 paires du
jeu V2 Wikipédia × Wikidata), le train de 2Wiki (167 454 questions) et les trajectoires de l'oracle du modèle d'interaction sur le train
(`poc/data/jeux/interaction/train.mondeB.jsonl.gz`). Les exemples de mesure viennent des partages test / dev, jamais comptés
(`g6_texte_generation_banc.py`).

Chaque tuteur prend un `contexte` (un dict) et rend une liste d'`Option` ; le dict peut porter ses propres tables (`contexte["tables"]`),
ce que font les tests sur de petits cas fabriqués.
"""

from __future__ import annotations

import gzip
import json
import math
import pickle
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from tuteurs import Option  # noqa: E402

DOSSIER = RACINE_POC / "data" / "tuteurs" / "g6_texte_generation"
CHEMIN_TABLES = DOSSIER / "tables.pkl"
JETON = re.compile(r"\w+|[^\w\s]")
MOIS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
DEBUT, FIN = "<s>", "</s>"

# ───────────────────────────────────────────── outils communs ─────────────────────────────────────────────


def cle(texte: str) -> str:
    """À quoi ça sert : comparer deux écritures d'une même valeur.
    Exemple : « Newcastle United F.C. » → « newcastle united f c ».
    Ce qu'elle fait : minuscules, ponctuation en espaces, espaces simples (le « İ » turc ramené à « I »)."""
    return " ".join(re.sub(r"[^\w\s]", " ", (texte or "").replace("İ", "I").lower()).split())


def jetons(texte: str) -> list[str]:
    """À quoi ça sert : découper une phrase en mots et signes, la même découpe partout dans ce fichier.
    Exemple : « Späth was born in Sigmaringen. » → [Späth, was, born, in, Sigmaringen, .].
    Ce qu'elle fait : un jeton = une suite de lettres ou chiffres, ou un signe seul."""
    return JETON.findall(texte or "")


def lire_entree(entree: str) -> dict:
    """À quoi ça sert : relire l'entrée de l'interface générative (« <q> … <a> … <m> nom <f> S <r> R <o> O … ») en champs.
    Exemple : « <m> nom <f> Lothar Späth <r> place of birth <o> Sigmaringen » → {mention: nom, question: None, reponse: None,
    faits: [(Lothar Späth, place of birth, Sigmaringen)]}.
    Ce qu'elle fait : coupe sur les marques <q>, <a>, <m>, puis <f> / <r> / <o>."""
    sortie = {"question": None, "reponse": None, "mention": None, "faits": []}
    tete, _, reste = entree.partition("<f>")
    m = re.search(r"<q>(.*?)(?=<a>|<m>|$)", tete)
    if m:
        sortie["question"] = m.group(1).strip()
    m = re.search(r"<a>(.*?)(?=<m>|$)", tete)
    if m:
        sortie["reponse"] = m.group(1).strip()
    m = re.search(r"<m>(.*?)$", tete)
    if m:
        sortie["mention"] = m.group(1).strip()
    for morceau in ("<f>" + reste).split("<f>")[1:]:
        s, _, ro = morceau.partition("<r>")
        r, _, o = ro.partition("<o>")
        if s.strip() and r.strip():
            sortie["faits"].append((s.strip(), r.strip(), o.strip()))
    return sortie


def est_date_iso(valeur: str) -> bool:
    """« 1516-06-12 », « 1980-06 », « 2003 » sont des dates ISO tronquées ; « Paris » non."""
    return bool(re.fullmatch(r"-?\d{3,4}(-\d{2}(-\d{2})?)?", valeur or ""))


def sujet_principal(faits) -> str | None:
    """À quoi ça sert : savoir de qui parle la phrase.
    Exemple : [(Meriç, country, Turkey), (Edirne Province, country, Turkey), (Meriç, instance of, town)] → « Meriç ».
    Ce qu'elle fait : un sujet qui n'est l'objet d'aucun fait passe devant (les faits de lieu ajoutés pour situer une valeur ont pour
    sujet cette valeur : [(Johor, located in…, Malaysia), (Tebrau River, country, Malaysia), (Malaysia, contains…, Johor), (Johor,
    country, Malaysia), (Tebrau River, instance of, river)] → « Tebrau River », pas « Johor ») ; puis le plus fréquent ; à égalité, le
    premier écrit."""
    c = Counter(s for s, _, _ in faits)
    objets = {o for _, _, o in faits}
    return max(c, key=lambda s: (s not in objets, c[s], -[f[0] for f in faits].index(s))) if c else None


_GENTILES: dict | None = None


def gentiles() -> dict[str, list[str]]:
    """Les gentilés de Wikidata (« norway » → [« norwegian »]), lus dans `poc/data/jeux/interface/gentiles.json` ; vide s'il manque."""
    global _GENTILES
    if _GENTILES is None:
        chemin = RACINE_POC / "data" / "jeux" / "interface" / "gentiles.json"
        try:
            _GENTILES = json.load(open(chemin, encoding="utf-8"))
        except OSError:
            _GENTILES = {}
    return _GENTILES


def formes_de_valeur(valeur: str) -> list[tuple[str, str]]:
    """À quoi ça sert : les écritures permises d'une valeur d'un fait (cas 26 et cas 8), chacune avec sa sorte.
    Exemple : « 1937-11-16 » → [(16 November 1937, date_longue), (November 16, 1937, date_us), (November 1937, date_mois),
    (1937, année)] ; « The Underground Man (novel) » → [(The Underground Man (novel), copie), (The Underground Man, sans_parenthèse)] ;
    « Norway » → [(Norway, copie), (norwegian, gentilé)].
    Ce qu'elle fait : la copie, puis les réductions sûres (parenthèse finale, partie avant la virgule), les dates écrites en anglais, les
    gentilés ; jamais une traduction ni une paraphrase."""
    if not valeur or valeur == "?":
        return []
    if est_date_iso(valeur):
        morceaux = valeur.lstrip("-").split("-")
        annee = str(int(morceaux[0])) + (" BC" if valeur.startswith("-") else "")
        sortie = []
        if len(morceaux) == 3 and int(morceaux[1]) and int(morceaux[2]):
            mois, jour = MOIS[int(morceaux[1]) - 1], int(morceaux[2])
            sortie += [(f"{jour} {mois} {annee}", "date_longue"), (f"{mois} {jour}, {annee}", "date_us"), (f"{mois} {annee}", "date_mois")]
        elif len(morceaux) >= 2 and int(morceaux[1]):
            sortie.append((f"{MOIS[int(morceaux[1]) - 1]} {annee}", "date_longue"))
        sortie.append((annee, "année" if sortie else "date_longue"))
        return sortie
    sortie = [(valeur, "copie")]
    sans = re.sub(r"\s*\([^)]*\)\s*$", "", valeur).strip()
    if sans and sans != valeur:
        sortie.append((sans, "sans_parenthèse"))
    if "," in sans:
        avant, apres = sans.split(",", 1)
        if avant.strip() and len(apres.split()) <= 3:
            sortie.append((avant.strip(), "avant_virgule"))
    for g in gentiles().get(cle(valeur), [])[:3]:
        sortie.append((g, "gentilé"))
    return sortie


MOTS_OUTILS = frozenset("""
a an the this that these those it its he she him her his hers they them their theirs who whom whose which what where when
is was are were be been being has have had having do does did will would shall should may might can could must
of in on at by for from to into onto with within without as than then also and or but nor both either neither
s t
""".split()) | frozenset(list("()[],.;:-–—'\"’‘“”/&"))


def _mots_admis(relations, question: str | None) -> set[str]:
    """Les mots hors valeurs que l'interface a le droit d'écrire : la liste du filtre de fidélité du jeu et de la relecture
    (`interface_jeu.mots_admis`, `interface_verifier._mots_des_gabarits`), les mots du nom des relations et ceux de la question."""
    try:
        from intellect.interface_jeu import mots_admis
        from intellect.interface_verifier import _mots_des_gabarits
        admis = set(mots_admis(set(relations))) | set(_mots_des_gabarits())
    except Exception:  # pragma: no cover - sans le module de l'interface
        admis = set(MOTS_OUTILS)
    admis |= set(MOTS_OUTILS)
    for r in relations:
        admis |= set(re.findall(r"[a-z]+", r.lower()))
    if question:
        admis |= {w.lower() for w in jetons(question)}
    return admis


class Valeurs:
    """À quoi ça sert : retrouver dans une suite de jetons les valeurs des faits (sujet principal, sujets tiers, objets) — la base de
    presque tous les tuteurs du texte.
    Exemple : faits [(Lothar Späth, place of birth, Sigmaringen)], phrase « Späth was born in Sigmaringen . » → étendues
    [(0, 1, <S>, partie), (4, 5, <O:place of birth>, copie)].
    Ce qu'elle fait : chaque valeur reçoit une classe (<S> le sujet principal, <O:relation> l'objet d'un fait, <T> un sujet tiers) et ses
    formes (`formes_de_valeur`) ; une suite contiguë de ses mots qui commence par une majuscule est une forme « partie » (« Späth »)."""

    def __init__(self, faits, question: str | None = None) -> None:
        self.faits = [tuple(f) for f in faits]
        self.sujet = sujet_principal(self.faits)
        self.classe: dict[str, str] = {}
        if self.sujet:
            self.classe[self.sujet] = "<S>"
        for s, r, o in self.faits:
            if o and o != "?" and o not in self.classe:
                self.classe[o] = f"<O:{r}>"
        for s, _, _ in self.faits:
            self.classe.setdefault(s, "<T>")
        # formes : (jetons en minuscules, valeur, sorte) ; parties : suites contiguës des mots
        self.formes: list[tuple[tuple[str, ...], str, str]] = []
        for v in self.classe:
            vues = set()
            for texte, sorte in formes_de_valeur(v):
                js = tuple(j.lower() for j in jetons(texte))
                if js and js not in vues:
                    vues.add(js)
                    self.formes.append((js, v, sorte))
            if not est_date_iso(v):
                mots = tuple(j.lower() for j in jetons(re.sub(r"\s*\([^)]*\)\s*$", "", v)))
                for i in range(len(mots)):
                    for j in range(i + 1, len(mots) + 1):
                        part = mots[i:j]
                        if part not in vues and not all(m in MOTS_OUTILS for m in part):
                            vues.add(part)
                            self.formes.append((part, v, "partie"))
        self.par_debut: dict[str, list] = defaultdict(list)
        for f in self.formes:
            self.par_debut[f[0][0]].append(f)
        # la plus longue d'abord ; à longueur égale, une forme entière (copie, gentilé…) avant une partie d'un autre nom
        # (« Barbados » est l'objet de country, pas la partie du sujet « Barbados Workers' Union »)
        for liste in self.par_debut.values():
            liste.sort(key=lambda f: (-len(f[0]), f[2] == "partie"))

    def etendues(self, js: list[str]) -> list[tuple[int, int, str, str, str]]:
        """Les valeurs écrites dans la suite de jetons `js` (texte d'origine), de gauche à droite, la plus longue d'abord :
        (début, fin, classe, valeur, sorte). Une forme « partie » doit commencer par une majuscule ou un chiffre."""
        bas = [j.lower() for j in js]
        sortie, i = [], 0
        while i < len(bas):
            trouve = None
            for forme, v, sorte in self.par_debut.get(bas[i], ()):
                n = len(forme)
                if tuple(bas[i:i + n]) == forme and (sorte != "partie" or js[i][:1].isupper() or js[i][:1].isdigit()):
                    trouve = (i, i + n, self.classe[v], v, sorte)
                    break
            if trouve:
                sortie.append(trouve)
                i = trouve[1]
            else:
                i += 1
        return sortie

    def suite_en_cours(self, js: list[str]) -> list[tuple[str, bool]]:
        """À quoi ça sert : le cas 26 dans le cas 8 — quand la phrase s'arrête au milieu d'un nom, le jeton suivant du nom.
        Exemple : faits avec « Edirne Province », phrase « Meriç is a town in Edirne » → [(province, False)].
        Ce qu'elle fait : pour chaque forme, la plus longue fin de `js` qui en est un début strict ; rend (jeton suivant, la fin lue
        n'est faite que de mots-outils)."""
        bas = [j.lower() for j in js]
        sortie = {}
        for forme, v, sorte in self.formes:
            for m in range(min(len(forme) - 1, len(bas)), 0, -1):
                if tuple(bas[-m:]) == forme[:m]:
                    if sorte == "partie" and not (js[-m][:1].isupper() or js[-m][:1].isdigit()):
                        break
                    outils = all(x in MOTS_OUTILS for x in forme[:m])
                    sortie[forme[m]] = sortie.get(forme[m], True) and outils
                    break
        return list(sortie.items())

    def classes(self, js: list[str]) -> list[str]:
        """La suite de jetons où chaque valeur est remplacée par sa classe (les autres jetons en minuscules) : l'histoire que lit le
        modèle de classes du cas 8. Exemple : « Späth was born in Sigmaringen . » → [<S>, was, born, in, <O:place of birth>, .]."""
        sortie, i = [], 0
        for a, z, c, _, _ in self.etendues(js):
            sortie += [j.lower() for j in js[i:a]] + [c]
            i = z
        return sortie + [j.lower() for j in js[i:]]


def charger_jsonl(chemin: Path):
    """Lit un .jsonl ou .jsonl.gz ligne à ligne."""
    ouvrir = gzip.open if str(chemin).endswith(".gz") else open
    with ouvrir(chemin, "rt", encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                yield json.loads(ligne)


# ───────────────────────────────────────────── les tables (comptes) ─────────────────────────────────────────────

_TABLES: dict | None = None


def tables(contexte: dict | None = None) -> dict:
    """Les tables de comptes : celles du contexte (tests), sinon celles du disque (chargées une fois)."""
    global _TABLES
    if contexte and contexte.get("tables") is not None:
        return contexte["tables"]
    if _TABLES is None:
        with open(CHEMIN_TABLES, "rb") as f:
            _TABLES = pickle.load(f)
    return _TABLES


def compter_phrases(paires, elaguer: bool = True) -> dict:
    """À quoi ça sert : tous les comptes tirés des paires faits → phrase (cas 6, 7, 8, 20, 26).
    Exemple : la paire (« <m> nom <f> Lothar Späth <r> place of birth <o> Sigmaringen », « Späth was born in Sigmaringen. ») ajoute :
    le gabarit « {S} was born in {O} . » à place of birth (cas 7) ; le fragment « was born in » devant l'objet (cas 7 b) ; les trigrammes
    de classes « <s> <s> <S> », « <s> <S> was »… (cas 8) ; la sorte « partie » pour le sujet et « copie » pour l'objet (cas 26).
    Ce qu'elle fait : relit chaque paire avec `Valeurs`, compte, puis élague les trigrammes vus une fois (mémoire)."""
    tri, bi, uni = Counter(), Counter(), Counter()
    mots = Counter()
    gabarits = defaultdict(Counter)
    fragments = defaultdict(Counter)
    premier, avant, presence = Counter(), Counter(), Counter()
    connecteurs = defaultdict(Counter)
    sortes = defaultdict(Counter)
    suite = Counter()
    for p in paires:
        e = lire_entree(p["entree"])
        if e["question"]:
            continue
        faits = e["faits"]
        js = jetons(p["sortie"])
        if not faits or not js:
            continue
        V = Valeurs(faits)
        et = V.etendues(js)
        # cas 8 : les trigrammes de classes
        seq = [DEBUT, DEBUT] + V.classes(js) + [FIN]
        for i in range(2, len(seq)):
            tri[(seq[i - 2], seq[i - 1], seq[i])] += 1
            bi[(seq[i - 1], seq[i])] += 1
            uni[seq[i]] += 1
        mots.update(j.lower() for j in js)
        mots[FIN] += 1
        # cas 26 dans le cas 8 : un nom commencé continue-t-il ?
        for a, z, c, v, sorte in et:
            if sorte != "partie":
                for k in range(a, z - 1):
                    suite[("continue", all(x.lower() in MOTS_OUTILS for x in js[a:k + 1]))] += 1
            elif any(f[0][:z - a] == tuple(x.lower() for x in js[a:z]) and len(f[0]) > z - a for f in V.formes if f[1] == v and f[2] != "partie"):
                suite[("arrête", all(x.lower() in MOTS_OUTILS for x in js[a:z]))] += 1
        # cas 26 : la sorte de forme écrite, par classe de valeur
        for a, z, c, v, sorte in et:
            sortes[_classe_de_forme(c, v)][sorte] += 1
        # position de chaque objet (première occurrence), pour l'ordre (cas 6), les fragments (7 b), les connecteurs (20)
        pos = {}
        for k, (a, z, c, v, sorte) in enumerate(et):
            pos.setdefault(v, (a, z, k))
        # cas 7 : la phrase entière d'un seul fait
        if len(faits) == 1:
            g = gabarit_de_phrase(js, V, faits[0])
            if g:
                gabarits[faits[0][1]][g] += 1
        # cas 7 b : le fragment devant chaque objet
        for f in faits:
            frag = fragment_devant(js, et, f[2])
            if frag is not None:
                fragments[f[1]][frag] += 1
        # cas 6 : l'ordre
        ordre = ordre_des_faits(faits, et, V.sujet)
        if len(ordre) >= 2:
            cles = [cle_d_ordre(f, V.sujet) for f in ordre]
            premier[cles[0]] += 1
            for x in set(cles):
                presence[x] += 1
            for i in range(len(cles)):
                for j in range(i + 1, len(cles)):
                    avant[(cles[i], cles[j])] += 1
            # cas 20 : les connecteurs entre deux faits consécutifs
            for f, g in zip(ordre, ordre[1:]):
                conn = connecteur_entre(js, et, f, g)
                if conn is not None:
                    connecteurs[(lien_entre(f, g), g[1])][conn] += 1
                    connecteurs[(lien_entre(f, g), "*")][conn] += 1
    if elaguer:
        tri = Counter({k: v for k, v in tri.items() if v > 1})
    return {"tri": tri, "bi": bi, "uni": uni, "mots": mots, "gabarits": dict(gabarits), "fragments": dict(fragments),
            "premier": premier, "avant": avant, "presence": presence, "connecteurs": dict(connecteurs), "sortes": dict(sortes),
            "suite": suite}


def _classe_de_forme(classe: str, valeur: str) -> str:
    """La classe d'une valeur pour le cas 26 : sujet, sujet tiers, date, ou objet."""
    if classe == "<S>":
        return "sujet"
    if classe == "<T>":
        return "tiers"
    return "date" if est_date_iso(valeur) else "objet"


PRONOMS_SUJET = frozenset({"he", "she", "it", "they"})


def gabarit_de_phrase(js: list[str], V: Valeurs, fait) -> str | None:
    """À quoi ça sert : le gabarit d'une phrase d'un seul fait (cas 7).
    Exemple : « Späth was born in Sigmaringen . » pour (Lothar Späth, place of birth, Sigmaringen) → « {S} was born in {O} . ».
    Ce qu'elle fait : remplace l'étendue du sujet par {S} et celle de l'objet par {O} ; rien si l'objet n'est pas écrit."""
    s, r, o = fait
    et = V.etendues(js)
    if not any(v == o for _, _, _, v, _ in et):
        return None
    sortie, i = [], 0
    for a, z, c, v, _ in et:
        sortie += [j.lower() for j in js[i:a]] + ["{S}" if v == s else "{O}" if v == o else "{V}"]
        i = z
    sortie += [j.lower() for j in js[i:]]
    # le pronom qui reprend le sujet (« He was born in … ») compte comme le sujet : la tournure est la même
    return " ".join("{S}" if k == 0 and x in PRONOMS_SUJET else x for k, x in enumerate(sortie))


def fragment_devant(js: list[str], et, objet: str, longueur: int = 5) -> str | None:
    """À quoi ça sert : les mots qui précèdent l'objet d'un fait, depuis la valeur précédente (cas 7 b).
    Exemple : « Lothar Späth ( 16 November 1937 – 18 March 2016 ) was a German politician » , objet « politician » → « », objet
    « Germany » (écrit « German ») → « was a ».
    Ce qu'elle fait : jetons entre la fin de l'étendue précédente et le début de l'objet, au plus les 5 derniers."""
    precedent = 0
    for a, z, c, v, _ in et:
        if v == objet:
            morceau = [j.lower() for j in js[precedent:a]]
            morceau = ["{S}" if k == 0 and precedent == 0 and x in PRONOMS_SUJET else x for k, x in enumerate(morceau)]
            return " ".join(morceau[-longueur:])
        precedent = z
    return None


def cle_d_ordre(fait, sujet) -> str:
    """La clé d'un fait pour l'ordre : sa relation, suffixée « @tiers » quand son sujet n'est pas le sujet principal."""
    return fait[1] if fait[0] == sujet else fait[1] + "@tiers"


def ordre_des_faits(faits, et, sujet) -> list[tuple]:
    """À quoi ça sert : l'ordre dans lequel une phrase dit ses faits (cas 6, cas 20).
    Exemple : « Lothar Späth (16 November 1937 – 18 March 2016) was a German politician of the CDU. » → date of birth, date of death,
    country of citizenship, occupation, member of political party.
    Ce qu'elle fait : la position de la première écriture de l'objet de chaque fait ; un fait dont l'objet n'est pas écrit, ou partage
    sa position avec un autre fait, est écarté (ordre indécidable)."""
    pos = {}
    for a, z, c, v, _ in et:
        pos.setdefault(v, a)
    places = Counter(pos.get(o) for _, _, o in faits if o in pos)
    gardes = [f for f in faits if f[2] in pos and places[pos[f[2]]] == 1]
    return sorted(gardes, key=lambda f: pos[f[2]])


def lien_entre(f, g) -> str:
    """Comment deux faits consécutifs se tiennent : « même sujet », « chaîne » (l'objet du premier est le sujet du second), « autre »."""
    if f[0] == g[0]:
        return "même sujet"
    if f[2] == g[0]:
        return "chaîne"
    return "autre"


CONNECTEURS = frozenset([",", "and", ";", "but", "while", "whose", "who", "which", "where", "then", "also", "(", "–", "-", "with",
                         "after", "before", "until", "where", "when", "although", "so", "thus", "later"])


def connecteur_entre(js: list[str], et, f, g) -> str | None:
    """À quoi ça sert : le connecteur écrit entre deux faits consécutifs (cas 20).
    Exemple : « … Xawery Żuławski , whose mother is Małgorzata Braunek » → « , whose » ; « was born in 1935 and died in 1991 » → « and » ;
    « a town in Edirne Province , Turkey » → « , ».
    Ce qu'elle fait : les jetons entre la fin de l'objet de f et l'objet de g ; le premier (ou « , » + le suivant) s'il est un mot de
    liaison, « ∅ » sinon (les deux faits dans la même proposition, sans liaison)."""
    fin_f = next((z for a, z, c, v, _ in et if v == f[2]), None)
    debut_g = next((a for a, z, c, v, _ in et if v == g[2]), None)
    if fin_f is None or debut_g is None or debut_g < fin_f:
        return None
    entre = [j.lower() for j in js[fin_f:debut_g]]
    if not entre:
        return "∅"
    if entre[0] == "," and len(entre) > 1 and entre[1] in CONNECTEURS and entre[1] != ",":
        return ", " + entre[1]
    return entre[0] if entre[0] in CONNECTEURS else "∅"


# ───────────────────────────────────────────── cas 6 : les faits à dire, dans l'ordre ─────────────────────────────────────────────


def tuteur_faits_a_dire(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 6 — quel fait dire ensuite, parmi ceux qui restent à dire.
    Exemple : restants [(Lothar Späth, occupation, politician), (Lothar Späth, date of birth, 1937-11-16)], rien de dit → la date de
    naissance d'abord (dans les phrases du train, date of birth précède occupation 9 fois sur 10).
    Ce qu'elle fait : score d'un fait = somme, sur les autres faits restants, du log de la part des phrases du train où sa relation vient
    avant l'autre (lissage +1/+2), plus le log de sa part d'être dit en premier quand rien n'est dit ; un fait dont le sujet est l'objet du
    dernier fait dit gagne log 2 (la chaîne). Les options sont les faits restants, tous."""
    T = tables(contexte)
    restants = [tuple(f) for f in contexte["restants"]]
    dits = [tuple(f) for f in contexte.get("dits", [])]
    sujet = contexte.get("sujet") or sujet_principal(restants + dits)
    cles = {f: cle_d_ordre(f, sujet) for f in restants}
    sortie = []
    for f in restants:
        s = 0.0
        for g in restants:
            if g is f:
                continue
            ab, ba = T["avant"].get((cles[f], cles[g]), 0), T["avant"].get((cles[g], cles[f]), 0)
            s += math.log((ab + 1) / (ab + ba + 2))
        if not dits:
            s += math.log((T["premier"].get(cles[f], 0) + 1) / (T["presence"].get(cles[f], 0) + 2))
        elif dits[-1][2] == f[0]:
            s += math.log(2)
        sortie.append(Option(f, s, "comptes"))
    return sortie


# ───────────────────────────────────────────── cas 7 : le gabarit d'une relation ─────────────────────────────────────────────


def tuteur_gabarit_relation(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 7 — la tournure d'une phrase qui dit un seul fait (S, relation, O).
    Exemple : (X, director, Y) → « {S} is a film directed by {O} . », « {S} was directed by {O} . »… avec leurs comptes.
    Ce qu'elle fait : les gabarits vus pour cette relation dans les phrases d'un fait du train, au plus `k` (défaut 50), score = part ;
    le gabarit écrit à la main (`interface_questions.gabarit`, forme « prop ») est ajouté en dernier (source schéma)."""
    T = tables(contexte)
    r = contexte["relation"]
    vus = T["gabarits"].get(r, Counter())
    total = sum(vus.values()) or 1
    sortie = [Option(g, n / total, "comptes") for g, n in vus.most_common(contexte.get("k", 50))]
    main = gabarit_ecrit(r)
    if main and main not in vus:
        sortie.append(Option(main, 0.0, "schéma"))
    return sortie


def gabarit_ecrit(relation: str) -> str | None:
    """Le gabarit écrit à la main de l'interface pour une relation, ramené à la forme des gabarits comptés (« {S} was born in {O} . »)."""
    try:
        from intellect.interface_questions import gabarit
        texte = gabarit(relation, "prop", "Sss", "Ooo") + "."
    except Exception:  # pragma: no cover
        return None
    return " ".join("{S}" if j == "Sss" else "{O}" if j == "Ooo" else j.lower() for j in jetons(texte))


def tuteur_fragment_relation(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 7 au niveau d'un fait dans une phrase de plusieurs faits — les mots qui annoncent l'objet.
    Exemple : (Lothar Späth, place of birth, Sigmaringen) → « was born in » 0,41, « born in » 0,22, « in » 0,15…
    Ce qu'elle fait : les fragments vus devant l'objet de cette relation dans le train, par compte."""
    T = tables(contexte)
    vus = T["fragments"].get(contexte["relation"], Counter())
    total = sum(vus.values()) or 1
    return [Option(g, n / total, "comptes") for g, n in vus.most_common(contexte.get("k", 50))]


# ───────────────────────────────────────────── cas 8 : le mot suivant ─────────────────────────────────────────────


def prob_classe(T: dict, h2: str, h1: str, w: str) -> float:
    """La probabilité de la classe ou du mot `w` après (h2, h1) : interpolation fixe trigramme 0,6 / bigramme 0,3 / unigramme 0,1
    (les poids d'un contexte inconnu reportés sur l'ordre inférieur)."""
    n2 = T["bi"].get((h2, h1), 0)
    n1 = T["uni"].get(h1, 0) if h1 != DEBUT else T["uni"].get(DEBUT, 0) or T["n_phrases"]
    p1 = (T["uni"].get(w, 0) + 0.01) / (T["n_uni"] + 1)
    p2 = T["bi"].get((h1, w), 0) / n1 if n1 else None
    p3 = T["tri"].get((h2, h1, w), 0) / n2 if n2 else None
    if p3 is not None:
        return 0.6 * p3 + 0.3 * (p2 or 0.0) + 0.1 * p1
    if p2 is not None:
        return 0.75 * p2 + 0.25 * p1
    return p1


# le facteur de la cohérence en pénalité (cas 8) : réglé sur le test de l'interface (texte-108, rapport G6)
PENALITE_COHERENCE = 0.01


def valeurs_atteignables(V: "Valeurs", ecrites: set[str]) -> set[str]:
    """À quoi ça sert : la variante « cohérente » du cas 8 — une valeur ne peut commencer que si un fait la rattache à ce qui est déjà
    dit.
    Exemple : faits (Tebrau River, country, Malaysia), (Malaysia, contains…, Johor) ; rien d'écrit sauf le sujet → {Tebrau River,
    Malaysia} ; « Johor » n'est atteignable qu'après « Malaysia » (la phrase « a river in Johor, Malaysia » prête Johor au fleuve).
    Ce qu'elle fait : le sujet principal, les objets des faits dont le sujet est le sujet principal ou une valeur déjà écrite, les sujets
    des faits dont l'objet est déjà écrit (relation dite à l'envers : « the director of X is Y » puis « Y's mother »), et les valeurs déjà
    écrites."""
    base = {V.sujet} | set(ecrites)
    sortie = set(base)
    for s, r, o in V.faits:
        if s in base:
            sortie.add(o)
        if o in base:
            sortie.add(s)
    return sortie


def tuteur_mot_suivant(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 8 — le mot suivant de la phrase que l'interface écrit, restreint AVANT l'écriture à ce qui peut venir
    des faits : les jetons des valeurs (sujet, objets, dates écrites en anglais, gentilés), les mots-outils, les mots des relations
    présentes, les mots des gabarits et de la question, et la fin de phrase.
    Exemple : faits (Lothar Späth, place of birth, Sigmaringen), préfixe [Lothar, Späth, was, born] → « in » d'abord ; « Paris » n'est
    pas dans la liste, l'invention est impossible.
    Ce qu'elle fait : (1) relit le préfixe en classes (`Valeurs.classes`) ; (2) score de chaque mot permis = P(mot | deux classes
    précédentes) par le modèle de classes compté sur le train ; score d'une classe de valeur réparti sur le premier jeton de ses formes
    (valeur pas encore écrite ×1, déjà écrite ×0,2 ; forme « partie » ×0,2) ; (3) si le préfixe finit au milieu d'un nom, le jeton suivant
    du nom reçoit la probabilité de continuer (comptée sur le train) et le reste est réduit d'autant (le cas 26 dans le cas 8).
    (4) la cohérence en PÉNALITÉ (décision de l'utilisateur, 2 novembre 2026, PLAN-TUTEUR §3 cas 8) : une valeur qu'aucun fait ne
    rattache à ce qui est déjà écrit (`valeurs_atteignables`) reste dans la liste, son score multiplié par
    `contexte["pénalité_cohérence"]` (défaut `PENALITE_COHERENCE`) ; 1,0 = pas de pénalité. Exemple : « The Tebrau River is a river in »
    → « johor » (Johor n'est relié qu'à Malaysia, pas encore écrite) garde sa place dans la liste, rangé plus bas que « malaysia ».
    `contexte["cohérent"]` vrai : l'ancien filtre dur (la valeur non reliée sort de la liste), gardé pour la mesure."""
    T = tables(contexte)
    faits = [tuple(f) for f in contexte["faits"]]
    V = contexte.get("valeurs") or Valeurs(faits)
    prefixe = list(contexte.get("prefixe", []))
    histoire = [DEBUT, DEBUT] + V.classes(prefixe)
    h2, h1 = histoire[-2], histoire[-1]
    admis = contexte.get("admis") or _mots_admis({r for _, r, _ in faits}, contexte.get("question"))
    scores: dict[str, float] = defaultdict(float)
    for w in admis:
        scores[w] += prob_classe(T, h2, h1, w)
    scores[FIN] += prob_classe(T, h2, h1, FIN)
    ecrites = {v for _, _, _, v, _ in V.etendues(prefixe)}
    par_classe = defaultdict(list)
    for forme, v, sorte in V.formes:
        par_classe[V.classe[v]].append((forme, v, sorte))
    facteur = contexte.get("pénalité_cohérence", PENALITE_COHERENCE)
    atteignables = valeurs_atteignables(V, ecrites) if (facteur != 1.0 or contexte.get("cohérent")) else None
    if contexte.get("cohérent"):
        par_classe = {c: [f for f in fs if f[1] in atteignables] for c, fs in par_classe.items()}
    for c, formes in par_classe.items():
        if not formes:
            continue
        p = prob_classe(T, h2, h1, c)
        poids = [(forme[0], v, (0.2 if v in ecrites else 1.0) * (0.2 if sorte == "partie" else 1.0)) for forme, v, sorte in formes]
        # la part de chaque valeur est calculée avant la pénalité : une classe dont aucune valeur n'est reliée perd sa masse
        total = sum(x for _, _, x in poids) or 1.0
        for j, v, x in poids:
            scores[j] += p * x / total * (1.0 if atteignables is None or v in atteignables else facteur)
    suites = V.suite_en_cours(prefixe)
    sources = {}
    if suites:
        su = T["suite"]
        reste = 1.0
        for j, outils in suites:
            cont, arr = su.get(("continue", outils), 0), su.get(("arrête", outils), 0)
            p = (cont + 1) / (cont + arr + 2) / len(suites)
            reste -= p
            scores[j] = p
            sources[j] = "état"
        reste = max(reste, 0.0)
        for w in list(scores):
            if w not in sources:
                scores[w] *= reste
    return [Option(w, s, sources.get(w, "comptes")) for w, s in scores.items()]


# ───────────────────────────────────────────── cas 9 : l'accord ─────────────────────────────────────────────

# les paires masculin / féminin que l'anglais accorde au sexe du référent ; le neutre quand le sexe n'est pas donné
GENRES = [("he", "she", "they"), ("his", "her", "their"), ("him", "her", "them"), ("himself", "herself", "themselves"),
          ("actor", "actress", "actor"), ("son", "daughter", "child"), ("brother", "sister", "sibling"), ("father", "mother", "parent"),
          ("husband", "wife", "spouse"), ("king", "queen", "monarch"), ("prince", "princess", "royal"), ("duke", "duchess", "duke"),
          ("count", "countess", "count"), ("emperor", "empress", "emperor"), ("sons", "daughters", "children"),
          ("brothers", "sisters", "siblings"), ("grandson", "granddaughter", "grandchild"), ("nephew", "niece", "nephew"),
          ("uncle", "aunt", "uncle"), ("waiter", "waitress", "server"), ("businessman", "businesswoman", "businessperson"),
          ("sportsman", "sportswoman", "athlete"), ("chairman", "chairwoman", "chair"), ("stepfather", "stepmother", "step-parent")]
FORME_GENREE = {m: (m, f, n) for m, f, n in GENRES} | {f: (m, f, n) for m, f, n in GENRES}


def tuteur_accord(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 9 — accorder un mot au sexe de la personne dont il parle.
    Exemple : mot « actor », référent Moyra Fraser, fait sexe = féminin → [actress 1,0 ; actor 0,0] ; référent sans fait de sexe →
    [the neutral form « actor » / « sibling » / « they » 1,0 ; les deux autres 0,0] (la relecture rejette « sister » quand rien ne dit
    le sexe : « genre non donné »).
    Ce qu'elle fait : la paire masculin / féminin / neutre du mot (`GENRES`) ; le fait `sexe` du référent (Wikidata P21, ou la base)
    choisit ; sans fait, le neutre passe devant (source schéma, exact)."""
    mot = contexte["mot"].lower()
    m, f, n = FORME_GENREE.get(mot, (mot, mot, mot))
    sexe = contexte.get("sexe")
    if sexe == "masculin":
        return [Option(m, 1.0, "schéma"), Option(f, 0.0, "schéma")] + ([Option(n, 0.0, "schéma")] if n not in (m, f) else [])
    if sexe == "féminin":
        return [Option(f, 1.0, "schéma"), Option(m, 0.0, "schéma")] + ([Option(n, 0.0, "schéma")] if n not in (m, f) else [])
    sortie = [Option(n, 1.0, "schéma")]
    sortie += [Option(x, 0.0, "schéma") for x in (m, f) if x != n]
    return sortie


# ───────────────────────────────────────────── cas 10 : la question de clarification ─────────────────────────────────────────────


def tuteur_clarification(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 10 — quand un nom de la question désigne plusieurs nœuds de takalaya, les nœuds entre lesquels demander,
    et s'il faut demander.
    Exemple : « My Cousin from Warsaw » → resolve rend #8698 « My Cousin from Warsaw » et #8677 « My Cousin from Warsaw (film) » ;
    follow director : #8698 → Carl Boese (3), #8677 → Carmine Gallone (3) ; les réponses diffèrent → options [#8698 0,5 ; #8677 0,5] et
    la question « Which one: My Cousin from Warsaw (directed by Carl Boese) or My Cousin from Warsaw (film) (directed by Carmine
    Gallone)? ».
    Ce qu'elle fait : `contexte["candidats"]` = [(id, nom, valeurs)], les valeurs étant le résultat de follow sur la relation demandée
    [(id, nom, compte)] ; score d'un candidat = 1 / (rang de resolve + 1) + 0,01 × compte de sa première valeur (l'ordre de resolve — clé
    d'article d'abord — départage, le compte ne fait que trancher entre deux rangs égaux) ; `contexte["demander"]` est posé à vrai quand
    au moins deux candidats sont des articles (graphie avec une majuscule : « dial m murder », nœud de lemmes, n'est pas un homonyme de
    « Dial M for Murder », c'est une autre graphie du même) et que leurs premières réponses diffèrent."""
    candidats = contexte["candidats"]
    sortie = []
    premieres = set()
    for rang, (i, nom, valeurs) in enumerate(candidats):
        compte = valeurs[0][2] if valeurs else 0
        if valeurs and nom != nom.lower():
            premieres.add(cle(valeurs[0][1]))
        sortie.append(Option(i, 1.0 / (rang + 1) + 0.01 * compte, "état"))
    contexte["demander"] = len(premieres) >= 2
    return sortie


def question_de_clarification(candidats, relation: str) -> str:
    """La phrase de la clarification : « Which one: A (directed by X) or B (directed by Y)? » — chaque option nommée par la valeur qui
    la distingue (la réponse que chacune donnerait)."""
    morceaux = []
    for i, nom, valeurs in candidats:
        morceaux.append(f"{nom} ({relation}: {valeurs[0][1]})" if valeurs else f"{nom} (no {relation} known)")
    return "Which one: " + " or ".join(morceaux) + "?"


# ───────────────────────────────────────────── cas 11 et 13 : refuser, répondre, demander ─────────────────────────────────────────────


def lire_resultat(texte: str) -> list[tuple[int, str, int, str | None]]:
    """À quoi ça sert : relire un résultat de takalaya rendu au modèle d'interaction.
    Exemple : « #238 Pakistan (2) country ; #1207 Australia (2) country » → [(238, Pakistan, 2, country), (1207, Australia, 2, country)] ;
    « none » → [].
    Ce qu'elle fait : coupe sur « ; », lit l'id, le nom, le compte entre parenthèses et la nature finale."""
    if not texte or texte.strip() in ("none", "") or texte.startswith("error"):
        return []
    sortie = []
    for morceau in texte.split(" ; "):
        m = re.match(r"\s*#(\d+)\s+(.*?)\s*(?:\((\d+)\))?\s*(person|place|country|work|date|organisation|organization|award|"
                     r"group|event|thing|nationality|other)?\s*$", morceau)
        if m:
            sortie.append((int(m.group(1)), m.group(2), int(m.group(3) or 1), m.group(4)))
    return sortie


def traits_d_un_resultat(valeurs, relation: str, natures_attendues: dict) -> tuple:
    """Les traits qui calibrent les cas 11 et 13 : (compte de la première valeur borné à 4, écart avec la seconde borné à 3, nombre de
    valeurs borné à 3, la nature de la première est-elle une nature vue pour cette relation). Exemple : [(…, Insaciable, 1, work)] pour
    child → (1, 1, 1, False) (un enfant est une personne)."""
    if not valeurs:
        return (0, 0, 0, False)
    c1 = min(valeurs[0][2], 4)
    c2 = valeurs[1][2] if len(valeurs) > 1 else 0
    nat = valeurs[0][3]
    ok = nat is None or nat in natures_attendues.get(relation, {nat})
    return (c1, min(max(valeurs[0][2] - c2, 0), 3), min(len(valeurs), 3), ok)


def _proba(compteur: Counter, traits, issue: str, repli: float) -> float:
    n = sum(compteur.get((traits, x), 0) for x in ("haut", "autre", "absent"))
    return (compteur.get((traits, issue), 0) + repli) / (n + 1) if n else repli


def tuteur_refus(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 11 — répondre une des valeurs que takalaya rend, ou refuser en nommant le fait manquant.
    Exemple : follow child sur Armando Bó → [#173901 Insaciable (1) work] : la nature « work » n'est pas une nature vue pour child dans le
    train ; P(la première valeur est juste | compte 1, seule, mauvaise nature) est basse → l'option « refuser : I don't know who Armando
    Bó's child is » passe devant « répondre Insaciable ».
    Ce qu'elle fait : options = répondre chaque valeur (score = P(cette valeur est la bonne) : la première prend P(haut | traits), les
    autres se partagent P(autre | traits) au prorata de leur compte) + refuser (score P(absent | traits)) ; les probabilités sont
    comptées sur les trajectoires de l'oracle du train, par traits (`traits_d_un_resultat`)."""
    T = tables(contexte)
    valeurs = contexte["valeurs"]
    rel = contexte["relation"]
    traits = traits_d_un_resultat(valeurs, rel, T["natures"])
    sortie = [Option(("refuser", rel), _proba(T["issues"], traits, "absent", 0.5), "historique")]
    if valeurs:
        sortie.append(Option(("répondre", valeurs[0][0]), _proba(T["issues"], traits, "haut", 0.4), "historique"))
        autre = _proba(T["issues"], traits, "autre", 0.1)
        reste = sum(v[2] for v in valeurs[1:]) or 1
        for v in valeurs[1:]:
            sortie.append(Option(("répondre", v[0]), autre * v[2] / reste, "historique"))
    return sortie


ACTES = ("répondre", "demander", "refuser")


def tuteur_acte_dialogue(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 13 — l'acte suivant du dialogue : répondre, demander (quand la bonne valeur est parmi celles rendues mais
    pas seule en tête), refuser ; et, quand l'utilisateur corrige (« no, the other one »), les candidats écartés au tour précédent.
    Exemple : « #238 Pakistan (2) country ; #1207 Australia (2) country » pour country of citizenship → demander d'abord (égalité en
    tête) ; l'utilisateur dit « non, l'autre » après « Pakistan » → options [#1207 Australia].
    Ce qu'elle fait : sans correction, les trois actes avec P(haut), P(autre) et P(absent) calibrées par traits comme au cas 11
    (« demander » prend P(autre) plus P(haut) quand les deux premiers comptes sont égaux) ; avec `contexte["correction"]` vrai, les
    valeurs rendues sauf celle déjà dite, par compte."""
    valeurs = contexte["valeurs"]
    if contexte.get("correction"):
        dite = contexte.get("dite")
        return [Option(v[0], float(v[2]), "état") for v in valeurs if v[0] != dite]
    T = tables(contexte)
    traits = traits_d_un_resultat(valeurs, contexte["relation"], T["natures"])
    haut = _proba(T["issues"], traits, "haut", 0.4)
    autre = _proba(T["issues"], traits, "autre", 0.1)
    absent = _proba(T["issues"], traits, "absent", 0.5)
    egalite = len(valeurs) >= 2 and valeurs[0][2] == valeurs[1][2]
    if egalite:
        autre, haut = autre + haut, haut / 2
    return [Option("répondre", haut, "historique"), Option("demander", autre, "historique"), Option("refuser", absent, "historique")]


# ───────────────────────────────────────────── cas 12 : la langue ─────────────────────────────────────────────


def tuteur_langue(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 12 — la forme d'un symbole dans la langue demandée.
    Exemple : mot commun « actor », langue « fr », formes connues {fr: acteur, en: actor} → [acteur 1,0 ; actor 0,1] ; un nom propre
    (nature person / place / work : « Christopher Nolan ») → [Christopher Nolan 1,0] seul : un nom ne se traduit pas (cas 26).
    Ce qu'elle fait : `contexte["formes"]` = langue → forme, lues dans takalaya (`form_of(langue, lemme, traits)`, symboles par langue) ;
    sans forme dans la langue demandée, la forme anglaise reste la seule option avec un score bas (à signaler : il manque une forme)."""
    texte = contexte["texte"]
    if contexte.get("nom_propre"):
        return [Option(texte, 1.0, "schéma")]
    formes = contexte.get("formes", {})
    langue = contexte.get("langue", "en")
    sortie = []
    if langue in formes:
        sortie.append(Option(formes[langue], 1.0, "schéma"))
    if formes.get("en", texte) not in [o.valeur for o in sortie]:
        sortie.append(Option(formes.get("en", texte), 0.1, "schéma"))
    return sortie


# ───────────────────────────────────────────── cas 20 : le connecteur ─────────────────────────────────────────────


def tuteur_connecteur(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 20 — le mot de liaison entre deux faits dits l'un après l'autre.
    Exemple : (Polish-Russian War, director, Xawery Żuławski) puis (Xawery Żuławski, mother, Małgorzata Braunek) : lien « chaîne » →
    « , whose » en tête ; deux faits du même sujet (date of birth puis place of birth) → « ∅ » (même proposition : « born 1 May 1900 in
    Paris »), puis « , », « and ».
    Ce qu'elle fait : P(connecteur | lien entre les faits, relation du second) comptée sur le train, mélangée à P(connecteur | lien) (poids
    selon le nombre d'exemples du contexte fin, n / (n + 20))."""
    T = tables(contexte)
    f, g = tuple(contexte["avant"]), tuple(contexte["apres"])
    lien = lien_entre(f, g)
    fin = T["connecteurs"].get((lien, g[1]), Counter())
    gros = T["connecteurs"].get((lien, "*"), Counter())
    nf, ng = sum(fin.values()), sum(gros.values()) or 1
    a = nf / (nf + 20)
    sortie = {}
    for c in set(fin) | set(gros):
        sortie[c] = a * (fin.get(c, 0) / nf if nf else 0) + (1 - a) * gros.get(c, 0) / ng
    return [Option(c, s, "comptes") for c, s in sortie.items()]


# ───────────────────────────────────────────── cas 21 : la forme de la réponse ─────────────────────────────────────────────

# la sorte de réponse que demande une relation de la dernière preuve (2Wiki)
SORTE_DE_RELATION = {}
for _r in ("date of birth", "date of death", "publication date", "inception", "date of official opening"):
    SORTE_DE_RELATION[_r] = "date"
for _r in ("director", "father", "mother", "spouse", "child", "sibling", "composer", "producer", "performer", "screenwriter", "author",
           "editor", "founded by", "creator", "cast member", "presenter", "student of", "doctoral advisor", "manufacturer"):
    SORTE_DE_RELATION[_r] = "personne"
for _r in ("place of birth", "place of death", "place of burial", "residence", "work location", "headquarters location", "location"):
    SORTE_DE_RELATION[_r] = "lieu"
for _r in ("country of citizenship", "country", "country of origin"):
    SORTE_DE_RELATION[_r] = "pays"
SORTE_DE_RELATION["award received"] = "récompense"
for _r in ("educated at", "employer", "member of", "record label", "production company", "publisher", "distributed by"):
    SORTE_DE_RELATION[_r] = "organisation"
SORTE_DE_RELATION["cause of death"] = "cause"
SORTE_DE_RELATION["occupation"] = "métier"

# la forme de phrase de chaque sorte (ce que l'interface écrit en tête)
FORME_DE_REPONSE = {"oui/non": "« Yes: … » / « No: … » puis les faits des deux côtés",
                    "un des nommés": "le nom choisi en tête (« X came out first: … »), puis les deux valeurs",
                    "personne": "« {S}'s {relation} is {nom de personne} »", "lieu": "« {S} was born / died in {lieu} »",
                    "pays": "« {S} is {gentilé} » ou « a citizen of {pays} »", "date": "« {S} was born on {date} »",
                    "récompense": "« {S} received {prix} »", "organisation": "« {S} studied at / worked for {organisation} »",
                    "cause": "« {S} died of {cause} »", "métier": "« {S} is a {métier} »", "autre": "« The answer is {O}: … »"}

MOTS_CLES_DE_QUESTION = ("born", "birth", "died", "die", "death", "buried", "burial", "country", "nationality", "award", "father",
                         "mother", "director", "directed", "spouse", "wife", "husband", "child", "sibling", "composer", "performer",
                         "producer", "first", "earlier", "later", "older", "younger", "longer", "same", "both", "study", "studied",
                         "work", "cause", "place", "where", "when", "grandfather", "grandmother", "in-law", "founded", "released",
                         "published", "from")


def traits_de_question(question: str) -> tuple:
    """À quoi ça sert : ce que le cas 21 lit dans une question.
    Exemple : « Which film came out first, Blind Shaft or The Mask Of Fu Manchu? » → (which, film, True, (first,)).
    Ce qu'elle fait : les deux premiers mots, la présence de « or » entre deux noms, les mots-clés présents (`MOTS_CLES_DE_QUESTION`)."""
    mots = [m.lower() for m in re.findall(r"[\w'-]+", question)]
    cles_ = tuple(k for k in MOTS_CLES_DE_QUESTION if k in mots)
    return (mots[0] if mots else "", mots[1] if len(mots) > 1 else "", " or " in question, cles_)


def compter_formes_de_question(questions) -> dict:
    """À quoi ça sert : les comptes du cas 21 sur le train de 2Wiki.
    Exemple : « Are … both from the same country? » réponse « no » → (are, …) : oui/non +1.
    Ce qu'elle fait : la sorte de la réponse (`sorte_de_reponse`), comptée par traits complets, par (premier mot, or, mots-clés), par
    premier mot, et en tout."""
    c = {"complet": defaultdict(Counter), "moyen": defaultdict(Counter), "mot": defaultdict(Counter), "tout": Counter()}
    for q in questions:
        s = sorte_de_reponse(q)
        t = traits_de_question(q["question"])
        c["complet"][t][s] += 1
        c["moyen"][(t[0], t[2], t[3])][s] += 1
        c["mot"][t[0]][s] += 1
        c["tout"][s] += 1
    return {k: (dict(v) if isinstance(v, defaultdict) else v) for k, v in c.items()}


def sorte_de_reponse(q: dict) -> str:
    """À quoi ça sert : la sorte de la bonne réponse d'une question de 2Wiki (l'attendu du cas 21).
    Exemple : réponse « no » → oui/non ; « The Mask Of Fu Manchu » écrit dans la question → un des nommés ; « Małgorzata Braunek »,
    dernière preuve (…, mother, Małgorzata Braunek) → personne.
    Ce qu'elle fait : oui/non, puis nom de la question, puis la relation de la preuve dont l'objet est la réponse, puis la forme (date)."""
    rep = (q.get("answer") or "").strip()
    if rep.lower() in ("yes", "no"):
        return "oui/non"
    if cle(rep) and cle(rep) in cle(q["question"]):
        return "un des nommés"
    for s, r, o in reversed(q.get("evidences", [])):
        if cle(o) == cle(rep):
            return SORTE_DE_RELATION.get(r, "autre")
    if re.search(r"\b\d{3,4}\b", rep):
        return "date"
    return "autre"


def tuteur_forme_reponse(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 21 — la forme de la réponse selon la question (oui / non, un des deux nommés, une personne, un lieu, une
    date…), donc le début de la phrase que l'interface écrit (`FORME_DE_REPONSE`).
    Exemple : « Are North Marion High School and Seoul High School both located in the same country? » → oui/non 0,99 ;
    « Who is the mother of the director of film Polish-Russian War? » → personne 0,97.
    Ce qu'elle fait : P(sorte | traits) comptée sur le train de 2Wiki, avec repli traits complets → (premier mot, or, mots-clés) →
    premier mot → toutes ; poids de chaque niveau n / (n + 5)."""
    T = tables(contexte)["formes_de_question"]
    t = traits_de_question(contexte["question"])
    niveaux = [T["complet"].get(t, Counter()), T["moyen"].get((t[0], t[2], t[3]), Counter()), T["mot"].get(t[0], Counter()), T["tout"]]
    scores: dict[str, float] = defaultdict(float)
    reste = 1.0
    for c in niveaux:
        n = sum(c.values())
        if not n:
            continue
        a = n / (n + 5) if c is not niveaux[-1] else 1.0
        for s, k in c.items():
            scores[s] += reste * a * k / n
        reste *= 1 - a
        if reste < 1e-6:
            break
    return [Option(s, x, "comptes") for s, x in scores.items()]


# ───────────────────────────────────────────── cas 22 : la comparaison fermée ─────────────────────────────────────────────


def tuteur_comparaison_fermee(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 22 — la réponse d'une comparaison fermée est l'un des noms de la question, décidé par les faits de takalaya.
    Exemple : « Which film came out first, Blind Shaft or The Mask Of Fu Manchu? », faits (Blind Shaft, publication date, 2003),
    (The Mask of Fu Manchu, publication date, 1932) → [The Mask Of Fu Manchu 1,0 ; Blind Shaft 0,0] ; la phrase dit les deux dates.
    Ce qu'elle fait : options = les noms comparés (`contexte["noms"]`) ; la conclusion des faits (`interface_questions.conclusion_des_faits` :
    la date la plus ancienne pour first / earlier / older, la plus récente pour later / younger) prend 1,0 ; sans conclusion, les deux à
    0,5 dans l'ordre de la question."""
    noms = contexte["noms"]
    gagnant = None
    try:
        from intellect.interface_questions import conclusion_des_faits
        gagnant = conclusion_des_faits(contexte["question"], [tuple(f) for f in contexte.get("faits", [])])
    except Exception:  # pragma: no cover
        gagnant = None
    sortie = []
    for i, n in enumerate(noms):
        if gagnant and gagnant.lower() not in ("yes", "no"):
            s = 1.0 if (cle(n) in cle(gagnant) or cle(gagnant) in cle(n)) else 0.0
        else:
            s = 0.5 - 0.01 * i
        sortie.append(Option(n, s, "état" if gagnant else "schéma"))
    return sortie


# ───────────────────────────────────────────── cas 25 : l'ellipse ─────────────────────────────────────────────

NATURE_DU_NOM = {"film": "work", "song": "work", "album": "work", "book": "work", "novel": "work", "work": "work", "movie": "work",
                 "director": "person", "performer": "person", "composer": "person", "producer": "person", "person": "person",
                 "singer": "person", "author": "person", "writer": "person", "screenwriter": "person", "father": "person",
                 "mother": "person", "spouse": "person", "wife": "person", "husband": "person", "child": "person", "he": "person",
                 "she": "person", "him": "person", "her": "person", "his": "person", "city": "place", "place": "place",
                 "country": "country", "it": "work"}


def tete_d_ellipse(question: str) -> str | None:
    """Le nom de tête de la reprise dans une question de suite : « And who is the mother of the director? » → « director » ; « And when
    was the film released? » → « film » ; « And his wife? » → « his »."""
    m = re.findall(r"\bthe (\w+)\s*(?:\?|$|born|released|receive|die|died|from|come|win|won|study|studied|work|been|buried|live)", question)
    if m:
        return m[-1].lower()
    m = re.search(r"\b(his|her|its|he|she|it|him)\b", question, re.I)
    return m.group(1).lower() if m else None


def tuteur_ellipse(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 25 — à qui renvoie une question de suite qui ne nomme pas son sujet.
    Exemple : tour 1 « Who directed Polish-Russian War (Film)? » → #367 (le film, nature work, « film ») puis #108 Xawery Żuławski
    (atteint par director, nature person) ; tour 2 « And who is the mother of the director? » : tête « director » → [#108 3,0 ; #367 0,5].
    Ce qu'elle fait : chaque entité de la conversation (`contexte["entites"]` : id, relation par laquelle elle a été atteinte, nature, mot
    de sorte écrit dans la question) gagne 2 si la tête de la reprise est sa relation ou son mot de sorte, 1 si la tête a sa nature, puis
    1 / (distance + 1) par récence (la dernière dite d'abord)."""
    tete = contexte.get("tete") or tete_d_ellipse(contexte["question"])
    entites = contexte["entites"]
    sortie = []
    for distance, e in enumerate(reversed(entites)):
        s = 1.0 / (distance + 1)
        if tete:
            if tete == e.get("relation") or tete == e.get("sorte"):
                s += 2.0
            elif NATURE_DU_NOM.get(tete) and NATURE_DU_NOM.get(tete) == e.get("nature"):
                s += 1.0
        sortie.append(Option(e["id"], s, "état"))
    return sortie


# ───────────────────────────────────────────── cas 26 : les noms copiés tels quels ─────────────────────────────────────────────


def tuteur_nom_propre(contexte: dict) -> list[Option]:
    """À quoi ça sert : le cas 26 — écrire une valeur : un nom, un titre, une date ; copiée telle quelle depuis le nœud, ou réduite par
    une règle sûre, jamais paraphrasée ni traduite.
    Exemple : « The Underground Man (novel) » sujet → [The Underground Man 0,62 (sans_parenthèse) ; The Underground Man (novel) 0,30
    (copie) ; Underground Man (partie)…] ; « 1937-11-16 » → [16 November 1937 (date_longue) ; November 16, 1937 ; November 1937 ; 1937].
    Ce qu'elle fait : les formes de `formes_de_valeur`, plus les parties du nom (suite de ses mots) quand la classe est le sujet ; score =
    part de cette sorte de forme pour cette classe de valeur dans les phrases du train (`tables["sortes"]`)."""
    T = tables(contexte)
    v = contexte["valeur"]
    classe = contexte.get("classe", "objet")
    parts = T["sortes"].get(classe, Counter())
    total = sum(parts.values()) or 1
    sortie, vues = [], set()
    for texte, sorte in formes_de_valeur(v):
        if cle(texte) not in vues:
            vues.add(cle(texte))
            sortie.append(Option(texte, (parts.get(sorte, 0) + 1) / (total + 10), "schéma"))
    if classe in ("sujet", "tiers") and not est_date_iso(v):
        nom = re.sub(r"\s*\([^)]*\)\s*$", "", v)
        mots = list(JETON.finditer(nom))
        n = len(mots)
        part_partie = (parts.get("partie", 0) + 1) / (total + 10)
        for i in range(n):
            for j in range(i + 1, n + 1):
                # la partie telle qu'écrite dans le nom (« Späth », « Pre-Union Irish Statutes »), pas recollée jeton par jeton
                texte = nom[mots[i].start():mots[j - 1].end()]
                if cle(texte) not in vues and not all(m.group().lower() in MOTS_OUTILS for m in mots[i:j]) \
                        and mots[i].group()[0].isalnum() and mots[j - 1].group()[-1].isalnum():
                    vues.add(cle(texte))
                    # la dernière partie (« Späth ») d'abord, puis les plus longues
                    sortie.append(Option(texte, part_partie * (0.5 if j == n else 0.1) * (j - i) / n, "comptes"))
    return sortie


# ───────────────────────────────────────────── construire les tables ─────────────────────────────────────────────


def issue_d_un_resultat(valeurs, attendu: str) -> str:
    """Où est la bonne réponse dans un résultat de follow : « haut » (la première, seule en tête), « autre » (rendue mais pas seule en
    tête), « absent ». Exemple : attendu Brooklyn, résultat « none » → absent."""
    k = [i for i, v in enumerate(valeurs) if meme_reponse(v[1], attendu)]
    if not k:
        return "absent"
    if k[0] == 0 and not (len(valeurs) > 1 and valeurs[1][2] == valeurs[0][2]):
        return "haut"
    return "autre"


PARTICULES = frozenset("of and the de von van der den du des di da del la le".split())


def meme_reponse(a: str, b: str) -> bool:
    """Deux écritures d'une réponse : clés égales sans les particules (« princess victoria melita saxe coburg » / « Princess Victoria
    Melita of Saxe-Coburg »), l'une contenue dans l'autre quand la plus courte a au moins deux mots ou que la plus longue en a au plus
    trois (« Wunna » / « Maung Wunna », « Missoula » / « Missoula, Montana » ; mais « Gotha » n'est pas « Princess Victoria Melita of
    Saxe-Coburg and Gotha »), ou même année pour deux dates courtes (« 2003 » / « 2003-01-01 »)."""
    ma = [m for m in cle(a).split() if m not in PARTICULES]
    mb = [m for m in cle(b).split() if m not in PARTICULES]
    if not ma or not mb:
        return False
    if ma == mb:
        return True
    court, long_ = (ma, mb) if len(ma) <= len(mb) else (mb, ma)
    if len(court) >= 2 or len(long_) <= 3:
        n = len(court)
        if any(long_[i:i + n] == court for i in range(len(long_) - n + 1)):
            return True
    ya, yb = re.findall(r"\b\d{4}\b", a), re.findall(r"\b\d{4}\b", b)
    return bool(ya and yb and ya[0] == yb[0] and len(ma) <= 3 and len(mb) <= 3)


def points_de_decision(traj: dict):
    """À quoi ça sert : les résultats de follow d'une trajectoire de l'oracle où la bonne réponse finale se lit (le dernier follow d'une
    question à chaîne, chaque tour d'un dialogue).
    Exemple : « follow #1138 award received » → « none », attendu « Myanmar Motion Picture Academy Awards » → (award received, [], attendu).
    Ce qu'elle fait : pour un dialogue, chaque tour (son dernier follow, son attendu) ; pour une question compositional / inference, le
    dernier follow et l'attendu de la question. Les comparaisons sont écartées (leur réponse est un des noms, pas une valeur rendue)."""
    if traj.get("tours"):
        appels = traj.get("appels", [])
        follows = [(q, r) for q, r in appels if q.startswith("follow")]
        # un follow par tour dans les dialogues de l'oracle
        for tour, (q, r) in zip(traj["tours"], follows[-len(traj["tours"]):] if follows else []):
            yield q.split(None, 2)[2] if len(q.split(None, 2)) > 2 else "", lire_resultat(r), tour["attendu"]
        return
    if traj.get("type") not in ("compositional", "inference"):
        return
    follows = [(q, r) for q, r in traj.get("appels", []) if q.startswith("follow")]
    if follows:
        q, r = follows[-1]
        parts = q.split(None, 2)
        yield (parts[2] if len(parts) > 2 else ""), lire_resultat(r), traj["attendu"]


def compter_issues(trajectoires) -> dict:
    """À quoi ça sert : calibrer les cas 11 et 13 sur l'oracle du train.
    Exemple : un follow child qui rend une seule valeur de compte 1 et de nature work, faux → issues[((1, 1, 1, False), absent)] += 1.
    Ce qu'elle fait : d'abord les natures des bonnes valeurs par relation (≥ 5 % des bonnes), puis les issues par traits."""
    trajectoires = list(trajectoires)
    nat = defaultdict(Counter)
    for t in trajectoires:
        for rel, vals, att in points_de_decision(t):
            for v in vals:
                if meme_reponse(v[1], att) and v[3]:
                    nat[rel][v[3]] += 1
    natures = {r: {n for n, k in c.items() if k >= 0.05 * sum(c.values())} for r, c in nat.items()}
    issues = Counter()
    for t in trajectoires:
        for rel, vals, att in points_de_decision(t):
            issues[(traits_d_un_resultat(vals, rel, natures), issue_d_un_resultat(vals, att))] += 1
    return {"natures": natures, "issues": issues}


def construire_tables(paires_interface, questions_2wiki, trajectoires) -> dict:
    """À quoi ça sert : toutes les tables du groupe, depuis les trois sources d'entraînement.
    Exemple : construire_tables(charger_jsonl(train de l'interface), json train de 2Wiki, charger_jsonl(oracle du train)).
    Ce qu'elle fait : `compter_phrases` + `compter_formes_de_question` + `compter_issues`, et les totaux du modèle de classes."""
    T = compter_phrases(paires_interface)
    T["n_uni"] = sum(T["uni"].values())
    T["n_phrases"] = T["uni"].get(FIN, 1)
    T["formes_de_question"] = compter_formes_de_question(questions_2wiki)
    T.update(compter_issues(trajectoires))
    return T


def main(argv: list[str] | None = None) -> None:
    """Construit `tables.pkl` depuis les sources du train (voir le docstring du module)."""
    import argparse
    p = argparse.ArgumentParser(description="Construit les tables du groupe G6.")
    p.add_argument("--max-paires", type=int, default=None)
    a = p.parse_args(argv)
    DOSSIER.mkdir(parents=True, exist_ok=True)

    def paires():
        for i, x in enumerate(charger_jsonl(DOSSIER / "interface-train.jsonl.gz")):
            if a.max_paires and i >= a.max_paires:
                break
            yield x

    # les questions du train de 2Wiki avec leurs preuves, lues dans le jeu de questions de l'interface (le train.json de 2Wiki fait
    # 700 Mo avec ses contextes : trop lourd à charger) ; les questions tronquées (refus) n'ont pas toutes leurs preuves, écartées
    questions = []
    for x in charger_jsonl(RACINE_POC / "data" / "jeux" / "interface" / "questions-train.jsonl.gz"):
        if not x.get("refus"):
            e = lire_entree(x["entree"])
            questions.append({"question": x["question"], "answer": e["reponse"] or "", "evidences": x["faits"]})
    traj = charger_jsonl(RACINE_POC / "data" / "jeux" / "interaction" / "train.mondeB.jsonl.gz")
    dial = charger_jsonl(RACINE_POC / "data" / "jeux" / "interaction" / "train.dialogues.mondeB.jsonl.gz")
    T = construire_tables(paires(), questions, list(traj) + list(dial))
    with open(CHEMIN_TABLES, "wb") as f:
        pickle.dump(T, f, protocol=pickle.HIGHEST_PROTOCOL)
    print({k: (len(v) if hasattr(v, "__len__") else v) for k, v in T.items()})


if __name__ == "__main__":
    main()
