"""Tests de cli/cli.py : options de la ligne de commande, messages d'erreur, résultats."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

import helpers
import cli
from library.metadata import extract_metadata
from library.playlist import XSPF_NS


def run(*args):
    """Lance cli.main(args) et renvoie (code de sortie, texte de stdout, texte de stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(args))
        except SystemExit as exc:                 # argparse quitte avec SystemExit (-h, option invalide)
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.mp3 = helpers.copy_sample(self.tmp.name, "mp3", "music.mp3")
        self.music = os.path.join(self.tmp.name, "music")
        helpers.copy_sample(self.music, "mp3", "un.mp3")
        helpers.copy_sample(self.music, "flac", os.path.join("sous", "deux.flac"))
        helpers.write_text(os.path.join(self.music, "faux.mp3"))

    def test_no_argument_gives_functional_error(self):
        code, out, err = run()
        self.assertEqual(code, 2)
        self.assertIn("aucun paramètre", err)
        self.assertIn("-h", err)

    def test_help(self):
        code, out, err = run("-h")
        self.assertEqual(code, 0)
        for option in ("-f", "-d", "-o", "-p", "-e", "-a"):
            self.assertIn(option, out)

    def test_f_and_d_are_exclusive(self):
        code, _, err = run("-f", self.mp3, "-d", self.music)
        self.assertEqual(code, 2)
        self.assertIn("not allowed", err)

    def test_f_shows_metadata(self):
        code, out, _ = run("-f", self.mp3)
        self.assertEqual(code, 0)
        for text in ("Titre Test", "Artiste Test", "Album Test", "MP3"):
            self.assertIn(text, out)

    def test_f_errors(self):
        code, _, err = run("-f", os.path.join(self.tmp.name, "absent.mp3"))
        self.assertEqual(code, 1)
        self.assertIn("Erreur", err)
        code, _, err = run("-f", os.path.join(self.music, "faux.mp3"))
        self.assertEqual(code, 1)

    def test_d_with_output_file(self):
        out_file = os.path.join(self.tmp.name, "playlist.xspf")
        code, out, err = run("-d", self.music, "-o", out_file)
        self.assertEqual(code, 0)
        self.assertIn("2 fichier(s) MP3/FLAC retenu(s)", out)
        self.assertIn("faux.mp3", err)                                   # le faux MP3 est signalé
        tracks = ET.parse(out_file).getroot().findall(f".//{{{XSPF_NS}}}track")
        self.assertEqual(len(tracks), 2)

    def test_d_default_playlist_in_current_folder(self):
        old = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, old)
        code, out, _ = run("-d", self.music)
        self.assertEqual(code, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, "default_playlist.xspf")))

    def test_d_missing_folder(self):
        code, _, err = run("-d", os.path.join(self.tmp.name, "n_existe_pas"))
        self.assertEqual(code, 1)
        self.assertIn("Erreur", err)

    def test_options_used_without_their_main_option(self):
        self.assertEqual(run("-f", self.mp3, "-o", "x.xspf")[0], 2)      # -o sans -d
        self.assertEqual(run("-f", self.mp3, "-s", "titre=x")[0], 2)     # -s sans -e
        self.assertEqual(run("-f", self.mp3, "-t", "1")[0], 2)           # -t sans -a

    def test_edit_with_s(self):
        code, out, _ = run("-e", self.mp3, "-s", "titre=Titre modifié", "-s", "genre=Jazz")
        self.assertEqual(code, 0)
        meta = extract_metadata(self.mp3)
        self.assertEqual((meta.title, meta.genre), ("Titre modifié", "Jazz"))

    def test_edit_with_invalid_value(self):
        code, _, err = run("-e", self.mp3, "-s", "date=hier")
        self.assertEqual(code, 1)
        self.assertEqual(extract_metadata(self.mp3).date, "2020")        # fichier inchangé

    def test_album_requires_album_tag(self):
        from library.tags import modifier_tags
        modifier_tags(self.mp3, {"album": ""})
        code, _, err = run("-a", self.mp3)
        self.assertEqual(code, 1)
        self.assertIn("tag album", err)

    def test_play_missing_playlist_or_file(self):
        self.assertEqual(run("-p", os.path.join(self.tmp.name, "absente.xspf"))[0], 1)
        self.assertEqual(run("-p", os.path.join(self.tmp.name, "absent.mp3"))[0], 1)

    def test_choisir_pistes(self):
        album = {"pistes": [{"numero": 1, "titre": "A"}, {"numero": 2, "titre": "Titre Test"}]}
        meta = extract_metadata(self.mp3)
        self.assertEqual([p["numero"] for p in cli.choisir_pistes(album, meta, "1,2")], [1, 2])
        self.assertEqual(cli.choisir_pistes(album, meta, None)[0]["numero"], 2)       # même titre que le tag
        with contextlib.redirect_stderr(io.StringIO()):                               # message « Piste ignorée »
            self.assertEqual(cli.choisir_pistes(album, meta, "9"), [])                # piste inexistante
        other = {"pistes": [{"numero": 1, "titre": "Autre"}]}
        self.assertEqual(cli.choisir_pistes(other, meta, None), [{"numero": 0, "titre": "Titre Test"}])

    def test_real_command_line(self):
        """Lancement comme le fait l'utilisateur : python3 cli.py -f fichier (depuis un autre dossier)."""
        script = os.path.join(helpers.SRC, "cli", "cli.py")
        done = subprocess.run([sys.executable, script, "-f", self.mp3], cwd=self.tmp.name,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("Titre Test", done.stdout)
        done = subprocess.run([sys.executable, script], cwd=self.tmp.name,
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()
