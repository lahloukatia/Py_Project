"""Interface graphique du projet MP3/FLAC.

Lancement depuis la racine du dépôt : python3 src/gui/gui.py
Dépendances : mutagen, pygame ; Pillow facultatif pour afficher les pochettes.
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import unicodedata
from io import BytesIO

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from library import cover as covers
from library import explorer
from library.metadata import MetadataError, extract_metadata
from library.playlist import load_playlist, save_playlist, tracks_from_paths
from library.tags import TAG_LABELS, TagError, current_tags, write_tags
from library.webapi import fetch_album_info

# Compatibilité avec les deux versions du module webapi.
try:
    from library.webapi import chercher_paroles as get_lyrics
except ImportError:
    from library.webapi import get_lyrics
from library.player import AudioPlayer, PlayerError

CREME = "#FAF7F2"
BEIGE = "#F2E5E3"
CARAMEL = "#B52B38"
MARRON = "#801C2A"
CHOCOLAT = "#52151D"
BLANC = "#FFFDFA"


def friendly_error(error):
    """Texte lisible d'une exception (son message, ou son nom de classe s'il est vide)."""
    return str(error) or type(error).__name__


class MusicGUI:
    """Fenêtre principale : liste des morceaux, lecteur, métadonnées, édition des tags, album et paroles, playlists XSPF."""
    def __init__(self, root):
        """Crée la fenêtre, l'état de l'application (liste, lecteur, cache des métadonnées) et lance la surveillance du lecteur."""
        self.root = root
        self.root.title("Bibliothèque musicale MP3 / FLAC")
        self.root.geometry("1170x760")
        self.root.minsize(950, 620)
        self.root.configure(bg=CREME)
        self.paths = []
        self.directory = None
        self.player = None
        self.playing_index = None
        self.paused = False
        self.track_meta = {}
        self.album_info = None
        self.cover_photo = None
        self.local_cover = None          # pochette affichée (intégrée au fichier, déjà enregistrée ou validée)
        self.request_serial = 0
        self.album_results = queue.Queue()
        self.album_meta = None
        self.album_track = None
        self.album_lyrics = None
        self.full_album = False
        self.selected_album_path = None
        self.status_var = tk.StringVar(value="Choisissez un dossier ou ouvrez une playlist XSPF.")
        self.now_var = tk.StringVar(value="Aucune lecture en cours")
        self._configure_style()
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.player_job = self.root.after(500, self._poll_player)
        self.album_job = self.root.after(100, self._poll_album_results)

    def _configure_style(self):
        """Définit le thème (couleurs crème et bordeaux) des widgets ttk."""
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background=CREME)
        style.configure("TLabel", background=CREME, foreground=CHOCOLAT, font=("Arial", 10))
        style.configure("Title.TLabel", font=("Arial", 20, "bold"), background=CREME, foreground=CHOCOLAT)
        style.configure("TButton", font=("Arial", 10, "bold"), padding=(10, 8), background=CARAMEL, foreground=BLANC)
        style.map("TButton", background=[("active", BEIGE), ("disabled", BEIGE)], foreground=[("active", CHOCOLAT), ("disabled", CHOCOLAT)])
        style.configure("Secondary.TButton", background=BEIGE, foreground=CHOCOLAT)
        style.configure("TNotebook", background=CREME)
        style.configure("TNotebook.Tab", background=BEIGE, foreground=CHOCOLAT, padding=(12, 8))
        style.map("TNotebook.Tab",
                  background=[("selected", CARAMEL)],
                  foreground=[("selected", BLANC)],
                  expand=[("selected", (0, 0, 0, 0))],
                  padding=[("selected", (12, 8))])

    def _build(self):
        """Construit tous les widgets : boutons, liste des morceaux, commandes de lecture, onglets, barre d'état."""
        header = ttk.Frame(self.root)
        header.pack(fill="x", padx=18, pady=(15, 8))
        ttk.Label(header, text="Ma bibliothèque musicale", style="Title.TLabel").pack(anchor="w")
        ttk.Label(header, text="MP3 • FLAC • Playlists XSPF • Tags • Albums et paroles").pack(anchor="w", pady=(3, 0))

        actions = ttk.Frame(self.root)
        actions.pack(fill="x", padx=18, pady=8)
        ttk.Button(actions, text="Choisir un dossier", command=self.choose_folder).pack(side="left", padx=(0, 7))
        ttk.Button(actions, text="Ouvrir une playlist", command=self.open_playlist_dialog).pack(side="left", padx=7)
        ttk.Button(actions, text="Créer une Playlist", command=self.save_playlist_dialog).pack(side="left", padx=7)
        ttk.Button(actions, text="Actualiser", command=self.refresh).pack(side="left", padx=7)

        content = ttk.Panedwindow(self.root, orient="horizontal")
        content.pack(fill="both", expand=True, padx=18, pady=8)
        left = ttk.Frame(content)
        right = ttk.Frame(content)
        content.add(left, weight=2)
        content.add(right, weight=3)

        ttk.Label(left, text="Morceaux", font=("Arial", 12, "bold")).pack(anchor="w", pady=(0, 6))
        listframe = ttk.Frame(left)
        listframe.pack(fill="both", expand=True, padx=(0, 10))
        self.listbox = tk.Listbox(listframe, bg=BLANC, fg=CHOCOLAT, selectbackground=MARRON,
                                  selectforeground="white", font=("Arial", 10), relief="flat",
                                  highlightthickness=1, highlightbackground=CARAMEL, exportselection=False)
        scrollbar = ttk.Scrollbar(listframe, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scrollbar.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", self.show_selected)
        self.listbox.bind("<Double-Button-1>", lambda event: self.play_selected())

        controls = ttk.Frame(left)
        controls.pack(fill="x", pady=10)

        for label, fn in (("Lecture", self.play_selected), ("Pause", self.pause),
                          ("Reprendre", self.resume), ("Stop", self.stop)):
            ttk.Button(
                controls,
                text=label,
                command=fn,
                width=9
            ).pack(side="left", padx=(0, 5))

        ttk.Label(left, textvariable=self.now_var, wraplength=370).pack(anchor="w", pady=(0, 5))

        self.notebook = ttk.Notebook(right)
        self.notebook.pack(fill="both", expand=True)
        meta_tab = ttk.Frame(self.notebook)
        album_tab = ttk.Frame(self.notebook)
        self.notebook.add(meta_tab, text="Métadonnées")
        self.notebook.add(album_tab, text="Album et paroles")

        meta_toolbar = ttk.Frame(meta_tab)
        meta_toolbar.pack(fill="x", pady=(8, 5), padx=8)
        ttk.Button(meta_toolbar, text="Modifier les tags", command=self.edit_tags).pack(side="left")
        self.meta_text = self._text_area(meta_tab)
        self._set_text(self.meta_text, "Sélectionnez un morceau pour afficher ses métadonnées.")

        album_toolbar = ttk.Frame(album_tab)
        album_toolbar.pack(fill="x", pady=(8, 5), padx=8)
        self.album_btn = ttk.Button(album_toolbar, text="Rechercher l'album", command=self.search_album)
        self.album_btn.pack(side="left", padx=(0, 8))
        self.toggle_btn = ttk.Button(album_toolbar, text="Afficher tout l’album", command=self.toggle_album, state="disabled", style="Secondary.TButton")
        self.toggle_btn.pack(side="left")
        summary = ttk.Frame(album_tab)
        summary.pack(fill="x", padx=8, pady=8)
        self.cover_label = tk.Label(summary, text="♪", bg=BEIGE, fg=MARRON, font=("Arial", 24), width=7, height=3)
        self.cover_label.pack(side="left", padx=(0, 12))
        details = ttk.Frame(summary)
        details.pack(side="left", fill="both", expand=True)
        self.album_heading = ttk.Label(details, text="Aucun morceau", font=("Arial", 15, "bold"), wraplength=300)
        self.album_heading.pack(anchor="w")
        self.album_details = ttk.Label(details, text="", wraplength=300, justify="left")
        self.album_details.pack(anchor="w", pady=5)
        self.album_text = self._text_area(album_tab)
        self._set_text(self.album_text, "Sélectionnez un morceau, puis cliquez sur « Rechercher l'album ».\nLa recherche des paroles peut prendre du temps.")

        status = tk.Label(self.root, textvariable=self.status_var, bg=BEIGE, fg=CHOCOLAT,
                          anchor="w", padx=14, pady=9)
        status.pack(fill="x", side="bottom")

    def _text_area(self, parent):
        """Crée une zone de texte en lecture seule avec ascenseur et la renvoie."""
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        widget = tk.Text(frame, wrap="word", bg=BLANC, fg=CHOCOLAT, relief="flat",
                         font=("Arial", 10), padx=12, pady=12, state="disabled")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=scroll.set)
        widget.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        return widget

    @staticmethod
    def _set_text(widget, text):
        """Remplace le contenu d'une zone de texte en lecture seule."""
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def selected_index(self):
        """Indice du morceau sélectionné dans la liste, ou None."""
        selection = self.listbox.curselection()
        return selection[0] if selection else None

    def selected_path(self):
        """Chemin du morceau sélectionné, ou None."""
        index = self.selected_index()
        return self.paths[index] if index is not None and index < len(self.paths) else None

    def _set_files(self, paths, description):
        """Remplace la liste des morceaux (arrête la lecture, vide les caches) et sélectionne le premier."""
        self.stop()
        self.paths = list(paths)
        self.track_meta.clear()
        self.selected_album_path = None
        self._reset_album()
        self.listbox.delete(0, "end")
        for path in self.paths:
            self.listbox.insert("end", os.path.basename(path))
        self._set_text(self.meta_text, "Sélectionnez un morceau pour afficher ses métadonnées.")
        self._set_text(self.album_text, "Sélectionnez un morceau pour rechercher son album.")
        self.status_var.set(f"{description} — {len(self.paths)} morceau(x)")
        if self.paths:
            self.listbox.selection_set(0)
            self.show_selected()

    def choose_folder(self):
        """Boîte de dialogue de choix d'un dossier, puis exploration de celui-ci."""
        folder = filedialog.askdirectory(parent=self.root, title="Choisir un dossier de musique", initialdir=self.directory or str(Path.home()))
        if folder:
            self.load_directory(folder)

    def load_directory(self, folder):
        """Explore le dossier récursivement et affiche les MP3/FLAC valides (les faux fichiers sont comptés comme rejetés)."""
        try:
            if hasattr(explorer, "explore"):
                result = explorer.explore(folder)
                paths = result.files
                rejected = getattr(result, "rejected", [])
                errors = getattr(result, "errors", [])
            else:
                paths = explorer.scan_directory(folder)
                rejected = []
                errors = []
        except (OSError, ValueError) as exc:
            messagebox.showerror("Exploration impossible", friendly_error(exc), parent=self.root)
            return
        self.directory = folder
        self._set_files(paths, f"Dossier : {folder}")
        if errors or rejected:
            self.status_var.set(f"{len(paths)} morceau(x) • {len(rejected)} fichier(s) rejeté(s) • {len(errors)} erreur(s) de parcours")
        if not paths:
            messagebox.showinfo("Aucun fichier audio", "Aucun MP3/FLAC valide trouvé dans ce dossier.", parent=self.root)

    def refresh(self):
        """Relance l'exploration du dossier courant."""
        if self.directory:
            self.load_directory(self.directory)
        else:
            self.status_var.set("Ouvrez un dossier pour actualiser son contenu.")

    def open_playlist_dialog(self):
        """Boîte de dialogue de choix d'une playlist XSPF à ouvrir."""
        path = filedialog.askopenfilename(parent=self.root, title="Ouvrir une playlist XSPF",
                                          filetypes=[("Playlists XSPF", "*.xspf"), ("Tous les fichiers", "*.*")])
        if path:
            self.open_playlist(path)

    def open_playlist(self, path):
        """Charge une playlist XSPF (chemins absolus, relatifs ou file://) et signale les fichiers manquants."""
        try:
            raw_paths = load_playlist(path)
        except Exception as exc:
            messagebox.showerror("Playlist invalide", friendly_error(exc), parent=self.root)
            return
        # Résout les chemins relatifs, sans changer le module playlist.py du groupe.
        base = os.path.dirname(os.path.abspath(path))
        paths = []
        for item in raw_paths:
            if item.startswith("file://"):
                from urllib.parse import unquote, urlparse
                item = unquote(urlparse(item).path)
            if not os.path.isabs(item):
                item = os.path.join(base, item)
            paths.append(os.path.normpath(item))
        available = [p for p in paths if os.path.isfile(p)]
        missing = len(paths) - len(available)
        self.directory = None
        self._set_files(available, f"Playlist : {os.path.basename(path)}")
        if missing:
            messagebox.showwarning("Fichiers manquants", f"{missing} morceau(x) de cette playlist sont introuvables.\n\nLes chemins enregistrés peuvent provenir d'un autre ordinateur ou système (Windows / WSL).", parent=self.root)
        if not paths:
            messagebox.showinfo("Playlist vide", "Ce fichier XSPF ne contient aucune piste.", parent=self.root)

    def save_playlist_dialog(self):
        """Crée une playlist XSPF par glisser-déposer."""
        if not self.paths:
            messagebox.showinfo("Playlist vide", "Chargez d'abord des morceaux.", parent=self.root)
            return

        window = tk.Toplevel(self.root)
        window.title("Créer une playlist")
        window.geometry("900x600")
        window.minsize(700, 450)
        window.configure(bg=CREME)
        window.transient(self.root)
        window.grab_set()

        available = list(self.paths)
        playlist = []
        selected_paths = []
        count_var = tk.StringVar(master=window)

        ttk.Label(window, text="Créer une playlist", style="Title.TLabel").pack(anchor="w", padx=20, pady=15)
        ttk.Label(window, text="Glissez les morceaux vers la playlist ou utilisez les flèches.\nVous pouvez aussi modifier leur ordre en les faisant glisser.").pack(anchor="w", padx=20)

        container = ttk.Frame(window)
        container.pack(fill="both", expand=True, padx=20, pady=15)
        container.columnconfigure(0, weight=1, uniform="lists")
        container.columnconfigure(2, weight=1, uniform="lists")
        container.rowconfigure(0, weight=1)

        def create_list(column, title):
            frame = ttk.Frame(container)
            frame.grid(row=0, column=column, sticky="nsew")
            ttk.Label(frame, text=title, font=("Arial", 12, "bold")).pack(anchor="w", pady=8)
            box = tk.Listbox(frame, bg=BLANC, fg=CHOCOLAT,
                             selectbackground=MARRON, selectforeground=BLANC,
                             font=("Arial", 11), exportselection=False,
                             highlightthickness=1, highlightbackground=CARAMEL)
            scroll = ttk.Scrollbar(frame, orient="vertical", command=box.yview)
            box.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            box.pack(side="left", fill="both", expand=True)
            return box

        available_list = create_list(0, "Morceaux disponibles")
        playlist_list = create_list(2, "Ma playlist")

        def refresh_lists():
            available_list.delete(0, "end")
            playlist_list.delete(0, "end")
            for path in available:
                available_list.insert("end", os.path.basename(path))
            for i, path in enumerate(playlist, 1):
                playlist_list.insert("end", f"{i}. {os.path.basename(path)}")
            count_var.set(f"{len(playlist)} morceau(x) dans la playlist")

        def add_track():
            selection = available_list.curselection()
            if selection:
                playlist.append(available.pop(selection[0]))
                refresh_lists()

        def remove_track():
            selection = playlist_list.curselection()
            if selection:
                available.append(playlist.pop(selection[0]))
                refresh_lists()

        def add_all():
            playlist.extend(available)
            available.clear()
            refresh_lists()

        def remove_all():
            available.extend(playlist)
            playlist.clear()
            refresh_lists()

        controls = ttk.Frame(container)
        controls.grid(row=0, column=1, padx=12)
        for text, command in ((">", add_track), ("<", remove_track),
                              (">>", add_all), ("<<", remove_all)):
            ttk.Button(controls, text=text, command=command, width=5).pack(pady=5)

        drag = {"source": None, "index": None, "x": 0, "y": 0, "moving": False}

        def start_drag(event):
            source = event.widget
            drag.update(source=None, index=None, moving=False)
            if not source.size():
                return
            index = source.nearest(event.y)
            bounds = source.bbox(index)
            if bounds and bounds[1] <= event.y < bounds[1] + bounds[3]:
                drag.update(source=source, index=index, x=event.x_root, y=event.y_root)

        def move_drag(event):
            if drag["source"] is not None:
                if abs(event.x_root - drag["x"]) > 5 or abs(event.y_root - drag["y"]) > 5:
                    drag["moving"] = True
                    event.widget.configure(cursor="fleur")
            return "break"

        def is_inside(widget, event):
            x, y = widget.winfo_rootx(), widget.winfo_rooty()
            return (x <= event.x_root < x + widget.winfo_width()
                    and y <= event.y_root < y + widget.winfo_height())

        def drop_index(widget, event):
            if not widget.size():
                return 0
            y = event.y_root - widget.winfo_rooty()
            index = widget.nearest(y)
            bounds = widget.bbox(index)
            if bounds and y > bounds[1] + bounds[3] / 2:
                index += 1
            return index

        def drop_track(event):
            source, index, moving = drag["source"], drag["index"], drag["moving"]
            drag.update(source=None, index=None, moving=False)
            event.widget.configure(cursor="")
            if source is None or index is None or not moving:
                return

            if source == available_list and is_inside(playlist_list, event):
                position = drop_index(playlist_list, event)
                playlist.insert(position, available.pop(index))
            elif source == playlist_list and is_inside(available_list, event):
                available.append(playlist.pop(index))
            elif source == playlist_list and is_inside(playlist_list, event):
                position = drop_index(playlist_list, event)
                path = playlist.pop(index)
                if position > index:
                    position -= 1
                playlist.insert(position, path)
            else:
                return "break"
            refresh_lists()
            return "break"

        for box in (available_list, playlist_list):
            box.bind("<ButtonPress-1>", start_drag)
            box.bind("<B1-Motion>", move_drag)
            box.bind("<ButtonRelease-1>", drop_track)

        def double_click(event):
            source = event.widget
            if not source.size():
                return "break"
            index = source.nearest(event.y)
            bounds = source.bbox(index)
            if not bounds or not bounds[1] <= event.y < bounds[1] + bounds[3]:
                return "break"
            drag.update(source=None, index=None, moving=False)
            source.selection_clear(0, "end")
            source.selection_set(index)
            if source == available_list:
                add_track()
            else:
                remove_track()
            return "break"

        for box in (available_list, playlist_list):
            box.bind("<Double-Button-1>", double_click)

        ttk.Label(window, textvariable=count_var).pack(anchor="w", padx=20, pady=10)
        refresh_lists()

        def confirm():
            if not playlist:
                messagebox.showwarning("Playlist vide", "Ajoutez au moins un morceau.", parent=window)
                return
            selected_paths.extend(playlist)
            window.destroy()

        buttons = ttk.Frame(window)
        buttons.pack(fill="x", padx=20, pady=(0, 15))
        ttk.Button(buttons, text="Enregistrer la playlist", command=confirm).pack(side="right")
        ttk.Button(buttons, text="Annuler", style="Secondary.TButton", command=window.destroy).pack(side="right", padx=10)
        self.root.wait_window(window)

        if not selected_paths:
            return

        # Choix du nom et de l'emplacement du fichier XSPF
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Enregistrer la playlist",
            defaultextension=".xspf",
            initialfile="ma_playlist.xspf",
            filetypes=[("Playlists XSPF", "*.xspf")]
        )

        if not path:
            return

        # Extraction des métadonnées des morceaux choisis uniquement
        tracks, errors = tracks_from_paths(selected_paths)

        if not tracks:
            messagebox.showerror(
                "Enregistrement impossible",
                "Aucun morceau lisible à enregistrer.",
                parent=self.root
            )
            return

        try:
            save_playlist(tracks, path, title=Path(path).stem)

        except (OSError, ValueError) as exc:
            messagebox.showerror(
                "Enregistrement impossible",
                friendly_error(exc),
                parent=self.root
            )
            return

        self.status_var.set(
            f"Playlist enregistrée : {path} ({len(tracks)} piste(s))"
        )

        if errors:
            messagebox.showwarning(
                "Morceaux ignorés",
                f"{len(errors)} fichier(s) illisible(s) "
                "n'ont pas été ajoutés.",
                parent=self.root
            )

    def _metadata_for(self, path):
        """Métadonnées d'un fichier, lues une seule fois puis gardées en cache."""
        if path not in self.track_meta:
            self.track_meta[path] = extract_metadata(path)
        return self.track_meta[path]

    def show_selected(self, event=None):
        """Affiche les métadonnées du morceau sélectionné dans l'onglet « Métadonnées »."""
        path = self.selected_path()
        if not path:
            return
        try:
            meta = self._metadata_for(path)
        except MetadataError as exc:
            self._set_text(self.meta_text, friendly_error(exc))
            self.selected_album_path = None
            self._reset_album()
            return
        self._set_text(self.meta_text, str(meta) + f"\nChemin complet : {meta.path}")
        if path != self.selected_album_path:
            self.selected_album_path = path
            self._reset_album()
            self.album_heading.configure(text=meta.title or Path(path).stem)
            self.album_details.configure(text=f"{meta.artist}\nAlbum : {meta.album or 'Inconnu'}\nDurée : {meta.duration_str}")
            self._load_local_cover(path)
            if self.notebook.index(self.notebook.select()) == 1 and meta.album:
                self.search_album()

    def _ensure_player(self):
        """Crée le lecteur audio à la première utilisation."""
        if self.player is None:
            self.player = AudioPlayer()
        return self.player

    def play_selected(self):
        """Joue le morceau sélectionné."""
        path = self.selected_path()

        if not path:
            messagebox.showinfo(
                "Lecture",
                "Sélectionnez d'abord un morceau.",
                parent=self.root
            )
            return

        try:
            extract_metadata(path)
            self._ensure_player().play(path)
        except (PlayerError, MetadataError, OSError) as exc:
            self.stop()
            messagebox.showerror(
                "Lecture impossible",
                friendly_error(exc),
                parent=self.root
            )
            return

        self.playing_index = self.selected_index()
        self.paused = False
        self.now_var.set(f"Lecture : {os.path.basename(path)}")

    def pause(self):
        """Met la lecture en pause."""
        if self.player and self.playing_index is not None and not self.paused:
            self.player.pause()
            self.paused = True
            self.now_var.set("Lecture en pause")

    def resume(self):
        """Reprend la lecture après une pause."""
        if self.player and self.playing_index is not None and self.paused:
            self.player.resume()
            self.paused = False
            self.now_var.set(f"Lecture : {os.path.basename(self.paths[self.playing_index])}")

    def stop(self):
        """Arrête la lecture."""
        if self.player:
            self.player.stop()
        self.playing_index = None
        self.paused = False
        self.now_var.set("Aucune lecture en cours")

    def _poll_player(self):
        """Toutes les 500 ms, passe au morceau suivant lorsque le courant est terminé."""
        try:
            if self.player and self.playing_index is not None and not self.paused and not self.player.is_playing():
                next_index = self.playing_index + 1
                if next_index < len(self.paths):
                    self.listbox.selection_clear(0, "end")
                    self.listbox.selection_set(next_index)
                    self.listbox.see(next_index)
                    self.show_selected()
                    self.play_selected()
                else:
                    self.stop()
        except Exception as exc:
            self.stop()
            self.status_var.set(f"Erreur de lecture : {friendly_error(exc)}")
        finally:
            self.player_job = self.root.after(500, self._poll_player)

    def edit_tags(self):
        """Ouvre la fenêtre de modification des tags du morceau sélectionné."""
        path = self.selected_path()
        if not path:
            messagebox.showinfo("Tags", "Sélectionnez d'abord un morceau.", parent=self.root)
            return
        try:
            meta = self._metadata_for(path)
        except MetadataError as exc:
            messagebox.showerror("Tags", friendly_error(exc), parent=self.root)
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Modifier les métadonnées")
        dialog.configure(bg=CREME)
        dialog.geometry("540x490")
        dialog.transient(self.root)
        dialog.grab_set()
        ttk.Label(dialog, text=os.path.basename(path), font=("Arial", 12, "bold"), wraplength=480).pack(pady=14)
        form = ttk.Frame(dialog)
        form.pack(fill="both", expand=True, padx=22)
        entries = {}
        for row, (key, value) in enumerate(current_tags(meta).items()):
            ttk.Label(form, text=TAG_LABELS.get(key, key)).grid(row=row, column=0, sticky="w", pady=6)
            entry = ttk.Entry(form, width=45)
            entry.insert(0, value)
            entry.grid(row=row, column=1, sticky="ew", padx=(12, 0), pady=6)
            entries[key] = entry
        form.columnconfigure(1, weight=1)

        def save():
            """Enregistre les tags modifiés dans le fichier puis rafraîchit l'affichage."""
            old = current_tags(meta)
            changes = {key: widget.get().strip() for key, widget in entries.items()
                       if widget.get().strip() != old[key]}
            if not changes:
                dialog.destroy()
                return
            if self.playing_index is not None and self.paths[self.playing_index] == path:
                self.stop()
            try:
                updated = write_tags(path, changes)
            except (TagError, MetadataError, OSError) as exc:
                messagebox.showerror("Écriture impossible", friendly_error(exc), parent=dialog)
                return
            self.track_meta[path] = updated
            self.selected_album_path = None
            self.show_selected()
            self.status_var.set(f"Tags enregistrés : {os.path.basename(path)}")
            dialog.destroy()
        ttk.Button(dialog, text="Enregistrer les modifications", command=save).pack(pady=14)

    def _display_cover(self, cover):
        """Affiche une pochette (objet library.cover.Cover) dans l'onglet Album.

        Renvoie False si l'image ne peut pas être affichée (Pillow absent ou image illisible).
        """
        if Image is None or ImageTk is None:
            return False
        try:
            with Image.open(BytesIO(cover.data)) as img:
                img.thumbnail((130, 130))
                photo = ImageTk.PhotoImage(img.convert("RGB"), master=self.root)
        except Exception:
            return False
        self.cover_photo = photo
        self.cover_label.configure(image=photo, text="", width=130, height=130)
        return True

    def _no_cover(self):
        """Indique qu'aucune pochette n'est disponible."""
        self.cover_label.configure(image="", text="Sans\npochette", font=("Arial", 10), width=15, height=7)
        self.cover_photo = None

    def _load_local_cover(self, path):
        """Cherche la pochette d'un morceau sans réseau : image intégrée au fichier, sinon image du dossier.

        Une pochette intégrée est affichée puis enregistrée dans le dossier de l'album (cover.jpg/png).
        """
        folder = os.path.dirname(path)
        message = None
        try:
            cover = covers.extract_cover(path)
            if cover is not None:
                try:
                    saved = covers.save_cover(cover, folder)
                    message = f"Pochette extraite du fichier et enregistrée : {saved}"
                except covers.CoverError as exc:
                    message = f"Pochette extraite, mais non enregistrée : {exc}"
            else:
                saved = covers.find_saved_cover(folder)
                if saved:
                    cover = covers.load_cover_file(saved)
                    message = f"Pochette du dossier : {os.path.basename(saved)}"
        except covers.CoverError as exc:
            self.status_var.set(f"Pochette illisible : {exc}")
            return
        if cover is not None and self._display_cover(cover):
            self.local_cover = cover
            if message:
                self.status_var.set(message)

    def _confirm_cover(self, cover):
        """Montre une pochette téléchargée et demande à l'utilisateur de la valider. Renvoie True/False."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Valider la pochette")
        dialog.configure(bg=CREME, padx=16, pady=14)
        dialog.transient(self.root)
        answer = {"ok": False}
        ttk.Label(dialog, text="Cette pochette a été trouvée sur Internet.\nLa conserver pour cet album ?",
                  justify="center").pack(pady=(0, 10))
        preview = None
        if Image is not None and ImageTk is not None:
            try:
                with Image.open(BytesIO(cover.data)) as img:
                    img.thumbnail((300, 300))
                    preview = ImageTk.PhotoImage(img.convert("RGB"), master=dialog)
            except Exception:
                preview = None
        if preview is not None:
            tk.Label(dialog, image=preview, bg=CREME).pack(pady=(0, 10))
            dialog.preview = preview               # garde une référence, sinon l'image disparaît
        buttons = ttk.Frame(dialog)
        buttons.pack()

        def choose(value):
            answer["ok"] = value
            dialog.destroy()
        ttk.Button(buttons, text="Valider", command=lambda: choose(True)).pack(side="left", padx=6)
        ttk.Button(buttons, text="Refuser", style="Secondary.TButton",
                   command=lambda: choose(False)).pack(side="left", padx=6)
        dialog.protocol("WM_DELETE_WINDOW", lambda: choose(False))
        dialog.grab_set()
        self.root.wait_window(dialog)
        return answer["ok"]

    def _reset_album(self, keep_cover=False):
        """Invalide les résultats précédents et réinitialise la vue.

        keep_cover=True conserve la pochette déjà affichée (celle du fichier ou du dossier).
        """
        self.request_serial += 1
        self.album_info = self.album_meta = self.album_track = None
        self.album_lyrics = None
        self.full_album = False
        if not keep_cover:
            self.local_cover = None
            self.cover_label.configure(image="", text="♪", font=("Arial", 24), width=7, height=3)
            self.cover_photo = None
        self.album_heading.configure(text="Aucun morceau")
        self.album_details.configure(text="")
        self.album_btn.configure(state="normal")
        self.toggle_btn.configure(state="disabled", text="Afficher tout l’album")
        self._set_text(self.album_text, "Cliquez sur « Rechercher l’album ».")

    @staticmethod
    def _normalize_title(title):
        return "".join(c for c in unicodedata.normalize("NFKD", title.casefold()) if c.isalnum())

    def search_album(self):
        """Récupère les pistes, la pochette et les paroles du seul morceau choisi."""
        path = self.selected_path()
        if not path:
            return
        try:
            meta = self._metadata_for(path)
        except MetadataError as exc:
            messagebox.showerror("Album", friendly_error(exc), parent=self.root)
            return
        if not meta.album:
            messagebox.showinfo("Album", "Le tag album est manquant.", parent=self.root)
            return
        self._reset_album(keep_cover=True)
        need_cover = self.local_cover is None       # on ne télécharge que si le fichier/dossier n'a pas de pochette
        serial = self.request_serial
        self.album_heading.configure(text=meta.title or Path(path).stem)
        self.album_details.configure(text=f"{meta.artist}\nAlbum : {meta.album}\nDurée : {meta.duration_str}")
        self.album_btn.configure(state="disabled")
        self._set_text(self.album_text, "Recherche de l’album et des paroles…")

        def worker():
            try:
                info = fetch_album_info(meta.album_artist or meta.artist, meta.album, with_lyrics=False)
                title = meta.title or Path(path).stem
                track = next((t for t in info.tracks if self._normalize_title(t.title) == self._normalize_title(title)), None)
                lyrics = get_lyrics(meta.artist or info.artist, track.title if track else title)
                if track:
                    track.lyrics = lyrics
                cover = None
                if need_cover and info.cover_url:
                    try:
                        cover = covers.download_cover(info.cover_url, timeout=10)
                    except covers.CoverError:
                        cover = None
                result = (info, track, lyrics, cover, None)
            except Exception as exc:
                result = (None, None, None, None, exc)
            self.album_results.put((serial, path, meta, *result))
        threading.Thread(target=worker, daemon=True).start()

    def _poll_album_results(self):
        """Traite les résultats réseau dans le thread principal de Tkinter."""
        try:
            while True:
                result = self.album_results.get_nowait()
                self._album_result(*result)
        except queue.Empty:
            pass
        finally:
            self.album_job = self.root.after(100, self._poll_album_results)

    def _album_result(self, serial, path, meta, info, track, lyrics, cover, error):
        if serial != self.request_serial or path != self.selected_path():
            return
        self.album_btn.configure(state="normal")
        if error:
            self._set_text(self.album_text, f"Recherche impossible : {friendly_error(error)}")
            return
        self.album_info, self.album_meta, self.album_track = info, meta, track
        self.album_lyrics = lyrics
        self.toggle_btn.configure(state="normal")
        self._render_album()
        status = f"Album trouvé : {info.title} — {len(info.tracks)} piste(s)"
        if self.local_cover is None:
            # pas de pochette dans le fichier ni dans le dossier : celle d'Internet doit être validée
            if cover is not None and self._display_cover(cover) and self._confirm_cover(cover):
                try:
                    saved = covers.save_cover(cover, os.path.dirname(path))
                    self.local_cover = cover
                    status += f" — pochette enregistrée : {saved}"
                except covers.CoverError as exc:
                    messagebox.showerror("Pochette", str(exc), parent=self.root)
            if self.local_cover is None:
                self._no_cover()
        self.status_var.set(status)

    def toggle_album(self):
        if self.album_info is not None:
            self.full_album = not self.full_album
            self._render_album()

    def _render_album(self):
        info, meta = self.album_info, self.album_meta
        if self.full_album:
            self.toggle_btn.configure(text="Revenir au morceau")
            self.album_heading.configure(text=info.title)
            self.album_details.configure(text=f"{info.artist}\n{len(info.tracks)} morceaux • {info.date or 'Date inconnue'}")
            lines = ["MORCEAUX DE L’ALBUM", ""]
            for track in info.tracks:
                minutes, seconds = divmod(int(round(track.duration or 0)), 60)
                marker = "▶" if track is self.album_track else "  "
                lines.append(f"{marker} {track.position}. {track.title}   [{minutes}:{seconds:02d}]\n")
            self._set_text(self.album_text, "\n".join(lines))
        else:
            self.toggle_btn.configure(text="Afficher tout l’album")
            title = meta.title or Path(meta.path).stem
            self.album_heading.configure(text=title)
            self.album_details.configure(text=f"{meta.artist or info.artist}\nAlbum : {info.title}\nDurée : {meta.duration_str}")
            self._set_text(self.album_text, f"PAROLES DE {title}\n\n{self.album_lyrics or 'Paroles introuvables.'}")

    def close(self):
        """Arrête le lecteur et ferme la fenêtre."""
        self.request_serial += 1
        self.root.after_cancel(self.player_job)
        self.root.after_cancel(self.album_job)
        if self.player:
            try:
                self.player.close()
            except Exception:
                pass
        self.root.destroy()


def main():
    """Lance l'interface graphique."""
    root = tk.Tk()
    MusicGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
