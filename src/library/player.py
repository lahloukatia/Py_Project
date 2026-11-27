"""Lecture audio de fichiers MP3 / FLAC et de playlists XSPF.

Module commun au CLI (option -p) et à la GUI : la classe AudioPlayer ne bloque pas
(utilisable depuis une interface graphique), les fonctions play_file / play_playlist
bloquent jusqu'à la fin du morceau (utilisables depuis la console).

En console, la lecture se pilote au clavier (pas besoin de Ctrl+C) :
    q       quitter la lecture
    espace  pause / reprise
    n       morceau suivant (playlist)

Dépendance : pygame  (pip install pygame)
"""
from __future__ import annotations

import os
import sys
import time
from typing import Callable, List, Optional

from .metadata import MetadataError, extract_metadata
from .playlist import load_playlist

# Actions renvoyées par _wait_end
END = "end"        # le morceau est arrivé à sa fin
QUIT = "quit"      # l'utilisateur a appuyé sur « q »
NEXT = "next"      # l'utilisateur a appuyé sur « n »

HELP_KEYS = "q = quitter, espace = pause"
HELP_KEYS_PLAYLIST = "q = quitter, espace = pause, n = suivant"


class PlayerError(Exception):
    """Erreur de lecture audio (pygame absent, fichier illisible, pas de carte son...)."""


class AudioPlayer:
    """Lecteur audio non bloquant basé sur pygame.mixer."""

    def __init__(self) -> None:
        """Initialise pygame.mixer. Lève PlayerError si pygame ou la sortie audio est indisponible."""
        try:
            import pygame
        except ImportError as exc:
            raise PlayerError("pygame n'est pas installé (pip install pygame)") from exc
        self._pygame = pygame
        try:
            pygame.mixer.init()
        except pygame.error as exc:
            raise PlayerError(f"Impossible d'initialiser la sortie audio : {exc}") from exc
        self._paused = False

    def play(self, path: str) -> None:
        """Charge et lance la lecture d'un fichier (remplace le morceau en cours)."""
        if not os.path.isfile(path):
            raise PlayerError(f"Fichier introuvable : {path}")
        try:
            self._pygame.mixer.music.load(path)
            self._pygame.mixer.music.play()
        except self._pygame.error as exc:
            raise PlayerError(f"Lecture impossible de {path} : {exc}") from exc
        self._paused = False

    def pause(self) -> None:
        """Met la lecture en pause."""
        self._pygame.mixer.music.pause()
        self._paused = True

    def resume(self) -> None:
        """Reprend la lecture après une pause."""
        self._pygame.mixer.music.unpause()
        self._paused = False

    def toggle_pause(self) -> bool:
        """Alterne pause / reprise. Renvoie True si le lecteur est maintenant en pause."""
        if self._paused:
            self.resume()
        else:
            self.pause()
        return self._paused

    def stop(self) -> None:
        """Arrête la lecture."""
        self._pygame.mixer.music.stop()
        self._paused = False

    def is_playing(self) -> bool:
        """Vrai tant qu'un morceau est en cours (une pause compte comme « en cours »)."""
        return self._paused or bool(self._pygame.mixer.music.get_busy())

    def close(self) -> None:
        """Arrête la lecture et libère la sortie audio."""
        self.stop()
        self._pygame.mixer.quit()


class ConsoleKeys:
    """Lecture non bloquante des touches du clavier dans le terminal.

    À utiliser avec « with » : le terminal est remis dans son état normal en sortie,
    même en cas d'erreur. Fonctionne sous Linux/macOS (termios) et sous Windows (msvcrt).
    Si l'entrée standard n'est pas un terminal (redirection, tests), get_key()
    renvoie toujours None : seul Ctrl+C permet alors d'arrêter.
    """

    def __init__(self) -> None:
        """Détecte si l'entrée standard est un terminal (sinon aucune touche n'est lue)."""
        self._unix = False
        self._fd = None
        self._old_settings = None
        self.enabled = sys.stdin is not None and sys.stdin.isatty()

    def __enter__(self) -> "ConsoleKeys":
        """Passe le terminal en mode « une touche = un caractère » (Unix) sans afficher les touches."""
        if self.enabled and os.name != "nt":
            import termios
            import tty
            self._fd = sys.stdin.fileno()
            self._old_settings = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)   # une touche = un caractère, sans Entrée (Ctrl+C reste actif)
            self._unix = True
        return self

    def __exit__(self, *exc_info) -> None:
        """Remet le terminal dans son état d'origine."""
        if self._unix:
            import termios
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._old_settings)

    def get_key(self) -> Optional[str]:
        """Renvoie la touche pressée (en minuscule) ou None s'il n'y en a pas."""
        if not self.enabled:
            return None
        if os.name == "nt":
            import msvcrt
            if msvcrt.kbhit():
                return msvcrt.getwch().lower()
            return None
        import select
        if select.select([sys.stdin], [], [], 0)[0]:
            return sys.stdin.read(1).lower()
        return None


def _wait_end(player: AudioPlayer, keys: Optional[ConsoleKeys] = None,
              announce: Optional[Callable[[str], None]] = None) -> str:
    """Attend la fin du morceau courant en surveillant le clavier.

    Renvoie END (fin du morceau), QUIT (touche q) ou NEXT (touche n).
    """
    while player.is_playing():
        key = keys.get_key() if keys else None
        if key in ("q", "\x1b"):          # q ou Échap
            return QUIT
        if key == "n":
            return NEXT
        if key == " ":
            en_pause = player.toggle_pause()
            if announce:
                announce("  -- pause --" if en_pause else "  -- reprise --")
        time.sleep(0.1)
    return END


def play_file(path: str, announce: Optional[Callable[[str], None]] = print) -> bool:
    """Joue un fichier MP3/FLAC en bloquant jusqu'à la fin ou jusqu'à la touche « q ».

    Renvoie True si le morceau est allé au bout, False si l'utilisateur a quitté.
    Lève PlayerError ou MetadataError si le fichier n'est pas lisible.
    """
    meta = extract_metadata(path)   # vérifie aussi l'existence et le format
    player = AudioPlayer()
    try:
        if announce:
            announce(f"Lecture : {meta.artist or '?'} - {meta.title or os.path.basename(path)} "
                     f"[{meta.duration_str}] ({HELP_KEYS})")
        player.play(path)
        with ConsoleKeys() as keys:
            action = _wait_end(player, keys, announce)
        if action == QUIT and announce:
            announce("Lecture arrêtée.")
        return action == END
    finally:
        player.close()


def play_playlist(xspf_path: str, announce: Optional[Callable[[str], None]] = print) -> int:
    """Joue tous les morceaux d'une playlist XSPF à la suite.

    Les morceaux illisibles sont signalés puis ignorés. Touches : q quitte la playlist,
    n passe au morceau suivant, espace met en pause. Renvoie le nombre de morceaux joués.
    """
    paths: List[str] = load_playlist(xspf_path)
    if not paths:
        raise PlayerError(f"Playlist vide : {xspf_path}")
    player = AudioPlayer()
    played = 0
    try:
        if announce:
            announce(f"Playlist de {len(paths)} morceau(x) ({HELP_KEYS_PLAYLIST})")
        with ConsoleKeys() as keys:
            for i, path in enumerate(paths, 1):
                try:
                    meta = extract_metadata(path)
                    player.play(path)
                except (MetadataError, PlayerError) as exc:
                    if announce:
                        announce(f"Ignoré : {exc}")
                    continue
                played += 1
                if announce:
                    announce(f"[{i}/{len(paths)}] {meta.artist or '?'} - "
                             f"{meta.title or os.path.basename(path)} [{meta.duration_str}]")
                action = _wait_end(player, keys, announce)
                if action == QUIT:
                    if announce:
                        announce("Lecture arrêtée.")
                    break
                if action == NEXT:
                    player.stop()
    finally:
        player.close()
    return played
