"""La demande dans l'état du pilote (PLAN-REFLEXION §17) : le message du commit entre comme la question de 2Wiki — des morceaux
pointables — et chaque nœud visible dit si son nom est dans le message.

À quoi ça sert : sur les tâches fabriquées, le but dit où agir (« ajouter strict à #383359 ») et quoi écrire (« nom = strict », une valeur
du but que le pilote pointe). Sur un vrai commit, le but est « appliquer à #2278 le commit « Declare queues when broker is instantiated » » :
le seul endroit nommé est le fichier, et le texte à écrire est à déduire. Ce module ajoute à l'état (`code_etat.Etat`) :

1. **les mots du message**, un élément chacun (genre « valeur du but », clé `message`) : « Declare », « queues », « when », « broker »,
   « is », « instantiated » ; chacun porte sa position dans le message et, s'il se résout dans la base depuis le fichier (`resolve_name`),
   le type du nœud trouvé (« broker » ne se résout pas, « Broker » se résoudrait en `classe`). Comme toute valeur du but, un mot est un
   candidat partout où une valeur s'écrit : `chercher queues in #2278`, `nom=producer`, `partie=Broker`, un morceau d'un texte libre
   (`code_texte.py`) ;
2. **un trait par nœud visible** (catégorie 11 de sa ligne) : son nom est un mot du message (1), en porte un comme morceau séparé par « _ »
   ou en tête / en fin (2), ou le contient (3) — la fonction `maybe_declare` porte « declare » : 2.

Exemple : `etat = EtatDemande(env, env.observer(), vocabulaire, jetons)` ; `etat.pieces` → les mots ; `etat.valeurs` contient
(« message », « queues », k) pour chacun ; `Constructeur(env, etat).valeurs("nom")` les propose.
"""

from __future__ import annotations

import re

from pilote.code_etat import CATEGORIES, ELEMENTS_MAX, G_VALEUR, SYMBOLES_PAR_ELEMENT, Element, Etat, caches_du_pilote

PIECES_MAX = 24                    # mots du message gardés (les premiers ; un message de commit fait rarement plus)
C_NOM_DANS_LE_MESSAGE = 11         # la catégorie de la ligne d'un nœud qui dit si son nom est dans le message
MOT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+")
MOTS_VIDES = {"a", "an", "the", "to", "of", "in", "on", "for", "and", "or", "is", "be", "it", "this", "that", "with", "from", "by", "at",
              "as", "if", "not", "no", "so", "do", "we", "le", "la", "les", "de", "des", "du", "un", "une", "et", "en", "au", "aux", "sur",
              "par", "pour", "dans", "est", "ne", "pas", "plus", "que", "qui", "ce", "ces", "se", "sa", "son", "ses"}


def pieces_du_message(message: str, au_plus: int = PIECES_MAX) -> list[str]:
    """Les mots du message qui ont la forme d'un identifiant ou d'un nombre, sans doublon, dans l'ordre ; les mots vides (« the », « de »)
    passent après les autres, et la liste est coupée à `au_plus`.

    Exemple : « Add fuel-download to installed scripts » → ["Add", "fuel", "download", "installed", "scripts", "to"].
    """
    mots = list(dict.fromkeys(MOT.findall(message or "")))
    pleins = [m for m in mots if m.lower() not in MOTS_VIDES]
    vides = [m for m in mots if m.lower() in MOTS_VIDES]
    return (pleins + vides)[:au_plus]


def nom_dans_le_message(nom: str | None, pieces: list[str], minuscules: set[str]) -> int:
    """Le trait d'un nœud (voir l'en-tête) : 0 non ; 1 son nom est un mot du message ; 2 un mot du message en est un morceau (« _ »,
    tête ou fin) ; 3 le nom contient un mot du message d'au moins 4 lettres, ou un mot le contient."""
    if not nom:
        return 0
    if nom in pieces:
        return 1
    bas = nom.lower()
    if bas in minuscules:
        return 1
    morceaux = set(bas.split("_"))
    for p in minuscules:
        if p in morceaux or (len(p) >= 3 and (bas.startswith(p + "_") or bas.endswith("_" + p) or bas.startswith(p) or bas.endswith(p))):
            return 2
    for p in minuscules:
        if len(p) >= 4 and (p in bas or (len(bas) >= 4 and bas in p)):
            return 3
    return 0


class EtatDemande(Etat):
    """L'état du pilote avec la demande (voir l'en-tête). `pieces` : les mots du message ; `resolues` : mot → nœud trouvé depuis le fichier."""

    def __init__(self, env, obs: dict, vocabulaire, jetons, traits: frozenset = frozenset()):
        racine = env.pile[0]
        self.message = racine.args.get("message") or ""
        self.pieces = pieces_du_message(self.message)
        self._minuscules = {p.lower() for p in self.pieces}
        self.fichier_racine = racine.cible if racine.sorte == "appliquer_commit" else None
        self.resolues = self._resoudre(env)
        super().__init__(env, obs, vocabulaire, jetons, traits)

    def _resoudre(self, env) -> dict[str, int]:
        """mot → nœud de la base que `resolve_name` trouve depuis le fichier de la tâche (gardé pour toute la tâche)."""
        if self.fichier_racine is None:
            return {}
        caches = caches_du_pilote(env)
        if "pièces résolues" not in caches:
            trouves = {}
            for p in self.pieces:
                try:
                    n = env.m.resolve_name(p, self.fichier_racine)
                except Exception:  # noqa: BLE001 — un mot que takalaya refuse
                    n = None
                if n is not None and env.type_de(n) is not None:
                    trouves[p] = n
            caches["pièces résolues"] = trouves
        return caches["pièces résolues"]

    def ligne_de_noeud(self, n: int, *args, **kwargs) -> list[int]:
        ligne = super().ligne_de_noeud(n, *args, **kwargs)
        if self.pieces:
            nom = self.lu(n)[6]
            ligne[1 + SYMBOLES_PAR_ELEMENT + C_NOM_DANS_LE_MESSAGE] = nom_dans_le_message(nom, self.pieces, self._minuscules)
        return ligne

    def _construire(self) -> None:
        super()._construire()
        self._ajouter_pieces()

    def _ajouter_pieces(self) -> None:
        """Les mots du message, un élément chacun (voir l'en-tête)."""
        if not self.pieces:
            return
        sorte = self.env.pile[0].sorte
        for k, piece in enumerate(self.pieces):
            if len(self.elements) >= ELEMENTS_MAX:
                break
            n = self.resolues.get(piece)
            type_ = self.env.type_de(n) if n is not None else None
            symboles = ["clé:message", f"but:{sorte}", f"type:{type_}" if type_ else None, "mot:résolu" if n is not None else None]
            categories = [1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, min(k + 1, 63)]
            self.valeurs.append(("message", piece, len(self.elements)))
            self.elements.append(Element(self.ligne(G_VALEUR, symboles, categories, 0, piece, None), texte=piece, cle="message"))
        assert len(self.elements) <= ELEMENTS_MAX and CATEGORIES > C_NOM_DANS_LE_MESSAGE
