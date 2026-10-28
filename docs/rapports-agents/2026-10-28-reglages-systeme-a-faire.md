# Réglages du système, du matériel et dépendances à valider par l'utilisateur (28 octobre 2026)

Tenu par l'agent des correctifs du second audit d'optimisation (`docs/rapports-agents/2026-10-28-plan1-correctifs-audit-2.md`). Source des
chiffres : `docs/rapports-agents/2026-10-28-plan1-audit-optimisation-2.md` (« l'audit », numéros §n) et mes propres mesures (notées
« mesuré ici »). **Aucun de ces réglages n'a été fait** : chacun demande les droits d'administrateur, un redémarrage, ou l'ajout d'une
dépendance, ce que la décision de l'utilisateur réserve à l'utilisateur.

Chaque entrée dit : ce que c'est, le gain (mesuré ou estimé, avec d'où vient le chiffre), la commande exacte, le risque, et s'il faut
redémarrer.

## 1. Dépendances Python à ajouter (accord de l'utilisateur)

### 1.1 `pytest-xdist` — la suite de tests sur plusieurs processus

- **Ce que c'est** : une extension de pytest qui répartit les tests sur N processus (`-n 8`).
- **Gain** : la suite de `poc/` prend 30 à 44 s sur un processus (mesuré ici : 474 passés en 30,0 s, puis 488 passés en 31,0 à 43,6 s
  selon la charge ; l'audit §1.10 : 34,2 s). Avec 8 processus : ~10 s [estimé par l'audit : le test le plus long, `test_boucle_d_inference`, fait 5,3 s, plus ~3 s
  d'import par processus].
- **Commande** : `cd /home/zyx/Documents/Cortex && .venv/bin/pip install pytest-xdist && echo pytest-xdist >> requirements.txt`, puis
  `cd poc && ../.venv/bin/python -m pytest tests -q -n 8`.
- **Risque** : des tests qui écriraient le même fichier temporaire en même temps ; à vérifier par une première course complète.
- **Redémarrage** : non.

### 1.2 `orjson` — lecture et écriture JSON plus rapides

- **Ce que c'est** : une bibliothèque JSON écrite en Rust, appelée à la place du module `json` de Python.
- **Gain** [mesuré par l'audit §1.12, bibliothèque hors du `.venv`] : `json.loads` d'une ligne du jeu V2 41 µs → 15 µs ; les graphies de
  2wiki-tout (57 Mo) 1,13 s → 0,56 s, objets égaux ; `dev.json` de 2Wiki 0,42 → 0,32 s. Aucun programme mesuré n'est borné par le JSON :
  de l'ordre d'une seconde par processus.
- **Commande** : `.venv/bin/pip install orjson && echo orjson >> requirements.txt`, puis remplacer `json.loads` par `orjson.loads` dans les
  lecteurs de gros fichiers (graphies, jeux V2). Attention : `orjson.dumps` rend des octets et n'a pas `indent=2` libre ni
  `ensure_ascii=False` (il écrit toujours l'UTF-8) : les fichiers écrits changeraient d'octets ; ne l'employer qu'en lecture.
- **Risque** : nul en lecture (objets égaux, vérifié par l'audit).
- **Redémarrage** : non.

### 1.3 `isal` — décompression gzip deux fois plus rapide

- **Ce que c'est** : une bibliothèque de compression d'Intel, qui lit les mêmes fichiers `.gz` que le module `gzip`.
- **Gain** [mesuré par l'audit §1.12] : décompresser `wikipedia/part0000.gz` 1,05 s → 0,53 s, octets identiques. **Mesuré ici, après la
  correction du `Mot`** (bibliothèque de l'audit, hors du `.venv`, substituée à `gzip` dans `analyse.lire_analyse`, cœur 79 fixé, 3 paires
  alternées) : relire la part 7,63 / 7,24 / 7,10 s → 6,48 / 6,44 / 6,34 s (−12 %), mêmes 6 032 951 mots. Sur une campagne Wikipédia de 4
  relectures : 512 × 4 × 0,9 s ≈ 30 min de processeur de moins [estimé].
- **Commande** : `.venv/bin/pip install isal && echo isal >> requirements.txt`, puis dans `poc/cortex/analyse.py::lire_analyse`
  `from isal import igzip` et `igzip.open(chemin, "rt", encoding="utf-8")` à la place de `gzip.open`.
- **Risque** : nul (mêmes octets).
- **Redémarrage** : non.

## 2. PyPy pour les ouvriers de la passe C (à lancer par l'utilisateur)

- **Ce que c'est** : un autre interpréteur Python, avec un compilateur à la volée ; les ouvriers de la passe C (règles d'ingestion,
  `operations_sures`) ne font que du Python pur.
- **Gain** : inconnu, non mesuré. Le lancement du binaire téléchargé a été refusé par le système de permissions pendant l'audit ; je ne le
  contourne pas.
- **Commande** (banc prêt dans le dossier de l'audit) :
  `taskset -c 36 /tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/opti2/pypy-dl/pypy3.11-v7.3.20-linux64/bin/pypy3 /tmp/claude-1000/-home-zyx-Documents-Cortex/32c65e38-b719-4b9b-bcf5-7ed4ac9b71c5/scratchpad/opti2/pypy/ops_bench.py wikidata-test 0,10 300`
  puis comparer `operations_s_tours_1_2_3` et `empreinte` à la ligne CPython (246 articles en 9,2–10,3 s sur un cœur, ~27 articles/s).
- **Risque** : nul tant que c'est un banc ; adopter PyPy demanderait un second environnement (`.venv-pypy`).
- **Redémarrage** : non.

## 3. Réglages du système (droits d'administrateur)

### 3.1 `numactl`

- **Ce que c'est** : l'outil qui lance un programme fixé à un nœud NUMA (un des deux processeurs et sa mémoire). Le module
  `poc/cortex/execution.py` fait la même chose depuis Python sans droits (voir le rapport des correctifs) : `numactl` n'est utile que pour
  des programmes qui ne passent pas par ce module.
- **Gain** : la mémoire distante coûte +27 à +34 % sur les lectures de takalaya (audit §1.3) ; ~10 à 15 % sur l'écrivain [estimé].
- **Commande** : `sudo apt install numactl`, puis par exemple `numactl --cpunodebind=1 --membind=1 .venv/bin/python …`.
- **Risque** : nul. **Redémarrage** : non.

### 3.2 `kernel.numa_balancing = 0`

- **Ce que c'est** : le noyau déplace les pages vers le nœud qui les lit (340 M pages déplacées en 4 jours, 3,06 × 10⁹ fautes de repérage,
  audit §1.3). Une fois les processus longs fixés à un nœud, ce travail est inutile.
- **Gain** : non mesuré ; c'est le coût des fautes de repérage. À ne faire qu'après que les processus longs passent par
  `poc/cortex/execution.py` : sinon le réglage perd son utilité.
- **Commande** : `sudo sysctl kernel.numa_balancing=0` (temporaire) ; permanent : `echo kernel.numa_balancing=0 | sudo tee
  /etc/sysctl.d/90-numa.conf`.
- **Risque** : les processus non fixés gardent leurs pages distantes. **Redémarrage** : non.

### 3.3 `vm.swappiness = 10`

- **Ce que c'est** : la tendance du noyau à envoyer des pages en swap (60 aujourd'hui). 18 Go étaient en swap pendant l'audit.
- **Gain** : pas de chiffre : les arrêts dus à la mémoire totalisent 280 s en 4 jours (`/proc/pressure/memory`, audit §3.4). C'est une
  protection pour les pics (la nuit 48 Go, `save`).
- **Commande** : `sudo sysctl vm.swappiness=10` ; permanent : `echo vm.swappiness=10 | sudo tee /etc/sysctl.d/90-swap.conf`.
- **Risque** : un processus qui dépasse la mémoire est tué plus tôt au lieu de ralentir. **Redémarrage** : non.

### 3.4 Le swap sur `sdb`

- **Ce que c'est** : le swap est sur `sdc3`, le disque des données (SATA). `sdb` (SSD HPE de 447 Go) est vide.
- **Gain** : pas de chiffre aujourd'hui ; le swap ne partagerait plus le lien SATA des données pendant un pic.
- **Commande** (efface `sdb`) : `sudo mkswap /dev/sdb1 && sudo swapon -p 10 /dev/sdb1`, puis la ligne `/dev/sdb1 none swap sw,pri=10 0 0`
  dans `/etc/fstab` (après avoir créé la partition). **Ne pas toucher `sda`** (un autre système).
- **Risque** : se tromper de disque. **Redémarrage** : non.

### 3.5 `sdb` comme disque des bases de Wikipédia lues en archive

- **Ce que c'est** : les 22 bases de Wikipédia (~107 Go, plus que les 62 Go de mémoire) seront lues par l'archive mmap, donc par pages au
  hasard sur le disque ; les mettre sur `sdb` évite de gêner `sdc` (décision de l'utilisateur, déjà notée par le premier audit).
- **Commande** : `sudo mkfs.ext4 /dev/sdb1 && sudo mkdir /mnt/bases && sudo mount /dev/sdb1 /mnt/bases && sudo chown zyx: /mnt/bases`
  (+ `/etc/fstab`), puis écrire les bases par `--sortie /mnt/bases/…`.
- **Risque** : à combiner avec 3.4 (partager `sdb` en deux partitions). **Redémarrage** : non.

## 4. Matériel et microprogramme

### 4.1 BIOS HPE « Static High Performance »

- **Ce que c'est** : le réglage « Power Regulator » du BIOS fixe la politique de fréquence des deux Xeon (aucun pilote cpufreq : le
  microprogramme décide). Le turbo marche déjà (2,4 à 3,07 GHz sous charge, audit §3.3).
- **Gain** : 0 à 5 % [estimé par l'audit].
- **Commande** : au démarrage, F9 → System Configuration → BIOS/Platform Configuration (RBSU) → Power and Performance Options → Power
  Regulator → Static High Performance Mode (chemin des menus d'après la documentation HPE des Gen10, non vérifié sur cette machine :
  sur les Gen10, le « Workload Profile » doit être à « Custom » ou « General Throughput Compute » pour que ce réglage soit modifiable).
- **Risque** : consommation et chaleur plus élevées. **Redémarrage** : OUI.

### 4.2 Limite de puissance de la carte à 350 W — NE PAS FAIRE

- Mesuré par l'audit §3.1 : la carte tourne à 234–249 W sur 300 W permis ; 0,29 s de bridage en 4 jours. Rien à gagner aujourd'hui.

## 5. takalaya

### 5.1 jemalloc dans takalaya (`tikv-jemallocator`)

- **Ce que c'est** : l'autre moyen d'employer jemalloc (l'allocateur de mémoire mesuré plus rapide sur `load` / `save`), compilé dans le
  module au lieu d'être chargé par `LD_PRELOAD`. Ajoute une dépendance au `Cargo.toml` de takalaya : dans le périmètre de l'agent
  d'optimisation de takalaya et de l'accord de l'utilisateur. Le lanceur `poc/lancer.sh` donne le même effet sans rien changer à takalaya.

## 6. Réglage de jemalloc (variable d'environnement, pas une dépendance) — à décider

- **Ce que c'est** : sous jemalloc (posé par `poc/lancer.sh`), le pic de mémoire du principal de l'ingestion de 2wiki-contextes monte de
  1 099 à 1 345 Mo (+22 %, mesuré ici) : jemalloc garde la mémoire libérée plus longtemps avant de la rendre au système. Sur Wikipédia, où
  la mémoire du principal est la limite (~1 Go par part), ce surplus compte.
- **Commande** (si la marge manque) : `MALLOC_CONF=background_thread:true,dirty_decay_ms:1000 poc/lancer.sh …` (rend la mémoire au bout
  d'une seconde) ; ou `poc/lancer.sh --sans-jemalloc …` pour l'ingestion de Wikipédia.
- **Gain / risque** : non mesuré ; aucun effet sur les octets (la base reste identique, vérifié par `cmp` sous jemalloc).
- **Redémarrage** : non.

## 7. NUMA et l'archive mmap — à savoir avant de fixer les nœuds

- `Archive.open` lit les pages du cache de fichiers du noyau. Ces pages sont rangées sur le nœud du processus qui a lu le fichier le
  premier ; `set_mempolicy` (et `numactl --membind`) ne déplace pas des pages déjà en cache. Pour qu'une archive soit locale à un nœud, il
  faut que le cache soit vidé (`sudo sh -c 'echo 1 > /proc/sys/vm/drop_caches'`, droits administrateur, ralentit tout le monde le temps de
  relire) puis que le premier lecteur tourne sur ce nœud. Non fait ; non mesuré.
