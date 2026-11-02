"""Les tuteurs du groupe G5b — la suite de G5 (texte, lecture et cohérence des faits ; PLAN-TUTEUR §3, cas 3, 14 + 17 + 18, 15).

Trois chantiers, dans l'ordre demandé :

1. **Le classeur par saut (cas 3)**. Une question de 2Wiki à plusieurs sauts demande une SUITE de relations : « Who is the mother of the
   director of film Polish-Russian War? » demande d'abord `director` (le film → son réalisateur), puis `mother` (le réalisateur → sa mère).
   Le tuteur de G5 rendait un ensemble de relations sans ordre ; ici le tuteur du saut k rend la relation du saut k sachant la question ET la
   relation du saut k − 1 (« début » pour le premier saut, « fin » pour arrêter). La suite complète se lit par un faisceau : chaque suite a
   pour score le produit des probabilités de ses sauts.
2. **« Faut-il vérifier ce fait ? » (cas 14, 17, 18 comme alertes)**. Pour un fait que la base a écrit (sujet, relation, valeurs lues avec
   leurs comptes), deux options [vérifier, accepter] avec un score, à partir de trois signaux de G5 : le conflit d'unicité, la confirmation
   par l'inverse, la date contredite par une parenté.
3. **Le cas 15 sous sa forme du plan (Paris contre Paris, Texas)** : les lieux homonymes de Wikidata (P131, « located in the administrative
   territorial entity ») départagés par les autres lieux et la nationalité de la personne.

Le code de G5 est importé (`tuteurs.g5_texte_lecture`, ses comptes, son lecteur de la base) ; rien n'y est modifié.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from tuteurs import Option
from tuteurs import g5_texte_lecture as g5

# ════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# 1. Le classeur par saut (cas 3)
# ════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

DEBUT = "début"   # la « relation du saut 0 » : le tuteur du premier saut la reçoit comme relation précédente
FIN = "fin"       # l'option « la suite s'arrête ici »
LONGUEUR_MAX = 3  # relations au plus dans une suite (2Wiki en demande 1 ou 2)
SEUIL_SAUT = 1e-3  # une relation sous 0,1 % de probabilité au saut k sort de la liste du saut
LARGEUR_FAISCEAU = 40


def _cle_entite(nom: str) -> str:
    """Le nom d'une entité de preuve sans sa parenthèse finale, en minuscules. Exemple : « Charles Saunders (director) » → « charles saunders »."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", nom).strip().lower()


def suite_de_relations(evidences: list, type_question: str | None = None) -> tuple[str, ...]:
    """La suite des relations qu'une question de 2Wiki demande, saut par saut.

    À quoi ça sert : l'attendu du tuteur des suites.
    Exemple : [(Polish-Russian War, director, Xawery Żuławski), (Xawery Żuławski, mother, Małgorzata Braunek)] → (director, mother) ;
    une comparaison [(Blind Shaft, publication date, 2003), (The Mask of Fu Manchu, publication date, 1932)] → (publication date,) ;
    « Who lived longer » [(A, date of birth), (A, date of death), (B, …), (B, …)] → (date of birth, date of death).
    Ce qu'elle fait : le saut de chaque fait vient du type de la question quand il est donné (2Wiki écrit ses faits dans l'ordre des sauts :
    composition et inférence = un fait par saut ; comparaison = tout au saut 1 ; pont-comparaison = la première moitié au saut 1, le reste au
    saut 2) — les noms ne suffisent pas : « Julia Crawford » (objet) et « Julia Crawford Ivers » (sujet du saut suivant) ; sans type, le saut
    d'un fait = 1 si son sujet n'est l'objet d'aucun fait précédent, sinon le saut de ce fait + 1 (noms comparés sans la parenthèse) ; à
    chaque saut, les relations distinctes rangées par ordre alphabétique (deux relations du même saut — naissance et mort
    pour « lived longer » — n'ont pas d'ordre dans la question) ; les sauts mis bout à bout.
    """
    sauts: list[int] = []
    if type_question in ("compositional", "inference"):
        sauts = list(range(1, len(evidences) + 1))
    elif type_question == "comparison":
        sauts = [1] * len(evidences)
    elif type_question == "bridge_comparison":
        sauts = [1, 1] + [2] * (len(evidences) - 2)
    else:
        for k, (s, r, o) in enumerate(evidences):
            cs = _cle_entite(s)
            parent = next((j for j in range(k) if _cle_entite(evidences[j][2]) == cs), None)
            sauts.append(1 if parent is None else sauts[parent] + 1)
    par_saut: dict[int, set[str]] = defaultdict(set)
    for (s, r, o), h in zip(evidences, sauts):
        par_saut[h].add(r)
    sortie: list[str] = []
    for h in sorted(par_saut):
        sortie.extend(sorted(par_saut[h]))
    return tuple(sortie)


def traits_de_question(question: str) -> list[str]:
    """Les traits d'une question pour le classeur par saut : ses mots sans les noms propres (`g5.mots_de_question`) et leurs paires de mots
    consécutifs. Exemple : « Who is the mother of the director of film X? » → [who, is, the, mother, of, the, director, of, film, who_is,
    is_the, the_mother, mother_of, of_the, the_director, director_of, of_film]."""
    m = g5.mots_de_question(question)
    return m + [f"{a}_{b}" for a, b in zip(m, m[1:])]


def cle_saut(rang: int, precedente: str) -> str:
    """La clé d'un Bayes du classeur par saut : le numéro du saut (0 = le premier) et la relation précédente. Exemple : (1, director) →
    « 1|director ». Le numéro compte : après `father` au saut 1 (« paternal grandfather »), il faut encore `father` ; après `father` au
    saut 2, il faut s'arrêter — avec la relation précédente seule, le classeur repartait pour un troisième `father` (inférence 42,6 % à 1)."""
    return f"{rang}|{precedente}"


@dataclass
class ModeleSauts:
    """Les comptes du classeur par saut : un classeur de Bayes (`g5.Bayes`) par couple (numéro du saut, relation précédente).

    À quoi ça sert : P(relation du saut k | traits de la question, relation du saut k − 1).
    Exemple : `m.ajouter("Who is the mother of the director of film X?", ("director", "mother"))` ajoute trois exemples :
    (début → director), (director → mother), (mother → fin), chacun avec les traits de la question.
    Ce qu'elle fait : `par_precedente[cle_saut(k, r)]` est un Bayes dont les classes sont les relations qui suivent r au saut k (et « fin ») ;
    `par_precedente[r]` le même tous sauts confondus (le repli) ; `par_rang[k]` est le témoin sans la relation précédente : un Bayes par
    numéro de saut seulement.
    """

    par_precedente: dict = field(default_factory=dict)
    par_rang: dict = field(default_factory=dict)
    suites: Counter = field(default_factory=Counter)

    def ajouter(self, question: str, suite: tuple[str, ...]) -> None:
        traits = traits_de_question(question)
        precedentes = (DEBUT,) + suite
        suivantes = suite + (FIN,)
        for k, (p, r) in enumerate(zip(precedentes, suivantes)):
            self.par_precedente.setdefault(cle_saut(k, p), g5.Bayes()).ajouter(r, traits)
            self.par_precedente.setdefault(p, g5.Bayes()).ajouter(r, traits)
            self.par_rang.setdefault(str(k), g5.Bayes()).ajouter(r, traits)
        self.suites["|".join(suite)] += 1

    def vers_json(self) -> dict:
        return {"par_precedente": {k: b.vers_json() for k, b in self.par_precedente.items()},
                "par_rang": {k: b.vers_json() for k, b in self.par_rang.items()}, "suites": dict(self.suites)}

    @classmethod
    def depuis_json(cls, d: dict) -> "ModeleSauts":
        m = cls()
        m.par_precedente = {k: g5.Bayes.depuis_json(b) for k, b in d["par_precedente"].items()}
        m.par_rang = {k: g5.Bayes.depuis_json(b) for k, b in d["par_rang"].items()}
        m.suites = Counter(d["suites"])
        return m


def tuteur_relation_saut(contexte: dict) -> list[Option]:
    """Cas 3 par saut : la relation du saut k sachant la question et la relation du saut k − 1.

    À quoi ça sert : le marcheur (ou le modèle d'interaction) qui vient de suivre `director` demande quelle relation suivre ensuite.
    Exemple : (« Who is the mother of the director of film Polish-Russian War (Film)? », précédente `director`) → [mother 0,99…, …] ;
    précédente `mother` → [fin 0,99…] ; précédente « début » → [director 0,9…, mother …].
    Ce qu'il fait : le Bayes du couple (numéro du saut, relation précédente) (`cle_saut`) sur `traits_de_question` ; garde les options
    au-dessus de 0,1 % ; un couple jamais vu au train → le Bayes de la relation précédente tous sauts confondus, puis celui du numéro du
    saut, sinon liste vide.
    Contexte : {"question", "precedente" (une relation ou « début »), "modele" (`ModeleSauts`), "rang" (le numéro du saut, 0 = premier)}.
    """
    modele: ModeleSauts = contexte["modele"]
    bayes = None
    if contexte.get("rang") is not None:
        bayes = modele.par_precedente.get(cle_saut(contexte["rang"], contexte["precedente"]))
    if bayes is None:
        bayes = modele.par_precedente.get(contexte["precedente"])
    if bayes is None:
        bayes = modele.par_rang.get(str(contexte.get("rang", "")))
        if bayes is None:
            return []
    traits = traits_de_question(contexte["question"])
    return [Option(r, p, "comptes") for r, p in bayes.rang(traits) if p >= SEUIL_SAUT]


def temoin_relation_rang(contexte: dict) -> list[Option]:
    """Le témoin du tuteur par saut : la relation du saut k sachant la question et le NUMÉRO du saut seulement (pas la relation d'avant).
    Exemple : (« Who is the mother of the director of film X? », rang 1) → le Bayes de tous les deuxièmes sauts du train."""
    modele: ModeleSauts = contexte["modele"]
    bayes = modele.par_rang.get(str(contexte["rang"]))
    if bayes is None:
        return []
    return [Option(r, p, "comptes") for r, p in bayes.rang(traits_de_question(contexte["question"])) if p >= SEUIL_SAUT]


def _faisceau(question: str, modele: ModeleSauts, par_rang: bool) -> list[tuple[tuple[str, ...], float]]:
    """Les suites complètes de relations, chacune avec le produit des probabilités de ses sauts, de la plus probable à la moins probable."""
    vivantes: list[tuple[tuple[str, ...], float]] = [((), 1.0)]
    finies: list[tuple[tuple[str, ...], float]] = []
    for rang in range(LONGUEUR_MAX + 1):
        suivantes = []
        for suite, p in vivantes:
            ctx = {"question": question, "precedente": suite[-1] if suite else DEBUT, "modele": modele, "rang": rang}
            options = temoin_relation_rang(ctx) if par_rang else tuteur_relation_saut(ctx)
            for o in options:
                if o.valeur == FIN:
                    if suite:
                        finies.append((suite, p * o.score))
                elif rang < LONGUEUR_MAX:
                    suivantes.append((suite + (o.valeur,), p * o.score))
        suivantes.sort(key=lambda x: -x[1])
        vivantes = suivantes[:LARGEUR_FAISCEAU]
        if not vivantes:
            break
    finies.sort(key=lambda x: -x[1])
    return finies


def tuteur_suite_relations(contexte: dict) -> list[Option]:
    """Cas 3, la suite complète des relations d'une question, par le classeur par saut.

    À quoi ça sert : le plan entier d'une question avant de marcher (quelles relations suivre, dans quel ordre).
    Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → [(director, mother) 0,98, (mother,) …] ;
    « Which film came out first, Blind Shaft or The Mask Of Fu Manchu? » → [(publication date,) 0,99…].
    Ce qu'il fait : un faisceau de largeur 40 sur `tuteur_relation_saut` (début → saut 1 → … → fin, 3 relations au plus) ; une option par
    suite finie, valeur = le tuple des relations, score = le produit des probabilités des sauts. Contexte : {"question", "modele"}.
    """
    return [Option(s, p, "comptes") for s, p in _faisceau(contexte["question"], contexte["modele"], par_rang=False)]


def temoin_suite_rang(contexte: dict) -> list[Option]:
    """Témoin : la même chose avec le classeur par numéro de saut (sans la relation précédente)."""
    return [Option(s, p, "comptes") for s, p in _faisceau(contexte["question"], contexte["modele"], par_rang=True)]


def temoin_suite_frequence(contexte: dict) -> list[Option]:
    """Témoin naïf : toutes les suites vues au train, rangées par fréquence, sans lire la question. Exemple : [(director, date of birth)
    0,12, (date of birth,) 0,09, …]."""
    modele: ModeleSauts = contexte["modele"]
    n = sum(modele.suites.values())
    return [Option(tuple(s.split("|")), k / n, "comptes") for s, k in modele.suites.most_common()]


def temoin_suite_ensemble_g5(contexte: dict) -> list[Option]:
    """Témoin de G5 : le classeur sans ordre de G5 (`g5.tuteur_relation_question`) rend des relations ; on en fait des suites de 1 ou 2
    relations (toutes les permutations des 4 premières, plus les suites de la même relation deux fois), score = produit des probabilités.
    Ce que G5 aurait offert sans le saut. Contexte : {"question", "bayes" (le Bayes de G5)}."""
    opts = sorted(g5.tuteur_relation_question(contexte), key=lambda o: -o.score)[:4]
    sortie = [Option((o.valeur,), o.score, "comptes") for o in opts]
    for a in opts:
        for b in opts:
            sortie.append(Option((a.valeur, b.valeur), a.score * b.score, "comptes"))
    return sortie


# ════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# 2. « Faut-il vérifier ce fait ? » (les signaux des cas 14, 17, 18 comme alertes)
# ════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

RELATIONS_PARENTE_DATEES = ("father", "mother", "child")


def tete_par_compte(contexte: dict) -> list[int]:
    """Les valeurs de compte maximal (ce qu'un lecteur prendrait). Exemple : [pakistan 2, australia 2] → [238, 1207]."""
    if not contexte["valeurs"]:
        return []
    haut = max(v["compte"] for v in contexte["valeurs"])
    return [v["id"] for v in contexte["valeurs"] if v["compte"] == haut]


def _parente_contredite(lecteur, sujets: list[int], relation: str, valeur: int) -> bool | None:
    """La valeur d'une parenté contredit-elle les dates ? Un père (une mère) né moins de 12 ans avant le sujet, une mère morte avant sa
    naissance, un père mort plus d'un an avant, un enfant né moins de 12 ans après lui. None si une des deux naissances manque.
    Exemple : Fritz Lang (né en 1890) →child→ Gustaf Gründgens (né en 1899) → vrai."""
    n_sujet = g5._annee_lue(lecteur, sujets, "date of birth")
    if n_sujet is None:
        return None
    n_v = g5._annee_lue(lecteur, [valeur], "date of birth")
    if relation in ("father", "mother"):
        m_v = g5._annee_lue(lecteur, [valeur], "date of death")
        if n_v is None and m_v is None:
            return None
        if n_v is not None and n_v > n_sujet - g5.ECART_PARENT_ENFANT:
            return True
        if relation == "mother" and m_v is not None and m_v < n_sujet:
            return True
        if relation == "father" and m_v is not None and m_v < n_sujet - 1:
            return True
        return False
    if n_v is None:
        return None
    return n_v < n_sujet + g5.ECART_PARENT_ENFANT


def signaux_de_verification(contexte: dict) -> dict:
    """Les trois signaux de G5 (et l'égalité en tête) pour un fait lu dans la base, en clair.

    À quoi ça sert : l'entrée du tuteur « faut-il vérifier ce fait ? » ; chaque signal vaut None quand il ne s'applique pas.
    Exemple : (William II of Dampierre, mother) avec [guy ii 1, mathilde of bourbon 1] → {conflit: True (deux groupes de compte 1),
    inverse: « confirmée » (mathilde of bourbon, l'une des deux têtes, est la femme du père), date: « cohérente », égalité: True}.
    Ce qu'elle fait :
    - `conflit` (cas 17) : relation à une seule valeur et deuxième groupe de graphies ≥ moitié du premier (`g5.conflit`) ;
    - `inverse` (cas 18) : pour une parenté, une valeur de tête par compte est-elle aussi donnée par deux faits (`g5.valeurs_par_l_inverse`) :
      « confirmée », « autre » (l'inverse donne autre chose), « vide » (l'inverse ne donne rien) ;
    - `date` (cas 14) : pour une parenté, la tête contredit-elle les naissances (`_parente_contredite`) : « contredite » / « cohérente » ;
      pour une date, la tête contredit-elle un autre fait daté (`g5.contradictions_de_date`) : « contredite » (une autre valeur y échappe),
      « contredite sans alternative » (aucune n'y échappe : c'est l'autre fait qu'il faut soupçonner, 65 / 65 chez G5), « cohérente » ;
    - `égalité` : deux valeurs ou plus au compte maximal (observable sans corrigé ; le banc appelle « ambigu » un fait juste dans ce cas).
    """
    lecteur = contexte["lecteur"]
    relation, sujets = contexte["relation"], contexte["sujets"]
    tete = tete_par_compte(contexte)
    s: dict = {"conflit": None, "inverse": None, "date": None, "égalité": len(tete) >= 2 if tete else None}
    if not tete:
        return s
    if relation in g5.FONCTIONNELLES:
        s["conflit"] = g5.conflit(contexte)
    if relation in g5.INVERSES:
        inv = g5.valeurs_par_l_inverse(lecteur, sujets, relation)
        if not inv:
            s["inverse"] = "vide"
        elif any(lecteur.meme_chose(t, i) for t in tete for i in inv):
            s["inverse"] = "confirmée"
        else:
            s["inverse"] = "autre"
    if relation in RELATIONS_PARENTE_DATEES:
        c = [_parente_contredite(lecteur, sujets, relation, t) for t in tete]
        if any(x is True for x in c):
            s["date"] = "contredite"
        elif any(x is False for x in c):
            s["date"] = "cohérente"
    elif relation in g5.RELATIONS_DATES:
        a = lecteur.annee(tete[0])
        if a is not None:
            if g5.contradictions_de_date(lecteur, sujets, relation, a):
                s["date"] = "contredite sans alternative" if g5.contradictions_sans_alternative(contexte) else "contredite"
            else:
                s["date"] = "cohérente"
    return s


SIGNAUX_ALERTE = ("conflit", "inverse", "date")   # les trois signaux du tuteur ; « égalité » s'ajoute dans la variante


def cle_de_signaux(signaux: dict, avec_egalite: bool = False) -> str:
    """La case de la table des alertes. Exemple : {conflit: True, inverse: "autre", date: None} → « conflit=1|inverse=autre|date=- »."""
    noms = SIGNAUX_ALERTE + (("égalité",) if avec_egalite else ())

    def f(v):
        return "-" if v is None else ("1" if v is True else "0" if v is False else str(v))
    return "|".join(f"{n}={f(signaux.get(n))}" for n in noms)


def regler_table(cases: list[tuple[str, bool]], m: float = 5.0) -> dict:
    """La table des alertes : pour chaque case de signaux, la part de faits mal lus, lissée vers la part globale (estimation m : (erreurs +
    m × part globale) / (faits + m)). Exemple : 516 faits « conflit=1 », 199 mal lus, part globale 0,05 → (199 + 0,25) / 521 = 0,38."""
    total: Counter = Counter()
    erreurs: Counter = Counter()
    for cle, faux in cases:
        total[cle] += 1
        erreurs[cle] += faux
    globale = sum(erreurs.values()) / max(1, sum(total.values()))
    return {"globale": globale, "cases": {c: (erreurs[c] + m * globale) / (total[c] + m) for c in total},
            "effectifs": {c: [total[c], erreurs[c]] for c in total}}


def tuteur_verification(contexte: dict) -> list[Option]:
    """« Faut-il vérifier ce fait ? » : deux options, [vérifier, accepter], avec un score.

    À quoi ça sert : le lecteur (le marcheur, le modèle d'interaction, la consolidation de l'ingestion) qui lit la valeur d'un fait sait s'il
    peut la prendre telle quelle ou s'il doit la vérifier (relire la phrase, demander l'inverse, poser une question de clarification).
    Exemple : (Polish-Russian War, director) [xawery żuławski 3] → aucun signal (case « conflit=-|inverse=-|date=- ») → [accepter 0,9…,
    vérifier 0,0…] ; un père en conflit d'unicité dont l'inverse donne autre chose → [vérifier 0,6…, accepter 0,3…].
    Ce qu'il fait : `signaux_de_verification`, puis la part de faits mal lus de la case (`contexte["table"]`, réglée par `regler_table`
    sur des faits tenus à part) ; une case jamais vue → la part globale. `contexte["avec_egalite"]` ajoute l'égalité en tête aux signaux.
    """
    table = contexte["table"]
    sig = contexte.get("signaux") or signaux_de_verification(contexte)
    p = table["cases"].get(cle_de_signaux(sig, contexte.get("avec_egalite", False)), table["globale"])
    return [Option("vérifier", p, "état"), Option("accepter", 1.0 - p, "état")]


def lecture_avec_politique(contexte: dict, alerte: bool) -> list[int]:
    """La politique « si alerte, prendre la valeur confirmée par l'inverse, sinon le compte » : les valeurs que le lecteur prend.

    Exemple : (William II of Dampierre, mother) en alerte : l'inverse (conjoint du père, mère des frères) donne {mathilde of bourbon, …} ;
    des valeurs lues, seule `mathilde of bourbon` est confirmée → [mathilde of bourbon]. Sans alerte, ou sans valeur confirmée → la tête par
    compte (`tete_par_compte`, deux valeurs ou plus en cas d'égalité).
    Ce qu'elle fait : parmi les valeurs lues que l'inverse donne aussi (`Lecteur.meme_chose`), celles de compte maximal.
    """
    if not alerte or contexte["relation"] not in g5.INVERSES:
        return tete_par_compte(contexte)
    lecteur = contexte["lecteur"]
    inv = g5.valeurs_par_l_inverse(lecteur, contexte["sujets"], contexte["relation"])
    confirmees = [v for v in contexte["valeurs"] if any(lecteur.meme_chose(v["id"], i) for i in inv)]
    if not confirmees:
        return tete_par_compte(contexte)
    haut = max(v["compte"] for v in confirmees)
    return [v["id"] for v in confirmees if v["compte"] == haut]


# ════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# 3. Le cas 15 sous sa forme du plan : choisir entre des lieux homonymes (Paris contre Paris, Texas)
# ════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════

_PONCTUATION = re.compile(r"[^\w]+", re.UNICODE)


def forme_normalisee(nom: str) -> str:
    """Un nom en minuscules, la ponctuation remplacée par des espaces — la graphie des nœuds de la base.
    Exemple : « Paris, Texas » → « paris texas » ; « Louis-Alexandre Berthier » → « louis alexandre berthier »."""
    return " ".join(_PONCTUATION.sub(" ", nom.lower()).split())


def noms_d_un_englobant(titre: str) -> set[str]:
    """Les écritures sous lesquelles un englobant peut apparaître dans les faits d'une personne : le titre entier, la partie avant la virgule,
    sans parenthèse. Exemple : « Lamar County, Texas » → {« lamar county texas », « lamar county »} ; « Georgia (U.S. state) » → {« georgia »}."""
    t = re.sub(r"\s*\([^)]*\)\s*$", "", titre)
    sortie = {forme_normalisee(t)}
    if "," in t:
        sortie.add(forme_normalisee(t.split(",")[0]))
    return {s for s in sortie if s}


POIDS_ANCIENNETE = 1.0     # par unité de −log(numéro Q) : un élément créé tôt dans Wikidata est le sens principal du nom
POIDS_ACCORD_PAYS = 5.0    # le pays du candidat est un pays du contexte (réglé sur les questions de rang pair : grille 0–8, voir le banc)
POIDS_ACCORD_REGION = 0.0  # un englobant infranational (État, comté) nommé dans le contexte : 0 au réglage (85,5 % à 1 contre 85,4 % à 1
#                            ou 2 et 85,2 % à 3 — le contexte lu dans la base nomme rarement la région)


def tuteur_lieu_homonyme(contexte: dict) -> list[Option]:
    """Cas 15 (forme du plan) : un nom de lieu lu (« Paris ») désigne plusieurs lieux ; le bon est celui dont les englobants s'accordent avec
    les autres faits de la personne.

    À quoi ça sert : lire « born in Memphis » chez un Américain → `Memphis, Tennessee` plutôt que `Memphis, Egypt` ; l'ingestion écrirait
    alors le bon nœud et son lien `dans`.
    Exemple réel (2Wiki dev, Steve Cohen, place of birth « Memphis », nationalité lue dans la base « united states ») : candidats
    Memphis, Egypt (Q5715 : −log 5715 = −8,65) et Memphis, Tennessee (Q16563 : −log 16563 + 5 = −9,71 + 5 = −4,71) →
    [Memphis, Tennessee −4,71, Memphis, Egypt −8,65, Memphis, Alabama …]. Le témoin par ancienneté met l'Égypte en tête. « Paris, Texas »
    (Q830149) contre Paris (Q90) : l'écart d'ancienneté vaut 9,1 ; le pays seul (+5) ne le comble pas.
    Ce qu'il fait : score = −POIDS_ANCIENNETE × log(numéro Q) (l'ordre de création dans Wikidata : les grandes villes ont les petits
    numéros) + POIDS_ACCORD_PAYS si un de ses pays (P17 le long de la chaîne P131) est dans le contexte + POIDS_ACCORD_REGION si un de ses
    englobants infranationaux (chaîne P131) y est.
    Contexte : {"candidats": [{"q", "titre", "faits", "pays": [noms], "regions": [noms]}], "contexte": {noms normalisés : poids},
    "poids" (facultatif : (ancienneté, pays, région) pour le réglage)}.
    """
    pa, pp, pr = contexte.get("poids") or (POIDS_ANCIENNETE, POIDS_ACCORD_PAYS, POIDS_ACCORD_REGION)
    lieux = contexte["contexte"]
    sortie = []
    for c in contexte["candidats"]:
        s = -pa * math.log(c["q"])
        if any(p in lieux for p in c["pays"]):
            s += pp
        if any(r in lieux for r in c["regions"]):
            s += pr
        sortie.append(Option(c["q"], s, "état"))
    return sortie


def temoin_lieu_anciennete(contexte: dict) -> list[Option]:
    """Témoin : les mêmes candidats rangés par numéro Q seul (le plus ancien dans Wikidata d'abord), sans lire la personne."""
    return tuteur_lieu_homonyme({**contexte, "poids": (1.0, 0.0, 0.0)})


def temoin_lieu_faits(contexte: dict) -> list[Option]:
    """Témoin : les candidats rangés par nombre de faits Wikidata (le lieu le plus décrit d'abord)."""
    return [Option(c["q"], math.log1p(c["faits"]), "comptes") for c in contexte["candidats"]]


def temoin_lieu_naif(contexte: dict) -> list[Option]:
    """Témoin naïf : tous les lieux de ce nom, dans l'ordre alphabétique de leur titre (aucune information sur le sens)."""
    return [Option(c["q"], -k, "types") for k, c in enumerate(sorted(contexte["candidats"], key=lambda c: (c["titre"], c["q"])))]
