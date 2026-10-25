"""Les entités dans l'ingestion : les noms propres comme notions, les pronoms ramenés au sujet de l'article.

À quoi ça sert : l'extracteur du POC (`cortex/extraction.py`) a été réglé pour des notions communes (« chat », « eau ») ; les faits
que demandent les jeux de questions portent sur des entités nommées (« Xawery Żuławski », « Polish-Russian War »). Sans ces deux
règles, la mesure de couverture de la phase 4 montre : « polish », « russian » et « war film » au lieu d'une notion pour le film, et
« He is the son of actress Małgorzata Braunek » qui ne relie Żuławski à rien, parce que « he » n'est pas une notion.

Deux règles, appliquées avant l'extraction, sur la liste de `Mot` :
1. **une suite de noms propres contigus est une seule notion** : « Xawery Żuławski » → le mot `xawery żuławski` (PROPN), qui garde la
   relation grammaticale de sa tête (le dernier mot, ou celui dont le gouverneur est hors de la suite) ;
2. **un pronom sujet ou possessif renvoie au sujet de l'article** : dans le paragraphe « Xawery Żuławski », « he », « she », « it »
   (sujets) et « his », « her », « its » (possessifs) deviennent le mot `xawery żuławski`. C'est la coréférence la plus simple qui
   soit, et dans un article d'encyclopédie elle est juste la plupart du temps ; quand elle est fausse, elle attribue au sujet de
   l'article un fait de quelqu'un d'autre : à mesurer.

Exemple : « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. He is the son of actress Małgorzata Braunek. »
avec le titre « Xawery Żuławski » donne, pour la seconde phrase, `be{agent: xawery żuławski, …}` et le lien `xawery żuławski →identite→
son`, `son →possession→ małgorzata braunek`.
"""

from __future__ import annotations

import re

from cortex.extraction import Mot

PRONOMS_SUJETS = {"he", "she", "it"}
PRONOMS_POSSESSIFS = {"his", "her", "its"}


def _refaire_indices(mots: list[Mot], pris: dict[int, int], formes: dict[int, str], categorie: dict[int, str] | None = None) -> list[Mot]:
    """Recolle la phrase après des fusions : `pris` envoie chaque position absorbée vers la tête de son groupe, `formes` donne la
    forme composée de chaque tête ; les gouverneurs sont redirigés et renumérotés (le même procédé que `fusionner_groupes`)."""
    reindex: dict[int, int] = {}
    suivant = 0
    for i in range(len(mots)):
        if i in pris and pris[i] != i:
            continue
        reindex[i] = suivant
        suivant += 1
    final: list[Mot] = []
    for i, m in enumerate(mots):
        if i in pris and pris[i] != i:
            continue
        g = m.gouverneur
        if g >= 0:
            g = reindex.get(pris.get(g, g), -1)
        final.append(Mot(
            forme=m.forme, base=formes.get(i, m.base), categorie=(categorie or {}).get(i, m.categorie),
            relation=m.relation, gouverneur=g, traits=m.traits, prefixe=m.prefixe,
        ))
    return final


def fusionner_noms_propres(mots: list[Mot]) -> list[Mot]:
    """Une suite de noms propres contigus ET liés entre eux devient une seule notion.

    Exemple : [the, united(PROPN), states(PROPN), army(PROPN), built, the, dam] → [the, `united states army`, built, the, dam], et
    `built` garde `united states army` comme sujet. Mais « … by Leopold Tyrmand. Żuławski and his wife … » (la ponctuation a été
    retirée par l'analyse) ne fusionne pas `tyrmand` et `żuławski` : `tyrmand` dépend de « by », `żuławski` de « had » — deux groupes.
    Ce qu'elle fait : parcourt la phrase ; dans chaque plage maximale de PROPN consécutifs, relie chaque mot à son gouverneur s'il
    est dans la plage ; chaque composante connexe d'au moins deux mots contigus est un groupe ; sa tête est le mot dont le gouverneur
    est hors de la plage ; la forme est la suite des bases ; puis `_refaire_indices`.
    """
    pris: dict[int, int] = {}
    formes: dict[int, str] = {}
    i = 0
    n = len(mots)
    while i < n:
        if mots[i].categorie != "PROPN":
            i += 1
            continue
        j = i
        while j < n and mots[j].categorie == "PROPN":
            j += 1
        if j - i >= 2:
            # les composantes : un mot appartient au groupe de son gouverneur s'il est dans la plage
            racine: dict[int, int] = {}
            for k in range(i, j):
                g = k
                vus = set()
                while i <= mots[g].gouverneur < j and g not in vus:
                    vus.add(g)
                    g = mots[g].gouverneur
                racine[k] = g
            for tete in set(racine.values()):
                membres = sorted(k for k, r in racine.items() if r == tete)
                if len(membres) >= 2 and membres[-1] - membres[0] + 1 == len(membres):
                    for k in membres:
                        pris[k] = tete
                    formes[tete] = " ".join(mots[k].base for k in membres if mots[k].base)
        i = j
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes)


# ce qui peut séparer deux mots d'un même groupe nominal sans le casser : « United States Army Corps OF Engineers », « THE »
ENTRE_MOTS = frozenset({"DET", "ADP", "PART", "CCONJ"})


def fusionner_groupes_contigus(mots: list[Mot], connus: set[str], lg_max: int | None = None) -> list[Mot]:
    """Fusionne les groupes nominaux connus, mais seulement s'ils sont CONTIGUS dans la phrase.

    `cortex.extraction.fusionner_groupes` enchaîne les notions en sautant les mots outils : « the son OF actress Małgorzata Braunek »
    devient le groupe « son actress » s'il est connu, et « son » disparaît — le lien Żuławski → son → Braunek avec lui. Ici, entre
    deux notions d'un groupe il ne peut y avoir qu'un déterminant, une préposition, une particule ou une conjonction, ET le groupe doit
    avoir été vu ainsi (« corps of engineers » : « of » est admis parce que `groupes()` l'a admis en comptant).
    Exemple : « son of actress Małgorzata Braunek » avec `connus = {"son actress"}` ne fusionne rien : « of » entre deux noms communs
    arrête le groupe ; « University of Oxford » avec `connus = {"university oxford"}` fusionne : la préposition est entre deux noms
    propres.
    Ce qu'elle fait : balaie les positions ; à chaque notion, essaie le plus long groupe connu formé par les notions suivantes tant
    que les mots intermédiaires sont dans `ENTRE_MOTS` (une préposition seulement entre deux noms propres) ; la tête est la dernière
    notion ; puis `_refaire_indices`.
    """
    if not connus:
        return mots
    if lg_max is None:
        lg_max = max((f.count(" ") + 1 for f in connus), default=0)
    if lg_max < 2:
        return mots
    pris: dict[int, int] = {}
    formes: dict[int, str] = {}
    i = 0
    n = len(mots)
    while i < n:
        if not mots[i].est_notion():
            i += 1
            continue
        fenetre = [i]
        k = i + 1
        trouve = None
        preposition_en_attente = False
        while k < n and len(fenetre) < lg_max:
            if mots[k].est_notion():
                # une préposition n'est tolérée qu'entre deux noms propres (« University of Oxford »), jamais entre deux noms
                # communs (« son of actress ») : c'est là que la fusion détruisait le sens
                if preposition_en_attente and not (mots[k].categorie == "PROPN" and mots[fenetre[-1]].categorie == "PROPN"):
                    break
                preposition_en_attente = False
                fenetre.append(k)
                forme = " ".join(mots[p].base for p in fenetre)
                if forme in connus:
                    trouve = list(fenetre)
            elif mots[k].categorie == "ADP":
                preposition_en_attente = True
            elif mots[k].categorie not in ENTRE_MOTS:
                break
            k += 1
        if trouve is None:
            i += 1
            continue
        # la tête : le membre dont le gouverneur est hors du groupe (comme `fusionner_titre`), sinon le dernier. Avec le dernier mot
        # toujours, « Prince Wilhelm of Prussia » avait pour tête « prussia », gouverné par « of » dans le groupe : le mot fusionné se
        # gouvernait lui-même et sortait de la phrase (constaté le 25 octobre 2026 sur tous les noms nobles « X of Y »)
        fin = trouve[-1]
        tete = next((p for p in trouve if not (trouve[0] <= mots[p].gouverneur <= fin)), fin)
        for p in range(trouve[0], fin + 1):
            pris[p] = tete
        formes[tete] = " ".join(mots[p].base for p in trouve)
        i = fin + 1
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes)


def forme_du_titre(titre: str) -> str:
    """Le titre d'un article sous la forme d'une notion : minuscules, sans la parenthèse finale, sans ponctuation d'extrémité.

    Exemple : « Charles Saunders (director) » → `charles saunders` ; « Polish-Russian War (film) » → `polish russian war`.
    """
    titre = re.sub(r"\s*\([^)]*\)\s*$", "", titre)
    titre = titre.replace("-", " ")  # « Polish-Russian » : l'analyse sépare les mots sur le tiret, la forme fusionnée est « polish russian »
    titre = titre.replace(",", " ")  # « Siemowit III, Duke of Masovia » : la virgule n'est pas un mot de l'analyse
    return re.sub(r"\s+", " ", titre).strip().strip(".,;:").lower()


def ramener_pronoms(mots: list[Mot], titre: str | None) -> list[Mot]:
    """Les pronoms « he / she / it » sujets et « his / her / its » possessifs deviennent le sujet de l'article.

    Exemple : avec le titre « Xawery Żuławski », [he(PRON, nsubj), is, the, son, of, …] → [`xawery żuławski`(PROPN, nsubj), is, …].
    Ce qu'elle fait : rien sans titre ; sinon remplace chaque pronom de ces deux listes (sujet : relation nsubj ou nsubjpass ;
    possessif : relation poss) par un `Mot` PROPN de base `forme_du_titre(titre)`, même relation, même gouverneur.
    """
    if not titre:
        return mots
    forme = forme_du_titre(titre)
    if not forme or len(forme) < 3:
        return mots
    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.categorie != "PRON":
            continue
        sujet = m.base in PRONOMS_SUJETS and m.relation in ("nsubj", "nsubjpass")
        possessif = m.base in PRONOMS_POSSESSIFS and m.relation == "poss"
        if sujet or possessif:
            sortie[i] = Mot(forme=m.forme, base=forme, categorie="PROPN", relation=m.relation, gouverneur=m.gouverneur,
                            traits=m.traits, prefixe=m.prefixe)
    return sortie


def ramener_sujet_au_titre(mots: list[Mot], titre: str | None) -> tuple[list[Mot], str | None]:
    """Le sujet de la première phrase est le sujet de l'article : il prend la forme du titre, et son nom long devient un alias.

    Sans cette règle, « Charles Joel Saunders (8 April 1904 – April 1997) was an English film director » (article « Charles Saunders
    (director) ») donne la naissance à `charles joel saunders`, et la question « When was Charles Saunders born? » ne trouve rien : sur
    le dev de 2Wiki, c'est la première cause des comparaisons de dates sans réponse (nom long avec deuxième prénom, « Major John Beach »,
    nom de scène « Alice Marie Angèle Pasquier … better known as Madame Pasca », « Aanaval Mothiram( Malayalam: …) » fusionné avec la
    parenthèse).
    Exemple : titre « Charles Saunders (director) », [charles joel saunders(PROPN, nsubj→be), d:1904-04-08(appos), …] →
    ([`charles saunders`(PROPN, nsubj→be), d:1904-04-08, …], "charles joel saunders").
    Ce qu'elle fait : rien sans titre ; le sujet est le premier mot de relation `nsubj` ou `nsubjpass` dont le gouverneur est la
    première racine (`gouverneur == -1`) ; il est ramené au titre s'il est un nom propre (PROPN), différent de la forme du titre, et
    qu'il partage un mot avec le titre ou qu'il est suivi d'une date (la parenthèse de naissance) — un sujet sans rapport avec le titre
    (« The film was released… ») est laissé tel quel. Rend les mots (le sujet remplacé, même relation, même gouverneur) et l'ancienne
    base du sujet (l'alias), ou `None` si rien n'a changé.
    """
    if not titre:
        return mots, None
    forme = forme_du_titre(titre)
    if not forme or len(forme) < 3:
        return mots, None
    racine = next((i for i, m in enumerate(mots) if m.gouverneur == -1), None)
    if racine is None:
        return mots, None
    sujet = next((i for i, m in enumerate(mots) if m.gouverneur == racine and m.relation in ("nsubj", "nsubjpass")), None)
    if sujet is None:
        return mots, None
    m = mots[sujet]
    if m.categorie != "PROPN" or m.base == forme:
        return mots, None
    mots_titre = set(forme.split(" "))
    partage = bool(mots_titre & set(m.base.split(" ")))
    suivi_date = sujet + 1 < len(mots) and mots[sujet + 1].base.startswith("d:")
    if not (partage or suivi_date):
        return mots, None
    sortie = list(mots)
    sortie[sujet] = Mot(forme=m.forme, base=forme, categorie="PROPN", relation=m.relation, gouverneur=m.gouverneur,
                        traits=m.traits, prefixe=m.prefixe)
    return sortie, m.base


def _forme_ecrite(m: Mot) -> list[str]:
    """Les mots de la forme écrite d'un `Mot`, en minuscules, sans ponctuation, le tiret comme un espace — pour comparer au titre.

    Exemple : `Destinies` → ["destinies"] ; `Mothiram(` → ["mothiram"] ; un mot déjà fusionné (`frank r. strayer`, dont la forme
    écrite n'est que celle de sa tête) → les mots de sa base.
    """
    if " " in m.base:
        return m.base.split(" ")
    texte = re.sub(r"[^\w\s'.]", " ", m.forme.lower().replace("-", " "))
    return texte.split() or [m.base]


def fusionner_titre(mots: list[Mot], titre: str | None) -> list[Mot]:
    """Le titre de l'article, écrit tel quel dans la phrase, devient une seule notion — même s'il n'est pas une suite de noms propres.

    Exemple : titre « Polish-Russian War (film) », phrase [polish(ADJ), russian(ADJ), war(PROPN), be, a, film] → [`polish russian war`,
    be, a, film] ; « The Mask of Fu Manchu » → [`the mask of fu manchu`, be, …] (après la fusion des noms propres, « fu manchu » est déjà
    un mot : la comparaison se fait sur la suite des bases jointes par des espaces).
    Ce qu'elle fait : la forme du titre (`forme_du_titre`) ; pour chaque position, la suite des bases des mots suivants jointes par des
    espaces, et la suite de leurs formes écrites en minuscules (« Tangled Destinies » a pour bases « tangled destiny » : sans la forme
    écrite, le titre n'est jamais retrouvé et l'article n'a pas de notion) ; dès que l'une égale la forme du titre, la plage est fusionnée (tête : le mot dont le gouverneur est hors de la plage, sinon
    le dernier), catégorie PROPN ; puis `_refaire_indices`.
    """
    if not titre:
        return mots
    forme = forme_du_titre(titre)
    if len(forme) < 3 or " " not in forme:
        return mots  # un titre d'un seul mot est déjà une notion
    cible = forme.split(" ")
    n = len(mots)
    pris: dict[int, int] = {}
    formes: dict[int, str] = {}
    categorie: dict[int, str] = {}
    i = 0
    while i < n:
        morceaux: list[str] = []          # la suite des bases (« tangle destiny »)
        ecrits: list[str] = []            # la suite des formes écrites (« tangled destinies ») : le titre garde son pluriel et son participe
        j = i
        trouve = None
        while j < n and len(morceaux) < len(cible) and len(ecrits) < len(cible):
            morceaux.extend(mots[j].base.split(" "))
            ecrits.extend(_forme_ecrite(mots[j]))
            if morceaux == cible or ecrits == cible:
                trouve = j
                break
            if morceaux != cible[: len(morceaux)] and ecrits != cible[: len(ecrits)]:
                break
            j += 1
        if trouve is None:
            i += 1
            continue
        plage = range(i, trouve + 1)
        tete = next((k for k in plage if not (i <= mots[k].gouverneur <= trouve)), trouve)
        for k in plage:
            pris[k] = tete
        formes[tete] = forme
        categorie[tete] = "PROPN"
        i = trouve + 1
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes, categorie)


def propager_sujet_relatives(mots: list[Mot]) -> list[Mot]:
    """« X is a film directed by Y » : le verbe de la relative reçoit X comme sujet, pour que l'événement relie X et Y.

    Sans cette règle, la phrase donne `x →identite→ film`, `direct →qualifie→ film`, `y →agent→ direct` : X et Y sont à trois sauts, et
    la question « who directed X? » ne trouve rien. Avec elle : `direct{agent: y, patient: x}`.
    Exemple : [the mask of fu manchu(nsubj→be), be, a, film(attr→be), direct(acl→film), by, charles brabin] → le même, plus un mot
    `the mask of fu manchu` de relation `nsubjpass` gouverné par `direct` (passif : il a un complément d'agent « by »).
    Ce qu'elle fait : pour chaque verbe de relation `acl` ou `relcl` dont le gouverneur N est `attr` ou `appos` : le sujet X est le
    `nsubj` du gouverneur de N (la copule) — ou, pour une apposition, N lui-même… non : le mot auquel N est apposé ; le verbe est passif
    s'il a un dépendant `agent` ou `auxpass`, et X s'ajoute en `nsubjpass` (→ rôle patient), sinon en `nsubj` (→ agent) ; rien si le
    verbe a déjà un sujet propre.
    """
    sujets = {m.gouverneur for m in mots if m.relation in ("nsubj", "nsubjpass")}
    ajouts: list[Mot] = []
    for v, verbe in enumerate(mots):
        if verbe.categorie != "VERB" or verbe.relation not in ("acl", "relcl") or v in sujets or verbe.gouverneur < 0:
            continue
        n = verbe.gouverneur
        nom = mots[n]
        x: int | None = None
        if nom.relation in ("attr", "acomp") and nom.gouverneur >= 0:
            x = next((k for k, m in enumerate(mots) if m.gouverneur == nom.gouverneur and m.relation in ("nsubj", "nsubjpass") and m.est_notion()), None)
        elif nom.relation == "appos" and nom.gouverneur >= 0 and mots[nom.gouverneur].est_notion():
            x = nom.gouverneur
        if x is None:
            continue
        # « directed and written by Luis Saslavsky » : le « by » n'est que sur le second verbe ; le premier est un participe passé
        # (VerbForm=Part, Tense=Past), ce qui suffit en anglais pour un passif ; et l'agent du coordonné vaut pour lui
        coordonnes = [c for c, m in enumerate(mots) if m.relation == "conj" and m.gouverneur == v and m.categorie == "VERB"]
        participe = "VerbForm=Part" in verbe.traits and "Tense=Past" in verbe.traits
        passif = participe or any(m.gouverneur in (v, *coordonnes) and m.relation in ("agent", "auxpass") for m in mots)
        sujet = mots[x]
        ajouts.append(Mot(forme=sujet.forme, base=sujet.base, categorie=sujet.categorie, relation="nsubjpass" if passif else "nsubj",
                          gouverneur=v, traits=sujet.traits))
        for c in coordonnes:
            ajouts.append(Mot(forme=sujet.forme, base=sujet.base, categorie=sujet.categorie, relation="nsubjpass" if passif else "nsubj",
                              gouverneur=c, traits=sujet.traits))
            ajouts += _agents_partages(mots, de=c, vers=v) + _agents_partages(mots, de=v, vers=c)
    return mots + ajouts if ajouts else mots


def _agents_partages(mots: list[Mot], de: int, vers: int) -> list[Mot]:
    """Le complément d'agent (« by Y ») du verbe `de`, recopié sur le verbe `vers`, s'il n'en a pas déjà un.

    Exemple : [direct(acl), and, write(conj→direct), by(agent→write), luis saslavsky(pobj→by, préfixe agent)] → un mot
    `luis saslavsky` de relation `pobj`, préfixe agent, gouverné par `direct` : l'extracteur en fait `direct{agent: luis saslavsky}`.
    Ce qu'elle fait : si `vers` a déjà un dépendant `agent`, rien ; sinon, pour chaque `by` (relation `agent`) de `de`, chaque
    objet (`pobj`) de ce `by` est recopié, gouverné directement par `vers`, avec le préfixe `\x00agent` que `extraction.role` lit.
    """
    if any(m.gouverneur == vers and m.relation == "agent" for m in mots):
        return []
    copies: list[Mot] = []
    for b, m in enumerate(mots):
        if m.gouverneur == de and m.relation == "agent":
            for o in mots:
                if o.gouverneur == b and o.relation == "pobj" and o.est_notion():
                    copies.append(Mot(forme=o.forme, base=o.base, categorie=o.categorie, relation="pobj", gouverneur=vers,
                                      traits=o.traits, prefixe="\x00agent"))
    return copies
