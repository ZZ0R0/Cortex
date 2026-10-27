"""L'analyseur Python de Cortex : un dépôt de code Python → la liste d'opérations que takalaya V3 rangera (PLAN-AGENT §5, takalaya/V3.md).

À quoi ça sert : l'agent de Cortex répond aux questions sur le code et modifie le code en lisant et en écrivant des calques de takalaya,
pas le texte des fichiers. Ce paquet fait le chemin texte → calques (l'analyse) et le chemin inverse (le rendu).

Les modules, dans l'ordre où ils servent :
- `operations.py` : le format des opérations (une par ligne de jsonl), leur écriture, leur lecture, et la table de passage vers l'API V3 ;
- `schema.py` : le schéma `schéma:python` écrit comme opérations (types, rôles, règles de contenance, règles de résolution des noms) ;
- `portee.py` : la résolution des noms (portée LEGB de Python), qui lit ses règles dans le schéma ;
- `analyseur.py` : un fichier, puis un dépôt, → les opérations (calques, nœuds, rôles, dénotations, références, étendues) ;
- `rendu.py` : opérations + texte source → fichier, et l'application d'une modification (remplacer un nœud, renommer un symbole) ;
- `verifier.py` : les opérations vérifiées contre le schéma (F4), et la portée vérifiée contre le code compilé par Python ;
- `questions.py`, `repondeur.py` : les 300 questions sur le code et leur corrigé ; le répondeur direct qui ne lit que les opérations ;
- `historique.py` : les modifications de fonctions tirées de l'historique git ;
- `lecture.py` : l'affichage lisible des opérations d'un fichier, pour la relecture à la main.
"""
