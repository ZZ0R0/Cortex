"""Le banc, la couverture et `compose` sur plusieurs cœurs rendent la même chose, dans le même ordre, que la boucle unique (second audit
d'optimisation §1.7). Les tests remplacent la base par de petits objets qui répondent selon la question : ce qui est vérifié, c'est le
découpage en tranches, l'ordre de relecture et l'héritage par `fork`."""

import multiprocessing as mp
import os

import pytest

from cortex import execution
from intellect import compose
from mesures import banc_extracteur, couverture

pytestmark = pytest.mark.skipif("fork" not in mp.get_all_start_methods(), reason="sans fork, la boucle unique est employée")


def _questions(n: int) -> list[dict]:
    return [{"question": f"q{i}", "answer": f"r{i}", "type": "compositional", "context": [[f"titre {i}", ["phrase"]]],
             "evidences": [[f"s{i}", "director", f"o{i}"]] + ([[f"o{i}", "date of birth", f"d{i}"]] if i % 3 == 0 else [])}
            for i in range(n)]


class _BancFactice:
    def verdict(self, q, sujet, relation, objet, valeurs_vraies=None):
        # le pid prouve que le calcul a bien eu lieu dans un ouvrier ; il n'entre pas dans la comparaison
        return {"sujet": sujet, "relation": relation, "objet": objet, "verdict": "écrit juste" if hash(sujet) % 2 else "non écrit",
                "pid": os.getpid()}


def test_banc_meme_ordre(monkeypatch):
    monkeypatch.setattr(banc_extracteur, "QUESTIONS_PAR_TRANCHE", 7)
    questions = _questions(100)
    seul = list(banc_extracteur.verdicts_en_parallele(_BancFactice(), questions, 1))
    plusieurs = list(banc_extracteur.verdicts_en_parallele(_BancFactice(), questions, 4))
    sans_pid = lambda liste: [(q, f, r, {k: v for k, v in d.items() if k != "pid"}) for q, f, r, d in liste]
    assert sans_pid(seul) == sans_pid(plusieurs)
    assert [(q, f) for q, f, _, _ in plusieurs] == [(q, f) for q in range(100) for f in range(1 + (q % 3 == 0))]
    assert {d["pid"] for *_, d in plusieurs} != {os.getpid()}


class _RepondeurFactice:
    base = None
    titres_contexte: list = []
    question_en_cours = None

    def repondre(self, question):
        # la réponse dépend des titres posés avant l'appel : vérifie que l'état par question suit la question
        return {"reponse": self.titres_contexte[0].replace("titre ", "r"), "raison": "", "question": question}


def test_compose_meme_ordre(monkeypatch):
    monkeypatch.setattr(compose, "QUESTIONS_PAR_TRANCHE", 7)
    questions = _questions(100)
    seul = compose.repondre_aux_questions(_RepondeurFactice(), questions, 0, 100)
    assert all(juste for _, juste in seul)
    # `reponses_en_parallele` lit d'abord le cache des lemmes du résolveur : le factice n'en a pas, on lui en donne un vide
    rep = _RepondeurFactice()
    rep.resolveur = type("R", (), {"prechauffer": lambda self, textes: 0})()
    assert list(compose.reponses_en_parallele(rep, questions, 4)) == seul


class _ResolveurFactice:
    def resoudre_dans_le_contexte(self, texte, titres, question):
        return ([int(texte[1:])], "") if not texte.startswith("d") else ([], "valeur numérique")

    def resoudre(self, texte):
        return [int(texte[1:])] if texte[1:].isdigit() else [], ""


class _CheminsFactices:
    def relies(self, a, b, sauts):
        return 1 if a[0] % 2 else -1

    def voisinage(self, departs, sauts):
        return {d for d in departs if d % 5}


def test_couverture_meme_ordre(monkeypatch):
    monkeypatch.setattr(couverture, "QUESTIONS_PAR_TRANCHE", 7)
    questions = _questions(100)
    seul = couverture.couverture_des_questions(_ResolveurFactice(), _CheminsFactices(), questions, 0, 100, 2)
    assert list(couverture.couverture_en_parallele(_ResolveurFactice(), _CheminsFactices(), questions, 2, 4)) == seul
    assert seul[1][0][0][3] is True and seul[0][0][0][3] is False and seul[0][0][1][4] == "valeur numérique"


def _pid_et_fils(_):
    return os.getpid(), os.environ.get("OPENBLAS_NUM_THREADS")


def test_pool_fork_un_fil_et_ordre():
    with execution.pool_fork(3) as pool:
        resultats = list(pool.imap(_pid_et_fils, range(20)))
    assert all(fils == "1" for _, fils in resultats)
    assert os.getpid() not in {pid for pid, _ in resultats}
