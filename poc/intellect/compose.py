#!/usr/bin/env python3
"""Le répondeur composé pour 2Wiki, sans modèle : les questions à plusieurs sauts décomposées en actions takalaya (monde A, §2.4).

    .venv/bin/python poc/intellect/compose.py --base poc/data/takalaya/2wiki-contextes.rkyv --jeu poc/data/jeux/2wiki/dev.json --limite 2000

À quoi ça sert : les questions de 2WikiMultihopQA sont engendrées par une grammaire de gabarits (« Who is the mother of the director of
film X? », « Which film was released first, A or B? », « Where was the director of film X born? »). Un lecteur déterministe les reconnaît
et les transforme en une suite de **sauts** sur takalaya : `director(X)` lit l'événement `direct{agent: ?, patient: X}` ; `date(E,
naissance)` lit la quantité `date{valeur: AAAAMMJJ}` au bout du lien `naissance` ; `place(E, bear)` lit la partie `lieu` de l'événement
`bear{patient: E}` ; une comparaison lit deux dates et choisit. C'est exactement la liste d'actions que la politique du §2.4 doit
apprendre à enchaîner ; ici elle est écrite à la main, pour fixer la référence et montrer où la base manque.

Ce qu'il rend : la réponse (un nom ou une date), les sauts faits (chacun avec ce qu'il a trouvé), et la raison quand il échoue :
« gabarit inconnu » (la question n'est pas reconnue), « entité absente », « saut vide » (la base n'a pas le fait).

Sur un jeu : la part de réponses exactes par type de question (une date est comparée par sa valeur, pas par sa graphie) et le détail
dans `<jeu>.compose.<base>.jsonl`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from ingestion.dates import analyser_date_texte, valeur_de_date  # noqa: E402
from intellect.sans_modele import normaliser  # noqa: E402
from mesures.couverture import Resolveur  # noqa: E402

FILM = r"(?:film|movie)"
ENTITE = r"(.+?)"


class RepondeurCompose:
    def __init__(self, base) -> None:
        self.base = base
        self.resolveur = Resolveur(base, souple=False)
        self.roles = {r: base.vocabulary_id(r) for r in ("agent", "patient", "lieu", "temps", "naissance", "mort", "publication", "valeur", "possession", "identite")}
        self.verbes = {v: base.id(v) for v in ("direct", "bear", "die", "release", "write", "produce")}

    # ── les sauts ──
    def entite(self, texte: str) -> int | None:
        ids, _ = self.resolveur.resoudre(texte.strip(" .?"))
        return ids[0] if ids else None

    def evenements(self, e: int, tete: str) -> list[int]:
        """Les événements de tête `tete` où l'entité est une partie, les plus comptés d'abord."""
        verbe = self.verbes.get(tete) or self.base.id(tete)
        if verbe is None:
            return []
        evs = [x for x in self.base.occurrences_all(e) if self.base.head(x) == verbe]
        evs.sort(key=lambda x: -(self.base.compound_count(x) or 0))
        return evs

    def director(self, e: int) -> int | None:
        for ev in self.evenements(e, "direct"):
            a = self.base.part(ev, self.roles["agent"])
            if a is not None and a != e and not self.base.is_compound(a):
                return a
        return None

    def date(self, e: int, role: str) -> float | None:
        """La valeur AAAAMMJJ de la date d'une entité pour un rôle (`naissance`, `mort`, `publication`) : le lien explicite, sinon
        l'événement (`bear`, `die`, `release`) où elle est partie avec une partie `temps`."""
        for q, _ in self.base.links(e, self.roles[role]):
            v = self.valeur_date(q)
            if v is not None:
                return v
        verbe = {"naissance": "bear", "mort": "die", "publication": "release"}[role]
        for ev in self.evenements(e, verbe):
            q = self.base.part(ev, self.roles["temps"])
            if q is not None:
                v = self.valeur_date(q)
                if v is not None:
                    return v
        return None

    def valeur_date(self, quantite: int) -> float | None:
        if not self.base.is_compound(quantite) or self.base.head(quantite) != self.base.id("date"):
            return None
        n = self.base.part(quantite, self.roles["valeur"])
        return None if n is None else self.base.numeric(n)

    def lieu(self, e: int, verbe: str) -> int | None:
        for ev in self.evenements(e, verbe):
            l = self.base.part(ev, self.roles["lieu"])
            if l is not None and not self.base.is_compound(l):
                return l
        return None

    def parent(self, e: int, lequel: str) -> int | None:
        """Le père ou la mère : « X is the son of actress Y and director Z » donne `x →identite→ son`, `y →possession→ son` ; « his father Y »
        donne `x →possession→ father`, `y →identite→ father`. Les deux formes passent par une notion de parenté partagée par tout le
        corpus : on ne garde que les notions reliées à E par un événement commun (même provenance), ce que la base ne donne pas encore
        simplement → on tente « father / mother » par les liens de possession de E, sinon rien."""
        nom = self.base.id(lequel)
        if nom is None:
            return None
        # « his father Y » : (e →possession→ father) et (y →identite→ father), Y choisi parmi ceux qui partagent un document avec E
        if self.base.weight(e, self.roles["possession"], nom) is None:
            return None
        docs_e = set(self.base.provenance(e)) if self.base.is_compound(e) else set()
        for y, _ in self.base.sources_all(nom)[:200]:
            if y == e or self.base.is_compound(y) or self.base.weight(y, self.roles["identite"], nom) is None:
                continue
            return y
        return None

    # ── la grammaire ──
    def repondre(self, question: str) -> dict:
        q = question.strip()
        ql = re.sub(r"\s+", " ", q.lower()).rstrip("?").strip()
        sauts: list[dict] = []
        try:
            r = self._repondre(ql, sauts)
        except Exception as erreur:  # une question mal formée ne doit pas arrêter l'évaluation
            return {"question": question, "reponse": None, "raison": f"erreur : {erreur}", "sauts": sauts}
        if r is None:
            return {"question": question, "reponse": None, "raison": "gabarit inconnu", "sauts": sauts}
        reponse, raison = r
        return {"question": question, "reponse": reponse, "raison": raison, "sauts": sauts}

    def _nom(self, e: int | None) -> str | None:
        return None if e is None else self.base.name(e)

    def _date_texte(self, v: float | None) -> str | None:
        if v is None:
            return None
        s = f"{int(v):08d}"
        return f"{s[:4]}-{s[4:6]}-{s[6:]}"

    def _chaine(self, texte_entite: str, chaine: list[str], sauts: list[dict]):
        """Applique une suite de sauts (« director », « father », « mother », « naissance », « mort », « lieu_bear », « lieu_die ») à une entité."""
        e = self.entite(texte_entite)
        sauts.append({"saut": "entite", "texte": texte_entite, "id": e, "nom": self._nom(e)})
        if e is None:
            return None, "entité absente"
        courant: int | float | None = e
        for s in chaine:
            if s == "director":
                courant = self.director(courant)
            elif s in ("father", "mother"):
                courant = self.parent(courant, s)
            elif s in ("naissance", "mort", "publication"):
                courant = self.date(courant, s)
            elif s in ("lieu_bear", "lieu_die"):
                courant = self.lieu(courant, s.split("_")[1])
            sauts.append({"saut": s, "resultat": courant if isinstance(courant, float) else self._nom(courant)})
            if courant is None:
                return None, f"saut vide : {s}"
        return courant, ""

    def _repondre(self, ql: str, sauts: list[dict]):
        # ── les comparaisons : « …, A or B » ──
        # « which film came out first, A or B » (la virgule sépare la tête des deux entités) ; « who was born first out of A and B »
        m = re.match(rf"^(.*?),\s+{ENTITE}\s+or\s+(.+)$", ql) or re.match(rf"^(.*?)\s+(?:out of|between)\s+{ENTITE}\s+and\s+(.+)$", ql)
        if m:
            tete, a, b = m.group(1).strip(" ,"), m.group(2), m.group(3)
            chaine, cle, sens = None, None, None
            if re.search(rf"which {FILM} (?:was released|came out)", tete):
                chaine, cle = [], "publication"
            elif re.search(rf"which {FILM} (?:has the|whose) director", tete):
                chaine = ["director"]
                cle = "mort" if "die" in tete else "naissance"
            elif re.search(r"^who (?:was born|is older|is younger|lived longer|died)", tete):
                chaine, cle = [], ("mort" if "died" in tete else "naissance")
            if chaine is None or cle is None:
                return None
            # le sens : « first / earlier / older » → la plus petite date ; « later / more recently / younger » → la plus grande
            if re.search(r"first|earlier|older|longer", tete):
                sens = "min"
            if re.search(r"later|more recently|younger", tete):
                sens = "max"
            if "younger" in tete or "older" in tete:   # plus jeune = né plus tard
                sens = "max" if "younger" in tete else "min"
            if sens is None:
                return None
            if "lived longer" in tete:
                va = self._duree(a, sauts)
                vb = self._duree(b, sauts)
            else:
                va, ra = self._chaine(a, chaine + [cle], sauts)
                vb, rb = self._chaine(b, chaine + [cle], sauts)
            if va is None or vb is None:
                return None, "saut vide : comparaison"
            if va == vb:
                return None, "égalité"
            gagnant = a if ((va < vb) == (sens == "min")) else b
            return gagnant.strip(), ""
        # ── les compositions ──
        chaine: list[str] = []
        reste = ql
        for motif, saut in ((rf"^(?:who is|who was) the director of {FILM} (.+)$", "director"),
                            (rf"^who directed (?:the )?{FILM} (.+)$", "director")):
            m = re.match(motif, reste)
            if m:
                return self._fin(m.group(1), ["director"], sauts, nom=True)
        # « where was the director of film X born », « what is the place of birth of the director of film X », « when did X's father die »…
        m = re.match(rf"^(?:where|when|what is the (?:place|date) of (?:birth|death) of|what nationality is|which country) (?:was |did |is )?(.+?)(?: born| die| from|$)", reste)
        if m:
            sujet = m.group(1)
            if "nationality" in ql or "country" in ql:
                return None
            evenement = "bear" if ("born" in ql or "birth" in ql) else "die"
            sujet = re.sub(r"^the (?:place|date) of (?:birth|death) of ", "", sujet)
            chaine, texte = self._decomposer(sujet)
            if texte is None:
                return None
            if ql.startswith("when") or "date of" in ql:
                v, r = self._chaine(texte, chaine + ["naissance" if evenement == "bear" else "mort"], sauts)
                return (self._date_texte(v), r) if v is not None else (None, r)
            v, r = self._chaine(texte, chaine + [f"lieu_{evenement}"], sauts)
            return (self._nom(v), r) if v is not None else (None, r)
        m = re.match(r"^who is (?:the )?(.+)$", reste)
        if m:
            chaine, texte = self._decomposer(m.group(1))
            if texte is None or not chaine:
                return None
            return self._fin(texte, chaine, sauts, nom=True)
        return None

    def _decomposer(self, sujet: str) -> tuple[list[str], str | None]:
        """« mother of the director of film X » → (["director", "mother"], "X") ; « X's father » → (["father"], "X") ;
        « the director of film X » → (["director"], "X") ; « X » → ([], "X")."""
        chaine: list[str] = []
        s = sujet.strip()
        while True:
            m = re.match(rf"^(?:the )?(director|father|mother|spouse|paternal grandfather|maternal grandfather) of (?:the )?(?:{FILM} )?(.+)$", s)
            if m:
                chaine.insert(0, m.group(1))
                s = m.group(2)
                continue
            m = re.match(r"^(.+?)'s (director|father|mother|spouse|paternal grandfather|maternal grandfather)$", s)
            if m:
                chaine.insert(0, m.group(2))
                s = m.group(1)
                continue
            break
        resolu = []
        for c in chaine:
            if c == "paternal grandfather":
                resolu += ["father", "father"]
            elif c == "maternal grandfather":
                resolu += ["mother", "father"]
            elif c == "spouse":
                return [], None
            else:
                resolu.append(c)
        return resolu, s

    def _fin(self, texte: str, chaine: list[str], sauts: list[dict], nom: bool):
        v, r = self._chaine(texte, chaine, sauts)
        return (self._nom(v) if nom else v, r) if v is not None else (None, r)

    def _duree(self, texte: str, sauts: list[dict]) -> float | None:
        n, _ = self._chaine(texte, ["naissance"], sauts)
        m, _ = self._chaine(texte, ["mort"], sauts)
        return None if n is None or m is None else m - n


def meme_reponse(obtenu: str | None, attendu: str) -> bool:
    if obtenu is None:
        return False
    da, do = analyser_date_texte(attendu), analyser_date_texte(obtenu)
    if da and do:
        return valeur_de_date(da)[:4] == valeur_de_date(do)[:4] and (valeur_de_date(da) == valeur_de_date(do) or "00" in valeur_de_date(da)[4:] or "00" in valeur_de_date(do)[4:])
    return normaliser(obtenu) == normaliser(attendu)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, default=None)
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    import takalaya

    base = takalaya.Takalaya.load(str(args.base))
    rep = RepondeurCompose(base)
    if args.question:
        print(json.dumps(rep.repondre(args.question), ensure_ascii=False, indent=2))
        return
    t0 = time.time()
    questions = json.load(open(args.jeu, encoding="utf-8"))
    if args.limite:
        questions = questions[: args.limite]
    par_type: dict[str, Counter] = {}
    raisons: Counter = Counter()
    sortie = Path(str(args.jeu) + f".compose.{args.base.stem}.jsonl")
    justes = 0
    with open(sortie, "w", encoding="utf-8") as f:
        for q in questions:
            r = rep.repondre(q["question"])
            juste = meme_reponse(r["reponse"], q["answer"])
            justes += juste
            c = par_type.setdefault(q["type"], Counter())
            c["total"] += 1
            c["justes"] += juste
            c["reconnues"] += r["raison"] != "gabarit inconnu"
            if not juste:
                raisons[r["raison"] or "réponse fausse"] += 1
            f.write(json.dumps({**r, "attendu": q["answer"], "type": q["type"], "juste": juste}, ensure_ascii=False) + "\n")
    n = len(questions)
    print(f"{n:,} questions · exact match {justes / n:.1%} ({justes}) · {time.time() - t0:.0f} s → {sortie}")
    for t, c in par_type.items():
        print(f"  {t:<20} {c['justes']:>5} / {c['total']:<6} exacts · gabarit reconnu {c['reconnues'] / c['total']:.0%}")
    for r, nb in raisons.most_common(8):
        print(f"  {nb:>6}  {r}")


if __name__ == "__main__":
    main()
