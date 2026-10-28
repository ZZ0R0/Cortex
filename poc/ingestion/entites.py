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

Les règles venues ensuite, chacune pour un manque mesuré sur les contextes de 2Wiki (§7.4 du plan) :
3. **le titre écrit tel quel est une notion** (`fusionner_titre`), et **le sujet de la première phrase est l'article**
   (`ramener_sujet_au_titre`) — y compris quand l'analyse n'a pas pris le titre pour le sujet (`_rattacher_titre_a_la_racine` :
   « Kahani Hum Sab Ki is a 1973 … film » fait du titre un `npadvmod` ; c'était la première cause des réalisateurs sans chemin) ;
4. **les groupes nominaux connus sont fusionnés** s'ils sont contigus (`fusionner_groupes_contigus`), avec une tête nominale ;
5. **« X is a film directed by Y »** : le verbe de la relative reçoit X comme sujet (`propager_sujet_relatives`) ;
6. **« the film »** dans l'article d'une œuvre renvoie au titre, comme « it » (`ramener_pronoms`, `titre_est_une_oeuvre`) ;
7. deux noms de personnes **coordonnés** ne fusionnent pas (« Arnold Glassman, Todd McCarthy »), et les **qualificatifs** devant un nom
   (« Finnish directors Pirjo Honkasalo », `PROFESSIONS`) n'en font pas partie.
"""

from __future__ import annotations

import re

from cortex.comptage import correction_active
from cortex.extraction import Mot
from ingestion.dates import OEUVRES

PRONOMS_SUJETS = {"he", "she", "it"}
PRONOMS_POSSESSIFS = {"his", "her", "its"}
# « The film was directed by X », « the film stars Y » : un nom d'œuvre défini, sujet ou objet, renvoie au titre quand l'article EST
# cette œuvre (`titre_est_une_oeuvre`) — la même coréférence que « it », écrite avec un nom
OEUVRES_ANAPHORE = {"film", "movie", "album", "song", "single", "novel", "book", "series", "show", "picture", "documentary", "record",
                    "play", "game", "episode", "serial", "ep", "soundtrack", "miniseries"}
# Les mots qui précèdent un nom de personne sans en faire partie, quand l'analyse les a pris pour des noms propres : « Finnish
# directors Pirjo Honkasalo », « Russian writer Dmitry Grigorovich », « U.S. President Ulysses S. Grant ». Sans cette liste, la fusion
# des noms propres écrit « finnish director pirjo honkasalo » et la question « who directed Mysterion? » ne trouve jamais « Pirjo
# Honkasalo ». Les titres de noblesse et « actor / actress » n'y sont PAS : la règle de parenté lit le sexe du parent dans le premier mot
# du nom fusionné (« king edward iv », « actress małgorzata braunek »).
# « Weston-super-Mare », « Asnières-sur-Seine », « Frankfurt am Main » : l'analyse retire les tirets et prend le mot du milieu pour un nom
# commun ou une préposition ; entre deux noms propres, il fait partie du nom
INTERFIXES = {"super", "sur", "sous", "am", "an", "upon", "en", "les", "la", "le", "de", "del", "della", "di", "da", "von", "van", "der", "den",
              "du", "des", "y", "e", "im", "auf", "op", "aan", "ten", "ter", "zu", "zum", "zur", "lès", "près", "sous"}
PROFESSIONS = {"director", "producer", "writer", "screenwriter", "author", "novelist", "poet", "playwright", "composer", "singer",
               "songwriter", "musician", "guitarist", "drummer", "pianist", "violinist", "conductor", "painter", "sculptor", "architect",
               "photographer", "cinematographer", "editor", "journalist", "critic", "historian", "philosopher", "scientist", "physicist",
               "chemist", "mathematician", "biologist", "economist", "politician", "president", "senator", "governor", "minister",
               "ambassador", "diplomat", "lawyer", "judge", "attorney", "physician", "surgeon", "doctor", "professor", "teacher", "scholar",
               "businessman", "businesswoman", "industrialist", "entrepreneur", "banker", "financier", "philanthropist", "socialite",
               "activist", "filmmaker", "animator", "comedian", "dancer", "choreographer", "model", "athlete", "footballer", "cricketer",
               "boxer", "wrestler", "coach", "manager", "engineer", "inventor", "explorer", "soldier", "officer", "colonel", "admiral",
               "commander", "lieutenant", "sergeant", "major", "pilot", "astronaut", "priest", "pastor", "rabbi", "imam", "monk", "nun",
               "theologian", "rapper", "dj", "superstar", "legend", "icon", "veteran", "u.s.", "us", "uk",
               "american", "british", "french", "german", "italian", "spanish", "russian", "soviet", "indian", "canadian", "australian",
               "japanese", "chinese", "mexican", "brazilian", "argentine", "dutch", "swedish", "danish", "norwegian", "finnish",
               "polish", "hungarian", "austrian", "swiss", "belgian", "portuguese", "greek", "turkish", "irish", "scottish", "english",
               "welsh", "korean", "iranian", "israeli", "egyptian", "nigerian", "filipino", "pakistani", "bangladeshi", "indonesian",
               "vietnamese", "thai", "malaysian", "czech", "romanian", "bulgarian", "serbian", "croatian", "ukrainian", "yugoslav",
               "czechoslovak", "cuban", "chilean", "colombian", "peruvian", "venezuelan"}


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
    est dans la plage — sauf par une coordination : « directed by Arnold Glassman, Todd McCarthy and Stuart Samuels » (la virgule est
    retirée par l'analyse) donnait UN mot « arnold glassman todd mccarthy », et aucun des deux n'était une notion ; chaque composante
    connexe d'au moins deux mots contigus est un groupe ; ses premiers mots sont retirés tant qu'ils sont des qualificatifs
    (`PROFESSIONS` : « russian writer dmitry grigorovich » → « dmitry grigorovich ») ; sa tête est le mot dont le gouverneur est hors
    de la plage ; la forme est la suite des bases ; puis `_refaire_indices`.
    """
    pris: dict[int, int] = {}
    formes: dict[int, str] = {}
    mots = list(mots)   # copié : un qualificatif en tête de composante est re-raciné (voir plus bas)
    n = len(mots)

    def dans_un_nom(k: int) -> bool:
        """Un nom propre, ou un interfixe (`INTERFIXES`, écrit en minuscules) entre deux noms propres : « Weston super Mare »."""
        if mots[k].categorie == "PROPN":
            return True
        return (mots[k].base in INTERFIXES and mots[k].forme == mots[k].forme.lower() and 0 < k < n - 1
                and mots[k - 1].categorie == "PROPN" and mots[k + 1].categorie == "PROPN")

    i = 0
    while i < n:
        if not dans_un_nom(i):
            i += 1
            continue
        j = i
        while j < n and dans_un_nom(j):
            j += 1
        if j - i >= 2:
            # les composantes : un mot appartient au groupe de son gouverneur s'il est dans la plage
            racine: dict[int, int] = {}
            for k in range(i, j):
                g = k
                vus = set()
                while i <= mots[g].gouverneur < j and g not in vus and mots[g].relation != "conj":
                    vus.add(g)
                    g = mots[g].gouverneur
                racine[k] = g
            for k in range(i, j):
                if mots[k].categorie != "PROPN":      # l'interfixe va avec le nom propre qui le suit (« super » avec « Mare »)
                    racine[k] = racine[k + 1] if k + 1 < j else racine[k]
                    for q in list(racine):
                        if racine[q] == k:
                            racine[q] = racine[k]
            # la coupure à la coordination ne vaut qu'entre deux noms de personnes (deux mots ou plus chacun : « Arnold Glassman, Todd
            # McCarthy ») ; « Del Norte, Colorado », « Hollywood, California », « Castleton, County Kildare, Ireland » restent une chaîne de
            # lieux, que `regles/lieux.py` redécoupe lui-même
            from ingestion.regles.lieux import LIEUX_CONNUS   # tardif : lieux.py importe ce module
            change = True
            while change:
                change = False
                for k in range(i, j):
                    g = mots[k].gouverneur
                    if mots[k].relation == "conj" and i <= g < j and racine[k] != racine[g] and racine[k] == k:
                        taille_k = sum(1 for r in racine.values() if r == k)
                        taille_g = sum(1 for r in racine.values() if r == racine[g])
                        forme_k = " ".join(mots[q].base for q in sorted(racine) if racine[q] == k)
                        forme_g = " ".join(mots[q].base for q in sorted(racine) if racine[q] == racine[g])
                        # « Beaverton, Oregon, United States » : un pays ou une région connue des deux côtés n'est pas une personne — la chaîne reste
                        if taille_k < 2 or taille_g < 2 or forme_k in LIEUX_CONNUS or forme_g in LIEUX_CONNUS:
                            cible = racine[g]
                            for q in list(racine):
                                if racine[q] == k:
                                    racine[q] = cible
                            change = True
            for tete in set(racine.values()):
                membres = sorted(k for k, r in racine.items() if r == tete)
                while len(membres) >= 2 and mots[membres[0]].base in PROFESSIONS:
                    retire = membres[0]
                    membres = membres[1:]          # « finnish director pirjo honkasalo » → « pirjo honkasalo »
                    if retire == tete:
                        # le qualificatif était la tête (« by Finnish directors … » : l'analyse fait de « Finnish » le complément de « by ») :
                        # le dernier mot restant prend sa place dans la phrase, et le qualificatif devient son composant
                        nouvelle = membres[-1]
                        ancien = mots[retire]
                        mots[nouvelle] = Mot(forme=mots[nouvelle].forme, base=mots[nouvelle].base, categorie="PROPN", relation=ancien.relation,
                                             gouverneur=ancien.gouverneur, traits=mots[nouvelle].traits, prefixe=ancien.prefixe)
                        mots[retire] = Mot(forme=ancien.forme, base=ancien.base, categorie=ancien.categorie, relation="compound",
                                           gouverneur=nouvelle, traits=ancien.traits, prefixe="")
                        for k, m in enumerate(mots):
                            if m.gouverneur == retire and k != nouvelle:
                                mots[k] = Mot(forme=m.forme, base=m.base, categorie=m.categorie, relation=m.relation, gouverneur=nouvelle,
                                              traits=m.traits, prefixe=m.prefixe)
                        tete = nouvelle
                if len(membres) >= 2 and membres[-1] - membres[0] + 1 == len(membres) and sum(mots[k].categorie == "PROPN" for k in membres) >= 2:
                    for k in membres:
                        pris[k] = tete
                    formes[tete] = " ".join(mots[k].base for k in membres if mots[k].base)
        i = j
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes)


# Les noms d'établissement, de distinction, d'édifice ou de bataille qui prennent un complément « of » dans leur nom propre (PLAN §8.15) :
# « University of Bergen », « Order of the British Empire », « Basilica of Superga », « Bank of America », « National Artist of the
# Philippines ». Mesuré le 26 octobre 2026 : 99 faits « non écrit » que le paragraphe dit, perdus à la fusion des noms, dont 32 par un nom
# coupé au « of » ou au « 's ». Pas les titres de personne (« Duke of York », « King of Spain ») ni les lieux (« Kingdom of Hungary ») : les
# règles de parenté et de lieux lisent elles-mêmes leur « of ». Pas les batailles (« Battle of Uhud ») : `lieux._est_lieu` refuse « battle »
# comme lieu de mort, le nom fusionné devenait une circonstance (essayé : 2 faits perdus).
TETES_A_COMPLEMENT = frozenset({
    "university", "college", "academy", "institute", "institution", "school", "conservatory", "conservatoire", "seminary", "polytechnic",
    "museum", "library", "gallery", "society", "order", "hall", "basilica", "cathedral", "church", "abbey", "priory", "chapel", "monastery",
    "convent", "temple", "mosque", "shrine", "palace", "castle", "fortress", "bank", "artist", "hero", "medal",
    "legion", "cemetery", "theatre", "theater", "orchestra", "foundation", "walk"})
# « St John's College », « Canada's Walk of Fame », « People's Artist of the RSFSR », « Lincoln's Inn » : le nom après « 's »
TETES_APRES_POSSESSIF = frozenset({"college", "church", "cathedral", "hospital", "school", "university", "abbey", "chapel", "hall", "inn", "walk",
                                   "artist", "park", "basilica", "priory"})
# « Member of the Order of the British Empire », « Knight of the Order of the Garter » : le grade fait partie de la distinction
GRADES_D_ORDRE = frozenset({"member", "officer", "commander", "knight", "companion", "dame", "grand"})
# « China University of Political Science and Law », « Mimar Sinan University of Fine Arts » : la discipline coordonnée reste dans le nom
DISCIPLINES = frozenset({"law", "arts", "art", "science", "sciences", "technology", "letters", "music", "design", "commerce", "economics",
                         "medicine", "engineering", "business", "humanities", "culture", "sport", "sports", "crafts", "industry", "agriculture",
                         "mines", "drama", "dance", "architecture", "literature", "philosophy", "theology", "management", "education"})


def fusionner_noms_au_de(mots: list[Mot]) -> list[Mot]:
    """Un nom propre d'établissement, de distinction, d'édifice ou de bataille coupé au « of » ou au « 's » redevient un seul mot.

    À quoi ça sert : `fusionner_noms_propres` ne fusionne que des noms propres contigus ; « He was a professor at the University of Bergen »
    donnait trois mots, `university`, `of`, `bergen`, et la carrière écrivait au mieux `work{lieu: bergen}` ; « Ferguson was appointed a Member
    of the Order of Canada » ne donnait aucune distinction (`member`, `order`, `canada`). Les groupes connus (`fusionner_groupes_contigus`) ne
    recollent que les groupes vus trois fois dans le corpus.
    Exemple : [he, be, a, professor, at, the, University, of, Bergen] → [… at, the, `university of bergen`(PROPN, pobj → at)] ; [educate, at,
    St John, 's, College Cambridge] → [educate, at, `st john's college cambridge`] ; [induct, into, the, Rock, and, Roll, Hall, of, Fame] →
    [induct, into, the, `rock and roll hall of fame`] ; [the, son, of, Constance, of, Austria] inchangé (une personne : la parenté lit son
    « of ») ; [Duke, of, York] inchangé.
    Ce qu'elle fait : pour chaque nom propre (pas une date) dont le dernier mot est une tête de `TETES_A_COMPLEMENT` (ou un grade d'ordre
    suivi de « of the Order »), suivi de « of » (« the » permis) et d'un nom propre complément de ce « of », allonge le nom ; recommence sur le
    nouveau dernier nom (« Order of the British Empire »). Avant : un nom propre suivi de « 's » et d'un nom propre dont le premier mot est dans
    `TETES_APRES_POSSESSIF`. Après : « and » suivi d'une discipline (`DISCIPLINES`) coordonnée au dernier nom. À gauche : les noms propres et
    les « and » contigus qui dépendent du nom (« Rock and Roll »). Le groupe devient UN mot PROPN, de base la suite des bases (« 's » collé au
    mot d'avant), qui garde la relation de son membre gouverné hors du groupe (`_refaire_indices`). Témoin : `CORTEX_SANS_CORRECTION=noms_au_de`.
    """
    if not correction_active("noms_au_de"):
        return mots
    n = len(mots)

    def nom(k: int) -> bool:
        return 0 <= k < n and mots[k].categorie == "PROPN" and bool(mots[k].base) and not mots[k].base.startswith("d:")

    def complement_de(k: int, fin: int) -> int | None:
        """Après le nom qui finit en `fin` (le groupe commençant en `k`) : « of » [« the »] NOM, le « of » gouverné dans le groupe et le nom
        gouverné par le « of » ; rend la position du nom, ou None."""
        p = fin + 1
        if p >= n or mots[p].base != "of" or mots[p].categorie != "ADP" or not (k <= mots[p].gouverneur <= fin):
            return None
        q = p + 1
        if q < n and mots[q].base == "the" and mots[q].categorie == "DET":
            q += 1
        # le nom gouverné par le « of », précédé de ses composants (« the British Empire » : « british », qualificatif retiré par
        # `fusionner_noms_propres`, reste un mot à part, composant de « empire »)
        r = q
        while nom(r) and mots[r].gouverneur != p and q <= r < q + 3:
            r += 1
        if not nom(r) or mots[r].gouverneur != p or not all(nom(x) and q <= mots[x].gouverneur <= r for x in range(q, r)):
            return None
        return r

    pris: dict[int, int] = {}
    formes: dict[int, str] = {}
    i = 0
    while i < n:
        if not nom(i) or i in pris:
            i += 1
            continue
        debut, fin = i, i
        allonge = False
        # « St John 's College » : le possessif, puis le nom d'établissement
        if i + 2 < n and mots[i + 1].base in ("'s", "’s") and mots[i + 1].categorie == "PART" and nom(i + 2) \
                and mots[i + 2].base.split(" ")[0] in TETES_APRES_POSSESSIF:
            fin, allonge = i + 2, True
        while True:
            dernier = mots[fin].base.split(" ")[-1]
            q = complement_de(debut, fin)
            if q is None:
                break
            suivant = mots[q].base.split(" ")[0]
            if dernier in TETES_A_COMPLEMENT or (dernier in GRADES_D_ORDRE and suivant == "order"):
                fin, allonge = q, True
                continue
            break
        if not allonge:
            i += 1
            continue
        # « … University of Political Science and Law » : la discipline coordonnée au dernier nom
        tete_du_groupe = mots[debut].base.split(" ")[-1]
        if tete_du_groupe in TETES_A_COMPLEMENT and fin + 2 < n and mots[fin + 1].base in ("and", "&") and mots[fin + 1].categorie == "CCONJ":
            d = fin + 2
            if mots[d].base in DISCIPLINES and mots[d].relation == "conj" and mots[d].gouverneur == fin:
                fin = d
        # à gauche : « Rock and Roll Hall » — noms propres et « and » contigus qui dépendent du groupe
        premier = debut
        for j in range(premier - 1, max(-1, premier - 5), -1):
            if nom(j) and all((nom(x) or (mots[x].base == "and" and mots[x].categorie == "CCONJ")) and j <= mots[x].gouverneur <= fin
                              for x in range(j, premier)):
                debut = j
        membres = list(range(debut, fin + 1))
        libres = [p for p in membres if not (debut <= mots[p].gouverneur <= fin)]
        tete = libres[0] if libres else fin
        morceaux: list[str] = []
        for p in membres:
            b = mots[p].base
            if b in ("'s", "’s") and morceaux:
                morceaux[-1] += "'s"
            elif b:
                morceaux.append(b)
        for p in membres:
            pris[p] = tete
        formes[tete] = " ".join(morceaux)
        i = fin + 1
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes, {t: "PROPN" for t in formes})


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
        # « Finnish directors Pirjo Honkasalo » compté trois fois dans le corpus : le groupe est connu, mais ses premiers mots sont des
        # qualificatifs (`PROFESSIONS`) devant un nom propre — ils restent dehors, comme dans `fusionner_noms_propres`
        while len(trouve) >= 2 and mots[trouve[-1]].categorie == "PROPN" and mots[trouve[0]].base in PROFESSIONS:
            trouve = trouve[1:]
        if len(trouve) < 2:
            i += 1
            continue
        fin = trouve[-1]
        libres = [p for p in trouve if not (trouve[0] <= mots[p].gouverneur <= fin)]
        # parmi les membres dont le gouverneur est hors du groupe, le dernier qui est un nom : « the fourth and youngest child » — l'analyse
        # coordonne « youngest » à « fourth », et « child » est l'attribut ; prendre « youngest » faisait du groupe un adjectif coordonné,
        # et « child » (le mot de parenté) disparaissait de la phrase
        tete = next((p for p in reversed(libres) if mots[p].categorie in ("NOUN", "PROPN")), libres[0] if libres else fin)
        if mots[tete].categorie not in ("NOUN", "PROPN"):
            # « the film stars Lalita Pawar » : « film star » est un groupe connu (ailleurs « stars » est un nom), mais ici « stars » est
            # LE verbe de la phrase ; un groupe nominal ne peut pas avaler le verbe
            i += 1
            continue
        for p in range(trouve[0], fin + 1):
            pris[p] = tete
        formes[tete] = " ".join(mots[p].base for p in trouve)
        i = fin + 1
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes)


_PARENTHESE_FINALE = re.compile(r"\s*\([^)]*\)\s*$")
_ESPACES = re.compile(r"\s+")
_FORMES_DU_TITRE: dict[str, str] = {}
FORMES_DU_TITRE_MAX = 100_000   # entrées gardées au plus (≈ 20 Mo) ; au-delà, le cache est vidé


def forme_du_titre(titre: str) -> str:
    """Le titre d'un article sous la forme d'une notion : minuscules, sans la parenthèse finale, sans ponctuation d'extrémité.

    Exemple : « Charles Saunders (director) » → `charles saunders` ; « Polish-Russian War (film) » → `polish russian war`.
    Mise en cache (28 octobre 2026) : 8 872 086 appels pour 600 articles de Wikipédia, 75 s sur 910 s sous profileur, et 1 938 804 appels
    pour le banc ; un même titre revient des milliers de fois par article. Le résultat ne dépend que du titre, sauf pour un titre qui
    n'est qu'une parenthèse (il lit `CORTEX_SANS_CORRECTION`) : celui-là n'est pas gardé.
    """
    forme = _FORMES_DU_TITRE.get(titre)
    if forme is not None:
        return forme
    sans_parenthese = _PARENTHESE_FINALE.sub("", titre)
    garder = bool(sans_parenthese.strip())
    # « (Otto) » : un titre qui n'est qu'une parenthèse garde son contenu (sinon la forme est vide et l'article n'a pas de notion)
    texte = sans_parenthese if garder or not correction_active("titres") else titre.strip().strip("()")
    texte = texte.replace("-", " ")  # « Polish-Russian » : l'analyse sépare les mots sur le tiret, la forme fusionnée est « polish russian »
    texte = texte.replace(",", " ")  # « Siemowit III, Duke of Masovia » : la virgule n'est pas un mot de l'analyse
    forme = _ESPACES.sub(" ", texte).strip().strip(".,;:?!").lower()   # « Why Does Herr R. Run Amok? » : le « ? » n'est jamais un mot
    if garder:
        if len(_FORMES_DU_TITRE) >= FORMES_DU_TITRE_MAX:
            _FORMES_DU_TITRE.clear()
        _FORMES_DU_TITRE[titre] = forme
    return forme


# Les formes courtes (`forme_du_titre`) que plusieurs titres du corpus ingéré partagent : « thomas jefferson » pour « Thomas Jefferson » et
# « Thomas Jefferson (film) ». Rempli une fois par `declarer_cles_partagees` (vers_takalaya.main, puis chaque ouvrier) ; vide → aucun
# article n'a de clé à parenthèse (les tests, le traceur sans déclaration : la règle d'avant le 26 octobre 2026 au soir).
CLES_PARTAGEES: set[str] = set()


def cle_d_article(titre: str) -> str:
    """Le titre d'un article sous la forme d'une notion, AVEC sa parenthèse finale : ce qui distingue deux articles homonymes.

    À quoi ça sert : `forme_du_titre` retire la parenthèse, donc « The Uninvited Guest (1923 film) » et « The Uninvited Guest (1925 film) »
    donnaient le même nœud, et les deux réalisateurs s'y écrivaient ensemble (3 431 articles en 1 453 nœuds dans les contextes du dev de 2Wiki).
    Exemple : « Thomas Jefferson (film) » → `thomas jefferson (film)` ; « Princess Elisabeth of Saxe-Altenburg (1826–1896) » → `princess
    elisabeth of saxe altenburg (1826–1896)` ; « Thomas Jefferson » → `thomas jefferson` (sans parenthèse : la forme du titre) ; « (Otto) »
    → `otto` (un titre qui n'est qu'une parenthèse garde sa forme).
    Ce qu'elle fait : la forme du titre (`forme_du_titre`), suivie de la parenthèse finale du titre en minuscules, espaces repliées.
    """
    forme = forme_du_titre(titre)
    parenthese = re.search(r"\(([^()]*)\)\s*$", titre)
    if not parenthese or not forme or not re.sub(r"\s*\([^)]*\)\s*$", "", titre).strip():
        return forme
    dedans = re.sub(r"\s+", " ", parenthese.group(1)).strip().lower()
    return f"{forme} ({dedans})" if dedans else forme


def declarer_cles_partagees(titres) -> int:
    """Pose `CLES_PARTAGEES` : les formes courtes que deux titres ou plus du corpus partagent ; rend leur nombre.

    Exemple : `declarer_cles_partagees(["Fame (1936 film)", "Fame (2009 film)", "Gas (1981 film)"])` → 1 (`fame`) : « Gas (1981 film) »
    est seul, sa clé reste `gas` (rien à séparer, et ses mentions dans d'autres articles, « directed Gas », restent sur son nœud).
    """
    comptes: dict[str, int] = {}
    for titre in titres:
        titre = (titre or "").strip()
        if titre:
            forme = forme_du_titre(titre)
            comptes[forme] = comptes.get(forme, 0) + 1
    CLES_PARTAGEES.clear()
    CLES_PARTAGEES.update(f for f, n in comptes.items() if n >= 2 and f)
    return len(CLES_PARTAGEES)


def cle_du_sujet(titre: str | None) -> str:
    """Le nœud d'un article — le sujet de ses faits : sa clé à parenthèse (`cle_d_article`) si sa forme courte est partagée par plusieurs
    articles du corpus (`CLES_PARTAGEES`), sinon la forme du titre.

    Exemple (corpus avec « Fame (1936 film) » et « Fame (2009 film) ») : « Fame (1936 film) » → `fame (1936 film)` ; « Gas (1981 film) », seul
    de sa forme → `gas` ; « John Carpenter », titre nu à côté de « John Carpenter (archbishop of Dublin) » → `john carpenter` (inchangé).
    Avec `CORTEX_SANS_CORRECTION=cle_article` (la mesure témoin) : toujours la forme du titre.
    """
    if not titre:
        return ""
    forme = forme_du_titre(titre)
    if forme not in CLES_PARTAGEES or not correction_active("cle_article"):
        return forme
    return cle_d_article(titre)


def titre_est_une_oeuvre(mots: list[Mot], titre: str) -> bool:
    """L'article parle-t-il d'une œuvre (film, album, roman…) ? Vrai si la parenthèse du titre le dit (« Fly Away Home (2016 film) »,
    « Later (song) ») ou si la première phrase le dit : son premier verbe racine est « be » et l'un de ses attributs finit par un mot
    d'`OEUVRES` (« Kahani Hum Sab Ki is a 1973 Bollywood drama film … »).

    Exemple : titre « The Bandit Buster », [the bandit buster, be(ROOT), a, d:1926, american silent film(compound), western(attr), …] → vrai ; titre
    « Xawery Żuławski », [xawery żuławski, be, a, polish film director(attr)] → faux (« director » n'est pas une œuvre).
    """
    parenthese = re.search(r"\(([^)]*)\)\s*$", titre)
    if parenthese and any(w in OEUVRES for w in parenthese.group(1).lower().split()):
        return True
    racine = next((i for i, m in enumerate(mots) if m.gouverneur == -1), None)
    if racine is None or mots[racine].base != "be":
        return False
    # « is a 1926 American silent film western » : le mot d'œuvre peut être dans un modifieur de l'attribut (« american silent film »
    # est le composant de « western »)
    attributs = [i for i, m in enumerate(mots) if m.gouverneur == racine and m.relation == "attr"
                 and mots[i].base.split(" ")[-1] not in PROFESSIONS]      # « an English film director » : une personne, pas une œuvre
    mots_attributs = [w for a in attributs for w in mots[a].base.split(" ")]
    mots_attributs += [w for m in mots if m.gouverneur in attributs and m.relation in ("compound", "amod", "nmod") for w in m.base.split(" ")]
    return any(w in OEUVRES for w in mots_attributs)


def ramener_pronoms(mots: list[Mot], titre: str | None) -> list[Mot]:
    """Les pronoms « he / she / it » sujets et « his / her / its » possessifs deviennent le sujet de l'article ; dans l'article d'une
    œuvre, « the film » (« the album », « the song »… : `OEUVRES_ANAPHORE`) sujet ou objet aussi.

    Exemple : avec le titre « Xawery Żuławski », [he(PRON, nsubj), is, the, son, of, …] → [`xawery żuławski`(PROPN, nsubj), is, …] ;
    avec le titre « The Bandit Buster » (dont la première phrase dit « is a 1926 American silent film »), « Directed by Richard Thorpe,
    the film stars Buddy Roosevelt » → [direct, by, richard thorpe, the, `the bandit buster`(PROPN, nsubj), star, …]. Sans ce second cas,
    « The film was directed by John Schlesinger » reliait « film » (une notion pour tout le corpus) et pas l'œuvre.
    Ce qu'elle fait : rien sans titre ; sinon remplace chaque pronom de ces deux listes (sujet : relation nsubj ou nsubjpass ;
    possessif : relation poss) par un `Mot` PROPN de base `forme_du_titre(titre)`, même relation, même gouverneur ; si l'article est une
    œuvre (`titre_est_une_oeuvre`), remplace de même chaque nom d'`OEUVRES_ANAPHORE` de relation nsubj / nsubjpass / dobj dont le seul
    dépendant est le déterminant « the » (« the 1973 film », « the film Y » ne sont pas touchés : ils peuvent désigner une autre œuvre).
    """
    if not titre:
        return mots
    forme = forme_du_titre(titre)
    if not forme or len(forme) < 3:
        return mots
    oeuvre = titre_est_une_oeuvre(mots, titre)
    dependants: dict[int, list[int]] = {}
    for i, m in enumerate(mots):
        if m.gouverneur >= 0:
            dependants.setdefault(m.gouverneur, []).append(i)
    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.categorie == "PRON":
            sujet = m.base in PRONOMS_SUJETS and m.relation in ("nsubj", "nsubjpass")
            possessif = m.base in PRONOMS_POSSESSIFS and m.relation == "poss"
            if not (sujet or possessif):
                continue
        elif oeuvre and m.categorie == "NOUN" and m.base in OEUVRES_ANAPHORE and m.relation in ("nsubj", "nsubjpass", "dobj") \
                and m.base != forme and [mots[d].base for d in dependants.get(i, [])] == ["the"]:
            pass   # « the film » : la seule chose qui en dépend est son déterminant « the »
        else:
            continue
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
    rattache = _rattacher_titre_a_la_racine(mots, racine, forme)
    if rattache is not None:
        return rattache
    if correction_active("sujet_copule"):
        rattache = _sujet_de_la_copule_au_titre(mots, forme)
        if rattache is not None:
            return rattache
    sujet = next((i for i, m in enumerate(mots) if m.gouverneur == racine and m.relation in ("nsubj", "nsubjpass")), None)
    if sujet is None:
        return mots, None
    m = mots[sujet]
    if m.categorie != "PROPN" or m.base == forme:
        return mots, None
    mots_titre = set(forme.split(" "))
    mots_sujet = set(m.base.split(" "))
    partage = bool(mots_titre & mots_sujet)
    suivi_date = sujet + 1 < len(mots) and mots[sujet + 1].base.startswith("d:")
    if not (partage or suivi_date):
        return mots, None
    sortie = list(mots)
    sortie[sujet] = Mot(forme=m.forme, base=forme, categorie="PROPN", relation=m.relation, gouverneur=m.gouverneur,
                        traits=m.traits, prefixe=m.prefixe)
    reste = m.base[len(forme) + 1:] if m.base.startswith(forme + " ") else ""
    if reste and suivi_date and correction_active("reste_du_nom") and reste.split(" ")[0] not in POST_NOMINALES | SUFFIXES_DE_NOM:
        # « Abner Benaim (Panamá, 1971) », « Alfonso Rumazo González (Latacunga, 1903 – Caracas, 2002) » : la virgule perdue, la fusion des
        # noms propres colle le lieu au nom (« abner benaim panamá ») ; ramené au titre, le lieu disparaissait (audit 2 : « Panamá effacé ») —
        # il redevient un mot à part, apposé au sujet, devant la date
        return _inserer_apres(sortie, sujet, Mot(forme=reste, base=reste, categorie="PROPN", relation="appos", gouverneur=sujet)), None
    return sortie, (nettoyer_alias(m.base) if alias_plausible(m.base, forme) else None)


SUFFIXES_DE_NOM = {"jr.", "jr", "sr.", "sr", "ii", "iii", "iv", "v", "vi", "the", "of", "de", "von", "van"}


def _inserer_apres(mots: list[Mot], k: int, nouveau: Mot) -> list[Mot]:
    """Insère `nouveau` juste après la position `k` et renumérote les gouverneurs (le gouverneur de `nouveau` est donné dans l'ancienne
    numérotation). Exemple : [abner benaim(nsubj→2), d:1971, be] avec « panamá » après 0 → [abner benaim(nsubj→3), panamá(appos→0), d:1971,
    be]."""
    def renumero(g: int) -> int:
        return g + 1 if g > k else g
    sortie = [Mot(**{**_champs(m), "gouverneur": renumero(m.gouverneur) if m.gouverneur >= 0 else -1}) for m in mots]
    sortie.insert(k + 1, Mot(**{**_champs(nouveau), "gouverneur": renumero(nouveau.gouverneur) if nouveau.gouverneur >= 0 else -1}))
    return sortie


COPULE_PREMIERE_PHRASE_MAX = 40   # la copule de la première phrase est dans ses 40 premiers mots ; au-delà, ce n'est plus la phrase d'ouverture


def _sujet_de_la_copule_au_titre(mots: list[Mot], forme: str) -> tuple[list[Mot], str | None] | None:
    """Le titre est écrit au début de la première phrase, mais l'analyse a donné à sa copule un autre sujet : ce sujet est le titre.

    À quoi ça sert : « Adieu Bonaparte or Bonaparte in Egypt (translit. Weda'an Bonapart) is a 1985 Egyptian-French historical drama film
    directed by Youssef Chahine » (le sujet de « is » est « weda'an bonapart », le titre est une racine à part), « Gérard Oury( born
    Max-Gérard Houry Tannenbaum; 29 April 1919 – 20 July 2006) was a French film director » (sujet « gérard houry tannenbaum », les dates
    lui vont), « Domènec Balmanya i Perera( 29 December 1914 – …) » (sujet « perera ») : le film ou la personne de l'article n'a ni
    réalisateur ni dates (coréférence, ≈ 830 vrais manques de l'audit du banc, 26 octobre 2026).
    Exemple : [adieu bonaparte(PROPN, ROOT), or, bonaparte, in, egypt, translit, weda'an bonapart(nsubj→be), be(ROOT), …] → le sujet
    de « be » prend la base « adieu bonaparte », l'alias rendu est « weda'an bonapart ».
    Ce qu'elle fait : la première copule C (« be ») dans les `COPULE_PREMIERE_PHRASE_MAX` premiers mots ; le titre T (un nom propre de
    base `forme`) placé avant C ; le sujet S de C (`nsubj` / `nsubjpass`), un nom propre placé après T et avant C, d'une autre base. S
    prend la base du titre (même relation, même gouverneur) ; son ancienne base est l'alias si elle est plausible (`alias_plausible`).
    Rend `None` si l'un des trois manque.
    """
    copule = next((i for i, m in enumerate(mots[:COPULE_PREMIERE_PHRASE_MAX]) if m.base == "be" and m.categorie in ("AUX", "VERB")), None)
    if copule is None:
        return None
    titre = next((i for i in range(copule) if mots[i].categorie == "PROPN" and mots[i].base == forme), None)
    if titre is None:
        return None
    # le sujet de la copule, ou d'une proposition qui dépend d'elle (« Domènec Balmanya i Perera( …), also referred to as …, was » : « perera »
    # est le sujet de « referred », advcl de « was »)
    tetes = {copule} | {g for g in range(copule) if mots[g].gouverneur == copule and mots[g].categorie in ("VERB", "AUX")}
    nomme = _nomme_comme(mots, titre)
    debut = 0 if nomme else titre + 1
    sujet = next((i for i in range(debut, copule) if i != titre and mots[i].gouverneur in tetes and mots[i].relation in ("nsubj", "nsubjpass")),
                 None)
    if sujet is None and not any(m.gouverneur == copule and m.relation in ("nsubj", "nsubjpass") for m in mots) \
            and mots[titre].relation not in ("poss", "nsubj", "nsubjpass") and not mots[titre].prefixe \
            and mots[copule].relation not in ("aux", "auxpass"):
        # (« Laurent Tirard( born 18 February 1967) is » : « is » est l'auxiliaire de « born », dont le titre est déjà le sujet — rien à faire)
        # « Wearing Velvet Slippers under a Golden Umbrella (Pronounced as Katipa Phanat See Shwe Htee Hsaung) is a 1970 Burmese film
        # directed by Maung Wunna » : la copule n'a pas de sujet (la parenthèse est lue comme une proposition sujet, `csubj`) ; le titre
        # devient son sujet, la proposition devient une apposition du titre
        sortie = list(mots)
        sortie[titre] = Mot(**{**_champs(mots[titre]), "relation": "nsubj", "gouverneur": copule})
        for i in range(titre + 1, copule):
            if mots[i].gouverneur == copule and mots[i].relation in ("csubj", "csubjpass", "dep", "npadvmod"):
                sortie[i] = Mot(**{**_champs(mots[i]), "relation": "appos", "gouverneur": titre})
        return sortie, None
    if sujet is None or mots[sujet].categorie != "PROPN" or mots[sujet].base == forme:
        return None
    ancien = mots[sujet].base
    sortie = list(mots)
    sortie[sujet] = Mot(**{**_champs(mots[sujet]), "base": forme})
    return sortie, (nettoyer_alias(ancien) if alias_plausible(ancien, forme) else None)


def _nomme_comme(mots: list[Mot], k: int) -> bool:
    """Le mot `k` est-il le nom donné par « known as », « called », « referred to as » ? « Violette, Lady Gardiner( …), known
    professionally as Muriel Box, was … » : « muriel box » (pobj de « as », lui-même sous « known ») → vrai."""
    g = mots[k].gouverneur
    if 0 <= g < len(mots) and mots[g].base == "as":
        g = mots[g].gouverneur
    return 0 <= g < len(mots) and mots[g].categorie == "VERB" and mots[g].base in {"know", "call", "name", "refer", "credit", "bill"}


def alias_plausible(nom: str, forme_titre: str) -> bool:
    """Le nom du sujet est-il une autre graphie de l'article, et pas une partie d'un article qui parle d'autre chose ?

    « charles joel saunders » pour « Charles Saunders » : oui (un mot de plus au milieu). « carlo giuliani » pour « Death of Carlo
    Giuliani », « brooklyn » pour « List of artists from Brooklyn », « pueblo » pour « Media in Pueblo, Colorado », « triumph » pour « A
    Woman's Triumph » : non — tous les mots du nom sont dans le titre et le titre en a d'autres, qui ne sont pas des titres de personne :
    l'article parle d'un événement, d'une liste, d'un lieu, pas de ce nom. Sur 200 liens alias tirés au hasard (26 octobre 2026), 9 des 12
    faux venaient de là. Un nom d'un seul mot n'est jamais un alias (« night », « cup », « french »).
    """
    nom = nettoyer_alias(nom)
    mots_nom = nom.split(" ")
    if len(mots_nom) < 2 or nom in PROFESSIONS:
        return False
    mots_titre = [re.sub(r"[^\w'.-]", "", w) for w in forme_titre.split(" ")]   # « captain america: the winter soldier » : sans le « : »
    mots_titre = [w for w in mots_titre if w]
    if set(mots_nom) <= set(mots_titre):
        extras = [w for w in mots_titre if w not in mots_nom and w not in TITRES_DE_PERSONNE]
        if not extras:
            return True
        # « edward iv » pour « King Edward IV of England » : ce qui reste est la queue « of England » du titre — une désignation, pas un autre sujet
        if mots_nom[-1] in mots_titre:
            queue = mots_titre[mots_titre.index(mots_nom[-1]) + 1:]
            return bool(queue) and queue[0] == "of" and set(extras) <= set(queue)
        return False
    return True


# les post-nominales et les noms de langues qui se collent à un nom dans le texte : « Sir Gilbert Lawrence Chandler KBE CMG », « Deseo( Spanish:
# …) », « Ram Loevy( Hebrew: רם לוי) » — jamais une partie du nom
POST_NOMINALES = {"kg", "kt", "kb", "kcb", "gcb", "gcmg", "kcmg", "cmg", "kbe", "cbe", "obe", "mbe", "dbe", "gbe", "pc", "qc", "kc", "mp", "cm",
                  "rca", "frs", "frsc", "fba", "dso", "dsc", "mc", "vc", "gc", "td", "ra", "bt", "bart", "esq", "esq.", "jp", "dl", "frcs", "frcp",
                  "ao", "ac", "am", "oam", "hi", "cc", "oc", "oq", "cq", "gq"}
LANGUES = {"english", "spanish", "french", "german", "italian", "portuguese", "hebrew", "latin", "greek", "arabic", "turkish", "turkic", "old",
           "russian", "polish", "czech", "hungarian", "romanian", "bengali", "hindi", "tamil", "telugu", "malayalam", "kannada", "marathi",
           "urdu", "persian", "sanskrit", "mandarin", "cantonese", "chinese", "japanese", "korean", "thai", "vietnamese", "indonesian", "malay",
           "dutch", "swedish", "danish", "norwegian", "finnish", "icelandic", "irish", "welsh", "gaelic", "scots", "basque", "catalan", "galician",
           "serbian", "croatian", "bosnian", "slovene", "slovak", "bulgarian", "ukrainian", "belarusian", "lithuanian", "latvian", "estonian",
           "armenian", "georgian", "azerbaijani", "kazakh", "uzbek", "mongolian", "tibetan", "burmese", "khmer", "lao", "sinhala", "nepali",
           "punjabi", "gujarati", "odia", "assamese", "amharic", "swahili", "yiddish", "romanized", "transliterated", "literally", "lit.", "pronounced"}
MOIS_ANGLAIS = {"january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"}


def nettoyer_alias(nom: str) -> str:
    """Un nom débarrassé de ce qui s'y colle sans en faire partie : les post-nominales en bout (« gilbert chandler kbe cmg » → « gilbert
    chandler »), un nom de langue en tête ou en bout (« deseo spanish » → « deseo »), un mois (« noordwolde october » → « noordwolde ») ; vide
    s'il contient une écriture non latine (« ram loevy hebrew רם לוי ») ou s'il ne reste rien."""
    if any(ord(c) > 0x2AF and not (0x1E00 <= ord(c) <= 0x1EFF) for c in nom):
        return ""
    morceaux = [m for m in nom.split(" ") if m]
    abreviations = {"c.", "d.", "b.", "ca.", "fl.", "bapt.", "c", "d", "b"}   # « Charibert I (c. 530) » : « c. » n'est pas un nom
    while morceaux and (morceaux[-1].rstrip(".") in POST_NOMINALES or morceaux[-1] in LANGUES or morceaux[-1] in MOIS_ANGLAIS
                        or morceaux[-1] in abreviations):
        morceaux.pop()
    while morceaux and (morceaux[0] in LANGUES or morceaux[0] in MOIS_ANGLAIS or morceaux[0] in abreviations):
        morceaux.pop(0)
    return " ".join(morceaux)


# les mots qu'un titre d'article ajoute devant un nom de personne sans changer de qui il parle (« King Edward IV of England » / « Edward IV »)
TITRES_DE_PERSONNE = {"king", "queen", "prince", "princess", "emperor", "empress", "duke", "duchess", "count", "countess", "earl", "baron",
                      "baroness", "lord", "lady", "sir", "dame", "saint", "st.", "pope", "archduke", "archduchess", "infante", "infanta",
                      "grand", "sultan", "shah", "tsar", "khan", "the", "of", "and", "de", "von", "van", "jr.", "sr.", "dr.", "mr.", "mrs."}


VERBES_D_AUTRE_NOM = {"release", "know", "title", "retitle", "rename", "call", "distribute", "translate", "market", "show", "screen",
                      "publish", "air", "broadcast", "refer", "credit", "bill", "name"}


def alias_de_la_premiere_phrase(mots: list[Mot], titre: str | None) -> list[tuple[str, str, str]]:
    """Les autres noms du sujet donnés dans la première phrase (« released in the US as Lulu the Tool », « also known as … ») → des liens
    `alias` depuis le titre.

    À quoi ça sert : « The Working Class Goes to Heaven (released in the US as Lulu the Tool) is a 1971 political drama film directed by Elio
    Petri », « Holocaust 2000 (also released as The Chosen and Rain of Fire) is a 1977 horror film » : le jeu peut nommer le film par son
    titre de sortie, et la base n'avait aucun lien entre les deux noms (coréférence : ≈ 830 vrais manques de l'audit, 26 octobre 2026).
    Exemple : [the working class goes to heaven(nsubj→be), release(advcl), in, the, us, as, lulu(pobj→as), the, tool(appos→lulu), be(ROOT),
    …] → [("the working class goes to heaven", "alias", "lulu")] — avec la fusion des noms propres faite avant, « lulu the tool ».
    Ce qu'elle fait : la première copule (« be ») dans les `COPULE_PREMIERE_PHRASE_MAX` premiers mots ; le titre écrit avant elle ; tout
    nom propre placé entre le titre et la copule, objet de « as » sous un verbe de `VERBES_D_AUTRE_NOM` (ou coordonné à un tel objet), d'une
    autre base que le titre, prolongé de ses appositions, donne un alias s'il a deux mots au moins (sans ce filtre, le 26 octobre 2026 :
    +12 juste, +6 faux au banc, les faux venant d'alias d'un mot, « george », « red », « adela » ; avec : +6, +0).
    """
    if not titre:
        return []
    forme = forme_du_titre(titre)
    copule = next((i for i, m in enumerate(mots[:COPULE_PREMIERE_PHRASE_MAX]) if m.base == "be" and m.categorie in ("AUX", "VERB")), None)
    if copule is None:
        return []
    t = next((i for i in range(copule) if mots[i].categorie == "PROPN" and mots[i].base == forme), None)
    if t is None:
        return []
    sortie: list[tuple[str, str, str]] = []
    noms: set[int] = set()
    for k in range(t + 1, copule):
        m = mots[k]
        if m.categorie != "PROPN" or m.base == forme or len(m.base) < 3:
            continue
        g = m.gouverneur
        if m.relation == "conj" and g in noms:
            noms.add(k)
        elif 0 <= g < len(mots) and mots[g].base == "as" and 0 <= mots[g].gouverneur < len(mots) \
                and mots[mots[g].gouverneur].base in VERBES_D_AUTRE_NOM:
            noms.add(k)
        else:
            continue
        # « Lulu the Tool » : l'analyse coupe sur l'article (« lulu », puis « the tool » apposé) ; le nom reprend les mots qui suivent et qui
        # dépendent de lui (apposition nom propre, son déterminant)
        morceaux, j = [m.base], k + 1
        while j < copule and mots[j].categorie in ("DET", "PROPN") and (mots[j].gouverneur == k or
                                                                         (j + 1 < copule and mots[j + 1].gouverneur == k and mots[j].gouverneur == j + 1)):
            morceaux.append(mots[j].base)
            j += 1
        if morceaux[-1] in MOTS_OUTILS_DU_TITRE:
            morceaux = morceaux[:1]
        alias = " ".join(morceaux)
        if " " in alias:   # un seul mot (« known as George », « Red ») : un prénom ou un mot commun, l'alias attirerait d'autres articles
            sortie.append((forme, "alias", alias))
    return sortie


def _rattacher_titre_a_la_racine(mots: list[Mot], racine: int, forme: str) -> tuple[list[Mot], str | None] | None:
    """Le titre fusionné, présent dans la première phrase mais que l'analyse n'a pas pris pour le sujet, devient le sujet de la racine.

    À quoi ça sert : spaCy ne reconnaît pas un titre étranger ou verbal comme un groupe nominal. « Kahani Hum Sab Ki is a 1973 … film »
    fait du titre un `npadvmod` de « is » ; « Say It with Sables is … » un `csubj` ; « Fly Away Home is … » un `advcl` ; « Night and
    Dawn( Spanish: La noche y el alba) is … » met le sujet sur l'alias entre parenthèses ; « The Bloodsucker Leads the Dance is … » fait
    du titre la racine et de « is » sa coordonnée. Dans tous ces cas, `propager_sujet_relatives` et les règles de dates cherchent le
    `nsubj` de la copule et ne trouvent rien : sur les contextes de 2Wiki, c'est la première cause des réalisateurs « sans chemin »
    (le film et son réalisateur sont dans la base, l'événement `direct` n'a pas de patient).
    Exemple : [kahani hum sab ki(PROPN, npadvmod→1), be(ROOT), a, d:1973, bollywood drama film(attr), …] → le titre devient
    `nsubj` de « be » ; [night and dawn(npadvmod→2), spanish la noche y el alba(nsubj→2), be(ROOT), …] → le titre devient le `nsubj`,
    l'alias devient son apposition (`appos`), et l'alias « spanish la noche y el alba » est rendu.
    Ce qu'elle fait : le mot T de base `forme` placé avant la racine, dont le gouverneur est la racine, un auxiliaire de la racine
    (« Why does … » : le titre dépend de « does ») ou le sujet que l'analyse a donné à la racine (l'alias entre parenthèses) ; rien si T
    est déjà `nsubj` / `nsubjpass` de la racine, ou s'il n'y a pas de T ; sinon T prend
    la relation `nsubj` vers la racine, et le `nsubj` que la racine avait déjà devient `appos` de T (un nom propre : l'alias) ou `attr` de
    la racine (un nom commun : l'attribut que l'analyse a pris pour le sujet). Si T est
    lui-même la racine et que « be » est sa coordonnée (`conj`), « be » devient la racine et T son sujet. Rend `(mots, alias)` ou `None`.
    """
    if mots[racine].categorie == "PROPN" and mots[racine].base == forme:
        copule = next((i for i, m in enumerate(mots) if m.gouverneur == racine and m.relation in ("conj", "ccomp", "parataxis", "advcl", "dep")
                       and m.base == "be"), None)   # « All Women Have Secrets is … » : « is » est `ccomp` du titre pris pour une phrase
        if copule is None:
            return None
        sortie = list(mots)
        sortie[copule] = Mot(**{**_champs(mots[copule]), "relation": "ROOT", "gouverneur": -1})
        sortie[racine] = Mot(**{**_champs(mots[racine]), "relation": "nsubj", "gouverneur": copule})
        for i, m in enumerate(mots):      # ce qui dépendait du titre-racine (hors la copule) dépend de la copule
            if m.gouverneur == racine and i != copule:
                sortie[i] = Mot(**{**_champs(m), "gouverneur": copule})
        return sortie, None
    auxiliaires = {i for i, m in enumerate(mots) if m.gouverneur == racine and m.relation in ("aux", "auxpass") and m.categorie == "AUX"}
    sujets = {i for i, m in enumerate(mots) if m.gouverneur == racine and m.relation in ("nsubj", "nsubjpass")}
    # pas un possessif (« His parent Elvira Notari ran … » : le « his » ramené au titre n'est pas une mention du titre comme sujet)
    t = next((i for i, m in enumerate(mots) if i < racine and m.categorie == "PROPN" and m.base == forme and m.relation != "poss"
              and (m.gouverneur == racine or m.gouverneur in auxiliaires
                   or (m.gouverneur in sujets and m.relation in ("appos", "npadvmod", "nmod", "dep", "parataxis", "compound")))), None)
    if t is None or (mots[t].relation in ("nsubj", "nsubjpass") and mots[t].gouverneur == racine):
        return None
    sortie = list(mots)
    sortie[t] = Mot(**{**_champs(mots[t]), "relation": "nsubj", "gouverneur": racine, "prefixe": ""})
    alias = None
    for i, m in enumerate(mots):
        if i != t and m.gouverneur == racine and m.relation in ("nsubj", "nsubjpass") and m.categorie in ("PROPN", "NOUN") and m.base != forme:
            # un nom propre : l'alias entre parenthèses, apposé au titre ; un nom commun (« Why does … is a 1970 German drama FILM » : l'analyse
            # a pris « film » pour le sujet) : c'est l'attribut de la copule
            if m.categorie == "PROPN":
                sortie[i] = Mot(**{**_champs(m), "relation": "appos", "gouverneur": t})
                # un alias est un nom d'au moins deux mots qui n'est pas un qualificatif : « On the Streets( French: Dans les rues) » donnait
                # « on the streets →alias→ french » (la fusion avait écarté « french » du nom), « RFK Must Die » → « assassination »
                if alias is None and alias_plausible(m.base, forme):
                    alias = nettoyer_alias(m.base)
            else:
                sortie[i] = Mot(**{**_champs(m), "relation": "attr"})
    return sortie, alias


def _champs(m: Mot) -> dict:
    return {"forme": m.forme, "base": m.base, "categorie": m.categorie, "relation": m.relation, "gouverneur": m.gouverneur,
            "traits": m.traits, "prefixe": m.prefixe}


def _forme_ecrite(m: Mot) -> list[str]:
    """Les mots de la forme écrite d'un `Mot`, en minuscules, sans ponctuation, le tiret comme un espace — pour comparer au titre.

    Exemple : `Destinies` → ["destinies"] ; `Mothiram(` → ["mothiram"] ; un mot déjà fusionné (`frank r. strayer`, dont la forme
    écrite n'est que celle de sa tête) → les mots de sa base.
    """
    if " " in m.base:
        return m.base.split(" ")
    texte = re.sub(r"[^\w\s'.]", " ", m.forme.lower().replace("-", " "))
    return texte.split() or [m.base]


def mots_comparables(texte: str) -> list[str]:
    """Les mots d'un texte tels qu'on les compare au titre : minuscules, le tiret comme un espace, sans ponctuation sauf l'apostrophe au
    milieu d'un mot.

    Exemple : « diagnosis: death » → ["diagnosis", "death"] ; « strangers' meeting » → ["strangers", "meeting"] ; « my general's women » →
    ["my", "general's", "women"] ; « listen... tanks » → ["listen", "tanks"] ; « frank r. strayer » → ["frank", "r", "strayer"].
    """
    texte = re.sub(r"[^\w\s']", " ", texte.lower().replace("-", " "))
    return [w for w in (m.strip("'") for m in texte.split()) if w]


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
    if len(forme) < 3:
        return mots
    if " " not in forme:
        # un titre d'un seul mot est déjà une notion — sauf si l'analyse l'a lemmatisé autrement : « Lovelines » → « loveline », et le
        # paragraphe ne parle plus jamais du film ; le mot écrit comme le titre reprend la forme du titre
        sortie = list(mots)
        for i, m in enumerate(mots):
            if m.base != forme and " " not in m.base and _forme_ecrite(m) == [forme]:
                sortie[i] = Mot(forme=m.forme, base=forme, categorie="PROPN", relation=m.relation, gouverneur=m.gouverneur,
                                traits=m.traits, prefixe=m.prefixe)
        return sortie
    # la comparaison se fait sur les mots sans ponctuation (`mots_comparables`) : « Diagnosis: Death », « Strangers' Meeting », « Help! Help!
    # Police! » n'étaient jamais retrouvés (le « : » du titre n'est pas un mot de l'analyse) et le sujet de l'article n'était pas une notion
    # (121 faits du banc, sujet à ponctuation, le 26 octobre 2026) ; la notion posée garde la forme du titre (« diagnosis: death »)
    nouvelle = correction_active("titres")
    cible = mots_comparables(forme) if nouvelle else forme.split(" ")
    comparer = (lambda liste: [w for x in liste for w in mots_comparables(x)]) if nouvelle else (lambda liste: liste)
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
            if mots[j].forme.startswith("'") and morceaux and ecrits:
                # « Four's a Crowd », « It's All About Love » : l'analyse détache le clitique « 's » ; dans le titre il est collé au mot
                morceaux[-1] += mots[j].base
                ecrits[-1] += mots[j].forme.lower()
            else:
                morceaux.extend(mots[j].base.split(" "))
                ecrits.extend(_forme_ecrite(mots[j]))
            bases_c, ecrits_c = comparer(morceaux), comparer(ecrits)
            if bases_c == cible or ecrits_c == cible:
                trouve = j
                break
            clitique_suit = nouvelle and j + 1 < n and mots[j + 1].forme.startswith("'")   # « general » puis « 's » : « general's »
            if bases_c != cible[: len(bases_c)] and ecrits_c != cible[: len(ecrits_c)] and not clitique_suit:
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
    racine = next((k for k, m in enumerate(mots) if m.gouverneur == -1), None)
    if nouvelle and racine is not None and not any(k < racine for k in pris) and correction_active("titre_approche"):
        plage = _titre_approche_en_tete(mots, cible, racine)
        if plage is not None:
            debut, fin = plage
            tete = next((k for k in range(debut, fin) if not (debut <= mots[k].gouverneur < fin)), fin - 1)
            for k in range(debut, fin):
                pris[k] = tete
            formes[tete] = forme
            categorie[tete] = "PROPN"
    if not formes:
        return mots
    return _refaire_indices(mots, pris, formes, categorie)


MOTS_OUTILS_DU_TITRE = {"the", "a", "an", "of", "and", "in", "on", "for", "to", "at", "by", "with", "de", "la", "le", "les", "du", "des",
                        "el", "los", "las", "il", "di", "da", "von", "van", "der", "den", "&"}


CATEGORIES_DU_TITRE = {"NOUN", "PROPN", "ADJ", "DET", "ADP", "CCONJ", "PART", "NUM", "PRON", "VERB", "ADV"}


def _titre_approche_en_tete(mots: list[Mot], cible: list[str], racine: int) -> tuple[int, int] | None:
    """Le début de la première phrase écrit le titre à peu près : la plage [0, fin) à fusionner en titre, ou `None`.

    À quoi ça sert : « For Love of an Enemy is a one-reel 1911 American motion picture … directed by Sidney Olcott » (article « For the Love
    of an Enemy »), « Unity railway station is on the Canadian National Railway mainline » (article « Unity station »), « The Roadrunners
    were a band » (article « The Liverpool Roadrunners ») : le titre exact n'est pas dans la phrase, le sujet de l'article n'est pas une
    notion et ses faits ne sont pas écrits (99 faits du banc, sujet « autre », le 26 octobre 2026).
    Exemple : cible ["for", "the", "love", "of", "an", "enemy"], [for, love, of, an, enemy, be(ROOT), …] → (0, 5).
    Ce qu'elle fait : à partir du premier mot, prend les mots dont tous les mots écrits sont des mots du titre ou des mots outils
    (`MOTS_OUTILS_DU_TITRE`), avec au plus un mot plein étranger au titre (« railway ») ; s'arrête au premier autre mot. La plage est
    gardée si elle s'arrête juste avant la racine, une date ou un nombre, finit par un nom (NOUN, PROPN), contient tous les mots pleins
    du titre sauf un au plus (et au moins un), et n'est pas un nom propre complet avec un mot de plus (le cas de `ramener_sujet_au_titre`).
    """
    pleins_titre = [w for w in cible if w not in MOTS_OUTILS_DU_TITRE]
    if not pleins_titre:
        return None
    vus: set[str] = set()
    etrangers = 0
    fin = 0
    while fin < racine:
        if mots[fin].base.startswith("d:") or mots[fin].categorie not in CATEGORIES_DU_TITRE:
            break      # « Raoul A. Walsh (March 11, 1887 – …) » : la date n'est jamais un mot du titre, même si sa forme écrite est « march »
        ecrits = [w for w in mots_comparables(" ".join(_forme_ecrite(mots[fin])))]
        if not ecrits:
            break
        nouveaux = [w for w in ecrits if w not in MOTS_OUTILS_DU_TITRE and w not in pleins_titre]
        if etrangers + len(nouveaux) > 1:
            break
        etrangers += len(nouveaux)
        vus.update(w for w in ecrits if w in pleins_titre)
        fin += 1
    if fin == 0 or mots[fin - 1].categorie not in ("NOUN", "PROPN"):
        return None
    suivant = mots[fin] if fin < len(mots) else None
    if suivant is None or not (fin == racine or suivant.base.startswith("d:") or suivant.categorie == "NUM"):
        return None
    if len(vus) < max(1, len(set(pleins_titre)) - 1):
        return None
    if etrangers and all(mots[k].categorie == "PROPN" for k in range(fin)):
        # « Charles Joel Saunders (8 April 1904 – …) » sous « Charles Saunders (director) » : un nom propre plus long que le titre est le nom
        # complet ; `ramener_sujet_au_titre` le ramène au titre et en fait un alias — la fusion ici perdrait l'alias
        return None
    return 0, fin


# les noms communs qui désignent une personne et dont le nom propre apposé est la vraie partie de l'événement : « directed by his older
# brother N. T. Rama Rao » donnait `direct{agent: old brother}` — un carrefour du corpus — et `n. t. rama rao →identite→ old brother`
PERSONNES_COMMUNES = PROFESSIONS | {"brother", "sister", "son", "daughter", "father", "mother", "husband", "wife", "uncle", "aunt", "nephew",
                                    "niece", "cousin", "friend", "partner", "grandson", "granddaughter", "grandfather", "grandmother",
                                    "mentor", "protégé", "collaborator", "colleague", "sibling", "twin", "widow", "widower", "child",
                                    "parent", "spouse", "fiancé", "fiancée", "boyfriend", "girlfriend", "assistant", "disciple", "pupil",
                                    "student", "successor", "predecessor", "rival", "boss", "employer", "employee"}


def promouvoir_appositions(mots: list[Mot]) -> list[Mot]:
    """Le nom propre apposé à un nom commun de personne prend la place de celui-ci dans la phrase.

    Exemple : [direct, by, his, old brother(pobj→by), n. t. rama rao(appos→brother)] → [direct, by, his, old brother(appos→rao),
    n. t. rama rao(pobj→by)] : l'événement devient `direct{agent: n. t. rama rao}`, et le lien « old brother →identite→ n. t. rama rao »
    garde le mot de parenté. De même « directed by his son Ravi Chopra », « by her husband John McCallum ».
    Ce qu'elle fait : pour chaque nom commun N (NOUN) de relation pobj / nsubj / nsubjpass / dobj dont le dernier mot de la base est dans
    `PERSONNES_COMMUNES`, et qui a un dépendant `appos` nom propre P (pas une date) : P reçoit la relation, le gouverneur et le préfixe de
    N ; N devient `appos` de P ; les autres dépendants de N (déterminant, possessif, épithète) restent sur N.
    """
    sortie = list(mots)
    for n_, m in enumerate(mots):
        if m.categorie != "NOUN" or m.relation not in ("pobj", "nsubj", "nsubjpass", "dobj") or m.base.split(" ")[-1] not in PERSONNES_COMMUNES:
            continue
        p = next((k for k, x in enumerate(mots) if x.gouverneur == n_ and x.relation == "appos" and x.categorie == "PROPN"
                  and not x.base.startswith("d:")), None)
        if p is None:
            continue
        P = mots[p]
        sortie[p] = Mot(forme=P.forme, base=P.base, categorie=P.categorie, relation=m.relation, gouverneur=m.gouverneur, traits=P.traits,
                        prefixe=m.prefixe)
        sortie[n_] = Mot(forme=m.forme, base=m.base, categorie=m.categorie, relation="appos", gouverneur=p, traits=m.traits, prefixe="")
    return sortie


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
    mots = promouvoir_appositions(mots)       # « by his older brother N. T. Rama Rao » : la personne est le nom propre (même passe : appelée en dernier)
    sujets = {m.gouverneur for m in mots if m.relation in ("nsubj", "nsubjpass")}
    ajouts: list[Mot] = []
    for v, verbe in enumerate(mots):
        if verbe.categorie != "VERB" or verbe.relation not in ("acl", "relcl", "conj") or v in sujets or verbe.gouverneur < 0:
            continue
        n = verbe.gouverneur
        nom = mots[n]
        if verbe.relation == "conj" and not (nom.categorie == "NOUN" and nom.relation in ("attr", "appos")):
            continue   # « a film released in 1940 and directed by Dorothy Arzner » : « directed » est coordonné à l'attribut « film »
        x: int | None = None
        if nom.relation in ("attr", "acomp") and nom.gouverneur >= 0:
            x = next((k for k, m in enumerate(mots) if m.gouverneur == nom.gouverneur and m.relation in ("nsubj", "nsubjpass") and m.est_notion()), None)
        elif nom.relation == "appos" and nom.gouverneur >= 0 and mots[nom.gouverneur].est_notion():
            x = nom.gouverneur
        elif nom.relation == "pobj" and nom.gouverneur >= 0 and any(m.gouverneur == v and m.relation == "agent" for m in mots):
            # « Sweet Lies is a 1988 film from Island Pictures, directed by Nathalie Delon » : l'analyse accroche le participe au complément
            # de « from » ; un participe à complément d'agent qualifie l'attribut (le film), pas le distributeur
            prep = mots[nom.gouverneur]
            attr = prep.gouverneur
            if attr >= 0 and mots[attr].categorie == "NOUN" and mots[attr].relation in ("attr", "appos") and mots[attr].gouverneur >= 0:
                x = next((k for k, m in enumerate(mots) if m.gouverneur == mots[attr].gouverneur and m.relation in ("nsubj", "nsubjpass") and m.est_notion()), None)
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


# ───────────────────────────── La coréférence au-delà des pronoms (§8.2.2 du plan) ─────────────────────────────
#
# Mesuré le 26 octobre 2026 sur les 54 957 paragraphes du dev de 2Wiki (202 051 phrases) : 168 sujets de phrase sur 1 000 sont un nom
# commun défini (« the film » 1 552 fois encore non ramené, « his father » 786, « his brother » 547, « the couple » 217, « the band »
# 239, « the company » 214) et 75 sur 1 000 sont un nom de famille seul (« Hamasaki moved to Tokyo », 11 200 fois le dernier mot du
# titre). Chaque fait porté par ces phrases était perdu ou rattaché à un nom commun du corpus entier. Quatre cas, chacun une fonction,
# chacun mesuré seul (couverture stricte et répondeur composé, avant / après) ; `CORTEX_COREF` choisit les cas actifs
# (`CAS_COREFERENCE_DEFAUT` sinon) pour refaire ces mesures.

import os  # noqa: E402

# « the one », « the name », « the part » : des têtes d'attribut qui ne désignent pas l'article ; et les mots de parenté : « X was the son of
# Y » fait de « son » le type du titre, mais « the son » dans la suite du paragraphe est souvent un autre fils
TYPES_EXCLUS = {"one", "name", "part", "member", "kind", "type", "form", "term", "result", "version", "half", "subject", "example",
                "son", "daughter", "child", "wife", "husband", "father", "mother", "brother", "sister", "parent", "spouse", "widow",
                "widower", "consort", "heir", "heiress", "successor", "predecessor"}
# les derniers mots de titre qui ne sont pas un nom de famille : « Wheeling High School », « Fleetwood Mac Live », « Jesus of Nazareth »
PAS_UN_NOM_DE_FAMILLE = OEUVRES | PROFESSIONS | INTERFIXES | TITRES_DE_PERSONNE | {
    "school", "college", "university", "band", "company", "group", "team", "club", "church", "station", "airport", "river", "lake", "island",
    "county", "city", "town", "village", "park", "street", "road", "bridge", "castle", "palace", "house", "hall", "museum", "library",
    "hospital", "festival", "award", "prize", "season", "cup", "league", "war", "battle", "treaty", "act", "day", "night", "live", "ii",
    "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii", "jr", "sr", "junior", "senior", "the", "a", "an"}
PARENTE_VERS_ROLE = {"father": ("pere",), "mother": ("mere",), "wife": ("epoux",), "husband": ("epoux",)}


def _dependants(mots: list[Mot]) -> dict[int, list[int]]:
    """Pour chaque position, les positions des mots qui en dépendent (dans l'ordre de la phrase)."""
    dependants: dict[int, list[int]] = {}
    for i, m in enumerate(mots):
        if m.gouverneur >= 0:
            dependants.setdefault(m.gouverneur, []).append(i)
    return dependants


def _racines(mots: list[Mot]) -> list[int]:
    """Pour chaque mot, la position de la racine de sa phrase (le mot de gouverneur -1 qu'on atteint en remontant).

    Exemple : [the, film(→2), be(ROOT), release(→2), he(→5), die(ROOT)] → [2, 2, 2, 2, 5, 5] : deux phrases dans le même paragraphe.
    Un paragraphe analysé est UNE liste de mots ; ce tableau sert à savoir dans quelle phrase on est, et quelles phrases sont avant.
    """
    racines = [0] * len(mots)
    for i in range(len(mots)):
        j, vus = i, set()
        while 0 <= mots[j].gouverneur < len(mots) and j not in vus:
            vus.add(j)
            j = mots[j].gouverneur
        racines[i] = j
    return racines


def _au_titre(m: Mot, forme: str) -> Mot:
    """Le même mot, devenu le sujet de l'article : nom propre de base `forme`, même relation, même gouverneur, mêmes traits."""
    return Mot(forme=m.forme, base=forme, categorie="PROPN", relation=m.relation, gouverneur=m.gouverneur, traits=m.traits, prefixe=m.prefixe)


def types_du_titre(mots: list[Mot], titre: str) -> set[str]:
    """Les noms communs par lesquels le paragraphe désigne le sujet de l'article.

    Exemple : titre « Jessamine (band) », « Jessamine was an American post-rock band, that recorded … » → {"band"} ; titre « Telus »,
    « Telus Communications is a Canadian national telecommunications company that … » → {"company"} ; « Fly Away Home (2016 film) » →
    {"film"} par la parenthèse ; « Björk is an Icelandic singer, songwriter and actress » → {"singer", "songwriter", "actress"}.
    Ce qu'elle fait : les mots en minuscules de la parenthèse du titre (« (2016 film) » → film ; « (Dubuque) » → rien) ; puis, si la
    première racine est « be » et qu'un de ses sujets est le titre (`forme_du_titre` : `ramener_sujet_au_titre` a déjà fait ce
    travail), le dernier mot de chaque attribut nominal (NOUN, relation attr) et de ce qui lui est coordonné (conj), sauf `TYPES_EXCLUS`.
    """
    types: set[str] = set()
    parenthese = re.search(r"\(([^)]*)\)\s*$", titre)
    if parenthese:
        types |= {w for w in parenthese.group(1).split() if w.isalpha() and w == w.lower()}
    forme = forme_du_titre(titre)
    racine = next((i for i, m in enumerate(mots) if m.gouverneur == -1), None)
    if racine is None or mots[racine].base != "be":
        return types - TYPES_EXCLUS
    dependants = _dependants(mots)
    if not any(mots[d].relation in ("nsubj", "nsubjpass") and mots[d].base == forme for d in dependants.get(racine, [])):
        return types - TYPES_EXCLUS
    attributs = [a for a in dependants.get(racine, []) if mots[a].relation == "attr"]
    for a in list(attributs):
        attributs += [c for c in dependants.get(a, []) if mots[c].relation == "conj"]
    for a in attributs:
        if mots[a].categorie == "NOUN":
            types.add(mots[a].base.split(" ")[-1])
    return types - TYPES_EXCLUS


def ramener_type(mots: list[Mot], titre: str, types: set[str]) -> list[Mot]:
    """Cas (a) et (e) : « the <type du titre> », sujet, objet ou complément (« by the band »), nu (son seul dépendant est « the »), devient
    le sujet de l'article.

    Exemple : titre « Telus » (type {company}), « The company is based in the Vancouver area » → [the, `telus`(PROPN, nsubjpass), …] ;
    titre « Jessamine (band) », « These singles were later collected by the band » → `jessamine` ; titre « Witold Leszczyński » (type
    {director}, « … was a Polish film director »), « the director died during the shoot » → `witold leszczyński`. « The production
    company », « the band's native Seattle » (un possessif a d'autres dépendants) et « the album » dans l'article d'une chanteuse (le type
    est « singer ») ne sont pas touchés. C'est `ramener_pronoms` (« the film » dans l'article d'une œuvre) étendu à tout type, et appliqué
    APRÈS `ramener_sujet_au_titre` : dans « The Working Class Goes to Heaven( released in the US …) is a 1971 … film », la racine n'est
    « be » qu'une fois le titre rattaché, et `ramener_pronoms`, qui tourne avant, n'y voyait pas une œuvre (170 « the film » sur le dev).
    """
    if not types:
        return mots
    forme = forme_du_titre(titre)
    dependants = _dependants(mots)
    sortie = list(mots)
    determinants = [["the"], ["this"]] if correction_active("ce_film") else [["the"]]   # « This film was written by … and directed by …
    oeuvre = bool(types & OEUVRES_ANAPHORE) and correction_active("partition")
    for i, m in enumerate(mots):
        deps = [mots[d].base for d in dependants.get(i, [])]
        if m.categorie == "NOUN" and m.base in types and m.relation in ("nsubj", "nsubjpass", "dobj", "pobj") and m.base != forme \
                and deps in determinants:
            sortie[i] = _au_titre(m, forme)
        elif oeuvre and m.categorie == "NOUN" and m.base.split(" ")[-1] in PARTITIONS and m.relation == "nsubjpass" and "the" in deps \
                and 0 <= m.gouverneur < len(mots) and mots[m.gouverneur].base in VERBES_DE_PARTITION:
            # « The original music score was composed by Michel Colombier » dans l'article d'un film : la partition du film, c'est le film
            # pour `compose` (8 des 15 manques « composer » tracés de l'audit 2, 26 octobre 2026, étaient de cette forme)
            sortie[i] = _au_titre(m, forme)
    return sortie


PARTITIONS = {"score", "music", "soundtrack"}
VERBES_DE_PARTITION = {"compose", "write", "provide", "create", "arrange"}


def ramener_oeuvre_sans_copule(mots: list[Mot], titre: str, types: set[str]) -> list[Mot]:
    """Variante du cas (a) pour un paragraphe qui n'est pas le premier de l'article : « The film was released in 1961 in Japan … » (titre
    « Invasion of the Neptune Men », aucune phrase « X is a … »). Le nom d'œuvre (`OEUVRES_ANAPHORE`) nu, sujet ou objet, renvoie au
    titre si le paragraphe ne dit pas le type du titre (`types` vide) et si le mot n'a pas été employé avant dans le paragraphe autrement
    que nu (« her debut album "A Song for XX" … The album debuted » : « album » a déjà servi avec un autre déterminant, on ne touche pas).
    Mesurée seule (cas « sans_copule ») : gardée seulement si elle fait monter la couverture sans faire monter les réponses fausses.
    """
    if types:
        return mots
    forme = forme_du_titre(titre)
    dependants = _dependants(mots)
    sortie = list(mots)
    employes_autrement: set[str] = set()
    for i, m in enumerate(mots):
        if m.categorie != "NOUN" or m.base not in OEUVRES_ANAPHORE:
            continue
        nu = [mots[d].base for d in dependants.get(i, [])] == ["the"]
        if nu and m.relation in ("nsubj", "nsubjpass", "dobj") and m.base not in employes_autrement and m.base != forme:
            sortie[i] = _au_titre(m, forme)
        elif not nu:
            employes_autrement.add(m.base)
    return sortie


def ramener_parents(mots: list[Mot], titre: str, faits_avant) -> list[Mot]:
    """Cas (c) : « his father / mother / wife / husband » sujet (le « his » déjà ramené au titre par `ramener_pronoms`) devient la personne
    que la règle de parenté a déjà écrite pour le titre dans les phrases d'avant du paragraphe.

    Exemple : titre « James Fox-Lane », « He was the oldest son of Sackville Fox of East Horsley, Surrey, and his wife Ann Holloway. His
    father died in 1760 and left him his estate » → dans la seconde phrase, `father` devient `sackville fox …` (PROPN, nsubj de die) :
    l'événement est `die{agent: sackville fox, moment: 1760}` et non `die{agent: father}`. Sans cette règle, « father » est UNE notion pour
    tout le corpus.
    Ce qu'elle fait : `faits_avant(fin)` rend les événements des règles par relation (`REGLES_RELATIONS` de `vers_takalaya`) sur les mots
    d'avant la position `fin` — appelé une fois par phrase concernée, seulement si le paragraphe en a une (≈ 2 500 paragraphes sur 55 000).
    Le parent est le `pere` / la `mere` d'un événement `parent{enfant: titre}`, l'époux l'autre `epoux` d'un `conjoint` du titre ; il faut
    UN seul nom pour ce rôle (deux graphies ou deux mariages : on ne touche pas). Pas touché non plus : le nom suivi d'une apposition nom
    propre (« his father Thadu was a director » : la règle de parenté s'en occupe) et « his father was <Nom> » (une copule à attribut nom
    propre : c'est la phrase qui NOMME le parent, la règle de parenté la lit).
    """
    if faits_avant is None:
        return mots
    forme = forme_du_titre(titre)
    dependants = _dependants(mots)
    racines = None
    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.categorie != "NOUN" or m.base not in PARENTE_VERS_ROLE or m.relation not in ("nsubj", "nsubjpass"):
            continue
        deps = [mots[d] for d in dependants.get(i, [])]
        if not any(d.relation == "poss" and d.base == forme for d in deps):
            continue
        if any(d.relation == "appos" and d.categorie == "PROPN" for d in deps):
            continue
        verbe = mots[m.gouverneur] if m.gouverneur >= 0 else None
        if verbe is not None and verbe.base == "be" and any(mots[d].relation in ("attr", "appos") and mots[d].categorie == "PROPN"
                                                             for d in dependants.get(m.gouverneur, [])):
            continue
        if racines is None:
            racines = _racines(mots)
        debut = min(j for j in range(len(mots)) if racines[j] == racines[i])
        if debut == 0:
            continue
        noms: set[str] = set()
        for verbe_fait, parties, _ in faits_avant(debut):
            d = dict(parties)
            if verbe_fait == "parent" and d.get("enfant") == forme:
                noms |= {d[r] for r in PARENTE_VERS_ROLE[m.base] if r in d}
            elif verbe_fait == "conjoint" and "epoux" in PARENTE_VERS_ROLE[m.base]:
                epoux = [valeur for role, valeur in parties if role == "epoux"]
                if forme in epoux:
                    noms |= {e for e in epoux if e != forme}
        if len(noms) == 1:
            sortie[i] = _au_titre(m, noms.pop())
    return sortie


def nom_de_famille_du_titre(mots: list[Mot], titre: str) -> str | None:
    """Le nom de famille du sujet de l'article, si le titre a la forme d'un nom de personne : son dernier mot.

    Exemple : « Ayumi Hamasaki » → "hamasaki" ; « Joe Jackson (musician) » → "jackson" ; « Edwin William Gruffydd Richards » → "richards".
    Rien pour : un seul mot (« Telus »), plus de quatre, un chiffre (« 1994–95 Orlando Magic season »), une virgule ou un « of » (« Richard
    of Shrewsbury, Duke of York » : le dernier mot est un lieu), un dernier mot en minuscule, un dernier mot de `PAS_UN_NOM_DE_FAMILLE`
    (« Wheeling High School »), ou un article qui parle d'une œuvre (`titre_est_une_oeuvre` : « The Blood of Fu Manchu »).
    Mesuré : 25 643 des 54 957 titres du dev passent (et 9 102 autres sont des œuvres).
    """
    brut = re.sub(r"\s*\([^)]*\)\s*$", "", titre).strip()
    forme = forme_du_titre(titre)
    mots_forme = forme.split(" ")
    if not 2 <= len(mots_forme) <= 4 or re.search(r"\d", brut) or "," in brut or re.search(r"\s(of|de|del|della|von|van|der)\s", brut.lower()):
        return None
    if not brut.split():
        return None                     # le titre n'est qu'une parenthèse (« (Otto) », « (Fork and Knife) ») : pas un nom de personne
    dernier_brut = brut.split()[-1]
    dernier = mots_forme[-1]
    if not dernier_brut[:1].isupper() or len(dernier) < 3 or dernier in PAS_UN_NOM_DE_FAMILLE or dernier in MOIS_ANGLAIS or dernier in LANGUES:
        return None
    if titre_est_une_oeuvre(mots, titre):
        return None
    return dernier


def ramener_nom_de_famille(mots: list[Mot], titre: str, deja_vus: list[str] | None = None, autres_noms: bool = False) -> list[Mot]:
    """Cas (d) : un nom propre d'UN mot qui est le dernier mot du titre devient le titre ; avec `autres_noms`, aussi le dernier mot d'un nom
    propre complet déjà vu dans le paragraphe (le titre d'abord, puis les noms dans l'ordre où ils sont apparus).

    Exemple : titre « Ayumi Hamasaki », « Born and raised in Fukuoka, Hamasaki moved to Tokyo at fourteen » → `ayumi hamasaki`(PROPN, nsubj
    de move) ; titre « Robert Todd Lincoln », « After the war, Lincoln married Mary Eunice Harlan » → `robert todd lincoln`, bien que
    « Abraham Lincoln » et « Mary Todd Lincoln » soient nommés avant : sur 15 cas ambigus lus (un autre nom du paragraphe finit par le
    même mot), 14 renvoyaient au titre. Le quinzième : « his brother Savile » — le nom seul apposé à un mot de parenté avec possessif
    est un parent, pas le titre : il n'est pas touché (ni quand `promouvoir_appositions` a inversé l'apposition).
    Ce qu'elle fait : rien si le titre n'a pas la forme d'un nom de personne (`nom_de_famille_du_titre`) — sauf avec `autres_noms`, qui
    n'exige rien du titre ; `deja_vus` est la liste des noms complets vus (le titre en tête ; elle est complétée au fil du paragraphe par
    chaque nom propre de deux mots ou plus dont le dernier mot n'est pas dans `PAS_UN_NOM_DE_FAMILLE`) ; chaque PROPN d'un seul mot égal au
    dernier mot d'un nom de `deja_vus` prend ce nom (le premier qui convient).
    """
    forme = forme_du_titre(titre)
    nom_titre = nom_de_famille_du_titre(mots, titre)
    if nom_titre is None and not autres_noms:
        return mots
    vus: list[str] = list(deja_vus or [])
    if nom_titre is not None and forme not in vus:
        vus.insert(0, forme)
    dependants = _dependants(mots)
    sortie = list(mots)

    def parent_appose(i: int) -> bool:
        """« his brother Savile » : le nom seul est apposé à un nom de parenté possédé — ou, après `promouvoir_appositions`, le nom de
        parenté possédé lui est apposé."""
        m = mots[i]
        candidats = [m.gouverneur] if m.relation == "appos" and m.gouverneur >= 0 else []
        candidats += [d for d in dependants.get(i, []) if mots[d].relation == "appos"]
        for c in candidats:
            if mots[c].categorie == "NOUN" and mots[c].base.split(" ")[-1] in PERSONNES_COMMUNES - PROFESSIONS \
                    and any(mots[d].relation == "poss" for d in dependants.get(c, [])):
                return True
        return False

    for i, m in enumerate(mots):
        if m.categorie != "PROPN" or m.base.startswith("d:"):
            continue
        if " " in m.base:
            dernier = m.base.split(" ")[-1]
            if autres_noms and m.base not in vus and len(dernier) >= 3 and dernier not in PAS_UN_NOM_DE_FAMILLE \
                    and m.base.split(" ")[0] not in TITRES_DE_PERSONNE:
                vus.append(m.base)
            continue
        if m.base == forme or len(m.base) < 3:
            continue
        cible = next((nom for nom in vus if nom.split(" ")[-1] == m.base and (autres_noms or nom == forme)), None)
        if cible is None or parent_appose(i):
            continue
        sortie[i] = _au_titre(m, cible)
    if deja_vus is not None:
        deja_vus[:] = vus
    return sortie


TITRES_DEVANT_LE_PRENOM = frozenset({"king", "queen", "prince", "princess", "emperor", "empress", "duke", "duchess", "count", "countess",
                                     "earl", "baron", "baroness", "lord", "lady", "sir", "dame", "saint", "st.", "st", "pope", "archduke",
                                     "archduchess", "infante", "infanta", "grand", "crown", "sultan", "shah", "tsar", "czar", "dr.", "dr"})


def prenoms_du_titre(mots: list[Mot], titre: str) -> set[str]:
    """Les prénoms sous lesquels le texte nomme le sujet d'un article de personne : le premier prénom, et le nom qui précède « of » ou la
    première virgule quand il a plusieurs mots.

    Exemple : « Gerhard VI of Jülich, Count of Berg and Ravensberg » → {"gerhard", "gerhard vi"} ; « Zelda Fitzgerald » → {"zelda"} ; « Marie
    Henriette of Austria » → {"marie", "marie henriette"} ; « Kaikhosro, Prince of Mukhrani » → {"kaikhosro"} ; « Saint Arnulf of Metz » →
    {"arnulf"} ; rien pour une œuvre (`titre_est_une_oeuvre`), un titre d'un seul mot, un premier mot de moins de trois lettres, un chiffre,
    un mot de `PAS_UN_NOM_DE_FAMILLE` (« The », « Wheeling High School »), un mois, une langue.
    Ce qu'elle fait : le titre sans parenthèse ; sa tête avant la première virgule, puis avant « of / de / von / van / the » ; les titres de
    personne retirés devant (`TITRES_DEVANT_LE_PRENOM`)."""
    brut = re.sub(r"\s*\([^)]*\)\s*$", "", titre).strip()
    if re.search(r"\d", brut.split(",")[0]) or len(forme_du_titre(titre).split(" ")) < 2 or titre_est_une_oeuvre(mots, titre):
        return set()
    avant_virgule = forme_du_titre(brut.split(",")[0])
    tete = re.split(r"\s(?:of|de|del|della|von|van|der|the)\s", avant_virgule)[0].strip()
    coupe_au_de = tete != avant_virgule      # « Marie Henriette of Austria » : « marie henriette » est un prénom ; « Robert Henley, 2nd Earl … » :
    morceaux = tete.split(" ")                # « robert henley » est aussi le nom du père (le 1er comte) — seul le prénom est gardé
    while morceaux and morceaux[0] in TITRES_DEVANT_LE_PRENOM:
        morceaux = morceaux[1:]
    if not morceaux:
        return set()
    premier = morceaux[0]
    if len(premier) < 3 or not premier.isalpha() or premier in PAS_UN_NOM_DE_FAMILLE or premier in MOIS_ANGLAIS or premier in LANGUES:
        return set()
    sortie = {premier}
    if len(morceaux) >= 2 and coupe_au_de and not any(NUMERAL_DU_TITRE.match(w) for w in morceaux):
        sortie.add(" ".join(morceaux))
    return sortie - {forme_du_titre(titre)}


NUMERAL_DU_TITRE = re.compile(r"^(?:[ivxl]{1,5}|\d{1,2}(?:st|nd|rd|th)?)$")


def ramener_prenom(mots: list[Mot], titre: str) -> list[Mot]:
    """Cas (f) : un nom propre qui est le prénom du sujet de l'article (`prenoms_du_titre`) devient le titre (PLAN §8.15).

    À quoi ça sert : les articles de souverains et de nobles, et beaucoup d'articles de femmes, nomment leur sujet par son prénom : « Gerhard
    died 18 May 1360 in a tournament in Düsseldorf » (titre « Gerhard VI of Jülich, Count of Berg and Ravensberg »), « Zelda died seven years
    later in a fire » (« Zelda Fitzgerald »), « In 1751 Charlotte married the Hon. George Townshend ». Le cas (d) (`ramener_nom_de_famille`) ne
    prend que le dernier mot d'un titre sans « of » ni virgule : 14 faits « non écrit » dits restaient sans sujet (26 octobre 2026).
    Exemple : titre « James of Avesnes », « At the Battle of Arsuf, James was thrown from his saddle » → `james of avesnes`(PROPN, nsubjpass).
    Ce qu'elle fait : rien si le paragraphe nomme une autre personne de même prénom (un nom propre de plusieurs mots qui commence par le
    prénom et n'est pas le début du titre : « William Herbert, 2nd Earl of Pembroke » dans l'article du 1er comte) ; sinon chaque nom propre
    égal à un prénom du titre prend le titre — sauf apposé à un nom de parenté possédé (« her mother Anne »). Témoin :
    `CORTEX_SANS_CORRECTION=prenom_du_titre`."""
    if not correction_active("prenom_du_titre"):
        return mots
    prenoms = prenoms_du_titre(mots, titre)
    if not prenoms:
        return mots
    forme = forme_du_titre(titre)
    mots_forme = forme.split(" ")
    premiers = {p for p in prenoms if " " not in p}
    for m in mots:
        morceaux = m.base.split(" ")
        if m.categorie == "PROPN" and len(morceaux) > 1 and morceaux[0] in premiers and m.base not in prenoms \
                and morceaux != mots_forme[:len(morceaux)]:
            return mots                       # un homonyme de prénom dans le paragraphe (« raoul i », « robert henley ») : on ne devine pas
    for i, m in enumerate(mots[:-1]):
        suivant = mots[i + 1].base.split(" ")[0]
        if m.categorie == "PROPN" and m.base in premiers and NUMERAL_DU_TITRE.match(suivant) and f"{m.base} {suivant}" != " ".join(mots_forme[:2]):
            return mots                       # « son of Raoul I of Lusignan » dans l'article de Raoul II : un homonyme numéroté
    dependants = _dependants(mots)
    sortie = list(mots)
    for i, m in enumerate(mots):
        if m.categorie != "PROPN" or m.base not in prenoms:
            continue
        if i + 2 < len(mots) and mots[i + 1].base == "of" and mots[i + 2].categorie == "PROPN" \
                and f"{m.base} of {mots[i + 2].base}" not in forme:
            continue                          # « daughter of John … and Barbara of Saxe-Wittenberg » : une autre Barbara (titre « Barbara of Brandenburg »)
        candidats = ([m.gouverneur] if m.relation == "appos" and m.gouverneur >= 0 else []) + \
            [d for d in dependants.get(i, []) if mots[d].relation == "appos"]
        if any(mots[c].categorie == "NOUN" and mots[c].base.split(" ")[-1] in PERSONNES_COMMUNES - PROFESSIONS
               and any(mots[d].relation == "poss" for d in dependants.get(c, [])) for c in candidats):
            continue                          # « her mother Anne » : un parent
        sortie[i] = _au_titre(m, forme)
    return sortie


CAS_COREFERENCE_DEFAUT = "type,famille"   # « parent » et « famille_vus » mesurés et écartés (voir le PLAN §7.4, 26 octobre 2026) ; « prenom » (§8.15)
# mesuré et laissé hors des cas par défaut : +2 écrit juste au banc de 2Wiki, et sur les opérations nouvelles lues dans le corpus des faits
# faux que l'extracteur et les règles rattachaient au sujet (« Adelolf was the father of … an illegitimate son named Baldwin (died 973) » :
# une mort en 973 pour Adelolf) — à activer par `CORTEX_COREF=type,famille,prenom`


def cas_de_coreference() -> set[str]:
    """Les cas actifs de `ramener_references` : la variable d'environnement `CORTEX_COREF` (des noms séparés par des virgules), sinon
    `CAS_COREFERENCE_DEFAUT`."""
    return set(os.environ.get("CORTEX_COREF", CAS_COREFERENCE_DEFAUT).split(","))


def ramener_references(mots: list[Mot], titre: str | None, deja_vus: list[str] | None = None, faits_avant=None,
                       cas: set[str] | None = None) -> list[Mot]:
    """Les références au-delà des pronoms, ramenées à l'entité qu'elles désignent — à appeler après `ramener_sujet_au_titre` et
    `propager_sujet_relatives`, avant les règles de dates et les règles par relation.

    Exemple : titre « Robert Todd Lincoln », paragraphe « Robert Todd Lincoln (…) was an American politician, lawyer, and businessman. (…)
    After the war, Lincoln married Mary Eunice Harlan » → le second « Lincoln » est `robert todd lincoln` ; les mots qui suivent le titre
    (« politician », « lawyer », « businessman ») sont ses types : « the politician » le désignerait aussi.
    Ce qu'elle fait : rien sans titre ; sinon, dans l'ordre, les cas actifs — « type » (`types_du_titre` + `ramener_type` : cas a et e),
    « sans_copule » (`ramener_oeuvre_sans_copule`), « parent » (`ramener_parents`, cas c ; il faut `faits_avant`), « famille »
    (`ramener_nom_de_famille`, cas d), « famille_vus » (la même avec les autres noms du paragraphe), « prenom » (`ramener_prenom`, cas f).
    `cas` vaut par défaut la variable
    d'environnement `CORTEX_COREF` (liste séparée par des virgules), sinon `CAS_COREFERENCE_DEFAUT`.
    """
    if not titre:
        return mots
    forme = forme_du_titre(titre)
    if not forme or len(forme) < 3:
        return mots
    if cas is None:
        cas = cas_de_coreference()
    if "type" in cas or "sans_copule" in cas:
        types = types_du_titre(mots, titre)
        if "type" in cas:
            mots = ramener_type(mots, titre, types)
        if "sans_copule" in cas:
            mots = ramener_oeuvre_sans_copule(mots, titre, types)
    if "parent" in cas:
        mots = ramener_parents(mots, titre, faits_avant)
    if "famille" in cas or "famille_vus" in cas:
        mots = ramener_nom_de_famille(mots, titre, deja_vus, autres_noms="famille_vus" in cas)
    if "prenom" in cas:
        mots = ramener_prenom(mots, titre)
    return mots
