"""Test de lancement de l'interface graphique (gui/gui.py).

Ce test a besoin de tkinter ET d'un écran : sinon il est simplement ignoré.
Sous Linux sans écran (serveur, intégration continue) : xvfb-run python3 -m unittest discover -s src/tests-auto
"""
import importlib.util
import os
import tempfile
import types
import unittest

import helpers

try:
    import tkinter as tk
except ImportError:
    tk = None


def open_root():
    """Crée une fenêtre Tk invisible, ou renvoie None s'il n'y a pas d'écran."""
    if tk is None:
        return None
    try:
        root = tk.Tk()
    except tk.TclError:
        return None
    root.withdraw()
    return root


@unittest.skipIf(tk is None, "tkinter n'est pas installé")
class GuiTests(unittest.TestCase):
    def setUp(self):
        self.root = open_root()
        if self.root is None:
            self.skipTest("pas d'écran disponible")
        self.addCleanup(self.root.destroy)
        spec = importlib.util.spec_from_file_location("gui_module", os.path.join(helpers.SRC, "gui", "gui.py"))
        self.gui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.gui)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_window_opens_explores_and_closes(self):
        helpers.copy_sample(self.tmp.name, "mp3", "un.mp3")
        helpers.copy_sample(self.tmp.name, "flac", os.path.join("sous", "deux.flac"))
        helpers.write_text(os.path.join(self.tmp.name, "faux.mp3"))
        app = self.gui.MusicGUI(self.root)
        app.load_directory(self.tmp.name)
        self.root.update()
        self.assertEqual(len(app.paths), 2)                           # le faux MP3 est refusé
        app.listbox.selection_set(0)
        app.show_selected()
        self.root.update()
        app.stop()


    # ----- pochettes (cover) -----
    def _open_with_track(self, embed=False):
        """Ouvre la GUI sur un dossier contenant un MP3 (avec ou sans pochette intégrée)."""
        path = helpers.copy_sample(self.tmp.name, "mp3", "un.mp3")
        if embed:
            helpers.embed_cover(path, helpers.JPEG_BYTES)
        app = self.gui.MusicGUI(self.root)
        self.addCleanup(app.stop)
        app.load_directory(self.tmp.name)
        self.root.update()
        app.listbox.selection_set(0)
        app.show_selected()
        self.root.update()
        return app, path

    def _fake_album_result(self, app, path, cover):
        """Simule le retour de la recherche d'album (réseau) avec une pochette téléchargée."""
        info = types.SimpleNamespace(title="Album", artist="Artiste", date="2026", tracks=[])
        meta = app._metadata_for(path)
        app._album_result(app.request_serial, path, meta, info, None, "paroles", cover, None)

    def test_embedded_cover_is_displayed_and_saved_in_album_folder(self):
        app, _ = self._open_with_track(embed=True)
        self.assertIsNotNone(app.local_cover)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, "cover.jpg")))

    def test_track_without_cover_has_no_cover_and_nothing_is_saved(self):
        app, _ = self._open_with_track(embed=False)
        self.assertIsNone(app.local_cover)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "cover.jpg")))

    def test_cover_already_saved_in_folder_is_reused(self):
        with open(os.path.join(self.tmp.name, "cover.png"), "wb") as handle:
            handle.write(helpers.PNG_BYTES)
        app, _ = self._open_with_track(embed=False)
        self.assertIsNotNone(app.local_cover)

    def test_downloaded_cover_is_saved_only_if_user_accepts(self):
        from library.cover import Cover
        cover = Cover(data=helpers.JPEG_BYTES, mime="image/jpeg", extension=".jpg")
        app, path = self._open_with_track(embed=False)
        app._confirm_cover = lambda c: True
        self._fake_album_result(app, path, cover)
        self.assertIsNotNone(app.local_cover)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp.name, "cover.jpg")))

    def test_downloaded_cover_refused_by_user_is_not_saved(self):
        from library.cover import Cover
        cover = Cover(data=helpers.JPEG_BYTES, mime="image/jpeg", extension=".jpg")
        app, path = self._open_with_track(embed=False)
        app._confirm_cover = lambda c: False
        self._fake_album_result(app, path, cover)
        self.assertIsNone(app.local_cover)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "cover.jpg")))


if __name__ == "__main__":
    unittest.main()
