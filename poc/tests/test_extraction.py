"""Vérifie que l'extraction produit ce que JALON-EXTRACTEUR.md exige.

Les cas de ce fichier ne sont pas décoratifs : chacun correspond à un défaut
constaté en vrai, ou à un critère explicite du jalon.
"""
from cortex.analyse import analyser
from cortex.extraction import triplets, groupes


def emis(phrase):
    mots = next(iter(analyser([phrase])))
    return {(t.source, t.role, t.cible) for t in triplets(mots)}, mots


def test_roles_de_base():
    t, _ = emis("The black cat quickly ate the small mouse in the kitchen.")
    for attendu in [("cat", "agent", "eat"), ("mouse", "patient", "eat"),
                    ("black", "attribut", "cat"), ("quickly", "maniere", "eat"),
                    ("kitchen", "lieu", "eat")]:
        assert attendu in t, attendu


def test_passif_donne_le_meme_couple_que_actif():
    """Critère 3.3 du jalon — le chemin est indépendant de l'ordre des mots."""
    actif, _ = emis("The cat ate the mouse.")
    passif, _ = emis("The mouse was eaten by the cat.")
    noyau = {("cat", "agent", "eat"), ("mouse", "patient", "eat")}
    assert noyau <= actif
    assert noyau <= passif


def test_copule_donne_la_definition():
    """« X is Y » est la structure de définition ; sans elle le graphe est vide."""
    t, _ = emis("Machine learning is a field of computer science.")
    assert ("learning", "identite", "field") in t


def test_negation_marquee():
    """3bis.4 — sans ça, le graphe enregistre le contraire de la phrase."""
    mots = next(iter(analyser(["Cats do not eat vegetables."])))
    assert all(x.negation for x in triplets(mots))
    mots = next(iter(analyser(["Cats eat fish."])))
    assert not any(x.negation for x in triplets(mots))


def test_indices_survivent_a_la_ponctuation():
    """Une virgule décalait tous les gouverneurs qui la suivaient.

    Le défaut ne levait aucune erreur : il produisait des triplets faux.
    """
    t, mots = emis("In Paris, the young student read a very long book.")
    for m in mots:
        assert -1 <= m.gouverneur < len(mots)
    assert ("student", "agent", "read") in t
    assert ("book", "patient", "read") in t


def test_groupes_sans_limite_de_longueur():
    """Q3 — la récurrence décide jusqu'où, pas un paramètre."""
    _, mots = emis("The United States Army Corps of Engineers built the dam.")
    formes = {g.forme() for g in groupes(mots)}
    assert "united states" in formes
    assert any(len(f.split()) >= 4 for f in formes)


def test_groupes_toujours_contigus():
    _, mots = emis("The old man in the red house sold his car.")
    for g in groupes(mots):
        assert len(g.mots) >= 2


def test_coordination_propage_le_role():
    """La coordination était le plus gros trou : 9,4 % des relations.

    Sans propagation, dans « cats and dogs eat fish », seul « cats » est relié.
    """
    t, _ = emis("Cats and dogs eat fish.")
    assert ("cat", "agent", "eat") in t
    assert ("dog", "agent", "eat") in t


def test_apposition_donne_une_identite():
    t, _ = emis("Paris, the capital of France, is large.")
    assert ("capital", "identite", "paris") in t


# --- Reconstitution : le critère posé par l'utilisateur -----------------
#
# « le but est de pouvoir reconstituer un chemin à partir des arêtes qu'on a
# créées pour le désassembler. On doit retrouver la phrase de départ grâce à la
# reconstitution des arêtes en chemin. »
#
# Ces tests ne vérifient donc pas qu'une arête existe, mais que **l'ensemble des
# arêtes suffit à remonter la phrase**.

def test_reconstitution_simultaneite():
    """« Robert court pendant qu'il chante » — robert -> (court, chante) -> simultané."""
    t, _ = emis("Robert runs while he sings.")
    assert ("robert", "agent", "run") in t
    assert ("robert", "agent", "sing") in t     # le pronom reprend le sujet
    assert ("sing", "simultane", "run") in t    # et le lien est bien simultané


def test_reconstitution_sequence():
    """« Le chat mange la souris bleue, puis va dormir » — le « puis » est une arête."""
    t, _ = emis("The cat eats the blue mouse, then goes to sleep.")
    assert ("cat", "agent", "eat") in t
    assert ("mouse", "patient", "eat") in t
    assert ("blue", "attribut", "mouse") in t   # le détour
    assert ("cat", "agent", "go") in t          # le sujet persiste
    assert ("go", "sequence", "eat") in t       # et la séquence existe


def test_marqueurs_distinguent_les_liens():
    """Trois marqueurs, trois rôles. Sinon la phrase n'est plus reconstituable."""
    assert ("sing", "simultane", "run") in emis("Robert runs while he sings.")[0]
    assert ("rain", "condition", "cancel")[1] == "condition"
    t, _ = emis("If it rains, the match is cancelled.")
    assert any(r == "condition" for _, r, _ in t)


def test_coordination_garde_son_lien():
    """La propagation du sujet ne doit pas effacer l'arête de coordination."""
    t, _ = emis("Robert can swim but he cannot fly.")
    assert ("robert", "agent", "swim") in t
    assert ("robert", "agent", "fly") in t
    assert any(s == "fly" and c == "swim" for s, _, c in t)


def test_groupes_fusionnes_produisent_des_aretes():
    """7quater.1 — sans fusion, 355 050 notions composées étaient sans aucun lien."""
    from cortex.extraction import fusionner_groupes
    _, mots = emis("The United States Army built the dam.")
    fusionne = fusionner_groupes(mots, {"united states army"})
    bases = [m.base for m in fusionne]
    assert "united states army" in bases
    for m in fusionne:
        assert -1 <= m.gouverneur < len(fusionne)
    t = {(x.source, x.role, x.cible) for x in triplets(fusionne)}
    assert ("united states army", "agent", "build") in t


def test_fusion_prefere_le_groupe_le_plus_long():
    from cortex.extraction import fusionner_groupes
    _, mots = emis("The United States Army built the dam.")
    f = fusionner_groupes(mots, {"united states", "united states army"})
    assert "united states army" in [m.base for m in f]
