"""La boucle d'inférence du pilote : à chaque pas, takalaya présente l'état et ce qui est permis, le réseau choisit, takalaya exécute ;
puis le réseau écrit la phrase (PLAN-REFLEXION §9).

À quoi ça sert : répondre aux questions avec le même juge que le modèle d'interaction actuel. `Pilote.repondre(questions, executeur)` a
la même interface que `intellect.interaction_modele.Interacteur.repondre` (et rend des `Conversation` qui ont les mêmes champs : `say`,
`requetes`, `resultats`, `mal_formees`, `texte`), donc `mesures/interaction_mesurer.py` (`mesurer_modele`, `editabilite`) s'applique tel
quel.

Ce qu'elle fait, pour un lot de questions :
1. chaque question devient un `etat.Etat` (ses jetons) ;
2. tant qu'un état n'est pas fermé : le réseau lit tous les états du lot en un passage ; pour chacun, takalaya calcule ce qui est permis
   (`Etat.permis`) ; le réseau choisit la sorte (sous le masque), puis ses arguments (sous leurs masques) — glouton ; l'action est jouée sur
   la base (`Etat.jouer`) ;
3. quand la sorte est `answer` ou `refuse`, la phrase : à chaque position, un jeton du vocabulaire ou un nœud présent, jusqu'à `</say>`.
   Le texte rendu met le nom du nœud (`Valeur.texte`, la graphie que `<r>` écrirait) à la place de chaque pointeur.

Une action mal formée ne peut pas être produite : chaque choix est un argmax sur une liste que takalaya a construite.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from pilote.etat import A_DEUX_NOEUDS, ETENDUE_MAX, S_ANSWER, S_FOLLOW, S_REFUSE, S_RESOLVE, SORTES, Action, Disponibles, Etat
from pilote.jetons import FIN, PAD
from pilote.modele import NOM_MAX, SAY_MAX, TRAITS, Encodeur


@dataclass
class Conversation:
    """Une réponse du pilote (les champs du modèle actuel, plus ce qui se compte : décisions, sorties de la phrase, éléments lus)."""
    texte: str
    session: object
    requetes: list = field(default_factory=list)
    resultats: list = field(default_factory=list)
    mal_formees: int = 0
    say: str | None = None
    fini: bool = True
    decisions: int = 0
    sorties_phrase: int = 0
    elements: int = 0
    fin: str = ""
    actions: list = field(default_factory=list)


def rendre_phrase(etat: Etat, morceaux: list, tok) -> str:
    """Le texte d'une phrase en morceaux ((0, jeton) ou (1, slot ou [slots])) : les jetons décodés par suites, le nom du nœud à la place de
    chaque pointeur. Exemple : [(0, « The »), (0, « Ġdirector »), (0, « Ġof »), (0, « Ġ »), (1, 0), (0, « Ġis »), (0, « Ġ »), (1, 1),
    (0, « . »)] → « The director of Blind Shaft is Li Yang. »"""
    sortie, suite = [], []
    for genre, valeur in morceaux:
        if genre == 0:
            if valeur == FIN:
                break
            suite.append(valeur)
        else:
            if suite:
                sortie.append(tok.decode(suite))
                suite = []
            slot = valeur[0] if isinstance(valeur, list) else valeur
            sortie.append(COPIE + etat.noeuds[slot].texte)
    if suite:
        sortie.append(tok.decode(suite))
    return possessifs(sortie)


COPIE = "\x00"          # marque, le temps du rendu, un morceau recopié d'un nœud
POSSESSIF = re.compile(r"^(?:'s|’s|'|’)(?=$|[\s,.;:!?)])")


def possessifs(morceaux: list[str]) -> str:
    """La règle de rendu du possessif d'un nom recopié (PLAN-REFLEXION §11.9) : le réseau recopie un nœud par un pointeur et ne voit pas
    sa dernière lettre (son nom lui arrive en moyenne de jetons) ; la marque du possessif qui suit est donc réécrite d'après le nom, comme
    le fait le gabarit de la référence (`interface_questions.possessif`) : « Antiochus X Eusebes » + « 's » → « Antiochus X Eusebes' » ;
    « Xawery Żuławski » + « ' » → « Xawery Żuławski's ». Seule la marque collée au nom recopié change ; le reste du texte est intact.

    Exemple : ["\\x00Antiochus X Eusebes", "'s maternal grandfather"] → « Antiochus X Eusebes' maternal grandfather »."""
    sortie = []
    for k, m in enumerate(morceaux):
        if m.startswith(COPIE):
            sortie.append(m[1:])
            continue
        if k > 0 and morceaux[k - 1].startswith(COPIE):
            trouve = POSSESSIF.match(m)
            if trouve:
                nom = morceaux[k - 1][1:]
                m = ("'" if nom.endswith("s") else "'s") + m[trouve.end():]
        sortie.append(m)
    return "".join(sortie)


class Pilote:
    """Le réseau chargé et la boucle. Exemple : `Pilote.charger("data/modeles/pilote-5m.pt").repondre(["Who directed Blind Shaft?"], ex)`."""

    def __init__(self, reseau, tok, relations: tuple[str, ...], appareil: str = "cuda") -> None:
        from pilote.entrainer import descriptifs
        import torch
        self.reseau = reseau.eval()
        self.tok = tok
        self.relations = tuple(relations)
        self.appareil = appareil
        self.enc = Encodeur(descriptifs(tok, self.relations))
        d = self.enc.descriptifs
        self.desc = torch.zeros(len(d), NOM_MAX, dtype=torch.long)
        for k, x in enumerate(d):
            self.desc[k, :len(x)] = torch.tensor(x)
        self.desc = self.desc.to(appareil)
        self.V = tok.get_vocab_size()

    @classmethod
    def charger(cls, chemin: Path, appareil: str | None = None) -> "Pilote":
        import torch
        from pilote.jetons import charger
        from pilote.modele import construire_reseau
        appareil = appareil or ("cuda" if torch.cuda.is_available() else "cpu")
        sauve = torch.load(str(chemin), map_location="cpu", weights_only=False)
        reseau = construire_reseau(**sauve["config"])
        manquants, inattendus = reseau.load_state_dict(sauve["etat"], strict=False)
        if inattendus or any(not m.startswith(f"traits.{len(reseau.traits) - 1}.") for m in manquants):
            raise RuntimeError(f"{chemin} : paramètres manquants {manquants}, inattendus {inattendus}")
        if manquants:                        # un modèle d'avant le trait « genre » (monde A) : sa table à zéro, ses sorties inchangées
            torch.nn.init.zeros_(reseau.traits[len(reseau.traits) - 1].weight)
        return cls(reseau.to(appareil), charger(Path(sauve["tokeniseur"])), tuple(sauve["relations"]), appareil)

    # ── les tenseurs d'entrée ──
    def _entree(self, seqs):
        import torch
        B, S, R = len(seqs), max(len(s.genre) for s in seqs), len(self.relations)
        z = lambda *forme, v=0, t=torch.long: torch.full(forme, v, dtype=t)  # noqa: E731
        lot = {"genre": z(B, S), "jeton": z(B, S), "pos": z(B, S), "ne": z(B, S), "say": z(B, S, t=torch.bool), "rel": z(B, S, v=-1),
               "traits": z(B, S, len(TRAITS)), "nom": z(B, S, NOM_MAX), "sac": z(B, S, R, t=torch.bool)}
        for i, s in enumerate(seqs):
            n = len(s.genre)
            for k in ("genre", "jeton", "pos", "ne", "say", "rel", "traits"):
                lot[k][i, :n] = torch.tensor(getattr(s, k))
            for j, nom in enumerate(s.nom):
                if nom:
                    lot["nom"][i, j, :len(nom)] = torch.tensor(nom)
            for j, sac in enumerate(s.sac):
                if sac:
                    lot["sac"][i, j, list(sac)] = True
        lot = {k: v.to(self.appareil) for k, v in lot.items()}
        lot["descriptifs"] = self.desc
        return lot

    def _passage(self, seqs):
        import torch
        lot = self._entree(seqs)
        with torch.no_grad(), torch.autocast(self.appareil, dtype=torch.bfloat16, enabled=self.appareil == "cuda"):
            H = self.reseau(lot)
        return H.float()

    # ── une décision par état ──
    def _decider(self, H, seqs, etats) -> list[Action]:
        """Pour chaque état du lot : la sorte sous le masque, puis ses arguments sous leurs masques (argmax à chaque étage)."""
        import torch
        r = self.reseau
        B, S = H.shape[0], H.shape[1]
        dev = H.device
        idx = torch.tensor([s.idx_act[-1] for s in seqs], device=dev)
        h_act = H[torch.arange(B, device=dev), idx].unsqueeze(1)                # [B, 1, d]
        permis = [e.permis() for e in etats]
        m = torch.tensor([p.sortes for p in permis], device=dev).unsqueeze(1)
        with torch.no_grad():
            sortes = r.scores_sorte(h_act, m)[:, 0].argmax(-1).tolist()
            actions = [Action(s) for s in sortes]
            ma = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
            for i, (s, p, q) in enumerate(zip(sortes, permis, seqs)):
                if s == S_FOLLOW:
                    ma[i, 0, [q.idx_slot[x] for x in p.noeuds_follow]] = True
                elif s in A_DEUX_NOEUDS:
                    ma[i, 0, [q.idx_slot[x] for x in p.premiers[s]]] = True
            st = torch.tensor(sortes, device=dev).unsqueeze(1)
            if ma.any():
                choix_a = r.scores_a(H, h_act, st, ma)[:, 0].argmax(-1).tolist()
                ia = torch.tensor(choix_a, device=dev)
                h_a = H[torch.arange(B, device=dev), ia].unsqueeze(1)
                mb = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
                mr = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
                for i, (s, p, q) in enumerate(zip(sortes, permis, seqs)):
                    if s == S_FOLLOW or s in A_DEUX_NOEUDS:
                        actions[i].a = q.idx_slot.index(choix_a[i])
                    if s == S_FOLLOW:
                        mr[i, 0, [q.idx_sortie[(actions[i].a, x)] for x in p.relations[actions[i].a]]] = True
                    elif s in A_DEUX_NOEUDS:
                        mb[i, 0, [q.idx_slot[x] for x in p.seconds[(s, actions[i].a)]]] = True
                if mr.any():
                    choix_r = r.scores_rel(H, h_act, h_a, mr)[:, 0].argmax(-1).tolist()
                    for i, s in enumerate(sortes):
                        if s == S_FOLLOW:
                            actions[i].relation = next(r_ for (sl, r_), j in seqs[i].idx_sortie.items()
                                                       if j == choix_r[i] and sl == actions[i].a)
                if mb.any():
                    choix_b = r.scores_b(H, h_act, st, h_a, mb)[:, 0].argmax(-1).tolist()
                    for i, s in enumerate(sortes):
                        if s in A_DEUX_NOEUDS:
                            actions[i].b = seqs[i].idx_slot.index(choix_b[i])
            resolve = [i for i, s in enumerate(sortes) if s == S_RESOLVE]
            if resolve:
                mq = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
                for i in resolve:
                    mq[i, 0, seqs[i].idx_q] = True
                for i in range(B):
                    if i not in resolve:
                        mq[i, 0, 0] = True
                debut = r.scores_debut(H, h_act, mq)[:, 0].argmax(-1).tolist()
                h_d = H[torch.arange(B, device=dev), torch.tensor(debut, device=dev)].unsqueeze(1)
                mf = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
                for i in range(B):
                    if i in resolve:
                        k = seqs[i].idx_q.index(debut[i])
                        mf[i, 0, seqs[i].idx_q[k:k + ETENDUE_MAX]] = True
                    else:
                        mf[i, 0, 0] = True
                fin = r.scores_fin(H, h_act, h_d, mf)[:, 0].argmax(-1).tolist()
                for i in resolve:
                    actions[i].etendue = (seqs[i].idx_q.index(debut[i]), seqs[i].idx_q.index(fin[i]))
        for a, p in zip(actions, permis):
            assert p.contient(a), a           # par construction ; vérifié quand même
        return actions

    # ── la phrase ──
    def _phrases(self, etats) -> list[list]:
        """La phrase de chaque état fermé, en morceaux ((0, jeton) / (1, slot)), gloutonne, jusqu'à `</say>` ou `SAY_MAX`, avec le cache
        des clés et valeurs : l'état est lu une fois (il ne voit jamais la phrase), puis chaque position n'ajoute qu'un élément.
        `_phrases_sans_cache` est le témoin (tout relu à chaque position) ; `tests/test_pilote_modele.py` vérifie qu'ils écrivent la même
        chose."""
        import torch
        from pilote.modele import G_PAD, G_SAY_COPIE, G_SAY_JETON, POSITIONS, T
        seqs = [self.enc.sequence(e.jetons, e.blocs(), e.pas + 1, fin=e.fin, say_entrees=[]) for e in etats]
        lot = self._entree(seqs)
        B, S = lot["genre"].shape
        dev = lot["genre"].device
        noms_slots = []
        for e in etats:
            noms_slots.append([(x.nature, list(x.nom)) for x in e.noeuds])
        with torch.no_grad(), torch.autocast(self.appareil, dtype=torch.bfloat16, enabled=self.appareil == "cuda"):
            H, caches = self.reseau(lot, garder=True)
            visibles = lot["genre"] != G_PAD
            idx = torch.tensor([q.idx_say[0] for q in seqs], device=dev)
            h = H[torch.arange(B, device=dev), idx].unsqueeze(1)
            mc = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
            for i, q in enumerate(seqs):
                if q.idx_slot:
                    mc[i, 0, q.idx_slot] = True
            morceaux = [[] for _ in etats]
            fini = [False] * B
            for p in range(SAY_MAX):
                choix = self.reseau.scores_phrase(H, h, mc)[:, 0].float().argmax(-1).tolist()
                nouveau = {k: torch.zeros(B, 1, dtype=torch.long) for k in ("genre", "jeton", "pos", "ne")}
                nouveau["traits"] = torch.zeros(B, 1, len(TRAITS), dtype=torch.long)
                nouveau["nom"] = torch.zeros(B, 1, NOM_MAX, dtype=torch.long)
                for i, c in enumerate(choix):
                    if fini[i]:
                        continue
                    nouveau["pos"][i, 0] = min(p + 2, POSITIONS - 1)
                    nouveau["ne"][i, 0] = etats[i].pas
                    if c < self.V:
                        morceaux[i].append((0, c))
                        if c == FIN:
                            fini[i] = True
                            continue
                        nouveau["genre"][i, 0], nouveau["jeton"][i, 0] = G_SAY_JETON, c
                    else:
                        slot = seqs[i].idx_slot.index(c - self.V)
                        morceaux[i].append((1, slot))
                        nature, nom = noms_slots[i][slot]
                        nouveau["genre"][i, 0] = G_SAY_COPIE
                        nouveau["traits"][i, 0, T["nature"]] = nature
                        nouveau["traits"][i, 0, T["slot"]] = slot + 1
                        nouveau["nom"][i, 0, :len(nom)] = torch.tensor(nom)
                if all(fini):
                    break
                nouveau = {k: v.to(dev) for k, v in nouveau.items()}
                nouveau["say"] = torch.ones(B, 1, dtype=torch.bool, device=dev)
                nouveau["rel"] = torch.full((B, 1), -1, dtype=torch.long, device=dev)
                nouveau["sac"] = torch.zeros(B, 1, len(self.relations), dtype=torch.bool, device=dev)
                nouveau["descriptifs"] = self.desc
                h, caches, visibles = self.reseau.pas_de_phrase(nouveau, caches, visibles)
        return morceaux

    def _phrases_sans_cache(self, etats) -> list[list]:
        """Le témoin de `_phrases` : l'état et la phrase relus en entier à chaque position."""
        import torch
        morceaux = [[] for _ in etats]
        actifs = list(range(len(etats)))
        for _ in range(SAY_MAX):
            if not actifs:
                break
            seqs = [self.enc.sequence(etats[i].jetons, etats[i].blocs(), etats[i].pas + 1, fin=etats[i].fin,
                                      say_entrees=morceaux[i]) for i in actifs]
            H = self._passage(seqs)
            B, S = H.shape[0], H.shape[1]
            dev = H.device
            idx = torch.tensor([s.idx_say[-1] for s in seqs], device=dev)
            h = H[torch.arange(B, device=dev), idx].unsqueeze(1)
            mc = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
            for i, s in enumerate(seqs):
                if s.idx_slot:
                    mc[i, 0, s.idx_slot] = True
            with torch.no_grad():
                choix = self.reseau.scores_phrase(H, h, mc)[:, 0].argmax(-1).tolist()
            suivants = []
            for i, s, c in zip(actifs, seqs, choix):
                if c < self.V:
                    if c == FIN:
                        morceaux[i].append((0, FIN))
                        continue
                    morceaux[i].append((0, c))
                else:
                    morceaux[i].append((1, s.idx_slot.index(c - self.V)))
                suivants.append(i)
            actifs = suivants
        return morceaux

    # ── l'interface du juge commun ──
    def repondre(self, questions: list[str], executeur, sessions: list | None = None, prefixes: list[str] | None = None,
                 lot: int = 256, progres=None) -> list[Conversation]:
        """Les conversations des questions (voir le docstring du module). `sessions` / `prefixes` (les dialogues du modèle actuel) ne
        sont pas pris en charge par ce prototype."""
        if sessions or prefixes:
            raise NotImplementedError("dialogues : hors du prototype")
        dispo = Disponibles(executeur, self.relations)          # recalculé à chaque appel : la base a pu changer (éditabilité)
        sortie = []
        for k in range(0, len(questions), lot):
            sortie += self._repondre_lot(questions[k:k + lot], executeur, dispo)
            if progres:
                progres(len(sortie), len(questions))
        return sortie

    def _repondre_lot(self, questions, ex, dispo) -> list[Conversation]:
        t0 = time.time()
        etats = [Etat(q, ex, self.tok, dispo, self.relations) for q in questions]
        actions: list[list] = [[] for _ in etats]
        actifs = list(range(len(etats)))
        while actifs:
            seqs = [self.enc.sequence(etats[i].jetons, etats[i].blocs(), etats[i].pas + 1) for i in actifs]
            H = self._passage(seqs)
            choisies = self._decider(H, seqs, [etats[i] for i in actifs])
            suivants = []
            for i, a in zip(actifs, choisies):
                actions[i].append(a)
                etats[i].jouer(a)
                if etats[i].fin is None:
                    suivants.append(i)
            actifs = suivants
        morceaux = self._phrases(etats)
        convs = []
        duree = (time.time() - t0) / max(1, len(etats))
        for e, m, acts in zip(etats, morceaux, actions):
            say = rendre_phrase(e, m, self.tok)
            texte = " ".join([f"<user> {e.question} </user>"] + [f"<q> {q} </q> <r> {r} </r>" for q, r in e.requetes] +
                             [f"<say> {say} </say>"])
            seq = self.enc.sequence(e.jetons, e.blocs(), e.pas + 1, fin=e.fin, say_entrees=m[:-1])
            convs.append(Conversation(texte=texte, session=e.session, requetes=list(e.requetes), resultats=list(e.resultats), say=say,
                                      decisions=len(acts), sorties_phrase=len(m), elements=len(seq.genre), fin=SORTES[e.fin],
                                      actions=[(SORTES[a.sorte], a.a, a.b, a.relation, a.etendue) for a in acts]))
            convs[-1].secondes = duree
        return convs


__all__ = ["Pilote", "Conversation", "rendre_phrase", "S_ANSWER", "S_REFUSE", "PAD"]
