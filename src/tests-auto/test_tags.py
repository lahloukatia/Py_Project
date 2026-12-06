"""Tests de library/tags.py : lecture, vérification et modification des tags."""
import os
import tempfile
import unittest

import helpers
from library import tags
from library.metadata import extract_metadata
from library.tags import TagError


class TagsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def copies(self):
        """Une copie du MP3 et une copie du FLAC : chaque test est joué sur les deux formats."""
        return [helpers.copy_sample(self.tmp.name, "mp3"), helpers.copy_sample(self.tmp.name, "flac")]

    def test_read_tags(self):
        for path in self.copies():
            values = tags.lire_tags(path)
            self.assertEqual(values["titre"], "Titre Test", path)
            self.assertEqual(values["artiste"], "Artiste Test", path)
            self.assertEqual(values["genre"], "Rock", path)
            self.assertEqual(values["piste"], "3/12", path)

    def test_modify_and_reread(self):
        changes = {"titre": "Nouveau titre", "artiste": "Nouvel artiste", "genre": "Jazz",
                   "date": "2021-05-17", "piste": "4/10"}
        for path in self.copies():
            tags.modifier_tags(path, changes)
            meta = extract_metadata(path)
            self.assertEqual(meta.title, "Nouveau titre", path)
            self.assertEqual(meta.artist, "Nouvel artiste", path)
            self.assertEqual(meta.genre, "Jazz", path)
            self.assertEqual(meta.track_number, "4/10", path)
            self.assertTrue(meta.date.startswith("2021"), path)
            self.assertEqual(meta.album, "Album Test", path)        # un tag non modifié reste intact

    def test_accents_in_values(self):
        for path in self.copies():
            tags.modifier_tags(path, {"titre": "Été à Noël – œuvre"})
            self.assertEqual(extract_metadata(path).title, "Été à Noël – œuvre")

    def test_empty_value_removes_the_tag(self):
        for path in self.copies():
            tags.modifier_tags(path, {"genre": ""})
            self.assertEqual(extract_metadata(path).genre, "", path)
            self.assertEqual(extract_metadata(path).title, "Titre Test", path)

    def test_file_without_tags_gets_tags(self):
        path = helpers.copy_sample(self.tmp.name, "mp3")
        helpers.remove_all_tags(path)
        tags.modifier_tags(path, {"titre": "Premier tag"})
        self.assertEqual(extract_metadata(path).title, "Premier tag")

    def test_invalid_value_leaves_file_untouched(self):
        for path in self.copies():
            with self.assertRaises(TagError):
                tags.modifier_tags(path, {"titre": "Ne doit pas être écrit", "date": "hier"})
            self.assertEqual(extract_metadata(path).title, "Titre Test", path)

    def test_verifier_valeur(self):
        for nom, valeur in [("date", "2013"), ("date", "2013-05"), ("date", "2013-05-17"),
                            ("piste", "3"), ("piste", "3/12"), ("date", ""), ("piste", ""),
                            ("titre", "n'importe quoi")]:
            tags.verifier_valeur(nom, valeur)           # ne doit rien lever
        for nom, valeur in [("date", "13"), ("date", "2013-5-17-1"), ("date", "abcd"),
                            ("piste", "a"), ("piste", "1/2/3"), ("piste", "-1")]:
            with self.assertRaises(TagError, msg=f"{nom}={valeur}"):
                tags.verifier_valeur(nom, valeur)

    def test_unknown_tag(self):
        path = self.copies()[0]
        with self.assertRaises(TagError):
            tags.modifier_tags(path, {"couleur": "bleu"})

    def test_missing_and_unsupported_files(self):
        with self.assertRaises(TagError):
            tags.modifier_tags(os.path.join(self.tmp.name, "absent.mp3"), {"titre": "x"})
        txt = helpers.write_text(os.path.join(self.tmp.name, "notes.txt"))
        with self.assertRaises(TagError):
            tags.modifier_tags(txt, {"titre": "x"})
        with self.assertRaises(TagError):
            tags.lire_tags(txt)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root peut écrire dans un fichier en lecture seule")
    def test_read_only_file(self):
        path = self.copies()[0]
        os.chmod(path, 0o444)
        self.addCleanup(os.chmod, path, 0o644)
        with self.assertRaises(TagError):
            tags.modifier_tags(path, {"titre": "x"})

    def test_lire_options_s(self):
        self.assertEqual(tags.lire_options_s(["titre=Get Lucky", "GENRE = Rock"]),
                         {"titre": "Get Lucky", "genre": "Rock"})
        self.assertEqual(tags.lire_options_s(["titre=a=b"]), {"titre": "a=b"})
        self.assertEqual(tags.lire_options_s(["genre="]), {"genre": ""})
        with self.assertRaises(TagError):
            tags.lire_options_s(["titre sans egal"])

    def test_gui_helpers(self):
        path = self.copies()[1]
        current = tags.current_tags(extract_metadata(path))
        self.assertEqual(current["titre"], "Titre Test")
        self.assertEqual(set(current), set(tags.TAGS))
        meta = tags.write_tags(path, {"titre": "Via la GUI"})
        self.assertEqual(meta.title, "Via la GUI")


if __name__ == "__main__":
    unittest.main()
