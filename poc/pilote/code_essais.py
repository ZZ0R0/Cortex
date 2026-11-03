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
from collections import Counter
from pathlib import Path

from code_python.convention import valeur_en_texte
from pilote.code_etat import CANDIDATS_MAX, G_BUT, G_NOEUD, Candidat, Element, Vocabulaire, caches_du_pilote
from pilote.code_graphe import INVERSE
from pilote.code_graphe_erreurs import CLES_DE_NOTE, ERREURS_LUES, LOCALES_LUES, ConstructeurErreurs, EtatGrapheErreurs
from pilote.code_texte import CLES_IDENTIFIANT, CLES_TEXTE_LIBRE, fin_permise, sorte_du_litteral, type_en_cours

TRAIT = "notes_pointables"
TRAITS = frozenset({"typee", "graphe", "erreurs", TRAIT})
# les traits des corrections du 2 novembre au soir (rapport P5 §5) : (b) le fait `essai_raté` dans le calque, et le masque qui retire
# les candidats qui referaient une écriture ratée ; (c) `rendre fait` permis seulement après un `lancer_tests` vert (réparation, racine)
TRAIT_RATES = "essais_rates"
TRAIT_MASQUE_RATES = "masque_essais_rates"
TRAIT_VERT = "rendre_sur_vert"
TRAITS_CORRIGES = TRAITS | {TRAIT_RATES, TRAIT_MASQUE_RATES, TRAIT_VERT}
ROLE_MEME_VALEUR = "même_valeur"
MEME_VALEUR_MAX = 8                        # arêtes `même_valeur` au plus par fait
TYPE_RATE = "essai_raté"                   # le fait : `essai_raté{cible, valeur_écrite}`
ROLE_RATE = "essai_raté"                   # l'arête du but vers le fait, et du fait vers le nœud visé
RATES_LUS = 8                              # faits `essai_raté` d'un cadre reliés à son but (les derniers)
SYMBOLES_ESSAIS = tuple([f"note:{c}" for c in CLES_DE_NOTE] + ["locale:nom", "locale:valeur", f"arête:{ROLE_MEME_VALEUR}",
                                                               f"arête:{ROLE_MEME_VALEUR}{INVERSE}"]
                        + [f"type:{TYPE_RATE}", f"arête:{ROLE_RATE}", f"arête:{ROLE_RATE}{INVERSE}"])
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
        self._rates: list[tuple[int, list[str]]] = []
        if TRAIT_RATES in self.traits:
            self._lier_les_essais_rates()
        if TRAIT in self.traits:
            self._lier_les_memes_valeurs()

    def _lier_les_essais_rates(self) -> None:
        """Les faits `essai_raté` des cadres de la pile (les `RATES_LUS` derniers de chacun) : une ligne chacun (type `essai_raté`, rang,
        texte = la valeur écrite), une arête `essai_raté` du but du cadre vers le fait (rang = ordre) et du fait vers le nœud visé ; ses
        valeurs (`texte=1` → « 1 ») nourrissent l'arête `même_valeur` (`_lier_les_memes_valeurs`)."""
        suivi = getattr(self.env, "_suivi_essais", None)
        if suivi is None or not suivi.rates:
            return
        from pilote.code_graphe import NOEUDS_MAX
        buts = [k for k, e in enumerate(self.elements) if e.ligne[0] == G_BUT]
        for k_cadre, cadre in enumerate(self.env.pile):
            if k_cadre >= len(buts):
                break
            rates = [r for r in suivi.rates if r["calque"] == cadre.calque][-RATES_LUS:]
            for rang, r in enumerate(rates, 1):
                if len(self.elements) + len(self.voisins) >= NOEUDS_MAX:
                    return
                ligne = self.ligne(G_NOEUD, [f"type:{TYPE_RATE}", None], [rang, 0, 1, 0], 0, None, r["texte"])
                self.voisins.append(Element(ligne, noeud=r["fait"]))
                k = len(self.elements) + len(self.voisins) - 1
                self._arete(buts[k_cadre], k, ROLE_RATE, rang)
                self._arete(k, self._ajouter_voisin(r["cible"]), ROLE_RATE)
                self._rates.append((k, [x for _, x in paires_d_une_note(r["texte"])]))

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
        lignes_de_rates = {k for k, _ in self._rates}
        for k, n in self.noeuds_du_calque():
            if n is None or n in self.env.visibles or k in lignes_de_rates:
                continue
            cle = self.cle_de_nom(n)
            if cle:
                groupes.setdefault(cle, []).append(k)
                nu = cle.strip("'\"")
                if nu and nu != cle:
                    groupes.setdefault(nu, []).append(k)
        if not groupes:
            return
        faits = [(k, self.valeurs_d_un_fait(n)) for k in self.indices_de_faits if (n := self.noeud_de_la_ligne(k)) is not None]
        for k, valeurs in faits + self._rates:
            vus: set[int] = set()
            for x in valeurs:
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

    # ── les masques des corrections (b), (c), (d) ──
    def _calculer_decision(self):
        d = super()._calculer_decision()
        if d is None or not d.candidats:
            return d
        traits = self.etat.traits
        garder = None
        if self.sorte == "noter" and self.etat_machine.get("phase") == 1 and not hasattr(self.env.m, "version_dead_parts"):
            garder = [c for c in d.candidats if not _cible_neuve(self.env, c)]          # (d)
        elif TRAIT_VERT in traits and self.sorte == "rendre" and self.etat_machine.get("phase") == 0 and _rendre_sur_vert_applicable(self.env):
            if not dernier_test_vert(self.env):                                          # (c)
                garder = [c for c in d.candidats if c.cle != ("verdict", "fait")]
        elif TRAIT_MASQUE_RATES in traits and self.sorte in SORTES_DECISIVES:
            garder = self._sans_les_ecritures_ratees(d)                                  # (b)
        if garder is not None and garder and len(garder) < len(d.candidats):
            caches_du_pilote(self.env).setdefault("candidats retirés", Counter())[self.sorte] += len(d.candidats) - len(garder)
            d.candidats = garder
        return d

    def _sans_les_ecritures_ratees(self, d) -> list[Candidat] | None:
        """Les candidats de la décision, sans ceux qui finiraient une écriture déjà ratée dans ce cadre (`SuiviDesEssais.bloques`) : la
        clé de l'opération jusqu'ici, plus celle du candidat, égale à celle d'une écriture ratée (à sa fin `FIN` près) ; pour la cible d'un
        `remplacer`, la cible dont le remplacement par un `$k` vivant de l'essai en cours a déjà raté."""
        suivi = getattr(self.env, "_suivi_essais", None)
        if suivi is None:
            return None
        calque = self.env.cadre.calque
        bloques = suivi.bloques.get(calque)
        if not bloques:
            return None
        signatures = suivi.courant(calque)["signatures"]
        prefixe = resoudre([c.cle for c in self.choix], signatures)
        vivants = suivi.libres(calque) if self.sorte == "op:remplacer" and not self.choix else []
        garder = []
        for c in d.candidats:
            tout = prefixe + resoudre([c.cle], signatures)
            if (self.sorte, tout) in bloques or (self.sorte, tout + (("fin",),)) in bloques:
                continue
            if vivants and any((self.sorte, tout + (x,)) in bloques for x in vivants):
                continue
            garder.append(c)
        return garder

    def valeurs(self, cle: str) -> list[Candidat]:
        base = super().valeurs(cle)
        extra = self._candidats_des_faits(cle)
        if not extra:
            return base
        speciaux = [c for c in base if c.symbole in ("mot:éditer", "mot:texte", "mot:prose")]
        ordinaires = [c for c in base if c.symbole not in ("mot:éditer", "mot:texte", "mot:prose")]
        return (extra + ordinaires)[:CANDIDATS_MAX - 2] + speciaux


# ═══════════════════════════════ le suivi des essais : le fait `essai_raté` ═══════════════════════════════

SORTES_DECISIVES = ("op:copier", "op:remplacer", "op:renommer")      # les écritures dont la clé identifie ce qui a été écrit à un site


def resoudre(cles, signatures: dict) -> tuple:
    """Les clés d'une opération (`code_etat.cles_de_l_action`, ou les `cle` des candidats choisis), où un nœud créé dans l'essai en cours
    (`$k`) est remplacé par la signature de l'opération qui l'a créé : deux essais qui créent le même `nom=t` puis le placent au même rang
    ont la même clé, quel que soit l'id du `$k` (les ids neufs reviennent après un `rembobiner`).

    Exemple : signatures = {2164260870: ("op:créer", ((noeud, 88796), (type, nom), (attr, nom), (valeur, t), (fin,)))} ;
    [(noeud, 108873), (changer, +, argument), (rang, 2), (noeud, 2164260870), (fin,)] → (…, ("neuf", "op:créer", (…)), (fin,))."""
    sortie = []
    for c in cles:
        c = tuple(c)
        if len(c) == 2 and c[0] == "noeud" and c[1] in signatures:
            sortie.append(("neuf",) + signatures[c[1]])
        else:
            sortie.append(c)
    return tuple(sortie)


def _cible_neuve(env, c: Candidat) -> bool:
    """(d) Un candidat de la cible d'une note qui est un nœud de la version du code (`$k`) : le module takalaya du gel (d'avant D159) refuse
    d'écrire la note (« noeud inexistant », 30 réparations finies en exception en P5) ; l'environnement vivant rend une erreur."""
    n = c.cle[1] if len(c.cle) == 2 and c.cle[0] == "noeud" else None
    # un fait de la tâche (une erreur, une note : `env.visibles`) a aussi un id de version, mais celle de la TÂCHE : il se note
    return isinstance(n, int) and n >= caches_du_pilote(env)["seuil"] and n not in env.visibles


def _rendre_sur_vert_applicable(env) -> bool:
    """(c) La règle ne vaut que pour la tâche de réparation, à sa racine (une sous-tâche se rend sans tests)."""
    return env.cadre.profondeur == 0 and env.tache.get("famille") == "réparation"


def dernier_test_vert(env) -> bool:
    """(c) Le dernier `lancer_tests` du cadre est-il vert, sans écriture ni `rembobiner` après lui ? Lu dans les faits `retour` du calque
    du cadre (le plus récent d'abord). Exemple : […, `<op> remplacer …`, `lancer_tests` → ok, `essayer`] → vrai ; […, `lancer_tests` →
    échec, `rembobiner`] → faux."""
    j = env.journal
    for fait in reversed(j.membres(env.cadre.calque, "retour")):
        a = j.valeur(fait, "action") or ""
        if a == "lancer_tests":
            return (j.valeur(fait, "verdict") or "") == "ok"
        if a.startswith("<op>") or a == "rembobiner":
            return False
    return False


def _texte_d_une_cle(env, cle: tuple) -> str:
    """Une clé résolue (`resoudre`) en texte court pour le fait : un nœud par son nom, un `$k` par ce que son opération a écrit."""
    if cle and cle[0] == "neuf":
        return _texte_d_une_ecriture(env, cle[1], cle[2])
    if cle and cle[0] == "noeud":
        try:
            nom = env.nom_de(cle[1])
        except Exception:  # noqa: BLE001
            nom = None
        return nom or f"#{cle[1]}"
    return "".join(str(x) for x in cle[1:])


def _texte_d_une_ecriture(env, sorte: str, cles: tuple) -> str:
    """Ce qu'une opération a écrit, en paires `clé=valeur` (le format des notes : `paires_d_une_note` les relit) : `copier #12 texte=1` →
    « texte=1 » ; `copier #12 +argument#2:$1` ($1 = `créer nom nom=t`) → « argument#2=t » ; une copie sans changement → « copie=<nom> » ;
    `créer nom nom=kwargs` → « nom=kwargs » ; `renommer #5 sortie` → « nom=sortie »."""
    morceaux, k, attr = [], 0, None
    if sorte == "op:renommer":
        return f"nom={cles[1][1]}" if len(cles) > 1 else "nom=?"
    corps = cles[1:] if sorte in ("op:copier",) else cles[2:] if sorte == "op:créer" else cles
    role = None
    for c in corps:
        if c[0] == "attr":
            attr = c[1]
        elif c[0] == "valeur" and attr:
            morceaux.append(f"{attr}={c[1]}")
            attr = None
        elif c[0] == "changer":
            role = f"{c[1] if c[1] != '=' else ''}{c[2]}"
        elif c[0] == "rang" and role:
            role += f"#{c[1]}"
        elif c[0] in ("noeud", "neuf") and role:
            x = _texte_d_une_cle(env, c)
            morceaux.append(f"{role}={x.partition('=')[2] or x}")
            role = None
        elif c[0] == "rôle":
            role = c[1]
    if not morceaux and sorte == "op:copier":
        morceaux.append(f"copie={_texte_d_une_cle(env, cles[0])}")
    return " ".join(morceaux)[:120]


class SuiviDesEssais:
    """Ce que le pilote a écrit dans chaque essai, par cadre, et les essais ratés (correction (b) du rapport P5). Posé sur l'environnement
    par `installer_le_suivi` (qui enveloppe `env.agir`) : après chaque action, `apres(action, retour, calque)`.

    Un essai est raté quand `rembobiner` le jette après un `lancer_tests` en échec qui suivait ses écritures. Alors, pour chaque `remplacer`
    et `renommer` de l'essai : un fait `essai_raté{cible, valeur_écrite}` est écrit dans le calque du cadre (version de la tâche, jamais
    rembobinée, comme `note`) ; et sa clé résolue (`resoudre`) entre dans `bloques[calque]` — celle du `remplacer` (cible + ce que son `$k`
    porte), et celle du `copier` qui a produit ce `$k` quand il copiait la cible elle-même (`copier #x texte=1` puis `remplacer #x`).

    Cas réel (P5 g04m, `interface_generative.py:valeur_normalisee:71:condition_niée:3721`) : `copier $1 #261344 texte=1`, `remplacer
    #261344 $1`, tests rouges, `rembobiner` → fait `essai_raté{cible #261344, valeur_écrite « texte=1 »}` ; au second essai, à la décision
    « valeur » du `copier $k #261344 texte=…`, le candidat `1` est retiré (`ConstructeurEssais._sans_les_ecritures_ratees`)."""

    def __init__(self, env):
        self.env = env
        self.en_cours: dict[int, dict] = {}
        self.rates: list[dict] = []
        self.bloques: dict[int, set] = {}
        self.ecrits, self.non_ecrits, self.refusees = 0, 0, 0

    def courant(self, calque: int) -> dict:
        return self.en_cours.setdefault(calque, {"ops": [], "signatures": {}, "utilisés": set(), "échec": False})

    def libres(self, calque: int) -> list[tuple]:
        """Les signatures des `$k` de l'essai en cours encore vivants et qu'aucune autre écriture n'emploie (ni partie d'un nœud créé, ni
        source d'un `remplacer`) : ceux qu'un `remplacer` va placer."""
        e = self.courant(calque)
        return [("neuf",) + sig for n, sig in e["signatures"].items() if n not in e["utilisés"] and self.env.est_neuf(n)]

    def apres(self, action: str, retour: str, calque: int) -> None:
        e = self.courant(calque)
        ok = retour.startswith("ok")
        if action.startswith("<op>"):
            if not ok:
                return
            from pilote.code_etat import cles_de_l_action
            try:
                sorte, cles = cles_de_l_action(self.env, action)
            except Exception:  # noqa: BLE001 — une forme illisible : l'écriture n'est pas suivie
                return
            mots = action.split()
            cree = self.env.noeud_du_repere(mots[2]) if len(mots) > 2 and mots[2].startswith("$") else None
            e["utilisés"].update(c[1] for c in cles if len(c) == 2 and c[0] == "noeud" and c[1] in e["signatures"] and c[1] != cree)
            cles = resoudre(cles, e["signatures"])
            e["ops"].append((sorte, cles))
            e["échec"] = False
            if cree is not None:
                e["signatures"][cree] = (sorte, cles)
        elif action == "lancer_tests":
            if e["ops"]:
                e["échec"] = not ok
        elif action == "rembobiner":
            if ok and e["échec"] and e["ops"]:
                self.poser(calque, e["ops"])
            self.en_cours.pop(calque, None)
        elif action == "essayer" or action.startswith("rendre"):
            if ok:
                self.en_cours.pop(calque, None)

    def poser(self, calque: int, ops: list) -> None:
        bloques = self.bloques.setdefault(calque, set())
        for sorte, cles in ops:
            if sorte not in ("op:remplacer", "op:renommer") or not cles or cles[0][0] != "noeud":
                continue
            cible = cles[0][1]
            bloques.add((sorte, cles))
            if sorte == "op:remplacer":
                source = cles[1] if len(cles) > 1 else None
                # le `copier` qui a produit la valeur, quand il copiait la cible elle-même ET changeait quelque chose (une copie sans
                # changement n'écrit rien : elle sert de partie à un nœud créé, `copier $4 #site` puis `créer … opérande:$4` — à ne pas bloquer)
                if (source and source[0] == "neuf" and source[1] == "op:copier" and source[2] and source[2][0] == ("noeud", cible)
                        and len(source[2]) > 2):
                    bloques.add(("op:copier", source[2]))
                texte = _texte_d_une_cle(self.env, source) if source else "?"
                if source and source[0] == "noeud":
                    texte = f"par={texte}"
            else:
                texte = _texte_d_une_ecriture(self.env, sorte, cles)
            self.rates.append({"calque": calque, "cible": cible, "texte": texte, "fait": self.ecrire(calque, cible, texte)})

    def ecrire(self, calque: int, cible: int, texte: str) -> int | None:
        """Le fait dans la version de la tâche (`Journal.ecrire`) ; le type `essai_raté` et le rôle `valeur_écrite` sont déclarés dans
        `schéma:réflexion` au premier usage (données : aucune ligne du gel ne change). Rien si takalaya refuse (une cible neuve, D159)."""
        j = self.env.journal
        try:
            declarer_essai_rate(j)
            fait = j.ecrire(calque, TYPE_RATE, cible=cible, valeur_écrite=texte)
            self.ecrits += 1
            return fait
        except Exception as e:  # noqa: BLE001
            self.non_ecrits += 1
            self.derniere_erreur = f"{type(e).__name__}: {e}"
            return None


def declarer_essai_rate(journal) -> None:
    s, m = journal.s, journal.m
    if "valeur_écrite" not in s.roles:                  # le rôle d'abord : le gabarit de rendu du type le nomme
        s.roles["valeur_écrite"] = m.declare_role(s.schema, "valeur_écrite")
    if TYPE_RATE not in s.types:
        t = m.declare_type(s.schema, TYPE_RATE)
        if not m.rules_of(t):
            m.add_rule(t, m.vocabulary_id("rendu"), pour=m.intern("{cible} : {valeur_écrite}"))
        s.types[TYPE_RATE] = t


def installer_le_suivi(env) -> SuiviDesEssais:
    """Pose `env._suivi_essais` et enveloppe `env.agir` (attribut de l'objet : la classe du gel n'est pas modifiée). Idempotent."""
    suivi = getattr(env, "_suivi_essais", None)
    if suivi is not None:
        return suivi
    suivi = env._suivi_essais = SuiviDesEssais(env)
    agir = env.agir

    def agir_et_suivre(texte: str) -> str:
        calque = env.cadre.calque
        try:
            retour = agir(texte)
        except Exception as e:  # noqa: BLE001
            # (d) le Journal du gel écrit un fait (note, `à_faire` d'un `membres`) qui vise un nœud de la version du CODE : takalaya d'avant
            # D159 refuse (« noeud inexistant ») et l'environnement du gel laisse passer l'exception ; l'environnement vivant rend une erreur.
            # Ici aussi : l'action est refusée, la tâche continue.
            if "noeud inexistant" not in str(e):
                raise
            suivi.refusees += 1
            return f"erreur : noeud inexistant ({texte.split()[0] if texte.split() else ''} vise un nœud de la version du code)"
        try:
            suivi.apres(texte.strip(), retour, calque)
        except Exception:  # noqa: BLE001 — le suivi ne fait jamais tomber une tâche
            pass
        return retour
    env.agir = agir_et_suivre
    return suivi


# ═══════════════════════════════ l'état et le constructeur pour ces traits ═══════════════════════════════

TRAITS_DE_LA_REPARATION = frozenset({TRAIT, TRAIT_RATES})


def traits_de_la_tache(env, traits: frozenset) -> frozenset:
    """Les traits de l'ÉTAT valent seulement pour la famille dont les démonstrations les portent : la réparation (`essais-v3`, `essais-v4`).
    Les autres familles sont apprises sur les démonstrations de F3 (`code-v3-graphe`), faites sans `notes_pointables` ni `essais_rates` :
    en boucle fermée, leur état doit être celui de F3. Sans ce filtre, une note `ancien=assertion_de_d1899 nouveau=…` d'une tâche de
    remplacement recevait des arêtes `même_valeur` que ses démonstrations n'avaient pas (4 à 8 arêtes de plus par pas, relevé du 3 novembre)
    et le pilote corrigé sortait du chemin dès la première écriture (remplacement 0 / 33). Les masques (`masque_essais_rates`,
    `rendre_sur_vert`) restent : ce sont des règles, pas des lignes de l'état."""
    if env.tache.get("famille") == "réparation":
        return traits
    return frozenset(t for t in traits if t not in TRAITS_DE_LA_REPARATION)


def etat_de_essais(env, obs: dict, vocabulaire, jetons, traits: frozenset):
    """`EtatGrapheEssais` avec le trait `notes_pointables` ; sinon l'état de F2 / F3 (`code_graphe.etat_de`). Les traits passent d'abord
    par `traits_de_la_tache`."""
    traits = traits_de_la_tache(env, frozenset(traits))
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
        installer_le_suivi(env)                 # toujours : (d) les actions refusées par le gel ; (b) les essais ratés si le trait est là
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
        self.essai_faux = False            # posé par le solveur bruité pendant un essai faux (correction (a) : ces pas sortent de la perte)
        if traits & {TRAIT_RATES, TRAIT_MASQUE_RATES}:
            installer_le_suivi(env)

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
                    "essai faux": bool(self.essai_faux),
                    "secondes": round(time.perf_counter() - t0, 4)})
        self.pas.append(pas)
        self.actions.append((action, retour))
        return retour
