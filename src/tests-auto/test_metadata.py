"""Tests de library/metadata.py : extraction des métadonnées MP3 (ID3) et FLAC (Vorbis comment)."""
import os
import tempfile
import unittest

import helpers
from library.metadata import AudioMetadata, MetadataError, extract_metadata, is_supported_file


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def check_sample(self, meta, fmt):
        self.assertEqual(meta.format, fmt)
        self.assertEqual(meta.title, "Titre Test")
        self.assertEqual(meta.artist, "Artiste Test")
        self.assertEqual(meta.album, "Album Test")
        self.assertEqual(meta.album_artist, "Artiste Album Test")
        self.assertEqual(meta.date, "2020")
        self.assertEqual(meta.genre, "Rock")
        self.assertEqual(meta.track_number, "3/12")
        self.assertAlmostEqual(meta.duration, 1.0, delta=0.2)
        self.assertGreater(meta.sample_rate, 0)
        self.assertGreaterEqual(meta.channels, 1)
        self.assertFalse(meta.has_cover)

    def test_mp3(self):
        self.check_sample(extract_metadata(helpers.SAMPLE_MP3), "MP3")

    def test_flac(self):
        self.check_sample(extract_metadata(helpers.SAMPLE_FLAC), "FLAC")

    def test_duration_text(self):
        meta = AudioMetadata(path="x.mp3", duration=187.4)
        self.assertEqual(meta.duration_str, "3:07")
        self.assertEqual(AudioMetadata(path="x.mp3", duration=0).duration_str, "0:00")

    def test_to_dict_and_str(self):
        meta = extract_metadata(helpers.SAMPLE_MP3)
        data = meta.to_dict()
        self.assertEqual(data["title"], "Titre Test")
        self.assertIn("duration", data)
        self.assertIn("Titre Test", str(meta))
        self.assertIn("MP3", str(meta))

    def test_mp3_without_any_tag(self):
        path = helpers.copy_sample(self.tmp.name, "mp3")
        helpers.remove_all_tags(path)
        meta = extract_metadata(path)
        self.assertEqual(meta.format, "MP3")
        self.assertEqual(meta.title, "")
        self.assertEqual(meta.artist, "")
        self.assertGreater(meta.duration, 0)

    def test_cover_detected(self):
        for kind in ("mp3", "flac"):
            path = helpers.copy_sample(self.tmp.name, kind, name="avec_pochette." + kind)
            helpers.embed_cover(path, helpers.JPEG_BYTES)
            self.assertTrue(extract_metadata(path).has_cover, kind)

    def test_missing_file(self):
        with self.assertRaises(MetadataError):
            extract_metadata(os.path.join(self.tmp.name, "absent.mp3"))

    def test_unsupported_extension(self):
        path = helpers.write_text(os.path.join(self.tmp.name, "notes.txt"))
        with self.assertRaises(MetadataError):
            extract_metadata(path)

    def test_corrupted_files(self):
        for name in ("faux.mp3", "faux.flac"):
            path = helpers.write_text(os.path.join(self.tmp.name, name))
            with self.assertRaises(MetadataError, msg=name):
                extract_metadata(path)

    def test_is_supported_file(self):
        self.assertTrue(is_supported_file("a.mp3"))
        self.assertTrue(is_supported_file("A.FLAC"))
        self.assertFalse(is_supported_file("a.ogg"))
        self.assertFalse(is_supported_file("a.mp3.txt"))
        self.assertFalse(is_supported_file("mp3"))


if __name__ == "__main__":
    unittest.main()
