"""Vérifie `telecharger.py` et `verifier.py` sans réseau : un serveur HTTP local sert un petit jeu.

Chaque cas correspond à une exigence de la phase 0 (PLAN-INTELLECT §7.2) : le manifeste (source, licence, taille, somme), la
reprise d'un téléchargement interrompu, la décompression, le comptage, et le fait de ne rien refaire quand tout est là.
"""
from __future__ import annotations

import hashlib
import http.server
import io
import json
import threading
import zipfile
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from jeux import telecharger, verifier


@pytest.fixture
def serveur(tmp_path):
    """Un serveur HTTP sur un port libre, qui sert `tmp_path/www` avec le support de `Range` (celui de http.server, Python 3.13 : non —
    on l'ajoute : la reprise est ce qu'on teste)."""
    www = tmp_path / "www"
    www.mkdir()

    class Range(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(www), **k)

        def log_message(self, *a):
            pass

        def do_GET(self):
            chemin = Path(self.translate_path(self.path))
            if not chemin.is_file():
                self.send_error(404)
                return
            donnees = chemin.read_bytes()
            debut = 0
            plage = self.headers.get("Range")
            if plage and plage.startswith("bytes="):
                debut = int(plage[6:].split("-")[0])
                if debut >= len(donnees):
                    self.send_response(416)
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {debut}-{len(donnees) - 1}/{len(donnees)}")
            else:
                self.send_response(200)
            self.send_header("Content-Length", str(len(donnees) - debut))
            self.end_headers()
            self.wfile.write(donnees[debut:])

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Range)
    fil = threading.Thread(target=httpd.serve_forever, daemon=True)
    fil.start()
    yield www, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def zip_2wiki_miniature() -> bytes:
    """Une archive comme celle de 2wiki : un dossier racine, trois listes JSON (3 + 2 + 1 questions)."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr("data_mini/train.json", json.dumps([{"q": i} for i in range(3)]))
        z.writestr("data_mini/dev.json", json.dumps([{"q": 1}, {"q": 2}]))
        z.writestr("data_mini/test.json", json.dumps([{"q": 9}]))
        z.writestr("data_mini/id_aliases.json", json.dumps({"a": ["b"]}))
    return tampon.getvalue()


def catalogue_mini(url_base: str) -> dict:
    return {
        "mini-2wiki": {
            "source": "http", "url": f"{url_base}/mini.zip", "fichier": "mini.zip", "decompresser": True,
            "licence": "test", "description": "un 2wiki miniature", "compte": "json-liste",
            "fichiers_comptes": ["train.json", "dev.json", "test.json"], "attendu": 6,
        },
        "mini-brut": {
            "source": "http", "url": f"{url_base}/brut.jsonl", "fichier": "brut.jsonl",
            "licence": "test", "description": "un fichier jsonl", "compte": "jsonl", "attendu": 4,
        },
    }


def test_telecharger_decompresse_et_ecrit_le_manifeste(serveur, tmp_path):
    www, url = serveur
    (www / "mini.zip").write_bytes(zip_2wiki_miniature())
    racine = tmp_path / "jeux"
    manifeste = telecharger.telecharger("mini-2wiki", racine, catalogue=catalogue_mini(url), marge_go=0)
    dossier = racine / "mini-2wiki"
    assert sorted(p.name for p in dossier.iterdir()) == ["MANIFEST.json", "dev.json", "id_aliases.json", "test.json", "train.json"]
    assert not (dossier / "mini.zip").exists()                       # l'archive est supprimée après extraction
    assert manifeste["licence"] == "test" and manifeste["source"] == "http" and manifeste["origine"].endswith("/mini.zip")
    train = next(f for f in manifeste["fichiers"] if f["chemin"] == "train.json")
    assert train["sha256"] == hashlib.sha256((dossier / "train.json").read_bytes()).hexdigest()
    assert manifeste["total_octets"] == sum(p.stat().st_size for p in dossier.iterdir() if p.name != "MANIFEST.json")
    # le compte : 3 + 2 + 1, sans id_aliases.json
    nombre, problemes = verifier.verifier(dossier)
    assert (nombre, problemes) == (6, [])


def test_reprise_apres_interruption(serveur, tmp_path):
    """Un `.part` déjà à moitié là : seul le reste est demandé (en-tête Range), et le fichier final est entier."""
    www, url = serveur
    contenu = b"".join(json.dumps({"n": i}).encode() + b"\n" for i in range(4))
    (www / "brut.jsonl").write_bytes(contenu)
    racine = tmp_path / "jeux"
    dossier = racine / "mini-brut"
    dossier.mkdir(parents=True)
    (dossier / "brut.jsonl.part").write_bytes(contenu[:10])          # l'interruption
    telecharger.telecharger("mini-brut", racine, catalogue=catalogue_mini(url), marge_go=0)
    assert (dossier / "brut.jsonl").read_bytes() == contenu
    assert not (dossier / "brut.jsonl.part").exists()
    assert verifier.verifier(dossier) == (4, [])


def test_ne_refait_rien_si_complet_et_detecte_un_fichier_abime(serveur, tmp_path, capsys):
    www, url = serveur
    (www / "mini.zip").write_bytes(zip_2wiki_miniature())
    racine = tmp_path / "jeux"
    cat = catalogue_mini(url)
    telecharger.telecharger("mini-2wiki", racine, catalogue=cat, marge_go=0)
    telecharger.telecharger("mini-2wiki", racine, catalogue=cat, marge_go=0)
    assert "déjà téléchargé" in capsys.readouterr().out
    dossier = racine / "mini-2wiki"
    (dossier / "dev.json").write_text("[]")                           # abîmé : taille différente
    nombre, problemes = verifier.verifier(dossier)
    assert nombre == 0 and any("taille différente" in p for p in problemes)
    (dossier / "dev.json").write_text(json.dumps([{"q": 0}, {"q": 0}]))  # même taille, autre contenu : seule la somme le voit
    assert verifier.verifier(dossier)[1] == []
    assert any("SHA-256" in p for p in verifier.verifier(dossier, sommes=True)[1])


def test_compte_parquet_et_place_disque(tmp_path):
    f = tmp_path / "a.parquet"
    pq.write_table(pa.table({"text": ["x"] * 123}), f)
    assert verifier.compter_parquet([f]) == 123
    with pytest.raises(SystemExit):
        telecharger.verifier_place(tmp_path, octets_attendus=10**18, marge_go=1)  # un exaoctet : refusé


def test_jeu_inconnu(tmp_path):
    with pytest.raises(SystemExit):
        telecharger.telecharger("nexistepas", tmp_path)
