"""Le tokeniseur du pilote : un BPE au niveau de l'octet, petit (6 000 entrées), qui découpe la ponctuation à part.

À quoi ça sert : le pilote ne lit des jetons que pour trois choses — la question, les noms des nœuds et des relations (moyennés en un
vecteur par élément), et les mots de la phrase finale qui ne sont pas des noms recopiés. Les ids des nœuds ne sont jamais des jetons. La
ponctuation isolée garantit qu'un morceau de la question désigné par un intervalle de jetons se relit exactement : « Move (1970 Film)? »
se découpe en « ĠMove », « Ġ(», « 1970 », « ĠFilm », « ) », « ? », donc l'intervalle [ĠMove … )] se relit « Move (1970 Film) ».

Exemple : `tok = apprendre(textes)` ; `tok.encode("Who directed Blind Shaft?").ids` ; `tok.decode(ids)` rend le texte à l'identique.
"""

from __future__ import annotations

from pathlib import Path

SPECIAUX = ["<pad>", "</say>"]
PAD, FIN = 0, 1
TAILLE = 6000


def apprendre(textes, chemin: Path | None = None, taille: int = TAILLE):
    """Apprend le BPE sur un itérable de textes ; l'écrit en JSON si `chemin`."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    tok = Tokenizer(models.BPE(unk_token=None))
    tok.pre_tokenizer = pre_tokenizers.Sequence([pre_tokenizers.Punctuation(behavior="isolated"),
                                                 pre_tokenizers.ByteLevel(add_prefix_space=False)])
    tok.decoder = decoders.ByteLevel()
    entraineur = trainers.BpeTrainer(vocab_size=taille, special_tokens=SPECIAUX, min_frequency=2,
                                     initial_alphabet=pre_tokenizers.ByteLevel.alphabet())
    tok.train_from_iterator(textes, entraineur)
    if chemin is not None:
        Path(chemin).parent.mkdir(parents=True, exist_ok=True)
        tok.save(str(chemin))
    return tok


def charger(chemin: Path):
    from tokenizers import Tokenizer
    return Tokenizer.from_file(str(chemin))
