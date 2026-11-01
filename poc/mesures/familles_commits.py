"""M2 de PLAN-INTELLIGENCE §4 : les familles d'opérations des commits d'un fichier.

À quoi ça sert : le plan (§2.6) propose qu'une petite tête reconnaisse dans la demande une « famille d'opérations » (ajouter un
paramètre, renommer, changer un littéral…) au lieu de comprendre la langue. Cette mesure dit combien de familles il faut pour couvrir
80 % des commits réels, et, dans chaque famille, quelle part des commits n'a que des valeurs neuves couvertes par M1 (a)–(e).

Ce qu'elle fait :
1. les commits : CommitPackFT dev (665 fichiers) et une tranche du train tirée par hachage (graine 20261101), 2 000 en tout ;
2. pour chaque commit, les **changements de tête** sur l'appariement des deux arbres de l'analyseur (`code_python.differences.apparier`)
   : un nœud d'après non apparié dont le parent l'est (ajout), un nœud d'avant non apparié dont le parent l'est (retrait), un ajout et un
   retrait au même rôle du même parent (remplacement), un nœud apparié dont les attributs changent (changement). Exemple : `x = f(a)` →
   `x = f(a, b)` donne un seul changement de tête, « ajout nom au rôle argument d'un appel » ;
3. chaque changement de tête reçoit une **sorte** (table `sorte_du_changement`, écrite après lecture des changements les plus fréquents
   du dev : littéral changé, import, renommage, argument ajouté…) ; la **famille** d'un commit est l'ensemble de ses sortes (la mise en
   forme n'y entre que seule) ;
4. à part, les mots du message : le premier mot (le verbe, ramené à sa base) et le mot suivant qui n'est pas vide (l'objet).

Lancement (après `mesures.couverture_code`, dont il lit les valeurs classées) :
`cd poc && ../.venv/bin/python -m mesures.familles_commits` ; sorties `data/mesures/familles_commits.*`.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
import warnings
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_python.operations import base_du_role  # noqa: E402
from mesures import couverture_code as cc  # noqa: E402

MESURES = RACINE_POC / "data" / "mesures"
TYPES_IMPORT = {"import", "import_depuis", "nom_importé"}
CLES_DE_FORME = {"parenthèses", "guillemet", "préfixe", "multiligne", "lignes", "espaces", "colonne", "sans_saut_final", "sinon_bloc",
                 "parenthèses_de_l_appel", "texte_fstring", "simple"}
COLLECTIONS = {"liste", "dictionnaire", "n_uplet", "ensemble"}
INSTRUCTIONS = {"affectation": "affectation", "affectation_augmentée": "affectation", "affectation_annotée": "affectation",
                "instruction_expression": "appel", "si": "condition", "renvoi": "renvoi", "essai": "exception", "lever": "exception",
                "boucle_pour": "boucle", "boucle_tant_que": "boucle", "assertion": "assertion", "avec": "bloc avec",
                "passer": "pass", "suppression": "suppression"}
MASCULINS = {"appel", "renvoi", "bloc avec", "pass"}
VERBE_PARTICIPE = {"ajout": "ajouté", "retrait": "retiré", "remplacement": "changé", "changement": "changé"}
MOTS_VIDES = {"a", "an", "the", "to", "of", "in", "on", "for", "and", "or", "is", "be", "it", "this", "that", "with", "from", "by", "at",
              "as", "some", "all", "new", "more", "unused", "missing", "small", "minor", "default"}
# les verbes ramenés à leur base (les plus fréquents des messages, lus sur le dev) ; sinon on retire -ed / -es / -s / -ing
BASES = {"added": "add", "adds": "add", "adding": "add", "fixed": "fix", "fixes": "fix", "fixing": "fix", "removed": "remove",
         "removes": "remove", "removing": "remove", "updated": "update", "updates": "update", "updating": "update", "changed": "change",
         "changes": "change", "changing": "change", "use": "use", "used": "use", "uses": "use", "using": "use", "made": "make",
         "makes": "make", "moved": "move", "moves": "move", "renamed": "rename", "renames": "rename", "bumped": "bump", "bumps": "bump",
         "improved": "improve", "improves": "improve", "allowed": "allow", "allows": "allow", "handled": "handle", "handles": "handle",
         "implemented": "implement", "replaced": "replace", "replaces": "replace", "set": "set", "sets": "set", "deleted": "delete",
         "cleaned": "clean", "refactored": "refactor", "corrected": "correct", "enabled": "enable", "disabled": "disable",
         "converted": "convert", "switched": "switch", "increased": "increase", "reverted": "revert", "ignored": "ignore",
         "created": "create", "supported": "support", "tweaked": "tweak", "upgraded": "upgrade", "simplified": "simplify"}


# ═══════════════════════════════ les changements de tête ═══════════════════════════════

def role_dans_parent(arbre, n: int) -> str:
    p = arbre.noeuds[n].parent
    return next((r for r, e in arbre.noeuds[p].parties if e == n), "") if p is not None else ""


def est_docstring(arbre, n: int) -> bool:
    """Le nœud est une chaîne isolée (une instruction-expression dont la valeur est un littéral chaîne), ou ce littéral."""
    x = arbre.noeuds[n]
    if x.type == "littéral" and x.attributs.get("sorte") == "str":
        p = arbre.noeuds.get(x.parent) if x.parent is not None else None
        return p is not None and p.type == "instruction_expression"
    if x.type == "instruction_expression" and x.parties:
        v = arbre.noeuds[x.parties[0][1]]
        return v.type == "littéral" and v.attributs.get("sorte") == "str"
    return False


def sous_un_import(arbre, n: int) -> bool:
    x = arbre.noeuds[n]
    while x is not None:
        if x.type in TYPES_IMPORT:
            return True
        x = arbre.noeuds.get(x.parent) if x.parent is not None else None
        if x is not None and x.est_calque:
            return False
    return False


def changements_de_tete(ctx) -> list[dict]:
    """Les changements de tête d'un commit (voir l'en-tête) : action, type, rôle (sans rang), type du parent, nœud, clés changées."""
    av, ap, pa = ctx.avant, ctx.apres, ctx.paires
    pris = set(pa.values())
    inverse = {b: a for a, b in pa.items()}
    ajouts: dict[tuple, list[int]] = defaultdict(list)
    retraits: dict[tuple, list[int]] = defaultdict(list)
    sortie = []
    for a in ap.prefixe:
        n = ap.noeuds[a]
        if n.parent is None:
            continue
        if a not in pa and n.parent in pa:
            ajouts[(n.parent, role_dans_parent(ap, a))].append(a)
        elif a in pa and ap.etiquette(a) != av.etiquette(pa[a]):
            b = av.noeuds[pa[a]]
            cles = sorted(k for k in set(n.attributs) | set(b.attributs) if n.attributs.get(k) != b.attributs.get(k))
            sortie.append({"action": "changement", "type": n.type, "rôle": base_du_role(role_dans_parent(ap, a))[0],
                           "parent": ap.noeuds[n.parent].type, "côté": "après", "nœud": a, "clés": cles})
    for b in av.prefixe:
        n = av.noeuds[b]
        if n.parent is None:
            continue
        if b not in pris and n.parent in pris:
            retraits[(inverse[n.parent], role_dans_parent(av, b))].append(b)
    for cle, liste in ajouts.items():
        anciens = retraits.pop(cle, [])
        for i, a in enumerate(liste):
            action = "remplacement" if i < len(anciens) else "ajout"
            sortie.append({"action": action, "type": ap.noeuds[a].type, "rôle": base_du_role(cle[1])[0], "parent": ap.noeuds[cle[0]].type,
                           "côté": "après", "nœud": a, "clés": []})
        for b in anciens[len(liste):]:
            sortie.append({"action": "retrait", "type": av.noeuds[b].type, "rôle": base_du_role(cle[1])[0],
                           "parent": ap.noeuds[cle[0]].type, "côté": "avant", "nœud": b, "clés": []})
    for cle, liste in retraits.items():
        for b in liste:
            sortie.append({"action": "retrait", "type": av.noeuds[b].type, "rôle": base_du_role(cle[1])[0],
                           "parent": ap.noeuds[cle[0]].type, "côté": "avant", "nœud": b, "clés": []})
    return sortie


def sorte_du_changement(ctx, c: dict) -> str:
    """La sorte d'un changement de tête (la table lue sur les changements fréquents du dev ; voir le rapport §M2)."""
    arbre = ctx.apres if c["côté"] == "après" else ctx.avant
    t, role, parent, action = c["type"], c["rôle"], c["parent"], c["action"]
    participe = VERBE_PARTICIPE[action]
    if t in TYPES_IMPORT or parent in TYPES_IMPORT or sous_un_import(arbre, c["nœud"]):
        return "import"
    if t in ("commentaire", "commentaire_de_fin"):
        return "commentaire"
    if t == "ligne_vide" or (action == "changement" and set(c["clés"]) <= CLES_DE_FORME):
        return "mise en forme"
    if est_docstring(arbre, c["nœud"]):
        return "docstring"
    if action == "changement":
        if "nom" in c["clés"]:
            noeud = arbre.noeuds[c["nœud"]]
            if role == "fonction" and parent == "appel":
                return "appelé changé"
            if (noeud.est_calque or t == "paramètre" or t == "attribut" and noeud.attributs.get("contexte") == "écriture"
                    or t == "nom" and noeud.attributs.get("contexte") in cc.CONTEXTES_DE_DEFINITION | {"définition"}):
                return "définition renommée"
            return "référence changée"
        if "texte" in c["clés"] and t == "littéral":
            return "littéral changé"
        return "opérateur ou attribut changé"
    if t == "fonction":
        return f"fonction {'ajoutée' if action == 'ajout' else 'retirée' if action == 'retrait' else 'remplacée'}"
    if t == "classe":
        return f"classe {'ajoutée' if action == 'ajout' else 'retirée' if action == 'retrait' else 'remplacée'}"
    if t == "paramètre" or parent == "paramètre" or role == "paramètre":
        return f"paramètre {participe}"
    if role == "décorateur":
        return "décorateur"
    if role in ("argument", "mot_clé") and parent == "appel":
        if action == "remplacement" and t == "littéral":
            return "littéral changé"
        return f"argument {participe}"
    if t == "littéral" and action == "remplacement":
        return "littéral changé"
    if role == "corps" or role == "sinon" or t in INSTRUCTIONS and parent in ("fonction", "classe", "fichier", "si", "boucle_pour",
                                                                                "boucle_tant_que", "avec", "essai", "gestionnaire"):
        groupe = INSTRUCTIONS.get(t, "autre instruction")
        e = "" if groupe in MASCULINS else "e"
        return f"{groupe} {'ajouté' if action == 'ajout' else 'retiré' if action == 'retrait' else 'changé'}{e}"
    if parent in COLLECTIONS:
        return "élément de collection"
    return "expression changée"


def famille(sortes: list[str]) -> str:
    """La famille : les sortes distinctes, dans l'ordre alphabétique, jointes par « + » ; la mise en forme seule si rien d'autre."""
    s = sorted(set(sortes) - {"mise en forme"})
    if not s:
        return "mise en forme seule"
    return " + ".join(s)


def sorte_dominante(sortes: list[str]) -> str:
    """La sorte la plus fréquente parmi les changements de tête (hors mise en forme ; égalité : l'ordre alphabétique)."""
    c = Counter(x for x in sortes if x != "mise en forme")
    if not c:
        return "mise en forme seule"
    return sorted(c.items(), key=lambda x: (-x[1], x[0]))[0][0]


# ═══════════════════════════════ le message ═══════════════════════════════

def base_du_verbe(mot: str) -> str:
    m = mot.lower()
    if m in BASES:
        return BASES[m]
    for fin, rempl in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if m.endswith(fin) and len(m) > len(fin) + 2:
            return m[: -len(fin)] + rempl
    return m


def verbe_et_objet(message: str) -> tuple[str, str]:
    """Le premier mot du message ramené à sa base, et le premier mot suivant qui n'est pas vide (en minuscules).
    Exemple : « Added logging to the parser » → (« add », « logging »)."""
    mots = re.findall(r"[A-Za-z][A-Za-z0-9_.'-]*", message.splitlines()[0] if message else "")
    if not mots:
        return "", ""
    verbe = base_du_verbe(mots[0])
    objet = next((m.lower().strip("'.") for m in mots[1:] if m.lower() not in MOTS_VIDES), "")
    return verbe, objet


# ═══════════════════════════════ un commit ═══════════════════════════════

def classer_commit(paquet: dict) -> dict | None:
    """Les changements de tête d'un commit, leurs sortes, sa famille, sa sorte dominante, son verbe et son objet."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ctx = cc.Contexte(paquet)
    except (SyntaxError, ValueError, RecursionError):
        return None
    changements = changements_de_tete(ctx)
    sortes = [sorte_du_changement(ctx, c) for c in changements]
    verbe, objet = verbe_et_objet(paquet.get("message") or "")
    return {"numero": paquet.get("numero"), "chemin": paquet["chemin"], "dépôt": paquet.get("depot"), "message": paquet.get("message"),
            "changements": len(changements), "sortes": dict(Counter(sortes)), "famille": famille(sortes),
            "dominante": sorte_dominante(sortes), "verbe": verbe, "objet": objet,
            "atomes": sorted({f"{c['action']} {c['type']} ({c['rôle']} de {c['parent']})" for c in changements})}


def famille_du_plan3(sortes: set[str]) -> str | None:
    """La famille du plan 3 (PLAN-REFLEXION, `reflexion/taches.py`) dont le commit a la forme, ou rien :
    - « paramètre » : un paramètre ajouté, et au plus des arguments ajoutés aux appels ;
    - « renommage » : une définition renommée (variable, paramètre, fonction), et au plus des références et des appelés changés ;
    - « remplacement » : des appelés changés (un appel de `f` devient un appel de `f_enveloppe`), et au plus une fonction ajoutée et des
      imports ;
    - « commit » : tout commit (la famille générique : 100 % par construction)."""
    s = sortes - {"mise en forme"}
    if "paramètre ajouté" in s and s <= {"paramètre ajouté", "argument ajouté"}:
        return "paramètre"
    if "définition renommée" in s and s <= {"définition renommée", "référence changée", "appelé changé"}:
        return "renommage"
    if "appelé changé" in s and s <= {"appelé changé", "fonction ajoutée", "import"}:
        return "remplacement"
    return None


def extrait_du_diff(avant: str, apres: str, lignes: int = 4) -> str:
    d = [l for l in difflib.unified_diff(avant.splitlines(), apres.splitlines(), lineterm="", n=0)
         if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    return "\n".join(x[:110] for x in d[:lignes]) + ("\n…" if len(d) > lignes else "")


# ═══════════════════════════════ le tout ═══════════════════════════════

def couverture_m1(chemin: Path) -> dict[int, bool]:
    """numéro de CommitPackFT → toutes ses valeurs neuves en (a)–(e) de M1 (copie c1–c3), lu dans `couverture_code.valeurs.jsonl`."""
    sortie = {}
    for ligne in chemin.open(encoding="utf-8"):
        x = json.loads(ligne)
        if x["jeu"] in ("commitpackft-dev", "commitpackft-train-m2") and x["analysé"]:
            sortie[x["numero"]] = all(cc.couvert(cc.categorie(v)) for v in x["valeurs"])
    return sortie


def resumer(commits: list[dict], couverts: dict[int, bool], paquets: dict[int, dict]) -> dict:
    n = len(commits)
    familles = Counter(c["famille"] for c in commits)
    dominantes = Counter(c["dominante"] for c in commits)

    def courbe(compteur: Counter) -> dict:
        cumul, k80, k = 0, None, 0
        for k, (_, x) in enumerate(compteur.most_common(), 1):
            cumul += x
            if k80 is None and cumul >= 0.8 * n:
                k80 = k
        top = {t: round(100 * sum(x for _, x in compteur.most_common(t)) / n, 1) for t in (1, 5, 10, 20, 30, 50, 100)}
        return {"familles distinctes": len(compteur), "familles pour 80 %": k80, "part couverte par les t premières (%)": top,
                "familles vues une seule fois": sum(1 for x in compteur.values() if x == 1)}

    def table(compteur: Counter, cle: str, k: int = 30) -> list[dict]:
        sortie = []
        for f, x in compteur.most_common(k):
            membres = [c for c in commits if c[cle] == f]
            avec = [c for c in membres if c["numero"] in couverts]
            ok = sum(1 for c in avec if couverts[c["numero"]])
            sortie.append({"famille": f, "commits": x, "%": round(100 * x / n, 1),
                           "valeurs toutes en (a)–(e)": f"{ok} / {len(avec)}",
                           "% en (a)–(e)": round(100 * ok / len(avec), 1) if avec else None})
        return sortie

    exemples = {}
    for f, _ in familles.most_common(10):
        membres = sorted((c for c in commits if c["famille"] == f), key=lambda c: hashlib.sha256(f"{cc.GRAINE}:{c['numero']}".encode()).hexdigest())
        exemples[f] = [{"numéro": c["numero"], "dépôt": c["dépôt"], "message": (c["message"] or "")[:110],
                        "diff": extrait_du_diff(paquets[c["numero"]]["avant"], paquets[c["numero"]]["apres"])} for c in membres[:3]]
    plan3 = Counter(famille_du_plan3(set(c["sortes"])) for c in commits)
    plan3_ok = Counter(famille_du_plan3(set(c["sortes"])) for c in commits if couverts.get(c["numero"]))
    verbes = Counter(c["verbe"] for c in commits)
    objets = Counter(c["objet"] for c in commits)
    verbe_famille = {}
    for v, x in verbes.most_common(12):
        dom = Counter(c["dominante"] for c in commits if c["verbe"] == v).most_common(3)
        verbe_famille[v] = {"commits": x, "sortes dominantes": [(d, k) for d, k in dom]}
    sortes_presentes = Counter(s for c in commits for s in set(c["sortes"]))
    atomes = Counter(a for c in commits for a in c["atomes"])
    tous = sum(1 for c in commits if couverts.get(c["numero"]))
    return {"commits": n, "dont dev": sum(1 for c in commits if c["jeu"] == "dev"),
            "commits dont toutes les valeurs sont en (a)–(e)": f"{tous} / {sum(1 for c in commits if c['numero'] in couverts)}",
            "familles (ensemble des sortes)": courbe(familles), "sortes dominantes": courbe(dominantes),
            "table des familles (30 premières)": table(familles, "famille"),
            "table des sortes dominantes": table(dominantes, "dominante", 40),
            "commits où chaque sorte apparaît": dict(sortes_presentes.most_common()),
            "changements de tête les plus fréquents": dict(atomes.most_common(60)),
            "familles du plan 3": {k or "aucune (hors des trois familles fabriquées)": {"commits": x, "%": round(100 * x / n, 1),
                                                                                      "valeurs toutes en (a)–(e)": plan3_ok.get(k, 0)}
                                   for k, x in plan3.most_common()},
            "verbes (premier mot du message)": {v: {"commits": x, "%": round(100 * x / n, 1)} for v, x in verbes.most_common(25)},
            "objets (mot suivant non vide)": {o: x for o, x in objets.most_common(30)},
            "verbe → sortes dominantes": verbe_famille,
            "exemples des 10 premières familles": exemples}


def main() -> None:
    parser = argparse.ArgumentParser(description="M2 : les familles d'opérations de 2 000 commits de CommitPackFT")
    parser.add_argument("--train", type=int, default=1335)
    arguments = parser.parse_args()
    dev = cc.paquets_commitpackft("dev")
    train = cc.paquets_commitpackft("train", arguments.train)
    paquets = {p["numero"]: p for p in dev + train}
    commits = []
    for jeu, liste in (("dev", dev), ("train", train)):
        for p in liste:
            r = classer_commit(p)
            if r is not None:
                commits.append({**r, "jeu": jeu})
    couverts = couverture_m1(MESURES / "couverture_code.valeurs.jsonl")
    resume = resumer(commits, couverts, paquets)
    with (MESURES / "familles_commits.commits.jsonl").open("w", encoding="utf-8") as f:
        for c in commits:
            f.write(json.dumps({**c, "valeurs toutes en (a)–(e)": couverts.get(c["numero"])}, ensure_ascii=False) + "\n")
    (MESURES / "familles_commits.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: resume[k] for k in ("commits", "familles (ensemble des sortes)", "sortes dominantes", "familles du plan 3")},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
