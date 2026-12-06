# Bibliothèque musicale MP3 / FLAC — Projet Python L3 I 2026-2027

Projet de la mineure « Python » (CY Cergy Paris Université, Département Sciences Informatiques).
Application en programmation objet qui lit les métadonnées de fichiers MP3 (ID3) et FLAC
(Vorbis comment), explore des dossiers, génère des playlists XSPF, joue la musique, modifie les
tags, gère les pochettes d'album et récupère les informations d'un album (pistes, paroles) via
une API Web. Elle s'utilise en **console (CLI)** et en **interface graphique (GUI, Tkinter)**.

## Membres du groupe

**Groupe projet : 07** — L3 Informatique

| Nom | Prénom |
|---|---|
| LAHLOU | Katia |
| BERRAI | Rayane |
| ACHOUR | Marie |

## Travail de chacun(e)

**Katia LAHLOU**
- extraction et affichage des métadonnées (`library/metadata.py`) ;
- création, sauvegarde et relecture des playlists XSPF (`library/playlist.py`) ;
- ligne de commande (`cli/cli.py`) et lecture audio en console (`library/player.py`, option `-p`) ;
- module des pochettes (`library/cover.py`) : extraction, enregistrement dans le dossier de
  l'album, téléchargement ;
- tests automatiques (`src/tests-auto/`), documentation Doxygen, cahier des charges et schémas UML.

**Rayane BERRAI**
- modification et enregistrement des tags (`library/tags.py`, options `-e` et `-s`) ;
- recherche des informations d'album et des paroles via API Web (`library/webapi.py`, options `-a` et `-t`) ;
- exploration récursive d'un dossier avec filtrage des fichiers MP3/FLAC (`library/explorer.py`).

**Marie ACHOUR**
- **toute l'interface graphique** (`gui/gui.py`) : exploration d'un dossier, liste et métadonnées des
  morceaux, lecture audio, création/ouverture de playlists par glisser-déposer, édition des tags,
  recherche d'album et affichage des paroles.

Katia a apporté quelques petites modifications à `gui.py` : branchement du module de pochettes
(affichage, enregistrement dans le dossier de l'album et validation d'une pochette téléchargée)
et ajout des tests de l'interface.

## Installation

Python 3.10 ou plus récent est conseillé. Tkinter est fourni avec Python (sous Ubuntu/Debian :
`sudo apt install python3-tk`).

    pip install -r requirements.txt        # mutagen, pygame, Pillow

## Utilisation

### Mode console

    python3 src/cli/cli.py                          # message d'erreur : paramètres manquants
    python3 src/cli/cli.py -h                       # aide
    python3 src/cli/cli.py -f music.mp3             # métadonnées d'un fichier
    python3 src/cli/cli.py -d ./music/              # explore le dossier et ses sous-dossiers
    python3 src/cli/cli.py -d ./music/ -o liste.xspf  # ... et sauvegarde la playlist XSPF
    python3 src/cli/cli.py -p music.mp3             # écoute (q = quitter, espace = pause, n = suivant)
    python3 src/cli/cli.py -p liste.xspf            # écoute une playlist enregistrée
    python3 src/cli/cli.py -e music.mp3 -s titre="Nouveau titre" -s artiste="Artiste"   # modifie les tags
    python3 src/cli/cli.py -a music.mp3             # infos de l'album et paroles (API Web)
    python3 src/cli/cli.py -a music.mp3 -t 1,8      # paroles des pistes 1 et 8

Sans `-o`, `-d` enregistre `default_playlist.xspf`.

### Mode graphique

    python3 src/gui/gui.py

- **Choisir un dossier** : exploration récursive, liste des morceaux MP3/FLAC ;
- onglet **Métadonnées** : informations du morceau, bouton **Modifier les tags** ;
- onglet **Album** : pochette, recherche de l'album sur Internet, paroles, liste des pistes ;
- **Créer une Playlist** : glisser-déposer des morceaux (ou boutons `>` `<` `>>` `<<`) puis
  enregistrement en XSPF ; **Ouvrir une playlist** relit un fichier XSPF ;
- boutons de lecture (Lecture, Pause, Reprendre, Stop).

**Pochettes** : si le fichier contient une pochette, elle est affichée et enregistrée dans le
dossier de l'album (`cover.jpg` ou `cover.png`). Sinon, la pochette déjà présente dans le dossier est
utilisée. À défaut, la GUI la télécharge, l'affiche dans une fenêtre et ne l'enregistre que si
l'utilisateur la valide.

## Tests automatiques

Depuis la racine du projet :

    python3 -m unittest discover -s src/tests-auto -v

Les tests utilisent deux petits fichiers audio synthétiques (`src/tests-auto/data/`) et travaillent
sur des copies temporaires. Les tests de l'interface graphique ont besoin d'un écran ; sous Linux sans
écran : `xvfb-run python3 -m unittest discover -s src/tests-auto`. Sans écran, ils sont ignorés.

## Documentation

Documentation Doxygen (HTML) : `doc/documentation/html/index.html`. Pour la régénérer, depuis la racine du projet :

    doxygen doc/documentation/Doxyfile

Le cahier des charges et les schémas UML sont dans `doc/documentation/modelisation/`.

## Organisation du dépôt

    doc/
      demonstration/    vidéo de démonstration (mp4)
      diaporama/        diaporama de la soutenance
      documentation/    documentation Doxygen, cahier des charges, UML
      rapport/          rapport de projet (odt et pdf)
    src/
      library/          modules sans interface : metadata, explorer, playlist, tags, webapi, player, cover
      cli/              cli.py (mode console)
      gui/              gui.py (interface graphique)
      tests-auto/       tests automatiques
    README.md
    requirements.txt

## Niveau d'achèvement

Toutes les fonctionnalités du cahier des charges sont réalisées : métadonnées, exploration récursive
avec vérification de l'extension et du type MIME, playlist par défaut XSPF, lecture audio, modification
des tags, informations d'album et paroles via API Web, pochettes (extraction, téléchargement,
validation, enregistrement) et composition de playlist par glisser-déposer.

Limite connue : le glisser-déposer fonctionne entre la liste des morceaux explorés et la playlist en
cours de création ; le dépôt direct d'un fichier depuis l'explorateur de fichiers du système n'est pas géré.
