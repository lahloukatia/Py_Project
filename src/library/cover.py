"""Pochette (image de couverture) d'un album : extraction, enregistrement, téléchargement.

Le sujet demande, en mode graphique :
    1. d'extraire la pochette contenue dans le fichier MP3/FLAC, de l'afficher et de
       l'enregistrer dans le dossier de l'album ;
    2. si le fichier n'en contient pas : de la télécharger sur Internet, de l'afficher,
       de la faire valider par l'utilisateur, puis de l'enregistrer dans le dossier de l'album.

Ce module contient la partie « logique » (sans interface) : l'affichage et la validation
par l'utilisateur sont faits par la GUI, qui appelle ces fonctions.

Dépendance : mutagen  (pip install mutagen)
"""
from __future__ import annotations

import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

from mutagen.flac import FLAC
from mutagen.id3 import ID3, ID3NoHeaderError

USER_AGENT = "L3I-PythonProjet/1.0 (CY Cergy Paris Universite, projet etudiant)"
COVER_BASENAME = "cover"                      # le fichier enregistré s'appelle cover.jpg ou cover.png
KNOWN_COVER_NAMES = ("cover", "folder", "front", "album")   # noms usuels déjà présents dans un dossier
MAX_DOWNLOAD_BYTES = 10 * 1024 * 1024         # on refuse une « image » de plus de 10 Mo
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png")


class CoverError(Exception):
    """Erreur liée à la pochette (fichier illisible, image invalide, réseau, écriture impossible)."""


@dataclass
class Cover:
    """Une image de pochette : ses octets, son type MIME et son extension (".jpg" ou ".png")."""
    data: bytes
    mime: str
    extension: str


def detect_image_type(data: bytes) -> Optional[tuple[str, str]]:
    """Reconnaît une image JPEG ou PNG d'après ses premiers octets.

    Renvoie (type MIME, extension) ou None si ce n'est ni un JPEG ni un PNG.
    On ne se fie pas au nom ou à l'en-tête HTTP : une page d'erreur HTML renvoyée à la place
    de l'image serait sinon enregistrée comme « pochette ».
    """
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", ".png"
    return None


def _make_cover(data: bytes) -> Cover:
    """Construit un Cover après avoir vérifié que les octets forment bien un JPEG ou un PNG."""
    kind = detect_image_type(data)
    if kind is None:
        raise CoverError("Ce n'est pas une image JPEG ou PNG valide")
    return Cover(data=data, mime=kind[0], extension=kind[1])


def extract_cover(path: str) -> Optional[Cover]:
    """Extrait la pochette intégrée dans un fichier MP3 (tag APIC) ou FLAC (image intégrée).

    Renvoie None si le fichier n'a pas de pochette exploitable.
    Lève CoverError si le fichier est introuvable, de format non géré ou illisible.
    """
    if not os.path.isfile(path):
        raise CoverError(f"Fichier introuvable : {path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".mp3":
            try:
                tags = ID3(path)
            except ID3NoHeaderError:
                return None                      # MP3 sans aucun tag
            frames = tags.getall("APIC")
            candidates = [f.data for f in frames]
            # on préfère l'image « face avant » (type 3) si le fichier en contient plusieurs
            front = [f.data for f in frames if f.type == 3]
            candidates = front + [d for d in candidates if d not in front]
        elif ext == ".flac":
            pictures = FLAC(path).pictures
            front = [p.data for p in pictures if p.type == 3]
            candidates = front + [p.data for p in pictures if p.data not in front]
        else:
            raise CoverError(f"Format non supporté (MP3 ou FLAC attendu) : {path}")
    except CoverError:
        raise
    except Exception as exc:                     # mutagen lève plusieurs types d'erreurs
        raise CoverError(f"Lecture impossible de {path} : {exc}") from exc

    for data in candidates:
        if detect_image_type(data) is not None:
            return _make_cover(data)
    return None


def find_saved_cover(folder: str) -> Optional[str]:
    """Cherche dans le dossier d'un album une pochette déjà enregistrée (cover.jpg, folder.png...).

    Renvoie son chemin, ou None.
    """
    if not os.path.isdir(folder):
        return None
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return None
    for wanted in KNOWN_COVER_NAMES:
        for name in names:
            base, ext = os.path.splitext(name)
            if base.lower() == wanted and ext.lower() in IMAGE_EXTENSIONS:
                full = os.path.join(folder, name)
                if os.path.isfile(full):
                    return full
    return None


def save_cover(cover: Cover, folder: str, overwrite: bool = False) -> str:
    """Enregistre la pochette dans le dossier de l'album sous le nom cover.jpg ou cover.png.

    Si une pochette existe déjà, elle n'est pas écrasée (sauf overwrite=True) : la fonction
    renvoie alors le chemin de l'existante. Renvoie le chemin du fichier de pochette.
    Lève CoverError si le dossier n'existe pas ou n'est pas accessible en écriture.
    """
    if not os.path.isdir(folder):
        raise CoverError(f"Dossier introuvable : {folder}")
    existing = find_saved_cover(folder)
    if existing and not overwrite:
        return existing
    target = os.path.join(folder, COVER_BASENAME + cover.extension)
    try:
        with open(target, "wb") as handle:
            handle.write(cover.data)
    except OSError as exc:
        raise CoverError(f"Impossible d'écrire la pochette dans {folder} : {exc}") from exc
    return target


def download_cover(url: str, timeout: int = 15) -> Cover:
    """Télécharge une pochette et vérifie que c'est bien un JPEG ou un PNG de taille raisonnable.

    Lève CoverError si l'URL est vide ou n'est pas en http(s), si le réseau échoue,
    si l'image n'existe pas (404 : album sans pochette) ou si le contenu n'est pas une image.
    """
    if not url or not url.lower().startswith(("http://", "https://")):
        raise CoverError("Adresse de pochette invalide")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = response.read(MAX_DOWNLOAD_BYTES + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise CoverError("Aucune pochette disponible pour cet album") from exc
        raise CoverError(f"Erreur HTTP {exc.code} pendant le téléchargement de la pochette") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CoverError("Téléchargement impossible : vérifiez votre accès Internet") from exc
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise CoverError("Image trop volumineuse (plus de 10 Mo)")
    return _make_cover(data)


def load_cover_file(path: str) -> Cover:
    """Lit un fichier image (cover.jpg, cover.png...) et le renvoie sous forme de Cover."""
    try:
        with open(path, "rb") as handle:
            return _make_cover(handle.read())
    except OSError as exc:
        raise CoverError(f"Lecture impossible de {path} : {exc}") from exc
