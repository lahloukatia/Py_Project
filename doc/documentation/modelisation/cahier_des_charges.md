---
title: "Cahier des charges et modélisation"
subtitle: "Bibliothèque musicale MP3 / FLAC — L3 I Python 2026-2027"
author: "ACHOUR Marie, BERRAI Rayane, LAHLOU Katia"
date: "Version du 27 novembre 2026"
lang: fr-FR
---

# 1. Présentation

## 1.1 Contexte et objectif

Les fichiers musicaux MP3 (avec perte) et FLAC (sans perte) contiennent un flux audio et des
**métadonnées** : titre, artiste, album, date, genre, numéro de piste, pochette, etc. Elles sont
stockées au format ID3 pour les MP3 et Vorbis comment pour les FLAC. Ces fichiers peuvent être
regroupés en **playlists** indépendantes de leur emplacement sur le disque, au format XML **XSPF**.

L'objectif du projet est de réaliser en Python (programmation objet) une application qui permet
d'explorer une collection musicale, d'en lire les métadonnées, de produire des playlists XSPF,
d'écouter les morceaux, de corriger les tags et de compléter les informations d'un album sur
Internet. L'application s'utilise de deux façons : en **console** (CLI) et en **interface
graphique** (GUI).

## 1.2 Utilisateurs et systèmes externes

| Acteur | Rôle |
|----------|------------------------------|
| Utilisateur | Personne qui possède des fichiers MP3 / FLAC et veut les consulter, les ranger en playlists, les écouter ou corriger leurs tags. Il utilise la console ou l'interface graphique. |
| API Web (MusicBrainz, LRCLIB) | Services publics gratuits, sans clé : MusicBrainz fournit l'album et la liste des pistes, LRCLIB les paroles. |

## 1.3 Périmètre

**Dans le périmètre** : fichiers MP3 et FLAC, playlists XSPF, lecture, édition de tags, informations
d'album par API Web, deux interfaces (CLI et GUI).

**Hors périmètre** : autres formats audio (WAV, OGG, AAC), autres formats de playlist (M3U, PLS),
conversion ou édition du flux audio, comptes utilisateurs, synchronisation en ligne.

# 2. Exigences fonctionnelles

La colonne « État » indique l'avancement constaté dans le code au 27 novembre 2026.

| N° | Exigence | Mode | Priorité | État |
|--------|--------------------------------------------|--------------|-------------------|--------------|
| EF1 | Extraire et afficher les métadonnées d'un fichier MP3 ou FLAC (titre, artiste, album, date, genre, piste, durée, débit, fréquence, canaux, présence de pochette) | CLI `-f`, GUI | Obligatoire | Fait |
| EF2 | Explorer un dossier et tous ses sous-dossiers ; ne retenir que les MP3/FLAC après vérification de l'extension, du type MIME et du contenu réel ; signaler les faux fichiers | CLI `-d`, GUI | Obligatoire | Fait |
| EF3 | Constituer et sauvegarder la playlist par défaut `default_playlist.xspf` à partir du dossier exploré | CLI `-d` | Obligatoire | Fait |
| EF4 | Sauvegarder une playlist XSPF dans le fichier choisi par l'utilisateur | CLI `-o`, GUI | Obligatoire | Fait |
| EF5 | Ouvrir une playlist XSPF enregistrée précédemment | GUI | Obligatoire | Fait |
| EF6 | Écouter un morceau ou une playlist enregistrée ; pause et reprise | CLI `-p`, GUI | Complémentaire | Fait |
| EF7 | Arrêter l'écoute au clavier (touche `q`) sans passer par Ctrl+C ; touche espace (pause) et `n` (morceau suivant) | CLI `-p` | Remarque de l'enseignant | Fait |
| EF8 | Modifier et sauvegarder les tags d'un morceau, avec contrôle de la date et du numéro de piste | CLI `-e` / `-s`, GUI | Complémentaire | Fait |
| EF9 | Récupérer les informations complètes d'un album (pistes, label, pays, date) et les paroles des morceaux par API Web, et les afficher | CLI `-a` / `-t`, GUI | Complémentaire | Fait |
| EF10 | Afficher l'aide, et un message d'erreur clair si aucun paramètre n'est fourni ; `-f` et `-d` s'excluent | CLI `-h` | Obligatoire | Fait |
| EF11 | Extraire la pochette contenue dans le fichier, l'afficher, l'enregistrer dans le dossier de l'album | GUI | Complémentaire | Non fait |
| EF12 | Si le fichier n'a pas de pochette : la télécharger sur Internet, l'afficher, la faire valider par l'utilisateur puis l'enregistrer dans le dossier de l'album | GUI | Complémentaire | Partiel (l'URL de la pochette s'ouvre dans le navigateur) |
| EF13 | Ajouter des fichiers par glisser-déposer pour composer une nouvelle playlist | GUI | Complémentaire | Non fait |

# 3. Exigences non fonctionnelles

| N° | Exigence | Mise en œuvre |
|---------|---------------------------------|--------------------------------------------------|
| ENF1 | **Robustesse** : un fichier illisible, un dossier introuvable ou un réseau coupé ne doivent pas faire planter l'application | Une exception par module (`MetadataError`, `TagError`, `PlayerError`, `WebApiError`) attrapée par le CLI et la GUI, qui affichent un message clair |
| ENF2 | **Réactivité de l'interface** : la recherche d'album et de paroles peut durer plusieurs secondes | Recherche dans un thread séparé ; lecture surveillée toutes les 500 ms sans bloquer Tkinter |
| ENF3 | **Respect des services web** | Identification par un `User-Agent`, une requête par seconde au plus vers MusicBrainz, nouvelles tentatives en cas de serveur lent |
| ENF4 | **Maintenabilité** : une seule bibliothèque partagée par le CLI et la GUI | Dossier `src/library` sans dépendance vers les interfaces (voir § 5) |
| ENF5 | **Portabilité** : Linux, Windows, macOS | Python 3 ; lecture clavier adaptée à chaque système (`termios` ou `msvcrt`) ; le chemin Windows n'a pas été testé |
| ENF6 | **Qualité du code** : code commenté et documenté | Docstrings sur chaque module, classe et fonction ; documentation générée avec Doxygen dans `doc/documentation` |
| ENF7 | **Validité des playlists** | Fichiers XSPF à vérifier avec le validateur en ligne https://validator.xspf.org/ |
| ENF8 | **Tests automatiques** validant les fonctionnalités | Dossier `src/tests-auto` : à compléter (voir § 7) |

# 4. Contraintes

- **Langage et bibliothèques** : Python 3, `mutagen` (lecture et écriture des tags), `pygame` (lecture audio), `tkinter` (interface graphique), `urllib` de la bibliothèque standard (API Web). Pillow reste facultatif pour afficher les pochettes.
- **Organisation du rendu** : arborescence `doc/` (`demonstration`, `diaporama`, `documentation`, `rapport`), `src/` (`library`, `cli`, `gui`, `tests-auto`) et `README.md`. L'archive se nomme `L3_I-ACHOUR_LAHLOU_BERRAI-xx.zip`.
- **Calendrier** : vidéo de démonstration MP4 de 5 minutes au plus et autres livrables au plus tard le dimanche 6 décembre à 23 h 59 ; soutenance de 30 minutes le vendredi 11 décembre (9 minutes de présentation, trois séquences de 7 minutes de questions).
- **Livrables écrits** : rapport de 5 à 10 pages (fichier `.odt` et version PDF), `README.md` avec les noms et le travail de chacun, documentation (Doxygen de préférence).

# 5. Architecture

Le code suit une règle simple : les deux interfaces (console et graphique) utilisent les modules de
`src/library`, et la bibliothèque ne dépend jamais d'une interface. Chaque fonctionnalité n'est donc
écrite qu'une fois et profite aux deux modes.

![Architecture en modules et dépendances](modules.png){ width=95% }

| Module | Contenu |
|--------|------------------------------|
| `metadata.py` | Classe `AudioMetadata`, fonction `extract_metadata`. Lecture des tags ID3 (MP3) et Vorbis comment (FLAC). |
| `explorer.py` | Classe `ScanResult`, fonction `explore` : parcours récursif et vérification extension, type MIME et contenu. |
| `playlist.py` | Construction, sauvegarde et relecture des fichiers XSPF. |
| `tags.py` | Lecture et modification des tags avec les mêmes noms pour MP3 et FLAC. |
| `webapi.py` | Classes `InfosAlbum` et `Piste`, recherche d'album (MusicBrainz) et de paroles (LRCLIB). |
| `player.py` | Classe `AudioPlayer` (lecture non bloquante), classe `ConsoleKeys` (touches du clavier), fonctions `play_file` et `play_playlist`. |
| `cli.py` | Analyse des options de la ligne de commande et affichage des résultats. |
| `gui.py` | Classe `MusicGUI` : fenêtre Tkinter. |

# 6. Modélisation UML

## 6.1 Diagramme de cas d'utilisation

L'utilisateur dispose de six fonctionnalités communes à la console et à l'interface graphique, et de
trois fonctionnalités propres à l'interface graphique. Les cas en gris (glisser-déposer, pochette) sont
attendus mais pas encore réalisés. Générer une playlist inclut l'exploration d'un dossier ; la
recherche d'album fait appel aux API Web.

![Diagramme de cas d'utilisation](cas_utilisation.png){ width=75% }

## 6.2 Diagramme de classes

Le diagramme ne montre que les classes de l'application et leurs principaux membres. Le reste du code
est organisé en fonctions de module (`extract_metadata`, `explore`, `save_playlist`, `modifier_tags`,
`chercher_album`...), présentées au § 5. Chaque module définit aussi sa propre exception
(`MetadataError`, `TagError`, `PlayerError`, `WebApiError`), qui hérite de `Exception`.

![Diagramme de classes](classes.png){ width=70% }

Lecture du diagramme :

- `MusicGUI` est la seule classe d'interface. Elle crée au plus un `AudioPlayer`, garde en cache les `AudioMetadata` des morceaux déjà consultés et affiche au plus un `InfosAlbum`.
- Un `InfosAlbum` contient une ou plusieurs `Piste` : il n'existe pas sans elles (composition).
- `ScanResult` est produit par `explore` : il regroupe les fichiers retenus, les faux fichiers rejetés et les compteurs MP3 / FLAC.
- `ConsoleKeys` lit les touches du clavier pendant l'écoute en console ; la GUI n'en a pas besoin.

# 7. Reste à faire

| Sujet | Action |
|--------|------------------------------|
| EF11 et EF12 | Pochette : extraire l'image du fichier (tag `APIC` pour MP3, image intégrée pour FLAC), l'afficher dans la GUI, l'enregistrer dans le dossier de l'album ; sinon la télécharger depuis l'URL déjà fournie par `webapi.py`, la faire valider puis l'enregistrer |
| EF13 | Glisser-déposer : composer une playlist en déposant des fichiers dans la fenêtre (extension tkinter nécessaire, par exemple `tkinterdnd2`) |
| ENF7 | Vérifier une playlist générée avec https://validator.xspf.org/ |
| ENF8 | Écrire les tests automatiques dans `src/tests-auto` (métadonnées, exploration, XSPF, tags, CLI) |
| Livrables | `README.md` avec le rôle de chacun, rapport `.odt` et `.pdf`, vidéo de démonstration, diaporama |
