# Tuteurs G7 — la réflexion, le diagnostic (2–3 novembre 2026) — rapport de l'agent

Agent : Opus, groupe G7 de `docs/PLAN-TUTEUR.md` §7 : cas de la réflexion 2, 3, 4, 5, 14, 15, 16, 17, 18, 19, 20.
Code : `poc/tuteurs/g7_reflexion_diagnostic.py` (les tuteurs), `poc/tuteurs/g7_reflexion_mesures.py` (le banc),
`poc/tuteurs/g7_reflexion_execution.py` et `poc/tuteurs/greffons_g7/spectre_g7_pytest.py` (les lancements de tests) ; tests
`poc/tests/test_tuteurs_g7_reflexion_diagnostic.py` (14). Mesures : `poc/data/mesures/tuteurs/réflexion-{2,3,4,5,14,15,16,17,18,19,20}.json` ;
données intermédiaires et lancements gardés : `poc/data/tuteurs/g7_reflexion_diagnostic/`.

## De quoi on parle

**La tâche de réparation** (jeu `poc/data/jeux/reflexion-v3/`, rapport P4 §4). Une fonction de `poc/` (instantané `ae2d2a5`) a reçu une
**mutation** d'une de six sortes : une comparaison inversée (`==` → `!=`, `<` → `<=`…), un `and` changé en `or`, un argument retiré d'un
appel, un entier ± 1, un `return x` changé en `return y`, une condition niée (`if c:` → `if not c:`). Un test est devenu rouge. Le but
nomme la fonction ; il faut trouver l'endroit et remettre le texte d'origine. 2 400 tâches : train 1 726, dev 316, test 358, partagées par
fichier (aucun fichier en commun). **La tâche faute** : même chose, mais le but nomme le test et pas la fonction (la faute est à 1 à 3
crans d'appel du test) ; 83 en dev + test.

**Une hypothèse de correction** est un changement précis du texte fautif : (sorte, octet du site, valeur à remettre). Exemple réel
(dev, `réparation:poc/ingestion/regles/voisinage.py:autre_parente.parente:217:comparaison:15613`) : la fonction est

     215     def parente(k: int) -> str | None:
     216         dernier = mots[k].base.split(" ")[-1] if mots[k].base else ""
     217         if any(m.gouverneur != k and m.base == "of" for m in mots):
     218             return None
     219         return dernier if dernier in MOTS_D_AUTRE_PARENTE else None

le test rouge dit `AssertionError « assert None == 'brother' »`, et la correction attendue est « comparaison, ligne 217, `!=` → `==` » (le
`m.gouverneur != k`). Toutes les hypothèses d'une fonction s'énumèrent depuis son texte (`hypotheses_de`) : chaque comparaison inversée,
chaque `and`/`or` échangé, chaque entier ± 1, chaque `return x` vers une autre locale, chaque condition niée ou dé-niée, chaque appel où un
nom visible est inséré à un rang. Pour cette fonction : 38 hypothèses ; médiane sur les 674 tâches dev + test : 188 (l'insertion d'argument
en fait la plus grande part). La correction juste est dans la liste pour 668 / 674 tâches (99,1 % ; les 6 autres : un argument dont le nom
n'est ni local ni lu dans la fonction).

**La signature d'erreur** est ce que la trace du test rouge (faits `erreur_de_test` de P4) dit sans le code : l'exception, le message sans
ses valeurs (« gabarit » : `assert None == 'brother'` → `assert None == S`), la forme de la comparaison (opérateur et sorte des deux côtés :
`==:None:str`), si un cadre de la trace passe par la fonction nommée, le nombre de cadres.

**Les comptes** : tout ce qui est compté (P(sorte | signature), sens des constantes, cas résolus) l'est sur les 1 726 tâches du train ;
toutes les mesures sont sur les 674 réparations dev + test (ou les 83 fautes dev + test). Rien de ce qui compte ne sert à mesurer.

**Le lancement** : pour les tuteurs qui lisent l'exécution, chaque fichier de test visé par la tâche est lancé sur le texte fautif dans
une copie de l'instantané, avec un greffon pytest (`sys.monitoring`) qui note par test : son issue, les lignes de `poc/` qu'il exécute, les
fonctions qu'il traverse, et pour la fonction visée chaque appel (arguments, lignes, valeur rendue, appelant) et les valeurs locales qui
changent. 757 lancements (674 réparations + 83 fautes, 65 min à 2 lancements), puis 1 023 lancements de corrections candidates sur un
échantillon de 236 réparations (40 % tirés par sha256 de l'id). Exemple : sur la tâche ci-dessus, 7 tests, 2 rouges ; les lignes 216 et
217 sont exécutées par 2 rouges et 2 verts.

## 1. Les chiffres bruts

Couverture à k = part des exemples où l'attendu est dans les k premières options de la liste ; taille = nombre d'options (médiane).
Chaque ligne est expliquée dans sa section.

| cas | tuteur (variante retenue) | exemples | @1 | @5 | @20 | taille | témoin naïf @1 / @5 / @20 (taille) |
|---|---|---|---|---|---|---|---|
| 2 lieu (ligne) | signature + trace + noms morts × spectre | 674 | **68,4** | 94,8 | 99,6 | 7 | ordre de la trace 51,9 / 78,2 / 97,0 ; ordre du texte 20,3 / 68,0 / 95,4 (7) |
| 2 bis lieu (fonction, faute) | spectre (Ochiai) des fonctions exécutées | 83 | 30,1 | 54,2 | 85,5 | 79 | ordre du solveur (largeur) 24,1 / 51,8 / 65,1 (6, présent 65 %) |
| 3 sorte de mutation | P(sorte \| signature) + sites existants | 674 | **59,9** | 98,4 | 100 | 4 | 6 sortes uniformes 13,9 / 84,4 / 100 (6) ; fréquence globale 40,2 / 95,8 |
| (base) corrections | signature + trace + valeurs × spectre | 674 | 33,7 | 72,0 | 90,9 | 188 | toutes, ordre tiré 1,3 / 4,7 / 16,6 (188) |
| 4 déjà essayé | liste sans les essais ratés (lancements réels, 3 essais) | 236 | 28,4 | ≤ 3 essais : **52,5** (site si même erreur : 53,4) | — | — | sans mémoire 28,4 à 1, 2 et 3 essais |
| 5 cas résolu (classe) | vote des 15 cas du train les plus proches | 674 | **61,6** | 93,0 | 100 | 6 | fréquence globale 40,2 / 95,4 / 100 (6) |
| 5 cas résolu (correction) | idem, transposé aux sites | 674 | 34,6 | 68,0 | 83,8 | 182 | comptes par signature 31,0 / 69,0 / 89,6 |
| 14 test qui sépare | couverture + rouges | 123 | **78,0** | 95,9 | — | 4 | tous les tests, ordre du fichier 33,3 / 63,4 (15) |
| 15 avocat du contraire | contraire = 2ᵉ de la liste | 674 | choix 31,0 | choix ou contraire **45,0** | — | 2 | choix seul 31,0 ; vérifié par le test qui départage (236) : 28,4 → 37,3 |
| 16 réduire le test | tranche arrière de l'assertion d'abord | 40 | **72,5** | 80,0 | — | 4 | réduction par moitiés 12,5 / 80,0 à @3 (3) |
| 17 a intention du test | mots du nom du test dans les lignes | 674 | 20,2 | 69,0 | 95,4 | 7 | ordre du texte 20,3 / 68,0 / 95,4 : **aucun gain** |
| 17 b appelants | cas 2 × lignes atteintes par les appels rouges | 674 | 67,2 (× spectre : 69,4) | 92,7 (94,7) | 99,4 | 7 | cas 2 statique 63,8 ; cas 2 × spectre 68,4 |
| 18 analogie lointaine (classe) | 15 plus proches d'un AUTRE paquet de `poc/` | 674 | 59,2 | 93,0 | 100 | 6 | même paquet seul 56,7 ; tout le train 61,6 ; fréquence 40,2 |
| 18 démarche | idem, démarche du solveur | 674 | 68,0 | 90,9 | 90,9 | 3 | fréquence globale 46,9 / 93,2 (14) |
| 19 à rebours | tranche arrière depuis les `return` + appel fautif × cas 2 × spectre | 221 | 46,6 | 91,4 | 100 | 7 | cas 2 × spectre 52,5 / 91,9 : **perte** |
| 20 bissection | P(coupable) par imports, nom du test, sorte | 23 | **60,9** | 91,3 | — | 16 | bissection classique 4,3 / 34,8 ; sondes 4,0 → 3,26 (pondérée) |

## 2. Cas 2 — où chercher d'abord

**De quoi on parle.** À la première lecture de l'erreur, l'agent doit choisir où regarder. Deux niveaux : la **ligne** dans la fonction
nommée (réparation), la **fonction** quand le but ne nomme que le test (faute). P4 a mesuré que la ligne mutée est dans la trace 89 % des
fois quand la mutation lève une exception (argument retiré) et 0,3 % pour une condition niée : suivre la trace ne suffit pas.

**Le tuteur** (`tuteur_lieu`). Options : les lignes de la fonction qui portent au moins une hypothèse de correction. Score d'une ligne =
somme des scores de ses hypothèses, où une hypothèse vaut P(sa sorte | signature) (cas 3) divisé par le nombre de sites de cette sorte dans
la fonction, × 20 si la trace traverse la ligne, × 6 si la valeur à remettre est un **nom mort** (un nom écrit mais jamais lu : retirer
l'argument `n` de `substituer(n)` laisse la variable de boucle `n` sans lecteur), × 20 au site dont le nom appelé est dans un message
« F() missing … argument », × le **spectre** (Ochiai d'une ligne = rouges qui l'exécutent / √(rouges × tous les tests qui l'exécutent) ; une
ligne que seuls les tests rouges exécutent vaut 1, une ligne exécutée par tous vaut √(rouges / tous)), avec un plancher de 0,05.

**Cas concret** (la tâche `parente` ci-dessus) : témoin « ordre de la trace » : [216 (1,0), 217 (0,5)] — la trace ne passe pas par la
fonction, l'ordre est celui du texte, la juste est 2ᵉ. Tuteur : [217 (0,882), 216 (0,118)] — la signature `==:None:str` donne
condition niée 0,35, booléen 0,30, comparaison 0,23 ; les trois sortes n'ont de site qu'à la ligne 217 ; la 216 n'a que deux constantes.
Attendu : 217, rang 1. Second cas (dev, `réparation:poc/code_python/modification.py:meme_programme.substituer:141:argument_supprimé`,
`TypeError « substituer() missing 1 required positional argument: 'nom' »`) : lignes [141 (0,997), 140 (0,003), 142 (0,000)] ; attendu 141.

**Mesure** (674) : témoin ordre du texte @1 20,3 ; ordre de la trace 51,9 ; signature seule 42,4 ; trace + valeurs sans signature 60,2 ;
complet statique 63,8 (@5 90,4) ; spectre seul 27,6 ; **complet × spectre 68,4 (@5 94,8)**. Par sorte (complet × spectre, @1) : argument
89,6, renvoi 63,5, comparaison 61,7, constante 56,7, booléen 56,6, condition niée 39,0 ; le témoin « trace » fait 90,0 sur l'argument
mais 16,2 sur la condition niée et 25,5 sur la comparaison.
**Lecture** : le gain vient des mutations qui ne lèvent pas d'exception (comparaison 25,5 → 61,7, condition 16,2 → 39,0, renvoi 22,2 →
63,5) ; le spectre seul est faible (les fonctions sont courtes : les tests rouges et verts exécutent les mêmes lignes) mais il départage
quand on le multiplie (+4,6 points à 1).

**Cas 2 bis, la fonction (tâches faute)** (`tuteur_fonction_ou_chercher`) : options = les fonctions de `poc/` hors `tests/` que le test
rouge exécute (médiane 79 ; 152 pour tout le fichier de tests), rangées par Ochiai. Témoin : l'ordre où le solveur de P4 examine les
fonctions (parcours en largeur du graphe d'appels depuis le test, lu dans ses notes `fonction_fautive=…`). Tuteur @1 30,1, @5 54,2, @10
78,3, @20 85,5 ; témoin @1 24,1, @5 51,8, @20 65,1 (le solveur n'atteint pas la fautive dans 35 % des tâches : le graphe statique ignore
les appels sur des valeurs de type inconnu ; le spectre la contient toujours, présent 100 %).

## 3. Cas 3 — les hypothèses selon la signature d'erreur

**De quoi on parle.** Avant de chercher l'endroit, quelle sorte de faute ? Options : les six sortes de mutation. Score : P(sorte |
signature) compté sur le train, avec repli (exception seule → + cadre dans la fonction → + forme de la comparaison → + gabarit du message ;
p = (compte + 2 × p_parent) / (n + 2)) ; une sorte sans aucun site dans la fonction sort de la liste (exact).

**Cas concret** (`parente`) : [condition_niée 0,349, booléen 0,300, comparaison 0,233, constante 0,117, argument_supprimé 0,001] ;
attendu comparaison, rang 3 (la fonction n'a pas de `return` d'un nom : renvoi sorti). Fréquence globale seule : [argument_supprimé 0,40,
condition 0,18, comparaison 0,17…]. Second cas (`substituer`, TypeError « missing … ») : [argument_supprimé 0,954, condition 0,028,
booléen 0,019, comparaison 0,000] ; attendu rang 1.

**Mesure** (674) : témoin uniforme @1 13,9 ; fréquence globale 40,2 ; exception seule 58,3 ; **complet 59,9, @2 79,1, @3 92,0**, taille 4 ;
complet sans le filtre des sites 54,7 (taille 6 : le filtre vaut 5 points). Par sorte @1 : argument 87,4, comparaison 62,8, renvoi 55,6,
constante 41,8, condition 32,4, booléen 17,1. **Lecture** : l'exception porte presque tout (TypeError → argument) ; pour une
AssertionError, la signature ne sépare pas bien booléen / condition / comparaison (toutes rendent un booléen faux) — il faut le lieu (cas 2).

## 4. Cas 4 — ce qui a déjà été essayé

**De quoi on parle.** Un essai raté est un fait du calque de la tâche ; le tuteur retire l'option correspondante de la liste des
corrections, pour que l'essai suivant soit différent. Trois variantes : « exact » (seule la correction essayée sort), « site » (tout le
site sort), « site si même erreur » (le site sort si l'erreur après l'essai est la même qu'avant ; si elle a changé, l'essai a touché
quelque chose et les autres valeurs du site passent en tête).

**Ce que font les pilotes aujourd'hui** (trajectoires dev + test, 673 réparations ; un essai = les opérations closes par `lancer_tests`) :
P5 `g04m` plafond — 445 tâches à ≥ 2 essais, **second essai identique au premier 118**, **322 tâches où un essai refait un essai déjà raté
(315 échouées)** ; P5 `g04m` aucun : 210 (204) ; P5 `g2m` : 46 (46) ; F3 `g04m` : 48. Des essais ratés distincts du `g04m` plafond, 703 sont
au site muté (mauvaise valeur au bon endroit) et 1 210 ailleurs. Avec le tuteur, aucune de ces répétitions n'est dans la liste.

**Cas concret** (`parente`) : liste de départ [condition_niée l.217 « ajouter » 0,349, booléen l.217 and→or 0,300, comparaison l.217 !=→==
0,117, comparaison l.217 ==→!= 0,117, constante l.216 1→0 0,103] ; après l'essai raté de la première : [booléen 0,300, comparaison !=→==
0,117, …] ; l'attendue passe du rang 3 au rang 2, puis 1 après le deuxième essai raté.

**Mesure.** Simulation (674, l'essai suivant = la première de la liste filtrée) : sans mémoire 31,0 % à 1, 2, 3 et 5 essais ; « exact »
31,0 / 45,0 / 55,8 / 69,0 % en ≤ 1 / 2 / 3 / 5 essais ; « site » 31,0 / 40,7 / 47,0 / 54,5 %. Lancements réels (236, chaque essai lancé
pour de vrai, 3 essais) : sans mémoire 28,4 % ; exact 28,4 / 39,8 / **52,5** ; site 28,4 / 38,6 / 44,9 ; **site si même erreur 28,4 /
40,7 / 53,4**. **Lecture** : retirer le site entier est faux (la mauvaise valeur au bon site est fréquente : 703 essais du pilote) ; lire si
l'erreur a changé ajoute 1 point sur l'exact.

## 5. Cas 5 — le cas résolu qui ressemble

**De quoi on parle.** Une **classe de transformation** est la correction sans son site : « comparaison !=→== », « booléen →and »,
« constante +1 », « condition niée : retirer », « argument », « renvoi ». Le tuteur prend les 15 tâches du train dont la signature
ressemble le plus (exception 1, gabarit 2, forme de comparaison 1, cadre dans la fonction 0,5, nombre de cadres 0,25 ; poids e^ressemblance)
et fait voter leurs classes ; seules restent les classes qui ont un site dans la fonction (une fonction sans `!=` n'a pas « !=→== »). La
classe est ensuite transposée aux sites (« correction ») avec le lieu et la valeur du cas 2.

**Cas concret** (`parente`) : classes [booléen →or 0,286, comparaison !=→== 0,286, condition ajouter 0,143, constante −1 0,143, constante +1
0,143] ; attendu « comparaison !=→== », rang 2.

**Mesure** (674) : classe — fréquence globale @1 40,2 ; **15 plus proches 61,6, @3 85,2** (taille 6). Correction — 15 plus proches @1 34,6,
@5 68,0, @20 83,8 ; comptes par signature (cas 2-3) 31,0 / 69,0 / 89,6. **Lecture** : le plus proche voisin bat les comptes à 1 (+3,6) mais
perd à 20 : il donne un vote presque nul aux classes absentes des 15 voisins.

## 14. Cas 14 — l'entrée qui sépare deux hypothèses

**De quoi on parle.** Deux corrections candidates A et B (les deux premières de la liste) ; un test les **sépare** s'il passe sur l'une
et échoue sur l'autre. Le tuteur range les tests du fichier : un test qui n'exécute aucune des deux lignes (couverture du lancement du
texte fautif) ne peut pas les séparer et sort de la liste ; puis × 10 s'il est rouge sur le texte fautif, × 2 s'il exécute les deux
lignes. Témoin : tous les tests, dans l'ordre du fichier.

**Cas concret** (`parente`) : A = condition l.217 « ajouter », B = booléen l.217 ; liste [test_une_autre_parente_accolee 20,0,
test_le_pere_de_la_mere_n_est_pas_le_pere 2,0] (2 tests sur 7).

**Mesure** (échantillon de 236 tâches, A et B lancés sur tous les tests) : **113 paires sur 236 (48 %) n'ont aucun test qui les sépare**
(les deux sont fausses de la même façon, ou les tests ne voient pas la différence) ; sur les 123 autres : tuteur @1 **78,0**, @2 87,8, @5
95,9, taille 4 ; témoin @1 33,3, @5 63,4, taille 15. **Lecture** : lancer un test au lieu de 15 suffit 78 fois sur 100 ; dans la moitié
des cas, il faut une entrée neuve (non fait, voir « non fait »).

## 15. Cas 15 — l'avocat du contraire

**De quoi on parle.** Pour la correction choisie (la première), le tuteur présente la meilleure concurrente — le **contraire** — et le
test qui les départage (cas 14) ; ce test est lancé avant de rendre, et la correction qui le passe est gardée. Trois façons de choisir le
contraire : la 2ᵉ de la liste, la meilleure à un autre site, la meilleure d'une autre sorte.

**Cas concret** (`parente`) : choix condition l.217 « ajouter » (0,349), contraire booléen l.217 (0,300) ; attendu comparaison l.217 : ni
l'un ni l'autre (la juste est 3ᵉ).

**Mesure** (674, sans lancement) : choix juste 31,0 % ; juste parmi choix + contraire : 2ᵉ de la liste **45,0** (94 des 465 choix faux
rattrapés, 20,2 %), autre site 40,7, autre sorte 38,6. Avec le test qui départage, lancé (236) : choix seul 28,4 % → **37,3 %** après le
fait (plafond choix ou contraire 39,8 %). **Lecture** : le contraire le plus utile est le suivant de la liste, pas un contraire « éloigné ».

## 16. Cas 16 — réduire le cas qui échoue

**De quoi on parle.** Le test rouge fait plusieurs choses ; le réduire au plus petit morceau qui échoue encore isole ce qui compte. Une
**réduction** = l'ensemble des instructions du corps du test qu'on garde. Le tuteur propose d'abord la **tranche arrière** de l'assertion
qui échoue (les instructions qui écrivent un nom qu'elle lit, ou appellent une méthode sur ce nom, de proche en proche), puis « tout sauf
une instruction hors tranche », puis les moitiés. Témoin : la réduction par moitiés (garder la seconde moitié avant l'assertion, puis la
première, puis tout jusqu'à l'assertion). Une réduction est **valide** si, lancée seule sur le texte fautif, le test échoue encore avec la
même exception.

**Cas concret** (dev, mutation `argument_supprimé` dans `voisinage.py:mentions_du_nom`, test `test_le_pere_d_une_epouse_et_le_fils_de_quelqu_un`,
`AssertionError « assert False »`, l'assertion qui échoue est l'instruction [3]) : corps [0] `titre = 'Magnus, Prince of Anhalt-Köthen'`,
[1] `mots = _mots(…)`, [2] `sujet = forme_du_titre(titre)`, [3] `assert _parente_contredite(mots, 'Albert III…', sujet)`, [4] `assert not …`.
Tuteur : [{0, 1, 2, 3} 0,996] → échoue, AssertionError : valide (l'assertion lit `mots` et `sujet`, `sujet` lit `titre` : rien d'autre à
retirer que la [4]). Témoin : [{2, 3} → NameError, {0, 1, 3} → NameError, {0, 1, 2, 3} → valide] : rang 3.

**Mesure** (40 réparations dev + test dont l'assertion qui échoue est dans le corps d'un test de module d'au moins 3 instructions ; 5
réductions du tuteur et 3 du témoin lancées par tâche) : tuteur @1 **72,5**, @2 77,5, @5 80,0 ; témoin @1 12,5, @2 22,5, @3 80,0 ; au moins
une réduction valide pour 32 / 40 ; part des instructions gardées par la première valide, médiane : tuteur 0,58, témoin 0,71. La première
valide du tuteur, relancée sur le texte **d'origine**, échoue aussi 5 fois sur 32 : la réduction a cassé le test (une instruction qui
prépare un état sans nom partagé, comme un `monkeypatch`), elle ne montre pas la faute — le critère « même exception » ne suffit pas, il
faut aussi « passe sur l'original ». **Lecture** : la tranche arrière est la bonne première réduction ; la réduction par moitiés casse
d'abord les dépendances (NameError).

## 17. Cas 17 — changer de point de vue

**De quoi on parle.** Bloqué dans la fonction, regarder d'ailleurs. (a) **L'intention du test** : les mots de son nom
(`test_une_autre_parente_accolee` → autre, parente, accolee) et des chaînes de l'assertion (`'brother'`), cherchés dans les lignes de la
fonction (pondérés par l'idf sur les lignes). (b) **Les appelants** : chaque appel de la fonction par un test rouge et par un test vert,
avec les lignes qu'il exécute ; une ligne que les appels rouges atteignent et pas les verts est suspecte.

**Cas concret** (`parente`) : intention [216, 217] à égalité (0,001) : aucun mot du test (français) n'est dans le code (anglais) ;
appelants [217 0,221, 216 0,024].

**Mesure** (674) : intention seule @1 20,2 (témoin ordre du texte 20,3) ; cas 2 × intention 63,4 (cas 2 seul 63,8) : **aucun gain**.
Appelants seuls 13,1 (liste vide 34,7 % : la fonction n'est appelée par aucun test rouge dans 234 tâches — l'appel passe par une fonction
emboîtée, une compréhension ou un générateur que le greffon ne voit pas comme appel) ; cas 2 × appelants 67,2 (+3,4 sur le cas 2
statique) ; sur les 440 où un test rouge l'appelle : 52,0 → 57,3 ; avec le spectre en plus : 69,4 (+1,0 sur cas 2 × spectre).

## 18. Cas 18 — l'analogie lointaine

**De quoi on parle.** Le cas 5, mais en ne gardant que des cas résolus d'un **autre paquet** de `poc/` (autre projet : une faute de
`ingestion/` ne voit que les cas de `code_python/`, `mesures/`, `intellect/`…). Deux sorties : la classe de transformation, et la
**démarche** = la suite des sortes d'action du solveur (« lancer_tests · lire · noter:hypothèse · lire+ · noter:valeur_retenue · op:copier ·
op:remplacer · lancer_tests · essayer · rendre »), 14 démarches distinctes au train.

**Cas concret** (`parente`) : démarches [la ligne ci-dessus 0,933, la même avec `op:créer` 0,067] ; attendu la première.

**Mesure** (674) : classe — autre paquet @1 59,2, @5 93,0 ; même paquet seul 56,7 ; tout le train 61,6 ; fréquence 40,2. Correction — autre
paquet 32,6 / 67,4 / 82,0 (tout le train 34,6 / 68,0 / 83,8). Démarche — autre paquet @1 68,0, @5 90,9, taille 3 ; tout le train 66,9 ;
fréquence 46,9 (taille 14). **Lecture** : ce qui se transpose est la forme de l'erreur, pas le projet : un autre paquet vaut le même paquet
(59,2 contre 56,7). L'analogie entre familles (faute → réparation) n'est pas mesurée (voir « non fait »).

## 19. Cas 19 — le raisonnement à rebours

**De quoi on parle.** Partir de la valeur attendue par le test et remonter : les `return` de la fonction, puis la **tranche arrière** (les
lignes qui écrivent ce que le `return` lit, les conditions qui le gardent), score 1 / (1 + distance), × bonus (obtenu None → les `return`
sans valeur ; booléen → les conditions ; entier → les constantes à ± 1). Variante « valeur observée » : la ligne où la valeur obtenue
apparaît pour la première fois dans l'exécution (greffon) part en tête.

**Cas concret** (`parente`) : [217 0,441, 216 0,059] (le `return None` est gardé par le `if` de la 217).

**Mesure** (221 tâches dont l'erreur est une comparaison) : à rebours seul @1 22,2 (témoin trace 20,4) ; cas 2 × à rebours 38,9 (cas 2
41,6) ; cas 2 × spectre × à rebours 45,7 (cas 2 × spectre 52,5). La valeur obtenue n'est retrouvée dans les valeurs locales que 48 fois
sur 221, et sa ligne n'est la ligne mutée qu'une fois sur 48. **Lecture : perte.** Les mutations sont des conditions et des comparaisons
dont l'effet passe par le contrôle (quelle branche est prise), pas par une valeur calculée ; la tranche arrière par les noms met en tête
les `return`, qui ne sont pas mutés. Ce qu'il faudrait : remonter le **contrôle** — la dernière condition évaluée avant le `return` qui a
produit la valeur fausse (à lire dans les événements du greffon).

**Variante « appel fautif »** (exécution) : l'appel de la fonction qui a rendu la valeur obtenue (`retour` du greffon = gauche de la
comparaison) n'exécute que certaines lignes ; la ligne mutée en est (38 fois sur 42 où cet appel est retrouvé) ; hors de ces lignes × 0,05,
conditions dedans × 2. Sur ces 42 : cas 2 × spectre @1 52,4, @5 88,1 ; avec l'appel fautif 45,2, @5 **92,9** ; appel fautif seul 23,8 /
88,1. Le filtre est juste, le classement à l'intérieur (les `return` d'abord) est ce qui coûte.

## 20. Cas 20 — la bissection dans l'historique

**De quoi on parle.** Le test passait à la version 0, il échoue à la version N ; quelle édition l'a cassé ? **Historique fabriqué** (il n'y
a pas de régressions datées dans le jeu) : 16 éditions = 15 mutations réelles du jeu dans 15 autres fichiers de `poc/` + la mutation de la
tâche, à une place tirée par sha256 ; la version k = les k premières éditions appliquées ; une **sonde** = lancer le test rouge à la version
k. Le tuteur donne à chaque édition la probabilité d'être la coupable : 1 si son fichier est importé (directement ou non) par le fichier de
test, 0,02 sinon ; × 3 si le nom du test contient le nom de son module ou de sa fonction ; × P(sa sorte | signature de l'erreur) (cas 3).
Trois façons de sonder : bissection classique (le milieu ; témoin), bissection pondérée (la sonde coupe la masse de probabilité en deux),
vérification dans l'ordre du tuteur (k échoue et k − 1 passe).

**Cas concret** (dev, `réparation:poc/intellect/interface_generative.py:graphie:323:booléen`, placée en 1ʳᵉ position) : le tuteur la met
en tête ; vérification dans son ordre : 1 sonde ; bissection pondérée 3 ; classique 4. Contre-exemple (`pilote/demonstrations.py:
etendue_de_texte`, placée 15ᵉ) : la coupable trouvée est la 7ᵉ — une autre édition casse aussi le test ; classique 4 sondes, pondérée 7,
ordre du tuteur 11.

**Mesure** (30 historiques ; 7 écartés : le test ne passe pas à la version 0 ou n'échoue pas à la version N, dont ceux dont le fichier de
test est exclu des lancements ; 23 gardés ; la coupable est la mutation de la tâche 19 fois, une autre édition 4 fois) : rang de la
coupable dans la liste du tuteur @1 **60,9**, @2 78,3, @5 91,3 ; témoin (ordre des sondes de la bissection classique) @1 4,3, @5 34,8.
Sondes en moyenne : classique 4,0, pondérée **3,26**, ordre du tuteur 3,35 ; les trois trouvent la même coupable (23 / 23). **Lecture** :
le graphe des imports élimine la plupart des éditions ; gain modeste en sondes (−0,7 sur 16 versions) parce que la bissection classique ne
coûte déjà que log₂ 16 = 4 ; il grandit avec N.

## Non fait

1. **Entrée neuve qui sépare (cas 14)** : dans 113 paires sur 236, aucun test existant ne sépare les deux premières corrections. Il
   faudrait générer une entrée : appeler la fonction (version A, version B) sur des variantes des arguments observés par le greffon
   (`appels[].arguments`) et garder celle où les sorties diffèrent. Non construit (exécuter une fonction emboîtée hors de son contexte
   demande ses cellules de fermeture).
2. **Analogie entre familles (cas 18)** : les tâches faute n'ont pas de trace dans le jeu (pas de champ `trace`), leur signature ne se
   compare pas à celle des réparations ; mesurée seulement entre paquets de `poc/`. Donnée qui manque : la trace des fautes (greffon de P4
   sur le premier `lancer_tests` des tâches faute).
3. **Cas 19 par le contrôle** : remonter la dernière condition évaluée avant le `return` qui a rendu la valeur fausse demande l'ordre des
   événements par appel ; le greffon les garde à plat (3 000 au plus par test). Proposé, non mesuré.
4. **Cas 16 « passe sur l'original »** : mesuré pour la première valide seulement (5 / 32 cassent le test) ; le critère de validité
   devrait l'exiger pour toutes (un lancement de plus par réduction).
5. **Cas 20 sur de vraies régressions** : historique fabriqué ; le vrai (`git log` de Cortex, tests qui passaient puis échouent) n'a pas
   été cherché.
6. **Défaut connu du gabarit de message** : « f.<locals>.g() missing … » garde « f.<locals>. » (la regex des appels ne prend pas `<`) ;
   corrigé puis remis pour ne pas désaccorder les lancements déjà faits ; à corriger avec une nouvelle passe.
7. **Fichiers de test exclus** : `test_lecteur_paragraphe.py` (25 Go sous le greffon, incident du 3 novembre à 0 h 20, processus tué),
   `test_interface_modele.py`, `test_relations_v2.py` et les 5 fichiers lents de la réflexion ne sont plus lancés ; le spectre de 757
   tâches avait été fait avant l'incident (les lancements des corrections candidates touchant ces fichiers sont « exclus »).

## À takalaya

1. **Le spectre comme faits** : « le test t exécute la ligne / le nœud n » est la donnée de quatre tuteurs (2, 14, 17 b, 19) ; aujourd'hui
   en JSON à côté. Un calque de couverture (fait `exécute{test, nœud}`, compté) permettrait `neighbors` du nœud vers les tests qui
   l'exécutent, et le score Ochiai en une lecture.
2. **Les hypothèses de correction comme options du schéma** : `hypotheses_de` refait en Python ce que les règles-nœuds savent (quels
   opérateurs une comparaison accepte, quels noms sont visibles à un appel : D142 `visible_names`) ; une lecture « valeurs permises à cette
   place » de takalaya remplacerait l'énumération et donnerait les noms visibles exacts (6 tâches perdues ici : un nom ni local ni lu).
3. **Les noms morts** (écrit, jamais lu) : une lecture `readers(nom)` vide par version donnerait le signal le plus fort de l'argument
   retiré (cas 2, 3).
4. **Le graphe des imports** (cas 20) : relu par `ast` ici ; l'arête `importe` du schéma de takalaya (nom réservé) le porte déjà.
5. **Les essais ratés comme faits filtrants** (cas 4) : un fait « essai raté : opération o sur nœud n » que le masque du pilote lit pour
   retirer l'action — c'est le tuteur 4 dans le moteur, sans passer par Python.

## Commits

`8985ecf` (les tuteurs, le banc, le greffon, 14 tests), `ab0eeef` (mesures, garde-fous de mémoire, rapport), et celui de cette ligne.
Tests : `cd poc && ../.venv/bin/python -m pytest tests -q -k tuteurs` → 130 verts après rebase sur `origin/main`.
Relancer : `cd poc && ../.venv/bin/python -m tuteurs.g7_reflexion_mesures statique|spectre|variantes|dynamique|reduction|bissection|ecrire`
(les lancements sont gardés par empreinte dans `data/tuteurs/g7_reflexion_diagnostic/execution/` : rien n'est relancé).
