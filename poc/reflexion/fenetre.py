"""Ce que voit la fenêtre du pilote à chaque pas (PLAN-REFLEXION §6.3, §10.4) : le but, la vue du nœud en cours, les k derniers retours,
un fait-résumé par sous-tâche terminée — jamais tout l'historique — et sa taille en jetons.

À quoi ça sert : la réflexion est rangée dans takalaya (le calque de la tâche, ses faits) ; la fenêtre n'en montre qu'un morceau de taille
bornée, quelle que soit la longueur de la tâche. Chaque section a un nombre de lignes et une largeur fixés : la borne est une
construction, et la mesure (`taille`) la vérifie à chaque pas.

**Les sections**, sur un cas réel (ajouter `strict` à `est_date` de poc/ingestion/dates.py, troisième appelant) :

    TÂCHE
      0 ajouter le paramètre « strict » (mot-clé seul, sans défaut) à #97413 fonction est_date [poc › ingestion › dates.py] et …
      1 passer strict=False à l'appel #140609 appel « est_date(mention) » [poc › ingestion › identite.py › rattacher_detail]
    ÉTAT profondeur 1/3 · pas 4 dans la sous-tâche, 31 en tout (bornes 80, 1500) · version du code 7, étape 3 · essai : 3 écritures, non testé
    NŒUD
    #140609 appel « est_date(mention) » [poc › ingestion › identite.py › rattacher_detail]
      attributs : résolution=résolu
      dans : #140611 opération_booléenne (opérande#2)
      fonction: #140606 nom est_date « est_date »
      argument#1: #140608 nom mention « mention »
    RETOURS
      lire #140609 → ok : appel est_date(mention) (pas 28)
      <op> créer $1 littéral dans=#140545 texte=False sorte=bool </op> → ok : $1 = #481901 (pas 29)
    VUS #481901 littéral « False »

Les sections À FAIRE (les sites que `appelants` / `lecteurs` ont écrits comme faits `à_faire`, ceux qui restent) et RENDU (le compte des
sous-tâches rendues et les trois dernières, faits `résultat`) n'apparaissent que si elles ont un contenu ; de même (P4, PLAN-INTELLIGENCE
§6.1, §6.3) NOTES (les 4 dernières notes des cadres de la pile, chacune avec son repère : le brouillon externe) et ERREURS (les tests
rouges du dernier `lancer_tests` du cadre, 2 au plus : l'exception, le message, l'obtenu et l'attendu, le point d'échec, ses variables
locales), par exemple :

    NOTES
      #2164260865 note hypothèse : fonction_fautive=decale — #2214 fonction decale « def decale(x, pas): » [poc › pkg › calc.py]
    ERREURS 1 test rouge
      #2164260870 erreur_de_test tests/test_calc.py::test_somme : AssertionError « assert 24 == 36 » — obtenu 24, attendu 36 — …
        locales : s=24, v=14 Chaque ligne de fait est rendue
par takalaya (`render_rules`, le gabarit du type de fait dans `schéma:réflexion`).

**Les éléments** : chaque repère `#id` ou `$k` de la fenêtre, dans l'ordre de première apparition, avec ce que takalaya en dit (type, nom,
rôle par lequel la vue le montre, chemin de calque, neuf ou non) : c'est la liste parmi laquelle le pilote pointe.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from code_python.analyseur import RACINE_POC

LIGNES_DE_VUE = 12          # la vue d'un nœud : au plus 12 lignes
LARGEUR = 110               # chaque ligne de la fenêtre : au plus 110 caractères
LARGEUR_BUT = 160
RETOURS_MONTRES = 4         # les k derniers retours
RESUMES_MONTRES = 3         # les trois derniers faits-résumés des sous-tâches rendues
A_FAIRE_MONTRES = 3
VUS_MONTRES = 12            # les nœuds vus récemment, une ligne courte chacun : ce qu'on peut encore pointer
NOTES_MONTREES = 4          # les 4 dernières notes des cadres de la pile (P4)
ERREURS_MONTREES = 2        # les 2 premiers tests rouges du dernier lancer_tests du cadre (P4)
LARGEUR_VU = 70
LIGNES_DE_DELIES = 3        # la ligne « déliés » d'une vue : au plus 3 lignes
POINTEUR = re.compile(r"(?<![\w#$])([#$]\d+)")
TOKENISEUR = RACINE_POC / "data" / "modeles" / "interaction.tokeniseur.json"


def couper(texte: str, largeur: int = LARGEUR) -> str:
    """Une ligne coupée à `largeur` caractères (« … » en dernier)."""
    texte = texte.replace("\n", " ⏎ ")
    return texte if len(texte) <= largeur else texte[:largeur - 1] + "…"


@lru_cache(maxsize=1)
def tokeniseur(chemin: Path = TOKENISEUR):
    """Le tokeniseur BPE du modèle d'interaction actuel (16 000 entrées), pour mesurer la fenêtre en jetons ; rien s'il manque."""
    if not chemin.exists():
        return None
    from tokenizers import Tokenizer
    return Tokenizer.from_file(str(chemin))


def jetons(texte: str) -> int:
    """La taille d'un texte en jetons du modèle actuel (à défaut : caractères / 4)."""
    tok = tokeniseur()
    return len(tok.encode(texte).ids) if tok is not None else (len(texte) + 3) // 4


def ligne_de_noeud(env, n: int, prefixe: str = "", retrait: int = 0) -> str:
    """Une ligne de vue : `#id type nom « texte court »`, plus le chemin de calque en tête de vue."""
    type_ = env.type_de(n) or "?"
    nom = env.nom_de(n)
    tete = f"#{n} {type_}" + (f" {nom}" if nom else "")
    chemin = f" [{' › '.join(env.chemin(n))}]" if retrait == 0 else ""
    return couper("  " * retrait + prefixe + f"{tete} « {env.court(n)} »{chemin}")


def vue(env, n: int, lignes_max: int = LIGNES_DE_VUE) -> list[str]:
    """La vue d'un nœud lue à travers la version du code : sa ligne (avec son chemin de calque), le nœud qui le remplace dans la version,
    ses attributs, son parent, ses parties (et celles de ses parties composées, si la place le permet), ses appelants (le compte)."""
    lignes = [ligne_de_noeud(env, n)]
    remplacant = env.remplacant(n)
    if remplacant is not None:
        lignes.append(couper(f"  remplacé dans la version par #{remplacant}"))
    attributs = env.attributs(n)
    if attributs:
        lignes.append(couper("  attributs : " + ", ".join(f"{k}={v}" for k, v in attributs)))
    c = env.calque_de(n)                                      # le calque où le nœud est rangé (celui qui contient un calque) : un `dans=`
    if c is not None and env.type_de(c) is not None:
        lignes.append(couper(f"  calque : #{c} {env.type_de(c)} {env.nom_de(c) or ''}".rstrip()))
    parent = env.parent(n)
    if parent is not None:
        lignes.append(couper(f"  dans : #{parent[0]} {env.type_de(parent[0])} ({parent[1]})"))
    delies = env.delies(n)
    if delies:                                                # les parties que la version a déliées : encore pointables (§11.6)
        morceaux, ligne = [], "  déliés :"
        for k, (r, x) in enumerate(delies):
            mot = f" #{x} ({r})"
            if len(ligne) + len(mot) > LARGEUR:
                morceaux.append(ligne)
                ligne = "   "
                if len(morceaux) == LIGNES_DE_DELIES:
                    ligne = ""
                    morceaux[-1] = couper(morceaux[-1] + f" … {len(delies) - k} de plus", LARGEUR)
                    break
            ligne += mot
        lignes += morceaux + ([ligne] if ligne.strip() else [])
    parties = env.parties(n)
    rangs: dict[str, int] = {}
    for role, _ in parties:
        base, _, rang = role.partition("#")
        if rang.isdigit():
            rangs[base] = max(rangs.get(base, 0), int(rang))
    if rangs and len(parties) > 3:                            # les rangs les plus hauts : la place d'une partie neuve se lit ici
        lignes.append(couper("  rangs : " + ", ".join(f"{base}#1–#{k}" for base, k in rangs.items())))
    appelants = env.type_de(n) in ("fonction", "classe") and not env.est_neuf(n)
    place = lignes_max - len(lignes) - (1 if appelants else 0)
    if len(parties) > place:                                  # la dernière ligne dit combien de parties ne sont pas montrées
        montrees = max(0, place - 1)
        lignes += [ligne_de_noeud(env, enfant, f"{role}: ", 1) for role, enfant in parties[:montrees]]
        lignes.append(f"  … {len(parties) - montrees} parties de plus")
    else:
        lignes += [ligne_de_noeud(env, enfant, f"{role}: ", 1) for role, enfant in parties]
        for role, enfant in parties:                          # la profondeur 2, s'il reste de la place
            if env.est_calque(enfant):
                continue
            for role2, petit in env.parties(enfant):
                if len(lignes) >= lignes_max - (1 if appelants else 0):
                    break
                lignes.append(ligne_de_noeud(env, petit, f"{role}/{role2}: ", 2))
    if appelants:
        lignes.append(f"  appelé par : {env.nombre_d_appelants(n)} sites")
    return lignes[:lignes_max]


def fenetre(env) -> str:
    """Le texte de la fenêtre au pas courant (les sections de l'en-tête du module), chaque section bornée."""
    cadre = env.cadre
    lignes = ["TÂCHE"]
    for k, c in enumerate(env.pile):
        lignes.append(couper(f"  {k} {env.journal.rendre(c.but)}", LARGEUR_BUT))
    ouvert = env.ouvert
    essai = (f"{ouvert.ecritures} écritures" if ouvert.ecritures else "vide") + (", non testé" if env.non_teste else "")
    lignes.append(couper(f"ÉTAT profondeur {cadre.profondeur}/{env.profondeur_max} · pas {cadre.pas} dans la tâche, {env.pas_total} en tout "
                         f"(bornes {env.borne(cadre) if hasattr(env, 'borne') else env.pas_max_par_tache}, {env.pas_max}) · version du code {env.v_code}, étape {env.etape} · essai : {essai}",
                         LARGEUR_BUT))
    a_faire = env.a_faire_restants(cadre)
    if a_faire[1]:
        restants, total = a_faire
        lignes.append(f"À FAIRE {len(restants)} restants sur {total}")
        for fait in restants[:A_FAIRE_MONTRES]:
            lignes.append(couper("  " + env.journal.rendre(fait)))
    resultats = env.journal.membres(cadre.calque, "résultat")
    if resultats:
        verdicts = [env.journal.valeur(f, "verdict") for f in resultats]
        lus = "".join(f", {verdicts.count(v)} {v}" for v in ("lu", "non_lu") if v in verdicts)     # les vérifications de lecteur
        echecs = len(resultats) - verdicts.count("fait") - verdicts.count("lu") - verdicts.count("non_lu")
        lignes.append(f"RENDU {len(resultats)} sous-tâches : {verdicts.count('fait')} faites, {echecs} échecs{lus}")
        for fait in resultats[-RESUMES_MONTRES:]:
            lignes.append(couper("  " + env.journal.rendre(fait)))
    notes = env.notes_visibles() if hasattr(env, "notes_visibles") else []
    if notes:
        lignes.append(f"NOTES {len(notes)}" if len(notes) > NOTES_MONTREES else "NOTES")
        for fait in notes[-NOTES_MONTREES:]:
            lignes.append(couper(f"  #{fait} note " + env.journal.rendre(fait)))
    erreurs = getattr(env, "erreurs_du_cadre", {}).get(cadre.calque, [])
    if erreurs:
        lignes.append(f"ERREURS {len(erreurs)} test{'s' if len(erreurs) > 1 else ''} rouge{'s' if len(erreurs) > 1 else ''}")
        for fait in erreurs[:ERREURS_MONTREES]:
            lignes.append(couper(f"  #{fait} erreur_de_test " + env.journal.rendre(fait), 2 * LARGEUR))
            locales = [env.journal.rendre(f) for f in env.sous_faits(fait, "valeur_locale")]
            if locales:
                lignes.append(couper("    locales : " + ", ".join(x.replace(" = ", "=", 1) for x in locales)))
    lignes.append("NŒUD")
    if env.courant is not None:
        lignes += vue(env, env.courant)
    retours = env.journal.membres(cadre.calque, "retour")
    if retours:
        lignes.append("RETOURS")
        for fait in retours[-RETOURS_MONTRES:]:
            lignes.append(couper("  " + env.journal.rendre(fait), 2 * LARGEUR))
    texte = "\n".join(lignes)
    deja = set(POINTEUR.findall(texte))
    vus = [n for n in reversed(env.vus) if f"#{n}" not in deja][:VUS_MONTRES]
    if vus:
        texte += "\nVUS " + " ; ".join(couper(f"#{n} {env.type_de(n)}" + (f" {env.nom_de(n)}" if env.nom_de(n) else "")
                                              + f" « {env.court(n)} »", LARGEUR_VU) for n in vus)
    return texte


def elements(env, texte: str) -> list[dict]:
    """Les repères de la fenêtre (`#id`, `$k`), dans l'ordre de première apparition, avec ce que takalaya en dit : c'est parmi eux que le
    pilote pointe. Un `$k` est le nom d'un nœud neuf ; il désigne le même nœud que son `#id`."""
    roles = {}
    for ligne in texte.splitlines():
        trouve = re.match(r"^\s+([^\s:]+): (#\d+) ", ligne)
        if trouve:
            roles.setdefault(trouve.group(2), trouve.group(1))
    sortie, vus = [], set()
    for rep in POINTEUR.findall(texte):
        n = env.noeud_du_repere(rep)
        if n is None or n in vus:
            continue
        vus.add(n)
        sortie.append({"repère": f"#{n}", "type": env.type_de(n), "nom": env.nom_de(n), "rôle": roles.get(f"#{n}", ""),
                       "chemin": env.chemin(n), "neuf": env.est_neuf(n), "calque": env.est_calque(n)})
    return sortie
