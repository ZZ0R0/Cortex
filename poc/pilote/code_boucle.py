"""Le pilote sur le code en boucle fermée (PLAN-REFLEXION §11) : il agit dans l'environnement réel de la réflexion, `lancer_tests` juge.

Lancement : `cd poc && ../.venv/bin/python -m pilote.code_boucle --modele data/modeles/pilote-code-2m.pt --splits dev,test`
(processeur, `--processus` ouvriers ; chaque ouvrier charge le réseau sur le processeur, un fil de calcul).

À quoi ça sert : l'imitation dit si le réseau refait le choix du solveur quand il est placé dans l'état du solveur. La boucle fermée dit
s'il RÉSOUT la tâche quand il est seul : chaque action vient de lui, l'état suivant vient de ce qu'il a fait (ses erreurs comprises).

**Un pas** : l'environnement rend la fenêtre et le masque (`observer`) ; `Etat` en fait des éléments ; le `Constructeur` dit les sortes
permises ; le réseau choisit la sorte, puis chaque décision de l'action parmi les candidats (glouton : le plus haut score) ; l'action
écrite est exécutée (`agir`) ; son retour est un fait de la tâche, que la fenêtre suivante montre. La tâche finit quand le pilote rend la
racine, ou quand les bornes de l'environnement sont atteintes (80 pas par cadre, 1 500 en tout : au-delà, seuls `rendre` et `rembobiner`
restent permis).

**Le juge** : après la fin, les vérifications de la racine sont relancées sur le code tel que la version le rend (le contrôle du but,
la compilation, pytest sur les fichiers de test de la tâche) — indépendamment de ce que le pilote a dit en rendant. Une tâche est
RÉUSSIE quand elles passent toutes, comme pour le solveur (dont la réussite est 1 457 / 1 461 sur le jeu).

**Ce qui est compté** par tâche : réussie, verdict rendu par le pilote, pas, profondeur, éléments et jetons de la fenêtre (au plus),
actions hors du masque de l'environnement (`solveurs.dans_le_masque` : 0 attendu, par construction), actions refusées (« erreur »),
`lancer_tests` en échec (les erreurs du pilote lui-même) et s'il a réussi après, impasses (bornes atteintes sans rendre), coût d'un pas
par morceau (fenêtre et masque de l'environnement, état du pilote, réseau, exécution).
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import pickle
import statistics
import time
import zlib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from pilote import code_gel

RACINE_POC = code_gel.RACINE_POC
MESURES = RACINE_POC / "data" / "mesures"
_ETAT: dict = {}


def charger_reseau(chemin: Path, appareil: str = "cpu"):
    import torch
    from pilote.code_modele import PiloteCode
    d = torch.load(chemin, map_location=appareil, weights_only=False)
    if d["config"].get("graphe"):                       # l'encodeur par propagation (PLAN-FUSION F2, `code_graphe.py`)
        from pilote.code_graphe import PiloteGraphe
        r = PiloteGraphe(**d["config"])
    else:
        r = PiloteCode(**d["config"])
    r.load_state_dict(d["état"])
    r.eval()
    r.traits = frozenset(d.get("traits", []))          # les traits de l'état vus à l'imitation (`code_etat.TRAITS`)
    r.demonstrations = d.get("démonstrations")
    return r.to(appareil)


class Pilote:
    """Le réseau et ce qu'il lui faut pour décider dans un environnement : le vocabulaire, les jetons. `rapide` : l'inférence pas à pas
    de `code_rapide.py` (décodeur à clés gardées, plongements des lignes gardés) au lieu de `PiloteCode.scorer` — « numpy » (par défaut :
    les mêmes poids en numpy, moins cher par appel), « torch » (les mêmes opérations que le modèle), ou rien (l'ancienne voie) ; mêmes
    choix aux arrondis près (PLAN-REFLEXION §15)."""

    # un a priori ajouté au score du réseau à certaines décisions (`code_tuteurs.PrioriOuModifier.ajuster(constructeur, décision, scores)`) ;
    # rien par défaut : les choix sont ceux du réseau seul
    ajuster = None

    def __init__(self, reseau, vocabulaire, jetons, rapide: str | bool | None = "numpy", alphabet: dict | None = None, tok=None):
        self.r, self.v, self.j = reseau, vocabulaire, jetons
        self.traits = getattr(reseau, "traits", frozenset())
        self.alphabet, self.tok = alphabet, tok
        self.rapide = None
        self.graphe = "graphe" in self.traits or bool(getattr(reseau, "config", {}).get("graphe"))
        if self.graphe:                                 # l'encodeur par propagation : numpy (défaut), torch (« complet »), ou torch avec le
            from pilote.code_graphe import RapideGraphe, RapideGrapheNumpy   # cache des vecteurs (« incremental » : plus lent, rapport F2 §2.5)
            self.rapide = RapideGrapheNumpy(reseau) if rapide == "numpy" else RapideGraphe(reseau, incremental=(rapide == "incremental"))
        elif rapide:
            from pilote.code_rapide import Rapide, RapideNumpy
            self.rapide = Rapide(reseau) if rapide == "torch" else RapideNumpy(reseau)

    def etat_de(self, env, obs: dict):
        """L'état du pas (`Etat` ; `EtatGraphe` avec le trait `graphe` ; `EtatDemande` pour les commits, `code_commits_boucle.PiloteCommits`)."""
        from pilote.code_graphe import etat_de
        return etat_de(env, obs, self.v, self.j, self.traits)

    def constructeur_de(self, env, etat):
        """La grammaire des actions pour ce modèle : `ConstructeurTypee` avec le trait `typee` (et la tête texte si l'alphabet est là),
        `Constructeur` sinon (`code_demonstrations.constructeur_de`)."""
        from pilote.code_demonstrations import constructeur_de
        return constructeur_de(env, etat, self.traits, self.alphabet, self.tok)

    def agir(self, env, obs: dict, couts: dict) -> tuple[str | None, dict]:
        """Une action choisie par le réseau dans l'état de `obs` ; rend (texte de l'action ou rien s'il n'y a aucune sorte permise,
        trace : sorte, décisions, nombre de candidats)."""
        if self.rapide is not None:
            return self.agir_rapide(env, obs, couts)
        import torch
        from pilote.code_etat import K
        t0 = time.perf_counter()
        etat = self.etat_de(env, obs)
        c = self.constructeur_de(env, etat)
        sortes = c.sortes_permises()
        t1 = time.perf_counter()
        couts["état"] += t1 - t0
        if not sortes:
            return None, {"sortes": []}
        lignes = torch.as_tensor(np.array(etat.lignes(), dtype=np.int64))
        H, _ = self.r.preparer(lignes, torch.zeros((0, lignes.shape[1]), dtype=torch.long))
        vide = H.new_zeros((0, self.r.d))
        cands = torch.tensor([[-1, self.v.id(f"sorte:{s}"), 0, -1] for s in sortes])
        scores, V = self.r.scorer(H, vide, [K["sorte"]], [0], [], cands)
        i = int(torch.argmax(scores))
        sorte = sortes[i]
        decisions, contextes, precedents = [K["sorte"]], [0], [V[i]]
        c.commencer(sorte)
        trace = {"sorte": sorte, "sortes": len(sortes), "décisions": []}
        reseau = 0.0
        while (d := c.decision()) is not None:
            t2 = time.perf_counter()
            hors, lignes_hors = [], []
            rangees = []
            for x in d.candidats:
                h = -1
                ligne = x.hors(etat)
                if ligne is not None:
                    h = len(lignes_hors)
                    lignes_hors.append(ligne)
                rangees.append([x.element, self.v.id(x.symbole), x.rang, h])
            couts["état"] += time.perf_counter() - t2
            t3 = time.perf_counter()
            Hh = self.r.hors(self.r.lignes(torch.as_tensor(np.array(lignes_hors, dtype=np.int64)))) if lignes_hors else vide
            decisions.append(K[d.sorte])
            contextes.append(self.v.id(d.contexte))
            if len(rangees) == 1:                 # un seul candidat : le choix est forcé, seul son vecteur sert à la suite
                V = self.r.vecteurs_des_candidats(H, Hh, torch.zeros(1, dtype=torch.long), torch.tensor(rangees))
                i = 0
                trace["forcées"] = trace.get("forcées", 0) + 1
            else:
                scores, V = self.r.scorer(H, Hh, decisions, contextes, precedents, torch.tensor(rangees))
                i = int(torch.argmax(scores))
            reseau += time.perf_counter() - t3
            precedents.append(V[premier_de_meme_cle(d, i)])
            trace["décisions"].append((d.sorte, len(d.candidats)))
            c.choisir(i)
        texte = c.texte()
        return texte, trace

    def agir_rapide(self, env, obs: dict, couts: dict, choisir=None) -> tuple[str | None, dict]:
        """`agir` par l'inférence pas à pas (`code_rapide.Pas`). `choisir(scores) -> indice` remplace l'argmax (le renforcement tire
        les choix) ; la trace garde alors, pour chaque décision à plusieurs candidats, ses candidats et l'indice choisi (de quoi refaire
        la perte du pas en lot, `code_entrainer.assembler`)."""
        from pilote.code_etat import K
        t0 = time.perf_counter()
        etat = self.etat_de(env, obs)
        c = self.constructeur_de(env, etat)
        sortes = c.sortes_permises()
        t1 = time.perf_counter()
        couts["état"] += t1 - t0
        if not sortes:
            return None, {"sortes": []}
        lignes = np.array(etat.lignes(), dtype=np.int32)
        if self.graphe:
            if env.etape < getattr(self, "_etape_vue", 0):          # un retour arrière : les vecteurs des nœuds de l'étape jetée
                self.rapide.rembobiner(env.etape)
            self._etape_vue = env.etape
            pas = self.rapide.pas(lignes, etat, env.etape)
        else:
            pas = self.rapide.pas(lignes)
        pas.ajouter(K["sorte"], 0, None)
        cands = np.array([[-1, self.v.id(f"sorte:{s}"), 0, -1] for s in sortes], dtype=np.int64)
        scores, V = pas.scorer(cands)
        i = int(np.argmax(np.asarray(scores))) if choisir is None else choisir(scores)
        sorte = sortes[i]
        trace = {"sorte": sorte, "sortes": len(sortes), "décisions": [], "texte": []}
        if choisir is not None:
            trace["lignes"] = lignes
            trace["choix"] = [(K["sorte"], 0, cands.astype(np.int32), i)]
            trace["hors"] = []
        precedent = V[i]
        c.commencer(sorte)
        while True:
            t2 = time.perf_counter()               # les listes de candidats du constructeur comptent dans l'état du pilote
            d = c.decision()
            if d is None:
                couts["état"] += time.perf_counter() - t2
                break
            lignes_hors = []
            rangees = []
            for x in d.candidats:
                h = -1
                ligne = x.hors(etat)
                if ligne is not None:
                    h = len(lignes_hors)
                    lignes_hors.append(ligne)
                rangees.append((x.element, self.v.id(x.symbole), x.rang, h))
            couts["état"] += time.perf_counter() - t2
            rangees = np.array(rangees, dtype=np.int64)
            lh = np.array(lignes_hors, dtype=np.int64) if lignes_hors else None
            pas.hors(lh)
            contexte = self.v.id(d.contexte)
            pas.ajouter(K[d.sorte], contexte, precedent)
            if len(rangees) == 1:                 # un seul candidat : le choix est forcé, seul son vecteur sert à la suite
                V = pas.vecteurs(rangees)
                i = 0
                trace["forcées"] = trace.get("forcées", 0) + 1
            else:
                scores, V = pas.scorer(rangees)
                if self.ajuster is not None:
                    scores = self.ajuster(c, d, scores)
                i = int(np.argmax(np.asarray(scores))) if choisir is None else choisir(scores)
            # le vecteur qui entre dans la décision suivante est celui du PREMIER candidat de même clé (ce que l'imitation a vu :
            # `code_entrainer.assembler`, `cibles[0]`) — correctif « precedent » du 1ᵉʳ novembre (PLAN-REFLEXION §15.7), reporté ici ;
            # le choix gardé pour le renforcement est ce même indice (même clé, même action)
            j = premier_de_meme_cle(d, i)
            if choisir is not None:
                base = sum(len(x) for x in trace["hors"])
                r_ = rangees.astype(np.int32)
                r_[:, 3] = np.where(r_[:, 3] >= 0, r_[:, 3] + base, -1)
                trace["choix"].append((K[d.sorte], contexte, r_, j))
                if lh is not None:
                    trace["hors"].append(lh.astype(np.int32))
            precedent = V[j]
            trace["décisions"].append((d.sorte, len(d.candidats)))
            if d.contexte in ("mot:texte", "mot:prose"):   # d'où vient chaque morceau d'un texte libre : pointé (élément) ou jeton
                x = d.candidats[i]
                trace["texte"].append("fin" if x.cle[0] == "fin_texte" else "pointé" if x.element >= 0 else "jeton")
            t4 = time.perf_counter()
            c.choisir(i)
            couts["état"] += time.perf_counter() - t4
        t5 = time.perf_counter()
        texte = c.texte()
        couts["état"] += time.perf_counter() - t5
        return texte, trace


def premier_de_meme_cle(d, i: int) -> int:
    """L'indice du premier candidat de la décision qui porte la même clé que le candidat i (i lui-même si la clé est unique) : « False »
    du but et « False » connu sont une seule cible pour l'imitation, et le vecteur transmis est celui du premier."""
    cle = d.candidats[i].cle
    return next(k for k, c in enumerate(d.candidats) if c.cle == cle)


def dossier_du_vocabulaire(reseau, jeu: str) -> Path:
    """Le dossier des démonstrations du modèle (gardé dans le fichier du modèle), dont le vocabulaire est le sien ; à défaut, celui du jeu."""
    from pilote.code_demonstrations import DOSSIER
    d = getattr(reseau, "demonstrations", None)
    if d and (RACINE_POC / d / "vocabulaire.json").exists():
        return RACINE_POC / d
    if d and (Path(d) / "vocabulaire.json").exists():
        return Path(d)
    return DOSSIER if jeu == "v1" else DOSSIER.with_name("code-v2" if jeu == "v2" else "code-v3-graphe")


def alphabet_du_dossier(dossier: Path) -> tuple[dict | None, object]:
    """L'alphabet des jetons libres et le tokeniseur d'un dossier de démonstrations à tête texte (`alphabet.json`) ; (rien, rien) sinon."""
    f = Path(dossier) / "alphabet.json"
    if not f.exists():
        return None, None
    from pilote.code_demonstrations import TOKENISEUR
    from pilote.jetons import charger
    return {int(k): v for k, v in json.loads(f.read_text(encoding="utf-8")).items()}, charger(TOKENISEUR)


TEMPS_MAX = 600.0           # secondes par tâche : au-delà, la tâche s'arrête (comptée comme impasse « temps »)


def episode(env, pilote: "Pilote", pas_max: int | None = None, prefixe: list[str] | None = None, temps_max: float = TEMPS_MAX,
            choisir=None, mesurer_jetons: bool = True) -> dict:
    """Le pilote joue la tâche de `env` jusqu'à la rendre (ou jusqu'aux bornes) ; puis le juge relance les vérifications de la racine.
    Avec `prefixe` : ces actions (celles du solveur, jusqu'à l'échec de `lancer_tests` qui révèle son erreur injectée) sont jouées
    d'abord, le pilote reprend ensuite. Rend le bilan : réussie, verdict rendu, trajectoire, compteurs, coûts."""
    import torch
    from reflexion import controles
    from reflexion import fenetre as F
    from reflexion.solveurs import dans_le_masque
    pas, couts_pas = [], []
    hors_masque, refusees, echecs_tests, impasse = 0, 0, 0, False
    exception, pile_de_l_exception = None, None
    borne = pas_max if pas_max is not None else env.pas_max + 5
    debut = time.perf_counter()
    try:
        for action in prefixe or []:
            pas.append({"action": action, "retour": env.agir(action)[:300], "profondeur": env.cadre.profondeur, "dans_le_masque": True,
                        "raison": "", "éléments": 0, "caractères": 0, "jetons": 0, "sorte": "préfixe du solveur", "décisions": 0})
        while not env.fini and env.pas_total < borne:
            if time.perf_counter() - debut > temps_max:
                impasse = "temps"
                break
            couts = {"état": 0.0, "réseau": 0.0}
            t0 = time.perf_counter()
            obs = env.observer()
            t1 = time.perf_counter()
            with torch.no_grad():
                if choisir is None:
                    texte, trace = pilote.agir(env, obs, couts)
                else:                         # le renforcement : les choix tirés, la trace garde de quoi refaire la perte
                    texte, trace = pilote.agir_rapide(env, obs, couts, choisir=choisir)
            t2 = time.perf_counter()
            if texte is None:
                impasse = True
                break
            dans, raison = dans_le_masque(env, texte, obs["permis"], obs["éléments"])
            hors_masque += not dans
            profondeur = env.cadre.profondeur
            retour = env.agir(texte)
            t3 = time.perf_counter()
            refusees += retour.startswith("erreur")
            if texte == "lancer_tests" and not retour.startswith("ok"):
                echecs_tests += 1
            sorte = trace.get("sorte")
            pas.append({"action": texte, "retour": retour[:300], "profondeur": profondeur, "dans_le_masque": dans, "raison": raison,
                        "secondes": round(t3 - t0, 3),
                        "éléments": len(obs["éléments"]), "caractères": obs["caractères"],
                        # la taille de la fenêtre en jetons : une mesure (le tokeniseur de l'environnement sur toute la fenêtre,
                        # 1,5 à 3 ms par pas, hors du coût mesuré) — un pas sur 10
                        "jetons": F.jetons(obs["fenêtre"]) if mesurer_jetons and len(pas) % 10 == 0 else None,
                        "sorte": sorte, "décisions": len(trace.get("décisions", [])) + 1})
            if choisir is not None:
                pas[-1]["choix"] = (trace.get("lignes"), trace.get("choix"), trace.get("hors"))
            if sorte != "lancer_tests":
                couts_pas.append({"fenêtre et masque": (t1 - t0) * 1e6, "état du pilote": couts["état"] * 1e6,
                                  "réseau": (t2 - t1 - couts["état"]) * 1e6, "exécution": (t3 - t2) * 1e6, "total": (t3 - t0) * 1e6})
        if not env.fini and not impasse:
            impasse = True
        juge = controles.verifier(env, env.pile[0], racine=True)
    except Exception as e:  # noqa: BLE001 — un défaut est un résultat, compté
        exception = f"{type(e).__name__}: {str(e)[:300]}"
        import traceback
        pile_de_l_exception = traceback.format_exc()[-2000:]
        juge = []
    return {"réussie": bool(juge) and all(v["ok"] for v in juge), "juge": [(v["sorte"], v["ok"], v["détail"][:200]) for v in juge],
            "verdict rendu": env.verdict, "pas": len(pas), "profondeur max": max([p["profondeur"] for p in pas] + [0]),
            "hors du masque": hors_masque, "refusées": refusees, "lancer_tests en échec": echecs_tests, "impasse": impasse,
            "exception": exception, "pile de l'exception": pile_de_l_exception, "secondes": round(time.perf_counter() - debut, 2), "trajectoire": pas, "coûts": couts_pas}


def critere(famille: str, issue: dict) -> bool:
    """Ce qu'une tâche de recherche devait faire au code (`reflexion.jeu.issue_de`) : une faute — la fonction corrigée est la fautive ET
    le texte redevient l'original ; un ordre — le texte redevient l'original ; un nom mort — la DÉCISION est juste (retiré s'il est mort,
    gardé s'il est vivant : « retiré » faux est alors la bonne issue). Vrai pour les autres familles (pas d'issue)."""
    if not issue:
        return True
    if famille == "nom_mort":
        return bool(issue.get("décision juste"))
    return all(issue.values())


def rejuger(chemin: Path) -> dict:
    """Le résumé d'une boucle fermée refait depuis ses bilans gardés (`<nom>.trajectoires.pkl`), la réussite recalculée par `critere` ;
    réécrit `<nom>.json`. (Le premier résumé v2 demandait toutes les valeurs de l'issue vraies : faux pour un nom vivant gardé.)"""
    bilans = pickle.load(open(chemin, "rb"))
    for b in bilans:
        juge = bool(b["juge"]) and all(ok for _, ok, _ in b["juge"])
        b["réussie"] = juge and critere(b["famille"], b.get("issue") or {})
    with open(chemin, "wb") as f:
        pickle.dump(bilans, f)
    sortie = Path(str(chemin).removesuffix(".trajectoires.pkl") + ".json")
    ancien = json.loads(sortie.read_text(encoding="utf-8"))
    resume = {k: ancien[k] for k in ("modèle", "paramètres", "secondes", "exclues") if k in ancien} | resumer(bilans)
    sortie.write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return resume


def jouer(tache: dict) -> bytes:
    """Une tâche jouée par le pilote dans un ouvrier ; rend son bilan (pickle compressé)."""
    import torch
    from reflexion import controles
    from reflexion.environnement import Environnement
    torch.set_num_threads(1)
    from pilote.code_demonstrations import issue, monde_de_la_tache
    pilote = _ETAT["pilote"]
    try:
        monde, tache, tests = monde_de_la_tache(tache)
    except Exception as e:  # noqa: BLE001 — la préparation (un commit sans texte d'après) : la tâche est comptée, écartée
        return zlib.compress(pickle.dumps({"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "N": tache.get("N"),
                                           "erreur": tache.get("erreur"), "exclue": f"{type(e).__name__}: {str(e)[:200]}"}))
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    tirage = tache.get("tirage")
    choisir = None
    if tirage is not None:                    # les choix tirés (`--tirer`) : la graine de la tâche et du tirage, rejouable
        from pilote.code_renforcer import graine, tireur
        choisir = tireur(graine(tache["id"], "tirage", tirage), _ETAT.get("température", 1.0))
    try:
        bilan = episode(env, pilote, prefixe=_ETAT.get("préfixes", {}).get(tache["id"]), choisir=choisir,
                        pas_max=_ETAT.get("pas_max"), temps_max=_ETAT.get("temps_max", TEMPS_MAX))
        bilan["tirage"] = tirage
        if choisir is not None:               # les tableaux des choix ne servent qu'au renforcement : pas gardés ici
            for p in bilan["trajectoire"]:
                p.pop("choix", None)
        bilan["issue"] = issue(env, tache)
        bilan["réussie"] = bilan["réussie"] and critere(tache["famille"], bilan["issue"])
    finally:
        env.fermer()
    bilan.update({"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "N": tache.get("N"), "erreur": tache.get("erreur")})
    return zlib.compress(pickle.dumps(bilan))


def executer_avec_delai(taches: list[dict], processus: int, delai: float, fonction=None):
    """Chaque tâche dans son propre processus (fork : il hérite du monde et du réseau), au plus `processus` à la fois ; un processus qui
    dépasse `delai` secondes est tué (un pas de l'environnement peut ne jamais rendre la main : `compile()` d'un fichier que le pilote a
    rendu pathologique, trouvé sur un commit le 28 octobre à 09 h). Rend (tâche, résultat ou rien), dans l'ordre des tâches. `fonction` :
    ce que l'ouvrier fait de la tâche (`jouer` par défaut ; rend des octets)."""
    ctx = multiprocessing.get_context("fork")
    resultats: dict[int, bytes | None] = {}
    en_cours: dict[int, tuple] = {}
    prochaine, rendue = 0, 0

    def lancer(k):
        lecture, ecriture = ctx.Pipe(duplex=False)
        p = ctx.Process(target=_ouvrier, args=(taches[k], ecriture, fonction or jouer), daemon=True)
        p.start()
        ecriture.close()
        en_cours[k] = (p, lecture, time.perf_counter())
    while rendue < len(taches):
        while prochaine < len(taches) and len(en_cours) < processus:
            lancer(prochaine)
            prochaine += 1
        for k, (p, lecture, debut) in list(en_cours.items()):
            if lecture.poll(0.05):
                try:
                    resultats[k] = lecture.recv_bytes()
                except EOFError:
                    resultats[k] = None
                p.join(5)
                del en_cours[k]
            elif not p.is_alive():
                resultats[k] = None
                del en_cours[k]
            elif time.perf_counter() - debut > delai:
                p.kill()
                p.join(5)
                resultats[k] = None
                del en_cours[k]
        while rendue in resultats:
            yield taches[rendue], resultats.pop(rendue)
            rendue += 1


def _ouvrier(tache: dict, ecriture, fonction) -> None:
    ecriture.send_bytes(fonction(tache))
    ecriture.close()


def quantiles(v: list[float]) -> dict:
    if not v:
        return {}
    v = sorted(v)
    return {"médiane": round(v[len(v) // 2], 1), "p95": round(v[min(len(v) - 1, int(0.95 * len(v)))], 1), "max": round(v[-1], 1),
            "moyenne": round(sum(v) / len(v), 1), "n": len(v)}


def resumer(bilans: list[dict]) -> dict:
    """Les mesures de la boucle fermée (voir l'en-tête), par côté et par famille."""
    sortie = {}
    for split in sorted({b["split"] for b in bilans}):
        bs = [b for b in bilans if b["split"] == split]
        par_famille = defaultdict(Counter)
        par_n = defaultdict(Counter)
        for b in bs:
            f = par_famille[b["famille"]]
            f["tâches"] += 1
            f["réussies"] += b["réussie"]
            f["rendues fait"] += b["verdict rendu"] == "fait"
            f["rendues fait mais fausses"] += b["verdict rendu"] == "fait" and not b["réussie"]
            f["impasses"] += bool(b["impasse"])
            f["arrêtées par le temps"] += b["impasse"] == "temps"
            f["exceptions"] += bool(b["exception"])
            if b.get("erreur"):
                f[f"erreur {b['erreur']} : tâches"] += 1
                f[f"erreur {b['erreur']} : corrigées"] += b["réussie"]
            if b["famille"] == "paramètre":
                par_n[b["N"]]["tâches"] += 1
                par_n[b["N"]]["réussies"] += b["réussie"]
        propres = [b for b in bs if b["lancer_tests en échec"] > 0]
        pas = [p for b in bs for p in b["trajectoire"] if p["sorte"] != "préfixe du solveur"]
        couts = [c for b in bs for c in b["coûts"]]
        total = sum(c["total"] for c in couts) or 1
        sortie[split] = {
            "tâches": len(bs), "réussies": sum(b["réussie"] for b in bs),
            "familles": {f: {**dict(c), "réussite %": round(100 * c["réussies"] / max(1, c["tâches"]), 1)} for f, c in sorted(par_famille.items())},
            "paramètre par N": {n: f"{c['réussies']}/{c['tâches']}" for n, c in sorted(par_n.items())},
            "erreurs du pilote (un lancer_tests en échec)": {"tâches": len(propres), "réussies après": sum(b["réussie"] for b in propres)},
            "actions refusées par l'environnement": sum(b["refusées"] for b in bs),
            "actions hors du masque": sum(b["hors du masque"] for b in bs),
            "pas par tâche": {f: quantiles([b["pas"] for b in bs if b["famille"] == f]) for f in sorted(par_famille)},
            "profondeur max": dict(Counter(b["profondeur max"] for b in bs)),
            "éléments de la fenêtre": quantiles([p["éléments"] for p in pas]),
            "jetons de la fenêtre (un pas sur 10)": quantiles([p["jetons"] for p in pas if p.get("jetons") is not None]),
            "décisions par action": quantiles([p["décisions"] for p in pas]),
            "sortes": dict(Counter(p["sorte"] for p in pas).most_common()),
            "coût d'un pas (µs, hors lancer_tests)": {k: quantiles([c[k] for c in couts]) for k in couts[0]} if couts else {},
            "part du coût (%)": {k: round(100 * sum(c[k] for c in couts) / total, 1) for k in couts[0] if k != "total"} if couts else {},
        }
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="le pilote sur le code en boucle fermée")
    parser.add_argument("--modele", type=Path, required=True)
    parser.add_argument("--splits", default="dev,test")
    parser.add_argument("--processus", type=int, default=12)
    parser.add_argument("--avec-variantes", action="store_true", help="jouer aussi les variantes à erreur injectée (le même but)")
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--sortie", type=Path, default=None)
    parser.add_argument("--jeu", choices=("v1", "v2", "v3"), default="v1")
    parser.add_argument("--delai", type=float, default=900.0, help="secondes au plus par tâche (le processus est tué au-delà)")
    parser.add_argument("--commits", action="store_true", help="seulement les tâches tirées des commits (jamais vues à l'imitation)")
    parser.add_argument("--lent", action="store_true", help="l'inférence d'avant (`PiloteCode.scorer`), pour comparer")
    parser.add_argument("--inference", choices=("numpy", "torch", "complet", "incremental"), default="numpy",
                        help="la voie de `code_rapide` ; pour un modèle à graphe : « incremental » repropage seulement le voisinage modifié "
                             "(cache `Vecteurs`), sinon tout le calque à chaque pas (par défaut : plus rapide, rapport F2 §2.5)")
    parser.add_argument("--tirer", type=int, default=0,
                        help="chaque tâche jouée N fois en TIRANT les choix (softmax des scores / `--temperature`), une graine par tirage : "
                             "des états que le glouton ne visite pas (les erreurs que le correcteur reprend)")
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--pas-max", type=int, default=None, help="pas au plus par tâche (la borne de l'environnement par défaut : 1 500)")
    parser.add_argument("--temps-max", type=float, default=TEMPS_MAX, help="secondes au plus par épisode")
    parser.add_argument("--familles", default=None, help="familles jouées, séparées par des virgules (toutes par défaut)")
    parser.add_argument("--reprendre-apres-erreur", action="store_true",
                        help="les variantes à erreur injectée : le solveur joue jusqu'à l'échec qui révèle l'erreur, le pilote reprend")
    arguments = parser.parse_args()
    debut = time.perf_counter()
    from pilote import code_demonstrations
    from pilote.code_demonstrations import DOSSIER, preparer
    from pilote.code_etat import Vocabulaire
    taches = preparer(arguments.jeu)
    if arguments.jeu == "v1":                     # pytest avec le module de l'instantané et un cache à soi (voir `code_gel.isoler_pytest`)
        print(code_gel.isoler_pytest(), flush=True)
    _ETAT.update(code_demonstrations._ETAT)          # le monde gelé, l'index, les jetons (les ouvriers en héritent par fork)
    splits = set(arguments.splits.split(","))
    if arguments.commits:
        taches = code_demonstrations.taches_de_commits()
    if arguments.reprendre_apres_erreur:
        import gzip
        prefixes = {}
        for split in splits:
            with gzip.open(_ETAT["jeu"] / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
                for ligne in f:
                    t = json.loads(ligne)
                    if not t.get("erreur"):
                        continue
                    k = next((i for i, p in enumerate(t["pas"]) if p["sorte"] == "lancer_tests" and not p["retour"].startswith("ok")), None)
                    if k is not None:
                        prefixes[t["id"]] = [p["action"] for p in t["pas"][:k + 1]]
        _ETAT["préfixes"] = prefixes
        taches = [t for t in taches if t["split"] in splits and t["id"] in prefixes]
    else:
        taches = [t for t in taches if t["split"] in splits and (arguments.avec_variantes or t.get("erreur") is None)]
    if arguments.familles:
        taches = [t for t in taches if t["famille"] in set(arguments.familles.split(","))]
    if arguments.limite:
        taches = taches[:: max(1, len(taches) // arguments.limite)][:arguments.limite]
    _ETAT["pas_max"], _ETAT["temps_max"] = arguments.pas_max, arguments.temps_max
    if arguments.tirer:
        _ETAT["température"] = arguments.temperature
        taches = [{**t, "tirage": k} for t in taches for k in range(arguments.tirer)]
    if arguments.jeu in ("v2", "v3"):
        taches = [t for t in taches if t["famille"] != "commit"]
    reseau = charger_reseau(arguments.modele)
    dossier = dossier_du_vocabulaire(reseau, arguments.jeu)
    vocabulaire = Vocabulaire.lire(dossier / "vocabulaire.json")
    alphabet, tok = alphabet_du_dossier(dossier)
    _ETAT["pilote"] = Pilote(reseau, vocabulaire, _ETAT["jetons"], rapide=None if arguments.lent else arguments.inference, alphabet=alphabet, tok=tok)
    print(f"{len(taches)} tâches ; préparation {time.perf_counter() - debut:.0f} s", flush=True)
    bilans, exclues = [], []
    for k, (tache, brut) in enumerate(executer_avec_delai(taches, arguments.processus, arguments.delai)):
        if brut is None:                     # tuée au délai : un pas de l'environnement qui ne rend pas la main (compile d'un rendu)
            bilans.append({"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "N": tache.get("N"),
                           "erreur": tache.get("erreur"), "réussie": False, "juge": [], "verdict rendu": None, "pas": 0, "profondeur max": 0,
                           "hors du masque": 0, "refusées": 0, "lancer_tests en échec": 0, "impasse": "temps", "exception": "tuée au délai",
                           "secondes": arguments.delai, "trajectoire": [], "coûts": []})
            continue
        if True:
            b = pickle.loads(zlib.decompress(brut))
            if b.get("exclue"):
                exclues.append((b["id"], b["exclue"]))
                continue
            bilans.append(b)
            if (k + 1) % 50 == 0:
                print(f"  {k + 1}/{len(taches)} · {time.perf_counter() - debut:.0f} s · réussies "
                      f"{sum(b['réussie'] for b in bilans)}", flush=True)
    resume = {"modèle": str(arguments.modele), "paramètres": sum(p.numel() for p in reseau.parameters()),
              "secondes": round(time.perf_counter() - debut), "exclues": exclues, **resumer(bilans)}
    suffixe = ".reprise" if arguments.reprendre_apres_erreur else ".commits" if arguments.commits else ""
    if arguments.tirer:
        suffixe += f".tirer{arguments.tirer}-t{arguments.temperature:g}"
    nom = arguments.sortie or MESURES / f"pilote.{arguments.modele.stem.removeprefix('pilote-')}.boucle{suffixe}.{arguments.splits.replace(',', '-')}"
    MESURES.mkdir(parents=True, exist_ok=True)
    Path(f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with open(f"{nom}.trajectoires.pkl", "wb") as f:
        pickle.dump(bilans, f)
    print(json.dumps(resume, ensure_ascii=False, indent=1, default=str)[:6000])


if __name__ == "__main__":
    main()
