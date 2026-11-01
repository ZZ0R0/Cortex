#!/usr/bin/env python3
"""Les démonstrations du pilote : les trajectoires de référence du modèle d'interaction (`intellect/interaction_trajectoires.py`, la
politique écrite) converties en suites d'actions POINTÉES, et la couverture du masque (PLAN-REFLEXION §9).

    cd poc && ../.venv/bin/python pilote/demonstrations.py --trajectoires data/jeux/interaction/train.jsonl.gz \\
        --base data/takalaya/2wiki-tout.rkyv --corpus data/corpus/2wiki-tout --sortie data/jeux/pilote/train --processus 12
    cd poc && ../.venv/bin/python pilote/demonstrations.py --trajectoires data/jeux/interaction/dev.oracle.jsonl.gz \\
        --base data/takalaya/2wiki-contextes.rkyv --corpus data/corpus/2wiki-contextes --sortie data/jeux/pilote/dev --processus 12

À quoi ça sert : le modèle actuel apprend à écrire `follow #317 director` ; le pilote apprend à choisir (follow, le nœud du slot 0, la
relation director) dans la liste que takalaya permet. Chaque requête de la trajectoire de référence est rejouée sur la base par un `Etat`
(les mêmes résultats, les mêmes graphies) et traduite en action pointée :

- `resolve Polish-Russian War (Film)` → l'intervalle de jetons de la question qui se relit exactement « Polish-Russian War (Film) » ;
- `follow #317 director` → (follow, le slot le plus récent dont le repère est `#317`, la relation director) ;
- `compare #69676 #212939`, `same …`, `duration …` → les deux slots ;
- la phrase `<say>` → `answer` (ou `refuse` si elle dit « I don't know »), puis la phrase en morceaux : chaque nom d'un nœud présent est un
  POINTEUR vers ce nœud (« The director of [slot 0] is [slot 1], whose mother is [slot 2]. ») ; le reste, des jetons.

**La couverture du masque** : chaque action de la référence est-elle dans ce que `Etat.permis` autorise à ce pas ? Les cas hors du masque
sont comptés par raison. Un seul est attendu, par construction : le `follow` vide (la référence essaie la relation sur le premier candidat
et ne trouve rien, puis passe au suivant) — le masque l'interdit, parce que takalaya sait d'avance que ce nœud n'a pas cette relation ; la
démonstration le saute (le pilote apprend à pointer directement le candidat qui a la relation, ou à refuser).

Sorties : `<sortie>.<k>.pkl` (une liste d'enregistrements, `modele.Encodeur` les lit) et `<sortie>.resume.json` (la couverture).
"""

from __future__ import annotations

import argparse
import gzip
import json
import pickle
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.etat import (A_DEUX_NOEUDS, A_UN_NOEUD, AVEC_PORTEE, CALQUE_0, ETENDUE_MAX, N_FAIT, N_NOMBRE, N_TEXTE, N_TOUR,  # noqa: E402
                         PAS_MAX, S_ANSWER, S_FOLLOW, S_NOTE, S_RECALL, S_REFUSE, S_RESOLVE, SANS, SORTES, Action, Disponibles, Etat,
                         SortiesGeneriques)
from pilote.jetons import FIN  # noqa: E402
from pilote.sorties import CARTES, STRICTES, chemin_de_la_valeur  # noqa: E402

REFUS = re.compile(r"\bi don'?t know\b", re.I)
DANS_LE_CALQUE = re.compile(r"^(.*?)\s+in\s+(\S.*?)\s*$", re.S)


def etendue_de_texte(etat: Etat, texte: str, casse: bool = True) -> tuple[int, int] | None:
    """L'intervalle de jetons de la question qui se relit exactement `texte` (le premier, le plus court) ; rien si aucun. `casse=False` :
    à la casse près (la clé d'une affirmation : la politique écrit `note my brother = …` pour « My brother is called … »)."""
    n = len(etat.jetons)
    cible = texte.strip()
    egal = (lambda a, b: a == b) if casse else (lambda a, b: a.lower() == b.lower())
    for i in range(n):
        for j in range(i, min(n, i + ETENDUE_MAX)):
            t = etat.texte_d_etendue(i, j)
            if egal(t, cible):
                return i, j
            if len(t) > len(cible) + 2:
                break
    return None


def portee_de_texte(etat: Etat, texte: str | None) -> int | None:
    """La portée qu'une requête écrit (`in #98873`, `in poc/tests`, `in résultats pytest`) : un slot, ou un calque présenté ; SANS si la
    requête n'en écrit pas ; rien si elle n'est ni l'un ni l'autre."""
    if texte is None:
        return SANS
    texte = texte.strip()
    if texte.startswith(("#", "$")):
        slot = slot_du_repere(etat, texte)
        if slot is not None and etat.noeuds[slot].est_calque:
            return slot
        for j, (c, _) in enumerate(etat.calques or []):
            if f"#{c}" == texte:
                return CALQUE_0 + j
        return slot
    for j, (_, chemin) in enumerate(etat.calques or []):
        if chemin == texte:
            return CALQUE_0 + j
    return None


def slot_du_repere(etat: Etat, repere: str, sauf: int | None = None) -> int | None:
    """Le slot le plus récent dont le repère est `repere` (« #317 », « $1 »), autre que `sauf` s'il y en a un autre."""
    for x in reversed(etat.noeuds):
        if x.repere == repere and x.slot != sauf:
            return x.slot
    return sauf if sauf is not None and etat.noeuds[sauf].repere == repere else None


def action_de_requete(etat: Etat, requete: str) -> tuple[Action | None, str]:
    """L'action pointée d'une requête de la référence, ou (rien, raison). Plan 2 : `resolve <nom> in #c` (la portée : un slot ou un
    calque présenté), `resolve <texte relu>` (un slot de texte), `recall <mots>` (le fait que la politique a relu en premier, pointé parmi
    les faits présentés), `note <clé> = <valeur>` (deux intervalles), `callers` / `readers` / `facts` (un slot, une portée), `members`,
    `parts`, `path` (un slot), `follow #n <sortie générique>`."""
    mots = requete.split(None, 1)
    appel, reste = mots[0], (mots[1] if len(mots) > 1 else "")
    if appel == "resolve":
        texte, portee = reste, SANS
        m = DANS_LE_CALQUE.match(reste) if etat.generique else None
        if m:
            texte, portee = m.group(1), portee_de_texte(etat, m.group(2))
            if portee is None:
                return None, "portée absente de l'état"
        e = etendue_de_texte(etat, texte)
        if e:
            return Action(S_RESOLVE, etendue=e, portee=portee if etat.generique else -1), ""
        source = next((x.slot for x in reversed(etat.noeuds) if x.nature == N_TEXTE and x.texte == texte.strip()), None)
        if source is not None:
            return Action(S_RESOLVE, source=source, portee=portee if etat.generique else -1), ""
        return None, "intervalle introuvable dans la question"
    if appel == "recall":
        if etat.conversation is None:
            return None, "recall sans conversation"
        if etat.prose_generique and reste.strip() in CARTES:
            # §16 : la politique relit par le nom d'une relation de la table (« recall director ») ; sans la table, les faits du tour
            # portent le nom de la sortie suivie (`direct/patient/agent`) : le fait relu est le plus récent dont la sortie porte cette relation
            carte = CARTES[reste.strip()]
            trouves = sorted((f for f in etat.conversation.faits() if f.sorte == "résultat" and str(f.parties.get("relation")) in carte),
                             key=lambda f: (-f.tour, f.rang))
        else:
            trouves = etat.conversation.rappeler(reste)
        if not trouves:
            return None, "recall vide"
        j = next((f.index for f in etat.faits if f.fait.rang == trouves[0].rang), None)
        return (Action(S_RECALL, a=j), "") if j is not None else (None, "fait relu absent des faits présentés")
    if appel == "note":
        cle, egal, valeur = reste.partition("=")
        e1 = etendue_de_texte(etat, cle, casse=False) if egal else None
        e2 = etendue_de_texte(etat, valeur) if egal else None
        if e1 is None or e2 is None:
            return None, "clé ou valeur introuvable dans la question"
        return Action(S_NOTE, etendue=e1, etendue2=e2), ""
    if appel in ("callers", "readers", "facts", "members", "parts", "path"):
        m = re.fullmatch(r"([#$]\d+)(?:\s+in\s+(.+))?", reste.strip())
        if not m:
            return None, "requête illisible"
        a = slot_du_repere(etat, m.group(1))
        if a is None:
            return None, "repère absent de l'état"
        sorte = SORTES.index(appel)
        portee = portee_de_texte(etat, m.group(2)) if sorte in AVEC_PORTEE else -1
        if portee is None:
            return None, "portée absente de l'état"
        return Action(sorte, a=a, portee=portee), ""
    if appel == "follow":
        m = re.fullmatch(r"([#$]\d+)\s+(.+)", reste.strip())
        if not m:
            return None, "requête illisible"
        a = slot_du_repere(etat, m.group(1))
        if a is None:
            return None, "repère absent de l'état"
        if m.group(2) not in etat.index_relation:
            if etat.generique:                # une sortie générique (`exits`) : `follow #99934 paramètre`
                return Action(S_FOLLOW, a=a, relation=m.group(2).strip()), ""
            return None, "relation hors de la liste"
        return Action(S_FOLLOW, a=a, relation=etat.index_relation[m.group(2)]), ""
    if appel in ("compare", "same", "duration"):
        m = re.fullmatch(r"([#$]\d+)\s+([#$]\d+)", reste.strip())
        if not m:
            return None, "requête illisible"
        # deux chaînes qui finissent sur le même nœud (`same #175 #175`) : le second est le plus récent, le premier celui d'avant
        b = slot_du_repere(etat, m.group(2))
        a = slot_du_repere(etat, m.group(1), sauf=b)
        if a is None or b is None:
            return None, "repère absent de l'état"
        return Action(SORTES.index(appel), a=a, b=b), ""
    return None, "appel inconnu"


def raison_hors_masque(etat: Etat, permis, action: Action) -> str:
    """Pourquoi une action de la référence n'est pas permise."""
    if not permis.sortes[action.sorte]:
        if etat.pas >= PAS_MAX:
            return f"{SORTES[action.sorte]} : budget d'actions épuisé"
        return f"{SORTES[action.sorte]} : aucun argument permis (aucun nœud n'a de relation, aucune paire compatible)"
    if action.sorte == S_FOLLOW:
        x = etat.noeuds[action.a]
        if action.relation not in x.sorties:
            return "follow vide (le nœud n'a pas cette relation dans la base)"
        return "follow déjà fait"
    if action.sorte in A_DEUX_NOEUDS:
        return f"{SORTES[action.sorte]} : nœuds non compatibles ou déjà faits"
    return "autre"


def segments_de_say(say: str, etat: Etat, tok) -> tuple[list[tuple[int, object]], int]:
    """La phrase en morceaux : (1, [slots]) pour un nom recopié d'un nœud présent (tous les slots qui ont ce texte), (0, id) pour un jeton,
    et (0, FIN) à la fin. Le plus long nom d'abord, entre deux limites de mot. Rend (morceaux, caractères recopiés).

    Plan 2 : un nœud se recopie par ce qu'il écrit (`Noeud.texte_recopie` : le nom d'une fonction, « passed » pour le fait d'un test) ;
    trois natures ne se recopient qu'à leur place, pour que la provenance soit celle du bon élément : le tour d'un fait relu juste après
    « turn » (« you told me at turn [17] ») ; le nombre d'une liste coupée juste avant « more » (« and [3] more ») ; le verdict d'un fait
    entre parenthèses, et seulement le fait lu pour le test recopié juste avant (« test_a ([passed]) and test_b ([failed]) »)."""
    textes: dict[str, list[int]] = {}
    for x in etat.noeuds:
        t = x.texte_recopie
        # un nom de code d'une lettre (le paramètre `r`, la variable `k`) se recopie aussi : sans cela, « graphe, k and r » apprenait à
        # écrire « k » et « r » en jetons, et le pilote écrivait « g » pour le paramètre « graphe » ; la prose de 2Wiki garde ses 2 lettres
        if len(t) >= 2 or (x.nature in (N_TOUR, N_NOMBRE) and t) or (etat.generique and x.copie is not None and t):
            textes.setdefault(t, []).append(x.slot)
    ordre = sorted(textes, key=len, reverse=True)
    morceaux: list[tuple[int, object]] = []
    courant = []
    recopies = 0
    i = 0
    precedents: list[int] = []

    def admis(slots: list[int], debut: int, fin: int) -> list[int]:
        sortie = []
        for k in slots:
            x = etat.noeuds[k]
            if x.nature == N_TOUR and not say[:debut].endswith("turn "):
                continue
            if x.nature == N_NOMBRE and not say[fin:].startswith(" more"):
                continue
            if x.nature == N_FAIT and not (say[:debut].endswith("(") and say[fin:].startswith(")")):
                continue
            if x.nature not in (N_TOUR, N_NOMBRE, N_FAIT) and len(say[debut:fin]) < 2 and not (etat.generique and x.copie is not None):
                continue
            sortie.append(k)
        faits = [k for k in sortie if etat.noeuds[k].nature == N_FAIT]
        if faits:
            du_test = [k for k in faits if etat.noeuds[k].parent in precedents]
            sortie = [k for k in sortie if etat.noeuds[k].nature != N_FAIT] + (du_test or faits)
        return sortie

    def vider():
        if courant:
            morceaux.extend((0, t) for t in tok.encode("".join(courant)).ids)
            courant.clear()
    while i < len(say):
        pris = None
        if i == 0 or not say[i - 1].isalnum():
            for t in ordre:
                if say.startswith(t, i) and (i + len(t) == len(say) or not say[i + len(t)].isalnum()):
                    slots = admis(textes[t], i, i + len(t))
                    if slots:
                        pris = (t, slots)
                        break
        if pris is not None:
            vider()
            t, slots = pris
            morceaux.append((1, list(slots)))
            precedents = list(slots)
            recopies += len(t)
            i += len(t)
        else:
            courant.append(say[i])
            i += 1
    vider()
    morceaux.append((0, FIN))
    return morceaux, recopies


def decision_enregistree(etat: Etat, permis, action: Action) -> tuple:
    """La décision d'un pas, avec ce que le masque permettait pour la sorte choisie (l'entraînement en a besoin) : (sorte, a, b, relation,
    début, fin, sortes permises en bits, slots permis en premier, slots permis en second, relations permises) et, au plan 2 seulement
    (portée, portées permises, début 2, fin 2, slots de texte permis). Un `resolve` d'un slot de texte a pour début −2 − slot."""
    s = action.sorte
    bits = sum(1 << k for k, ok in enumerate(permis.sortes) if ok)
    m_a, m_b, m_rel, m_portee, m_src = [], [], [], [], []
    if s == S_FOLLOW:
        m_a, m_rel = list(permis.noeuds_follow), list(permis.relations[action.a])
    elif s in A_DEUX_NOEUDS:
        m_a, m_b = list(permis.premiers[s]), list(permis.seconds[(s, action.a)])
    elif s == S_RECALL:
        m_a = list(permis.faits)
    elif s in A_UN_NOEUD:
        m_a = list(permis.premiers[s])
        if s in AVEC_PORTEE:
            m_portee = list(permis.portees[(s, action.a)])
    elif s == S_RESOLVE:
        m_portee, m_src = list(permis.portees_resolve), list(permis.sources)
        if permis.resolubles is not None:          # base à calques : les portées sous lesquelles l'intervalle choisi se résout
            m_portee = list(permis.resolubles.get(action.etendue, []))
    debut, fin = action.etendue if action.etendue else (-1, -1)
    if s == S_RESOLVE and action.source >= 0:
        debut, fin = -2 - action.source, -1
    debut2, fin2 = action.etendue2 if action.etendue2 else (-1, -1)
    base = (s, action.a, action.b, action.relation, debut, fin, bits, m_a, m_b, m_rel)
    plan2 = (action.portee, m_portee, debut2, fin2, m_src)
    return base if plan2 == (-1, [], -1, -1, []) else base + plan2


TETE = re.compile(r"#(\d+)")
COMPTES = re.compile(r"\((\d+)\)(?: [a-z]+)?(?: ; |$)")


def pourquoi_non_exprimable(etat: Etat, noeud: int, relation: str, tete: int) -> str:
    """Pourquoi la valeur en tête de la table n'est en tête d'aucune sortie générique de la carte (une, ou une graphie puis une) :
    rangée au-delà des sorties présentées ; présente mais pas en tête ; atteinte seulement par une graphie entrante ou à deux pas (la table
    étend le nœud par `Banc.etendre` : les alias dans les deux sens et l'englobant) ; autre."""
    dispo = etat.dispo
    toutes = dispo.toutes(noeud)
    carte = CARTES[relation]
    for g in toutes[dispo.maximum:]:
        v = dispo.suivre(noeud, g)
        if g in carte and v and v[0][0] == tete:
            return "la sortie de la carte est au-delà des sorties présentées"
    if any(g in carte and any(x == tete for x, _ in dispo.suivre(noeud, g)) for g in toutes):
        return "la valeur est dans une sortie de la carte, pas en tête (les comptes de la table mêlent plusieurs sorties)"
    sujets = etat.ex.banc.etendre([noeud], etat.ex.base.name(noeud))
    for s2 in sorted(sujets - {noeud}):
        if any(g in carte and dispo.suivre(s2, g)[:1] and dispo.suivre(s2, g)[0][0] == tete for g in dispo.toutes(s2)):
            return "la valeur vient d'une graphie que le nœud n'a pas en sortie (alias entrant, ou deux pas)"
    return "autre (la table mêle plusieurs sorties ou plusieurs graphies)"


def follows_generiques(etat: Etat, requete: str, attendu: str, c: Counter, decisions: list) -> bool:
    """§16 : un `follow #n <relation de la table>` de la politique rejoué en sorties génériques — une sortie de la carte de la relation
    (`sorties.CARTES`) dont la valeur en tête est celle que la table rend ; sinon une graphie (`alias`, `generalise`, `precise`, `dans`)
    puis une sortie de la carte depuis la graphie. Les actions sont jouées et enregistrées ; rend faux (et compte la raison) si aucune ne
    convient. Exemple : `follow #367 director` (→ #108) → `follow #367 direct/patient/agent` (→ #108)."""
    m = re.fullmatch(r"follow\s+([#$]\d+)\s+(.+)", requete.strip())
    relation = m.group(2).strip() if m else ""
    a = slot_du_repere(etat, m.group(1)) if m else None
    if a is None or relation not in CARTES:
        c["non exprimable : repère absent ou relation hors de la table"] += 1
        return False
    tete = int(TETE.match(attendu).group(1))
    x = etat.noeuds[a]
    dispo = etat.dispo

    def jouer(action: Action) -> object:
        permis = etat.permis()
        if not permis.contient(action):
            return None
        c["dans le masque"] += 1
        c["dans le masque : follow"] += 1
        decisions.append(decision_enregistree(etat, permis, action))
        return etat.jouer(action)
    # le chemin que la politique sur les comptes génériques prend aussi (`sorties.chemin_de_la_valeur`) : les mêmes sorties, dans le même ordre
    deja = frozenset(f[2] for f in etat.faites if len(f) == 3 and f[0] == S_FOLLOW and f[1] == x.repere)
    chemin = chemin_de_la_valeur(dispo, x.valeur.noeud, relation, tete, deja)
    if chemin is not None and len(chemin) == 1:
        g = chemin[0][1]
        r = jouer(Action(S_FOLLOW, a=a, relation=g))
        if r is not None:
            c["follow : une sortie générique"] += 1
            c[f"sortie utilisée : {relation} → {g}"] += 1
            ids = [int(i) for i in re.findall(r"(?:^| ; )#(\d+)", attendu)]
            c["follow : même liste de valeurs que la table" if [w.noeud for w in r.valeurs] == ids else
              "follow : même valeur en tête, autre liste"] += 1
            comptes = [int(k) for k in COMPTES.findall(attendu)]
            egal_table = len(comptes) > 1 and comptes[0] == comptes[1]
            egal_gen = len(r.valeurs) > 1 and r.valeurs[0].compte == r.valeurs[1].compte
            if egal_table != egal_gen:
                c["follow : égalité en tête différente de la table"] += 1
            return True
    elif chemin is not None:
        (_, g), (s2, g2) = chemin
        if jouer(Action(S_FOLLOW, a=a, relation=g)) is None:
            return False
        b = slot_du_repere(etat, f"#{s2}")
        if b is None or jouer(Action(S_FOLLOW, a=b, relation=g2)) is None:
            c["non exprimable : graphie rendue hors de l'état"] += 1
            return False
        c[f"follow : deux sorties ({g} puis une de la carte)"] += 1
        return True
    c[f"non exprimable : {pourquoi_non_exprimable(etat, x.valeur.noeud, relation, tete)}"] += 1
    c[f"non exprimable ({relation})"] += 1
    return False


def la_table_a_une_valeur(etat: Etat, requete: str) -> bool:
    """Vrai si `follow #n <relation de la table>` rend au moins une valeur par la table (`Executeur.suivre` : le nœud et toutes ses
    graphies). Sert à reconnaître, dans une trajectoire de la politique sur les comptes génériques, un « none » qui n'en est pas un pour la
    table (§16.8)."""
    m = re.fullmatch(r"follow\s+([#$]\d+)\s+(.+)", requete.strip())
    if not m or m.group(2).strip() not in CARTES:
        return False
    a = slot_du_repere(etat, m.group(1))
    if a is None or etat.noeuds[a].valeur.noeud is None:
        return False
    return bool(etat.ex.suivre(etat.noeuds[a].valeur.noeud, m.group(2).strip()))


def convertir(ex, dispo, tok, t: dict, session=None, relations=None) -> tuple[dict | None, Counter]:
    """Une trajectoire de référence → un enregistrement (voir le docstring du module) et ses comptes de couverture. Plan 2 : `session`
    porte la conversation (son tour déjà ouvert) ; `ex` peut être un `requetes.Lecteur` (une base à calques, `dispo` un
    `SortiesGeneriques`). §16 : `dispo` peut être un `sorties.SortiesDeLaProse` (la prose de 2Wiki sans la table : `relations` vide) ;
    chaque `follow` de la politique est alors rejoué en sorties génériques (`follows_generiques`)."""
    c = Counter()
    if not t.get("texte"):
        c["sans trajectoire (hors politique)"] += 1
        return None, c
    etat = Etat(t["question"], ex, tok, dispo, session=session) if relations is None else \
        Etat(t["question"], ex, tok, dispo, relations, session=session)
    decisions = []
    for requete, attendu in t["appels"]:
        c["pas de la référence"] += 1
        if etat.prose_generique and requete.startswith("follow "):
            c["pas follow de la référence"] += 1
            if attendu == "none" or attendu.startswith("error"):
                if attendu == "none" and la_table_a_une_valeur(etat, requete):
                    # §16.8 : la politique sur les comptes génériques n'a trouvé aucune sortie là où la table, qui étend le nœud à toutes
                    # ses graphies, avait une valeur ; ce refus se prend dans un état que le pilote ne distingue pas de ceux où suivre une
                    # graphie réussit (le premier pilote entraîné avec ces refus ne suivait plus les graphies) : la trajectoire est écartée,
                    # comme les `follow` non exprimables de la politique de la table
                    c["écartées : aucune sortie là où la table a une valeur"] += 1
                    return None, c
                c["sautés (résultat vide ou erreur)"] += 1
                continue
            c["pas follow non vides"] += 1
            if not follows_generiques(etat, requete, attendu, c, decisions):
                return None, c
            continue
        action, raison = action_de_requete(etat, requete)
        permis = etat.permis()
        if action is None or not permis.contient(action):
            raison = raison or raison_hors_masque(etat, permis, action)
            c[f"hors masque : {raison}"] += 1
            if attendu == "none" or attendu.startswith("error"):
                # la référence essaie une action dont le résultat est vide ou une erreur (une relation que la base n'a pas pour ce nœud,
                # une relation que la table ne porte pas : « presenter ») ; le masque l'interdit d'avance : le pas est sauté
                c["sautés (résultat vide ou erreur)"] += 1
                continue
            return None, c
        c["dans le masque"] += 1
        c[f"dans le masque : {SORTES[action.sorte]}"] += 1
        decisions.append(decision_enregistree(etat, permis, action))
        r = etat.jouer(action)
        if r.texte != attendu:
            c["résultat différent de la référence" if action.sorte != S_RECALL else "recall : un seul fait rendu (la référence en rend 3)"] += 1
    fin = S_REFUSE if REFUS.search(t["say"]) else S_ANSWER
    permis = etat.permis()
    c["décisions finales"] += 1
    if not permis.sortes[fin]:
        c[f"hors masque : {SORTES[fin]} non permis"] += 1
        return None, c
    c["dans le masque (finales)"] += 1
    decisions.append(decision_enregistree(etat, permis, Action(fin)))
    say, recopies = segments_de_say(t["say"], etat, tok)
    c["caractères de phrase"] += len(t["say"])
    c["caractères recopiés d'un nœud"] += recopies
    from pilote.pilote import rendre_phrase
    c["phrase rendue depuis les pointeurs = phrase de référence"] += rendre_phrase(etat, say, tok) == t["say"]
    rec = {"question": t["question"], "type": t["type"], "issue": t["issue"], "attendu": t["attendu"], "q": list(etat.jetons),
           "blocs": etat.blocs(), "decisions": decisions, "say": say}
    if etat.conversation is not None:
        rec["faits"] = etat.faits_blocs()
        rec["fins2"] = etat.fins_de_valeur()          # §16 : les fins permises d'une valeur notée (le masque de l'entraînement)
    if etat.generique:
        rec["calques"] = etat.calques_blocs()
    return rec, c


def convertir_tours(ex, dispo, tok, tours: list[dict], memoire, relations=None) -> tuple[list[dict], Counter]:
    """Les tours d'une conversation (ou d'un dialogue) rejoués dans une conversation neuve rangée dans takalaya : un tour ouvert à chaque
    fois (`Session.nouveau_tour`), ses requêtes traduites en actions pointées et jouées — les faits écrits par l'exécuteur sont ceux que
    le pilote relira au tour suivant. La conversation est jetée à la fin. Rend (un enregistrement par tour converti, comptes)."""
    from intellect.requetes import Session
    conv = memoire.ouvrir()
    s = Session(conversation=conv)
    recs, total = [], Counter()
    try:
        for tour in tours:
            s.nouveau_tour()
            t = {"question": tour["question"], "texte": tour.get("texte"), "appels": tour.get("appels", []), "say": tour.get("say") or "",
                 "type": f"conversation:{tour['sorte']}", "issue": tour.get("issue"), "attendu": tour.get("attendu")}
            rec, c = convertir(ex, dispo, tok, t, session=s, relations=relations)
            total.update(c)
            total[f"tours {tour['sorte']}"] += 1
            if rec is not None:
                rec["tour"] = tour.get("tour")
                recs.append(rec)
                total[f"tours {tour['sorte']} convertis"] += 1
    finally:
        conv.fermer()
    return recs, total


_TRAVAIL: dict = {}


def executeur_sur_archive(chemin_base: Path, corpus: Path, natures: bool = False, plan2: bool = False, generique: bool = False):
    """L'exécuteur des requêtes sur la base ouverte par `takalaya.Archive.open` (mmap, sans copie en mémoire) et ses graphies ; avec
    `natures`, chaque valeur de `follow` porte sa nature (le monde B des égalités, PLAN-AGENT §9.10) ; avec `plan2`, les requêtes de la
    conversation (`note`) et le chemin de calque des valeurs rendues (« #367 [2wiki] Polish-Russian War ») — les résultats écrits comme
    faits de la conversation (les trajectoires du plan 2 ont été faites ainsi) ; avec `generique` (§16), un `sorties.ExecuteurGenerique` :
    `follow` d'une sortie générique de la prose, sans la table."""
    import takalaya
    from intellect.requetes import Executeur, Graphies
    from pilote.sorties import ExecuteurGenerique
    base = takalaya.Archive.open(str(chemin_base))
    titres = Path(f"{corpus}.titres.txt").read_text(encoding="utf-8").splitlines()
    return (ExecuteurGenerique if generique else Executeur)(base, Graphies.depuis_fichier(Path(chemin_base).with_suffix(".graphies.json")), titres=titres, natures=natures,
                     chemins=plan2, generiques=plan2)


def _initialiser(chemin_base: str, corpus: str, chemin_tok: str, natures: bool = False, mode: str = "questions",
                 generique: bool = False) -> None:
    from pilote.jetons import charger
    tok = charger(Path(chemin_tok))
    if mode == "code":
        from intellect.deux_calques import charger as charger_code
        _, lec = charger_code(Path(chemin_base))
        _TRAVAIL.update(ex=lec, dispo=SortiesGeneriques(lec), tok=tok, mode=mode)
        return
    ex = executeur_sur_archive(Path(chemin_base), Path(corpus), natures, plan2=mode == "tours", generique=generique)
    _TRAVAIL.update(ex=ex, dispo=ex.sorties if generique else Disponibles(ex), tok=tok, mode=mode, relations=() if generique else None)
    if mode == "tours":
        from intellect.conversation import Memoire
        _TRAVAIL["memoire"] = Memoire()


def _convertir(t: dict):
    try:
        if _TRAVAIL["mode"] == "tours":
            if not t.get("tours"):
                return [], Counter({"sans tours (hors politique)": 1})
            return convertir_tours(_TRAVAIL["ex"], _TRAVAIL["dispo"], _TRAVAIL["tok"], t["tours"], _TRAVAIL["memoire"],
                                   _TRAVAIL.get("relations"))
        rec, c = convertir(_TRAVAIL["ex"], _TRAVAIL["dispo"], _TRAVAIL["tok"], t, relations=_TRAVAIL.get("relations"))
        return ([rec] if rec is not None else []), c
    except Exception as erreur:          # compté, pas fatal
        return [], Counter({f"erreur : {type(erreur).__name__}": 1})


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--trajectoires", type=Path, required=True)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--corpus", type=Path, default=None)
    p.add_argument("--tokeniseur", type=Path, default=RACINE_POC / "data" / "modeles" / "pilote.tokeniseur.json")
    p.add_argument("--sortie", type=Path, required=True, help="préfixe : <sortie>.<k>.pkl et <sortie>.resume.json")
    p.add_argument("--processus", type=int, default=8)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--par-fichier", type=int, default=20000)
    p.add_argument("--natures", action="store_true", help="monde B des égalités : la nature de chaque valeur de follow (trajectoires *.mondeB)")
    p.add_argument("--generique", action="store_true", help="§16 : la prose de 2Wiki sans la table des 28 relations (chaque follow de la "
                   "politique rejoué en sorties génériques, `sorties.py`)")
    p.add_argument("--mode", choices=["questions", "tours", "code"], default="questions",
                   help="questions : une trajectoire par question (2Wiki) ; tours : les dialogues et les conversations du plan 2 (un "
                        "enregistrement par tour, la conversation rangée dans takalaya) ; code : les questions de `deux_calques.py` sur la "
                        "base à calques (`--base data/calques/code-et-tests.rkyv`)")
    args = p.parse_args(argv)
    t0 = time.time()
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    total = Counter()
    lot, k = [], 0
    import itertools
    import multiprocessing as mp
    ctx = mp.get_context("fork")
    # les ouvriers sont créés AVANT de lire les trajectoires : ils n'en héritent pas (la mémoire reste celle d'un exécuteur par ouvrier)
    with ctx.Pool(args.processus, initializer=_initialiser, initargs=(str(args.base), str(args.corpus), str(args.tokeniseur), args.natures,
                                                                       args.mode, args.generique)) as pool, \
            gzip.open(args.trajectoires, "rt", encoding="utf-8") as f:
        trajectoires = (json.loads(x) for x in itertools.islice(f, args.limite))
        n = -1
        for n, (recs, c) in enumerate(pool.imap(_convertir, trajectoires, chunksize=16 if args.mode == "tours" else 64)):
            total.update(c)
            total["enregistrements"] += len(recs)
            lot += recs
            if len(lot) >= args.par_fichier:
                pickle.dump(lot, open(f"{args.sortie}.{k}.pkl", "wb"))
                lot, k = [], k + 1
            if (n + 1) % 10000 == 0:
                print(f"  {n + 1:,} · {time.time() - t0:.0f} s · {total['enregistrements']:,} enregistrements", flush=True)
    if lot:
        pickle.dump(lot, open(f"{args.sortie}.{k}.pkl", "wb"))
    pas = total["pas de la référence"]
    resume = {"trajectoires": n + 1, "comptes": dict(sorted(total.items())),
              "couverture des pas (dans le masque / pas de la référence) %": round(100 * total["dans le masque"] / max(1, pas), 3),
              "couverture hors pas sautés %": round(100 * total["dans le masque"] / max(1, pas - total["sautés (résultat vide ou erreur)"]), 3),
              "part recopiée de la phrase %": round(100 * total["caractères recopiés d'un nœud"] / max(1, total["caractères de phrase"]), 1),
              "duree_s": round(time.time() - t0), "base": str(args.base), "natures (monde B)": args.natures, "mode": args.mode,
              "générique (sans la table)": args.generique}
    if args.generique:
        f = total["pas follow non vides"]
        resume["follow non vides exprimés en sorties génériques %"] = round(
            100 * (total["follow : une sortie générique"] + sum(v for k, v in total.items() if k.startswith("follow : deux sorties"))) / max(1, f), 3)
    Path(f"{args.sortie}.resume.json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
