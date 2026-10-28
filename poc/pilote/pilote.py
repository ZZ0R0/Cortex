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

from pilote.etat import (A_DEUX_NOEUDS, A_UN_NOEUD, AVEC_PORTEE, CALQUE_0, ETENDUE_MAX, S_ANSWER, S_FOLLOW, S_NOTE, S_RECALL,
                         S_REFUSE, S_RESOLVE, SANS, SORTES, Action, Disponibles, Etat, SortiesGeneriques)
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
            sortie.append(COPIE + etat.noeuds[slot].texte_recopie)
    if suite:
        sortie.append(tok.decode(suite))
    return possessifs(sortie)


def copiables(etat: Etat, morceaux: list) -> list[int]:
    """Les slots que la phrase peut recopier à la position suivante (le masque de la phrase, plan 2) : tous, sauf un fait lu par `facts`
    (nature « fait ») hors de sa place — il ne se recopie que si le dernier slot recopié est le nœud pour lequel il a été lu (son parent)
    et qu'au plus deux jetons ont suivi (« test_a ( »). Ainsi le verdict d'un test qui n'a aucun fait (« _preparer (no result) ») ne peut
    pas être pris à un autre test. Sans fait présent (la prose de 2Wiki), tous les slots."""
    from pilote.etat import N_FAIT
    if not any(x.nature == N_FAIT for x in etat.noeuds):
        return [x.slot for x in etat.noeuds]
    dernier, depuis = None, 0
    for genre, valeur in reversed(morceaux):
        if genre == 1:
            dernier = valeur[0] if isinstance(valeur, list) else valeur
            break
        depuis += 1
    return [x.slot for x in etat.noeuds if x.nature != N_FAIT or (x.parent == dernier and depuis <= 2)]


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

    plan2 = True             # les dialogues : le second tour relit le premier dans le calque de la conversation (`mesurer_dialogues`)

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
        from pilote.modele import adapter_etat
        sauve = torch.load(str(chemin), map_location="cpu", weights_only=False)
        reseau = construire_reseau(**sauve["config"])
        # un modèle d'avant le trait « genre » ou d'avant le plan 2 : ses tables complétées par des zéros, ses sorties inchangées
        reseau.load_state_dict(adapter_etat(reseau, sauve["etat"]), strict=True)
        return cls(reseau.to(appareil), charger(Path(sauve["tokeniseur"])), tuple(sauve["relations"]), appareil)

    def sequence(self, e: Etat, fin: int | None = None, say_entrees: list | None = None):
        """La séquence d'éléments d'un état vivant (avec ses faits et ses calques présentés, au plan 2)."""
        return self.enc.sequence(e.jetons, e.blocs(), e.pas + 1, fin=fin, say_entrees=say_entrees, faits=e.faits_blocs(),
                                 calques=e.calques_blocs())

    # ── les tenseurs d'entrée ──
    def _entree(self, seqs):
        import torch
        B, S, R = len(seqs), max(len(s.genre) for s in seqs), len(self.relations)
        z = lambda *forme, v=0, t=torch.long: torch.full(forme, v, dtype=t)  # noqa: E731
        lot = {"genre": z(B, S), "jeton": z(B, S), "pos": z(B, S), "ne": z(B, S), "say": z(B, S, t=torch.bool), "rel": z(B, S, v=-1),
               "traits": z(B, S, len(TRAITS)), "nom": z(B, S, NOM_MAX), "nom2": z(B, S, NOM_MAX), "sac": z(B, S, R, t=torch.bool)}
        for i, s in enumerate(seqs):
            n = len(s.genre)
            for k in ("genre", "jeton", "pos", "ne", "say", "rel", "traits"):
                lot[k][i, :n] = torch.tensor(getattr(s, k))
            for j, nom in enumerate(s.nom):
                if nom:
                    lot["nom"][i, j, :len(nom)] = torch.tensor(nom)
            for j, nom in enumerate(s.nom2):
                if nom:
                    lot["nom2"][i, j, :len(nom)] = torch.tensor(nom)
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
        """Pour chaque état du lot : la sorte sous le masque, puis ses arguments sous leurs masques (argmax à chaque étage). Les étages,
        chacun un passage d'une tête pour tout le lot : le premier argument (un slot ; un fait pour `recall`) ; la relation (`follow`), le
        second slot (`compare`, `same`, `duration`) ou la portée (`callers`, `readers`, `facts`) ; le début d'un intervalle (`resolve` :
        un jeton de la question ou un slot de texte ; `note` : la clé), sa fin ; le second intervalle de `note` (la valeur) ; la portée de
        `resolve` dans une base à calques."""
        import torch
        from pilote.entrainer import position_de_portee
        r = self.reseau
        B, S = H.shape[0], H.shape[1]
        dev = H.device
        ar = torch.arange(B, device=dev)
        idx = torch.tensor([s.idx_act[-1] for s in seqs], device=dev)
        h_act = H[ar, idx].unsqueeze(1)                # [B, 1, d]
        permis = [e.permis() for e in etats]
        m = torch.tensor([p.sortes for p in permis], device=dev).unsqueeze(1)
        with torch.no_grad():
            sortes = r.scores_sorte(h_act, m)[:, 0].argmax(-1).tolist()
            actions = [Action(s) for s in sortes]
            st = torch.tensor(sortes, device=dev).unsqueeze(1)

            def choisir(tete, listes):
                """argmax de `tete(masque)` sous le masque de chaque état (les positions de `listes[i]`) ; rien pour un état sans liste."""
                if not any(listes):
                    return [None] * B
                mk = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
                for i, liste in enumerate(listes):
                    mk[i, 0, liste if liste else [0]] = True
                choix = tete(mk)[:, 0].argmax(-1).tolist()
                return [c if liste else None for c, liste in zip(choix, listes)]

            def h_de(positions):
                return H[ar, torch.tensor([c if c is not None else 0 for c in positions], device=dev)].unsqueeze(1)

            # le premier argument
            listes = []
            for s, p, q in zip(sortes, permis, seqs):
                if s == S_FOLLOW:
                    listes.append([q.idx_slot[x] for x in p.noeuds_follow])
                elif s in A_DEUX_NOEUDS or s in A_UN_NOEUD:
                    listes.append([q.idx_slot[x] for x in p.premiers[s]])
                elif s == S_RECALL:
                    listes.append([q.idx_fait[x] for x in p.faits])
                else:
                    listes.append(None)
            pos_a = choisir(lambda mk: r.scores_a(H, h_act, st, mk), listes)
            for i, c in enumerate(pos_a):
                if c is not None:
                    actions[i].a = seqs[i].idx_fait.index(c) if sortes[i] == S_RECALL else seqs[i].idx_slot.index(c)
            h_a = h_de(pos_a)
            # la relation, le second slot, la portée de l'argument
            rel_l, b_l, por_l = [None] * B, [None] * B, [None] * B
            for i, (s, p, q) in enumerate(zip(sortes, permis, seqs)):
                a = actions[i].a
                if s == S_FOLLOW:
                    rel_l[i] = [q.idx_sortie[(a, x)] for x in p.relations[a]]
                elif s in A_DEUX_NOEUDS:
                    b_l[i] = [q.idx_slot[x] for x in p.seconds[(s, a)]]
                elif s in AVEC_PORTEE:
                    por_l[i] = [position_de_portee(q, x) for x in p.portees[(s, a)]]
            for i, c in enumerate(choisir(lambda mk: r.scores_rel(H, h_act, h_a, mk), rel_l)):
                if c is not None:
                    actions[i].relation = next(k for (sl, k), j in seqs[i].idx_sortie.items() if j == c and sl == actions[i].a)
            for i, c in enumerate(choisir(lambda mk: r.scores_b(H, h_act, st, h_a, mk), b_l)):
                if c is not None:
                    actions[i].b = seqs[i].idx_slot.index(c)
            for i, c in enumerate(choisir(lambda mk: r.scores_portee(H, h_act, st, h_a, mk), por_l)):
                if c is not None:
                    actions[i].portee = next(x for x in permis[i].portees[(sortes[i], actions[i].a)] if position_de_portee(seqs[i], x) == c)
            # les intervalles de la question (resolve, note) et les slots de texte (resolve)
            deb_l = [None] * B
            for i, (s, p, q) in enumerate(zip(sortes, permis, seqs)):
                if s == S_RESOLVE and p.resolubles is not None:          # base à calques : seulement un début d'intervalle résoluble
                    deb_l[i] = [q.idx_q[k] for k in sorted({d for d, _ in p.resolubles}) if k < len(q.idx_q)]
                elif s == S_RESOLVE:
                    deb_l[i] = list(q.idx_q) + [q.idx_slot[x] for x in p.sources]
                elif s == S_NOTE:
                    deb_l[i] = list(q.idx_q)
            pos_d = choisir(lambda mk: r.scores_debut(H, h_act, mk, st), deb_l)
            fin_l = [None] * B
            for i, c in enumerate(pos_d):
                if c is None:
                    continue
                q = seqs[i]
                if c in q.idx_q:
                    k = q.idx_q.index(c)
                    fin_l[i] = q.idx_q[k:k + ETENDUE_MAX]
                    if sortes[i] == S_RESOLVE and permis[i].resolubles is not None:
                        fin_l[i] = [q.idx_q[f] for d, f in sorted(permis[i].resolubles) if d == k and f < len(q.idx_q)]
                else:
                    actions[i].source = q.idx_slot.index(c)
            pos_f = choisir(lambda mk: r.scores_fin(H, h_act, h_de(pos_d), mk), fin_l)
            for i, c in enumerate(pos_f):
                if c is not None:
                    actions[i].etendue = (seqs[i].idx_q.index(pos_d[i]), seqs[i].idx_q.index(c))
            h_f = h_de(pos_f)
            # la valeur de `note` : un début qui a au moins une fin permise à moins de `ETENDUE_MAX` jetons, et une fin à une limite de
            # phrase ou de syntagme (`Etat.fins_de_valeur`, §16)
            deb2_l, fins2 = [None] * B, [None] * B
            for i in range(B):
                if sortes[i] == S_NOTE and pos_f[i] is not None:
                    q = seqs[i]
                    fins2[i] = [f for f in permis[i].fins2 if f < len(q.idx_q)]
                    deb2_l[i] = [q.idx_q[k] for k in range(len(q.idx_q)) if any(k <= f < k + ETENDUE_MAX for f in fins2[i])]
            pos_d2 = choisir(lambda mk: r.scores_debut2(H, h_act, h_f, mk), deb2_l)
            fin2_l = [None] * B
            for i, c in enumerate(pos_d2):
                if c is not None:
                    k = seqs[i].idx_q.index(c)
                    fin2_l[i] = [seqs[i].idx_q[f] for f in fins2[i] if k <= f < k + ETENDUE_MAX]
            for i, c in enumerate(choisir(lambda mk: r.scores_fin(H, h_act, h_de(pos_d2), mk), fin2_l)):
                if c is not None:
                    actions[i].etendue2 = (seqs[i].idx_q.index(pos_d2[i]), seqs[i].idx_q.index(c))
            # la portée de `resolve` (une base à calques)
            def portees_de_resolve(i):
                p = permis[i]
                return p.resolubles.get(actions[i].etendue, []) if p.resolubles is not None else p.portees_resolve
            por_r = [[position_de_portee(seqs[i], x) for x in portees_de_resolve(i)] if sortes[i] == S_RESOLVE and portees_de_resolve(i)
                     else None for i in range(B)]
            for i, c in enumerate(choisir(lambda mk: r.scores_portee(H, h_act, st, h_f, mk), por_r)):
                if c is not None:
                    actions[i].portee = next(x for x in portees_de_resolve(i) if position_de_portee(seqs[i], x) == c)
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
        seqs = [self.sequence(e, fin=e.fin, say_entrees=[]) for e in etats]
        lot = self._entree(seqs)
        B, S = lot["genre"].shape
        dev = lot["genre"].device
        noms_slots = []
        for e in etats:
            noms_slots.append([(x.nature, list(x.nom), x.genre) for x in e.noeuds])
        with torch.no_grad(), torch.autocast(self.appareil, dtype=torch.bfloat16, enabled=self.appareil == "cuda"):
            H, caches = self.reseau(lot, garder=True)
            visibles = lot["genre"] != G_PAD
            idx = torch.tensor([q.idx_say[0] for q in seqs], device=dev)
            h = H[torch.arange(B, device=dev), idx].unsqueeze(1)
            morceaux = [[] for _ in etats]
            fini = [False] * B
            for p in range(SAY_MAX):
                mc = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
                for i, q in enumerate(seqs):
                    if q.idx_slot:
                        mc[i, 0, [q.idx_slot[k] for k in copiables(etats[i], morceaux[i])]] = True
                choix = self.reseau.scores_phrase(H, h, mc)[:, 0].float().argmax(-1).tolist()
                nouveau = {k: torch.zeros(B, 1, dtype=torch.long) for k in ("genre", "jeton", "pos", "ne")}
                nouveau["traits"] = torch.zeros(B, 1, len(TRAITS), dtype=torch.long)
                nouveau["nom"] = torch.zeros(B, 1, NOM_MAX, dtype=torch.long)
                nouveau["nom2"] = torch.zeros(B, 1, NOM_MAX, dtype=torch.long)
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
                        nature, nom, genre = noms_slots[i][slot]
                        nouveau["genre"][i, 0] = G_SAY_COPIE
                        nouveau["traits"][i, 0, T["nature"]] = nature
                        # le genre du nœud recopié, comme `Encodeur.sequence` l'écrit à l'entraînement (oublié avant le 28 octobre au
                        # soir : en monde B, la phrase avec cache ne voyait pas le genre d'un nœud recopié)
                        nouveau["traits"][i, 0, T["genre"]] = genre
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
            seqs = [self.sequence(etats[i], fin=etats[i].fin, say_entrees=morceaux[i]) for i in actifs]
            H = self._passage(seqs)
            B, S = H.shape[0], H.shape[1]
            dev = H.device
            idx = torch.tensor([s.idx_say[-1] for s in seqs], device=dev)
            h = H[torch.arange(B, device=dev), idx].unsqueeze(1)
            mc = torch.zeros(B, 1, S, dtype=torch.bool, device=dev)
            for i, s in zip(actifs, seqs):
                if s.idx_slot:
                    mc[actifs.index(i), 0, [s.idx_slot[k] for k in copiables(etats[i], morceaux[i])]] = True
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
        """Les conversations des questions (voir le docstring du module). `executeur` : un `requetes.Executeur` (la prose de 2Wiki) ou un
        `requetes.Lecteur` (une base à calques : le code et les résultats de tests). `sessions` (plan 2) : une session par question, qui
        porte la conversation rangée dans takalaya, son tour déjà ouvert (`Session.nouveau_tour`) ; les faits des tours précédents y sont
        relus. `prefixes` (le texte des tours précédents, la manière du modèle actuel d'avant le plan 2) n'est pas pris en charge : le pilote
        ne lit pas de texte, il relit le calque."""
        if prefixes:
            raise NotImplementedError("le pilote relit le calque de la conversation (sessions), pas le texte des tours précédents")
        # recalculé à chaque appel : la base a pu changer (éditabilité) ; un pilote sans table (§16, `relations` vide) lit les sorties
        # génériques de la prose (`sorties.ExecuteurGenerique`, dont le cache est vidé par `oublier`)
        if getattr(executeur, "prose", 0) is None:
            dispo = SortiesGeneriques(executeur)
        elif not self.relations:
            if not hasattr(executeur, "sorties"):
                raise ValueError("un pilote sans table lit la prose par `pilote.sorties.ExecuteurGenerique`")
            dispo = executeur.sorties
        else:
            dispo = Disponibles(executeur, self.relations)
        sortie = []
        for k in range(0, len(questions), lot):
            sortie += self._repondre_lot(questions[k:k + lot], executeur, dispo, sessions[k:k + lot] if sessions else None)
            if progres:
                progres(len(sortie), len(questions))
        return sortie

    def _repondre_lot(self, questions, ex, dispo, sessions=None) -> list[Conversation]:
        t0 = time.time()
        etats = [Etat(q, ex, self.tok, dispo, self.relations, session=sessions[k] if sessions else None) for k, q in enumerate(questions)]
        actions: list[list] = [[] for _ in etats]
        actifs = list(range(len(etats)))
        while actifs:
            seqs = [self.sequence(etats[i]) for i in actifs]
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
            seq = self.sequence(e, fin=e.fin, say_entrees=m[:-1])
            convs.append(Conversation(texte=texte, session=e.session, requetes=list(e.requetes), resultats=list(e.resultats), say=say,
                                      decisions=len(acts), sorties_phrase=len(m), elements=len(seq.genre), fin=SORTES[e.fin],
                                      actions=[(SORTES[a.sorte], a.a, a.b, a.relation, a.etendue) + ((a.portee, a.source, a.etendue2)
                                               if (a.portee, a.source, a.etendue2) != (-1, -1, None) else ()) for a in acts]))
            convs[-1].secondes = duree
        return convs


__all__ = ["Pilote", "Conversation", "rendre_phrase", "S_ANSWER", "S_REFUSE", "PAD"]
