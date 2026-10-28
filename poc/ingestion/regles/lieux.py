"""Les lieux et les pays dans l'ingestion : lieu de naissance, lieu de mort, nationalité d'une personne, pays d'une œuvre ou d'un lieu.

À quoi ça sert : sur la base construite depuis les paragraphes de 2Wiki, les relations « place of birth » et « place of death » sont
couvertes à 12 %, « country of citizenship » à 20 %, « country of origin » à 27 %, « country » à 26 % (`2wiki-contextes.couverture.txt`).
Trois raisons, lues dans les phrases manquées :
1. « He was born in Del Norte, Colorado, and died in Hollywood, California. » — l'analyse retire la virgule, et `fusionner_noms_propres`
   fait UN mot de « del norte colorado » ; l'événement `bear{patient: j. searle dawley, lieu: del norte colorado}` existe, mais la question
   demande « Colorado », qui n'est relié à rien ;
2. « Sidney Olcott was a Canadian-born film producer » — la nationalité est un adjectif ; l'extracteur du POC en fait au mieux
   `canadian →attribut→ film producer`, jamais un lien de la personne vers un pays ; et l'adjectif est souvent absorbé dans le groupe
   nominal fusionné (« american film director » est un seul mot) ;
3. « Blind Shaft is a 2003 Chinese film » — même chose pour le pays d'une œuvre ; « Kosobokovo is a rural locality in Shipunovsky
   District, Altai Krai, Russia » — le pays d'un lieu est le dernier maillon d'une chaîne fusionnée.

Ce que la règle écrit (des LIENS de profil, lus par le répondeur avec exactement ces noms de rôles) :
- `(X, "lieu_naissance", L)` pour CHAQUE maillon de la chaîne « born in L1, L2 » — « j. searle dawley →lieu_naissance→ del norte »,
  « … →lieu_naissance→ colorado », et aussi la chaîne entière « del norte colorado » (les preuves de 2Wiki écrivent les deux formes) ;
- `(X, "lieu_mort", L)` de même pour « died in … », « died at … » ;
- `(X, "nationalite", P)` pour une personne : « sidney olcott →nationalite→ canadian » ET « sidney olcott →nationalite→ canada » — les
  preuves de 2Wiki donnent l'adjectif 4 fois sur 5 (« American » 594 fois, « United States » 62 fois, « America » 65 fois), donc les deux
  formes sont écrites, et pour les États-Unis les deux noms courants (« united states », « america ») ;
- `(X, "pays", P)` pour une œuvre, un groupe, une organisation ou un lieu : « blind shaft →pays→ chinese », « blind shaft →pays→ china » ;
  « kosobokovo →pays→ russia » (le dernier maillon de la chaîne, s'il est un pays connu).

X est la forme de base du sujet (le titre de l'article quand le sujet est un pronom ramené par `entites.ramener_pronoms`). Le titre de
l'article reçoit aussi le lien quand le sujet partage un mot avec lui (« Dear was born in Toronto » dans « William Dear » ; « Alfred
Zinnemann (…) was an Austrian-born American film director » dans « Fred Zinnemann ») — mais pas quand il n'en partage aucun : la phrase
parle alors de quelqu'un d'autre.

Comment on redécoupe une chaîne fusionnée : la virgule est perdue, on retire par la fin les pays et régions connus (`PAYS`, `REGIONS` :
« colorado », « new york », « russia »…) et les divisions nommées par leur type (« butler county », « altai krai ») ; ce qui reste devant
est un seul maillon. « new hyde park new york » → « new hyde park », « new york » ; « mount olive butler county alabama » → « mount olive »,
« butler county », « alabama ».

Les cinq formes reconnues :
1. **le verbe** : « born in L », « died in L », « died at L », « born 3 July 1944, Nérac, France » — le lieu dépend de `bear` / `die` par
   une préposition de lieu, ou suit la date sans préposition ; « died at his home in Branson » descend d'un cran par « home » ; le sujet
   est celui du verbe, ou, par remontée, celui de la proposition dont le verbe dépend (« He was born in X, and died in Y » : `die` est
   `conj` de `bear` ; « Born in Richmond, Virginia, …, D'Angelo taught himself piano » : `bear` est `advcl` de `teach`) ; sans aucun
   sujet, le titre de l'article ;
2. **la parenthèse** qui suit le nom en tête de phrase : « Giuseppe Colizzi (1925, Rome, Italy – 23 August 1978, Rome, Italy) » — un nom
   propre juste après la première date (ou avant elle) est le lieu de naissance, juste après la deuxième (ou avant elle) le lieu de
   mort ; « Primo Mori (San Miniato, 7 April 1944) » — la fusion des noms propres a collé le lieu au nom (`primo mori san miniato`) : ce
   qui suit le titre de l'article est le lieu. Le nom doit ouvrir sa phrase : « Henry V (1989), Much Ado About Nothing (1993) » n'est pas
   une parenthèse biographique ;
3. **l'attribut d'une copule** : « X is a Canadian-born film producer », « X is a 2003 Chinese film », « The Church, an Australian rock
   band, … » — tous les adjectifs de nationalité du groupe attribut (dans sa base fusionnée, ou pendus à lui, tiret final retiré) ;
   `nationalite` si la tête du groupe désigne une personne (tout ce qui n'est pas dans `CHOSES`), `pays` sinon ;
4. **le lieu d'un lieu** : « X is a village in northwestern Syria », « X is located in Vaughan, Ontario, Canada », « X is a tributary of
   the river Bârzava in Romania » — la chaîne qui dépend par « in » de l'attribut géographique (`village`, `river`, `locality`…) ou du
   verbe `locate`, en descendant par « of » et les appositions ; le lien `pays` vers les maillons qui sont des pays connus ;
5. **« from L » d'une personne** : « Lauren Alaina is an American singer from Rossville, Georgia » — les preuves de 2Wiki y lisent le lieu
   de naissance ; la chaîne qui dépend par « from » de l'attribut d'une personne reçoit `lieu_naissance`.
"""

from __future__ import annotations

import os
import sys

from cortex.comptage import correction_active
from cortex.extraction import Mot
from ingestion.dates import OEUVRES, ROLE_ALIAS, VERBES_MORT, VERBES_NAISSANCE, VERBES_QUI_NOMMENT, est_date, parenthese_du_sujet
from ingestion.entites import forme_du_titre
from ingestion.index_mots import dependants
from ingestion.vers_takalaya import inscrire_regle

ROLE_LIEU_NAISSANCE, ROLE_LIEU_MORT, ROLE_NATIONALITE, ROLE_PAYS = "lieu_naissance", "lieu_mort", "nationalite", "pays"
# « plainfield new jersey →dans→ new jersey » : le lieu qui englobe un lieu (ce n'est pas un alias : New Jersey n'est pas Plainfield)
ROLE_DANS = "dans"

# L'adjectif de nationalité (tel que 2Wiki l'écrit dans ses preuves : « American », « French », « Canadian ») → le nom du pays.
# Les 2 146 preuves « country of citizenship » de dev.json : American 594, French 163, British 153, Italian 104, German 102, Canadian 92,
# puis America 65, United States 62, Indian 39, France 39, Australian 35, India 34, English 24, Spanish 22, Austrian 21…
PAYS_DE_L_ADJECTIF: dict[str, str] = {
    "american": "united states", "u.s.": "united states", "usa": "united states", "french": "france", "british": "united kingdom", "english": "england", "scottish": "scotland",
    "welsh": "wales", "irish": "ireland", "italian": "italy", "german": "germany", "canadian": "canada", "indian": "india",
    "australian": "australia", "spanish": "spain", "austrian": "austria", "swedish": "sweden", "hungarian": "hungary",
    "norwegian": "norway", "chinese": "china", "argentine": "argentina", "argentinian": "argentina", "argentinean": "argentina",
    "russian": "russia", "soviet": "soviet union", "dutch": "netherlands", "japanese": "japan", "czech": "czech republic",
    "czechoslovak": "czechoslovakia", "polish": "poland", "danish": "denmark", "belgian": "belgium", "brazilian": "brazil",
    "romanian": "romania", "mexican": "mexico", "portuguese": "portugal", "greek": "greece", "turkish": "turkey", "swiss": "switzerland",
    "finnish": "finland", "filipino": "philippines", "filipina": "philippines", "philippine": "philippines", "korean": "korea",
    "south korean": "south korea", "north korean": "north korea", "iranian": "iran", "persian": "iran", "israeli": "israel",
    "egyptian": "egypt", "pakistani": "pakistan", "bangladeshi": "bangladesh", "sri lankan": "sri lanka", "nepalese": "nepal",
    "nepali": "nepal", "thai": "thailand", "vietnamese": "vietnam", "indonesian": "indonesia", "malaysian": "malaysia",
    "singaporean": "singapore", "taiwanese": "taiwan", "hong kong": "hong kong", "new zealand": "new zealand", "serbian": "serbia",
    "croatian": "croatia", "yugoslav": "yugoslavia", "yugoslavian": "yugoslavia", "slovenian": "slovenia", "slovene": "slovenia",
    "bulgarian": "bulgaria", "ukrainian": "ukraine", "lithuanian": "lithuania", "latvian": "latvia", "estonian": "estonia",
    "icelandic": "iceland", "cuban": "cuba", "chilean": "chile", "peruvian": "peru", "colombian": "colombia", "venezuelan": "venezuela",
    "uruguayan": "uruguay", "bolivian": "bolivia", "ecuadorian": "ecuador", "paraguayan": "paraguay", "dominican": "dominican republic",
    "puerto rican": "puerto rico", "jamaican": "jamaica", "haitian": "haiti", "guatemalan": "guatemala", "panamanian": "panama",
    "costa rican": "costa rica", "south african": "south africa", "nigerian": "nigeria", "kenyan": "kenya", "ghanaian": "ghana",
    "ethiopian": "ethiopia", "moroccan": "morocco", "algerian": "algeria", "tunisian": "tunisia", "senegalese": "senegal",
    "ivorian": "ivory coast", "cameroonian": "cameroon", "congolese": "congo", "angolan": "angola", "lebanese": "lebanon",
    "syrian": "syria", "iraqi": "iraq", "saudi": "saudi arabia", "jordanian": "jordan", "armenian": "armenia", "georgian": "georgia",
    "azerbaijani": "azerbaijan", "kazakh": "kazakhstan", "uzbek": "uzbekistan", "mongolian": "mongolia", "burmese": "myanmar",
    "cambodian": "cambodia", "afghan": "afghanistan", "tibetan": "tibet", "byzantine": "byzantine empire", "ottoman": "ottoman empire",
    "prussian": "prussia", "slovak": "slovakia", "maltese": "malta", "cypriot": "cyprus", "albanian": "albania", "macedonian": "macedonia",
    "bosnian": "bosnia and herzegovina", "montenegrin": "montenegro", "moldovan": "moldova", "belarusian": "belarus",
    "luxembourgish": "luxembourg", "west german": "west germany", "east german": "east germany", "bavarian": "bavaria",
    "catalan": "catalonia", "basque": "basque country", "quebec": "quebec", "québécois": "quebec", "flemish": "flanders",
    "sicilian": "sicily", "sardinian": "sardinia", "corsican": "corsica", "tamil": "tamil nadu", "bengali": "bengal", "punjabi": "punjab",
}

# D'autres noms courants du même pays, écrits aussi dans les preuves : « America » 65 fois, « U.S. » 13 fois, « US » 6 fois.
AUTRES_NOMS_DU_PAYS: dict[str, tuple[str, ...]] = {
    "united states": ("america", "u.s."),
    "united kingdom": ("britain", "great britain"),
    # « an English singer » : la preuve dit « British » 153 fois, « United Kingdom » 19 fois — l'Angleterre est dans le Royaume-Uni
    "england": ("british", "united kingdom"),
    "scotland": ("british", "united kingdom"),
    "wales": ("british", "united kingdom"),
    "northern ireland": ("british", "united kingdom"),
}

# Les mots de métier : un groupe qui en contient un désigne une personne, même si la fusion lui a collé « film » en tête (« american actor
# film » dans « an Irish – American actor, film producer »).
PERSONNES: frozenset[str] = frozenset({
    "actor", "actress", "director", "producer", "screenwriter", "writer", "author", "singer", "songwriter", "musician", "composer",
    "painter", "sculptor", "artist", "poet", "novelist", "playwright", "dramatist", "journalist", "editor", "publisher", "critic",
    "filmmaker", "cinematographer", "animator", "comedian", "dancer", "choreographer", "conductor", "pianist", "violinist", "guitarist",
    "drummer", "rapper", "dj", "model", "presenter", "host", "announcer", "broadcaster", "politician", "statesman", "diplomat",
    "lawyer", "judge", "general", "officer", "soldier", "admiral", "king", "queen", "prince", "princess", "duke", "duchess", "count",
    "countess", "earl", "baron", "emperor", "empress", "ruler", "monarch", "nobleman", "noblewoman", "aristocrat", "bishop", "priest",
    "cardinal", "pope", "rabbi", "monk", "nun", "saint", "scientist", "physicist", "chemist", "biologist", "mathematician", "engineer",
    "architect", "physician", "doctor", "surgeon", "nurse", "professor", "teacher", "scholar", "historian", "philosopher",
    "economist", "sociologist", "psychologist", "linguist", "archaeologist", "explorer", "aviator", "astronaut", "athlete", "player",
    "footballer", "boxer", "wrestler", "swimmer", "cyclist", "racer", "driver", "coach", "manager", "executive", "businessman",
    "businesswoman", "entrepreneur", "industrialist", "banker", "financier", "merchant", "inventor", "designer", "photographer",
    "illustrator", "cartoonist", "activist", "educator", "chef", "farmer", "pilot", "sailor", "pirate", "outlaw", "criminal", "spy",
    "figure", "personality", "celebrity", "socialite", "philanthropist", "humanitarian", "missionary", "theologian", "mystic",
    "magician", "clown", "puppeteer", "performer", "entertainer", "lyricist", "arranger", "producer", "showrunner", "voice",
    "stuntman", "bodybuilder", "gymnast", "skater", "skier", "climber", "jockey", "golfer", "cricketer", "rugby", "tennis",
})

# Un gentilé qui qualifie le mot suivant, pas la personne : « an American football player » joue au football américain (il peut être
# canadien), « a French horn player » joue du cor, « a British Museum curator » travaille au British Museum, « a Dominican friar » est de
# l'ordre de saint Dominique. Ni nationalité écrite (`nationalites_du_texte`), ni gentilé retiré du métier (`metier_sans_gentile`).
# Témoin : `CORTEX_SANS_CORRECTION=gentile_qualifiant`. (« english language film » était déjà écarté par « language ».)
GENTILES_QUI_QUALIFIENT: frozenset[str] = frozenset({
    "american football", "canadian football", "australian rules", "australian rule", "french horn", "english horn", "british museum",
    "british library", "dominican friar", "dominican order", "dominican priest", "dominican nun", "dominican monk", "dominican sister",
})

# Les têtes de groupe qui désignent une personne par sa fonction sans être dans `PERSONNES` (lues sur les cibles de `identite` de
# wikidata-test, 26 octobre 2026) ; et les mots en -er, -or, -ist… qui n'en désignent pas (« border », « business »).
FONCTIONS_EN_PLUS: frozenset[str] = frozenset({
    "poet", "judge", "coach", "king", "monk", "guard", "champion", "general", "athlete", "quarterback", "linebacker", "fullback",
    "halfback", "cornerback", "receiver", "judoka", "samurai", "saint", "rabbi", "priest", "prelate", "knight", "official", "academic",
    "expatriate", "refugee", "settler", "citizen", "emperor", "friar", "canoeist", "hurler", "fencer", "rower", "attorney", "jurist",
    "landowner", "clergyman", "defenceman", "nobleman", "noblewoman", "pitcher", "catcher", "goalkeeper", "midfielder", "striker",
    "defender", "winger", "forward", "tenor", "soprano", "baritone", "bass", "mezzo-soprano", "contralto", "viceroy",
    "conquistador", "businesspeople", "businessperson", "personnel", "mp", "senator", "minister", "chancellor", "mayor", "governor",
})
SUFFIXES_DE_FONCTION = ("er", "or", "ist", "ian", "ess", "ant", "man", "woman", "eur", "ee")
NON_FONCTIONS: frozenset[str] = frozenset({
    "border", "order", "number", "letter", "water", "paper", "chapter", "corner", "matter", "winter", "tower", "computer", "river",
    "career", "headquarter", "headquarters", "quarter", "cancer", "power", "flower", "silver", "member", "monster", "minor", "door",
    "floor", "color", "colour", "honor", "honour", "error", "mirror", "terror", "sector", "factor", "motor", "harbor", "tractor",
    "business", "press", "process", "access", "progress", "congress", "address", "success", "wilderness", "chess", "class", "mass",
    "glass", "grass", "dress", "fortress", "mattress", "christian", "civilian", "woman", "man", "plant", "restaurant", "warrant",
    "variant", "descent", "center", "centre", "tree", "committee", "jubilee", "coffee", "degree", "fee", "guarantee",
})


def designe_une_fonction(tete: str) -> bool:
    """La tête d'un groupe nominal désigne-t-elle une personne par son métier ou sa fonction ? « lawyer », « actress », « politician »,
    « quarterback » : oui ; « film », « surname », « word », « border », « people » : non.

    À quoi ça sert : `metier_sans_gentile` ne retire le gentilé que d'un métier (« american lawyer » → « lawyer ») ; devant une chose, le
    gentilé dit autre chose qu'une nationalité (« an English word », « a Polish-language surname ») et le groupe reste entier.
    Ce qu'elle fait : vrai si la tête est dans `PERSONNES`, dans `FONCTIONS_EN_PLUS`, ou finit par un suffixe d'agent
    (`SUFFIXES_DE_FONCTION` : -er, -or, -ist, -ian, -ess, -ant, -man…) sans être une chose (`CHOSES`), un mot de `NON_FONCTIONS`, un
    gentilé (« german » finit par -man) ni un nom en -ness (« business », « illness ») ; « woman » et « man » seuls ne sont pas des métiers
    (« an American woman » : une ligne de catégorie).
    """
    if tete in PERSONNES or tete in FONCTIONS_EN_PLUS:
        return True
    if tete in CHOSES or tete in NON_FONCTIONS or tete in PAYS_DE_L_ADJECTIF or len(tete) < 4 or tete.endswith("ness"):
        return False
    return tete.endswith(SUFFIXES_DE_FONCTION)


def membre_de_liste_admis(attribut: str, membre: str) -> bool:
    """Un nom coordonné à l'attribut d'une copule (`extraction.sujets_des_attributs_coordonnes`) est-il écrit en `identite` du sujet ?

    À quoi ça sert : la liste d'attributs est fiable quand elle énumère des métiers (« a Polish comedian, singer and actor ») ou des sortes
    de lieux et de choses (« a village and municipality », « a market town and civil parish ») ; ailleurs, l'analyse coordonne à l'attribut
    des noms qui appartiennent à un complément (lu sur 40 liens de wikidata-test, 26 octobre 2026 : « Sara Page was a British artist,
    portrait and figurative painter » → portrait ; « the gender makeup … was 46.1% male and 53.9% female » → female).
    Exemple : (« american lawyer », « businessman ») → vrai ; (« village », « municipality ») → vrai ; (« artist », « portrait ») → faux ;
    (« station », « hub ») → faux.
    Ce qu'elle fait : vrai si la tête du membre est un métier (`designe_une_fonction`), ou si les têtes de l'attribut et du membre sont toutes
    deux des choses connues (`CHOSES`).
    """
    tete_membre, tete_attribut = membre.split(" ")[-1], attribut.split(" ")[-1]
    return designe_une_fonction(tete_membre) or (tete_attribut in CHOSES and tete_membre in CHOSES)


def metier_sans_gentile(base: str) -> str:
    """Le métier écrit seul : les gentilés de tête d'un groupe nominal fusionné sont retirés quand la tête est un métier.

    À quoi ça sert : la fusion des groupes récurrents (`entites.fusionner_groupes_contigus`) fait un seul nœud de « american lawyer »,
    « pakistani television actress », « polish footballer » ; le lien `identite` du sujet allait vers ce nœud et jamais vers « lawyer » :
    deux avocats, l'un américain et l'autre polonais, n'avaient aucun métier en commun dans la base. Le gentilé n'est pas perdu : la règle
    de l'attribut (`_nationalite_et_pays_par_l_attribut`) écrit déjà `→nationalite→ united states` depuis le même groupe (vérifié sur
    wikidata-test, 26 octobre 2026 : 2 549 des 2 561 liens `identite` à gentilé du sujet d'un article ont la nationalité écrite dans le même
    article ; les 12 autres sont des « Spanish-language telenovela », « English word », où le gentilé n'est pas une nationalité).
    Exemple : « american lawyer » → « lawyer » ; « pakistani television actress » → « television actress » (le qualificatif de métier
    reste : Wikidata a « television actor », « film director », « baseball player » comme métiers) ; « austrian american film director » →
    « film director » ; « south korean actor » → « actor » ; « american football player » → inchangé (`GENTILES_QUI_QUALIFIENT`) ;
    « english language film », « italian surname » → inchangés (la tête n'est pas un métier) ; « english football league player » →
    inchangé (le gentilé qualifie la ligue) ; « polish » → inchangé (rien ne reste).
    Ce qu'elle fait : retire les gentilés de tête un par un (le bigramme d'abord : « south korean », « new zealand »), s'arrête devant un
    gentilé qui qualifie le mot suivant ; rend la base intacte si la tête n'est pas un métier (`designe_une_fonction`) ou si rien ne reste.
    Témoin : `CORTEX_SANS_CORRECTION=metier_sans_gentile`.
    """
    if not correction_active("metier_sans_gentile"):
        return base
    mots = base.split(" ")
    if len(mots) < 2 or not designe_une_fonction(mots[-1]) or "league" in mots:
        return base   # « english football league player », « ukrainian premier league player » : le gentilé qualifie la ligue
    i = 0
    while i < len(mots) - 1:
        bigramme = " ".join(mots[i:i + 2])
        if correction_active("gentile_qualifiant") and bigramme in GENTILES_QUI_QUALIFIENT:
            break
        if i + 2 < len(mots) and bigramme in PAYS_DE_L_ADJECTIF:
            i += 2
            continue
        mot = _sans_tiret(mots[i])
        if mot in PAYS_DE_L_ADJECTIF and mots[i + 1] != "language":
            i += 1
            continue
        break
    return " ".join(mots[i:]) if 0 < i < len(mots) else base

# Les pays, pour reconnaître le dernier maillon d'une chaîne (« …, Russia ») : ceux de la table, plus ceux dont l'adjectif est rare.
PAYS: frozenset[str] = frozenset(PAYS_DE_L_ADJECTIF.values()) | frozenset({
    "cape verde", "botswana", "south africa", "zimbabwe", "zambia", "mozambique", "tanzania", "uganda", "rwanda", "sudan", "libya",
    "mali", "niger", "chad", "madagascar", "mauritius", "namibia", "guinea", "sierra leone", "liberia", "togo", "benin", "gabon",
    "nicaragua", "honduras", "el salvador", "belize", "trinidad and tobago", "barbados", "bahamas", "bermuda", "greenland",
    "fiji", "samoa", "tonga", "papua new guinea", "laos", "bhutan", "maldives", "brunei", "qatar", "bahrain", "kuwait", "oman",
    "yemen", "united arab emirates", "kyrgyzstan", "tajikistan", "turkmenistan", "liechtenstein", "monaco", "andorra", "san marino",
    "vatican city", "kosovo", "united states of america", "usa", "america", "britain", "great britain", "ussr", "czechoslovakia",
    "holland", "burma", "zaire", "rhodesia", "palestine", "scotland", "wales", "northern ireland", "england", "ireland",
})

# Les régions (états, provinces, comtés, Länder…) : les maillons qui précèdent le pays, ou qui ferment la chaîne quand le pays est tu
# (« Hollywood, California »).
REGIONS: frozenset[str] = frozenset({
    # les États-Unis
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado", "connecticut", "delaware", "florida", "georgia", "hawaii",
    "idaho", "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana", "maine", "maryland", "massachusetts", "michigan",
    "minnesota", "mississippi", "missouri", "montana", "nebraska", "nevada", "new hampshire", "new jersey", "new mexico", "new york",
    "north carolina", "north dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode island", "south carolina", "south dakota",
    "tennessee", "texas", "utah", "vermont", "virginia", "washington", "west virginia", "wisconsin", "wyoming", "d.c.",
    "washington d.c.", "district of columbia", "puerto rico",
    # le Canada
    "ontario", "quebec", "british columbia", "alberta", "manitoba", "saskatchewan", "nova scotia", "new brunswick", "newfoundland",
    "newfoundland and labrador", "prince edward island", "yukon", "nunavut", "northwest territories",
    # l'Australie
    "new south wales", "victoria", "queensland", "south australia", "western australia", "tasmania", "northern territory",
    "australian capital territory",
    # le Royaume-Uni et l'Irlande
    "somerset", "kent", "surrey", "sussex", "west sussex", "east sussex", "essex", "yorkshire", "west yorkshire", "north yorkshire",
    "lancashire", "devon", "cornwall", "hampshire", "middlesex", "hertfordshire", "cheshire", "derbyshire", "norfolk", "suffolk",
    "dorset", "wiltshire", "gloucestershire", "oxfordshire", "cambridgeshire", "lincolnshire", "nottinghamshire", "staffordshire",
    "warwickshire", "worcestershire", "shropshire", "cumbria", "northumberland", "durham", "merseyside", "greater manchester",
    "west midlands", "greater london", "county dublin", "county cork",
    # l'Allemagne, l'Autriche, la Suisse
    "bavaria", "saxony", "hesse", "prussia", "baden-württemberg", "baden württemberg", "brandenburg", "thuringia", "westphalia",
    "north rhine-westphalia", "north rhine westphalia", "rhineland-palatinate", "rhineland palatinate", "lower saxony",
    "schleswig-holstein", "schleswig holstein", "silesia", "pomerania", "tyrol", "styria", "carinthia", "lower austria",
    "upper austria",
    # l'Italie, l'Espagne, la France
    "tuscany", "lombardy", "sicily", "sardinia", "piedmont", "veneto", "liguria", "campania", "apulia", "calabria", "lazio",
    "emilia-romagna", "emilia romagna", "catalonia", "andalusia", "galicia", "castile", "basque country", "aragon", "valencia",
    "brittany", "normandy", "provence", "alsace", "lorraine", "burgundy", "aquitaine", "corsica", "île-de-france", "ile de france",
    # l'Europe centrale et de l'Est, la Russie
    "bohemia", "moravia", "flanders", "wallonia", "transylvania", "wallachia", "moldavia", "bessarabia", "crimea", "siberia",
    "dagestan", "bashkortostan", "tatarstan", "altai krai", "krasnoyarsk krai",
    # l'Inde, la Chine, le Japon
    "punjab", "bengal", "west bengal", "kerala", "maharashtra", "tamil nadu", "gujarat", "karnataka", "andhra pradesh",
    "uttar pradesh", "madhya pradesh", "rajasthan", "bihar", "odisha", "orissa", "assam", "haryana", "sindh", "kashmir",
    "guangdong", "sichuan", "shandong", "jiangsu", "zhejiang", "hunan", "hubei", "henan", "hebei", "shanxi", "shaanxi",
    "liaoning", "fujian", "yunnan", "hokkaido", "honshu", "kyushu", "okinawa",
    # l'Amérique latine
    "bahia", "são paulo", "sao paulo", "rio de janeiro", "minas gerais", "buenos aires province", "jalisco", "oaxaca",
})

LIEUX_CONNUS: frozenset[str] = PAYS | REGIONS
LONGUEUR_MAX_LIEU = 4   # « bosnia and herzegovina », « newfoundland and labrador » : les lieux connus les plus longs, en mots

# Une division nommée par son type : « butler county », « altai krai », « hama governorate » — le mot qui précède le type et le type
# forment un maillon, même si on ne connaît pas ce comté-là.
TYPES_DE_DIVISION: frozenset[str] = frozenset({
    "county", "district", "province", "region", "oblast", "krai", "governorate", "prefecture", "municipality", "parish", "department",
    "voivodeship", "canton", "territory", "state", "raion", "okrug", "selsoviet", "township", "borough", "shire", "division",
})

# Un adjectif d'orientation fusionné dans la chaîne (« northwestern syria ») n'est pas un lieu.
ORIENTATIONS: frozenset[str] = frozenset({
    "north", "south", "east", "west", "northern", "southern", "eastern", "western", "northwestern", "northeastern", "southwestern",
    "southeastern", "central", "upper", "lower", "greater", "downtown", "rural", "urban", "suburban", "metropolitan",
})

# Les têtes de groupe qui désignent une chose (une œuvre, un groupe, une organisation, un lieu) : le lien est `pays` ; toute autre
# tête (director, actor, producer, racer, noblewoman…) désigne une personne : le lien est `nationalite`.
CHOSES: frozenset[str] = OEUVRES | frozenset({
    "band", "group", "duo", "trio", "quartet", "orchestra", "choir", "ensemble", "magazine", "newspaper", "journal", "periodical",
    "company", "studio", "organization", "organisation", "party", "team", "club", "association", "society", "foundation", "agency",
    "corporation", "firm", "label", "brand", "manufacturer", "publisher", "network", "channel", "station", "broadcaster",
    "television", "radio", "program", "programme", "sitcom", "telenovela", "cartoon", "comic", "manga", "miniseries", "serial",
    "trilogy", "franchise", "soundtrack", "ep", "record", "short", "feature", "production", "adaptation", "remake", "sequel",
    "prequel", "spin-off", "video", "videogame", "website", "software", "ship", "aircraft", "airline", "car", "automobile",
    "locomotive", "tank", "rifle", "submarine", "destroyer", "frigate", "cruiser", "class",
    "village", "town", "city", "river", "lake", "mountain", "island", "municipality", "locality", "district", "commune",
    "settlement", "hamlet", "neighborhood", "neighbourhood", "suburb", "county", "province", "region", "territory", "state",
    "prefecture", "department", "canton", "parish", "township", "borough", "ward", "quarter", "constituency", "selo",
    "tributary", "stream", "creek", "brook", "canal", "reservoir", "waterfall", "hill", "volcano", "plateau", "desert", "cave",
    "lagoon", "pond", "sea", "gulf", "fjord", "inlet", "cove", "beach", "atoll", "islet", "massif", "ridge", "pass", "summit",
    "peak", "range", "valley", "glacier", "bay", "strait", "archipelago", "peninsula", "cape", "reef", "forest", "park",
    "airport", "airfield", "school", "university", "college", "institute", "academy", "hospital", "museum", "library", "church",
    "cathedral", "monastery", "abbey", "temple", "mosque", "synagogue", "shrine", "castle", "palace", "fort", "fortress",
    "building", "tower", "bridge", "dam", "brewery", "restaurant", "hotel", "theatre", "theater", "cinema", "stadium", "arena",
    "monument", "memorial", "cemetery", "lighthouse", "mine", "plant", "factory", "mill", "farm", "estate", "vineyard", "winery",
    "resort", "zoo", "garden", "reserve", "sanctuary", "highway", "road", "street", "railway", "line", "route", "port", "harbour",
    "harbor", "terminal", "junction",
    "festival", "award", "competition", "championship", "tournament", "league", "cup", "race", "war", "battle", "siege",
    "empire", "kingdom", "dynasty", "republic", "nation", "country", "colony", "regiment", "army", "navy", "fleet", "squadron",
    "language", "dialect", "dish", "cuisine", "cheese", "wine", "beer", "breed",
})

# Les noms communs par lesquels on descend vers le lieu qu'ils situent : « died at his HOME in Branson », « in the HEART of Seoul »,
# « born in the CITY of Santo Amaro », « in the Vendée DÉPARTEMENT, western France ».
LIEUX_COMMUNS: frozenset[str] = frozenset({
    "home", "house", "hospital", "clinic", "city", "town", "village", "suburb", "neighborhood", "neighbourhood", "district", "heart",
    "community", "county", "banks", "shores", "slopes", "summit", "family", "household",
    "center", "centre", "outskirts", "part", "province", "state", "region", "county", "island", "department", "département",
    "municipality", "commune", "area", "capital", "port", "castle", "palace", "residence", "estate", "apartment", "farm", "ranch",
    "parish", "hamlet", "township", "locality", "borough", "quarter", "settlement", "valley", "coast", "shore", "bank", "foot",
    "vicinity", "territory", "kingdom", "republic", "empire", "duchy", "monastery", "abbey", "camp", "prison", "fortress",
})

PREPOSITIONS_DE_LIEU = frozenset({"in", "at", "near"})   # pas « on » : « died on New Year's Day » n'est pas un lieu
PREPOSITIONS_DE_DESCENTE = frozenset({"in", "at", "of", "near"})
RELATIONS_DU_GROUPE = frozenset({"amod", "npadvmod", "nmod", "compound", "advmod", "punct", "dep", "nummod", "poss"})
VERBES_LOCALISATION = frozenset({"locate", "situate", "lie"})
MOTS_VIDES_DU_TITRE = frozenset({"the", "of", "and", "de", "von", "van", "da", "di", "la", "le", "du", "des", "del", "der", "den", "jr."})
PRONOMS = frozenset({"he", "she", "it", "his", "her", "its", "they", "their", "him", "them"})


def _sans_tiret(base: str) -> str:
    """« austrian- » → « austrian » : l'analyse laisse le tiret collé quand l'espace le suit (« Austrian- born »)."""
    return base.rstrip("-").strip()


def nationalites_du_texte(base: str) -> list[str]:
    """Les adjectifs de nationalité écrits dans une base fusionnée, dans l'ordre : « austrian american film director » → [austrian,
    american] ; « english language french belgian film » → [french, belgian] (un adjectif suivi de « language » n'est pas un pays).
    Ce qu'elle fait : parcourt les mots (tiret final retiré), essaie d'abord le bigramme (« south korean », « hong kong ») puis le mot ; un
    gentilé qui qualifie le mot suivant n'est pas une nationalité (`GENTILES_QUI_QUALIFIENT` : « american football player » → []).
    """
    mots = [_sans_tiret(m) for m in base.split(" ")]
    trouves: list[str] = []
    i = 0
    while i < len(mots):
        bigramme = " ".join(mots[i:i + 2])
        if len(mots) - i >= 2 and bigramme in PAYS_DE_L_ADJECTIF:
            trouves.append(bigramme)
            i += 2
            continue
        if mots[i] in PAYS_DE_L_ADJECTIF and not (i + 1 < len(mots) and mots[i + 1] == "language") \
                and not (correction_active("gentile_qualifiant") and " ".join(mots[i:i + 2]) in GENTILES_QUI_QUALIFIENT):
            trouves.append(mots[i])
        i += 1
    return trouves


def decouper_chaine(base: str) -> list[str]:
    """Une chaîne de lieux fusionnée → ses maillons, en retirant par la fin les pays, les régions connues et les divisions nommées
    par leur type.

    Exemple : « del norte colorado » → [del norte, colorado] ; « new hyde park new york » → [new hyde park, new york] ; « shipunovsky
    district altai krai russia » → [shipunovsky district, altai krai, russia] ; « jerusalem » → [jerusalem] ; « northwestern syria » →
    [syria] (une orientation seule n'est pas un maillon).
    Ce qu'elle fait : tant qu'il reste des mots, cherche le plus long suffixe (jusqu'à `LONGUEUR_MAX_LIEU` mots) qui est un lieu connu,
    sinon un suffixe « <nom> <type de division> » ; s'il n'y a ni l'un ni l'autre, tout ce qui reste est un seul maillon. Les maillons
    qui sont une orientation ou une date sont écartés.
    """
    mots = [_sans_tiret(m) for m in base.split(" ") if _sans_tiret(m)]   # « oklahoma- » : le tiret du texte collé au dernier mot
    maillons: list[str] = []
    while mots:
        for n in range(min(LONGUEUR_MAX_LIEU, len(mots)), 0, -1):
            suffixe = " ".join(mots[-n:])
            if suffixe in LIEUX_CONNUS:
                maillons.insert(0, suffixe)
                mots = mots[:-n]
                break
        else:
            if len(mots) >= 3 and mots[-1] in TYPES_DE_DIVISION and mots[-2] not in TYPES_DE_DIVISION:
                maillons.insert(0, " ".join(mots[-2:]))
                mots = mots[:-2]
                continue
            if len(mots) >= 2 and "-" in mots[-1]:
                # « fougères ille-et-vilaine », « bexhill-on-sea east sussex » : un nom à tirets est un lieu à lui seul
                maillons.insert(0, mots[-1])
                mots = mots[:-1]
                continue
            maillons.insert(0, " ".join(mots))
            break
    # « new york city » vaut aussi « new york » (la preuve de 2Wiki écrit « New York » 67 fois)
    for m in list(maillons):
        if m.endswith(" city") and m[:-5] in LIEUX_CONNUS and m[:-5] not in maillons:
            maillons.append(m[:-5])
    return [m for m in maillons if m and m not in ORIENTATIONS and not est_date(m) and not any(c.isdigit() for c in m)]


# « died at his home », « died in a road accident », « died at the age of 80 », « killed in World War I », « born on a farm » : pas des lieux
NON_LIEUX = frozenset({"home", "accident", "age", "battle", "war", "crash", "farm", "exile", "custody", "sleep", "bed", "office", "way",
                       "fire", "duel", "action", "combat", "poverty", "obscurity", "childbirth", "infancy", "captivity"})
# « born into a musical family », « of the Habsburg line », « died at the time », « in the evening » : relevés parmi les « écrit faux » du
# banc (lieu de naissance ou de mort), 26 octobre 2026 ; témoin : CORTEX_SANS_CORRECTION=lieux_communs
NON_LIEUX_AJOUTES = frozenset({"family", "line", "branch", "time", "term", "evening", "morning", "night", "outskirt", "residence",
                               "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"})
_NON_LIEUX_TOUS = NON_LIEUX | NON_LIEUX_AJOUTES if correction_active("lieux_communs") else NON_LIEUX


TETES_D_ETABLISSEMENT = frozenset({"university", "college", "academy", "institute", "school", "conservatory", "seminary", "museum", "library",
                                   "society", "order", "bank", "foundation", "orchestra", "theatre", "theater", "hall"})


def _est_lieu(m: Mot) -> bool:
    """Un mot qui peut être un lieu : un nom propre, ou un nom commun fusionné qui finit par un lieu connu (« northwestern syria ») — mais
    jamais un mot de `NON_LIEUX` (« home », « world war i », « road accident »), quelle que soit sa catégorie."""
    if est_date(m.base):
        return False
    mots_base = m.base.split(" ")
    if mots_base[-1] in _NON_LIEUX_TOUS or any(w in ("war", "battle", "accident") for w in mots_base):
        return False
    if correction_active("noms_au_de") and (mots_base[0] in TETES_D_ETABLISSEMENT and "of" in mots_base
                                            or mots_base[-1] in ("school", "university", "college", "academy", "institute")):
        return False   # « a graduate from the University of Wisconsin », « Alto International School » : un établissement, pas un lieu
    if m.categorie == "PROPN":
        return True
    return m.categorie == "NOUN" and any(" ".join(m.base.split(" ")[-n:]) in LIEUX_CONNUS for n in (1, 2, 3))


def _dependants(mots: list[Mot], position: int, relations: frozenset[str] | None = None) -> list[int]:
    """Les positions des mots gouvernés par `position`, dans l'ordre, restreintes à `relations` si données : par l'index de la phrase
    (`ingestion.index_mots`, calculé une fois par liste ; le parcours de tout le document à chaque appel coûtait 160 s sur 910 s pour 600
    articles de Wikipédia)."""
    return dependants(mots, position, relations)


def _orphelin(mots: list[Mot], k: int) -> bool:
    """Un mot dont la chaîne des gouverneurs ne mène à aucune racine : la fusion des groupes a cassé l'arbre (« american singer songwriter »
    gouverné par lui-même). C'est l'attribut perdu d'une copule, ou l'objet perdu d'une préposition (« in the Andes of Peru »)."""
    g, vus = k, set()
    while 0 <= g < len(mots):
        if g in vus:
            return True
        vus.add(g)
        g = mots[g].gouverneur
    return False


def _objets(mots: list[Mot], p: int) -> list[int]:
    """Les objets d'une préposition : ses `pobj` ; sinon le mot qui la suit (après un déterminant) s'il est orphelin."""
    objets = _dependants(mots, p, frozenset({"pobj"}))
    if not objets:
        k = p + 1
        if k < len(mots) and mots[k].categorie == "DET":
            k += 1
        if k < len(mots) and mots[k].est_notion() and _orphelin(mots, k):
            objets = [k]
    return objets


def _lieux_par_preposition(mots: list[Mot], position: int, prepositions: frozenset[str], profondeur: int = 0,
                           parents: dict[int, int] | None = None) -> list[int]:
    """Les lieux introduits par une des prépositions données et rattachés à `position`.

    Exemple : « died in 1038 at Jerusalem » → [jerusalem] (la date est écartée) ; « died, aged 63, in Stockholm » → [stockholm] (la
    préposition pend à `age`, `advcl` de `die`) ; « died at his home in Branson, Missouri » → [branson missouri] (descente par « home ») ;
    « a tributary of the river Bârzava in Romania » → [bârzava, romania] (le lieu trouvé porte lui-même un « in »).
    Ce qu'elle fait : pour chaque préposition demandée, ses objets (`_objets`) ; un objet lieu est pris, avec ses coordonnés et ses
    appositions ; un objet nom commun de `LIEUX_COMMUNS` fait descendre d'un cran (deux au plus) par ses propres prépositions et appositions.
    Avec `parents` (un dictionnaire), chaque lieu trouvé PAR un autre lieu (son coordonné ou son apposition dans la chaîne, le lieu de son
    « in » / « of », le lieu dont il est « the poorest part ») y reçoit ce lieu comme parent : `_ecrire_les_lieux` en fait un englobant.
    """
    sortie: list[int] = []
    tetes = [position] + [k for k in _dependants(mots, position, frozenset({"advcl", "prt"})) if mots[k].base == "age"]
    for tete in tetes:
        for p in _dependants(mots, tete, frozenset({"prep"})):
            if mots[p].base not in prepositions:
                continue
            for o in _objets(mots, p):
                if _est_lieu(mots[o]):
                    sortie.append(o)
                    # « in Kuh Yakhab Rural District, Dastgerdan District, Tabas County, South Khorasan Province, Iran » : depuis que deux
                    # noms de plusieurs mots coordonnés ne fusionnent plus (`entites.fusionner_noms_propres`), la chaîne est une suite de
                    # coordinations emboîtées (chaque maillon `conj` du précédent) : on la suit jusqu'au bout
                    frontiere = [o]
                    while frontiere:
                        g = frontiere.pop()
                        for c in _dependants(mots, g, frozenset({"conj", "appos"})):
                            if _est_lieu(mots[c]) and c not in sortie:
                                sortie.append(c)
                                frontiere.append(c)
                                if parents is not None:
                                    parents.setdefault(c, g)
                    if profondeur < 2:
                        # « St. Pauli, the poorest PART of Hamburg » : une apposition nom commun qui situe le lieu
                        for c in _dependants(mots, o, frozenset({"appos"})):
                            if mots[c].categorie == "NOUN" and mots[c].base.split(" ")[-1] in LIEUX_COMMUNS:
                                dessous = _lieux_par_preposition(mots, c, PREPOSITIONS_DE_DESCENTE, profondeur + 1, parents)
                                if parents is not None:
                                    for x in dessous:
                                        parents.setdefault(x, o)
                                sortie += dessous
                        # « the river Bârzava IN Romania », « the Far Eastern Federal District OF Russia »
                        dessous = _lieux_par_preposition(mots, o, frozenset({"in", "of"}), profondeur + 1, parents)
                        if parents is not None:
                            for x in dessous:
                                parents.setdefault(x, o)
                        sortie += dessous
                elif mots[o].categorie == "NOUN" and profondeur < 2 and mots[o].base.split(" ")[-1] in LIEUX_COMMUNS:
                    sortie += _lieux_par_preposition(mots, o, PREPOSITIONS_DE_DESCENTE, profondeur + 1, parents)
                    sortie += [c for c in _dependants(mots, o, frozenset({"appos"})) if _est_lieu(mots[c])]
    return sortie


def _lieux_apres_la_date(mots: list[Mot], verbe: int) -> list[int]:
    """« born 3 July 1944, Nérac, Lot-et-Garonne, France » : le lieu suit la date sans préposition — il dépend du verbe ou de la date,
    et vient APRÈS la date (un nom propre avant elle est un nom de naissance : « born Samuel Neufeld, (December 6, 1899 … »)."""
    dates = [k for k in _dependants(mots, verbe) if est_date(mots[k].base)]
    if not dates:
        return []
    premiere = min(dates)
    sortie: list[int] = []
    for k in _dependants(mots, verbe, frozenset({"npadvmod", "appos", "dep", "conj", "nmod"})):
        if k > premiere and _est_lieu(mots[k]) and not _nom_qui_n_est_pas_un_lieu(mots, k):
            sortie.append(k)
    for d in dates:
        sortie += [k for k in _dependants(mots, d, frozenset({"appos", "conj", "dep", "nmod", "npadvmod"}))
                   if _est_lieu(mots[k]) and not _nom_qui_n_est_pas_un_lieu(mots, k)]
    return sortie


def _sujet(mots: list[Mot], verbe: int, profondeur: int = 0) -> int | None:
    """Le sujet d'un verbe, par remontée : son nsubj / nsubjpass ; sinon le nom qu'il qualifie (acl, relcl, appos) ; sinon, s'il est
    coordonné ou subordonné (conj, advcl, csubj, xcomp…), le sujet de ce dont il dépend. « He was born in X, and died in Y » : le sujet de
    `die` (conj de `bear`) est celui de `bear`. Rien au-delà de six remontées."""
    if profondeur > 6 or not (0 <= verbe < len(mots)):
        return None
    for k, m in enumerate(mots):
        if m.gouverneur == verbe and m.relation in ("nsubj", "nsubjpass") and m.est_notion():
            return k
    v = mots[verbe]
    g = v.gouverneur
    if g < 0 or g == verbe:
        return None
    if v.relation in ("acl", "relcl", "appos") and mots[g].est_notion() and mots[g].categorie != "VERB":
        # « X was an Italian film director and script writer born in San Ferdinando » : le nom qualifié est l'attribut d'une copule (ou un
        # de ses coordonnés) — le sujet est celui de la copule, pas « script writer »
        tete, vus = g, set()
        while mots[tete].relation == "conj" and mots[tete].gouverneur >= 0 and tete not in vus:
            vus.add(tete)
            tete = mots[tete].gouverneur
        if mots[tete].relation in ("attr", "acomp") and mots[tete].gouverneur >= 0:
            sujet = _sujet_de_copule(mots, mots[tete].gouverneur, profondeur + 1)
            if sujet is not None:
                return sujet
        return g
    if v.relation in ("conj", "advcl", "csubj", "xcomp", "ccomp", "parataxis", "acl", "relcl", "dep"):
        return _sujet(mots, g, profondeur + 1)
    return None


def _sujet_de_copule(mots: list[Mot], c: int, profondeur: int = 0) -> int | None:
    """Le sujet d'une copule : son nsubj ; sinon celui de sa proposition sujet (« Brosnan (born 16 May 1953) is an actor » : le sujet de
    `be` est porté par `bear`, relation csubj) ; sinon par remontée comme un verbe (« Corsini (born …) is a French director » : `be` est
    `conj` de `bear`)."""
    for k, m in enumerate(mots):
        if m.gouverneur == c and m.relation in ("nsubj", "nsubjpass") and m.est_notion():
            return k
    if profondeur > 6:
        return None
    for k, m in enumerate(mots):
        if m.gouverneur == c and m.relation == "csubj" and m.categorie == "VERB":
            sujet = _sujet(mots, k, profondeur + 1)
            if sujet is not None:
                return sujet
    return _sujet(mots, c, profondeur + 1)


def _debuts_de_phrase(mots: list[Mot]) -> dict[int, int]:
    """Pour chaque position, la position qui ouvre sa phrase : un document est un paragraphe, chaque phrase est un arbre ; la première
    position de chaque arbre ouvre la phrase."""
    racine: dict[int, int] = {}
    for i in range(len(mots)):
        g, vus = i, set()
        while 0 <= mots[g].gouverneur < len(mots) and g not in vus:
            vus.add(g)
            g = mots[g].gouverneur
        racine[i] = g
    premiers: dict[int, int] = {}
    for i, r in racine.items():
        premiers[r] = min(premiers.get(r, i), i)
    return {i: premiers[r] for i, r in racine.items()}


class _Contexte:
    """Ce que la règle sait du document : le titre sous forme de notion, le début de phrase de chaque mot.

    `porteurs(k)` rend les notions auxquelles un fait trouvé sur le mot `k` s'attribue : sa base ; et le titre de l'article si la base
    commence par le titre (« primo mori san miniato » dans « Primo Mori »), ou si elle partage un mot plein avec lui et ouvre sa phrase
    ou tient toute dans le titre (« Dear was born in Toronto » dans « William Dear » ; « …, Williams relocated » dans « Hank Williams »).
    Sans `k` (aucun sujet dans la phrase) : le titre.
    """

    def __init__(self, mots: list[Mot], titre: str | None) -> None:
        self.mots = mots
        self.titre = forme_du_titre(titre) if titre else ""
        if len(self.titre) < 3:
            self.titre = ""
        self.mots_du_titre = {m for m in self.titre.split(" ") if m not in MOTS_VIDES_DU_TITRE and len(m) > 1}
        self.debut_de = _debuts_de_phrase(mots)
        self.debuts = set(self.debut_de.values())
        # le garde-fou : un document dont aucun nom propre ÉCRIT (pas un pronom ramené au titre) ne partage un mot avec le titre ne parle
        # pas de lui — c'est le cas quand le titre et le texte ne vont pas ensemble ; le titre ne reçoit alors rien, et les pronoms
        # ramenés à lui non plus
        self.titre_ecrit = any((m.categorie == "PROPN" or (m.est_notion() and self.debut_de.get(k) == 0)) and m.forme.lower() not in PRONOMS
                               and (set(m.base.split(" ")) & self.mots_du_titre) for k, m in enumerate(mots))
        if not self.titre_ecrit:
            self.titre_absent = self.titre
            self.titre = ""
            self.mots_du_titre = set()
        else:
            self.titre_absent = ""

    def mot_commun_avec_le_titre(self, base: str) -> bool:
        """« alfred aloys eduard » et le titre « prince alfred of liechtenstein » ont « alfred » en commun."""
        return bool(set(base.split(" ")) & self.mots_du_titre)

    def porteurs(self, k: int | None) -> list[str]:
        if k is None:
            return [self.titre] if self.titre else []
        base = self.mots[k].base
        if self.titre_absent and base == self.titre_absent:
            return []    # un pronom ramené à un titre que le document n'écrit jamais
        sortie = [base]
        if self.titre and self.titre != base and self.mots[k].categorie == "PROPN":
            mots_base = set(base.split(" ")) - MOTS_VIDES_DU_TITRE
            if base.startswith(self.titre + " ") or (mots_base & self.mots_du_titre and (k in self.debuts or mots_base <= self.mots_du_titre)):
                sortie.append(self.titre)
        return sortie

    def reste_apres_le_titre(self, k: int) -> str | None:
        """« primo mori san miniato » dans l'article « Primo Mori » → « san miniato » ; sinon rien."""
        base = self.mots[k].base
        if self.titre and base.startswith(self.titre + " ") and self.mots[k].categorie == "PROPN":
            return base[len(self.titre) + 1:]
        return None


def _liens_lieu(porteurs: list[str], role: str, base_lieu: str, liens: list[tuple[str, str, str]]) -> None:
    """Pour chaque porteur : UN lien vers la graphie canonique du lieu — la chaîne entière si elle a plusieurs maillons (« plainfield new
    jersey »), le maillon sinon ; puis, depuis cette notion canonique : `alias` vers le premier maillon (« plainfield », la même ville écrite
    court) et vers la forme sans tirets, `dans` vers chaque maillon englobant (« new jersey »).

    Avant (troisième campagne) chaque maillon recevait son propre lien `lieu_naissance` : trois faits jumeaux pour un lieu, et le test
    d'éditabilité ratait (on changeait « plainfield new jersey », « plainfield » répondait encore).
    """
    maillons = decouper_chaine(base_lieu)
    if not maillons:
        return
    canon = base_lieu if len(maillons) > 1 else maillons[0]
    for porteur in porteurs:
        if canon != porteur:
            liens.append((porteur, role, canon))
    if len(maillons) > 1:
        liens.append((canon, ROLE_ALIAS, maillons[0]))
        for m in maillons[1:]:
            liens.append((canon, ROLE_DANS, m))
    # « weston-super-mare » : la mesure (`Resolveur.lemmes`) remplace les tirets par des espaces ; la forme sans tirets est un alias
    for cible in [canon] + maillons:
        if "-" in cible:
            liens.append((cible, ROLE_ALIAS, cible.replace("-", " ")))


def _canon_du_lieu(base_lieu: str) -> str | None:
    """La graphie canonique qu'écrit `_liens_lieu` : la chaîne entière si elle a plusieurs maillons, le maillon sinon ; rien sans maillon."""
    maillons = decouper_chaine(base_lieu)
    if not maillons:
        return None
    return base_lieu if len(maillons) > 1 else maillons[0]


def _ecrire_les_lieux(porteurs: list[str], role: str, mots: list[Mot], lieux: list[int], parents: dict[int, int],
                      liens: list[tuple[str, str, str]]) -> None:
    """Les lieux d'un même verbe : un lien de rôle vers chaque lieu premier, un lien `dans` du lieu parent vers chaque lieu qu'il englobe.

    À quoi ça sert : « Gu was born in Xi'an, Shaanxi in the People's Republic of China » donnait deux lieux de naissance, `xi'an shaanxi` et
    `republic china` ; « Jim Wynorski (born August 14, 1950 in Glen Cove, Long Island, New York) » en donnait trois. La preuve de 2Wiki nomme
    l'un ou l'autre (Xi'an ; New York) : la valeur lue était un tirage, et le banc comptait les autres comme fausses. Avec l'englobant en
    `dans`, la personne a UN lieu de naissance, et le banc comme le marcheur remontent à l'englobant par `dans` (sans coût : `Chemins.gratuits`).
    Exemple : lieux [xi'an shaanxi, republic china], parents {republic china: xi'an shaanxi} → `(gu changwei, lieu_naissance, xi'an shaanxi)`,
    `(xi'an shaanxi, dans, republic china)`. Témoin : `CORTEX_SANS_CORRECTION=lieu_englobant` (chaque lieu reçoit le rôle, comme avant).
    """
    if not correction_active("lieu_englobant"):
        parents = {}
    vus: set[int] = set()
    for o in lieux:
        if o in vus or mots[o].base in porteurs:
            continue
        vus.add(o)
        p = parents.get(o)
        if p is not None and p in lieux and p != o:
            canon_p, canon_o = _canon_du_lieu(mots[p].base), _canon_du_lieu(mots[o].base)
            _liens_lieu([], role, mots[o].base, liens)          # la structure du lieu englobé (ses maillons), sans porteur
            if canon_p and canon_o and canon_p != canon_o:
                liens.append((canon_p, ROLE_DANS, canon_o))
            continue
        _liens_lieu(porteurs, role, mots[o].base, liens)


def _liens_pays(porteurs: list[str], role: str, adjectif: str, liens: list[tuple[str, str, str]]) -> None:
    """Pour chaque porteur : UN lien vers le nom du pays (« canada ») ; l'adjectif (« canadian ») et les autres noms du pays (« america »,
    « u.s. ») sont des `alias` du pays. Avant, chacun recevait son propre lien `nationalite` (jusqu'à quatre faits jumeaux pour un pays)."""
    pays = PAYS_DE_L_ADJECTIF[adjectif]
    for porteur in porteurs:
        if pays != porteur:
            liens.append((porteur, role, pays))
    for autre in ([adjectif] if adjectif != pays else []) + list(AUTRES_NOMS_DU_PAYS.get(pays, ())):
        liens.append((pays, ROLE_ALIAS, autre))


def _naissance_et_mort_par_le_verbe(mots: list[Mot], ctx: _Contexte, liens: list) -> None:
    """Forme 1 : « born in L », « died in / at L », « born <date>, L »."""
    for v, m in enumerate(mots):
        if m.categorie != "VERB" or m.base not in VERBES_NAISSANCE | VERBES_MORT:
            continue
        parents: dict[int, int] = {}
        lieux = _lieux_par_preposition(mots, v, PREPOSITIONS_DE_LIEU, parents=parents) + _lieux_apres_la_date(mots, v)
        if not lieux:
            continue
        porteurs = ctx.porteurs(_sujet(mots, v))
        role = ROLE_LIEU_NAISSANCE if m.base in VERBES_NAISSANCE else ROLE_LIEU_MORT
        _ecrire_les_lieux(porteurs, role, mots, lieux, parents, liens)


# Les verbes d'une mort donnée : au passif, leur sujet est mort à l'endroit de la phrase (« he was executed by firing squad in Pest »). Pas
# « shoot » ni « wound » (« was shot in Dallas » ne dit pas qu'il en est mort), ni « burn » (« his works were burned in Berlin »).
VERBES_MORT_DONNEE = frozenset({"execute", "kill", "slay", "assassinate", "murder", "behead", "decapitate", "hang", "guillotine",
                                "lynch", "martyr", "strangle", "massacre", "stone"})
# Les événements dans lesquels on meurt : « died in a plane crash near Monterrey » — le lieu est celui de l'événement.
EVENEMENTS_DE_MORT = frozenset({"crash", "accident", "fire", "explosion", "collision", "shipwreck", "bombing", "attack", "earthquake",
                                "massacre", "raid", "ambush", "skirmish", "shooting", "avalanche", "flood", "storm", "sinking"})
# « Gerhard died 18 May 1360 in a tournament in Düsseldorf » (PLAN §8.15, témoin `mort_la_meme`)
EVENEMENTS_DE_MORT_AJOUTES = frozenset({"tournament", "duel", "siege", "joust"})
PREPOSITIONS_DE_L_EVENEMENT = frozenset({"in", "at", "near", "outside", "off", "over"})
# « died from a heart attack in San Diego » : le lieu pend à la maladie
MALADIES_DE_MORT = frozenset({"attack", "illness", "cancer", "stroke", "pneumonia", "disease", "failure", "complication", "injury", "wound",
                              "fever", "infection", "overdose", "tuberculosis", "hemorrhage", "haemorrhage", "aneurysm"})


def _au_passif(mots: list[Mot], v: int, profondeur: int = 0) -> bool:
    """Le verbe est-il au passif ? Un `auxpass` ou un `nsubjpass` le dit ; un verbe coordonné sans sujet (« was shot and killed ») hérite du
    passif de celui dont il dépend."""
    if any(m.gouverneur == v and m.relation in ("auxpass", "nsubjpass") for m in mots):
        return True
    g = mots[v].gouverneur
    return profondeur < 4 and mots[v].relation == "conj" and 0 <= g < len(mots) and g != v and mots[g].categorie == "VERB" \
        and not any(m.gouverneur == v and m.relation in ("nsubj", "nsubjpass") for m in mots) and _au_passif(mots, g, profondeur + 1)


def _lieux_de_la_mort_donnee(mots: list[Mot], v: int) -> list[int]:
    """Les lieux d'un verbe de mort donnée : ses prépositions de lieu (`_lieux_par_preposition`) et celles de son complément d'agent
    (« executed by firing squad IN Pest », « executed by firing squad AT Akershus Fortress » : spaCy pend le lieu au peloton)."""
    lieux = _lieux_par_preposition(mots, v, PREPOSITIONS_DE_LIEU)
    for a in _dependants(mots, v, frozenset({"agent"})):
        for o in _objets(mots, a):
            if not _est_lieu(mots[o]):
                lieux += _lieux_par_preposition(mots, o, PREPOSITIONS_DE_LIEU, profondeur=2)
    return lieux


def _lieux_de_l_evenement(mots: list[Mot], v: int) -> list[int]:
    """« died in a plane crash near Monterrey » → [monterrey] : `die` → « in » → un événement de `EVENEMENTS_DE_MORT` → sa préposition de
    lieu (`PREPOSITIONS_DE_L_EVENEMENT`) → un lieu ; de même `die` → « from / of / after » → une maladie de `MALADIES_DE_MORT` (« died from a
    heart attack in San Diego »). Un seul cran : « died in a fire aboard Air Canada Flight 797 » ne donne pas le vol."""
    sortie: list[int] = []
    for p in _dependants(mots, v, frozenset({"prep"})):
        if mots[p].base not in ("in", "during", "from", "of", "after"):
            continue
        for e in _objets(mots, p):
            evenements = EVENEMENTS_DE_MORT | (EVENEMENTS_DE_MORT_AJOUTES if correction_active("mort_la_meme") else frozenset())
            if mots[e].categorie == "NOUN" and mots[e].base.split(" ")[-1] in (evenements if mots[p].base in ("in", "during")
                                                                               else MALADIES_DE_MORT):
                sortie += _lieux_par_preposition(mots, e, PREPOSITIONS_DE_L_EVENEMENT, profondeur=2)
    return sortie


VERBES_DE_DEPLACEMENT = frozenset({"move", "settle", "return", "retire", "go", "live", "flee", "travel", "emigrate", "relocate", "arrive",
                                   "come", "withdraw", "escape", "exile", "remain", "stay", "reside", "spend"})


def _lieu_du_where(mots: list[Mot], v: int) -> list[int]:
    """« … moved to Florence, where he died in 1580 » : `die` est la relative (`relcl`) d'un lieu et porte « where » → [florence] ;
    « at Dillenburg castle, …, where she died » : le nom commun de lieu (`LIEUX_COMMUNS`) donne son nom propre composé (« dillenburg »).
    « at his Encino home » : de même, le nom propre composé d'un lieu commun complément de `die`."""
    sortie: list[int] = []
    g = mots[v].gouverneur
    if mots[v].relation == "relcl" and 0 <= g < len(mots) and any(m.gouverneur == v and m.base == "where" for m in mots):
        h = mots[g].gouverneur
        verbes = VERBES_DE_DEPLACEMENT | ({"bear"} if correction_active("mort_la_meme") else set())   # « born in Mitau, where he also died »
        deplacement = mots[g].relation == "pobj" and 0 <= h < len(mots) and mots[h].base in ("to", "in", "at", "near") \
            and 0 <= mots[h].gouverneur < len(mots) and mots[mots[h].gouverneur].base in verbes
        # « belonging to her son John, where she died » : l'antécédent est une personne — seul un lieu connu, une chaîne de lieux, ou le
        # complément d'un verbe de déplacement (« moved to Florence, where he died ») est pris
        if _est_lieu(mots[g]) and (deplacement or mots[g].base in LIEUX_CONNUS or len(decouper_chaine(mots[g].base)) > 1):
            sortie.append(g)
        elif mots[g].categorie == "NOUN" and mots[g].base.split(" ")[-1] in LIEUX_COMMUNS:
            sortie += [c for c in _dependants(mots, g, frozenset({"compound"})) if _est_lieu(mots[c])]
    for p in _dependants(mots, v, frozenset({"prep"})):
        if mots[p].base in ("at", "in"):
            for o in _objets(mots, p):
                if mots[o].categorie == "NOUN" and mots[o].base.split(" ")[-1] in ("home", "house", "residence", "apartment", "estate"):
                    sortie += [c for c in _dependants(mots, o, frozenset({"compound"})) if _est_lieu(mots[c]) and c < o]
    return sortie


VERBES_D_UN_LIEU_DE_VIE = frozenset({"bear", "live", "reside", "settle", "move", "base", "work", "return", "retire", "relocate", "stay",
                                     "remain", "spend"})
NOMS_D_HABITANT = frozenset({"resident", "native", "inhabitant"})
MEMES_LIEUX = frozenset({"same city", "same town", "same place", "same village", "city", "town"})


def _lieu_du_meme_endroit(mots: list[Mot], v: int) -> list[int]:
    """« He was born in Houston, Texas, and died there », « born in Calcutta and died in the same city », « A resident of Paramus, New
    Jersey, Olsen … died there » : le lieu de mort est le dernier lieu de vie nommé avant `die` dans la même phrase (PLAN §8.15).

    Exemple : [he, be, bear, in, houston texas, and, die, there] → [houston texas] ; « died there » sans lieu de vie avant (« He went to Paris
    to study. He died there ») → [] : on ne passe pas d'une phrase à l'autre.
    Ce qu'elle fait : `die` doit porter « there » (advmod) ou « in the same city / town / place » ; le lieu est le dernier nom de lieu
    (`_est_lieu`), avant `die` dans sa phrase, complément de « in / at » d'un verbe de `VERBES_D_UN_LIEU_DE_VIE` ou de « of » d'un nom
    d'habitant (« resident of X »). Témoin : `CORTEX_SANS_CORRECTION=mort_la_meme`."""
    if not correction_active("mort_la_meme"):
        return []
    la = any(mots[c].base == "there" for c in _dependants(mots, v, frozenset({"advmod"})))
    if not la:
        for p in _dependants(mots, v, frozenset({"prep"})):
            if mots[p].base == "in" and any(mots[o].base in MEMES_LIEUX and any(mots[d].base == "same" for d in _dependants(mots, o)) or
                                            mots[o].base.startswith("same ") for o in _objets(mots, p)):
                la = True
    if not la:
        return []
    debut = _debuts_de_phrase(mots).get(v, 0)
    for j in range(v - 1, debut - 1, -1):
        if not _est_lieu(mots[j]) or mots[j].relation != "pobj":
            continue
        p = mots[j].gouverneur
        if not (0 <= p < len(mots)) or mots[p].base not in ("in", "at", "of"):
            continue
        h = mots[p].gouverneur
        if not (0 <= h < len(mots)):
            continue
        if (mots[p].base in ("in", "at") and mots[h].categorie == "VERB" and mots[h].base in VERBES_D_UN_LIEU_DE_VIE) or \
                (mots[p].base == "of" and mots[h].base.split(" ")[-1] in NOMS_D_HABITANT):
            return [j]
    return []


def _mort_donnee_ou_accidentelle(mots: list[Mot], ctx: _Contexte, liens: list) -> None:
    """Forme 1 bis : le lieu d'une mort que le verbe `die` ne porte pas.

    À quoi ça sert : le lieu de mort est la relation la moins écrite du banc (473 « non écrit » sur 1 015, 26 octobre 2026) ; parmi les
    phrases qui le disent vraiment, une sur quatre emploie un autre verbe que « die » (« was executed by firing squad in Pest », « was put to
    death at Pharnacia ») ou met le lieu sous l'événement (« died in a plane crash near Monterrey »).
    Exemple : « He was executed by firing squad at Akershus Fortress, Oslo, on 24 October 1945. » (titre « Vidkun Quisling ») →
    (vidkun quisling, lieu_mort, akershus fortress oslo) ; « Rivera, along with six others, died in a plane crash near Monterrey » →
    (jenni rivera, lieu_mort, monterrey).
    Ce qu'elle fait : (1) pour un verbe de `VERBES_MORT_DONNEE` AU PASSIF (`_au_passif` : « he killed a man in Paris » ne dit rien de sa
    mort à lui) et pour « put to death » au passif, les lieux de `_lieux_de_la_mort_donnee` ; (2) pour `die`, les lieux de l'événement
    (`_lieux_de_l_evenement`) et du « where » (`_lieu_du_where`) ; (3) « was found dead at … » comme `die`. Le sujet est celui du verbe
    (`_sujet`) et doit être un nom propre (un pronom ramené au titre l'est) ; un film ne reçoit pas la mort d'un personnage ; les liens
    `lieu_mort` comme la forme 1 (`_liens_lieu`). Témoin : `CORTEX_SANS_CORRECTION=mort_donnee`.
    """
    if not correction_active("mort_donnee"):
        return
    from ingestion.regles.parente import _titre_est_une_oeuvre   # ici : parente importe les règles de lieux par le même paquet
    oeuvre = _titre_est_une_oeuvre(mots, ctx.titre or None)
    for v, m in enumerate(mots):
        if m.categorie != "VERB":
            continue
        mise_a_mort = m.base == "put" and any(mots[o].base == "death" for p in _dependants(mots, v, frozenset({"prep"}))
                                              if mots[p].base == "to" for o in _objets(mots, p))
        if m.base in VERBES_MORT_DONNEE or mise_a_mort:
            if not _au_passif(mots, v):
                continue
            lieux = _lieux_de_la_mort_donnee(mots, v)
        elif m.base in VERBES_MORT:
            lieux = _lieux_de_l_evenement(mots, v) + _lieu_du_where(mots, v) + _lieu_du_meme_endroit(mots, v)
        elif m.base == "find" and _au_passif(mots, v) and any(x.gouverneur == v and x.base == "dead" for x in mots):
            lieux = _lieux_par_preposition(mots, v, PREPOSITIONS_DE_LIEU) + _lieu_du_where(mots, v)   # « was found dead at his home in X »
        else:
            continue
        if not lieux:
            continue
        s = _sujet(mots, v)
        if s is not None and mots[s].categorie != "PROPN":
            continue
        porteurs = [p for p in ctx.porteurs(s) if not (oeuvre and p == ctx.titre)]   # un film : la mort d'un personnage
        for o in lieux:
            if mots[o].base not in porteurs:
                _liens_lieu(porteurs, ROLE_LIEU_MORT, mots[o].base, liens)


def _nom_qui_n_est_pas_un_lieu(mots: list[Mot], j: int) -> bool:
    """Un nom propre voisin d'une date qui n'est pas un lieu : un titre ou un nom de langue (« (589 – July 2, 626, formally Crown Prince Yin
    …, nickname Pishamen (Sanskrit: …)) »), ou un nom précédé de « name » (« (died 255–259), courtesy name Zhongquan »). Témoin :
    CORTEX_SANS_CORRECTION=mort_donnee."""
    if not correction_active("mort_donnee"):
        return False
    if any(w in MOTS_QUI_NE_SONT_PAS_DES_LIEUX for w in mots[j].base.split(" ")):
        return True
    return any(mots[c].base.split(" ")[-1] in ("name", "nickname") for c in [j - 1] + _dependants(mots, j) if 0 <= c < len(mots))


MOTS_QUI_NE_SONT_PAS_DES_LIEUX = frozenset({"prince", "princess", "king", "queen", "emperor", "empress", "duke", "duchess", "crown",
                                            "sanskrit", "latin", "greek", "chinese", "arabic", "persian", "hebrew", "nickname"})


def _voisin_lieu(mots: list[Mot], k: int, pas: int) -> int | None:
    """Le lieu immédiatement voisin d'une date (en sautant une préposition « in »), ou rien : « (1925, Rome, Italy – … » → rome italy."""
    j = k + pas
    if 0 <= j < len(mots) and mots[j].categorie == "ADP" and mots[j].base in PREPOSITIONS_DE_LIEU and pas > 0:
        j += pas
    if 0 <= j < len(mots) and _est_lieu(mots[j]) and not nationalites_du_texte(mots[j].base) \
            and mots[j].relation in ("appos", "npadvmod", "pobj", "nmod", "conj", "dep", "nsubj", "compound", "ROOT", "parataxis"):
        # « (589 – July 2, 626, formally Crown Prince Yin …, nickname Pishamen (Sanskrit: …)) » : un titre ou un nom de langue n'est pas un
        # lieu (témoin : CORTEX_SANS_CORRECTION=mort_donnee)
        if _nom_qui_n_est_pas_un_lieu(mots, j):
            return None
        return j
    return None


def _naissance_et_mort_par_la_parenthese(mots: list[Mot], ctx: _Contexte, liens: list) -> None:
    """Forme 2 : « Nom (Lieu1, date1 – Lieu2, date2) », « Nom (date1 in Lieu1 – date2 in Lieu2) », « Nom (Lieu, date) », en tête de phrase.

    Le lieu ENTRE les deux dates est ambigu : « (Indore, 11 November 1859 – Maheshwar, 13 October 1908) » le donne à la mort, « (30 September
    1893, Osterode am Harz – 7 November 1965) » à la naissance. Règle : si un lieu de naissance précède déjà la première date (devant elle,
    ou collé au nom par la fusion), le lieu entre les dates est celui de la mort ; sinon celui de la naissance.
    """
    positions = [i for i, m in enumerate(mots) if est_date(m.base)]
    vues: set[int] = set()
    for i, a in enumerate(positions):
        if a in vues:
            continue
        b = positions[i + 1] if i + 1 < len(positions) else None
        # le porteur : le nom propre dont la première date dépend (en sautant les prépositions), sinon le titre
        g, vus = mots[a].gouverneur, set()
        while 0 <= g < len(mots) and g not in vus and not mots[g].est_notion():
            vus.add(g)
            g = mots[g].gouverneur
        porteur = g if 0 <= g < len(mots) and mots[g].categorie == "PROPN" else None
        if porteur is not None and mots[a].relation not in ("appos", "npadvmod", "nummod", "dep", "parataxis", "conj", "pobj"):
            continue
        paire = b is not None and b - a <= 4
        # la parenthèse biographique suit le nom qui ouvre la phrase ; sans nom, elle ouvre la phrase elle-même
        if porteur is not None:
            if porteur not in ctx.debuts and not ctx.mot_commun_avec_le_titre(mots[porteur].base):
                continue
        elif not paire or (a not in ctx.debuts and a - 1 not in ctx.debuts):
            continue
        naissances: list[str] = []
        # « (Dresden, 13 August 1614 – 4 June 1680, Halle), was a Duke… » : la date dépend d'un nom propre court qui ouvre la phrase et n'a
        # aucun mot commun avec le titre — c'est le lieu de naissance, et le porteur est le titre de l'article
        if porteur is not None and ctx.titre and porteur in ctx.debuts and mots[porteur].base.count(" ") <= 1 \
                and not ctx.mot_commun_avec_le_titre(mots[porteur].base):
            naissances.append(mots[porteur].base)
            porteur = None
        porteurs = ctx.porteurs(porteur)
        if not porteurs:
            continue
        # le lieu collé au nom par la fusion : « primo mori san miniato »
        if porteur is not None and a - porteur <= 2:
            reste = ctx.reste_apres_le_titre(porteur)
            if reste and decouper_chaine(reste):
                naissances.append(reste)
        # le lieu devant la première date : pas si la date est suivie de « in Lieu » (« (Alfred Aloys Eduard; 11 June 1842 in Prague – … »
        # : ce qui précède est un nom), ni s'il partage un mot avec le titre
        avant_a = _voisin_lieu(mots, a, -1) if (porteur is None or a - porteur > 1) and not naissances else None
        paren = parenthese_du_sujet(mots)
        nom_de_naissance = paren[5] if paren is not None else None      # « Willi Forst (born Wilhelm Anton Frohs; …) » : un alias, pas un lieu
        if avant_a is not None and avant_a != porteur and avant_a != nom_de_naissance and not ctx.mot_commun_avec_le_titre(mots[avant_a].base) \
                and not (a + 1 < len(mots) and mots[a + 1].categorie == "ADP") \
                and not (avant_a > 0 and mots[avant_a - 1].base == "bear") \
                and not (correction_active("lieu_avant_date") and any(mots[j].categorie == "VERB" and mots[j].base in VERBES_QUI_NOMMENT
                                                                    for j in range(max(0, avant_a - 4), avant_a))):
            # (« Binnya U (also known as Hsinbyushin; 1323–1384) » : le nom après « known as » n'est pas un lieu de naissance)
            naissances.append(mots[avant_a].base)
        entre = _voisin_lieu(mots, a, +1) if (b is None or b - a > 1) else None
        morts: list[str] = []
        if entre is not None and entre != porteur:
            (morts if paire and naissances else naissances).append(mots[entre].base)
        if paire:
            vues.add(b)
            avant_b = _voisin_lieu(mots, b, -1)
            if avant_b is not None and avant_b != porteur and avant_b != entre:
                morts.append(mots[avant_b].base)
            apres_b = _voisin_lieu(mots, b, +1)
            if apres_b is not None and apres_b != porteur:
                morts.append(mots[apres_b].base)
        for base in naissances:
            _liens_lieu(porteurs, ROLE_LIEU_NAISSANCE, base, liens)
        for base in morts:
            _liens_lieu(porteurs, ROLE_LIEU_MORT, base, liens)


VERBES_DE_SITUATION = frozenset({"be", "locate", "situate", "lie", "base", "flow", "sit", "stand", "headquarter"})


def _pays_par_la_premiere_phrase(mots: list[Mot], ctx: _Contexte, liens: list) -> None:
    """Forme 4 : « Pleshkovo is a rural locality … Zonalny District, Altai Krai, Russia », « Gosarji railway station is located in Gosarji
    village, Sukkur district of Sindh province of the Pakistan », « The Gaulier River is a river of Grenada » → le titre `pays` le pays.

    À quoi ça sert : « country » était la relation la moins écrite du banc (325 « non écrit » sur 657, 26 octobre 2026) : la première phrase
    d'un article de lieu, de bâtiment ou d'entreprise nomme son pays au bout d'une suite de lieux, et aucune règle ne le lisait.
    Exemple : titre « Glött (river) », « Glött is a river of Bavaria, Germany. » → [("glött", "pays", "germany")].
    Ce qu'elle fait : la première phrase (jusqu'à la racine suivante) ; sa racine est « be » ou un verbe de situation
    (`VERBES_DE_SITUATION`) et son sujet est le titre ; l'article n'est ni une personne (attribut dans `PERSONNES`, ou une date avant la
    racine : la parenthèse biographique) ni une œuvre (attribut dans `OEUVRES`) ; chaque mot après la racine qui est un pays, ou une chaîne
    de lieux qui finit par un pays (« punjab province pakistan »), donne le lien vers ce pays, deux pays au plus.
    """
    if not ctx.titre or not correction_active("pays_lieu"):
        return
    racine = next((i for i, m in enumerate(mots) if m.gouverneur == -1), None)
    if racine is None or mots[racine].base not in VERBES_DE_SITUATION:
        return
    fin = next((i for i in range(racine + 1, len(mots)) if mots[i].gouverneur == -1), len(mots))
    sujet = next((i for i in range(racine) if mots[i].gouverneur == racine and mots[i].relation in ("nsubj", "nsubjpass")), None)
    if sujet is None or mots[sujet].base != ctx.titre or any(est_date(mots[i].base) for i in range(racine)):
        return
    attribut = next((i for i in range(racine, fin) if mots[i].gouverneur == racine and mots[i].relation == "attr"), None)
    if attribut is not None:
        tete = mots[attribut].base.split(" ")[-1]
        if tete in PERSONNES or tete in OEUVRES:
            return
    trouves: list[str] = []
    for k in range(racine + 1, fin):
        m = mots[k]
        if m.categorie not in ("PROPN", "NOUN") or est_date(m.base):
            continue
        pays = m.base if m.base in PAYS else None
        if pays is None and m.categorie == "PROPN" and " " in m.base:
            maillons = decouper_chaine(m.base)
            pays = maillons[-1] if maillons and maillons[-1] in PAYS else None
        if pays is not None and pays not in trouves and pays != ctx.titre:
            trouves.append(pays)
    for pays in trouves[:2]:
        liens.append((ctx.titre, ROLE_PAYS, pays))


def _attributs(mots: list[Mot]) -> list[tuple[int | None, int, int | None]]:
    """Les triplets (sujet, attribut, copule) : l'attribut d'une copule et son sujet ; une apposition et le nom propre qu'elle décrit ;
    les attributs coordonnés au premier (« a director, actor and screenwriter ») partagent le sujet ; l'attribut perdu d'une copule
    (« Brosnan is an Irish – American actor, film producer » — la fusion a laissé le groupe sans gouverneur valide) est repris par la
    copule qui le précède."""
    triplets: list[tuple[int | None, int, int | None]] = []
    for d, m in enumerate(mots):
        if m.categorie not in ("NOUN", "PROPN", "ADJ"):
            continue
        if m.relation in ("attr", "acomp") and m.gouverneur >= 0:
            triplets.append((_sujet_de_copule(mots, m.gouverneur), d, m.gouverneur))
        elif m.relation == "appos" and m.gouverneur >= 0 and mots[m.gouverneur].categorie == "PROPN" and m.categorie != "PROPN":
            triplets.append((m.gouverneur, d, None))
    for d, m in enumerate(mots):
        if m.categorie not in ("NOUN", "PROPN") or not _orphelin(mots, d):
            continue
        for c in range(d - 1, max(-1, d - 6), -1):
            if mots[c].base == "be" and mots[c].categorie in ("AUX", "VERB"):
                if not any(x.gouverneur == c and x.relation in ("attr", "acomp") for x in mots):
                    triplets.append((_sujet_de_copule(mots, c), d, c))
                break
            if mots[c].est_notion() and mots[c].categorie not in ("ADJ", "ADV"):
                break
    # les attributs coordonnés
    for sujet, d, c in list(triplets):
        for k in _dependants(mots, d, frozenset({"conj"})):
            if mots[k].categorie in ("NOUN", "ADJ") and not any(t[1] == k for t in triplets):
                triplets.append((sujet, k, c))
    return triplets


def _famille(mots: list[Mot], d: int) -> list[int]:
    """Un attribut et ses coordonnés : « a public junior and senior high school » → [junior, senior high school]."""
    tete, vus = d, set()
    while mots[tete].relation == "conj" and mots[tete].gouverneur >= 0 and tete not in vus:
        vus.add(tete)
        tete = mots[tete].gouverneur
    membres = [tete]
    pile = [tete]
    while pile:
        for k in _dependants(mots, pile.pop(), frozenset({"conj"})):
            if k not in membres:
                membres.append(k)
                pile.append(k)
    return membres if d in membres else [d] + membres


def _nationalites_du_mot(mots: list[Mot], k: int) -> list[str]:
    """Les nationalités écrites dans le mot `k`, sauf un gentilé qui qualifie le mot qui le suit dans la phrase : « an American football
    player » analysé en trois mots (american, football, player) ne dit pas la nationalité (`GENTILES_QUI_QUALIFIENT`)."""
    trouves = nationalites_du_texte(mots[k].base)
    if trouves and k + 1 < len(mots) and correction_active("gentile_qualifiant"):
        bigramme = mots[k].base.split(" ")[-1] + " " + mots[k + 1].base.split(" ")[0]
        if bigramme in GENTILES_QUI_QUALIFIENT:
            trouves = trouves[:-1]
    return trouves


def _nationalites_du_groupe(mots: list[Mot], d: int) -> list[str]:
    """Les adjectifs de nationalité du groupe dont `d` est la tête : dans sa base fusionnée, et dans ses dépendants (récursivement par les
    relations internes du groupe : « canadian →npadvmod→ bear →amod→ film producer »)."""
    trouves = nationalites_du_texte(mots[d].base)
    pile = [d]
    vus = {d}
    # « a Ukrainian American television film director » : la fusion a laissé « american television film » orphelin juste devant la tête
    # « director » ; les mots orphelins qui précèdent immédiatement font partie du groupe
    k = d - 1
    while k >= 0 and mots[k].categorie in ("ADJ", "NOUN", "PROPN", "ADV", "VERB", "X") \
            and (_orphelin(mots, k) or (mots[k].gouverneur >= 0 and _orphelin(mots, mots[k].gouverneur))):
        vus.add(k)
        pile.append(k)
        trouves += [n for n in _nationalites_du_mot(mots, k) if n not in trouves]
        k -= 1
    while pile:
        tete = pile.pop()
        for k in _dependants(mots, tete, RELATIONS_DU_GROUPE):
            if k in vus:
                continue
            vus.add(k)
            if mots[k].categorie in ("ADJ", "PROPN", "NOUN", "ADV", "VERB", "X"):
                trouves += [n for n in _nationalites_du_mot(mots, k) if n not in trouves]
            pile.append(k)
    return trouves


def _tete_du_groupe(base: str) -> str:
    return base.split(" ")[-1]


def _nationalite_et_pays_par_l_attribut(mots: list[Mot], ctx: _Contexte, liens: list) -> None:
    """Formes 3, 4 et 5 : les nationalités de l'attribut ; la chaîne « in L » d'un attribut géographique ou du verbe `locate` ; « from L »
    d'une personne."""
    for sujet, d, copule in _attributs(mots):
        if sujet is not None:
            porteurs = ctx.porteurs(sujet)
        elif copule is not None and (any(m.gouverneur == copule and m.relation == "csubj" for m in mots) or ctx.debut_de.get(copule) == 0):
            # « Stealing Harvard is a 2002 American film » (le titre analysé comme verbe + objet), « (Dresden, …), was a Duke of … » :
            # la copule de tête d'article sans sujet nominal parle du titre
            porteurs = ctx.porteurs(None)
        else:
            continue
        if copule is not None and ctx.debut_de.get(copule) == 0 and ctx.titre and ctx.titre not in porteurs:
            # la copule de la PREMIÈRE phrase d'un article parle du titre, même quand l'analyse a pris un autre sujet (« Enmelen (Chukchi: ;
            # Yupik:) is a village » : le sujet lu est « yupik »)
            porteurs = porteurs + [ctx.titre]
        if not porteurs:
            continue
        famille = _famille(mots, d)
        mots_de_la_famille = {mot for k in famille for mot in mots[k].base.split(" ")}
        chose = (any(_tete_du_groupe(mots[k].base) in CHOSES for k in famille) and not (mots_de_la_famille & PERSONNES)) \
            or (sujet is not None and mots[sujet].categorie != "PROPN")
        role = ROLE_PAYS if chose else ROLE_NATIONALITE
        for adjectif in _nationalites_du_groupe(mots, d):
            _liens_pays(porteurs, role, adjectif, liens)
        if chose:
            # forme 4 : « a village in northwestern Syria », « a locality in Shipunovsky District, Altai Krai, Russia »
            for k in famille:
                for o in _lieux_par_preposition(mots, k, frozenset({"in"})):
                    for maillon in decouper_chaine(mots[o].base):
                        if maillon in PAYS:
                            for porteur in porteurs:
                                liens.append((porteur, ROLE_PAYS, maillon))
        else:
            # forme 5 : « an American singer from Rossville, Georgia »
            for k in famille:
                parents_k: dict[int, int] = {}
                lieux_k = _lieux_par_preposition(mots, k, frozenset({"from"}), parents=parents_k)
                _ecrire_les_lieux(porteurs, ROLE_LIEU_NAISSANCE, mots, lieux_k, parents_k, liens)
    # forme 4, par le verbe : « X is located in Vaughan, Ontario, Canada »
    for v, m in enumerate(mots):
        if m.categorie != "VERB" or m.base not in VERBES_LOCALISATION:
            continue
        porteurs = ctx.porteurs(_sujet(mots, v))
        for o in _lieux_par_preposition(mots, v, PREPOSITIONS_DE_LIEU):
            for maillon in decouper_chaine(mots[o].base):
                if maillon in PAYS:
                    for porteur in porteurs:
                        liens.append((porteur, ROLE_PAYS, maillon))


def regle(mots: list[Mot], titre: str | None) -> tuple[list, list[tuple[str, str, str]]]:
    """La règle inscrite dans `REGLES_RELATIONS` : aucun événement, des liens `(X, rôle, L)` dédoublonnés, dans l'ordre où ils sont trouvés.

    Exemple : « He was born in Del Norte, Colorado, and died in Hollywood, California. » avec le titre « J. Searle Dawley » →
    [(j. searle dawley, lieu_naissance, del norte), (…, lieu_naissance, colorado), (…, lieu_naissance, del norte colorado),
    (…, lieu_mort, hollywood), (…, lieu_mort, california), (…, lieu_mort, hollywood california)].
    """
    ctx = _Contexte(mots, titre)
    liens: list[tuple[str, str, str]] = []
    _naissance_et_mort_par_le_verbe(mots, ctx, liens)
    _mort_donnee_ou_accidentelle(mots, ctx, liens)
    _naissance_et_mort_par_la_parenthese(mots, ctx, liens)
    _nationalite_et_pays_par_l_attribut(mots, ctx, liens)
    _pays_par_la_premiere_phrase(mots, ctx, liens)
    vus: set[tuple[str, str, str]] = set()
    uniques = []
    for lien in liens:
        if lien not in vus and lien[0] != lien[2]:
            vus.add(lien)
            uniques.append(lien)
    return [], uniques


def _inscrire_partout(regle) -> None:
    """Inscrit la règle dans `REGLES_RELATIONS`… des DEUX copies de `vers_takalaya` quand il est lancé comme script.

    Lancé par `python poc/ingestion/vers_takalaya.py`, le module vit sous le nom `__main__` ; `from ingestion.vers_takalaya import
    inscrire_regle` en charge une seconde copie, et une règle inscrite là n'est jamais vue par la boucle de `Ingestion.document` qui tourne
    dans `__main__` (vérifié le 25 octobre 2026 : la base réingérée n'avait aucun rôle `nationalite`). Sous pytest il n'y a qu'une copie.
    """
    inscrire_regle(regle)
    principal = sys.modules.get("__main__")
    if principal is not None and str(getattr(principal, "__file__", "")).endswith("vers_takalaya.py") and hasattr(principal, "inscrire_regle"):
        principal.inscrire_regle(regle)


# La mesure témoin : `CORTEX_SANS_LIEUX=1 vers_takalaya.py …` ingère tout sauf cette règle, pour isoler ce qu'elle apporte
if not os.environ.get("CORTEX_SANS_LIEUX"):
    _inscrire_partout(regle)
