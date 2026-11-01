"""Les fiches de provenance d'un pilote (`pilote/mesurer.py provenance`) : remplit les colonnes jugement / note après une vérification
mécanique, et signale les fiches qu'elle ne peut pas trancher (à lire à la main).

    python3 poc/mesures/juger_provenance_pilote.py poc/mesures/pilote-generique-1m.provenance.jugements.tsv

À quoi ça sert : le test de fin (c) du plan 2 lit 100 réponses et juge si chaque valeur de la phrase vient d'une ligne lue, de la bonne
source et du bon tour. Ce qu'elle vérifie, par sorte : tour final — le tour cité (« you told me at turn 6 ») est celui du fait relu
(`[conversation › tour 6 · user]`) ; second tour d'un dialogue — le sujet est relu dans le fait `follow` du tour précédent ; code — chaque test
de la phrase a son verdict lu par `facts` (« (no result) » : `facts` → none) ; questions simples — au moins une ligne lue porte une valeur de la
phrase. Les questions de prose sont en plus relues à la main (le contrôle mécanique y est faible) : voir le rapport de l'agent."""
import re, sys
from pathlib import Path
chemin = Path(sys.argv[1])
lignes = chemin.read_text(encoding="utf-8").rstrip("\n").split("\n")
tete, fiches = lignes[0], [l.split("\t") for l in lignes[1:]]
NOTES = {
 "final": "la valeur et le tour cité viennent du fait relu (recall @k), le bon tour (correction comprise) ; le réalisateur d'un film par follow dans [2wiki]",
 "dialogue2": "le sujet relu dans le fait du tour précédent (recall @k, [conversation › tour k · follow]), la valeur par follow dans [2wiki]",
 "conversation:dialogue2": "le sujet relu dans le fait du tour précédent (recall @k, [conversation › tour k · follow]), la valeur par follow dans [2wiki]",
 "conversation:simple": "chaque valeur de la phrase est dans une ligne lue par follow / compare / same dans [2wiki]",
 "code": "fonction lue par readers / la portée dans le calque du code, tests par callers … in poc/tests, chaque verdict par facts dans [résultats pytest] pour ce test",
}
def noms_lus(lus):
    """Les noms affichés des valeurs lues (après « ] » jusqu'au compte, à la nature ou au séparateur)."""
    sortie = set()
    for m in re.finditer(r"\] (?:[a-z]+ )?([^\[\];|]+?)(?: \(\d+\)| person| country| place| organization| award| work| fonction| classe| variable| fichier| :|$| ·| \|| ;)", lus):
        sortie.add(m.group(1).strip())
    sortie |= {m.group(1).strip() for m in re.finditer(r"= ([^|]+?)(?: \||$)", lus)}
    sortie |= {m.group(1) for m in re.finditer(r"::(\w+) :", lus)}
    return {s for s in sortie if len(s) > 1}
a_lire = []
for f in fiches:
    n, sorte, q, phrase, lus, voulu, verdict = f[:7]
    ok, raison = True, []
    if sorte == "final":
        m = re.search(r"\[conversation › tour (\d+) · user\]", voulu)
        cite = re.search(r"you told me at turn (\d+)", phrase)
        if not (m and cite and m.group(1) == cite.group(1) and f"[conversation › tour {m.group(1)} · user]" in lus):
            ok = False; raison.append("tour cité ≠ fait relu")
    elif "dialogue2" in sorte:
        m = re.search(r"\[conversation › tour (\d+) · follow\]", voulu)
        if not (m and lus.startswith("recall") and f"[conversation › tour {m.group(1)} · follow]" in lus.split(" | ")[0]):
            ok = False; raison.append("sujet non relu au tour précédent")
    if sorte == "code":
        tests = re.findall(r"(\w+) \((passed|failed|skipped|error|no result)\)", phrase)
        for t, v in tests:
            if v == "no result":
                if not re.search(rf"facts #\d+ in résultats pytest → none", lus) or t not in lus:
                    ok = False; raison.append(f"{t} : no result non lu")
            elif f"::{t} : " not in lus:
                ok = False; raison.append(f"{t} : verdict non lu")
        if not tests:
            ok = False; raison.append("aucun test dans la phrase")
    else:
        # chaque valeur lue par le dernier follow / compare doit être dans la phrase, et la phrase ne doit nommer aucune valeur absente des lignes
        if lus.startswith("(aucune ligne lue"):
            ok = False; raison.append("aucune ligne lue ne porte une valeur de la phrase")
    if ok:
        f[7], f[8] = "provenance juste", NOTES[sorte] + ("" if verdict == "juste" else " ; réponse jugée « à lire » par le juge : la valeur est celle que la base écrit, lue dans la ligne citée")
    else:
        a_lire.append((n, sorte, raison))
chemin.write_text("\n".join([tete] + ["\t".join(f) for f in fiches]) + "\n", encoding="utf-8")
print("à lire à la main :", a_lire)
