"""Les faits d'erreur et les notes de P4 comme nœuds du calque de travail du pilote à graphe (PLAN-FUSION F3, 2 novembre 2026).

À quoi ça sert : l'environnement de réflexion (`reflexion/environnement.py`, P4) écrit dans le calque de la tâche des FAITS que la fenêtre
montre comme des nœuds — `note{sorte, cible, valeur}` (action `noter`), et pour chaque test rouge `erreur_de_test{test, exception, message,
obtenu, attendu, fichier, ligne, fonction, cible, site}`, ses `cadre_d_erreur{rang, fichier, ligne, fonction, cible, site}` (≤ 8) et ses
`valeur_locale{nom, valeur}` (≤ 20). Le calque de travail de F2 (`code_graphe.EtatGraphe`) ne les connaissait pas : un fait de la fenêtre
avait un type inconnu, un texte court qui ne disait que le chemin du test, et ses parties devenaient des arêtes de rôle inconnu. Ici :

1. **chaque fait visible est un nœud du calque** (`EtatGrapheErreurs`), qu'il soit dans la fenêtre ou non : les notes des cadres de la pile,
   les erreurs du dernier `lancer_tests` de chaque cadre, et, par leurs parties, leurs cadres et leurs valeurs locales. Sa ligne : le type
   (`type:erreur_de_test`…), la sorte d'une note (`note:hypothèse`), le rang d'un cadre, son nom (le test, la fonction du cadre, le nom de
   la variable, la sorte de la note) et son texte (l'exception et le message, « obtenu … attendu … », « fichier l. ligne », la valeur) en
   jetons — comme les noms des nœuds du code ;
2. **ses parties sont des arêtes nommées** : `cible` (→ la fonction), `site` (→ l'instruction), `cadre#k` (→ le k-ième cadre), `locale#k`
   (→ la k-ième valeur locale), et le cadre a lui-même `cible` et `site` ; le but du cadre est relié à ses notes (`note`, rang = ordre) et à
   ses erreurs (`erreur`, rang = ordre) ; chaque arête avec son inverse (comme toutes celles du calque) ;
3. **l'action `noter`** (`ConstructeurErreurs`) : la sorte (4), la cible (un élément typé de la fenêtre, ou « - »), puis des paires
   `clé=valeur` (la clé parmi une liste fermée, la valeur pointée — un nom visible, une valeur du but — ou une constante du train), FIN ;
4. **l'ablation `sans_aretes_de_faits`** : les mêmes lignes, mais aucune arête ne touche un fait (le fait reste du texte, comme avant F3) —
   ce qu'on mesure est ce que la propagation DES ERREURS apporte.

Cas concret (jeu v3, dev, `réparation:…voisinage.py:autre_parente.parente:217:comparaison:15613`, `==` muté en `!=`) : après le premier
`lancer_tests`, la fenêtre montre l'erreur `#2147483660 erreur_de_test tests/test_voisinage.py::test_une_autre_parente_accolee :
AssertionError « assert None == 'brother' »` ; dans le calque, ce nœud porte la ligne (type erreur_de_test ; nom « tests/test_voisinage.py::
test_une_autre_… » ; texte « AssertionError assert None == 'brother' obtenu None attendu 'brother' ») et les arêtes `cible` → la fonction du
point d'échec (le test), `cadre#1` → le cadre 1 (« poc/tests/test_voisinage.py l. 51 »), `locale#1` → `titre = 'Robin Gibb'`… ; le but
`réparer` a l'arête `erreur#1` vers ce nœud.

Exemple : `etat = EtatGrapheErreurs(env, obs, vocabulaire, jetons, frozenset({"typee", "graphe", "erreurs"}))` ; `etat.indices_de_faits` →
les lignes qui sont des faits ; `c = ConstructeurErreurs(env, etat)` ; `c.commencer("noter")` ; … ; `c.texte()` →
`noter valeur_retenue #210990 opérateur===`.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from pilote.code_etat import (D_CACHE, G_BUT, G_NOEUD, SORTES_CONNUES, SORTES_EXCLUES, Candidat, Decision, ablations_de, role_et_rang, seau)
from pilote.code_graphe import EtatGraphe
from pilote.code_typee import ConstructeurTypee

TRAIT = "erreurs"                                  # le trait de l'état (gardé avec les démonstrations et le modèle)
ABLATION = "sans_aretes_de_faits"                  # l'ablation : les faits restent des lignes, aucune arête ne les touche
TYPES_DE_FAITS = ("note", "erreur_de_test", "cadre_d_erreur", "valeur_locale")
ROLE_DU_NOM = {"note": "sorte", "erreur_de_test": "test", "cadre_d_erreur": "fonction", "valeur_locale": "nom"}     # `Environnement.nom_de`
ROLES_DE_FAITS = ("cadre", "locale", "erreur", "note")       # les rôles d'arête ajoutés (`cible` et `site` sont déjà des rôles de tâche)
SORTES_DE_NOTE = ("hypothèse", "étape", "valeur_retenue", "à_vérifier")
# les clés qu'une note peut porter (celles des solveurs, rapport P4 §7) ; `argument` prend un rang (`argument#1=nom`)
CLES_DE_NOTE = ("nom", "valeur", "ancien", "nouveau", "appelants", "enveloppe", "fichiers", "fonction_fautive", "décision", "premier",
                "second", "rang", "opérateur", "texte", "argument", "négation")
RANGS_DE_CLE = 4                                   # argument#1 … argument#4
PAIRES_MAX = 4                                     # paires clé=valeur au plus dans une note du pilote (les solveurs en écrivent 1 à 4 ;
#                                                    l'ordre : `premier=source rang=1 second=cible rang=2`, une clé peut revenir)
NOTES_LUES = 8                                     # notes d'un cadre reliées à son but (les dernières)
ERREURS_LUES = 3                                   # erreurs d'un cadre reliées à son but (`controles.TESTS_TRACES` = 3)
LOCALES_LUES = 12                                  # valeurs locales ajoutées par erreur (20 écrites au plus)
CADRES_LUS = 8


def cles_de_note_etendues() -> list[str]:
    return [c for c in CLES_DE_NOTE if c != "argument"] + [f"argument#{k}" for k in range(1, RANGS_DE_CLE + 1)]


def amorcer_erreurs(vocabulaire, env=None) -> None:
    """Les symboles de F3 : les types des faits, les rôles d'arête des faits (avec leurs inverses), la sorte `noter`, les sortes de note,
    les clés de note."""
    from pilote.code_graphe import INVERSE
    for t in TYPES_DE_FAITS:
        vocabulaire.id(f"type:{t}")
    for r in ROLES_DE_FAITS:
        vocabulaire.id(f"arête:{r}")
        vocabulaire.id(f"arête:{r}{INVERSE}")
    vocabulaire.id("sorte:noter")
    for s in SORTES_DE_NOTE:
        vocabulaire.id(f"note:{s}")
    for c in CLES_DE_NOTE:
        vocabulaire.id(f"clé:{c}")


# ═══════════════════════════════ l'état : les faits comme nœuds ═══════════════════════════════

class EtatGrapheErreurs(EtatGraphe):
    """`EtatGraphe` où les faits de P4 sont des nœuds à part entière (voir l'en-tête). `indices_de_faits` : les lignes qui sont des faits
    (pour l'ablation à l'entraînement) ; avec le trait `ablation:sans_aretes_de_faits`, aucune arête ne touche un fait."""

    def __init__(self, env, obs: dict, vocabulaire, jetons, traits: frozenset = frozenset(), voisinage=None):
        self._sans_aretes_de_faits = ABLATION in ablations_de(traits)
        traits = frozenset(t for t in traits if t != f"ablation:{ABLATION}")    # pas une ablation de lignes (`ablater_lignes`)
        self._faits: set[int] = set()
        super().__init__(env, obs, vocabulaire, jetons, traits, voisinage)

    # ── les lignes ──
    def ligne_de_noeud(self, n: int, genre: int = G_NOEUD, position: int = 0, role: str = "", drapeaux: int = 0) -> list[int]:
        if n in self.env.visibles:
            self._precharger_la_fenetre()
            return self.ligne_de_fait(n, genre, role, drapeaux)
        return super().ligne_de_noeud(n, genre, position, role, drapeaux)

    def ligne_de_fait(self, n: int, genre: int = G_NOEUD, role: str = "", drapeaux: int = 0) -> list[int]:
        """La ligne d'un fait de P4 : symboles type et (sorte de la note | rôle sous lequel on l'atteint) ; catégories : rang (du cadre,
        de la locale, de la note), 0, nombre de parties, 0 ; nom et texte (voir l'en-tête)."""
        env = self.env
        type_ = env.visibles[n][0]
        v = lambda r: self.valeur_de_fait(n, r)  # noqa: E731
        base, rang = role_et_rang(role)
        second = f"rôle:{base}" if base else None
        nom, texte = v(ROLE_DU_NOM[type_]), None
        if type_ == "note":
            second = f"note:{v('sorte')}"
            texte = v("valeur")
        elif type_ == "erreur_de_test":
            morceaux = [v("exception"), v("message")]
            if v("obtenu") is not None or v("attendu") is not None:
                morceaux += ["obtenu", v("obtenu"), "attendu", v("attendu")]
            texte = " ".join(x for x in morceaux if x)
        elif type_ == "cadre_d_erreur":
            r = v("rang")
            rang = int(r) if r and str(r).isdigit() else rang
            texte = f"{v('fichier') or ''} l. {v('ligne') or ''}"
        elif type_ == "valeur_locale":
            texte = v("valeur")
        self._faits.add(n)
        parties = len(self.voisinage.parties(n)) if type_ in ("erreur_de_test", "cadre_d_erreur", "note") else 0
        return self.ligne(genre, [f"type:{type_}", second], [rang, 0, seau(parties), 0], drapeaux & D_CACHE, nom, texte)

    def valeur_de_fait(self, n: int, role: str) -> str | None:
        """La valeur en texte d'une partie d'un fait visible : par les parties préchargées de takalaya (D155 `version_neighbors`, une lecture
        pour tous les faits du pas : `VoisinageTakalaya.valeur_de_fait`) quand le voisinage les a, par `Journal.valeur` (un appel
        `version_parts` par fait et par rôle) sinon."""
        lire = getattr(self.voisinage, "valeur_de_fait", None)
        return lire(n, role) if lire is not None else self.env.journal.valeur(n, role)

    # ── les arêtes ──
    def _arete(self, s: int, t: int, role: str, rang: int = 0) -> None:
        if self._sans_aretes_de_faits and s >= 0 and t >= 0 and (self._est_un_fait(s) or self._est_un_fait(t)):
            return
        super()._arete(s, t, role, rang)

    def _est_un_fait(self, k: int) -> bool:
        n = self.noeud_de_la_ligne(k)
        return n is not None and n in self.env.visibles

    def _construire(self) -> None:
        super()._construire()
        self._lier_les_faits_de_p4()
        for n, k in self.index_du_voisin.items():          # les faits ajoutés comme voisins sont pointables par leur ligne
            self.index_du_noeud.setdefault(n, len(self.elements) + k)

    def _lier_les_faits_de_p4(self) -> None:
        """Le but de chaque cadre → ses notes (`note#k`) et ses erreurs (`erreur#k`) ; puis les parties de chaque fait du calque (cible, site,
        cadre#k, locale#k ; celles d'un cadre à son tour), en largeur, jusqu'aux feuilles (valeurs locales)."""
        env = self.env
        buts = [k for k, e in enumerate(self.elements) if e.ligne[0] == G_BUT]
        precharger = getattr(self.voisinage, "precharger_faits", None)
        if precharger is not None:              # D155 : les parties de tous les faits du pas (et de leurs cadres, valeurs locales) en deux lectures
            precharger([f for cadre in env.pile for f in env.notes if env.visibles.get(f, (None, None))[1] == cadre.calque]
                       + [f for cadre in env.pile for f in env.erreurs_du_cadre.get(cadre.calque, [])[:ERREURS_LUES]]
                       + [e.noeud for e in self.elements if e.noeud is not None and e.noeud in env.visibles])
        for k_cadre, cadre in enumerate(env.pile):
            if k_cadre >= len(buts):
                break
            b = buts[k_cadre]
            notes = [f for f in env.notes if env.visibles.get(f, (None, None))[1] == cadre.calque][-NOTES_LUES:]
            for rang, f in enumerate(notes, 1):
                self._arete(b, self._ajouter_voisin(f), "note", rang)
            for rang, f in enumerate(env.erreurs_du_cadre.get(cadre.calque, [])[:ERREURS_LUES], 1):
                self._arete(b, self._ajouter_voisin(f), "erreur", rang)
        pile = [e.noeud for e in self.elements if e.noeud is not None and e.noeud in env.visibles]
        pile += [e.noeud for e in self.voisins if e.noeud in env.visibles]
        vus: set[int] = set()
        while pile:
            n = pile.pop(0)
            if n in vus:
                continue
            vus.add(n)
            k = self._rang(n)
            if k < 0:
                continue
            locales = 0
            for role, x in self.voisinage.parties(n):
                base, rang = role_et_rang(role)
                if base == "locale":
                    locales += 1
                    if locales > LOCALES_LUES:
                        continue
                if base == "cadre" and rang > CADRES_LUS:
                    continue
                kx = self._ajouter_voisin(x, role)
                self._arete(k, kx, base or "partie", rang)
                if x in env.visibles and x not in vus:
                    pile.append(x)

    @property
    def indices_de_faits(self) -> list[int]:
        """Les indices de ligne (éléments puis voisins) qui sont des faits de P4."""
        visibles = self.env.visibles
        sortie = [k for k, e in enumerate(self.elements) if e.noeud is not None and e.noeud in visibles]
        n = len(self.elements)
        sortie += [n + k for k, e in enumerate(self.voisins) if e.noeud in visibles]
        return sortie

    def lisible(self) -> str:
        """Le calque en clair (pour lire un cas) : chaque nœud avec son type et son nom, chaque arête avec son rôle."""
        env = self.env
        lignes = []
        for k in range(len(self.elements) + len(self.voisins)):
            n = self.noeud_de_la_ligne(k)
            if n is None:
                g = self.elements[k].ligne[0]
                lignes.append(f"  {k:3d} fait de la tâche (genre {g})")
                continue
            fait = " [fait P4]" if n in env.visibles else ""
            lignes.append(f"  {k:3d} #{n} {env.type_de(n)} {env.nom_de(n) or ''} « {env.court(n)[:50]} »{fait}")
        for s, t, role, rang in self._aretes:
            lignes.append(f"  {s} →{role}{'#' + str(rang) if rang else ''}→ {t}")
        return "\n".join(lignes)


# ═══════════════════════════════ le constructeur : l'action `noter` ═══════════════════════════════

class ConstructeurErreurs(ConstructeurTypee):
    """`ConstructeurTypee` qui sait écrire `noter <sorte> <#n|-> <clé=valeur …>` (voir l'en-tête) et propose les sortes du jeu v3
    (`SORTES_DU_PILOTE_V3`) : `noter` en plus des 21 du v2 (`op:déplacer` n'est pas écrit : pas de tâche apprenable qui l'emploie)."""

    def sortes_permises(self) -> list[str]:
        from reflexion.lecture import SORTES_DU_PILOTE_V3, masque_des_sortes
        masque = masque_des_sortes(self.permis, SORTES_DU_PILOTE_V3)
        sortie = []
        for s, ok in zip(SORTES_DU_PILOTE_V3, masque):
            if not ok or s in SORTES_EXCLUES or (s not in SORTES_CONNUES and s != "noter"):
                continue
            self.commencer(s)
            if self._premiere_decision_possible():
                sortie.append(s)
            self._premieres[s] = self._decision_courante
        return sortie

    def _en_note(self) -> bool:
        m = self.etat_machine
        return self.sorte == "noter" and m.get("texte_en_cours") is None and m.get("édition") is None

    def _calculer_decision(self) -> Decision | None:
        if self._en_note():
            return self._decision_noter()
        return super()._calculer_decision()

    def _decision_noter(self) -> Decision | None:
        m, p = self.etat_machine, self.permis.get("noter", {})
        ph = m["phase"]
        if ph == 0:
            return Decision("mode", [Candidat(("mode", s), symbole=f"note:{s}") for s in p.get("sortes", SORTES_DE_NOTE)])
        if ph == 1:
            return Decision("cible", self.noeuds_du_permis(p.get("cibles", [])) + [Candidat(("sans_cible",), symbole="mot:FIN")])
        if ph == 2:
            cands = [Candidat(("fin",), symbole="mot:FIN")]
            if len(m.get("paires", [])) < PAIRES_MAX:
                for cle in cles_de_note_etendues():
                    base, rang = role_et_rang(cle)
                    if self.valeurs_de_note(cle):
                        cands.append(Candidat(("clé", cle), symbole=f"clé:{base}", rang=rang))
            return Decision("clé", cands)
        if ph == 3:
            return Decision("valeur", self.valeurs_de_note(m["cle"]), f"clé:{role_et_rang(m['cle'])[0]}")
        return None

    def valeurs_de_note(self, cle: str) -> list[Candidat]:
        """Les valeurs qu'une note peut porter pour cette clé, sans blanc, dans l'ordre qui survit à la borne `CANDIDATS_MAX` : les valeurs du
        but, les NOMS des nœuds visibles (`mot:nom` : la fonction examinée, l'argument retiré…), les constantes du train (`val:clé=valeur`), puis
        les attributs visibles. (Les constantes d'abord — l'ordre de `Constructeur.valeurs` — poussaient les noms visibles hors des 384 places :
        444 notes de réparation et 129 de faute exclues des démonstrations du 2 novembre à 04 h.)"""
        if not hasattr(self, "_valeurs_de_note"):
            self._valeurs_de_note = {}
        if cle in self._valeurs_de_note:
            return self._valeurs_de_note[cle]
        from pilote.code_etat import CANDIDATS_MAX, _BLANC
        sortie = [Candidat(("valeur", texte), element=k, texte=texte) for _, texte, k in self.etat.valeurs]
        visibles = self._valeurs_des_visibles()
        sortie += [c for c in visibles if c.symbole == "mot:nom"]
        sortie += [Candidat(("valeur", texte), symbole=f"val:{cle}={texte}", texte=texte) for texte in self.v.constantes.get(cle, [])]
        sortie += [c for c in visibles if c.symbole != "mot:nom"]
        sortie = [c for c in sortie if c.texte is not None and not _BLANC.search(c.texte)]
        self._valeurs_de_note[cle] = sortie[:CANDIDATS_MAX]
        return self._valeurs_de_note[cle]

    def choisir(self, i: int) -> None:
        if not self._en_note():
            return super().choisir(i)
        d = self._derniere = self.decision()
        c = d.candidats[i]
        self.choix.append(c)
        self._decision_a_jour = False
        m = self.etat_machine
        if m["phase"] == 2:
            if c.cle[0] == "fin":
                m["phase"] = 4
            else:
                m["cle"] = c.cle[1]
                m["phase"] = 3
            return
        if m["phase"] == 3:
            m.setdefault("paires", []).append((m["cle"], c))
            m["phase"] = 2
            return
        m["phase"] += 1

    def texte(self) -> str:
        if self.sorte == "noter":
            c, m = self.choix, self.etat_machine
            cible = "-" if c[1].cle[0] == "sans_cible" else self.reference(c[1].cle[1])
            return " ".join([f"noter {c[0].cle[1]} {cible}"] + [f"{k}={x.texte}" for k, x in m.get("paires", [])])
        return super().texte()


def cles_de_noter(env, action: str) -> list[tuple]:
    """`noter hypothèse #210952 fonction_fautive=parente` → [("mode", "hypothèse"), ("noeud", 210952), ("clé", "fonction_fautive"),
    ("valeur", "parente"), ("fin",)] (les clés dans l'ordre des décisions de `ConstructeurErreurs`)."""
    mots = action.split()
    cles: list[tuple] = [("mode", mots[1] if len(mots) > 1 else "")]
    cles.append(("sans_cible",) if len(mots) < 3 or mots[2] == "-" else ("noeud", env.noeud_du_repere(mots[2])))
    for mot in mots[3:]:
        k, _, v = mot.partition("=")
        cles += [("clé", k), ("valeur", v)]
    return cles + [("fin",)]


# ═══════════════════════════════ les tâches de réparation du jeu v3 ═══════════════════════════════

JEU_V3 = Path(__file__).resolve().parent.parent / "data" / "jeux" / "reflexion-v3"


def taches_de_reparation_du_jeu(monde, index, jeu: Path = JEU_V3, splits=("train", "dev", "test")) -> tuple[list[dict], dict]:
    """Les tâches `réparation` du jeu v3, refaites depuis ses lignes : le jsonl n'a pas le texte muté (`textes_modifiés`, retiré à
    l'écriture) ; il se refait par `taches.mutations_de` — la même sorte, la même ligne, le même octet de début donnent la même preuve. Le
    contrôle (les tests cassés) manque aussi : il est refait dans l'ouvrier (`controle_de_reparation`, pytest en cache). Rend (tâches,
    bilan : lignes lues, refaites, sans texte muté)."""
    import pickle
    from reflexion.taches import definition_de, index_parties, mutations_de
    garde = jeu.parent / "pilote" / "code-v3-graphe" / f"taches_de_reparation.{'-'.join(splits)}.pkl"    # 2 400 preuves : ~8 min
    if garde.exists():
        return pickle.loads(garde.read_bytes())
    m = monde.m
    sortie, bilan = [], {"lignes": 0, "refaites": 0, "sans texte muté": 0, "fonction introuvable": 0}
    for split in splits:
        with gzip.open(jeu / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                if '"famille": "réparation"' not in ligne:
                    continue
                t = json.loads(ligne)
                if t["famille"] != "réparation":
                    continue
                bilan["lignes"] += 1
                chemin, qualifie, x = t["fichier"], t["fonction"], t["mutation"]
                try:
                    fonction = monde.repondeur.calque(chemin, qualifie)
                    nom = m.name(fonction)
                    nom_noeud = next(c for role, c in index_parties(monde, fonction) if role == "nom")
                    texte = index.textes[chemin]
                    definition = definition_de(texte, m.span_line(nom_noeud), nom)
                except Exception:  # noqa: BLE001 — comptée
                    definition = None
                if definition is None:
                    bilan["fonction introuvable"] += 1
                    continue
                mute = None
                for y in mutations_de(texte, definition, f"réparation:{chemin}:{qualifie}"):
                    if y["sorte"] == x["sorte"] and y["ligne"] == x["ligne"] and y.get("début") == x["début"] and y.get("type") == x.get("type"):
                        mute = y["preuve"]()
                        break
                if mute is None:
                    bilan["sans texte muté"] += 1
                    continue
                bilan["refaites"] += 1
                sortie.append({"id": t["id"], "famille": "réparation", "fichier": chemin, "fonction": qualifie, "split": t["split"], "erreur": None,
                               "mutation": x, "textes_modifiés": {chemin: mute}, "cibles_pytest": t["cibles_pytest"], "touchés": t["touchés"],
                               "N": t.get("N"), "but": {"sorte": "réparer", "nom": t["but"]["nom"]}, "trace": t.get("trace"),
                               "ligne fautive dans la trace": t.get("ligne fautive dans la trace")})
    garde.parent.mkdir(parents=True, exist_ok=True)
    garde.write_bytes(pickle.dumps((sortie, bilan)))
    return sortie, bilan


def controle_de_reparation(tache: dict, copie, index) -> dict:
    """Le contrôle d'une tâche de réparation refait : les tests que la mutation casse (`recherche.tuer` : pytest sur l'original puis sur le
    texte muté, tous deux en cache depuis le jeu v3) et leurs identifiants pytest."""
    from reflexion import recherche as R
    from reflexion.controles import identifiant_pytest
    tuee = R.tuer(tache, copie, index.textes)
    fichiers = index.monde.fichiers
    return {"cassés": tuee["cassés"], "identifiants": [identifiant_pytest(n, fichiers) for n in tuee["cassés"]]}


def retirer_les_aretes_de_faits(aretes, faits) -> object:
    """L'ablation à l'entraînement : les arêtes [M, 4] dont la source ou la cible est une ligne de fait sont retirées."""
    import numpy as np
    if aretes is None or not len(aretes) or not faits:
        return aretes
    a = np.asarray(aretes)
    f = np.isin(a[:, 0], list(faits)) | np.isin(a[:, 1], list(faits))
    return a[~f]


# ═══════════════════════════════ le bilan d'une boucle fermée sur la réparation ═══════════════════════════════

def bilan_reparation(trajectoires: Path, jeu: Path = JEU_V3) -> dict:
    """La réussite d'une boucle fermée (`code_boucle`, `<nom>.trajectoires.pkl`) sur les tâches de réparation, découpée par sorte de mutation
    (l'avant-dernier champ de l'id : `…:217:comparaison:15613`) et selon que la ligne fautive est dans les faits d'erreur (`ligne fautive dans
    la trace` du jeu v3 : un cadre de la trace a le fichier et la ligne de la mutation). Rend aussi les pas par tâche et les `noter` joués."""
    import pickle
    bilans = pickle.load(open(trajectoires, "rb"))
    ligne_dans_la_trace = {}
    for split in ("train", "dev", "test"):
        with gzip.open(jeu / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                if '"famille": "réparation"' in ligne:
                    t = json.loads(ligne)
                    ligne_dans_la_trace[t["id"]] = bool(t.get("ligne fautive dans la trace"))
    sortie: dict = {"tâches": 0, "réussies": 0, "par mutation": {}, "par ligne fautive dans les faits": {}, "par split": {},
                    "noter joués": 0, "notes par tâche": 0.0, "pas par tâche (médiane)": 0}
    pas = []
    for b in bilans:
        if b["famille"] != "réparation":
            continue
        sorte = b["id"].split(":")[-2]
        dans = ligne_dans_la_trace.get(b["id"])
        cle_ligne = "oui" if dans else "non" if dans is not None else "?"
        for groupe, cle in (("par mutation", sorte), ("par ligne fautive dans les faits", cle_ligne), ("par split", b["split"])):
            c = sortie[groupe].setdefault(cle, {"tâches": 0, "réussies": 0})
            c["tâches"] += 1
            c["réussies"] += int(b["réussie"])
        sortie["tâches"] += 1
        sortie["réussies"] += int(b["réussie"])
        sortie["noter joués"] += sum(1 for p in b["trajectoire"] if p.get("sorte") == "noter")
        pas.append(b["pas"])
    if sortie["tâches"]:
        sortie["notes par tâche"] = round(sortie["noter joués"] / sortie["tâches"], 2)
        sortie["pas par tâche (médiane)"] = sorted(pas)[len(pas) // 2]
    for groupe in ("par mutation", "par ligne fautive dans les faits", "par split"):
        for c in sortie[groupe].values():
            c["%"] = round(100 * c["réussies"] / max(1, c["tâches"]), 1)
    return sortie


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="F3 : le bilan d'une boucle fermée sur la réparation, par mutation et par ligne fautive")
    parser.add_argument("trajectoires", type=Path)
    parser.add_argument("--jeu", type=Path, default=JEU_V3)
    arguments = parser.parse_args()
    print(json.dumps(bilan_reparation(arguments.trajectoires, arguments.jeu), ensure_ascii=False, indent=1))
