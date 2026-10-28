"""La passe de lecture : le lecteur appris prédit d'avance tous les candidats d'une source, dans UN processus sur la carte (PLAN §7.4).

À quoi ça sert : la règle `regles/lecteur_appris.py` tournait dans chacun des 12 ouvriers de l'ingestion avec sa propre copie du modèle sur
la carte (690 Mo chacune) : le 26 octobre 2026, la base Wikipédia-01 s'est arrêtée sur un `CUDA out of memory`. Ici, la lecture est sortie
de l'ingestion : des ouvriers sur le processeur refont, part par part, exactement le chemin de l'ingestion jusqu'à la règle
(`vers_takalaya.operations_du_document`, avec les mêmes groupes nominaux connus et les mêmes titres) et rendent les candidats que la règle
soumet (`lecteur.candidats`) ; le processus principal, seul à tenir le modèle sur la carte, les prédit par lots et écrit à côté de chaque
part `lecteur/partNNNN.jsonl.gz` (un sous-dossier : `part*.gz` dans le dossier même serait pris pour une part d'analyse) — une ligne par candidat : document (rang dans la part), phrase (rang dans le paragraphe), sujet, objet,
relation (la plus probable, avant seuil), confiance, et l'empreinte `cle`
(pour « aucune », la ligne courte : document, relation, confiance, empreinte) (`lecteur.cle_entree`) par laquelle la règle la retrouve.
Les seuils par relation du modèle (calés sur la validation pour une précision ≥ 90 %) vont dans `lecteur/seuils.json`, avec l'état de la passe.

Deux tours : les paragraphes se lisent phrase par phrase et `entites.ramener_references` se sert des faits déjà écrits par les règles sur
les phrases précédentes (« his father » → le père lu juste avant) ; un fait du lecteur peut donc changer les mots — et les candidats — de
la phrase suivante. Le tour 1 collecte les candidats avec un lecteur qui ne dit rien ; le tour 2 refait le chemin avec les prédictions du
tour 1 (seuils appliqués, comme à l'ingestion) et prédit les candidats nouveaux. Le nombre de candidats nouveaux du tour 2 est rapporté.
Le tour 2 ne refait que les documents où une prédiction du tour 1 peut changer les mots (`documents_a_relire`, audit d'optimisation n° 3,
28 octobre 2026) : un fait du lecteur n'atteint les mots que par `faits_avant` (`vers_takalaya._preparer` → `entites.ramener_parents`,
« his father » → le père écrit avant), et seulement s'il est accepté (au-dessus de son seuil). Un document dont aucune entrée lue pendant
`faits_avant` au tour 1 n'est acceptée se relit au tour 2 exactement comme au tour 1 : aucun candidat nouveau, il est sauté (ses candidats
demandés au tour 1 sont recomptés au tour 2, le rapport ne change pas). Sur 2wiki-contextes : 1 006 documents relus sur 54 957.

Exemple : `passe_lecteur.py --source 2wiki-contextes` → `data/analyse/2wiki-contextes/lecteur/part0000.jsonl.gz` … `part0511.jsonl.gz`, puis
`vers_takalaya.py --source 2wiki-contextes …` ingère avec ces prédictions. Reprenable : une part dont les deux tours sont notés dans
`lecteur/seuils.json` pour le même modèle (chemin, taille, date) et le même code d'ingestion (`empreinte_du_code`) n'est pas
refaite ; un autre modèle ou un autre code refait tout.
"""

from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing
import os
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex import analyse  # noqa: E402
from ingestion import vers_takalaya  # noqa: E402
import numpy as np  # noqa: E402

from ingestion.lecteur import CHEMIN_MODELE_DEFAUT, CLASSES, Lecteur, PetitLecteur, TablePlongements, cle_entree, masque_classes  # noqa: E402
from ingestion.regles import lecteur_appris  # noqa: E402
from ingestion.regles.lecteur_appris import DOSSIER_PREDICTIONS, FICHIER_SEUILS, PredictionsDuLecteur, chemin_predictions  # noqa: E402

DONNEES = RACINE_POC / "data"
TOURS = 2
_OUVRIER: dict = {"table": None, "lot": 1024}


def identite_du_modele(chemin: Path) -> dict:
    """Ce qui distingue un fichier de modèle d'un autre pour la reprise : chemin résolu, taille, date de modification."""
    st = chemin.stat()
    return {"chemin": str(chemin.resolve()), "taille": st.st_size, "mtime": int(st.st_mtime)}


def empreinte_du_code() -> str:
    """L'empreinte du code qui forme les candidats : tous les `.py` de `poc/ingestion/` et `poc/cortex/` (blake2b de leurs contenus).
    Une correction des entités change les mots avant les règles, donc les candidats et leurs empreintes : les prédictions d'avant ne se
    retrouvent plus (26 octobre 2026 : 430 parts sur 512 avec des candidats sans prédiction après le commit c443914). La reprise refait
    tout quand cette empreinte change."""
    import hashlib
    h = hashlib.blake2b(digest_size=8)
    for chemin in sorted(list((RACINE_POC / "ingestion").rglob("*.py")) + list((RACINE_POC / "cortex").rglob("*.py"))):
        h.update(str(chemin.relative_to(RACINE_POC)).encode())
        h.update(chemin.read_bytes())
    return h.hexdigest()


def lire_etat(dossier: Path) -> dict:
    """L'état de la passe (`<dossier des parts>/lecteur/seuils.json`) ou un état vide."""
    chemin = dossier / DOSSIER_PREDICTIONS / FICHIER_SEUILS
    return json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}


def ecrire_etat(dossier: Path, etat: dict) -> None:
    """Écrit l'état par un fichier temporaire renommé : un arrêt au milieu ne laisse pas un JSON coupé."""
    (dossier / DOSSIER_PREDICTIONS).mkdir(exist_ok=True)
    temporaire = dossier / DOSSIER_PREDICTIONS / (FICHIER_SEUILS + ".tmp")
    temporaire.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporaire, dossier / DOSSIER_PREDICTIONS / FICHIER_SEUILS)


# ── les ouvriers (processeur) ──

class CollecteParDocument(PredictionsDuLecteur):
    """`PredictionsDuLecteur` qui note en plus les empreintes des entrées lues pendant un appel à `faits_avant` (`dans_faits_avant` > 0).

    À quoi ça sert : savoir, au tour 1, quels documents le tour 2 doit refaire (`documents_a_relire`). Exemple : « He was the oldest son of
    Sackville Fox … His father died in 1760 » sous le titre « James Fox-Lane » : `ramener_parents` appelle `faits_avant` pour la seconde
    phrase, le lecteur y lit la première ; ses empreintes vont dans `cles_faits_avant`."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.dans_faits_avant = 0
        self.cles_faits_avant: set[str] = set()

    def lire(self, entrees: list) -> list[tuple[str, float]]:
        if self.dans_faits_avant:
            self.cles_faits_avant.update(cle_entree(e) for e in entrees)
        return super().lire(entrees)


def _observer_faits_avant(faits_avant):
    """`faits_avant` enveloppé : pendant l'appel, la collecte de l'ouvrier sait qu'elle est lue par `faits_avant` (`CollecteParDocument`).
    Posé dans `vers_takalaya._CONTEXTE_INGESTION["observer_faits_avant"]` par `_init_ouvrier` ; les résultats ne changent pas."""
    def observe(fin):
        collecte = _OUVRIER.get("collecte")
        if collecte is None:
            return faits_avant(fin)
        collecte.dans_faits_avant += 1
        try:
            return faits_avant(fin)
        finally:
            collecte.dans_faits_avant -= 1
    return observe


def _init_ouvrier(groupes_connus: set[str], chemin_modele: str, lot: int) -> None:
    """Un ouvrier de la passe : les règles inscrites et l'index des groupes, comme un ouvrier d'ingestion (`vers_takalaya._init_operations`) ;
    pour le petit modèle, sa table des mots (lue dans le fichier du modèle, sur le processeur) : l'ouvrier construit lui-même les tableaux
    d'entrée du réseau, le processus de la carte n'a plus que le passage dans le réseau à faire."""
    vers_takalaya._init_operations(groupes_connus)
    vers_takalaya._CONTEXTE_INGESTION["observer_faits_avant"] = _observer_faits_avant
    import torch
    torch.set_num_threads(1)
    sauve = torch.load(chemin_modele, map_location="cpu", weights_only=False, mmap=True)
    if sauve["genre"] == "petit":
        _OUVRIER["table"] = TablePlongements(sauve["table_mots"], np.zeros((len(sauve["table_mots"]), 1), np.float16))  # seuls les rangs servent ici
    _OUVRIER["lot"] = lot


def tableaux_par_lots(entrees: list, table: TablePlongements, lot: int) -> tuple[list[int], list[tuple]]:
    """Les entrées triées par longueur et coupées en lots de `lot`, chaque lot en tableaux (`PetitLecteur.tableaux`) avec ses masques de
    classes ; rend (l'ordre : le rang d'origine de chaque entrée dans l'ordre des lots, les lots). Trier évite de remplir un lot de phrases
    courtes jusqu'à la longueur de la plus longue phrase de la part."""
    ordre = sorted(range(len(entrees)), key=lambda i: len(entrees[i].mots))
    lots = []
    for debut in range(0, len(ordre), lot):
        morceau = [entrees[i] for i in ordre[debut:debut + lot]]
        lots.append((PetitLecteur.tableaux(morceau, table), np.stack([masque_classes(e.objet_date) for e in morceau])))
    return ordre, lots


def documents_de_la_part(part: Path, a_lire: list[int] | None):
    """Les documents d'une part, (rang, mots), tous ou seulement les rangs `a_lire` (triés) : les autres lignes sont sautées sans être
    décodées. Exemple : `documents_de_la_part(part0003.gz, [4, 17])` → (4, mots du document 4), (17, …) ; rend aussi, à la fin, le nombre de
    lignes lues (dernier élément : (nombre, None))."""
    if a_lire is None:
        n = 0
        for n, mots in enumerate(analyse.lire_analyse(part), 1):
            yield n - 1, mots
        yield n, None
        return
    voulus = set(a_lire)
    n = 0
    from cortex.parts_binaires import chemin_binaire_valide
    if chemin_binaire_valide(part) is not None:   # la forme binaire (cortex.parts_binaires) : les documents voulus, puis le nombre
        for n, mots in enumerate(analyse.lire_analyse(part), 1):
            if n - 1 in voulus:
                yield n - 1, mots
        yield n, None
        return
    with gzip.open(part, "rt", encoding="utf-8") as f:
        for n, ligne in enumerate(f, 1):
            if n - 1 in voulus:
                yield n - 1, analyse._decoder(ligne)
    yield n, None


def candidats_de_la_part(tache: tuple) -> tuple[str, int, list[tuple], int, int, tuple | None, dict, list[int]]:
    """Les candidats nouveaux d'une part, dans un ouvrier.

    À quoi ça sert : rendre au processus de la carte ce qu'il doit prédire, sans rien oublier de ce que la règle demandera à l'ingestion.
    Exemple : (`…/part0003.gz`, ses 107 titres, tour 1) → (`…/part0003.gz`, 1, [(0, 0, "pervert", "jonathan yudis", "3f1c…", Entree), …],
    107 documents, 2 315 candidats demandés).
    Ce qu'elle fait : impose à la règle une source de prédictions qui note ce qui lui manque (`PredictionsDuLecteur(noter_manquantes=True)`) :
    vide au tour 1, les prédictions du tour 1 (seuils appliqués) au tour 2 ; passe chaque document par `operations_du_document` (au tour 2,
    seulement les rangs donnés par la tâche, `documents_a_relire` ; tous si la tâche n'en donne pas) ; rend les candidats notés, dédoublonnés
    par empreinte dans la part, avec le rang du document ; pour le petit modèle, les tableaux par lots (`tableaux_par_lots`) au lieu des
    entrées ; et, pour le tour suivant, les empreintes lues pendant `faits_avant` par document ({rang: [empreintes]}) et les candidats
    demandés par document.
    """
    part, titres_part, tour = tache[:3]
    a_lire = tache[3] if len(tache) > 3 else None
    connues = PredictionsDuLecteur.lire_fichier(chemin_predictions(part)) if tour > 1 else {}
    seuils = lecteur_appris.seuils_du_dossier(Path(part).parent) or {} if tour > 1 else {}
    collecte = CollecteParDocument(connues, seuils, noter_manquantes=True)
    lecteur_appris.forcer_lecteur(collecte)
    _OUVRIER["collecte"] = collecte
    c = vers_takalaya._CONTEXTE_INGESTION
    nouvelles: list[tuple] = []
    cles_faits_avant: dict[int, list[str]] = {}
    demandes_par_document: list[int] = []
    n_docs = 0
    for n, mots in documents_de_la_part(Path(part), a_lire):
        if mots is None:
            n_docs = n
            break
        titre = titres_part[n] if n < len(titres_part) else None
        avant = collecte.trouves + collecte.manquants
        vers_takalaya.operations_sures(mots, titre, c["groupes_connus"], c["lg_max"])   # un document qui plante ne fige plus la passe
        demandes_par_document.append(collecte.trouves + collecte.manquants - avant)
        if collecte.cles_faits_avant:
            cles_faits_avant[n] = sorted(collecte.cles_faits_avant)
            collecte.cles_faits_avant.clear()
        for cle, e in collecte.manquantes.items():
            nouvelles.append((n, e.infos["phrase"], e.infos["sujet"], e.infos["objet"], cle, e))
            collecte.par_cle[cle] = ("aucune", 0.0)   # vue : pas une seconde fois dans la part
        collecte.manquantes.clear()
    _OUVRIER["collecte"] = None
    lots = None
    if _OUVRIER["table"] is not None and nouvelles:
        ordre, paquets = tableaux_par_lots([x[5] for x in nouvelles], _OUVRIER["table"], _OUVRIER["lot"])
        nouvelles = [nouvelles[i][:5] for i in ordre]
        lots = paquets
    return part, tour, nouvelles, n_docs, collecte.trouves + collecte.manquants, lots, cles_faits_avant, demandes_par_document


def documents_a_relire(cles_faits_avant: dict[int, list[str]], acceptees: set[str]) -> list[int]:
    """Les documents que le tour suivant doit refaire : ceux dont une entrée lue pendant `faits_avant` a une prédiction acceptée.

    À quoi ça sert : le reste se relirait mot pour mot comme au tour précédent — le lecteur ne touche les mots que par `faits_avant`, et une
    prédiction refusée (« aucune », ou sous le seuil) rend à la règle la même chose qu'au tour 1 (rien) : ni ses mots ni ses candidats ne
    changent. Exemple : ({3: ["a1"], 9: ["b2", "c3"]}, {"c3"}) → [9]."""
    return sorted(n for n, cles in cles_faits_avant.items() if any(k in acceptees for k in cles))


# ── le processus de la carte ──

def predire_et_ecrire(lecteur: Lecteur, part: str, tour: int, nouvelles: list[tuple], lot: int, lots: list | None = None,
                      seuils: dict[str, float] | None = None, acceptees: set[str] | None = None) -> tuple[int, float]:
    """Prédit les candidats d'une part et les écrit dans son fichier (créé au tour 1, complété au tour 2) ; rend (lignes, secondes de calcul).
    `lots` : les tableaux déjà construits par l'ouvrier (petit modèle), dans l'ordre de `nouvelles` ; sinon les `Entree` (6ᵉ champ).
    `acceptees` (avec `seuils`) : y ajoute les empreintes dont la prédiction écrite passe son seuil — la même décision que
    `PredictionsDuLecteur.lire` sur la valeur relue du fichier (la confiance arrondie comme elle est écrite)."""
    t0 = time.time()
    if not nouvelles:
        probabilites = None
    elif lots is not None:
        probabilites = np.concatenate([lecteur.probabilites_des_tableaux(t, m, lot) for t, m in lots])
    else:
        probabilites = lecteur.probabilites([x[5] for x in nouvelles], lot)
    duree = time.time() - t0
    lignes = []
    for i, (document, phrase, sujet, objet, cle, *_) in enumerate(nouvelles):
        k = int(probabilites[i].argmax())
        if CLASSES[k] == "aucune":   # 72 % des candidats sur Wikipédia : la ligne courte (33 → ~20 Mo par part)
            lignes.append(json.dumps({"document": document, "relation": "aucune", "confiance": round(float(probabilites[i, k]), 2),
                                      "cle": cle}))
            continue
        confiance = round(float(probabilites[i, k]), 4)
        lignes.append(json.dumps({"document": document, "phrase": phrase, "sujet": sujet, "objet": objet, "relation": CLASSES[k],
                                  "confiance": confiance, "cle": cle}, ensure_ascii=False))
        if acceptees is not None and confiance >= (seuils or {}).get(CLASSES[k], 2.0):
            acceptees.add(cle)
    fichier = chemin_predictions(part)
    temporaire = fichier.with_name(fichier.name + ".tmp")
    anciennes = []
    if tour > 1 and fichier.exists():
        with gzip.open(fichier, "rt", encoding="utf-8") as f:
            anciennes = [ligne.rstrip("\n") for ligne in f]
    with gzip.open(temporaire, "wt", encoding="utf-8", compresslevel=3) as f:
        for ligne in anciennes + lignes:
            f.write(ligne + "\n")
    os.replace(temporaire, fichier)
    return len(lignes), duree


def passe(source: str, chemin_modele: Path, processus: int, parts_max: int | None = None, parts_debut: int = 0, tours: int = TOURS,
          lot: int = 1024, refaire: bool = False) -> dict:
    """La passe entière sur une source ; rend le rapport (débits, candidats par tour)."""
    spec = vers_takalaya.SOURCES[source]
    dossier = DONNEES / "analyse" / source
    titres_tous = (DONNEES / "corpus" / f"{source}.titres.txt").read_text(encoding="utf-8").split("\n")
    parts = vers_takalaya.parts_a_lire(dossier, parts_max, parts_debut)
    identite = identite_du_modele(chemin_modele)
    etat = lire_etat(dossier)
    code = empreinte_du_code()
    if refaire or etat.get("modele") != identite or etat.get("code") != code:
        etat = {"modele": identite, "code": code, "seuils": {}, "parts": {}}
    t_debut = time.time()
    # les groupes nominaux connus et les documents par part : la même passe 1 que l'ingestion, sur les mêmes parts
    comptes = vers_takalaya.comptes_par_part(dossier, processus) if parts_debut else []
    decalage = sum(comptes[:parts_debut])
    groupes, documents_par_part, _ = vers_takalaya.compter_groupes_parallele(dossier, spec["seuil_groupe"], processus, parts_max, parts_debut)
    t_groupes = time.time() - t_debut
    titres = titres_tous[decalage:]
    titres_de: dict[str, list] = {}
    debut = 0
    for part, n in zip(parts, documents_par_part):
        titres_de[str(part)] = titres[debut:debut + n]
        debut += n
    rapport: dict = {"source": source, "parts": len(parts), "processus": processus, "groupes_s": round(t_groupes, 1), "tours": []}
    contexte = multiprocessing.get_context("fork")
    with contexte.Pool(processus, initializer=_init_ouvrier, initargs=(groupes, str(chemin_modele), lot)) as pool:
        # le modèle se charge APRÈS la création des ouvriers : aucun d'eux n'hérite d'un contexte CUDA
        lecteur = Lecteur.charger(chemin_modele)
        etat["seuils"] = {r: float(v) for r, v in lecteur.seuils.items()}
        etat["genre"] = lecteur.genre
        ecrire_etat(dossier, etat)
        a_relire: dict[str, tuple[list[int], int]] = {}   # part → (documents à refaire au tour suivant, candidats demandés par les autres)
        for tour in range(1, tours + 1):
            a_faire = [str(p) for p in parts if etat["parts"].get(p.name.removesuffix(".gz"), 0) < tour]
            t0 = time.time()
            documents = demandes = lignes = 0
            calcul = 0.0
            phrases: set = set()
            relus = sautes = 0
            taches = [(p, titres_de[p], tour, a_relire[p][0]) if p in a_relire else (p, titres_de[p], tour) for p in a_faire]
            suivant: dict[str, tuple[list[int], int]] = {}
            for part, _, nouvelles, n_docs, n_demandes, lots, cles_fa, demandes_doc in pool.imap(candidats_de_la_part, taches):
                acceptees: set[str] | None = set() if tour < tours else None
                n_lignes, duree = predire_et_ecrire(lecteur, part, tour, nouvelles, lot, lots, etat["seuils"], acceptees)
                if part in a_relire:   # les documents sautés auraient demandé les mêmes candidats qu'au tour d'avant
                    n_demandes += a_relire[part][1]
                    relus += len(a_relire[part][0])
                    sautes += n_docs - len(a_relire[part][0])
                else:
                    relus += n_docs
                if acceptees is not None and tour == 1:
                    # après le tour 1 seulement : à un tour 3, il faudrait toutes les prédictions acceptées des tours d'avant ; tout y est relu
                    garder = documents_a_relire(cles_fa, acceptees)
                    indices = set(garder)
                    suivant[part] = (garder, sum(d for n, d in enumerate(demandes_doc) if n not in indices))
                documents += n_docs
                demandes += n_demandes
                lignes += n_lignes
                calcul += duree
                phrases.update((part, x[0], x[1]) for x in nouvelles)
                etat["parts"][Path(part).name.removesuffix(".gz")] = tour
                ecrire_etat(dossier, etat)
            a_relire = suivant
            duree_tour = time.time() - t0
            print(f"  tour {tour} : {relus:,} documents passés par les règles, {sautes:,} sautés (aucune prédiction acceptée lue par faits_avant)",
                  file=sys.stderr)
            ligne = {"tour": tour, "parts": len(a_faire), "documents": documents, "documents_relus": relus, "candidats_demandes": demandes,
                     "candidats_nouveaux": lignes, "phrases_nouvelles": len(phrases), "duree_s": round(duree_tour, 1),
                     "calcul_carte_s": round(calcul, 1),
                     "parts_par_min": round(len(a_faire) / max(duree_tour, 1e-9) * 60, 1),
                     "candidats_par_s": round(lignes / max(duree_tour, 1e-9)),
                     "candidats_par_s_carte": round(lignes / max(calcul, 1e-9))}
            rapport["tours"].append(ligne)
            print(f"  tour {tour} : {len(a_faire)} parts, {documents:,} documents, {lignes:,} candidats nouveaux "
                  f"({len(phrases):,} phrases) sur {demandes:,} demandés, {duree_tour:.0f} s ({ligne['parts_par_min']} parts/min, "
                  f"{ligne['candidats_par_s']:,} candidats/s ; carte {calcul:.1f} s, {ligne['candidats_par_s_carte']:,} candidats/s)",
                  file=sys.stderr)
    rapport["duree_totale_s"] = round(time.time() - t_debut, 1)
    etat["rapport"] = rapport
    ecrire_etat(dossier, etat)
    return rapport


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--source", required=True, choices=list(vers_takalaya.SOURCES))
    p.add_argument("--modele", type=Path, default=Path(os.environ.get("CORTEX_LECTEUR", CHEMIN_MODELE_DEFAUT)))
    p.add_argument("--processus", type=int, default=7, help="ouvriers sur le processeur (défaut 7 : 8 processus avec celui de la carte)")
    p.add_argument("--parts-max", type=int, default=None)
    p.add_argument("--parts-debut", type=int, default=0)
    p.add_argument("--tours", type=int, default=TOURS)
    p.add_argument("--lot", type=int, default=1024)
    p.add_argument("--refaire", action="store_true", help="refaire toutes les parts même si l'état dit qu'elles sont faites")
    args = p.parse_args(argv)
    if os.environ.get("CORTEX_SANS_LECTEUR"):
        raise SystemExit("CORTEX_SANS_LECTEUR est posé : la règle n'est pas inscrite, la passe ne collecterait rien")
    rapport = passe(args.source, args.modele, args.processus, args.parts_max, args.parts_debut, args.tours, args.lot, args.refaire)
    print(json.dumps(rapport, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
