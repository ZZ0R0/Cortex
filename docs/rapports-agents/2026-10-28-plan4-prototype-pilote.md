# Plan 4, prototype : le pilote (28 octobre 2026) — rapport de l'agent

Plan : `docs/PLAN-REFLEXION.md` §7 (plan 4) ; conception et mesures reprises en §9 de ce document. Code : `poc/pilote/` ; tests :
`poc/tests/test_pilote_*.py`. Ce fichier est tenu à jour au fil du travail (règle de `docs/rapports-agents/README.md`).

## Chiffres bruts (état courant)

- **Couverture du masque** (les pas des trajectoires de référence que les actions permises par takalaya contiennent) :
  - train (2wiki-tout, 167 454 questions, 722 251 pas de référence) : 97,41 % des pas dans le masque ; les 2,59 % restants sont des pas
    dont le résultat est vide ou une erreur (18 598 : `follow` vers une relation que le nœud n'a pas dans la base, 17 172 ; relation que
    l'exécuteur ne porte pas, « presenter », 106 ; follow sans aucun nœud qui ait une relation, 1 316) ; hors de ces pas : **99,986 %**.
    Trou restant : 99 `resolve` dont le texte n'était pas un intervalle de ≤ 24 jetons de la question (des titres de 25 à 30 jetons :
    « Una Prostituta Al Servizio Del Pubblico E In Regola Con Le Leggi Dello Stato ») — limite portée à 48 jetons, démonstrations refaites.
  - dev (2wiki-contextes, 12 576 questions, 53 754 pas) : 95,88 % ; hors pas vides / en erreur (2 200) : 99,975 % ; 13 intervalles trop
    longs (même cause).
- **Le plafond de l'imitation dans le monde du pilote** (la politique écrite rejouée en actions pointées, sa phrase rendue depuis les
  pointeurs, même juge) : dev entier exact 8 386 (66,7 %) ; exact sur chemin 8 358 / 8 510 (98,2 %) ; refus justifiés / injustifiés
  3 173 / 0 ; précision 89,2 %. (La politique écrite en texte : 8 398, 66,8 % — les 12 d'écart sont les 13 intervalles trop longs.)
- **Témoin v3 (coût, relu dans ses sorties)** : 201,1 jetons lus par question, 90,9 jetons écrits (= pas du réseau), 4,29 requêtes,
  48 requêtes mal formées.
- **Pilote 5 M** (6 739 719 paramètres, d 256, 5 couches) : entraîné en 680 s (8 époques, carte partagée, pic 1,79 Go) ; perte de
  validation 0,0071. Mesure du dev : en cours.

## Détail

### Conception
(voir `docs/PLAN-REFLEXION.md` §9 ; résumé ici quand la section sera écrite)

### Découvertes et erreurs trouvées
1. Le calcul des relations disponibles par 28 appels de `Executeur.suivre` coûte ~80 ms par nœud sur 2wiki-tout (18 h pour le train) ;
   le même résultat en un seul passage sur les liens et les occurrences du nœud (`Disponibles.calculer`) : ~4 ms, identique sur 405 nœuds
   du train et sur tous les nœuds de la base minuscule des tests.
2. Deux chaînes qui finissent sur le même nœud (`same #175 #175`) : le premier masque exigeait deux repères différents, 16 pas sur 300
   sortaient du masque ; corrigé (deux slots différents suffisent).
3. La phrase de référence : 51,3 % de ses caractères (train) sont des noms de nœuds présents — recopiés par pointeur, jamais épelés.

## Ce qui reste
- mesures du dev (5 M), éditabilité, courbe 1 / 5 / 15 / 33 M, 3 trajectoires réelles, section §9 de PLAN-REFLEXION.

## Commits
- 9287d9e — le code du pilote et ses 9 tests.
