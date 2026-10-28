"""Ce que le modèle de monde B lit et écrit, en texte (PLAN-AGENT §11.4) : la vue d'un nœud, et les opérations `<op> … </op>` qu'un
exécuteur applique dans une version de takalaya.

À quoi ça sert : le modèle de Cortex est un modèle de texte ; il lit la vue d'un nœud (son id, son type, son nom, ses parties jusqu'à une
profondeur, ses voisins utiles : ses appelants, ce qu'il lit hors de lui) et il écrit des opérations, une par balise. Chaque opération
est exécutée par `Executeur.executer` dans la version de la tâche, et son résultat revient en texte (`ok $3 = #50123`, ou
`erreur : …`), comme les requêtes du modèle d'interaction (`intellect/requetes.py`).

**La vue**, sur l'exemple d'`est_date` (poc/ingestion/dates.py) :

    #42374 fonction est_date « def est_date(base: str) -> bool: » [dates.py:162-165]
      nom: #42376 nom « est_date »
      paramètre#1: #42378 paramètre « base: str »
        nom: #42377 nom « base »
        annotation: #42379 nom « str »
      retour: #42380 nom « bool »
      corps#1: #42382 instruction_expression « (la docstring) »
      corps#2: #42390 renvoi « return FORME_DATE.fullmatch(base) is not None »
      appelé par : #50311 dans vers_takalaya.py::ecrire_operation (l. 412) ; …
      lit : FORME_DATE #324503 (dates.py) ; base #42378 (paramètre)

**Les opérations** (les mêmes que `differences.py`, un verbe et des arguments séparés par des blancs ; un nœud existant `#id`, un nœud
neuf `$k` ; une partie `rôle:nœud` ; un attribut `clé=valeur`, la valeur nue si c'est un mot, en JSON sinon — `nom=strict`,
`texte="\\"a b\\""`, `niveau=1`) :

    <op> créer $1 nom dans=#42374 nom=strict contexte=paramètre </op>
    <op> créer $3 paramètre dans=#42374 nom:$1 annotation:$2 défaut:$4 nom=strict sorte=positionnel </op>
    <op> lier #42374 paramètre#2 $3 </op>
    <op> délier #42374 corps#2 #42390 </op>
    <op> remplacer #4140 $2 </op>
    <op> renommer $5 #4131 nombre </op>
    <op> créer_calque $6 fonction dans=#41611 nom=g </op>
    <op> attribut #41611 asynchrone avant=false après=true </op>
    <op> texte #4123 "…" </op>

Le texte d'un `créer` (la mise en forme exacte, pour la preuve octet pour octet) s'écrit `texte="…"` ; le modèle n'en écrit pas.
"""

from __future__ import annotations

import json
import re

ROLE_PARTIE = re.compile(r"^([^\s:=]+):(\$\d+|#\d+)$")


# ═══════════════════════════════ les valeurs ═══════════════════════════════

def valeur_en_texte(valeur) -> str:
    """Une valeur d'attribut en texte : un mot nu s'il se relit comme la même chaîne, du JSON sinon.

    Exemple : « strict » → `strict` ; « a b » → `"a b"` ; 1 → `1` ; « 1 » → `"1"` ; vrai → `true` ; [« < », « <= »] → `["<", "<="]`.
    """
    if isinstance(valeur, str) and valeur and not re.search(r'[\s"=\\<>]', valeur) and valeur[0] not in "[{$#":
        try:
            json.loads(valeur)
        except ValueError:
            return valeur
    return json.dumps(valeur, ensure_ascii=False)


def texte_en_valeur(texte: str):
    """L'inverse de `valeur_en_texte`."""
    try:
        return json.loads(texte)
    except ValueError:
        return texte


def reference(x) -> str:
    """Un nœud existant `#id`, un nœud neuf `$k`."""
    return x if isinstance(x, str) else f"#{x}"


def lire_reference(texte: str):
    if texte.startswith("#") and texte[1:].isdigit():
        return int(texte[1:])
    if texte.startswith("$") and texte[1:].isdigit():
        return texte
    raise ValueError(f"nœud illisible : {texte}")


# ═══════════════════════════════ les opérations ═══════════════════════════════

def ecrire_op(o: dict) -> str:
    """Une opération (dict de `differences.py`) en texte `<op> … </op>`.

    Exemple : `{"op": "lier", "de": 42374, "rôle": "paramètre#2", "vers": "$3"}` → `<op> lier #42374 paramètre#2 $3 </op>`.
    """
    sorte = o["op"]
    morceaux = [sorte]
    if sorte == "créer":
        morceaux += [o["id"], o["type"], f"dans={reference(o['calque'])}"]
        morceaux += [f"{r}:{reference(x)}" for r, x in o["parties"]]
        morceaux += [f"{k}={valeur_en_texte(v)}" for k, v in o.get("attributs", {}).items()]
        if o.get("texte") is not None:
            morceaux.append(f"texte⁼{json.dumps(o['texte'], ensure_ascii=False)}")
    elif sorte == "créer_calque":
        morceaux += [o["id"], o["type"], f"dans={reference(o['parent'])}", f"nom={valeur_en_texte(o['nom'])}"]
        morceaux += [f"{k}={valeur_en_texte(v)}" for k, v in o.get("attributs", {}).items()]
        if o.get("texte") is not None:
            morceaux.append(f"texte⁼{json.dumps(o['texte'], ensure_ascii=False)}")
    elif sorte == "renommer":
        morceaux += [o["id"], reference(o["nœud"]), valeur_en_texte(o["nom"])]
        if o.get("texte") is not None:
            morceaux.append(f"texte⁼{json.dumps(o['texte'], ensure_ascii=False)}")
    elif sorte == "remplacer":
        morceaux += [reference(o["ancien"]), reference(o["nouveau"])]
    elif sorte == "déplacer":
        morceaux += [reference(o["calque"]), f"dans={reference(o['parent'])}"]
    elif sorte == "renommer_calque":
        morceaux += [reference(o["calque"]), f"nom={valeur_en_texte(o['nom'])}"]
    elif sorte in ("lier", "délier"):
        morceaux += [reference(o["de"]), o["rôle"], reference(o["vers"])]
    elif sorte == "attribut":
        morceaux += [reference(o["de"]), o["clé"], f"avant={valeur_en_texte(o.get('avant'))}", f"après={valeur_en_texte(o.get('après'))}"]
    elif sorte == "texte":
        morceaux += [reference(o["nœud"]), json.dumps(o["texte"], ensure_ascii=False)]
    else:
        raise ValueError(f"opération inconnue : {sorte}")
    return "<op> " + " ".join(morceaux) + " </op>"


# Les morceaux d'un jeton, lus par des expressions plutôt que caractère par caractère (`\s` est `str.isspace`) : le début d'un mot
# jusqu'au premier blanc, guillemet ou crochet ; le reste d'un mot jusqu'au premier blanc ; les blancs
_DEBUT_DE_MOT = re.compile(r'[^\s"\[]*')
_RESTE_DE_MOT = re.compile(r"\S*")
_BLANCS = re.compile(r"\s*")
_DECODEUR = json.JSONDecoder()


def jetons(texte: str) -> list[str]:
    """Les jetons d'une opération : des mots séparés par des blancs ; une chaîne JSON (après `=`, `⁼` ou seule) est un seul jeton,
    blancs compris.

    Exemple : `créer $1 nom dans=#4 texte⁼"a b"` → `["créer", "$1", "nom", "dans=#4", 'texte⁼"a b"']`.
    Ce qu'elle fait : saute les blancs ; lit le mot jusqu'au premier blanc, guillemet ou crochet ; si un guillemet ou un crochet suit
    un `=`, un `⁼` ou ouvre le jeton, la valeur JSON entière (`raw_decode`) ; sinon le mot jusqu'au premier blanc.
    """
    sortie, i, n = [], 0, len(texte)
    while True:
        i = _BLANCS.match(texte, i).end()
        if i >= n:
            return sortie
        debut = i
        i = _DEBUT_DE_MOT.match(texte, i).end()
        if i < n and texte[i] in '"[' and (i == debut or texte[i - 1] in "=⁼"):
            _, i = _DECODEUR.raw_decode(texte, i)
        else:
            i = _RESTE_DE_MOT.match(texte, i).end()
        sortie.append(texte[debut:i])


def lire_op(texte: str) -> dict:
    """Le texte d'une opération (`<op> … </op>`, balises facultatives) en dict ; une forme illisible lève `ValueError`.

    Exemple : `<op> remplacer #4140 $2 </op>` → `{"op": "remplacer", "ancien": 4140, "nouveau": "$2"}`.
    """
    corps = texte.strip()
    if corps.startswith("<op>"):
        corps = corps[4:]
    if corps.endswith("</op>"):
        corps = corps[:-5]
    j = jetons(corps)
    if not j:
        raise ValueError("opération vide")
    sorte, reste = j[0], j[1:]

    def options(liste):
        parties, attributs, texte_ = [], {}, None
        for x in liste:
            if x.startswith("texte⁼"):
                texte_ = json.loads(x[len("texte⁼"):])
            elif ROLE_PARTIE.match(x):
                r, n = ROLE_PARTIE.match(x).groups()
                parties.append([r, lire_reference(n)])
            elif "=" in x:
                k, v = x.split("=", 1)
                attributs[k] = texte_en_valeur(v)
            else:
                raise ValueError(f"argument illisible : {x}")
        return parties, attributs, texte_

    if sorte == "créer":
        identifiant, type_ = reste[0], reste[1]
        parties, attributs, texte_ = options(reste[2:])
        calque = lire_reference(str(attributs.pop("dans")))
        o = {"op": "créer", "id": identifiant, "type": type_, "calque": calque, "parties": parties, "attributs": attributs}
        if texte_ is not None:
            o["texte"] = texte_
        return o
    if sorte == "créer_calque":
        identifiant, type_ = reste[0], reste[1]
        _, attributs, texte_ = options(reste[2:])
        parent = lire_reference(str(attributs.pop("dans")))
        nom = attributs.pop("nom")
        o = {"op": "créer_calque", "id": identifiant, "type": type_, "parent": parent, "nom": nom, "attributs": attributs}
        if texte_ is not None:
            o["texte"] = texte_
        return o
    if sorte == "renommer":
        o = {"op": "renommer", "id": reste[0], "nœud": lire_reference(reste[1]), "nom": texte_en_valeur(reste[2])}
        if len(reste) > 3 and reste[3].startswith("texte⁼"):
            o["texte"] = json.loads(reste[3][len("texte⁼"):])
        return o
    if sorte == "remplacer":
        return {"op": "remplacer", "ancien": lire_reference(reste[0]), "nouveau": lire_reference(reste[1])}
    if sorte == "renommer_calque":
        _, attributs, _ = options(reste[1:])
        return {"op": "renommer_calque", "calque": lire_reference(reste[0]), "nom": attributs["nom"]}
    if sorte == "déplacer":
        _, attributs, _ = options(reste[1:])
        return {"op": "déplacer", "calque": lire_reference(reste[0]), "parent": lire_reference(str(attributs["dans"]))}
    if sorte in ("lier", "délier"):
        return {"op": sorte, "de": lire_reference(reste[0]), "rôle": reste[1], "vers": lire_reference(reste[2])}
    if sorte == "attribut":
        _, attributs, _ = options(reste[2:])
        return {"op": "attribut", "de": lire_reference(reste[0]), "clé": reste[1], "avant": attributs.get("avant"),
                "après": attributs.get("après")}
    if sorte == "texte":
        return {"op": "texte", "nœud": lire_reference(reste[0]), "texte": json.loads(reste[1])}
    raise ValueError(f"opération inconnue : {sorte}")


# ═══════════════════════════════ l'exécuteur en texte ═══════════════════════════════

class ExecuteurTexte:
    """Exécute des opérations écrites en texte dans une version ; chaque résultat est un texte (jamais une exception).

    Exemple : `e.executer("<op> créer $1 nom dans=#42374 nom=strict contexte=paramètre </op>")` → `ok $1 = #501240` ;
    `e.executer("<op> lier #42374 paramètre#2 $9 </op>")` → `erreur : $9 inconnu`.
    """

    def __init__(self, t, version: int):
        from code_python.differences import Executeur
        self.executeur = Executeur(t, version)

    def executer(self, texte: str) -> str:
        try:
            o = lire_op(texte)
        except (ValueError, IndexError, KeyError) as erreur:
            return f"erreur : opération illisible ({erreur})"
        for cle in ("calque", "parent", "de", "vers", "nouveau", "ancien", "nœud"):
            x = o.get(cle)
            if isinstance(x, str) and x not in self.executeur.neufs:
                return f"erreur : {x} inconnu"
        for _, x in o.get("parties", []):
            if isinstance(x, str) and x not in self.executeur.neufs:
                return f"erreur : {x} inconnu"
        try:
            cree = self.executeur.appliquer_une(o)
        except KeyError as erreur:
            return f"erreur : nom inconnu {erreur}"
        except Exception as erreur:  # noqa: BLE001 — un refus du schéma (TakalayaException) est un résultat
            return f"erreur : {str(erreur)[:200]}"
        if cree is not None and "id" in o:
            return f"ok {o['id']} = #{cree}"
        return "ok"


# ═══════════════════════════════ la vue d'un nœud ═══════════════════════════════

def court(t, noeud: int, version: int | None, longueur: int = 60) -> str:
    """Le texte d'un nœud tel que la version le voit, sa première ligne, coupé à `longueur` caractères."""
    try:
        texte = t.m.render_node(noeud, version)
    except Exception:  # noqa: BLE001 — un nœud sans texte (une notion)
        texte = t.m.name(noeud) or ""
    ligne = texte.strip().splitlines()[0] if texte.strip() else ""
    return ligne if len(ligne) <= longueur else ligne[:longueur - 1] + "…"


def parties_de(t, noeud: int) -> list[tuple[str, int]]:
    """Les parties de structure d'un nœud (sans les attributs, l'ancrage, l'octet, les renvois), dans l'ordre du texte."""
    m = t.m
    noms = {v: k for k, v in t.roles.items()}
    renvois = {"référence", "appelle", "attribut_de", "importe", "hérite"}
    brutes = m.parts(noeud) if m.is_compound(noeud) else [(r, c) for r, c, n in m.links_typed(noeud) if n > 0]
    sortie = []
    for role, cible in brutes:
        nom = noms.get(role)
        if nom is None or nom.startswith("attribut:") or nom in renvois or t.type_de(cible) is None:
            continue
        sortie.append((nom, cible))
    def place(paire):                       # l'ordre du texte ; un nœud neuf (sans étendue) après, par rôle et rang
        e = m.span(paire[1])
        base, _, rang = paire[0].partition("#")
        return (0, e[1], 0, 0) if e is not None else (1, 0, base, int(rang or 0))
    return sorted(sortie, key=place)


def vue(t, noeud: int, version: int | None = None, profondeur: int = 2, voisins: bool = True) -> str:
    """La vue d'un nœud (voir l'en-tête du module) : une ligne par nœud jusqu'à `profondeur`, puis ses appelants et ce qu'il lit."""
    m = t.m
    lignes: list[str] = []

    def ligne(n: int, prefixe: str, retrait: int) -> None:
        type_ = t.type_de(n) or "?"
        nom = m.name(n) if not m.is_compound(n) else None
        tete = f"#{n} {type_}" + (f" {nom}" if nom and type_ in ("fonction", "classe", "fichier", "lambda", "compréhension") else "")
        texte = court(t, n, version)
        e = m.span(n)
        lieu = ""
        if e is not None and retrait == 0:
            fichier = m.name(e[0])
            debut = m.span_line(n)
            fin = debut + m.source(e[0]).encode()[e[1]:e[2]].count(b"\n") if m.source(e[0]) else debut
            lieu = f" [{fichier}:{debut}-{fin}]"
        lignes.append("  " * retrait + prefixe + f"{tete} « {texte} »{lieu}")

    def descendre(n: int, retrait: int) -> None:
        if retrait >= profondeur:
            return
        for role, enfant in parties_de(t, n):
            ligne(enfant, f"{role}: ", retrait + 1)
            descendre(enfant, retrait + 1)

    ligne(noeud, "", 0)
    descendre(noeud, 0)
    if voisins and t.type_de(noeud) in ("fonction", "classe"):
        appelants = m.sources_in_family(noeud, t.stats, t.role("appelle"))[:5]
        if appelants:
            lignes.append("  appelé par : " + " ; ".join(f"#{a} l. {m.span_line(a)} dans {m.name(m.calque_parent(a))}" for a in appelants))
        lus: dict[int, str] = {}
        a_voir = [noeud]
        while a_voir and len(lus) < 8:
            n = a_voir.pop()
            if t.type_de(n) == "nom":
                for symbole, compte in m.links_in_family(n, t.stats, t.role("référence")):
                    if compte > 0 and symbole != noeud and m.calque_parent(symbole) != noeud and symbole not in lus:
                        lus[symbole] = t.attribut(n, "nom") or "?"
            a_voir.extend(enfant for _, enfant in reversed(parties_de(t, n)))
        if lus:
            lignes.append("  lit : " + " ; ".join(f"{nom} #{s} ({t.type_de(s)})" for s, nom in lus.items()))
    return "\n".join(lignes)
