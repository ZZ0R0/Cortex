"""La génération du témoin : gloutonne, déterministe, par lots, avec cache des clés et valeurs ; puis les éditions appliquées au fichier.

À quoi ça sert : pour chaque fichier à modifier, chaque morceau du texte d'avant est lu (`<chemin> … <msg> … <code> morceau <edit>`), le
modèle écrit ses éditions jusqu'à `<fin>` (ou jusqu'à la fin de la fenêtre de 2 048 jetons), et `editions.appliquer` les pose sur le
texte d'avant. Le texte d'après n'est jamais lu.

Déterminisme : les morceaux sont triés par longueur puis par ordre d'arrivée, les lots ont toujours la même composition ; le choix est
`argmax` (le premier en cas d'égalité) ; deux passes donnent les mêmes jetons (vérifié par `mesurer.py --deux-passes`).
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import torch

from temoin.editions import FENETRE, appliquer
from temoin.jeu import charger_tokeniseur, entree, ids_speciaux, lire_sortie, morceaux_du_fichier
from temoin.reseau import Temoin


class Generateur:
    """Un modèle `temoin-<taille>.pt` chargé, prêt à écrire. `ecrire(entrees)` → la suite écrite pour chaque entrée (sans l'entrée)."""

    def __init__(self, chemin: Path, appareil: str | None = None, lot: int = 64, fraction_carte: float = 0.3):
        donnees = torch.load(chemin, map_location="cpu", weights_only=False)
        self.appareil = torch.device(appareil or ("cuda" if torch.cuda.is_available() else "cpu"))
        if self.appareil.type == "cuda":
            torch.cuda.set_per_process_memory_fraction(fraction_carte)
        self.reseau = Temoin(**donnees["config"]).to(self.appareil).eval()
        self.reseau.load_state_dict(donnees["etat"])
        self.tok = charger_tokeniseur()
        self.fin = ids_speciaux(self.tok)["<fin>"]
        self.lot = lot
        self.taille = donnees["taille"]

    @torch.inference_mode()
    def ecrire_lot(self, entrees: list[list[int]]) -> list[list[int]]:
        """Un lot d'entrées (remplies à gauche) → les jetons écrits par chacune, jusqu'à `<fin>` compris ou la fin de la fenêtre."""
        B, L = len(entrees), max(len(e) for e in entrees)
        ids = torch.zeros((B, L), dtype=torch.long)
        valide = torch.zeros((B, L), dtype=torch.bool)
        for r, e in enumerate(entrees):
            ids[r, L - len(e):] = torch.tensor(e)
            valide[r, L - len(e):] = True
        ids, valide = ids.to(self.appareil), valide.to(self.appareil)
        positions = (valide.long().cumsum(1) - 1).clamp(min=0)
        causal = torch.ones(L, L, dtype=torch.bool, device=self.appareil).tril()
        soi = torch.eye(L, dtype=torch.bool, device=self.appareil)
        masque = (causal[None, None] & valide[:, None, None, :]) | soi[None, None]
        caches = [{} for _ in self.reseau.blocs]
        limites = torch.tensor([FENETRE - len(e) for e in entrees], device=self.appareil)
        pas_max = int(limites.max())
        ecrits = torch.zeros((B, max(1, pas_max)), dtype=torch.long, device=self.appareil)
        actifs = torch.arange(B, device=self.appareil)          # les lignes du lot encore en cours (indices d'origine)
        fini = limites <= 0
        prochaine_position = positions[:, -1] + 1
        n = 0
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=self.appareil.type == "cuda"):
            logits = self.reseau(ids, positions, masque, caches)[:, -1]
            for pas in range(pas_max):
                choix = logits.float().argmax(-1)
                choix = torch.where(fini, torch.zeros_like(choix), choix)
                ecrits[actifs, pas] = choix
                n = pas + 1
                fini = fini | (choix == self.fin) | (pas + 1 >= limites)
                if pas % 16 == 15 or bool(fini.all()):
                    if bool(fini.all()):
                        break
                    if bool(fini.any()):
                        # les lignes finies sortent du lot (leurs suites sont déjà écrites) : le lot ne tourne plus pour une seule
                        # ligne qui écrit jusqu'au bout de la fenêtre
                        garde = (~fini).nonzero().squeeze(1)
                        actifs, limites, fini, choix = actifs[garde], limites[garde], fini[garde], choix[garde]
                        valide, prochaine_position = valide[garde], prochaine_position[garde]
                        for cache in caches:
                            cache["k"], cache["v"] = cache["k"][garde], cache["v"][garde]
                valide = torch.cat([valide, torch.ones((len(actifs), 1), dtype=torch.bool, device=self.appareil)], dim=1)
                logits = self.reseau(choix[:, None], prochaine_position[:, None], valide[:, None, None, :], caches)[:, -1]
                prochaine_position = (prochaine_position + 1).clamp(max=FENETRE - 1)   # une ligne finie continue sans effet
        matrice = ecrits[:, :n].cpu().tolist()
        limites_origine = [FENETRE - len(e) for e in entrees]
        sorties = []
        for r, ligne in enumerate(matrice):
            ligne = ligne[:limites_origine[r]]
            sorties.append(ligne[:ligne.index(self.fin) + 1] if self.fin in ligne else ligne)
        return sorties

    def ecrire(self, entrees: list[list[int]]) -> list[list[int]]:
        ordre = sorted(range(len(entrees)), key=lambda i: (len(entrees[i]), i))
        sorties: list = [None] * len(entrees)
        debut = time.time()
        for k in range(0, len(ordre), self.lot):
            if k // self.lot % 10 == 0:
                print(f"[génération] {self.taille} : {k} / {len(ordre)} morceaux, {time.time() - debut:.0f} s", file=sys.stderr, flush=True)
            paquet = ordre[k:k + self.lot]
            for i, s in zip(paquet, self.ecrire_lot([entrees[i] for i in paquet])):
                sorties[i] = s
        return sorties


@dataclass
class Produit:
    """Ce que le témoin rend pour un fichier : le texte, les éditions écrites par morceau, et les comptes."""
    texte: str
    editions: list = field(default_factory=list)
    morceaux: int = 0
    jetons_ecrits: int = 0
    mal_formes: int = 0
    appliquees: int = 0
    introuvables: int = 0
    chevauchees: int = 0
    lignes_changees: list = field(default_factory=list)


def produire(generateur: Generateur, fichiers: list[dict]) -> list[Produit]:
    """Chaque fichier (`chemin`, `message`, `avant`) → son `Produit`. Tous les morceaux de tous les fichiers passent dans les mêmes lots."""
    tok = generateur.tok
    plans, entrees = [], []
    for f in fichiers:
        morceaux, ids = morceaux_du_fichier(tok, f["avant"])
        plans.append((morceaux, len(entrees)))
        entrees += [entree(tok, f["chemin"], f["message"], i) for i in ids]
    ecrits = generateur.ecrire(entrees)
    produits = []
    for f, (morceaux, debut) in zip(fichiers, plans):
        lus = [lire_sortie(tok, ecrits[debut + k]) for k in range(len(morceaux))]
        par_morceau = [e for e, _ in lus]
        texte, bilan = appliquer(f["avant"], morceaux, par_morceau)
        produits.append(Produit(texte, par_morceau, len(morceaux), sum(len(ecrits[debut + k]) for k in range(len(morceaux))),
                                sum(not ok for _, ok in lus), bilan.appliquees, bilan.introuvables, bilan.chevauchees,
                                bilan.lignes_changees))
    return produits
