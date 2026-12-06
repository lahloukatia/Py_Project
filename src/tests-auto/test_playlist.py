"""Tests de library/playlist.py : génération, sauvegarde et relecture de playlists XSPF."""
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

import helpers
from library.metadata import AudioMetadata, extract_metadata
from library.playlist import (DEFAULT_PLAYLIST_NAME, XSPF_NS, build_xspf, load_playlist,
                              save_playlist, tracks_from_paths)

NS = {"x": XSPF_NS}


class PlaylistTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.mp3 = helpers.copy_sample(self.tmp.name, "mp3")
        self.flac = helpers.copy_sample(self.tmp.name, "flac")

    def test_default_name(self):
        self.assertEqual(DEFAULT_PLAYLIST_NAME, "default_playlist.xspf")

    def test_structure(self):
        tracks = [extract_metadata(self.mp3), extract_metadata(self.flac)]
        root = build_xspf(tracks, "Ma playlist").getroot()
        self.assertEqual(root.tag, f"{{{XSPF_NS}}}playlist")
        self.assertEqual(root.get("version"), "1")
        self.assertEqual(root.find("x:title", NS).text, "Ma playlist")
        found = root.findall("x:trackList/x:track", NS)
        self.assertEqual(len(found), 2)

    def test_track_content(self):
        meta = extract_metadata(self.mp3)
        track = build_xspf([meta]).getroot().find("x:trackList/x:track", NS)
        self.assertTrue(track.find("x:location", NS).text.startswith("file:///"))
        self.assertEqual(track.find("x:title", NS).text, "Titre Test")
        self.assertEqual(track.find("x:creator", NS).text, "Artiste Test")
        self.assertEqual(track.find("x:album", NS).text, "Album Test")
        self.assertEqual(track.find("x:trackNum", NS).text, "3")           # "3/12" -> 3
        self.assertAlmostEqual(int(track.find("x:duration", NS).text), 1000, delta=200)   # en ms

    def test_missing_tags_are_left_out(self):
        meta = AudioMetadata(path=self.mp3, track_number="abc")
        track = build_xspf([meta]).getroot().find("x:trackList/x:track", NS)
        self.assertIsNotNone(track.find("x:location", NS))
        for tag in ("title", "creator", "album", "trackNum", "duration"):
            self.assertIsNone(track.find(f"x:{tag}", NS), tag)

    def test_save_and_reload(self):
        out = os.path.join(self.tmp.name, "liste.xspf")
        tracks = [extract_metadata(self.mp3), extract_metadata(self.flac)]
        self.assertEqual(save_playlist(tracks, out, "Test"), out)
        with open(out, encoding="utf-8") as handle:
            self.assertTrue(handle.read().startswith("<?xml"))
        ET.parse(out)                                                       # XML bien formé
        self.assertEqual(load_playlist(out), [os.path.abspath(self.mp3), os.path.abspath(self.flac)])

    def test_accents_and_spaces_in_paths(self):
        path = helpers.copy_sample(self.tmp.name, "mp3", os.path.join("Mon dossier é", "ma chanson #1.mp3"))
        out = os.path.join(self.tmp.name, "accents.xspf")
        save_playlist([extract_metadata(path)], out)
        self.assertEqual(load_playlist(out), [os.path.abspath(path)])

    def test_empty_playlist(self):
        out = os.path.join(self.tmp.name, "vide.xspf")
        save_playlist([], out)
        self.assertEqual(load_playlist(out), [])

    def test_non_file_location_is_kept_as_is(self):
        out = os.path.join(self.tmp.name, "relatif.xspf")
        with open(out, "w", encoding="utf-8") as handle:
            handle.write(f'<playlist version="1" xmlns="{XSPF_NS}"><trackList>'
                         '<track><location>musique/a.mp3</location></track></trackList></playlist>')
        self.assertEqual(load_playlist(out), ["musique/a.mp3"])

    def test_tracks_from_paths_keeps_going_after_an_error(self):
        broken = helpers.write_text(os.path.join(self.tmp.name, "faux.mp3"))
        tracks, errors = tracks_from_paths([self.mp3, broken, self.flac, "absent.mp3"])
        self.assertEqual(len(tracks), 2)
        self.assertEqual(len(errors), 2)


if __name__ == "__main__":
    unittest.main()
