"""Interface graphique du projet MP3/FLAC.

Lancement depuis la racine du dépôt : python3 src/gui/gui.py
Dépendances : mutagen, pygame ; Pillow facultatif pour afficher les pochettes.
"""
from __future__ import annotations

import os
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import unicodedata
from io import BytesIO
from urllib.request import Request, urlopen

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from library import explorer
from library.metadata import MetadataError, extract_metadata
from library.playlist import load_playlist, save_playlist, tracks_from_paths
from library.tags import TAG_LABELS, TagError, current_tags, write_tags
from library.webapi import fetch_album_info, get_lyrics, USER_AGENT
from library.player import AudioPlayer, PlayerError

CREME = "#FAF7F2"
BEIGE = "#F2E5E3"
CARAMEL ="#B52B38"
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
        self.album_info =None
        self.cover_photo = None
        self.request_serial=0
        self.album_path = None
        self.album_meta =None
        self.album_track= None
        self.full_album = False
        self.selected_album_path = None
        self.status_var = tk.StringVar(value="Choisissez un dossier ou ouvrez une playlist XSPF.")
        self.now_var = tk.StringVar(value="Aucune lecture en cours")
        self._configure_style()
        self._build()
        self.root.protocol( "WM_DELETE_WINDOW", self.close)
        self.root.after(500, self._poll_player)

    def _configure_style(self):
        """Définit le thème (couleurs crème/caramel) des widgets ttk."""
        style= ttk.Style(self.root)
        style.theme_use("clam")
        style.configure( "TFrame", background=CREME)
        style.configure("TLabel", background=CREME, foreground=CHOCOLAT, font=("Arial", 10))
        style.configure("Title.TLabel", font=("Arial", 20,"bold"), background=CREME, foreground=CHOCOLAT)
        style.configure("TButton", font=("Arial", 10, "bold"), padding=(10, 8), background=CARAMEL, foreground=BLANC)
        style.map("TButton", background=[("active", BEIGE), ("disabled", BEIGE)], foreground=[("active", CHOCOLAT), ("disabled", CHOCOLAT)])
        style.configure("Secondary.TButton", background=BEIGE, foreground=CHOCOLAT)
        style.configure("TNotebook", background=CREME)
        style.configure("TNotebook.Tab", background=BEIGE, foreground=CHOCOLAT, padding=(12, 8))
        style.map("TNotebook.Tab",
                  background=[("selected", CARAMEL)],
                  foreground=[("selected", BLANC)],
                  expand=[("selected", (0, 0, 0,0))],
                  padding=[("selected", (12, 8))])

    def _build(self):
        """Construit tous les widgets : boutons, liste des morceaux, commandes de lecture, onglets, barre d'état."""
        header= ttk.Frame(self.root)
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
        right =ttk.Frame(content)
        content.add(left, weight=2)
        content.add(right, weight=3)

        ttk.Label(left,text="Morceaux", font=("Arial", 12, "bold")).pack(anchor="w", pady=(0, 6))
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
        meta_toolbar.pack(fill="x", pady=(8,5), padx=8)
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
        details =ttk.Frame(summary)
        details.pack(side="left", fill="both", expand=True)
        self.album_heading=ttk.Label(details, text="Aucun morceau", font=("Arial", 15, "bold"), wraplength=300)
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
        scroll=ttk.Scrollbar(frame, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=scroll.set)
        widget.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right",fill="y")
        return widget

    @staticmethod
    def _set_text(widget, text):
        """Remplace le contenu d'une zone de texte en lecture seule."""
        widget.configure(state="normal")
        widget.delete("1.0","end")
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

    def _set_files(self,paths, description):
        """Remplace la liste des morceaux (arrête la lecture, vide les caches) et sélectionne le premier."""
        self.stop()
        self.paths=list(paths)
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
                rejected= getattr(result, "rejected", [])
                errors =getattr(result, "errors", [])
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
        """Permet de choisir les morceaux et de créer une playlist XSPF."""

        if not self.paths:
            messagebox.showinfo(
                "Playlist vide",
                "Chargez d'abord des morceaux.",
                parent=self.root
            )
            return

        # Fenêtre de création de playlist
        window = tk.Toplevel(self.root)
        window.title("Créer une playlist")
        window.geometry("550x600")
        window.configure(bg=CREME)
        window.transient(self.root)
        window.grab_set()

        ttk.Label(
            window,
            text="Créer une playlist",
            style="Title.TLabel"
        ).pack(anchor="w", padx=20, pady=15)

        ttk.Label(
            window,
            text="Sélectionnez les morceaux à ajouter à votre playlist."
        ).pack(anchor="w", padx=20)

        variables = []
        selected_paths = []
        paths = list(self.paths)
        count_var = tk.StringVar()

        # Actualisation du nombre de morceaux sélectionnés
        def update_count():
            count = sum(var.get() for var in variables)
            count_var.set(
                f"{count} morceau(x) sélectionné(s) sur {len(paths)}"
            )

        # Sélectionner ou désélectionner tous les morceaux
        def select_all(value):
            for var in variables:
                var.set(value)
            update_count()

        actions=ttk.Frame(window)
        actions.pack(fill="x", padx=20, pady=10)

        ttk.Button(
            actions,
            text="Tout sélectionner",
            command=lambda: select_all(True),
            style="Secondary.TButton"
        ).pack(side="left", padx=(0, 5))

        ttk.Button(
            actions,
            text="Tout désélectionner",
            command=lambda: select_all(False),
            style="Secondary.TButton"
        ).pack(side="left")

        # Zone défilante contenant les morceaux
        container = ttk.Frame(window)
        container.pack(fill="both", expand=True, padx=20)

        canvas = tk.Canvas(
            container,
            bg=BLANC,
            highlightthickness=0
        )

        scrollbar = ttk.Scrollbar(
            container,
            orient="vertical",
            command=canvas.yview
        )

        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        tracks_frame = tk.Frame(canvas, bg=BLANC)

        frame_id = canvas.create_window(
            (0, 0),
            window=tracks_frame,
            anchor="nw"
        )

        tracks_frame.bind(
            "<Configure>",
            lambda event: canvas.configure(
                scrollregion=canvas.bbox("all")
            )
        )

        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(
                frame_id, width=event.width
            )
        )

        # Création d'une case à cocher pour chaque morceau
        for music_path in paths:
            var = tk.BooleanVar(master=window, value=True)
            variables.append(var)

            tk.Checkbutton(
                tracks_frame,
                text=os.path.basename(music_path),
                variable=var,
                command=update_count,
                bg=BLANC,
                fg=CHOCOLAT,
                activebackground=BEIGE,
                activeforeground=CHOCOLAT,
                selectcolor=BLANC,
                font=("Arial", 11),
                anchor="w"
            ).pack(fill="x",padx=10, pady=5)

        # Nombre de morceaux sélectionnés
        ttk.Label(
            window,
            textvariable=count_var
        ).pack(anchor="w", padx=20, pady=10)

        update_count()

        # Validation de la sélection
        def confirm():
            selected_paths.extend(
                music_path
                for music_path, var in zip(paths, variables)
                if var.get()
            )

            if not selected_paths:
                messagebox.showwarning(
                    "Playlist vide",
                    "Sélectionnez au moins un morceau.",
                    parent=window
                )
                return

            window.destroy()

        buttons = ttk.Frame(window)
        buttons.pack(fill="x", padx=20,pady=(0, 15))

        ttk.Button(
            buttons,
            text="Enregistrer la playlist",
            command=confirm
        ).pack(side="right")

        ttk.Button(
            buttons,
            text="Annuler",
            style="Secondary.TButton",
            command=window.destroy
        ).pack(side="right", padx=10)

        # Attend la validation ou la fermeture de la fenêtre
        self.root.wait_window(window)

        if not selected_paths:
            return

        # Choix du nom et de l'emplacement du fichier XSPF
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Enregistrer la playlist",
            defaultextension=".xspf",
            initialfile= "ma_playlist.xspf",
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
        path=self.selected_path()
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
            if self.notebook.index(self.notebook.select()) == 1 and meta.album:
                self.search_album()

    def _ensure_player(self):
        """Crée le lecteur audio à la première utilisation."""
        if self.player is None:
            self.player=AudioPlayer()
        return self.player

    def play_selected(self):
        """Joue le morceau sélectionné."""
        path= self.selected_path()
        print("Morceau sélectionné :", path)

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

            print("Lecture lancée")
            print("Lecteur actif :", self.player.is_playing())

        except (PlayerError, MetadataError, OSError) as exc:
            print("Erreur de lecture :", exc)
            messagebox.showerror(
                "Lecture impossible",
                friendly_error(exc),
                parent=self.root
            )
            return

        self.playing_index=self.selected_index()
        self.paused = False
        self.now_var.set(f"Lecture : {os.path.basename(path)}")
        print("Index du morceau :", self.playing_index)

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
        # Enchaîne les morceaux sans bloquer l'interface Tkinter.
        """Toutes les 500 ms : passe au morceau suivant quand le courant est fini (sans bloquer Tkinter)."""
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
            self.root.after(500, self._poll_player)

    def edit_tags(self):
        """Ouvre la fenêtre de modification des tags du morceau sélectionné."""
        path = self.selected_path()
        if not path:
            messagebox.showinfo("Tags", "Sélectionnez d'abord un morceau.", parent=self.root)
            return
        try:
            meta = self._metadata_for(path)
        except MetadataError as exc:
            messagebox.showerror("Tags", friendly_error(exc),parent=self.root)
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

    def _reset_album(self):
        """Invalide les résultats précédents et réinitialise la vue."""
        self.request_serial += 1
        self.album_info = self.album_meta = self.album_track = None
        self.full_album = False
        self.cover_label.configure(image="", text="♪", font=("Arial", 24), width=7, height=3)
        self.cover_photo =None
        self.album_heading.configure(text="Aucun morceau")
        self.album_details.configure(text="")
        self.album_btn.configure(state="normal")
        self.toggle_btn.configure(state="disabled", text="Afficher tout l’album")
        self._set_text(self.album_text, "Cliquez sur « Rechercher l’album ».")

    @staticmethod
    def _normalize_title(title):
        return "".join(c for c in unicodedata.normalize( "NFKD", title.casefold()) if c.isalnum())

    def search_album(self):
        """Récupère les pistes, la pochette et les paroles du seul morceau choisi."""
        path=self.selected_path()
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
        self._reset_album()
        serial = self.request_serial
        self.album_heading.configure(text=meta.title or Path(path).stem)
        self.album_details.configure(text=f"{meta.artist}\nAlbum : {meta.album}\nDurée : {meta.duration_str}")
        self.album_btn.configure(state="disabled")
        self._set_text(self.album_text, "Recherche de l’album et des paroles…")

        def worker():
            try:
                info =fetch_album_info(meta.album_artist or meta.artist, meta.album, with_lyrics=False)
                title = meta.title or Path(path).stem
                track = next((t for t in info.tracks if self._normalize_title(t.title) == self._normalize_title(title)), None)
                lyrics = get_lyrics(meta.artist or info.artist, track.title if track else title)
                if track:
                    track.lyrics = lyrics
                cover = None
                if Image is not None and info.cover_url:
                    try:
                        request = Request(info.cover_url, headers={"User-Agent": USER_AGENT})
                        with urlopen(request, timeout=10) as response:
                            data= response.read(10_000_001)
                        if len(data) <= 10_000_000:
                            with Image.open(BytesIO(data)) as img:
                                img.thumbnail((130, 130))
                                cover = img.convert("RGB")
                    except Exception:
                        pass
                result= (info, track,lyrics, cover, None)
            except Exception as exc:
                result = (None, None, None, None, exc)
            try:
                self.root.after(0, lambda: self._album_result(serial, path, meta, *result))
            except (RuntimeError, tk.TclError):
                pass
        threading.Thread(target=worker, daemon=True).start()

    def _album_result(self, serial, path, meta, info, track, lyrics, cover, error):
        if serial != self.request_serial or path != self.selected_path():
            return
        self.album_btn.configure(state="normal")
        if error:
            self._set_text(self.album_text, f"Recherche impossible : {friendly_error(error)}")
            return
        self.album_info, self.album_meta, self.album_track = info, meta, track
        self.album_lyrics = lyrics
        if cover is not None:
            self.cover_photo = ImageTk.PhotoImage(cover, master=self.root)
            self.cover_label.configure(image=self.cover_photo, text="", width=130, height=130)
        else:
            self.cover_label.configure(text="Sans\npochette", font=("Arial", 10), width=15, height=7)
        self.toggle_btn.configure(state="normal")
        self._render_album()
        self.status_var.set(f"Album trouvé : {info.title} — {len(info.tracks)} piste(s)")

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
