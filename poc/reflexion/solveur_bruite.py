"""Le solveur bruité de la réparation (PLAN-INTELLIGENCE P5, « hypothèse / test / retour » ; PLAN-REFLEXION §22.4 point 1).

À quoi ça sert : les démonstrations de réparation du jeu v3 viennent d'un solveur qui connaît la mutation et répare du premier coup ; le
pilote n'y a jamais vu « un essai raté → relire l'erreur → rembobiner → un second essai ». En boucle fermée, 93 % de ses réparations ratées
sont UN essai (site et correction devinés, test rouge, `rembobiner`, `rendre échec`) : il refait la forme de la trajectoire du solveur. Ce
module joue, pour une part réglée des tâches, un ou plusieurs essais FAUX plausibles avant le juste : la trajectoire démontrée contient
alors le retour d'information (la fenêtre après le test rouge, l'erreur relue) avant la décision suivante.

Un essai faux plausible, c'est l'une des deux erreurs que le pilote fait vraiment (rapport F3 §5) :
- **le mauvais site** : un autre nœud du même type que le site muté, dans la même fonction (une autre comparaison, un autre littéral entier,
  une autre opération booléenne), corrigé de la même forme (son opérateur inversé, sa constante ± 1) — tiré par sha256 de l'id ;
- **la mauvaise correction au bon site** (`solveurs.ops_de_correction(juste=False)`) : l'autre opérateur, la constante de l'autre côté,
  un autre rang d'argument, une copie sans changement d'une condition.
Le choix entre les deux et la part de tâches bruitées sont tirés par sha256 de l'id de la tâche (`tirage`) : déterministes, rejouables.

Exemple (jeu v3, dev, `réparation:…voisinage.py:autre_parente.parente:217:comparaison:15613`, `==` muté en `!=`, deux comparaisons dans la
fonction) : `lancer_tests` (échec) ; `lire #erreur` ; `noter hypothèse #parente fonction_fautive=parente` ; descente vers l'AUTRE comparaison
(`opérande#2`) ; `copier $1 #autre opérateurs#1="!="` ; `remplacer` ; `lancer_tests` (échec : 1 sur 1 échouent encore) ; `lire #erreur2` (la
nouvelle trace) ; `rembobiner` ; descente vers la bonne comparaison ; `noter valeur_retenue #site opérateur===` ; `copier $4 #site
opérateurs#1="=="` ; `remplacer` ; `lancer_tests` (ok) ; `essayer` ; `rendre fait`.

Rien n'est modifié dans `solveurs.py` : ce module importe ses briques (`aller_a`, `faire_toutes`, `ops_de_correction`, `valeur_de_note`).
"""

from __future__ import annotations

import hashlib

from code_python.convention import valeur_en_texte
from reflexion.solveurs import Enregistreur, aller_a, faire_toutes, ops_de_correction, valeur_de_note

PART_BRUITEE = 0.5                   # la part des tâches jouées avec un essai faux d'abord (réglable : `part`)
ESSAIS_FAUX_MAX = 1                  # essais faux avant le juste (1 : « raté → relu → juste » ; 2 : deux ratés)
# l'attribut qui porte la valeur mutée, par type de site (comme `recherche.CLE_D_INVERSE`)
CLE_DE_VALEUR = {"comparaison": "opérateurs#1", "opération_booléenne": "opérateur", "littéral": "texte"}
INVERSE_DE_COMPARAISON = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "=="}


def tirage(cle: str, modulo: int) -> int:
    """Un entier de [0, modulo) tiré par sha256 de la clé : le même sur toute machine (comme `reflexion.recherche.tirage`)."""
    return int(hashlib.sha256(cle.encode("utf-8")).hexdigest()[:12], 16) % modulo


def bruitee(identifiant: str, part: float = PART_BRUITEE) -> bool:
    """Cette tâche est-elle jouée avec un essai faux d'abord ? `part` = 0,5 : une tâche sur deux, fixée par son id."""
    return tirage(f"bruit:{identifiant}", 10_000) < int(part * 10_000)


def sites_de_meme_type(env, fonction: int, site: int, type_: str) -> list[int]:
    """Les autres nœuds de ce type dans l'étendue de la fonction (le fichier de la base, par `t.noeuds_du_fichier` et `m.span`), dans l'ordre
    du texte ; sans le site muté. Une comparaison à deux opérateurs (`a < b < c`) et un littéral qui n'est pas un entier sont écartés (la
    correction de même forme ne s'y écrit pas)."""
    t, m = env.t, env.m
    e = m.span(fonction)
    if e is None:
        return []
    fichier, debut, fin = e[0], e[1], e[2]
    sortie = []
    for n in t.noeuds_du_fichier.get(fichier, ()):
        if n == site or t.type_de(n) != type_:
            continue
        x = m.span(n)
        if x is None or x[1] < debut or x[2] > fin:
            continue
        if type_ == "comparaison" and (t.attribut(n, "opérateurs#2") is not None or t.attribut(n, "opérateurs#1") not in INVERSE_DE_COMPARAISON):
            continue
        if type_ == "littéral" and not (t.attribut(n, "texte") or "").isdigit():
            continue
        if type_ == "opération_booléenne" and t.attribut(n, "opérateur") not in ("and", "or"):
            continue
        sortie.append(n)
    return sorted(sortie, key=lambda n: (m.span(n)[1], n))


def mutation_du_mauvais_site(env, mutation: dict, autre: int) -> dict | None:
    """Une « mutation » fictive sur un autre site de même type, telle que la correction de même forme (`ops_de_correction(juste=True)`) y
    écrit une valeur plausible : pour une comparaison, l'opérateur inversé de celui qui est écrit ; pour un booléen, l'autre ; pour une
    constante, l'entier + 1. Rien pour les autres sortes (renvoi, argument supprimé, condition niée : la mauvaise correction au bon site)."""
    t, sorte = env.t, mutation["sorte"]
    if sorte == "comparaison":
        actuel = t.attribut(autre, "opérateurs#1")
        if actuel not in INVERSE_DE_COMPARAISON:
            return None
        return {"sorte": "comparaison", "ancien": INVERSE_DE_COMPARAISON[actuel], "nouveau": actuel}
    if sorte == "booléen":
        actuel = t.attribut(autre, "opérateur")
        if actuel not in ("and", "or"):
            return None
        return {"sorte": "booléen", "ancien": "or" if actuel == "and" else "and", "nouveau": actuel}
    if sorte == "constante":
        actuel = t.attribut(autre, "texte")
        if not (actuel or "").isdigit():
            return None
        return {"sorte": "constante", "ancien": str(int(actuel) + 1), "nouveau": actuel}
    return None


def noms_de_la_fonction(env, fonction: int, sauf: tuple[str, ...]) -> list[str]:
    """Les noms (`nom`, `paramètre`) écrits dans l'étendue de la fonction, distincts, dans l'ordre du texte, hors de `sauf` : les candidats
    plausibles d'un renvoi faux (`return k` au lieu de `return resultat`)."""
    t, m = env.t, env.m
    e = m.span(fonction)
    if e is None:
        return []
    vus, sortie = set(sauf), []
    noeuds = [n for n in t.noeuds_du_fichier.get(e[0], ()) if t.type_de(n) in ("nom", "paramètre") and (x := m.span(n)) is not None
              and e[1] <= x[1] and x[2] <= e[2]]
    for n in sorted(noeuds, key=lambda n: (m.span(n)[1], n)):
        nom = t.attribut(n, "nom")
        if nom and nom not in vus and nom.isidentifier():
            vus.add(nom)
            sortie.append(nom)
    return sortie


def ops_de_correction_essais(env, tache: dict, mutation: dict, site: int, k: int, juste: bool) -> list[str]:
    """`solveurs.ops_de_correction`, à deux différences : (1) la constante s'écrit NUE (`texte=2`, pas `texte="2"` : les deux donnent le même
    littéral dans takalaya — vérifié —, mais seule la nue est dans la grammaire typée du pilote, `fin_permise` ; 217 pas de F3 étaient exclus
    pour cela) ; (2) le renvoi faux renomme vers un AUTRE nom de la fonction (`noms_de_la_fonction`), pas vers « nouveau_ » (un nom que la
    fenêtre ne montre jamais : hors grammaire)."""
    sorte = mutation["sorte"]
    if sorte == "constante":
        valeur = mutation["ancien"] if juste else str(2 * int(mutation["nouveau"]) - int(mutation["ancien"]) if mutation["ancien"].isdigit() else 0)
        return [f"<op> copier ${k} #{site} texte={valeur} </op>", f"<op> remplacer #{site} ${k} </op>"]
    if sorte == "argument_supprimé" and not juste:
        # le mauvais NOM au bon rang (ce que le pilote fait : `argument#1=mots` pour `nouveaux`, rapport F3 §5 b) ; le mauvais rang de P4 ne
        # vaut rien quand l'appel n'a qu'un argument (rang + 1 retombe sur 1 : la correction « fausse » était la juste, 2 tâches sur 8 à la fumée)
        autres = noms_de_la_fonction(env, tache["but"]["cible"], (mutation["nom"],))
        if autres:
            nom = autres[tirage(f"argument:{tache['id']}", len(autres))]
            calque = env.calque_de(site)
            return [f"<op> créer ${k} nom dans=#{calque} nom={valeur_en_texte(nom)} contexte=lecture </op>",
                    f"<op> copier ${k + 1} #{site} +argument#{mutation['rang']}:${k} </op>", f"<op> remplacer #{site} ${k + 1} </op>"]
    if sorte == "renvoi" and not juste:
        autres = noms_de_la_fonction(env, tache["but"]["cible"], (mutation["ancien"], mutation["nouveau"]))
        if autres:
            return [f"<op> renommer ${k} #{site} {autres[tirage(f'renvoi:{tache['id']}', len(autres))]} </op>"]
    return ops_de_correction(env, mutation, site, k, juste)


def essai_faux(env, tache: dict, k: int, rang: int) -> tuple[int, list[str], str]:
    """Le k-ième essai faux d'une tâche : (site visé, opérations, sorte de l'erreur : « mauvais_site » ou « mauvaise_correction »). Le mauvais
    site quand il en existe un et que le tirage le choisit (deux fois sur trois) ; la mauvaise correction au bon site sinon."""
    f, site, mutation = tache["but"]["cible"], tache["vérité"]["site"], tache["mutation"]
    autres = sites_de_meme_type(env, f, site, mutation.get("type") or "")
    if autres and tirage(f"site:{tache['id']}:{rang}", 3) != 0:
        autre = autres[tirage(f"autre:{tache['id']}:{rang}", len(autres))]
        fictive = mutation_du_mauvais_site(env, mutation, autre)
        if fictive is not None:
            return autre, ops_de_correction_essais(env, tache, fictive, autre, k, True), "mauvais_site"
    return site, ops_de_correction_essais(env, tache, mutation, site, k, False), "mauvaise_correction"


def note_d_un_essai(ops: list[str], mutation: dict) -> str | None:
    """La valeur qu'un essai écrit, au format de `valeur_de_note`, lue dans ses opérations : `copier $1 #s opérateurs#1="!="` → « opérateur=!= » ;
    `opérateur="and"` → « opérateur=and » ; `texte=3` → « texte=3 » ; `renommer $1 #s sortie` → « nom=sortie » ; `créer $1 nom … nom=mots`
    puis `copier $2 #s +argument#2:$1` → « argument#2=mots » ; une copie sans changement (condition niée) → la négation contraire de la juste.

    À quoi ça sert (correction (a'), rapport P5 §5.6) : l'essai faux des démonstrations est précédé, comme l'essai juste, d'une note
    `valeur_retenue` (ici la valeur FAUSSE qu'il va écrire). Sans elle, l'état « une note valeur_retenue, des écritures, un test rouge » n'existe
    dans les démonstrations que pour les 20 échecs du solveur, qui rendent « échec » : le pilote entraîné sans les pas de l'essai faux, qui note
    toujours avant d'écrire, abandonnait après son premier test rouge (435 réparations sur 673 : `rembobiner`, `rendre`)."""
    import json
    import re
    nom_cree = {}
    for op in ops:
        mots = op.split()
        if len(mots) > 3 and mots[1] == "créer" and (m := re.search(r" nom=(\S+)", op)):
            nom_cree[mots[2]] = m.group(1).strip('"')
    for op in ops:
        mots = op.split()
        if len(mots) > 4 and mots[1] == "renommer":
            return f"nom={mots[4]}"
        if (m := re.search(r"opérateurs#1=(\S+)", op)):
            x = m.group(1)
            try:
                x = json.loads(x)
            except ValueError:
                pass
            return f"opérateur={x}"
        if mots[1:2] == ["copier"] and (m := re.search(r" opérateur=(\S+)", op)):
            return f"opérateur={m.group(1).strip(chr(34))}"
        if mots[1:2] == ["copier"] and (m := re.search(r" texte=(\S+)", op)):
            return f"texte={m.group(1).strip(chr(34))}"
        if (m := re.search(r"\+argument#(\d+):(\$\d+)", op)) and m.group(2) in nom_cree:
            return f"argument#{m.group(1)}={nom_cree[m.group(2)]}"
    if mutation.get("sorte") == "condition_niée":
        return "négation=" + ("ajouter" if mutation.get("nouveau") == "not" else "retirer")
    return None


def aller_au_site(rec: Enregistreur, site: int) -> None:
    """`aller_a` puis, si le site n'est pas le nœud en cours, `lire #site` : sa vue montre ses parties (l'opérande d'une négation, les
    arguments d'un appel), que la correction doit pouvoir pointer. Après un `rembobiner`, le site est souvent encore dans la fenêtre sans
    être le nœud en cours : `aller_a` seul ne rouvre pas sa vue (un `copier` de l'opérande sortait du masque à l'essai de fumée)."""
    aller_a(rec, site)
    if rec.env.courant != site:
        rec.faire(f"lire #{site}")


def solveur_reparation_bruite(rec: Enregistreur, tache: dict, part: float = PART_BRUITEE, essais_faux_max: int = ESSAIS_FAUX_MAX,
                              forcer: bool | None = None, noter_l_essai_faux: bool = False) -> dict:
    """La réparation avec, pour une part des tâches, des essais faux d'abord (voir l'en-tête). `forcer` : vrai / faux impose le bruit ou
    son absence (les tests) ; rien : `bruitee(id, part)`. Rend le bilan : {"bruitée", "essais" (chaque essai : site, sorte, verdict), "fini"}.

    La trajectoire : `lancer_tests` ; `lire` la première erreur ; `noter hypothèse` ; pour chaque essai faux : aller au site, la correction,
    `lancer_tests` (échec), `lire` la première erreur du NOUVEAU test rouge (le retour d'information), `rembobiner` ; puis l'essai juste :
    aller au site, `noter valeur_retenue`, la correction, `lancer_tests`, `essayer`, `rendre fait` (ou `rembobiner`, `rendre échec`)."""
    env = rec.env
    f, site, mutation = tache["but"]["cible"], tache["vérité"]["site"], tache["mutation"]
    bruit = bruitee(tache["id"], part) if forcer is None else forcer
    bilan: dict = {"bruitée": bruit, "essais": []}
    rec.faire("lancer_tests")
    erreurs = env.erreurs_du_cadre.get(env.cadre.calque, [])
    if erreurs:
        rec.faire(f"lire #{erreurs[0]}")
    rec.noter("hypothèse", f, f"fonction_fautive={env.nom_de(f)}")
    k = 1
    if bruit:
        for rang in range(essais_faux_max):
            cible, ops, sorte = essai_faux(env, tache, k, rang)
            k += 3
            # les pas de l'essai faux sont marqués (`rec.essai_faux`, lu par `code_essais.EnregistreurEssais`) : la descente vers un mauvais
            # site et les écritures fausses ; le `lancer_tests` qui suit, la relecture de l'erreur et `rembobiner` ne le sont pas
            rec.essai_faux = sorte == "mauvais_site"
            aller_au_site(rec, cible)
            rec.essai_faux = True
            if noter_l_essai_faux and (note := note_d_un_essai(ops, mutation)) is not None:
                rec.noter("valeur_retenue", cible, note)            # (a') la note de l'essai faux : sa valeur fausse, hors de la perte
            ecrites = faire_toutes(rec, ops)
            rec.essai_faux = False
            retour = rec.faire("lancer_tests") if ecrites else "erreur"
            bilan["essais"].append({"site": cible, "sorte": sorte, "verdict": "ok" if retour.startswith("ok") else "échec"})
            if retour.startswith("ok"):                      # (une correction fausse qui passe les tests : gardée, c'est le juge qui tranche)
                rec.faire("essayer")
                rec.faire("rendre fait")
                bilan["fini"] = "fait par un essai faux"
                return bilan
            nouvelles = env.erreurs_du_cadre.get(env.cadre.calque, [])
            if nouvelles:
                rec.faire(f"lire #{nouvelles[0]}")           # relire l'erreur du second test rouge avant de décider
            if env.ouvert.ecritures:
                rec.faire("rembobiner")
    aller_au_site(rec, site)
    rec.noter("valeur_retenue", site, valeur_de_note(mutation))
    ops = ops_de_correction_essais(env, tache, mutation, site, k, True)
    ok = faire_toutes(rec, ops) and rec.faire("lancer_tests").startswith("ok")
    bilan["essais"].append({"site": site, "sorte": "juste", "verdict": "ok" if ok else "échec"})
    if ok:
        rec.faire("essayer")
    elif env.ouvert.ecritures:
        rec.faire("rembobiner")
    rec.faire("rendre fait" if ok else "rendre échec")
    bilan["fini"] = "fait" if ok else "échec"
    return bilan


def essais_d_une_trajectoire(actions: list[str]) -> int:
    """Le nombre d'essais d'une trajectoire : les `lancer_tests` joués après au moins une écriture (une opération `<op>`) depuis le dernier
    `rembobiner` / `essayer` / début. Le `lancer_tests` de diagnostic (avant toute écriture) ne compte pas.

    Exemple : [lancer_tests, lire, noter, lire, <op>, <op>, lancer_tests, lire, rembobiner, lire, noter, <op>, <op>, lancer_tests, essayer,
    rendre fait] → 2."""
    essais, ecrit = 0, False
    for a in actions:
        if a.startswith("<op>"):
            ecrit = True
        elif a == "lancer_tests":
            if ecrit:
                essais += 1
        elif a in ("rembobiner", "essayer") or a.startswith("rendre"):
            ecrit = False
    return essais
