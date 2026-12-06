"""Test de lancement de l'interface graphique (gui/gui.py).

Ce test a besoin de tkinter ET d'un écran : sinon il est simplement ignoré.
Sous Linux sans écran (serveur, intégration continue) : xvfb-run python3 -m unittest discover -s src/tests-auto
"""
import importlib.util
import os
import tempfile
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


if __name__ == "__main__":
    unittest.main()
