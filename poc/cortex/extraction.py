"""La logique du modèle d'ingestion — JALON-EXTRACTEUR.md.

Transforme une phrase analysée grammaticalement en ce que le graphe attend :
des notions, des groupes de notions candidats, et des triplets `(a, rôle, b)`.

Ce module ne connaît pas spaCy. Il travaille sur la sortie de `analyse.py`, ce
qui permet de le tester sans analyseur et de changer d'analyseur sans le
réécrire.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Catégories qui deviennent des notions (décision Q4 de JALON-EXTRACTEUR).
# Les adjectifs et adverbes en font partie : sans eux, les détours de 2.4.4
# — `bleue ◀── souris ──▶ court` — n'auraient rien à quoi s'accrocher.
CATEGORIES_NOTION: frozenset[str] = frozenset({"NOUN", "PROPN", "VERB", "ADJ", "ADV"})

# Les catégories écartées ne le sont pas par une liste de mots : leur nature
# grammaticale les exclut. Et elles ne sont pas perdues — elles sont consommées
# par l'extraction des rôles, c'est « in » qui dit que « kitchen » est un lieu.


# Pas `frozen=True` (28 octobre 2026, second audit d'optimisation §1.2) : une dataclass gelée passe par `object.__setattr__` pour
# chaque champ ; construire un `Mot` coûtait 1 230 ns, 92 % de la relecture d'une part d'analyse. Non gelée, 280 ns en positionnel.
# `unsafe_hash=True` garde le hachage par valeur de la version gelée (même fonction : le hachage du tuple des sept champs), donc les
# ensembles et les clés de dictionnaire se comportent pareil. Ce qui est perdu : l'erreur si on assigne un champ. Aucun code ne le
# fait (il lèverait aujourd'hui) : un `Mot` ne se modifie pas, on en construit un nouveau.
@dataclass(slots=True, unsafe_hash=True)
class Mot:
    """Un mot analysé. C'est le contrat entre `analyse.py` et ce module."""

    forme: str          # tel qu'écrit dans le texte
    base: str           # forme de base — « ate » -> « eat »
    categorie: str      # NOUN, VERB, ADJ, ADV, PROPN, DET, ADP…
    relation: str       # de quel titre il dépend de son gouverneur
    gouverneur: int     # position du mot dont il dépend ; -1 pour la racine
    traits: str = ""    # temps, nombre, degré… — pour le chemin, pas le graphe
    prefixe: str = ""   # la préposition qui l'introduit, si elle existe

    def est_notion(self) -> bool:
        return self.categorie in CATEGORIES_NOTION


# --- Les rôles ---------------------------------------------------------

# Table de correspondance relation grammaticale -> rôle (JALON-EXTRACTEUR, 3.4).
#
# La relation grammaticale ne suffit pas : le même « sujet » donne deux rôles
# différents selon la voix du verbe.
#
#     « le chat mange la souris »             chat sujet d'un actif   -> agent
#     « la souris est mangée par le chat »    souris sujet d'un passif -> patient
#
# D'où le traitement à part de `nsubj` et `nsubjpass` dans `role()`.
ROLES_DIRECTS: dict[str, str] = {
    "nsubj": "agent",           # corrigé en patient si le verbe est passif
    "nsubjpass": "patient",
    "csubj": "agent",
    "dobj": "patient",
    "obj": "patient",
    "attr": "attribut",
    "acomp": "attribut",
    "iobj": "beneficiaire",
    "dative": "beneficiaire",
    "amod": "attribut",         # épithète — « souris bleue »
    "advmod": "maniere",        # « mange vite »
    "npadvmod": "moment",      # pas « temps » : c'est un rôle RÉSERVÉ de takalaya (lib.rs RESERVED), qui refuse tout mot du texte
    "poss": "possession",
    "nmod": "possession",
    "compound": "composant",    # à l'intérieur d'un groupe nominal
    "agent": "agent",           # le « par » d'un passif
    "cop_sujet": "identite",    # « X is Y » — la relation de définition
    "appos": "identite",        # « Paris, the capital of France »
    "relcl": "qualifie",        # « the man who came » — came qualifie man
    "acl": "qualifie",
    "advcl": "circonstance",
    "xcomp": "complement",      # « he wants to eat »
    "ccomp": "complement",
    "pcomp": "complement",
}

# Pour les compléments introduits par une préposition, c'est la préposition qui
# décide. Limite connue et acceptée : « with a knife » est un instrument,
# « with a friend » un accompagnement — même préposition, deux rôles.
ROLES_PREPOSITION: dict[str, str] = {
    "in": "lieu", "at": "lieu", "on": "lieu", "into": "lieu",
    "inside": "lieu", "near": "lieu", "from": "origine", "to": "destination",
    "with": "instrument", "by": "moyen", "using": "instrument",
    "during": "moment", "before": "moment", "after": "moment", "since": "moment",
    "until": "moment", "for": "but", "about": "sujet", "of": "possession",
    "against": "opposition", "without": "privation",
}

ROLE_DEFAUT = "lie"             # relation reconnue, rôle non déterminé

# Ce que la copule dit du sujet sans dire de quelle sorte il est : un adjectif ou un participe (« was married », « is known as »,
# « was active »), ou un nom de rapport à un autre suivi de son complément (« a member of the band », « the son of Y », « part of the
# series », « a graduate of Yale »). Ce n'est pas `identite` (« X est un N ») : sur wikidata-test, ces valeurs faisaient la moitié des
# métiers « vraiment faux » du banc (member 109, married 62, able 57, active 54, know 38, part 29, old 29…, 26 octobre 2026).
# Témoin : `CORTEX_SANS_CORRECTION=identite_non_attribut`.
ROLE_QUALITE = "qualite"
NOMS_DE_RAPPORT: frozenset[str] = frozenset({
    "member", "part", "one", "son", "daughter", "brother", "sister", "father", "mother", "child", "wife", "husband", "spouse", "friend",
    "fan", "native", "resident", "recipient", "alumnus", "alumna", "graduate", "descendant", "grandson", "granddaughter", "nephew", "niece",
    "cousin", "uncle", "aunt", "grandfather", "grandmother", "stepson", "stepdaughter", "stepfather", "stepmother", "widow", "widower",
    "heir", "sibling", "twin", "name", "pseudonym", "nickname", "home", "birthplace", "subject", "kind", "type", "sort",
})
PREPOSITIONS_DE_RAPPORT = frozenset({"of", "to"})

# Le mot qui introduit une proposition subordonnée décide de sa nature.
#
#     « Robert court PENDANT QU'il chante »   -> simultané
#     « Robert court PUIS il chante »         -> séquence
#     « SI il pleut, le match est annulé »    -> condition
#
# Sans lui, les trois donnent la même arête `circonstance` et **la phrase n'est
# plus reconstituable** : on sait que deux actions sont liées, pas comment.
# C'est l'information que porte le mouvement du chemin.
MARQUEURS: dict[str, str] = {
    "while": "simultane", "as": "simultane", "meanwhile": "simultane",
    "when": "moment", "whenever": "moment", "once": "moment",
    "then": "sequence", "afterwards": "sequence", "later": "sequence",
    "after": "apres", "before": "avant", "until": "jusqu_a", "since": "depuis",
    "if": "condition", "unless": "condition_negative", "whether": "alternative",
    "because": "cause", "as_cause": "cause", "so": "consequence",
    "although": "concession", "though": "concession", "whereas": "opposition",
    "but": "opposition", "and": "conjonction", "or": "alternative",
    "that": "complement", "which": "qualifie", "who": "qualifie",
}


def role(mot: Mot, verbe_passif: bool = False) -> str | None:
    """Le rôle d'un mot vis-à-vis de son gouverneur, ou None s'il n'en a pas.

    `verbe_passif` porte l'information que la relation grammaticale seule ne
    donne pas : un sujet d'actif est agent, un sujet de passif est patient.
    """
    if mot.relation == "nsubj" and verbe_passif:
        return "patient"
    # Une subordonnée porte son marqueur dans `prefixe` : c'est lui qui dit la
    # nature du lien, pas la relation grammaticale.
    if mot.relation in ("advcl", "acl", "conj", "dep") and mot.prefixe:
        precis = MARQUEURS.get(mot.prefixe)
        if precis:
            return precis
    if mot.relation == "pobj":
        # Le complément d'agent d'un passif — « mangée **par** le chat » — est
        # marqué à part par l'analyseur : la préposition porte la relation
        # `agent`, pas `prep`. Sans ce cas, le vrai agent d'une phrase passive
        # est perdu, et le critère 3.3 du jalon — un chemin indépendant de
        # l'ordre des mots — tombe.
        if mot.prefixe == "\x00agent":
            return "agent"
        if mot.prefixe:
            return ROLES_PREPOSITION.get(mot.prefixe, ROLE_DEFAUT)
    return ROLES_DIRECTS.get(mot.relation)


# --- Les triplets ------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Triplet:
    """`(source, rôle, cible)` — l'unité que le comptage enregistre.

    `traits` n'entre pas dans le graphe (3bis.3 de JALON-EXTRACTEUR) : le graphe
    est du savoir général, qu'une phrase ait dit « ate » plutôt que « eats » est
    un détail d'occurrence. Le champ est là pour la lecture d'une question, où
    le chemin doit tout conserver.
    """

    source: str
    role: str
    cible: str
    traits: str = ""
    negation: bool = False
    # La position du gouverneur (`cible`) dans la phrase, -1 si inconnue. Ajoutée pour l'ingestion dans takalaya (phase 3) :
    # deux phrases d'un même document qui emploient le même verbe font deux événements, pas un ; le lemme seul ne le dit pas.
    position: int = -1
    # Pour un nom coordonné à l'attribut d'une copule (« was a Polish comedian, singer and actor » : singer, actor), la base de
    # l'attribut (« comedian ») ; vide sinon. L'ingestion décide par elle quels membres de liste elle écrit
    # (`sujets_des_attributs_coordonnes`, `ingestion/regles/lieux.membre_de_liste_admis`).
    coordonne_a: str = ""


def normaliser_copules(mots: list[Mot]) -> list[Mot]:
    """Fait porter la structure par l'attribut plutôt que par le verbe « être ».

    **Sans ça, toutes les définitions sont perdues**, et c'est la structure la
    plus importante d'un graphe de connaissances :

        « Machine learning is a field of computer science »
            learning  nsubj -> be        be est la RACINE et n'est pas une notion
            field     attr  -> be        les deux se rattachent à elle

    En remontant depuis `be`, on tombe sur la racine et on s'arrête : les deux
    triplets disparaissent. Or c'est exactement la phrase qui définit
    `machine learning`.

    On redirige donc les dépendants de la copule vers son attribut, et le sujet
    reçoit le rôle `identite` — la relation de définition.

    C'est aussi le traitement retenu par les grammaires de dépendances
    universelles, où la copule n'est jamais la tête d'une proposition.
    """
    attributs = {
        m.gouverneur: i for i, m in enumerate(mots)
        if m.relation in ("attr", "acomp") and m.gouverneur >= 0
        and mots[m.gouverneur].categorie == "AUX"
    }
    if not attributs:
        return mots

    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.gouverneur in attributs:
            nouveau = attributs[m.gouverneur]
            if nouveau == i:
                sortie[i] = Mot(**{**_champs(m), "gouverneur": -1})
            else:
                relation = "cop_sujet" if m.relation in ("nsubj", "nsubjpass") else m.relation
                sortie[i] = Mot(**{**_champs(m), "gouverneur": nouveau,
                                   "relation": relation})
    return sortie


def _triplet_champs(t: Triplet) -> dict:
    return {"source": t.source, "role": t.role, "cible": t.cible, "traits": t.traits, "negation": t.negation, "position": t.position,
            "coordonne_a": t.coordonne_a}


def _champs(m: Mot) -> dict:
    return {
        "forme": m.forme, "base": m.base, "categorie": m.categorie,
        "relation": m.relation, "gouverneur": m.gouverneur,
        "traits": m.traits, "prefixe": m.prefixe,
    }


def propager_coordinations(mots: list[Mot]) -> list[Mot]:
    """Donne aux membres d'une énumération le rôle du premier.

    Mesuré : la coordination est **le plus gros trou** de l'extraction — 9,4 %
    des relations, plus que toutes les autres pertes réunies.

        « cats and dogs eat fish »
            cats  nsubj -> eat        cats reçoit bien « agent »
            dogs  conj  -> cats       dogs ne reçoit rien

    Sans cette propagation, **dans toute énumération seul le premier élément est
    relié**. Un article encyclopédique en est plein.

    La coordination n'est pas un rôle, c'est un héritage : un membre reprend la
    relation et le gouverneur de celui auquel il se coordonne.
    """
    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.relation != "conj" or not (0 <= m.gouverneur < len(mots)):
            continue
        source, vus = m.gouverneur, set()
        # Les énumérations s'enchaînent : « a, b and c » coordonne c à b, b à a.
        while (0 <= source < len(sortie) and source not in vus
               and sortie[source].relation == "conj"):
            vus.add(source)
            source = sortie[source].gouverneur
        if 0 <= source < len(sortie):
            modele = sortie[source]
            sortie[i] = Mot(**{**_champs(m), "relation": modele.relation,
                               "gouverneur": modele.gouverneur,
                               "prefixe": modele.prefixe})
    return sortie


def propager_sujets(mots: list[Mot]) -> list[Mot]:
    """Donne son sujet à un verbe qui n'en a pas mais qui en partage un.

    « Robert runs and sings » : `sings` est coordonné à `runs`, et **son sujet
    est le même**. Sans cette propagation, `sings` n'a aucun agent et la phrase
    devient irreconstituable — on sait que Robert court, pas qu'il chante.

    Vaut aussi pour la subordination : « Robert court pendant qu'il chante »,
    où `chante` a bien un sujet propre — mais un pronom, que rien ne relie
    encore à Robert (voir les limites du jalon).
    """
    sujets: dict[int, int] = {}
    for i, m in enumerate(mots):
        if m.relation in ("nsubj", "nsubjpass", "cop_sujet") and m.gouverneur >= 0:
            sujets.setdefault(m.gouverneur, i)

    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.categorie != "VERB" or m.gouverneur < 0:
            continue
        if m.relation not in ("conj", "advcl", "dep", "xcomp"):
            continue
        propre = sujets.get(i)
        # Un verbe qui a déjà un sujet **nommé** n'a besoin de rien. Mais un
        # sujet pronominal ne désigne personne dans le graphe : « Robert peut
        # nager mais **il** ne peut pas voler » perd Robert sur le second verbe.
        # Reprendre le sujet du coordonnant couvre le cas courant sans modèle de
        # coréférence — voir les limites du jalon pour ce que ça ne couvre pas.
        if propre is not None and mots[propre].categorie != "PRON":
            continue
        source = sujets.get(m.gouverneur)
        if source is None or mots[source].categorie == "PRON":
            continue
        sujet = mots[source]
        sortie.append(Mot(
            forme=sujet.forme, base=sujet.base, categorie=sujet.categorie,
            relation="nsubj", gouverneur=i, traits=sujet.traits,
        ))
    return sortie


def triplets(mots: list[Mot]) -> list[Triplet]:
    """Les triplets d'une phrase analysée.

    Un triplet est émis quand **les deux extrémités sont des notions**. Un mot
    qui dépend d'un déterminant ou d'une préposition ne produit rien : c'est le
    gouverneur porteur de sens qu'on cherche, et il faut donc remonter la chaîne
    quand un mot outil s'interpose.
    """
    origine = normaliser_copules(mots)
    # L'arête de coordination doit être relevée **avant** la propagation, qui la
    # détruit en faisant hériter le coordonné de son coordonnant. Sans elle,
    # « Robert peut nager MAIS ne peut pas voler » perd l'opposition, et
    # « le chat mange PUIS dort » perd la séquence — c'est-à-dire tout le
    # mouvement du chemin.
    coordinations = [
        Triplet(source=m.base,
                role=MARQUEURS.get(m.prefixe, "conjonction"),
                cible=origine[m.gouverneur].base,
                traits=m.traits)
        for m in origine
        if m.relation == "conj" and 0 <= m.gouverneur < len(origine)
        and m.est_notion() and origine[m.gouverneur].est_notion()
    ]
    coordinations = [Triplet(**{**_triplet_champs(t), "position": m.gouverneur})
                     for t, m in zip(coordinations, (m for m in origine if m.relation == "conj" and 0 <= m.gouverneur < len(origine)
                                                      and m.est_notion() and origine[m.gouverneur].est_notion()))]
    propages = propager_coordinations(propager_sujets(origine))
    membres_de_liste = sujets_des_attributs_coordonnes(mots)
    attribut_du_membre = {len(propages) + k: mots[a].base for k, (_, a) in enumerate(membres_de_liste)}
    mots = propages + [m for m, _ in membres_de_liste]
    passifs = _verbes_passifs(mots)
    nies = _verbes_nies(mots)
    sortie: list[Triplet] = []

    for i, mot in enumerate(mots):
        if not mot.est_notion() or mot.gouverneur < 0:
            continue
        cible = _gouverneur_porteur(mots, mot.gouverneur)
        if cible is None:
            continue
        r = role(mot, verbe_passif=cible in passifs)
        if r is None:
            continue
        if r == "identite" and mot.relation == "cop_sujet" and not _attribut_de_sorte(mots, cible):
            r = ROLE_QUALITE
        sortie.append(Triplet(
            source=mot.base,
            role=r,
            cible=mots[cible].base,
            traits=mot.traits,
            negation=cible in nies,
            position=cible,
            coordonne_a=attribut_du_membre.get(i, ""),
        ))
    vus = {(t.source, t.role, t.cible) for t in sortie}
    sortie.extend(t for t in coordinations if (t.source, t.role, t.cible) not in vus)
    return sortie


def _attribut_de_sorte(mots: list[Mot], a: int) -> bool:
    """L'attribut `a` d'une copule dit-il de quelle sorte est le sujet (`identite`), ou une qualité, un rapport (`qualite`) ?

    Exemple : « X was an American lawyer » → vrai (lawyer) ; « X is an Israeli academic » → vrai (l'adjectif après « an » est un nom) ;
    « X was married to Y » → faux (un participe) ; « X was a member of the
    Kabaret Tey » → faux (un nom de rapport et son complément « of ») ; « X is a member » → vrai (sans complément, rien ne le distingue).
    Ce qu'elle fait : faux si l'attribut n'est pas un nom (NOUN, PROPN), sauf un adjectif à article indéfini ; faux si la tête de sa base est dans `NOMS_DE_RAPPORT` et qu'il a
    un complément introduit par « of » ou « to » ; vrai sinon, et toujours vrai quand la correction est coupée (`identite_non_attribut`).
    """
    from cortex.comptage import correction_active   # import tardif : comptage importe ce module
    if not correction_active("identite_non_attribut"):
        return True
    m = mots[a]
    if m.categorie not in ("NOUN", "PROPN"):
        # « an Israeli academic », « a liberal » : l'adjectif précédé d'un article indéfini est employé comme nom
        return m.categorie == "ADJ" and any(x.gouverneur == a and x.relation == "det" and x.base in ("a", "an") for x in mots)
    if m.base.split(" ")[-1] in NOMS_DE_RAPPORT:
        return not any(x.gouverneur == a and x.relation == "prep" and x.base in PREPOSITIONS_DE_RAPPORT for x in mots)
    return True


def sujets_des_attributs_coordonnes(mots: list[Mot]) -> list[tuple[Mot, int]]:
    """Le sujet d'une copule, recopié sur chaque nom coordonné à son attribut : « X was a Polish comedian, singer and actor » donne
    `identite` vers comedian, singer ET actor.

    À quoi ça sert : `normaliser_copules` fait de l'attribut la racine de la proposition (gouverneur -1) ; ses coordonnés héritent de
    lui (`propager_coordinations`) la relation `attr` et le gouverneur -1, donc aucun triplet : dans « Bogdan Smoleń … was a Polish
    comedian, singer and actor », la base n'avait que `bohdan smoleń →identite→ comedian`. Le sujet est le même pour tous les membres
    de la liste ; on le leur donne, comme `propager_sujets` le donne aux verbes coordonnés.
    Exemple : (« Trenor William Park … was an American lawyer, political figure, and businessman ») → deux mots de plus, copies de
    « trenor w. park » en `cop_sujet` vers « political figure » et vers « businessman », chacun avec la position de l'attribut
    (« american lawyer ») : `triplets` la reporte dans `Triplet.coordonne_a`, et l'ingestion choisit les listes qu'elle écrit.
    Ce qu'elle fait, sur la phrase AVANT `normaliser_copules` (ses `conj` sont ceux de l'analyse, pas ceux que la normalisation a
    redirigés de la copule vers l'attribut : « he was a member … and was featured in … » coordonne `featured` à `was`, pas à `member`) :
    pour chaque attribut `attr` d'un auxiliaire qui a un sujet `nsubj`, les noms communs coordonnés à l'attribut (chaîne de `conj`) ; la
    liste mal lue par l'analyse « a composer, pianist, violinist and music teacher » — `composer` en `nmod` (ou `compound`) de
    `teacher`, `pianist` et `violinist` en `conj` de `composer`, puis « and » juste devant `teacher` — compte aussi (`liste_en_nmod`).
    L'attribut et les membres doivent être des noms communs (NOUN) : un nom propre coordonné (« Romeo and Juliet », « Marks and
    Spencer ») n'est pas une liste d'attributs, un adjectif (« was famous and rich ») n'est pas un métier.
    Les gardes, chacune lue sur un faux de l'échantillon de wikidata-test (26 octobre 2026) — l'analyse rattache parfois au nom attribut
    un nom qui se coordonne en fait à un complément ou à une autre proposition :
    - le sujet est un nom propre (une entité, ou un pronom déjà ramené au titre) : sur un nom commun, le sujet lu est presque toujours
      faux (« the most common prey O. bauri enjoys are … termites and wood lice » : sujet « enjoy ») ; pas « it », souvent explétif
      (« It is unclear whether … influences time taken for healing, wound pain, development of fistulae ») ;
    - la liste ne se lie que par « and » (« is it the parenting or the genes » : une alternative) ;
    - pas de copule existentielle ni inversée (« there had been decrees and orders », « is it the parenting… ») ;
    - un membre au pluriel après un attribut au singulier n'en est pas un (« Mrs Neaves is a widow and her three unmarried daughters
      live with her ») ; un membre à possessif non plus (« a study of severe thunderstorms and their damaging winds », « a control
      system for the position and its time derivatives ») ;
    - un membre qui suit un complément prépositionnel de l'attribut (« the chord of a rectangular wing with the same area and span »)
      doit avoir son propre article (« the son of Jérôme Bonaparte and a nephew of Napoleon I », « a board member of … and the chair of ») ;
      un membre qui suit une proposition rattachée à l'attribut (`acl`, `relcl` : « a scholar … specializing in New Testament studies,
      Early Christian literature, and … ») n'en est pas un.
    Témoins : `CORTEX_SANS_CORRECTION=attributs_coordonnes`, `…=liste_en_nmod`.
    """
    from cortex.comptage import correction_active   # import tardif : comptage importe ce module
    if not correction_active("attributs_coordonnes"):
        return []
    sujets: dict[int, int] = {}
    for i, m in enumerate(mots):
        if m.relation == "nsubj" and 0 <= m.gouverneur < len(mots) and mots[m.gouverneur].categorie == "AUX" and i < m.gouverneur:
            sujets.setdefault(m.gouverneur, i)
    enfants: dict[int, list[int]] = {}
    for i, m in enumerate(mots):
        if m.gouverneur >= 0:
            enfants.setdefault(m.gouverneur, []).append(i)

    def coordonnes(tete: int) -> list[int]:
        """Les noms communs de la chaîne de `conj` sous `tete`, dans l'ordre de la phrase."""
        trouves, pile = [], [tete]
        while pile:
            for k in enfants.get(pile.pop(), ()):
                if mots[k].relation == "conj" and mots[k].categorie == "NOUN" and k not in trouves:
                    trouves.append(k)
                    pile.append(k)
        return sorted(trouves)

    def dependants(k: int, relation: str) -> list[int]:
        return [e for e in enfants.get(k, ()) if mots[e].relation == relation]

    def pluriel(k: int) -> bool:
        return "Number=Plur" in mots[k].traits

    ajouts: list[tuple[Mot, int]] = []
    for a, m in enumerate(mots):
        if m.relation != "attr" or m.categorie != "NOUN" or m.gouverneur not in sujets or dependants(m.gouverneur, "expl") \
                or mots[sujets[m.gouverneur]].categorie != "PROPN" or mots[sujets[m.gouverneur]].forme.lower() == "it":
            continue
        sujet = mots[sujets[m.gouverneur]]
        listes = [(a, coordonnes(a))]
        if correction_active("liste_en_nmod"):
            for n in enfants.get(a, ()):
                if mots[n].relation not in ("nmod", "compound") or mots[n].categorie != "NOUN" or n > a:
                    continue
                suite = coordonnes(n)
                # « … violinist and music teacher » : le dernier membre, puis la conjonction, puis (après les mots qui dépendent de
                # l'attribut : déterminant, épithètes) l'attribut lui-même
                if suite and suite[-1] + 1 < a and mots[suite[-1] + 1].categorie == "CCONJ" \
                        and all(mots[k].gouverneur == a for k in range(suite[-1] + 2, a)):
                    listes.append((n, suite))
        membres: list[int] = []
        for tete, suite in listes:
            chaine = [tete] + suite
            if any(mots[c].base not in ("and", "&") for k in chaine + ([a] if tete != a else []) for c in dependants(k, "cc")):
                continue
            for b in suite:
                if (not pluriel(a) and pluriel(b)) or dependants(b, "poss"):
                    continue
                complements = [p for k in chaine if k < b for p in dependants(k, "prep") if tete < p < b]
                if complements and not any(mots[d].base in ("a", "an", "the") for d in dependants(b, "det")):
                    continue
                if any(tete < p < b for k in chaine if k < b for r in ("acl", "relcl") for p in dependants(k, r)):
                    continue   # « a scholar … specializing in New Testament studies, Early Christian literature, and the … context »
                membres.append(b)
            if tete != a and not pluriel(tete):
                membres.append(tete)
        for b in sorted(set(membres)):
            ajouts.append((Mot(forme=sujet.forme, base=sujet.base, categorie=sujet.categorie, relation="cop_sujet", gouverneur=b,
                               traits=sujet.traits), a))
    return ajouts


def _gouverneur_porteur(mots: list[Mot], position: int) -> int | None:
    """Remonte jusqu'au premier gouverneur qui est une notion.

    « the cat in the kitchen » : `kitchen` dépend de la préposition `in`, qui
    dépend de `cat`. Sans cette remontée, le triplet serait perdu — or c'est
    précisément le lien qui porte le lieu.
    """
    vus = set()
    while 0 <= position < len(mots) and position not in vus:
        if mots[position].est_notion():
            return position
        vus.add(position)
        position = mots[position].gouverneur
    return None


def _verbes_passifs(mots: list[Mot]) -> set[int]:
    """Les positions des verbes au passif — décide agent contre patient.

    Un verbe est passif s'il porte un auxiliaire passif ou un sujet passif, ou un complément d'agent (« by » de relation `agent`) :
    « Directed by Richard Thorpe, the film stars… » n'a ni l'un ni l'autre — `direct` est un participe en tête de phrase — mais son
    « by » dit que le sujet qu'il recevra (le film, par `propager_sujets`) est son patient, pas son agent.
    """
    return {
        m.gouverneur for m in mots
        if m.relation in ("auxpass", "nsubjpass", "agent") and m.gouverneur >= 0
    }


def _verbes_nies(mots: list[Mot]) -> set[int]:
    """Les positions des verbes portant une négation.

    « cats do not eat vegetables » produirait sinon `(cat, agent, eat)` —
    **le graphe enregistrerait exactement le contraire de ce que dit la
    phrase** (3bis.4). C'est le seul trait qui ne peut pas rester hors du
    graphe : ce n'est pas un détail d'occurrence, c'est une inversion du savoir.
    """
    nies = set()
    for m in mots:
        if m.gouverneur < 0:
            continue
        if m.relation == "neg" or "Polarity=Neg" in m.traits:
            cible = m.gouverneur
            # la négation porte souvent sur l'auxiliaire ; on remonte au verbe
            while 0 <= cible < len(mots) and mots[cible].categorie == "AUX":
                cible = mots[cible].gouverneur
            if cible >= 0:
                nies.add(cible)
    return nies


# --- Les groupes de notions --------------------------------------------

@dataclass(slots=True)
class Groupe:
    """Un groupe de mots candidat au statut de notion composée.

    Candidat, pas notion : la grammaire propose, la récurrence dispose (Q2,
    monde C). Ce module rend les candidats bien formés ; c'est le comptage qui
    décide lesquels reviennent assez souvent pour obtenir un nœud.
    """

    mots: list[str] = field(default_factory=list)
    tete: str = ""

    def forme(self) -> str:
        return " ".join(self.mots)

    def __len__(self) -> int:
        return len(self.mots)


# Relations qui rattachent un mot à la tête d'un groupe nominal, sans le
# quitter. `prep` en fait partie : c'est ce qui permet à un groupe de traverser
# une préposition — « United States Army Corps **of** Engineers ».
RELATIONS_INTERNES: frozenset[str] = frozenset({
    "compound", "amod", "nmod", "poss", "det", "nummod", "prep", "pobj", "flat",
})


def groupes(mots: list[Mot], longueur_max: int = 0) -> list[Groupe]:
    """Les groupes candidats d'une phrase.

    **Aucune limite de longueur par défaut** (`longueur_max=0`), conformément à
    la décision Q3 : c'est la récurrence qui décide jusqu'où un groupe s'étend,
    pas un paramètre. Le découpage grammatical simple s'arrête aux prépositions
    — mesuré : « United States Army Corps » d'un côté, « Engineers » de l'autre.
    On étend donc au-delà, et le comptage tranchera.

    Un groupe est rendu **avec toutes ses longueurs intermédiaires** : pour
    « United States Army Corps », on propose aussi « United States » et
    « United States Army ». Sans ça, seule la forme la plus longue serait
    comptée, or c'est souvent une forme plus courte qui est la vraie notion.
    """
    enfants: dict[int, list[int]] = {}
    for i, m in enumerate(mots):
        if m.gouverneur >= 0 and m.relation in RELATIONS_INTERNES:
            enfants.setdefault(m.gouverneur, []).append(i)

    sortie: list[Groupe] = []
    for tete, _ in enumerate(mots):
        if mots[tete].categorie not in ("NOUN", "PROPN"):
            continue
        etendue = sorted(_etendue(tete, enfants))
        if len(etendue) < 2 or not _contigu(etendue):
            continue
        # On ne garde que les mots porteurs de sens dans la forme du groupe.
        formes = [mots[i].base for i in etendue if mots[i].est_notion()]
        if len(formes) < 2:
            continue
        if longueur_max and len(formes) > longueur_max:
            formes = formes[-longueur_max:]
        # Toutes les longueurs de 2 jusqu'au groupe entier, alignées à droite :
        # la tête d'un groupe nominal anglais est à sa fin.
        for taille in range(2, len(formes) + 1):
            sortie.append(Groupe(mots=formes[-taille:], tete=mots[tete].base))
    return sortie


def _etendue(tete: int, enfants: dict[int, list[int]]) -> set[int]:
    """Toutes les positions rattachées à une tête, transitivement."""
    positions = {tete}
    pile = list(enfants.get(tete, ()))
    while pile:
        i = pile.pop()
        if i in positions:
            continue
        positions.add(i)
        pile.extend(enfants.get(i, ()))
    return positions


def _contigu(positions: list[int]) -> bool:
    """Un groupe doit occuper une plage continue de la phrase.

    Sinon on fabriquerait des notions à partir de mots que la phrase sépare,
    ce qui n'a pas de sens comme expression.
    """
    return positions[-1] - positions[0] + 1 == len(positions)


# --- Les notions -------------------------------------------------------

def notions(mots: list[Mot]) -> list[str]:
    """Les notions simples d'une phrase — une par mot porteur de sens."""
    return [m.base for m in mots if m.est_notion()]


def index_groupes(connus: set[str]) -> tuple[set[str], dict]:
    """Prépare la recherche de groupes : premiers mots, et table par forme.

    Se calcule **une fois** pour tout le corpus, pas à chaque phrase. Rend
    l'ensemble des premiers mots d'un groupe connu — si le mot courant n'y est
    pas, aucune longueur n'est à tester, ce qui évite de reconstruire des chaînes
    pour rien. C'était le point chaud : sur un vrai vocabulaire, la version sans
    cet index reconstruisait jusqu'à six chaînes par notion.
    """
    premiers = {f.split(" ", 1)[0] for f in connus}
    lg_max = max((f.count(" ") + 1 for f in connus), default=0)
    return connus, {"premiers": premiers, "lg_max": lg_max}


def fusionner_groupes(mots: list[Mot], connus, index=None) -> list[Mot]:
    """Remplace les mots d'un groupe **retenu** par un seul nœud composé.

    **Sans cette fusion, les notions composées sont des nœuds morts.** Mesuré sur
    le premier graphe typé : 355 050 notions composées, **zéro lien** — ni comme
    source, ni comme cible. `groupes()` les comptait, `triplets()` ne les voyait
    jamais.

        « The United States Army built the dam »
            groupes()  : united states, united states army
            triplets() : (united, composant, states) (army, agent, build)
                                                 ^ aucune arête ne cite un groupe

    Le groupe fusionné **hérite de la relation de sa tête** : c'est elle qui
    porte le lien vers le reste de la phrase. « United States Army » devient donc
    l'agent de « built », là où seul « army » l'était.

    `connus` vient de la première passe : seuls les groupes assez récurrents pour
    avoir obtenu un nœud sont fusionnés. La grammaire propose, la récurrence
    dispose — et la fusion applique la décision.
    """
    if not connus:
        return mots

    # Longueur maximale d'un groupe connu : borne la fenêtre de recherche.
    lg_max = max((f.count(" ") + 1 for f in connus), default=0)
    if lg_max < 2:
        return mots

    # Positions des notions, dans l'ordre — c'est sur elles que portent les
    # groupes, les mots outils n'y participent pas.
    idx = [i for i, m in enumerate(mots) if m.est_notion()]

    pris: dict[int, int] = {}          # position -> position de la tête du groupe
    formes: dict[int, str] = {}        # position de la tête -> forme composée

    # Un seul balayage de gauche à droite. À chaque notion on tente le plus long
    # groupe connu qui y commence, puis on saute par-dessus. Linéaire, là où la
    # version précédente rebalayait la phrase pour chaque groupe candidat —
    # 53 s par part contre 11 s pour toute l'extraction, mesuré.
    k = 0
    while k < len(idx):
        trouve = None
        # du plus long au plus court : « united states army » avant « united states »
        for taille in range(min(lg_max, len(idx) - k), 1, -1):
            fenetre = idx[k:k + taille]
            forme = " ".join(mots[j].base for j in fenetre)
            if forme in connus:
                trouve = (fenetre, forme)
                break
        if trouve is None:
            k += 1
            continue
        fenetre, forme = trouve
        tete = fenetre[-1]             # la tête d'un groupe nominal anglais est à sa fin
        for j in fenetre:
            pris[j] = tete
        formes[tete] = forme
        k += len(fenetre)

    if not formes:
        return mots

    # Nouveaux indices : un mot absorbé n'apparaît plus, la tête garde sa place.
    reindex: dict[int, int] = {}
    suivant = 0
    for i in range(len(mots)):
        if i in pris and pris[i] != i:
            continue
        reindex[i] = suivant
        suivant += 1

    # Un seul passage : on saute les mots absorbés, on renomme les têtes de
    # groupe, on redirige les gouverneurs (un gouverneur absorbé pointe vers sa
    # tête, puis vers son nouvel indice).
    final: list[Mot] = []
    for i, m in enumerate(mots):
        if i in pris and pris[i] != i:
            continue
        g = m.gouverneur
        if g >= 0:
            g = reindex.get(pris.get(g, g), -1)
        final.append(Mot(
            forme=m.forme, base=formes.get(i, m.base), categorie=m.categorie,
            relation=m.relation, gouverneur=g, traits=m.traits, prefixe=m.prefixe,
        ))
    return final
