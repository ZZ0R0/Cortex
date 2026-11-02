"""La réflexion par essais côté pilote (PLAN-INTELLIGENCE P5, volet « hypothèse / test / retour » ; 2 novembre 2026).

À quoi ça sert : trois défauts lus sur la boucle fermée de F3 (`docs/rapports-agents/2026-11-02-plan-fusion-f3-erreurs-notes.md` §5, §8) —
(1) le pilote ne joue qu'UN essai de réparation (ses démonstrations n'en ont qu'un) : le solveur bruité (`reflexion/solveur_bruite.py`)
    en fournit à deux essais ; ici, la borne d'essais en boucle fermée (`PiloteEssais.essais_max`) ;
(2) une note juste n'est pas relue : le pilote note `valeur_retenue texte=1` puis écrit `texte=3` (la valeur actuelle) — parce que la valeur
    d'une note n'est PAS un candidat pointable : `Constructeur._valeurs_des_visibles` fait de la note un candidat `attr:valeur` au texte
    « texte=1 », jamais « 1 ». Ici, `ConstructeurEssais` ajoute, en tête des candidats de la décision `valeur`, la valeur de chaque paire
    `clé=valeur` des notes du calque (symbole `note:<clé>`, élément = la ligne de la note) et le nom et la valeur de chaque `valeur_locale` de
    la trace (`locale:nom`, `locale:valeur`) ; et `EtatGrapheEssais` relie par une arête `même_valeur` la note (ou la locale) aux nœuds du
    calque qui portent déjà ce texte (un littéral `1`, un paramètre `nom`) — la jointure « même texte » de `code_graphe.cle_de_nom` (celle de
    takalaya D151 `name_keys`, en Python) ;
(3) les sortes de l'essai : voir `code_essais_entrainer.py` (le poids des familles).

Ce qu'on aurait dans le calque, sur le cas (2) : la ligne 7 est la note « valeur_retenue : texte=1 — #210975 littéral » ; la ligne 3 est le
littéral `3` (le site muté) ; la décision `valeur / attr:texte` du `copier` propose en premier `1` (élément 7, symbole `note:texte`), puis les
constantes `3`, `1`, `2`… ; une arête `même_valeur` relie la ligne 7 à toute ligne dont le texte court est `1` (ici aucune : la bonne valeur
n'est plus dans le code — c'est justement pourquoi la note doit être relue).

Trait de l'état : `notes_pointables` (gardé avec les démonstrations et le modèle ; `code_etat.TRAITS` n'est pas modifié : ce module n'est
employé que par `code_essais_demonstrations`, `code_essais_entrainer`, `code_essais_boucle`).

Exemple : `v = vocabulaire_etendu(Vocabulaire.lire(dossier / "vocabulaire.json"))` ; `etat = EtatGrapheEssais(env, obs, v, jetons, TRAITS)` ;
`c = ConstructeurEssais(env, etat)` ; `c.commencer("op:copier")` … ; `c.valeurs("texte")[0].symbole` → `note:texte`.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from code_python.convention import valeur_en_texte
from pilote.code_etat import CANDIDATS_MAX, Candidat, Vocabulaire
from pilote.code_graphe import INVERSE
from pilote.code_graphe_erreurs import CLES_DE_NOTE, ERREURS_LUES, LOCALES_LUES, ConstructeurErreurs, EtatGrapheErreurs
from pilote.code_texte import CLES_IDENTIFIANT, CLES_TEXTE_LIBRE, fin_permise, sorte_du_litteral, type_en_cours

TRAIT = "notes_pointables"
TRAITS = frozenset({"typee", "graphe", "erreurs", TRAIT})
ROLE_MEME_VALEUR = "même_valeur"
MEME_VALEUR_MAX = 8                        # arêtes `même_valeur` au plus par fait
SYMBOLES_ESSAIS = tuple([f"note:{c}" for c in CLES_DE_NOTE] + ["locale:nom", "locale:valeur", f"arête:{ROLE_MEME_VALEUR}",
                                                               f"arête:{ROLE_MEME_VALEUR}{INVERSE}"])
# quelles clés de note nourrissent quelle clé de valeur d'une opération
CLES_DE_NOTE_VERS_VALEUR = {"texte": ("texte", "valeur", "ancien", "nouveau"), "nom": ("nom", "argument", "valeur", "ancien", "nouveau"),
                            "nom_neuf": ("nom", "argument", "ancien", "nouveau"), "opérateurs": ("opérateur",), "opérateur": ("opérateur",)}
_IDENTIFIANT = re.compile(r"^[A-Za-z_][A-Za-z_0-9]*$")


def solveur_bruite():
    """Le module `reflexion/solveur_bruite.py` de l'arbre de travail, chargé par son chemin : les démonstrations tournent sur un GEL du code
    (`code_gel.installer` met `gel-<sha>/poc` en tête de `sys.path`, donc `reflexion` est celui du jeu v3, sans ce module neuf) ; chargé ainsi, il
    importe `reflexion.solveurs` et `code_python.convention` du gel, comme le reste de la démonstration."""
    import importlib.util
    import sys
    nom = "solveur_bruite_vivant"
    if nom in sys.modules:
        return sys.modules[nom]
    chemin = Path(__file__).resolve().parent.parent / "reflexion" / "solveur_bruite.py"
    spec = importlib.util.spec_from_file_location(nom, chemin)
    module = importlib.util.module_from_spec(spec)
    sys.modules[nom] = module
    spec.loader.exec_module(module)
    return module


def vocabulaire_etendu(v: Vocabulaire) -> Vocabulaire:
    """Le vocabulaire des démonstrations F3 (`code-v3-graphe/vocabulaire.json`) avec les symboles de ce module ajoutés EN FIN : les ids des
    symboles déjà là ne bougent pas, les démonstrations F3 des autres familles restent lisibles par le réseau entraîné avec celui-ci."""
    symboles = list(v.symboles) + [s for s in SYMBOLES_ESSAIS if s not in v.index]
    sortie = Vocabulaire(symboles, v.constantes, v.attributs_de_calque)
    return sortie


def paires_d_une_note(valeur: str | None) -> list[tuple[str, str]]:
    """« argument#1=nom texte=3 » → [("argument", "nom"), ("texte", "3")] (la clé sans son rang)."""
    sortie = []
    for mot in (valeur or "").split():
        k, sep, x = mot.partition("=")
        if sep and x:
            sortie.append((k.partition("#")[0], x))
    return sortie


def textes_de_la_valeur(cle: str, x: str) -> list[str]:
    """Les écritures qu'une valeur notée peut prendre dans une opération, pour une clé : `1` et `"1"` pour un texte de littéral (le JSON et
    le nu, `valeur_en_texte`), `"=="` et `["=="]` pour un opérateur de comparaison (l'attribut ordonné en liste pour `créer`), le mot nu pour
    un nom."""
    if cle.startswith("opérateurs"):
        return [valeur_en_texte(x), json.dumps([x])]
    if cle == "opérateur":
        return [x]
    sortie = [x]
    if (j := valeur_en_texte(x)) != x:
        sortie.append(j)
    return sortie


# ═══════════════════════════════ l'état : l'arête « même valeur » ═══════════════════════════════

class EtatGrapheEssais(EtatGrapheErreurs):
    """`EtatGrapheErreurs` plus, avec le trait `notes_pointables`, une arête `même_valeur` d'une note (ou d'une valeur locale) vers les nœuds
    du calque dont la clé de nom (`cle_de_nom` : le nom d'un nœud nommé, le texte court d'un littéral) est l'une de ses valeurs."""

    def _construire(self) -> None:
        super()._construire()
        if TRAIT in self.traits:
            self._lier_les_memes_valeurs()

    def valeurs_d_un_fait(self, n: int) -> list[str]:
        """Les textes qu'un fait porte : les valeurs des paires d'une note ; le nom et la valeur d'une valeur locale (sans ses guillemets
        aussi : `'Robin Gibb'` et `Robin Gibb`) ; l'obtenu et l'attendu d'une erreur de test."""
        env = self.env
        type_ = env.visibles.get(n, (None, None))[0]
        j = env.journal
        if type_ == "note":
            return [x for _, x in paires_d_une_note(j.valeur(n, "valeur"))]
        if type_ == "valeur_locale":
            x = j.valeur(n, "valeur") or ""
            return [t for t in (j.valeur(n, "nom"), x, x.strip("'\"")) if t]
        if type_ == "erreur_de_test":
            return [t for t in (j.valeur(n, "obtenu"), j.valeur(n, "attendu")) if t]
        return []

    def _lier_les_memes_valeurs(self) -> None:
        groupes: dict[str, list[int]] = {}
        for k, n in self.noeuds_du_calque():
            if n in self.env.visibles:
                continue
            cle = self.cle_de_nom(n)
            if cle:
                groupes.setdefault(cle, []).append(k)
                nu = cle.strip("'\"")
                if nu and nu != cle:
                    groupes.setdefault(nu, []).append(k)
        if not groupes:
            return
        for k in self.indices_de_faits:
            n = self.noeud_de_la_ligne(k)
            if n is None:
                continue
            vus: set[int] = set()
            for x in self.valeurs_d_un_fait(n):
                for kx in groupes.get(x, ()):
                    if kx not in vus and len(vus) < MEME_VALEUR_MAX:
                        vus.add(kx)
                        self._arete(k, kx, ROLE_MEME_VALEUR)


# ═══════════════════════════════ le constructeur : la valeur notée est un candidat ═══════════════════════════════

class ConstructeurEssais(ConstructeurErreurs):
    """`ConstructeurErreurs` où la décision `valeur` d'une opération propose EN TÊTE les valeurs des notes et des valeurs locales du calque,
    pointées par la ligne du fait (voir l'en-tête). Sans le trait `notes_pointables` dans l'état : le constructeur de F3."""

    def _candidats_des_faits(self, cle: str) -> list[Candidat]:
        if TRAIT not in self.etat.traits or not self.sorte.startswith("op:"):
            return []
        if not hasattr(self, "_faits_valeurs"):
            self._faits_valeurs = {}
        if cle in self._faits_valeurs:
            return self._faits_valeurs[cle]
        env, etat = self.env, self.etat
        base = cle.partition("#")[0]
        type_, sorte = type_en_cours(self), sorte_du_litteral(self)
        if self.sorte == "op:renommer":
            type_ = "nom"
        voulues = CLES_DE_NOTE_VERS_VALEUR.get(base, ())
        sortie: list[Candidat] = []
        vus: set[str] = set()

        def ajouter(fait: int, symbole: str, x: str) -> None:
            k = etat._rang(fait)
            if k < 0:
                return
            for texte in textes_de_la_valeur(base, x):
                if texte in vus or (base in CLES_TEXTE_LIBRE and not fin_permise(base, type_, sorte, texte)):
                    continue
                if base in CLES_IDENTIFIANT and not _IDENTIFIANT.match(texte):
                    continue
                vus.add(texte)
                sortie.append(Candidat(("valeur", texte), element=k, symbole=symbole, texte=texte))

        notes = env.notes_visibles() if hasattr(env, "notes_visibles") else []
        for fait in reversed(notes):                                   # la dernière note d'abord : c'est elle qui guide l'écriture
            for k_note, x in paires_d_une_note(env.journal.valeur(fait, "valeur")):
                if k_note in voulues:
                    ajouter(fait, f"note:{k_note}", x)
        if base in ("nom", "nom_neuf", "texte"):
            for erreur in env.erreurs_du_cadre.get(env.cadre.calque, [])[:ERREURS_LUES]:
                for fait in env.sous_faits(erreur, "valeur_locale")[:LOCALES_LUES]:
                    if base in ("nom", "nom_neuf"):
                        ajouter(fait, "locale:nom", env.journal.valeur(fait, "nom") or "")
                    else:
                        ajouter(fait, "locale:valeur", env.journal.valeur(fait, "valeur") or "")
        self._faits_valeurs[cle] = sortie
        return sortie

    def valeurs(self, cle: str) -> list[Candidat]:
        base = super().valeurs(cle)
        extra = self._candidats_des_faits(cle)
        if not extra:
            return base
        speciaux = [c for c in base if c.symbole in ("mot:éditer", "mot:texte", "mot:prose")]
        ordinaires = [c for c in base if c.symbole not in ("mot:éditer", "mot:texte", "mot:prose")]
        return (extra + ordinaires)[:CANDIDATS_MAX - 2] + speciaux


# ═══════════════════════════════ l'état et le constructeur pour ces traits ═══════════════════════════════

def etat_de_essais(env, obs: dict, vocabulaire, jetons, traits: frozenset):
    """`EtatGrapheEssais` avec le trait `notes_pointables` ; sinon l'état de F2 / F3 (`code_graphe.etat_de`)."""
    if TRAIT in traits:
        return EtatGrapheEssais(env, obs, vocabulaire, jetons, traits)
    from pilote.code_graphe import etat_de
    return etat_de(env, obs, vocabulaire, jetons, traits)


def constructeur_de_essais(env, etat, traits: frozenset, alphabet: dict | None = None, tok=None):
    if TRAIT in traits:
        return ConstructeurEssais(env, etat, alphabet, tok)
    from pilote.code_demonstrations import constructeur_de
    return constructeur_de(env, etat, traits, alphabet, tok)


# ═══════════════════════════════ les essais en boucle fermée ═══════════════════════════════

def essais_rates(env) -> int:
    """Les essais ratés du cadre courant : les `lancer_tests` en échec joués après au moins une écriture depuis le dernier `rembobiner` /
    `essayer` (comme `solveur_bruite.essais_d_une_trajectoire`, sur les faits `retour` du calque du cadre)."""
    j = env.journal
    essais, ecrit = 0, False
    for fait in j.membres(env.cadre.calque, "retour"):
        a = j.valeur(fait, "action") or ""
        if a.startswith("<op>"):
            ecrit = True
        elif a == "lancer_tests":
            if ecrit and (j.valeur(fait, "verdict") or "ok") != "ok":
                essais += 1
        elif a in ("rembobiner", "essayer") or a.startswith("rendre"):
            ecrit = False
    return essais


class PiloteEssais:
    """Le pilote de `code_boucle.Pilote` avec l'état et le constructeur de ce module, et une borne d'essais : au-delà de `essais_max` essais
    ratés dans le cadre, seules `rembobiner` et `rendre` restent (la tâche est rendue « échec » : c'est la mesure « réparation avec 1, 2 ou
    3 essais » ; rien = la politique du pilote décide seule). Construit par `envelopper(pilote, essais_max)`."""

    def __init__(self, pilote, essais_max: int | None = None):
        self.p = pilote
        self.essais_max = essais_max
        self.r, self.v, self.j, self.traits, self.rapide = pilote.r, pilote.v, pilote.j, pilote.traits, pilote.rapide
        self.alphabet, self.tok, self.graphe = pilote.alphabet, pilote.tok, pilote.graphe
        self.p.etat_de = self.etat_de                      # `Pilote.agir` / `agir_rapide` appellent self.etat_de / self.constructeur_de
        self.p.constructeur_de = self.constructeur_de

    def etat_de(self, env, obs: dict):
        return etat_de_essais(env, obs, self.v, self.j, self.traits)

    def constructeur_de(self, env, etat):
        from pilote.code_boucle import premier_de_meme_cle
        from pilote.code_etat import caches_du_pilote
        c = constructeur_de_essais(env, etat, self.traits, self.alphabet, self.tok)
        choisir = c.choisir

        def choisir_et_relever(i: int) -> None:
            # la mesure « notes pointées » : à une décision `valeur` d'une écriture, le symbole du premier candidat de même clé que le choix
            # (une note ou une locale quand la valeur écrite est l'une des leurs : elles sont en tête, `ConstructeurEssais.valeurs`)
            d = c.decision()
            if d is not None and d.sorte == "valeur" and c.sorte.startswith("op:"):
                caches_du_pilote(env).setdefault("choix_valeur", []).append(d.candidats[premier_de_meme_cle(d, i)].symbole)
            choisir(i)
        c.choisir = choisir_et_relever
        if self.essais_max is not None and essais_rates(env) >= self.essais_max:
            sortes = c.sortes_permises

            def bornees() -> list[str]:
                return [s for s in sortes() if s in ("rembobiner", "rendre")]
            c.sortes_permises = bornees
        return c

    def agir(self, env, obs: dict, couts: dict):
        return self.p.agir(env, obs, couts)

    def agir_rapide(self, env, obs: dict, couts: dict, choisir=None):
        return self.p.agir_rapide(env, obs, couts, choisir=choisir)


def envelopper(pilote, essais_max: int | None = None) -> PiloteEssais:
    return PiloteEssais(pilote, essais_max)


# ═══════════════════════════════ l'enregistreur des démonstrations ═══════════════════════════════

class EnregistreurEssais:
    """`code_demonstrations.EnregistreurDuPilote` avec l'état et le constructeur de ce module (le code de `faire` est repris : le module de
    F3 n'est pas modifié tant que la chaîne de mesures d'un autre agent l'importe). En plus, chaque pas porte `essai` (le rang de l'essai en
    cours : 0 avant toute écriture, puis 1, 2…) et `secondes` (le coût du pas, état + constructeur + exécution)."""

    def __init__(self, env, tache: dict, vocabulaire, jetons, traits: frozenset = TRAITS):
        self.env, self.tache, self.v, self.j = env, tache, vocabulaire, jetons
        self.traits = traits
        self.pas: list[dict] = []
        self.actions: list[tuple[str, str]] = []
        self.etat_tache: dict = {}
        self.temoin = True
        self._essai, self._ecrit = 0, False

    def noter(self, sorte: str, cible: int | str | None, valeur: str) -> None:
        rep = "-" if cible is None else (cible if isinstance(cible, str) else f"#{cible}")
        self.faire(f"noter {sorte} {rep} {valeur}")

    def faire(self, action: str) -> str:
        from pilote.code_demonstrations import en_tableaux, erreur_injectee
        from pilote.code_etat import cles_de_l_action, suivre
        env = self.env
        t0 = time.perf_counter()
        obs = env.observer()
        exclu = None
        try:
            etat = etat_de_essais(env, obs, self.v, self.j, self.traits)
            c = constructeur_de_essais(env, etat, self.traits)
            sortes = c.sortes_permises()
            sorte, cles = cles_de_l_action(env, action)
            decisions, raison = suivre(c, sorte, cles)
            if sorte not in sortes:
                exclu = f"sorte hors du masque : {sorte}"
            elif raison is not None:
                exclu = f"hors grammaire : {sorte} : {raison}"
            elif erreur_injectee(env, self.tache, action, self.etat_tache):
                exclu = "erreur injectée"
            pas = en_tableaux(etat, sortes, sorte, decisions if raison is None else [], self.v)
            pas["texte du pilote"] = c.texte() if raison is None else None
            pas["notes pointées"] = [(d.sorte, [c_.symbole for i, c_ in enumerate(d.candidats) if i in cibles and c_.symbole
                                                 and (c_.symbole.startswith("note:") or c_.symbole.startswith("locale:"))])
                                     for d, cibles in (decisions if raison is None else []) if d.sorte == "valeur"]
        except ValueError as e:
            pas = {"lignes": None}
            exclu = f"état illisible : {e}"
        if action.startswith("<op>"):
            if not self._ecrit:
                self._essai += 1
            self._ecrit = True
        retour = env.agir(action)
        if action in ("rembobiner", "essayer") or action.startswith("rendre"):
            self._ecrit = False
        if action == "lancer_tests" and not retour.startswith("ok") and env.cadre.profondeur == 0:
            self.etat_tache["échec lu"] = True
        pas.update({"tâche": self.tache["id"], "famille": self.tache["famille"], "split": self.tache.get("split"), "N": self.tache.get("N"),
                    "erreur": self.tache.get("erreur"), "pas": len(self.actions), "exclu": exclu, "action": action, "essai": self._essai,
                    "secondes": round(time.perf_counter() - t0, 4)})
        self.pas.append(pas)
        self.actions.append((action, retour))
        return retour
