"""Le catalogue des jeux de données (PLAN-INTELLECT §3) : où chaque jeu se télécharge, sous quelle licence, et comment on
compte ses exemples.

À quoi ça sert : `telecharger.py` et `verifier.py` ne connaissent aucune URL ; ils lisent ce catalogue. Ajouter un jeu, c'est
ajouter une entrée ici.

Deux sortes de sources :
- « huggingface » : un dépôt de données sur Hugging Face (`depot`), dont on ne prend que les fichiers qui suivent `motifs`
  (par exemple le seul sous-dossier `20231101.simple/`). Le téléchargement reprend tout seul là où il s'est arrêté : la
  bibliothèque `huggingface_hub` compare la taille et l'empreinte de chaque fichier avant de le retélécharger.
- « http » : un fichier à une adresse fixe (`url`), téléchargé par morceaux avec reprise (en-tête HTTP `Range`), puis
  décompressé si c'est une archive zip.

`compte` dit comment compter les exemples : « parquet » additionne les lignes de chaque fichier `.parquet` (lu dans les
métadonnées, sans charger les données) ; « json-liste » additionne la longueur des listes JSON des fichiers nommés dans
`fichiers_comptes` ; « jsonl » compte les lignes des fichiers `.jsonl` ; « tsv » compte les lignes moins l'en-tête des fichiers
`.tsv` ; « lignes » compte les lignes non vides des fichiers nommés dans `fichiers_comptes`.

Exemple : `JEUX["wikipedia-simple"]` → le dépôt `wikimedia/wikipedia`, le sous-dossier `20231101.simple/`, un fichier parquet
de 157 Mo, environ 242 000 articles, licence CC BY-SA 3.0 (le texte de Wikipédia).
"""

from __future__ import annotations

JEUX: dict[str, dict] = {
    "wikipedia-simple": {
        "source": "huggingface",
        "depot": "wikimedia/wikipedia",
        "motifs": ["20231101.simple/*"],
        "licence": "CC BY-SA 3.0 et GFDL (fiche wikimedia/wikipedia, vérifié le 25 octobre 2026)",
        "description": "Wikipédia en anglais simplifié, instantané du 1er novembre 2023 : ~242 000 articles. Le rodage de "
                       "la chaîne d'ingestion dans takalaya (PLAN-INTELLECT §3.1).",
        "compte": "parquet",
        "attendu": 240_000,
    },
    "wikipedia-en": {
        "source": "huggingface",
        "depot": "wikimedia/wikipedia",
        "motifs": ["20231101.en/*"],
        "licence": "CC BY-SA 3.0 et GFDL (fiche wikimedia/wikipedia, vérifié le 25 octobre 2026)",
        "description": "Wikipédia anglais, instantané du 1er novembre 2023 : ~6,4 M articles, 41 fichiers parquet, 11,6 Go. "
                       "Le corpus principal (PLAN-INTELLECT §3.1).",
        "compte": "parquet",
        "attendu": 6_400_000,
    },
    "fineweb-edu-10bt": {
        "source": "huggingface",
        "depot": "HuggingFaceFW/fineweb-edu",
        "motifs": ["sample/10BT/*"],
        "licence": "ODC-BY 1.0 (fiche HuggingFaceFW/fineweb-edu)",
        "description": "FineWeb-Edu, l'échantillon de 10 milliards de tokens : ~9,7 M documents, ~28 Go. Le passage à "
                       "l'échelle (PLAN-INTELLECT §3.1).",
        "compte": "parquet",
        "attendu": 9_000_000,
    },
    "2wiki": {
        "source": "http",
        "url": "https://www.dropbox.com/s/ms2m13252h6xubs/data_ids_april7.zip?dl=1",
        "fichier": "data_ids_april7.zip",
        "decompresser": True,
        "licence": "Apache-2.0 (licence du dépôt Alab-NII/2wikimultihop ; aucune licence explicite pour les fichiers de données, vérifié le 25 octobre 2026)",
        "description": "2WikiMultihopQA : 192 606 questions en plusieurs pas sur Wikipédia (train 167 454, dev 12 576, "
                       "test 12 576), chacune avec ses triplets de preuve. La vérité de référence de la couverture "
                       "(PLAN-INTELLECT §3.3, §4.1).",
        "compte": "json-liste",
        "fichiers_comptes": ["train.json", "dev.json", "test.json"],
        "attendu": 192_606,
    },
    # ---- Les jeux de référence des modèles de langue (questions ouvertes sur Wikipédia anglais ; PLAN-INTELLECT §3.5.1,
    # ---- ajoutés le 26 octobre 2026). Tous sans contexte fourni : une question, une ou plusieurs réponses acceptées.
    "nq-open": {
        "source": "huggingface",
        "depot": "google-research-datasets/nq_open",
        "motifs": ["nq_open/*"],
        "licence": "CC BY-SA 3.0 (fiche google-research-datasets/nq_open : « All of the Natural Questions data is released "
                   "under the CC BY-SA 3.0 license », vérifié le 26 octobre 2026)",
        "description": "Natural Questions, version ouverte (NQ-open, Lee et al. 2019) : 91 535 vraies questions tapées dans "
                       "Google (train 87 925, validation 3 610), réponses courtes (≤ 5 mots) tirées de Wikipédia anglais "
                       "(instantané du 20 décembre 2018), sans contexte. Champs : question, answer (liste). 4,7 Mo.",
        "compte": "parquet",
        "attendu": 91_535,
    },
    "triviaqa": {
        "source": "huggingface",
        "depot": "mandarjoshi/trivia_qa",
        "motifs": ["unfiltered.nocontext/*"],
        "licence": "Apache-2.0 (dépôt mandarjoshi90/triviaqa : « The Apache 2.0 License applies to both the code and the "
                   "data » ; la page UW ajoute que l'université ne détient pas le droit d'auteur des questions, vérifié le "
                   "26 octobre 2026)",
        "description": "TriviaQA, version « unfiltered » sans contexte (Joshi et al. 2017) : 109 767 questions de quiz "
                       "(train 87 622, validation 11 313, test 10 832 — le test sans réponse), réponse avec alias "
                       "(answer.value, answer.aliases, answer.normalized_aliases, answer.type, "
                       "answer.matched_wiki_entity_name). La version que les LLM rapportent (GPT-3, Llama). 38 Mo.",
        "compte": "parquet",
        "attendu": 109_767,
    },
    "triviaqa-rc": {
        "source": "huggingface",
        "depot": "mandarjoshi/trivia_qa",
        "motifs": ["rc.nocontext/*"],
        "licence": "Apache-2.0 (dépôt mandarjoshi90/triviaqa, vérifié le 26 octobre 2026)",
        "description": "TriviaQA, version « rc » (lecture : chaque question a une page Wikipédia ou web de preuve) sans le "
                       "texte des preuves : 173 538 lignes (train 138 384, validation 17 944, test 17 210 ; une question "
                       "peut apparaître plusieurs fois, une fois par document de preuve). Mêmes champs de réponse que "
                       "`triviaqa`, plus entity_pages.title (le titre Wikipédia de la preuve). 64 Mo.",
        "compte": "parquet",
        "attendu": 173_538,
    },
    "popqa": {
        "source": "huggingface",
        "depot": "akariasai/PopQA",
        "motifs": ["test.tsv"],
        "licence": "MIT pour le dépôt AlexTMallen/adaptive-retrieval ; aucune licence propre aux données (ni sur la fiche HF "
                   "akariasai/PopQA, ni dans le dépôt) ; les réponses sont des libellés Wikidata (CC0), vérifié le "
                   "26 octobre 2026",
        "description": "PopQA (Mallen et al. 2023) : 14 267 questions engendrées par gabarit depuis 16 relations Wikidata "
                       "(« What is George Rankin's occupation? »), avec la popularité du sujet (s_pop : vues mensuelles de la "
                       "page Wikipédia) et toutes les réponses acceptées (possible_answers : libellé + alias Wikidata), "
                       "les titres Wikipédia du sujet et de l'objet. Un seul fichier TSV, 5,2 Mo. Pas de partage train/test.",
        "compte": "tsv",
        "attendu": 14_267,
    },
    "hotpotqa": {
        "source": "huggingface",
        "depot": "hotpotqa/hotpot_qa",
        "motifs": ["distractor/*"],
        "licence": "CC BY-SA 4.0 (hotpotqa.github.io : « distributed under a CC BY-SA 4.0 License » ; même mention sur la "
                   "fiche HF hotpotqa/hotpot_qa, vérifié le 26 octobre 2026)",
        "description": "HotpotQA (Yang et al. 2018), configuration « distractor » : 97 852 questions à deux sauts (train "
                       "90 447, validation 7 405), chacune avec ses 10 paragraphes (2 de preuve + 8 distracteurs), les phrases "
                       "de preuve (supporting_facts), le type (bridge / comparison) et la réponse (une chaîne, sans alias). "
                       "Wikipédia anglais du 1er octobre 2017. Le miroir HF du jeu officiel (le serveur curtis.ml.cmu.edu ne "
                       "répondait pas le 26 octobre 2026). 359 Mo.",
        "compte": "parquet",
        "attendu": 97_852,
    },
    "musique": {
        "source": "huggingface",
        "depot": "dgslibisey/MuSiQue",
        "motifs": ["*.jsonl"],
        "licence": "CC BY 4.0 (dépôt StonyBrookNLP/musique : « distributed under a CC BY 4.0 License », vérifié le "
                   "26 octobre 2026 ; le miroir HF ne porte pas d'étiquette de licence)",
        "description": "MuSiQue-Ans (Trivedi et al. 2022) : 22 355 questions composées de 2 à 4 sauts (train 19 938, "
                       "dev 2 417 ; le test officiel est sans réponse et n'est pas dans ce miroir), chacune avec sa "
                       "décomposition en sous-questions (question_decomposition), ses 20 paragraphes, la réponse et ses "
                       "alias (answer_aliases). Paragraphes tirés de Wikipédia anglais (via HotpotQA, 2Wiki, Zero-shot RE). "
                       "271 Mo, jsonl.",
        "compte": "jsonl",
        "attendu": 22_355,
    },
    "webquestions": {
        "source": "huggingface",
        "depot": "stanfordnlp/web_questions",
        "motifs": ["data/*"],
        "licence": "⚠️ aucune licence explicite (fiche HF stanfordnlp/web_questions : « unknown » ; la page SEMPRE de "
                   "Stanford ne répondait pas le 26 octobre 2026). Usage interne pour mesurer, pas de redistribution",
        "description": "WebQuestions (Berant et al. 2013) : 5 810 questions tapées dans Google (train 3 778, test 2 032), "
                       "réponses libellées à la main depuis Freebase (answers : liste de chaînes, souvent plusieurs "
                       "valeurs), sans contexte. 0,4 Mo.",
        "compte": "parquet",
        "attendu": 5_810,
    },
    # ---- Le code spécifié (ajouté le 2 novembre 2026, PLAN-CODE-CONTRAINTES C2 : le jeu « sachable » du code) : une tâche = un
    # ---- énoncé, une signature et des tests ; la réponse est déterminée par la spécification. Données NON FIABLES : le code des
    # ---- solutions et des tests ne s'exécute que dans un processus fils borné en temps, sans réseau (`poc/code_sachable/bac.py`).
    "mbpp": {
        "source": "huggingface",
        "depot": "google-research-datasets/mbpp",
        "motifs": ["full/*", "sanitized/*", "README.md"],
        "licence": "CC BY 4.0 (fiche HF google-research-datasets/mbpp : « license: cc-by-4.0 » ; dépôt d'origine "
                   "google-research/google-research, dossier mbpp, même licence ; vérifié le 2 novembre 2026)",
        "description": "MBPP, Mostly Basic Python Problems (Austin et al. 2021, Google) : 974 problèmes écrits à la main, chacun un "
                       "énoncé d'une phrase, une solution de référence et 3 assertions (full : train 374, validation 90, test 500, "
                       "prompt 10) ; version « sanitized » relue à la main (427 : train 120, validation 43, test 257, prompt 7). "
                       "Champs : task_id, text / prompt, code, test_list, test_setup_code, challenge_test_list. Parquet, 0,35 Mo.",
        "compte": "parquet",
        "attendu": 1_401,
    },
    "humaneval": {
        "source": "huggingface",
        "depot": "openai/openai_humaneval",
        "motifs": ["openai_humaneval/*", "README.md"],
        "licence": "MIT (fiche HF openai/openai_humaneval : « license: mit » ; dépôt openai/human-eval, fichier LICENSE MIT ; vérifié "
                   "le 2 novembre 2026)",
        "description": "HumanEval (Chen et al. 2021, OpenAI) : 164 problèmes écrits à la main, chacun une signature avec docstring "
                       "(prompt), une solution de référence (canonical_solution), une fonction de test `check(candidate)` (test) et "
                       "le point d'entrée (entry_point). Second jeu de test de C2 / C3. Parquet, 0,08 Mo.",
        "compte": "parquet",
        "attendu": 164,
    },
    # ---- Wikidata (ajouté le 26 octobre 2026, PLAN-INTELLECT §8.12 « Le jeu V2 Wikipédia × Wikidata ») : le corrigé
    # ---- d'ingestion fabriqué par alignement des faits Wikidata sur le texte de Wikipédia anglais.
    "wikidata": {
        "source": "http-fichiers",
        "version": "wikidata-20261023-truthy-BETA (dateModified 2026-10-23T09:01:41Z) ; tables enwiki du 1er octobre 2026",
        "fichiers_http": [
            {"fichier": "enwiki-latest-page_props.sql.gz", "connexions": 1,
             "urls": ["https://dumps.wikimedia.org/enwiki/latest/enwiki-latest-page_props.sql.gz"]},
            {"fichier": "enwiki-latest-redirect.sql.gz", "connexions": 1,
             "urls": ["https://dumps.wikimedia.org/enwiki/latest/enwiki-latest-redirect.sql.gz"]},
            {"fichier": "enwiki-latest-page.sql.gz", "connexions": 2,
             "urls": ["https://dumps.wikimedia.org/enwiki/latest/enwiki-latest-page.sql.gz"]},
            {"fichier": "latest-truthy.nt.bz2", "connexions": 8, "sha1": "159a2ed352169dc7a7e00bf2849d7c72c4842675",
             "urls": ["https://mirror.accum.se/mirror/wikimedia.org/other/wikibase/wikidatawiki/latest-truthy.nt.bz2",
                      "https://mirror.accum.se/mirror/wikimedia.org/other/wikibase/wikidatawiki/latest-truthy.nt.bz2",
                      "https://dumps.wikimedia.org/wikidatawiki/entities/latest-truthy.nt.bz2"]},
        ],
        "licence": "Wikidata : CC0 1.0 (en-tête du dump : cc:license publicdomain/zero/1.0 ; page Wikidata:Database_download) ; "
                   "tables enwiki (titres, redirections, lien page → élément Wikidata) : métadonnées de Wikipédia, "
                   "CC BY-SA 4.0 / GFDL, vérifié le 26 octobre 2026",
        "description": "Wikidata « truthy » en N-Triples bz2 (43,6 Go compressé, ~760 Go décompressé, jamais décompressé sur "
                       "disque) : les déclarations de meilleur rang (wdt:P…), libellés et alias dans toutes les langues ; "
                       "SANS les liens vers les articles Wikipédia (sitelinks), d'où les trois tables de Wikipédia anglais : "
                       "page (titre ↔ numéro de page), page_props (numéro de page → élément Wikidata, wikibase_item), "
                       "redirect (titre redirigé → titre cible). Matière du corrigé d'ingestion V2 (poc/jeux/wikidata_*.py).",
        "compte": "aucun",
    },
    "simplequestions": {
        "source": "http",
        "url": "https://www.dropbox.com/s/tohrsllcfy7rch4/SimpleQuestions_v2.tgz?dl=1",
        "fichier": "SimpleQuestions_v2.tgz",
        "decompresser": True,
        "licence": "CC BY 3.0 (fichier LICENSE de Facebook dans l'archive SimpleQuestions_v2.tgz, vérifié le 25 et le 26 "
                   "octobre 2026)",
        "description": "SimpleQuestions v2 (Bordes et al. 2015) : 108 442 questions à une relation (train 75 910, valid "
                       "10 845, test 21 687), chacune avec son triplet Freebase (sujet, relation, objet : des identifiants "
                       "/m/…, pas des libellés). L'archive (423 Mo) contient aussi les sous-graphes Freebase FB2M (0,9 Go) et "
                       "FB5M (2,4 Go), supprimés après extraction (`supprimer`) : il reste 15 Mo.",
        "compte": "lignes",
        "supprimer": ["freebase-FB*.txt"],
        "fichiers_comptes": ["annotated_fb_data_train.txt", "annotated_fb_data_valid.txt", "annotated_fb_data_test.txt"],
        "attendu": 108_442,
    },
}
