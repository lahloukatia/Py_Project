"""Régénère les petits fichiers audio de test de src/tests-auto/data (nécessite ffmpeg).

Ce sont des sons synthétiques (une note pure d'une seconde) : aucun droit d'auteur, et très légers.
Les fichiers générés sont déjà dans le dépôt : ce script ne sert que si on veut les refaire.

    python3 make_fixtures.py
"""
import os
import subprocess

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
TAGS = {
    "title": "Titre Test", "artist": "Artiste Test", "album": "Album Test",
    "album_artist": "Artiste Album Test", "date": "2020", "genre": "Rock", "track": "3/12",
}


def make(name, codec_args):
    os.makedirs(DATA, exist_ok=True)
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
    cmd += codec_args
    for key, value in TAGS.items():
        cmd += ["-metadata", f"{key}={value}"]
    cmd.append(os.path.join(DATA, name))
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    make("sample.mp3", ["-ar", "22050", "-ac", "1", "-b:a", "32k"])
    make("sample.flac", ["-ar", "8000", "-ac", "1"])
    print("Fichiers de test générés dans", DATA)
