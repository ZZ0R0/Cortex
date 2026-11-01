"""Le correcteur : le solveur repris depuis un état d'erreur RÉEL du pilote (imitation corrective, DAgger ; PLAN-REFLEXION §15).

À quoi ça sert : les démonstrations du jeu ne montrent que des états où le solveur ne s'est pas trompé, sauf les erreurs injectées (une
faute de frappe, un appelant oublié). Le pilote fait d'autres erreurs (rapport du 28 octobre §2.10 : un `import` oublié dans un fichier
appelant, un appel recopié sans un de ses arguments, deux arguments remis au mauvais rang), et aucun exemple ne lui montre comment en
sortir : il corrige 6 de ses 15 erreurs sur v1. Ce module fabrique ces exemples : la trajectoire du pilote en boucle fermée sur une tâche du
TRAIN est rejouée jusqu'à un `lancer_tests` en échec (l'état d'erreur où il est vraiment arrivé), puis le correcteur joue la correction
— ce que le solveur ferait depuis cet état — et chaque pas de la correction est enregistré comme une démonstration (`EnregistreurDuPilote`,
le même état et la même grammaire que la boucle fermée).

**Les corrections** (une par sorte de cadre ; les briques sont celles des solveurs gelés, `reflexion/solveurs.py`) :
- dans une sous-tâche dont le test vient d'échouer : `rembobiner` l'essai, puis refaire ce que le solveur fait dans ce cadre —
  `mettre_à_jour_appel` (la copie de l'appel avec le mot-clé de plus), `remplacer_appel` (le nom de la fonction renommé),
  `renommer_dans` (chaque occurrence à faire renommée), `créer_enveloppe`, `vérifier_appel` (l'échange des deux arguments si le rang du
  premier paramètre porte le nom du second) ; `remplacer_dans_fichier` : l'import de l'enveloppe que le contrôle dit manquant (`chercher`,
  `lire`, la copie de l'`import_depuis`), puis les appels qui restent ; enfin `lancer_tests`, `essayer`, `rendre fait` ;
- à la racine, après un `lancer_tests` en échec : ouvrir la sous-tâche que le contrôle nomme (les appels sans le mot-clé, le fichier où
  l'import manque, l'appel dans le mauvais ordre), la corriger comme ci-dessus, relancer les tests de la racine, rendre.

La correction s'arrête quand le cadre où l'échec a été lu est rendu « fait » après un `lancer_tests` juste (une sous-tâche), ou quand la
tâche est rendue (la racine). Elle est gardée si c'est le cas (« corrigée »), écartée sinon (comptée, avec sa raison) — un exemple qui ne
mène pas à un test juste n'apprend rien de bon. La recherche d'une faute (`corriger_test`, `examiner_fonction`, `essayer_correction`) et le
nom mort n'ont pas de correction : un test en échec y est le chemin normal (essayer une correction, la voir échouer, rembobiner) ; le
renforcement s'en charge.

Lancement : `cd poc && ../.venv/bin/python -m pilote.code_correcteur --bilans data/mesures/pilote.code-v2-2m.boucle.train.trajectoires.pkl
--jeu v2 --sortie data/jeux/pilote/code-v2-corrections --processus 24` (processeur seul).
"""

from __future__ import annotations

import argparse
import json
import pickle
import time
import zlib
from collections import Counter
from pathlib import Path

from pilote import code_gel

RACINE_POC = code_gel.RACINE_POC
FAMILLES_CORRIGEES = ("paramètre", "renommage", "remplacement", "ordre")
# les arguments de chaque sous-but, dans l'ordre où les solveurs les écrivent (un nœud : « symbole=#id »)
ARGUMENTS = {"mettre_à_jour_appel": ("nom", "valeur"), "remplacer_dans_fichier": ("ancien", "nouveau"), "remplacer_appel": ("ancien", "nouveau"),
             "renommer_dans": ("symbole", "ancien", "nouveau"), "vérifier_appel": ("premier", "second"), "créer_enveloppe": ("ancien", "nouveau")}
_ETAT: dict = {}


def suivant(env) -> int:
    """Le numéro du prochain nœud neuf, comme `Constructeur.nom_neuf` (un de plus que le plus grand en cours)."""
    return 1 + max([int(k[1:]) for k in env.neufs] + [0])


class Correcteur:
    """Joue la correction depuis l'état courant de l'environnement de `rec` (voir l'en-tête). `corriger(detail)` rend « corrigée » ou la
    raison de l'abandon."""

    def __init__(self, rec, tache: dict):
        self.rec, self.env, self.tache = rec, rec.env, tache

    def faire(self, action: str) -> str:
        return self.rec.faire(action)

    def ok(self, action: str) -> bool:
        return self.faire(action).startswith("ok")

    # ── l'entrée ──
    def corriger(self, detail: str) -> str:
        """Dans une sous-tâche : si elle a déjà gardé des écritures (une étape de la version depuis son ouverture, que `rembobiner` ne
        jette pas), ou si le pilote l'a ouverte sans ses arguments (`ouvrir_sous_tâche vérifier_appel #41088`, sans `premier=…`), elle est
        rendue « échec » — l'environnement revient alors à son ouverture (D111) — et rouverte avec les arguments du but ; puis la
        correction de sa sorte."""
        env = self.env
        cadre = env.cadre
        if cadre.profondeur == 0:
            regle = getattr(self, f"racine_{cadre.sorte}", None)
            return regle(detail) if regle else f"sans règle : racine {cadre.sorte}"
        regle = getattr(self, f"cadre_{cadre.sorte}", None)
        if regle is None:
            return f"sans règle : {cadre.sorte}"
        manquants = [k for k in ARGUMENTS.get(cadre.sorte, ()) if k not in cadre.args]
        repere = getattr(cadre, "repere", None)
        gardees = repere is not None and env.m.version_step_count(env.v_code) > repere
        if manquants or gardees:
            sorte, cible, args = cadre.sorte, cadre.cible, self.arguments(cadre)
            self.rembobiner()                   # le gel v1 refuse de rendre un cadre dont l'essai n'est pas vide
            self.faire("rendre échec")
            if not self._ouvrir(self.ouverture(sorte, cible, args)):
                return "réouverture refusée"
            self.rouverte = True
        return regle(detail)

    def arguments(self, cadre=None) -> dict:
        """Les arguments du cadre, complétés par ceux du but de la tâche (les mêmes noms : `nom`, `valeur`, `ancien`, `nouveau`,
        `premier`, `second`, `symbole`)."""
        cadre = cadre or self.env.cadre
        return {**self.env.pile[0].args, **cadre.args}

    def ouverture(self, sorte: str, cible: int, args: dict) -> str:
        morceaux = [f"ouvrir_sous_tâche {sorte} #{cible}"]
        for k in ARGUMENTS.get(sorte, ()):
            x = args[k]
            morceaux.append(f"{k}=#{x}" if k == "symbole" else f"{k}={x}")
        return " ".join(morceaux)

    def rembobiner(self) -> None:
        if self.env.ouvert.ecritures:
            self.faire("rembobiner")

    def finir(self, ops: list[str]) -> str:
        """Les opérations de la correction, puis `lancer_tests`, `essayer`, `rendre fait` ; si une opération est refusée ou si le test
        échoue encore : `rembobiner`, `rendre échec`, et la raison."""
        from reflexion.solveurs import faire_toutes
        if not faire_toutes(self.rec, ops):
            self.rembobiner()
            self.faire("rendre échec")
            return "opération refusée"
        if not self.ok("lancer_tests"):
            self.rembobiner()
            self.faire("rendre échec")
            return "test en échec après la correction"
        if self.env.ouvert.ecritures:
            self.faire("essayer")
        return "corrigée" if self.ok("rendre fait") else "rendre refusé"

    # ── les sous-tâches ──
    def cadre_mettre_à_jour_appel(self, detail: str = "") -> str:
        from reflexion.solveurs import ops_d_un_appel_neuf
        env, c = self.env, self.env.cadre
        a = c.cible
        self.rembobiner()
        if env.remplacant(a) is not None:
            return "appel déjà remplacé par une copie gardée"
        self.faire(f"lire #{a}")
        ops, _ = ops_d_un_appel_neuf(env, a, suivant(env), (self.arguments()["nom"], self.arguments()["valeur"]))
        return self.finir(ops)

    def cadre_remplacer_appel(self, detail: str = "") -> str:
        env, c = self.env, self.env.cadre
        a = c.cible
        self.rembobiner()
        self.faire(f"lire #{a}")
        nom = next((x for r, x in env.parties(a) if r == "fonction"), None)
        if nom is None or env.remplacant(nom) is not None:
            return "nom de l'appel introuvable ou déjà remplacé"
        return self.finir([f"<op> renommer ${suivant(env)} #{nom} {self.arguments()['nouveau']} </op>"])

    def cadre_créer_enveloppe(self, detail: str = "") -> str:
        from reflexion.solveurs import ops_d_enveloppe
        env, c = self.env, self.env.cadre
        self.rembobiner()
        if env.neufs:                       # l'enveloppe des solveurs nomme ses nœuds $1 à $13
            return "noms neufs déjà pris"
        fichier = env.calque_de(c.cible)
        self.faire(f"lire #{fichier}")
        return self.finir(ops_d_enveloppe(env, fichier, self.arguments()["ancien"], self.arguments()["nouveau"], c.cible))

    def cadre_renommer_dans(self, detail: str = "") -> str:
        from reflexion.solveurs import prochain_a_faire
        env, c = self.env, self.env.cadre
        s, p = self.arguments().get("symbole"), c.cible
        self.rembobiner()
        if not env.journal.membres(c.calque, "à_faire"):
            self.faire(f"lecteurs #{s} in #{p}")
        k, vus = suivant(env), set()
        while (o := prochain_a_faire(env, vus)) is not None:
            vus.add(o)
            if not self.ok(f"<op> renommer ${k} #{o} {self.arguments()['nouveau']} </op>"):
                self.rembobiner()
                self.faire("rendre échec")
                return "opération refusée"
            k += 1
        return self.finir([])

    def cadre_vérifier_appel(self, detail: str = "") -> str:
        from reflexion.recherche import va_avec
        env, c = self.env, self.env.cadre
        a, premier, second = c.cible, self.arguments()["premier"], self.arguments()["second"]
        f = env.pile[0].cible
        self.rembobiner()
        if env.remplacant(a) is not None:
            return "appel déjà remplacé par une copie gardée"
        parametres = [env.nom_de(x) for r, x in env.parties(f) if r.startswith("paramètre#")]
        if premier not in parametres or second not in parametres:
            return "paramètres introuvables"
        i, j = parametres.index(premier), parametres.index(second)
        parties = dict(env.parties(a))
        decalage = 1 if parametres and parametres[0] in ("self", "cls") and env.type_de(parties.get("fonction")) == "attribut" else 0
        x, y = parties.get(f"argument#{i + 1 - decalage}"), parties.get(f"argument#{j + 1 - decalage}")
        nx, ny = env.nom_de(x) if x else None, env.nom_de(y) if y else None
        if va_avec(nx, second) and va_avec(ny, premier) and not va_avec(nx, premier):
            k = suivant(env)
            return self.finir([f"<op> copier ${k} #{a} argument#{i + 1 - decalage}:#{y} argument#{j + 1 - decalage}:#{x} </op>",
                               f"<op> remplacer #{a} ${k} </op>"])
        return "corrigée" if self.ok("rendre fait") else "rendre refusé"

    def cadre_remplacer_dans_fichier(self, detail: str = "") -> str:
        """L'import de l'enveloppe s'il manque (le contrôle le dit), puis les appels de ce fichier qui restent à faire (une sous-tâche
        `remplacer_appel` chacun, comme le solveur), `lancer_tests`, `rendre`."""
        from reflexion.solveurs import ID, faire_toutes, ops_d_import, prochain_a_faire
        env, c = self.env, self.env.cadre
        fichier, ancien, nouveau = c.cible, self.arguments()["ancien"], self.arguments()["nouveau"]
        f = env.pile[0].cible
        self.rembobiner()
        if fichier != env.calque_de(f) and ("n'est pas importé" in detail or "import manquant" in detail or not detail):
            retour = self.faire(f"chercher {ancien} in #{fichier}")
            ids = ID.findall(retour) if retour.startswith("ok") else []
            if not ids:
                return "l'import de l'ancien nom est introuvable"
            lie = int(ids[0])
            self.faire(f"lire #{lie}")
            parent = env.parent(lie)
            if parent is None:
                return "l'import de l'ancien nom n'a pas de parent"
            importe = parent[0]
            self.faire(f"lire #{importe}")
            ops, _ = ops_d_import(env, importe, lie, nouveau, suivant(env))
            if not faire_toutes(self.rec, ops):
                self.rembobiner()
                return "opération refusée"
            self.faire("essayer")
        if not env.journal.membres(c.calque, "à_faire"):
            self.faire(f"appelants #{f} in #{fichier}")
        vus = set()
        while (a := prochain_a_faire(env, vus)) is not None:
            vus.add(a)
            self.faire(f"ouvrir_sous_tâche remplacer_appel #{a} ancien={ancien} nouveau={nouveau}")
            r = self.cadre_remplacer_appel()
            if r != "corrigée":
                return f"appel {a} : {r}"
        ok = self.ok("lancer_tests")
        self.faire("rendre fait" if ok else "rendre échec")
        return "corrigée" if ok else "test en échec après la correction"

    # ── la racine ──
    def _nommes(self, detail: str) -> list[int]:
        from reflexion.solveurs import ID
        return [int(x) for x in ID.findall(detail.split("contrôle :", 1)[-1].split(";", 1)[0])]

    def _rendre_la_racine(self) -> str:
        env = self.env
        ok = self.ok("lancer_tests") if env.non_teste else True
        self.faire("rendre fait" if ok else "rendre échec")
        return "corrigée" if ok else "test en échec après la correction"

    def _ouvrir(self, action: str) -> bool:
        """Ouvre une sous-tâche ; si sa cible n'est pas dans la fenêtre, la lit d'abord (le solveur lit l'appel que le contrôle nomme)."""
        cible = action.split()[2]
        if not self.ok(action):
            if not self.ok(f"lire {cible}"):
                return False
            return self.ok(action)
        return True

    def racine_ajouter_paramètre(self, detail: str) -> str:
        env, c = self.env, self.env.cadre
        sites = set(self.tache["contrôle"]["sites"])
        nommes = [a for a in self._nommes(detail) if str(a) in sites and env.remplacant(a) is None]
        if not nommes:
            return "aucun appel nommé à reprendre"
        self.rembobiner()
        for a in nommes:
            if not self._ouvrir(f"ouvrir_sous_tâche mettre_à_jour_appel #{a} nom={c.args['nom']} valeur={c.args['valeur']}"):
                return "ouverture refusée"
            r = self.cadre_mettre_à_jour_appel()
            if r != "corrigée":
                return f"appel {a} : {r}"
        return self._rendre_la_racine()

    def racine_remplacer_appels(self, detail: str) -> str:
        env, c = self.env, self.env.cadre
        fichiers = []
        if "import manquant dans" in detail:
            chemins = detail.split("import manquant dans", 1)[1].split(";", 1)[0]
            for chemin in chemins.split(","):
                f = env.monde.fichiers.get(chemin.strip())
                if f is not None and f not in fichiers:
                    fichiers.append(f)
        for a in self._nommes(detail):
            f = env.fichier_de(a)
            if f is not None and f not in fichiers:
                fichiers.append(f)
        if not fichiers:
            return "aucun fichier nommé à reprendre"
        self.rembobiner()
        for fichier in fichiers:
            if not self._ouvrir(f"ouvrir_sous_tâche remplacer_dans_fichier #{fichier} ancien={c.args['ancien']} nouveau={c.args['nouveau']}"):
                return "ouverture refusée"
            r = self.cadre_remplacer_dans_fichier(detail)
            if r != "corrigée":
                return f"fichier {fichier} : {r}"
        return self._rendre_la_racine()

    def racine_renommer_symbole(self, detail: str) -> str:
        """Les occurrences que le contrôle nomme (« 2 fautes : #o « nom » … ») : renommées à la racine si la tâche n'a qu'une portée
        (le solveur y travaille sans sous-tâche), sinon dans la sous-tâche `renommer_dans` de leur portée (rouverte)."""
        from reflexion.solveurs import prochain_a_faire
        env, c = self.env, self.env.cadre
        nommes = [o for o in self._nommes(detail) if env.remplacant(o) is None]
        if not nommes:
            return "aucune occurrence nommée à reprendre"
        self.rembobiner()
        if self.tache.get("N", 0) <= 1:
            k = suivant(env)
            for o in nommes:
                if not self.ok(f"<op> renommer ${k} #{o} {c.args['nouveau']} </op>"):
                    return "opération refusée"
                k += 1
            if env.ouvert.ecritures:
                self.faire("essayer")
            return self._rendre_la_racine()
        portees = [env.journal.partie(f, "site") for f in env.journal.membres(c.calque, "à_faire")]
        reprises = []
        for o in nommes:
            chemin = set(env.m.calque_path(o)) | {env.calque_de(o)}
            p = next((x for x in portees if x in chemin), None)
            if p is None:
                return "portée de l'occurrence introuvable"
            if p not in reprises:
                reprises.append(p)
        for p in reprises:
            if not self._ouvrir(self.ouverture("renommer_dans", p, c.args)):
                return "ouverture refusée"
            r = self.cadre_renommer_dans()
            if r != "corrigée":
                return f"portée {p} : {r}"
        return self._rendre_la_racine()

    def racine_corriger_ordre(self, detail: str) -> str:
        env, c = self.env, self.env.cadre
        if "dans le mauvais ordre" not in detail:
            return "le contrôle ne nomme pas d'appel dans le mauvais ordre"
        nommes = [a for a in self._nommes(detail) if env.remplacant(a) is None]
        if not nommes:
            return "les appels nommés sont déjà remplacés"
        self.rembobiner()
        for a in nommes:
            if not self._ouvrir(f"ouvrir_sous_tâche vérifier_appel #{a} premier={c.args['premier']} second={c.args['second']}"):
                return "ouverture refusée"
            r = self.cadre_vérifier_appel()
            if r != "corrigée":
                return f"appel {a} : {r}"
        return self._rendre_la_racine()


# ═══════════════════════════════ deux trous de l'inférence, bouchés à l'exécution ═══════════════════════════════
# Trouvés en cherchant pourquoi l'imitation corrective DÉGRADE le pilote sur v1 (215 → 207 / 224 ; rapport du 1ᵉʳ novembre 2026).
# Ils sont dans `code_boucle.py` / `code_rapide.py` / `code_etat.py`, que ce chantier ne modifie pas : ils sont bouchés ici, à
# l'exécution, quand on les demande (`appliquer_correctifs("precedent,masque")`, options `--correctifs` de ce module et de
# `code_renforcer.py`, et `python -m pilote.code_correcteur boucle --correctifs … -- <arguments de code_boucle>`). Le changement à
# reporter dans ces fichiers est écrit dans le rapport.
#
# 1. **Le vecteur précédent** (« precedent ») : une même clé peut être portée par plusieurs candidats (la valeur « interne » de
#    l'attribut `résolution` : le symbole connu `val:résolution=interne` ET l'attribut lu sur le nœud visible). La perte d'imitation
#    compte la probabilité de tous les candidats de la clé, et le vecteur qui entre dans la décision suivante est celui de la PREMIÈRE
#    cible (`code_entrainer.assembler` : `choisi = cibles[0]`). En boucle fermée, `agir_rapide` y met le vecteur du candidat que
#    l'argmax prend — sur le jeu v1, l'argmax tombe sur une autre cible que la première dans 4 506 des 7 402 décisions à plusieurs
#    cibles (forçage, dev + test) : la décision suivante voit alors un vecteur qu'elle n'a jamais vu à l'entraînement. Bouché : les
#    vecteurs rendus par `scorer` sont remplacés, pour chaque candidat, par celui du premier candidat de même clé (les scores, donc
#    le choix, ne changent pas ; seule l'entrée de la décision suivante devient celle de l'entraînement).
# 2. **Le même nœud deux fois dans une action** (« masque ») : `_cibles_du_role` propose tout nœud visible du bon type, même s'il est
#    déjà placé dans l'action en cours ; le pilote écrit alors `mot_clé#1:$4 mot_clé#2:$4 mot_clé#3:$4` (« keyword argument repeated »)
#    ou, sur v2, `copier $1 #a argument#2:#x argument#3:#x`. Aucune des 183 000 actions des démonstrations et des corrections (v1 et
#    v2) ne place deux fois le même nœud. Bouché : un nœud déjà choisi dans l'action n'est plus une cible, et un rôle dont toutes les
#    cibles sont prises n'est plus proposé.

_CORRECTIFS: set[str] = set()
_DECISION: list = [None]          # la décision dont `scorer` calcule les candidats (posée par `Constructeur.decision`)
_ORIGINAUX: dict = {}             # (classe, nom) → la méthode d'origine (`retirer_correctifs`)


def noeuds_choisis(constructeur) -> set[int]:
    """Les nœuds déjà choisis dans l'action en cours (le calque, la source, chaque partie)."""
    return {c.cle[1] for c in getattr(constructeur, "choix", ()) if c.cle and c.cle[0] == "noeud"}


def premiers_de_meme_cle(decision) -> list[int] | None:
    """Pour chaque candidat, l'indice du premier candidat de même clé ; rien si toutes les clés sont distinctes (le cas courant)."""
    premier: dict = {}
    indices = [premier.setdefault(c.cle, k) for k, c in enumerate(decision.candidats)]
    return None if len(premier) == len(indices) else indices


def canonique(i: int) -> int:
    """L'indice du premier candidat de même clé que le candidat i de la décision en cours (i lui-même hors du correctif)."""
    d = _DECISION[0]
    if "precedent" not in _CORRECTIFS or d is None or i >= len(d.candidats):
        return i
    cle = d.candidats[i].cle
    return next(k for k, c in enumerate(d.candidats) if c.cle == cle)


def memes_cles(i: int) -> list[int]:
    """Les indices des candidats de même clé que le candidat i de la décision en cours, le premier en tête ([i] hors du correctif
    « precedent »)."""
    d = _DECISION[0]
    if "precedent" not in _CORRECTIFS or d is None or i >= len(d.candidats):
        return [i]
    cle = d.candidats[i].cle
    return [k for k, c in enumerate(d.candidats) if c.cle == cle]


def appliquer_correctifs(noms: str | set[str]) -> set[str]:
    """Bouche les trous nommés (« precedent », « masque » ; voir plus haut) dans les classes de `code_etat` et `code_rapide`, pour ce
    processus et ceux qu'il crée par fork. Idempotent ; rend l'ensemble appliqué."""
    noms = {x for x in (noms.split(",") if isinstance(noms, str) else noms) if x}
    inconnus = noms - {"precedent", "masque"}
    if inconnus:
        raise ValueError(f"correctifs inconnus : {sorted(inconnus)}")
    from pilote import code_etat, code_rapide
    C = code_etat.Constructeur

    def garder(classe, nom):
        _ORIGINAUX.setdefault((classe, nom), getattr(classe, nom))
        return getattr(classe, nom)
    if "masque" in noms and "masque" not in _CORRECTIFS:
        cibles_d_origine = garder(C, "_cibles_du_role")

        def _cibles_du_role(self, role):
            cibles = cibles_d_origine(self, role)
            pris = noeuds_choisis(self)
            return [c for c in cibles if c.cle[1] not in pris] if pris else cibles
        C._cibles_du_role = _cibles_du_role
    if "precedent" in noms and "precedent" not in _CORRECTIFS:
        decision_d_origine, sortes_d_origine = garder(C, "decision"), garder(C, "sortes_permises")

        def decision(self):
            d = decision_d_origine(self)
            _DECISION[0] = d
            return d

        def sortes_permises(self):
            sortie = sortes_d_origine(self)
            _DECISION[0] = None             # la décision de la sorte qui suit : ses candidats sont les sortes, toutes distinctes
            return sortie
        C.decision, C.sortes_permises = decision, sortes_permises
        for classe in (code_rapide.PasNumpy, code_rapide.Pas):
            def envelopper(scorer_d_origine):
                def scorer(self, cands):
                    s, V = scorer_d_origine(self, cands)
                    d = _DECISION[0]
                    if d is not None and len(d.candidats) == len(cands):
                        indices = premiers_de_meme_cle(d)
                        if indices is not None:
                            V = V[indices]
                    return s, V
                return scorer
            classe.scorer = envelopper(garder(classe, "scorer"))
    _CORRECTIFS.update(noms)
    return set(_CORRECTIFS)


def retirer_correctifs() -> None:
    """Rend aux classes leurs méthodes d'origine (les tests comparent avec et sans)."""
    for (classe, nom), methode in _ORIGINAUX.items():
        setattr(classe, nom, methode)
    _ORIGINAUX.clear()
    _CORRECTIFS.clear()
    _DECISION[0] = None


def boucle() -> None:
    """`python -m pilote.code_correcteur boucle --correctifs precedent,masque -- <arguments de code_boucle>` : la boucle fermée de
    `code_boucle.py`, avec les correctifs (les ouvriers sont des fork : ils en héritent)."""
    import sys
    from pilote import code_boucle
    argv = sys.argv[2:]
    noms = ""
    if argv and argv[0] == "--correctifs":
        noms, argv = argv[1], argv[2:]
    if argv and argv[0] == "--":
        argv = argv[1:]
    print(f"correctifs : {sorted(appliquer_correctifs(noms))}", flush=True)
    sys.argv = [sys.argv[0], *argv]
    code_boucle.main()


# ═══════════════════════════════ les tâches de correction ═══════════════════════════════

def points_d_erreur(bilan: dict) -> list[int]:
    """Les pas d'un bilan de boucle fermée où le pilote lit l'échec de SON `lancer_tests` (hors préfixe du solveur)."""
    return [k for k, p in enumerate(bilan["trajectoire"]) if p["action"] == "lancer_tests" and not p["retour"].startswith("ok")
            and p["sorte"] != "préfixe du solveur"]


def jouer(travail: dict) -> bytes:
    """Une correction dans un ouvrier : la trajectoire du pilote rejouée jusqu'au pas d'erreur (retours comparés), puis le correcteur,
    chaque pas enregistré par `EnregistreurDuPilote`. Rend (pickle compressé) les pas, l'issue, et si le rejeu a divergé."""
    from reflexion.environnement import Environnement
    from pilote.code_demonstrations import EnregistreurDuPilote, monde_de_la_tache
    tache = _ETAT["taches"][travail["tâche"]]
    sortie = {"travail": travail["nom"], "tâche": tache["id"], "famille": tache["famille"], "pas": [], "issue": None, "divergé": None}
    try:
        monde, tache, tests = monde_de_la_tache(tache)
    except Exception as e:  # noqa: BLE001 — compté
        sortie["issue"] = f"préparation : {type(e).__name__}"
        return zlib.compress(pickle.dumps(sortie))
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    try:
        detail = ""
        for k, (action, retour) in enumerate(travail["prefixe"]):
            r = env.agir(action)
            if r[:300] != retour and sortie["divergé"] is None:
                sortie["divergé"] = k
            detail = r
        if sortie["divergé"] is not None and travail["prefixe"][-1][0] == "lancer_tests" and detail.startswith("ok"):
            sortie["issue"] = "rejeu divergé : le test passe"
            return zlib.compress(pickle.dumps(sortie))
        rec = EnregistreurDuPilote(env, tache, _ETAT["vocabulaire"], _ETAT["jetons"], _ETAT.get("traits", frozenset()))
        profondeur = env.cadre.profondeur
        sortie["profondeur"] = profondeur
        sortie["sorte du cadre"] = env.cadre.sorte
        sortie["issue"] = Correcteur(rec, tache).corriger(detail)
        if profondeur > 0 and sortie["issue"] == "corrigée" and env.cadre.profondeur != profondeur - 1:
            sortie["issue"] = "cadre non rendu"
        for p in rec.pas:
            p["correction"] = travail["nom"]
        sortie["pas"] = rec.pas
    except Exception as e:  # noqa: BLE001 — compté
        sortie["issue"] = f"exception : {type(e).__name__}: {str(e)[:150]}"
    finally:
        env.fermer()
    return zlib.compress(pickle.dumps(sortie))


def travaux(bilans: list[dict], familles=FAMILLES_CORRIGEES, par_tache: int = 3, splits=("train",)) -> list[dict]:
    """Un travail par point d'erreur (au plus `par_tache` par tâche, les premiers) des tâches du train des familles corrigées."""
    sortie = []
    for b in bilans:
        if b.get("split") not in splits or b["famille"] not in familles:
            continue
        traj = b["trajectoire"]
        for k in points_d_erreur(b)[:par_tache]:
            tirage = "" if b.get("tirage") is None else f"#t{b['tirage']}"
            sortie.append({"nom": f"{b['id']}{tirage}@{k}", "tâche": b["id"],
                           "prefixe": [(p["action"], p["retour"]) for p in traj[:k + 1]]})
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="les corrections du pilote sur le code (DAgger)")
    parser.add_argument("--bilans", type=Path, nargs="+", required=True, help="les trajectoires d'une boucle fermée sur le train")
    parser.add_argument("--jeu", choices=("v1", "v2"), default="v2")
    parser.add_argument("--sortie", type=Path, required=True)
    parser.add_argument("--processus", type=int, default=24)
    parser.add_argument("--traits", default="", help="les traits de l'état (ceux du modèle qu'on entraînera)")
    parser.add_argument("--par-tache", type=int, default=3)
    parser.add_argument("--delai", type=float, default=900.0)
    parser.add_argument("--splits", default="train", help="train ; dev,test seulement pour vérifier le correcteur (jamais pour apprendre)")
    parser.add_argument("--correctifs", default="", help="les trous de l'inférence bouchés (precedent,masque ; voir plus haut)")
    arguments = parser.parse_args()
    appliquer_correctifs(arguments.correctifs)
    debut = time.perf_counter()
    from pilote import code_demonstrations
    from pilote.code_boucle import executer_avec_delai
    from pilote.code_demonstrations import preparer
    taches = preparer(arguments.jeu)
    if arguments.jeu == "v1":
        print(code_gel.isoler_pytest(), flush=True)
    _ETAT.update(code_demonstrations._ETAT)
    _ETAT["taches"] = {t["id"]: t for t in taches}
    _ETAT["traits"] = frozenset(x for x in arguments.traits.split(",") if x)
    bilans = [b for chemin in arguments.bilans for b in pickle.load(open(chemin, "rb"))]
    liste = [t for t in travaux(bilans, par_tache=arguments.par_tache, splits=tuple(arguments.splits.split(",")))
             if t["tâche"] in _ETAT["taches"]]
    print(f"{len(liste)} points d'erreur ; préparation {time.perf_counter() - debut:.0f} s", flush=True)
    pas, issues, par_famille, divergences, par_travail = [], Counter(), Counter(), 0, []
    for travail, brut in executer_avec_delai(liste, arguments.processus, arguments.delai, fonction=jouer):
        if brut is None:
            issues["tuée au délai"] += 1
            continue
        r = pickle.loads(zlib.decompress(brut))
        issues[r["issue"] if r["issue"] in ("corrigée",) else str(r["issue"])[:80]] += 1
        par_travail.append((r["travail"], r.get("sorte du cadre"), r.get("profondeur"), r["issue"], travail["prefixe"][-1][1][:200]))
        divergences += r["divergé"] is not None
        if r["issue"] == "corrigée":
            par_famille[r["famille"]] += 1
            pas += r["pas"]
    arguments.sortie.mkdir(parents=True, exist_ok=True)
    with open(arguments.sortie / "train.pkl", "wb") as f:
        pickle.dump(pas, f, protocol=pickle.HIGHEST_PROTOCOL)
    resume = {"points d'erreur": len(liste), "issues": dict(issues.most_common()), "corrigées par famille": dict(par_famille),
              "rejeux divergés": divergences, "pas": len(pas), "pas exclus": sum(bool(p["exclu"]) for p in pas),
              "exclus, raisons": dict(Counter(str(p["exclu"])[:80] for p in pas if p["exclu"]).most_common(20)),
              "traits": sorted(_ETAT["traits"]), "bilans": [str(c) for c in arguments.bilans], "correctifs": sorted(_CORRECTIFS),
              "secondes": round(time.perf_counter() - debut)}
    (arguments.sortie / "resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    (arguments.sortie / "travaux.json").write_text(json.dumps(par_travail, ensure_ascii=False, indent=0), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    import sys
    boucle() if sys.argv[1:2] == ["boucle"] else main()
