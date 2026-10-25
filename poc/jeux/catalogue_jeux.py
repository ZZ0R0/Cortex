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
`fichiers_comptes` ; « jsonl » compte les lignes des fichiers `.jsonl`.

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
}
