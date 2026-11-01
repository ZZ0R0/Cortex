"""La forme de la sortie du témoin : des éditions « texte d'avant → texte d'après », par morceau du fichier (rapport du témoin §0.5).

À quoi ça sert : un fichier de Cortex fait en moyenne 33 Ko (≈ 10 000 jetons), bien plus que la fenêtre d'un petit modèle. Le fichier
d'avant est donc coupé en **morceaux** de lignes entières (au plus `MORCEAU_MAX` jetons chacun) ; le modèle lit un morceau (avec le
chemin et le message) et écrit les éditions qui commencent dans ce morceau, ou rien. Une **édition** est un couple (ancien, nouveau) de
lignes entières : l'ancien est recherché dans le fichier d'avant, au début d'une ligne, à partir du début du morceau (puis à partir de la
fin de l'édition précédente du même morceau), et remplacé par le nouveau. Le modèle n'a donc jamais à recopier les lignes qu'il ne change
pas.

Exemple (CommitPackFT, `setup.py`, « Add fuel-download to installed scripts ») : le fichier tient en un morceau ; la sortie est une
édition, ancien = `    scripts=['bin/fuel-convert'],\n`, nouveau = `    scripts=['bin/fuel-convert', 'bin/fuel-download'],\n`.

Une insertion pure (aucune ligne d'avant ne change) prend la ligne d'au-dessus comme ancrage ; un ancien qui apparaît plus tôt dans le
morceau est allongé d'une ligne (vers le bas, sinon vers le haut) jusqu'à être trouvé à sa place ; deux éditions qui se touchent sont
fusionnées. Les éditions de référence sont vérifiées : appliquées au texte d'avant, elles redonnent le texte d'après, octet pour octet.
"""

from __future__ import annotations

import ast
import difflib
import warnings
from dataclasses import dataclass, field

MORCEAU_MAX = 512       # jetons de code lus par morceau
FENETRE = 2048          # jetons lus + écrits par morceau : l'entrée (≤ 4 + 24 + 64 + 512) et les éditions (balises comprises)
MESSAGE_MAX = 64        # jetons du message
CHEMIN_MAX = 24         # jetons du chemin
ALLONGEMENT_MAX = 40    # lignes ajoutées au plus à un ancien pour le rendre trouvable à sa place


def lignes(texte: str) -> list[str]:
    """Les lignes avec leur fin (`"a\\nb"` → `["a\\n", "b"]`)."""
    return texte.splitlines(keepends=True)


def debuts_de_ligne(ls: list[str]) -> list[int]:
    """L'offset du début de chaque ligne, plus la longueur totale à la fin (`["a\\n", "b"]` → `[0, 2, 3]`)."""
    debuts = [0]
    for l in ls:
        debuts.append(debuts[-1] + len(l))
    return debuts


def chercher(texte: str, ancien: str, curseur: int) -> int:
    """La première position ≥ `curseur` où `ancien` commence au début d'une ligne et finit sur une fin de ligne (ou la fin du texte) ;
    −1 sinon. Exemple : `chercher("x\\nax\\nx\\n", "x\\n", 1)` → 5 (le « x » de « ax » ne commence pas une ligne)."""
    if not ancien:
        return -1
    i = texte.find(ancien, curseur)
    while i != -1:
        fin = i + len(ancien)
        if (i == 0 or texte[i - 1] == "\n") and (ancien.endswith("\n") or fin == len(texte)):
            return i
        i = texte.find(ancien, i + 1)
    return -1


# ═══════════════════════════════ les morceaux ═══════════════════════════════

def decouper(jetons_par_ligne: list[int], budget: int = MORCEAU_MAX) -> list[tuple[int, int]]:
    """Les morceaux d'un fichier, en plages de lignes [début, fin), chacun d'au plus `budget` jetons (une ligne seule plus longue fait
    un morceau à elle seule, coupée à la lecture). Exemple : jetons par ligne [300, 300, 100] et budget 512 → [(0, 1), (1, 3)].
    Un fichier vide fait un morceau vide (0, 0)."""
    morceaux, debut, total = [], 0, 0
    for i, n in enumerate(jetons_par_ligne):
        if total + n > budget and i > debut:
            morceaux.append((debut, i))
            debut, total = i, 0
        total += n
    morceaux.append((debut, len(jetons_par_ligne)))
    return morceaux


def morceau_de_ligne(morceaux: list[tuple[int, int]], i: int) -> int:
    """L'indice du morceau qui contient la ligne i (la dernière ligne + 1 → le dernier morceau)."""
    for k, (a, b) in enumerate(morceaux):
        if a <= i < b:
            return k
    return len(morceaux) - 1


# ═══════════════════════════════ les éditions de référence ═══════════════════════════════

@dataclass
class Reference:
    """Les éditions de référence d'un fichier : `par_morceau[k]` = liste de (ancien, nouveau) du morceau k ; `exacte` vrai si leur
    application redonne le texte d'après ; `irrepresentables` = blocs de différence qu'aucun allongement n'a rendus trouvables."""
    morceaux: list[tuple[int, int]]
    par_morceau: list[list[tuple[str, str]]] = field(default_factory=list)
    exacte: bool = False
    irrepresentables: int = 0


def editions_de_reference(avant: str, apres: str, morceaux: list[tuple[int, int]]) -> Reference:
    """Les éditions qui mènent d'`avant` à `apres`, rangées par morceau (voir le docstring du module).

    Ce qu'elle fait : les blocs de différence ligne à ligne (`difflib`, sans heuristique de rebut) ; pour chaque bloc, dans l'ordre, tant
    que l'ancien est vide ou n'est pas trouvé à sa place par `chercher` depuis le curseur (fin du bloc précédent du même morceau, sinon
    début du morceau), il est allongé : fusion avec le bloc suivant s'il le touche, sinon une ligne égale vers le bas, sinon vers le haut
    (sans passer le curseur) ; au-delà de `ALLONGEMENT_MAX` lignes le bloc est irreprésentable. Puis vérification par `appliquer`.
    """
    a, b = lignes(avant), lignes(apres)
    debuts = debuts_de_ligne(a)
    blocs = [[i1, i2, j1, j2] for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal"]
    ref = Reference(morceaux, [[] for _ in morceaux])
    gardes: list[list[int]] = []
    k = 0
    while k < len(blocs):
        h = blocs[k]
        pas = 0
        while True:
            m = morceau_de_ligne(morceaux, h[0])
            precedent = gardes[-1] if gardes else None
            meme_morceau = precedent is not None and morceau_de_ligne(morceaux, precedent[0]) == m
            borne_haute = max(morceaux[m][0], precedent[1] if precedent else 0)
            curseur = debuts[precedent[1]] if meme_morceau else debuts[morceaux[m][0]]
            ancien = "".join(a[h[0]:h[1]])
            if h[1] > h[0] and chercher(avant, ancien, curseur) == debuts[h[0]]:
                break
            pas += 1
            if pas > ALLONGEMENT_MAX:
                h = None
                break
            if k + 1 < len(blocs) and h[1] == blocs[k + 1][0]:
                suivant = blocs.pop(k + 1)
                h[1], h[3] = suivant[1], suivant[3]
            elif h[1] < len(a) and h[0] < h[1]:
                h[1] += 1
                h[3] += 1
            elif h[0] > borne_haute:
                h[0] -= 1
                h[2] -= 1
            elif h[1] < len(a):
                h[1] += 1
                h[3] += 1
            elif precedent is not None and precedent[1] == h[0]:
                # collé au bloc gardé précédent (une insertion en fin de fichier juste après lui) : les deux n'en font plus qu'un
                gardes.pop()
                ref.par_morceau[morceau_de_ligne(morceaux, precedent[0])].pop()
                h = [precedent[0], h[1], precedent[2], h[3]]
            else:
                h = None
                break
        if h is None:
            ref.irrepresentables += 1
        else:
            gardes.append(h)
            ref.par_morceau[morceau_de_ligne(morceaux, h[0])].append(("".join(a[h[0]:h[1]]), "".join(b[h[2]:h[3]])))
        k += 1
    texte, _ = appliquer(avant, morceaux, ref.par_morceau)
    ref.exacte = texte == apres and ref.irrepresentables == 0
    return ref


# ═══════════════════════════════ l'application ═══════════════════════════════

@dataclass
class Application:
    """Le bilan d'une application : éditions appliquées, introuvables (l'ancien n'est pas dans le morceau), en chevauchement (une
    édition d'un morceau précédent couvre déjà ces lignes), et les plages de lignes d'avant changées."""
    appliquees: int = 0
    introuvables: int = 0
    chevauchees: int = 0
    lignes_changees: list[tuple[int, int]] = field(default_factory=list)


def appliquer(avant: str, morceaux: list[tuple[int, int]], par_morceau: list[list[tuple[str, str]]]) -> tuple[str, Application]:
    """Le texte d'avant après les éditions de chaque morceau.

    Exemple : avant = "a\\nb\\nc\\n", un morceau (0, 3), éditions [("b\\n", "B\\nB2\\n")] → "a\\nB\\nB2\\nc\\n".
    Ce qu'elle fait : pour chaque morceau, curseur au début du morceau ; chaque édition cherche son ancien depuis le curseur
    (`chercher`), le curseur passe après ; les éditions trouvées sont triées par position et une édition qui chevauche la précédente est
    écartée ; puis le texte est recomposé.
    """
    debuts = debuts_de_ligne(lignes(avant))
    trouvees, bilan = [], Application()
    for (l0, _), editions in zip(morceaux, par_morceau):
        curseur = debuts[l0] if l0 < len(debuts) else len(avant)
        for ancien, nouveau in editions:
            p = chercher(avant, ancien, curseur)
            if p < 0:
                bilan.introuvables += 1
                continue
            trouvees.append((p, p + len(ancien), nouveau))
            curseur = p + len(ancien)
    trouvees.sort(key=lambda t: (t[0], t[1]))
    morceaux_texte, fin = [], 0
    import bisect
    for p, q, nouveau in trouvees:
        if p < fin:
            bilan.chevauchees += 1
            continue
        morceaux_texte.append(avant[fin:p])
        morceaux_texte.append(nouveau)
        fin = q
        bilan.appliquees += 1
        if avant[p:q] != nouveau:
            bilan.lignes_changees.append((bisect.bisect_right(debuts, p) - 1, bisect.bisect_left(debuts, q)))
    morceaux_texte.append(avant[fin:])
    return "".join(morceaux_texte), bilan


# ═══════════════════════════════ les juges du texte ═══════════════════════════════

def arbre(texte: str) -> str | None:
    """`ast.dump` du texte (Python 3.13), ou None s'il ne s'analyse pas. Les commentaires, lignes et colonnes ne comptent pas."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")      # les « invalid escape sequence » des vieux fichiers
            return ast.dump(ast.parse(texte))
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None


def unites(texte: str) -> list[str]:
    """Pour chaque ligne du texte, le nom qualifié de la fonction ou classe la plus intérieure qui la contient, ou « module ».

    Exemple : `"x = 1\\nclass A:\\n    def f(self):\\n        pass\\n"` → `["module", "A", "A.f", "A.f"]`. Un texte qui ne s'analyse
    pas → « module » partout (rien à comparer)."""
    n = len(lignes(texte))
    sortie = ["module"] * n
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            racine = ast.parse(texte)
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return sortie

    def visiter(noeud, prefixe):
        for enfant in ast.iter_child_nodes(noeud):
            if isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                nom = f"{prefixe}.{enfant.name}" if prefixe else enfant.name
                debut = min([enfant.lineno] + [d.lineno for d in enfant.decorator_list])
                for i in range(debut - 1, min(enfant.end_lineno or debut, n)):
                    sortie[i] = nom
                visiter(enfant, nom)
            else:
                visiter(enfant, prefixe)
    visiter(racine, "")
    return sortie


def unites_changees(avant: str, plages: list[tuple[int, int]]) -> set[str]:
    """Les unités (voir `unites`) des lignes d'avant couvertes par les plages [début, fin) ; une plage vide (insertion) prend l'unité de
    la ligne où elle s'insère."""
    u = unites(avant)
    sortie = set()
    for a, b in plages:
        if not u:
            sortie.add("module")
            continue
        for i in range(a, max(b, a + 1)):
            sortie.add(u[min(i, len(u) - 1)])
    return sortie


def plages_de_reference(avant: str, apres: str) -> list[tuple[int, int]]:
    """Les plages de lignes d'avant que la vraie modification change (blocs de `difflib`)."""
    return [(i1, i2) for tag, i1, i2, _, _ in difflib.SequenceMatcher(None, lignes(avant), lignes(apres), autojunk=False).get_opcodes()
            if tag != "equal"]
