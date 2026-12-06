"""Tests de library/explorer.py : exploration récursive et filtre MP3 / FLAC."""
import os
import tempfile
import unittest

import helpers
from library import explorer


class ExplorerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        join = lambda *p: os.path.join(self.root, *p)
        helpers.copy_sample(self.root, "mp3", "a.mp3")
        helpers.copy_sample(self.root, "flac", os.path.join("sub", "b.flac"))
        helpers.copy_sample(self.root, "mp3", os.path.join("sub", "deep", "c.mp3"))
        helpers.copy_sample(self.root, "mp3", "UPPER.MP3")
        helpers.write_text(join("fake.mp3"))                       # texte renommé en .mp3
        helpers.copy_sample(self.root, "mp3", "renamed.flac")      # contenu MP3, extension .flac
        helpers.write_text(join("notes.txt"))                      # pas de la musique : ignoré
        helpers.copy_sample(self.root, "mp3", os.path.join(".hidden", "h.mp3"))   # dossier caché
        helpers.copy_sample(self.root, "mp3", ".dot.mp3")                         # fichier caché

    def test_valid_files_found_recursively(self):
        result = explorer.explore(self.root)
        names = [os.path.relpath(p, self.root) for p in result.files]
        self.assertEqual(sorted(names), sorted([
            "UPPER.MP3", "a.mp3", os.path.join("sub", "b.flac"), os.path.join("sub", "deep", "c.mp3")]))
        self.assertEqual(result.files, sorted(result.files))
        self.assertEqual(result.mp3_count, 3)
        self.assertEqual(result.flac_count, 1)

    def test_hidden_files_and_folders_ignored(self):
        result = explorer.explore(self.root)
        self.assertFalse(any(".hidden" in p or ".dot" in p for p in result.files))

    def test_fake_files_rejected_with_reason(self):
        result = explorer.explore(self.root)
        rejected = {os.path.basename(p): reason for p, reason in result.rejected}
        self.assertEqual(set(rejected), {"fake.mp3", "renamed.flac"})
        self.assertIn("contenu", rejected["fake.mp3"])
        self.assertIn("MP3", rejected["renamed.flac"])      # extension .flac mais contenu MP3

    def test_non_audio_files_are_not_reported(self):
        result = explorer.explore(self.root)
        self.assertNotIn("notes.txt", [os.path.basename(p) for p, _ in result.rejected])

    def test_scanned_counter(self):
        # a, UPPER, fake, renamed, notes, b, c = 7 fichiers examinés (les cachés sont ignorés)
        self.assertEqual(explorer.explore(self.root).scanned, 7)

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as empty:
            result = explorer.explore(empty)
            self.assertEqual(result.files, [])
            self.assertEqual(result.scanned, 0)

    def test_missing_folder(self):
        with self.assertRaises(NotADirectoryError):
            explorer.explore(os.path.join(self.root, "n_existe_pas"))

    def test_a_file_is_not_a_folder(self):
        with self.assertRaises(NotADirectoryError):
            explorer.explore(os.path.join(self.root, "a.mp3"))

    def test_verifier_fichier(self):
        ok, reason = explorer.verifier_fichier(os.path.join(self.root, "a.mp3"))
        self.assertTrue(ok)
        self.assertEqual(reason, "")
        ok, reason = explorer.verifier_fichier(os.path.join(self.root, "notes.txt"))
        self.assertFalse(ok)
        self.assertIn("extension", reason)
        ok, _ = explorer.verifier_fichier(os.path.join(self.root, "sub", "b.flac"))
        self.assertTrue(ok)

    def test_scan_directory_returns_sorted_valid_files(self):
        self.assertEqual(explorer.scan_directory(self.root), explorer.explore(self.root).files)


if __name__ == "__main__":
    unittest.main()
