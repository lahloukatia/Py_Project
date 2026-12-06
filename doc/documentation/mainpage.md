# Bibliothèque musicale MP3 / FLAC {#mainpage}

Application Python (projet L3 I 2026-2027) qui lit les **métadonnées** de fichiers MP3 (ID3) et
FLAC (Vorbis comment), explore des dossiers, génère des **playlists XSPF**, joue la musique,
modifie les tags et récupère les informations d'un album (pistes, paroles) via des API Web.
Elle s'utilise en **console** (`src/cli/cli.py`) et en **interface graphique** (`src/gui/gui.py`).

## Architecture

Le code est découpé en trois couches : la bibliothèque `library` ne dépend d'aucune interface,
le CLI et la GUI sont deux façons d'utiliser les mêmes modules.

| Dossier | Module | Rôle |
|---|---|---|
| `src/library` | `metadata.py` | Lit les métadonnées d'un MP3/FLAC (classe `AudioMetadata`) |
| | `explorer.py` | Parcourt un dossier récursivement et ne garde que les vrais MP3/FLAC (extension, type MIME, contenu) |
| | `playlist.py` | Écrit et relit les playlists XSPF |
| | `tags.py` | Modifie et enregistre les tags (mutagen, noms communs MP3/FLAC) |
| | `webapi.py` | Infos d'album (MusicBrainz) et paroles (LRCLIB), sans clé d'API |
| | `player.py` | Lecture audio (pygame) : `AudioPlayer` non bloquant, fonctions console avec touches |
| | `cover.py` | Pochettes d'album : extraction de l'image intégrée, enregistrement dans le dossier, téléchargement |
| `src/cli` | `cli.py` | Ligne de commande : `-f -d -o -e -s -a -t -p -h` |
| `src/gui` | `gui.py` | Interface Tkinter (classe `MusicGUI`) |

## Lancer

    python3 src/cli/cli.py -h                       # aide
    python3 src/cli/cli.py -f music.mp3             # métadonnées d'un fichier
    python3 src/cli/cli.py -d ./music/ -o liste.xspf  # playlist d'un dossier
    python3 src/cli/cli.py -p music.mp3             # écouter (q = quitter, espace = pause, n = suivant)
    python3 src/gui/gui.py                          # interface graphique

Dépendances : `pip install mutagen pygame` (Pillow facultatif).

## Gestion des erreurs

Chaque module définit sa propre exception (`MetadataError`, `TagError`, `PlayerError`,
`WebApiError`) : les interfaces les attrapent et affichent un message clair au lieu de planter.
