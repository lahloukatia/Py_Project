"""Outils communs aux tests automatiques.

Lancer tous les tests, depuis la racine du projet :

    python3 -m unittest discover -s src/tests-auto -v

Les tests utilisent deux petits fichiers audio synthétiques (data/sample.mp3 et data/sample.flac,
une note d'une seconde, sans droit d'auteur). Chaque test travaille sur une COPIE dans un
dossier temporaire : les fichiers du dépôt ne sont jamais modifiés.
"""
import base64
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
DATA = os.path.join(HERE, "data")
SAMPLE_MP3 = os.path.join(DATA, "sample.mp3")
SAMPLE_FLAC = os.path.join(DATA, "sample.flac")

# Les paquets du projet (library, cli, gui) sont dans src/ : on le rend importable.
for _p in (SRC, os.path.join(SRC, "cli"), os.path.join(SRC, "gui")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Petites images valides (4x4 pixels) : JPEG orange et PNG bleu
JPEG_BYTES = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAEAAQDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwCOiiivmj7A/9k=")
PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAAFUlEQVR4XmM0SjnBAANMcBYDAx4OAETKAWbppedTAAAAAElFTkSuQmCC")


def copy_sample(folder, kind="mp3", name=None):
    """Copie sample.mp3 ou sample.flac dans folder (sous le nom name) et renvoie le chemin."""
    source = SAMPLE_MP3 if kind == "mp3" else SAMPLE_FLAC
    target = os.path.join(folder, name or os.path.basename(source))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(source, target)
    return target


def write_text(path, text="ceci n'est pas de la musique"):
    """Crée un fichier texte (utile pour fabriquer un faux MP3 ou FLAC)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def embed_cover(path, data, picture_type=3):
    """Intègre une image de pochette dans un MP3 (APIC) ou un FLAC (image intégrée)."""
    mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
    if path.lower().endswith(".mp3"):
        from mutagen.id3 import APIC, ID3, ID3NoHeaderError
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        tags.add(APIC(encoding=3, mime=mime, type=picture_type, desc="cover", data=data))
        tags.save(path)
    else:
        from mutagen.flac import FLAC, Picture
        audio = FLAC(path)
        picture = Picture()
        picture.data, picture.type, picture.mime = data, picture_type, mime
        audio.add_picture(picture)
        audio.save()


def remove_all_tags(path):
    """Supprime tous les tags d'un MP3 (pour tester un fichier sans aucun tag)."""
    from mutagen.id3 import ID3
    ID3(path).delete(path)
