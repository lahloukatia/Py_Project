"""Tests de library/player.py : lecture audio et touches du clavier (q, espace, n).

Le son réel est testé avec le pilote audio « dummy » de SDL (aucune carte son nécessaire).
Les touches sont testées avec un faux lecteur et un faux clavier.
"""
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import helpers
from library import player
from library.metadata import MetadataError
from library.playlist import save_playlist
from library.metadata import extract_metadata

try:
    import pygame  # noqa: F401
    HAS_PYGAME = True
except ImportError:
    HAS_PYGAME = False


class FakePlayer:
    """Faux lecteur : « joue » pendant `loops` tours de boucle, puis s'arrête."""
    def __init__(self, loops=1000):
        self.loops = loops
        self.paused = False
        self.toggles = 0

    def is_playing(self):
        self.loops -= 1
        return self.loops > 0

    def toggle_pause(self):
        self.toggles += 1
        self.paused = not self.paused
        return self.paused


class FakeKeys:
    """Faux clavier : renvoie les touches une par une, puis None."""
    def __init__(self, *keys):
        self.keys = list(keys)

    def get_key(self):
        return self.keys.pop(0) if self.keys else None


class KeysTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("library.player.time.sleep")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_q_quits(self):
        self.assertEqual(player._wait_end(FakePlayer(), FakeKeys(None, "q")), player.QUIT)

    def test_escape_quits(self):
        self.assertEqual(player._wait_end(FakePlayer(), FakeKeys("\x1b")), player.QUIT)

    def test_n_goes_to_next(self):
        self.assertEqual(player._wait_end(FakePlayer(), FakeKeys("n")), player.NEXT)

    def test_space_toggles_pause_and_announces(self):
        fake, messages = FakePlayer(loops=5), []
        result = player._wait_end(fake, FakeKeys(" ", " "), messages.append)
        self.assertEqual(result, player.END)
        self.assertEqual(fake.toggles, 2)
        self.assertIn("pause", messages[0])
        self.assertIn("reprise", messages[1])

    def test_end_of_track_without_key(self):
        self.assertEqual(player._wait_end(FakePlayer(loops=3), FakeKeys()), player.END)
        self.assertEqual(player._wait_end(FakePlayer(loops=3), None), player.END)

    def test_unknown_keys_are_ignored(self):
        self.assertEqual(player._wait_end(FakePlayer(loops=4), FakeKeys("x", "z", "1")), player.END)

    def test_console_keys_do_nothing_without_terminal(self):
        with mock.patch.object(sys, "stdin", io.StringIO("")):       # pas un terminal (redirection, tests...)
            with player.ConsoleKeys() as keys:
                self.assertFalse(keys.enabled)
                self.assertIsNone(keys.get_key())


class PlayFunctionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_play_file_missing_file(self):
        with self.assertRaises(MetadataError):
            player.play_file(os.path.join(self.tmp.name, "absent.mp3"))

    def test_play_playlist_empty(self):
        empty = os.path.join(self.tmp.name, "vide.xspf")
        save_playlist([], empty)
        with self.assertRaises(player.PlayerError):
            player.play_playlist(empty)

    @unittest.skipUnless(HAS_PYGAME, "pygame n'est pas installé")
    def test_play_file_quit_key_stops_playback(self):
        path = helpers.copy_sample(self.tmp.name, "mp3")
        with mock.patch("library.player.ConsoleKeys") as keys_class:
            keys_class.return_value.__enter__.return_value = FakeKeys("q")
            finished = player.play_file(path, announce=None)
        self.assertFalse(finished)                                    # l'utilisateur a quitté

    @unittest.skipUnless(HAS_PYGAME, "pygame n'est pas installé")
    def test_play_playlist_next_then_quit(self):
        mp3 = helpers.copy_sample(self.tmp.name, "mp3")
        flac = helpers.copy_sample(self.tmp.name, "flac")
        broken = helpers.write_text(os.path.join(self.tmp.name, "faux.mp3"))
        playlist = os.path.join(self.tmp.name, "liste.xspf")
        from library.metadata import AudioMetadata
        save_playlist([extract_metadata(mp3), AudioMetadata(path=broken), extract_metadata(flac)], playlist)
        messages = []
        with mock.patch("library.player.ConsoleKeys") as keys_class:
            keys_class.return_value.__enter__.return_value = FakeKeys("n", "q")
            played = player.play_playlist(playlist, announce=messages.append)
        self.assertEqual(played, 2)                                   # mp3 (passé avec n), faux.mp3 ignoré, flac (q)
        self.assertTrue(any("Ignoré" in m for m in messages))
        self.assertTrue(any("arrêtée" in m for m in messages))


@unittest.skipUnless(HAS_PYGAME, "pygame n'est pas installé")
class AudioPlayerTests(unittest.TestCase):
    def setUp(self):
        self.player = player.AudioPlayer()
        self.addCleanup(self.player.close)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_play_pause_resume_stop(self):
        self.player.play(helpers.copy_sample(self.tmp.name, "mp3"))
        self.assertTrue(self.player.is_playing())
        self.player.pause()
        self.assertTrue(self.player.is_playing())                     # en pause = toujours « en cours »
        self.assertTrue(self.player._paused)
        self.player.resume()
        self.assertFalse(self.player._paused)
        self.assertTrue(self.player.toggle_pause())
        self.assertFalse(self.player.toggle_pause())
        self.player.stop()
        self.assertFalse(self.player.is_playing())

    def test_play_flac(self):
        self.player.play(helpers.copy_sample(self.tmp.name, "flac"))
        self.assertTrue(self.player.is_playing())

    def test_missing_file(self):
        with self.assertRaises(player.PlayerError):
            self.player.play(os.path.join(self.tmp.name, "absent.mp3"))

    def test_unreadable_file(self):
        with self.assertRaises(player.PlayerError):
            self.player.play(helpers.write_text(os.path.join(self.tmp.name, "faux.mp3")))


if __name__ == "__main__":
    unittest.main()
