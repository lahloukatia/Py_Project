"""Tests de library/cover.py : extraction, enregistrement et téléchargement de la pochette.

Aucun accès Internet : le téléchargement est testé avec de fausses réponses.
"""
import io
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

import helpers
from library import cover
from library.cover import Cover, CoverError


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class DetectTests(unittest.TestCase):
    def test_detect_image_type(self):
        self.assertEqual(cover.detect_image_type(helpers.JPEG_BYTES), ("image/jpeg", ".jpg"))
        self.assertEqual(cover.detect_image_type(helpers.PNG_BYTES), ("image/png", ".png"))
        self.assertIsNone(cover.detect_image_type(b"<html>erreur 404</html>"))
        self.assertIsNone(cover.detect_image_type(b""))


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_extract_from_mp3_and_flac(self):
        for kind, data, ext in (("mp3", helpers.JPEG_BYTES, ".jpg"), ("flac", helpers.PNG_BYTES, ".png"),
                                ("flac", helpers.JPEG_BYTES, ".jpg"), ("mp3", helpers.PNG_BYTES, ".png")):
            path = helpers.copy_sample(self.tmp.name, kind, name=f"c_{ext[1:]}.{kind}")
            helpers.embed_cover(path, data)
            found = cover.extract_cover(path)
            self.assertEqual(found.data, data, path)
            self.assertEqual(found.extension, ext, path)

    def test_no_cover_returns_none(self):
        self.assertIsNone(cover.extract_cover(helpers.SAMPLE_MP3))
        self.assertIsNone(cover.extract_cover(helpers.SAMPLE_FLAC))

    def test_mp3_without_any_tag(self):
        path = helpers.copy_sample(self.tmp.name, "mp3")
        helpers.remove_all_tags(path)
        self.assertIsNone(cover.extract_cover(path))

    def test_embedded_data_that_is_not_an_image_is_ignored(self):
        for kind in ("mp3", "flac"):
            path = helpers.copy_sample(self.tmp.name, kind, name="bizarre." + kind)
            helpers.embed_cover(path, b"ceci n'est pas une image")
            self.assertIsNone(cover.extract_cover(path), kind)

    def test_front_cover_is_preferred(self):
        for kind in ("mp3", "flac"):
            path = helpers.copy_sample(self.tmp.name, kind, name="deux." + kind)
            helpers.embed_cover(path, helpers.PNG_BYTES, picture_type=0)      # « autre »
            helpers.embed_cover(path, helpers.JPEG_BYTES, picture_type=3)     # « face avant »
            self.assertEqual(cover.extract_cover(path).data, helpers.JPEG_BYTES, kind)

    def test_errors(self):
        with self.assertRaises(CoverError):
            cover.extract_cover(os.path.join(self.tmp.name, "absent.mp3"))
        with self.assertRaises(CoverError):
            cover.extract_cover(helpers.write_text(os.path.join(self.tmp.name, "notes.txt")))
        with self.assertRaises(CoverError):
            cover.extract_cover(helpers.write_text(os.path.join(self.tmp.name, "faux.flac")))


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = self.tmp.name
        self.jpg = Cover(helpers.JPEG_BYTES, "image/jpeg", ".jpg")
        self.png = Cover(helpers.PNG_BYTES, "image/png", ".png")

    def test_save_in_album_folder(self):
        path = cover.save_cover(self.jpg, self.folder)
        self.assertEqual(path, os.path.join(self.folder, "cover.jpg"))
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), helpers.JPEG_BYTES)
        self.assertEqual(cover.save_cover(self.png, tempfile.mkdtemp(dir=self.folder)).endswith("cover.png"), True)

    def test_existing_cover_is_not_overwritten(self):
        first = cover.save_cover(self.jpg, self.folder)
        again = cover.save_cover(self.png, self.folder)                 # une pochette existe déjà
        self.assertEqual(again, first)
        with open(first, "rb") as handle:
            self.assertEqual(handle.read(), helpers.JPEG_BYTES)

    def test_overwrite(self):
        cover.save_cover(self.jpg, self.folder)
        path = cover.save_cover(self.png, self.folder, overwrite=True)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), helpers.PNG_BYTES)

    def test_missing_folder(self):
        with self.assertRaises(CoverError):
            cover.save_cover(self.jpg, os.path.join(self.folder, "n_existe_pas"))

    def test_find_saved_cover(self):
        self.assertIsNone(cover.find_saved_cover(self.folder))
        self.assertIsNone(cover.find_saved_cover(os.path.join(self.folder, "n_existe_pas")))
        helpers.write_text(os.path.join(self.folder, "notes.txt"))
        helpers.write_text(os.path.join(self.folder, "photo.jpg"), "pas une pochette connue")
        self.assertIsNone(cover.find_saved_cover(self.folder))
        helpers.write_text(os.path.join(self.folder, "Folder.PNG"), "x")
        self.assertEqual(os.path.basename(cover.find_saved_cover(self.folder)), "Folder.PNG")
        helpers.write_text(os.path.join(self.folder, "cover.jpg"), "x")                 # « cover » passe avant « folder »
        self.assertEqual(os.path.basename(cover.find_saved_cover(self.folder)), "cover.jpg")

    def test_load_cover_file(self):
        path = cover.save_cover(self.png, self.folder)
        loaded = cover.load_cover_file(path)
        self.assertEqual((loaded.data, loaded.mime), (helpers.PNG_BYTES, "image/png"))
        with self.assertRaises(CoverError):
            cover.load_cover_file(os.path.join(self.folder, "absent.png"))
        with self.assertRaises(CoverError):
            cover.load_cover_file(helpers.write_text(os.path.join(self.folder, "faux.png")))


class DownloadTests(unittest.TestCase):
    URL = "https://coverartarchive.org/release/abc/front-500"

    def test_download_ok(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(helpers.JPEG_BYTES)) as urlopen:
            found = cover.download_cover(self.URL)
        self.assertEqual((found.data, found.extension), (helpers.JPEG_BYTES, ".jpg"))
        self.assertIn("L3I-PythonProjet", urlopen.call_args[0][0].get_header("User-agent"))

    def test_html_error_page_is_refused(self):
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b"<html>Not found</html>")):
            with self.assertRaises(CoverError):
                cover.download_cover(self.URL)

    def test_404_means_no_cover(self):
        error = urllib.error.HTTPError(self.URL, 404, "Not Found", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(CoverError) as ctx:
                cover.download_cover(self.URL)
        self.assertIn("Aucune pochette", str(ctx.exception))

    def test_other_http_error_and_network_error(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.HTTPError(self.URL, 500, "x", {}, None)):
            with self.assertRaises(CoverError):
                cover.download_cover(self.URL)
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("hors ligne")):
            with self.assertRaises(CoverError) as ctx:
                cover.download_cover(self.URL)
        self.assertIn("Internet", str(ctx.exception))

    def test_invalid_url(self):
        for url in ("", None, "ftp://exemple.org/a.jpg", "file:///etc/passwd", "pas une url"):
            with self.assertRaises(CoverError, msg=str(url)):
                cover.download_cover(url)

    def test_too_big(self):
        huge = helpers.JPEG_BYTES + b"0" * (cover.MAX_DOWNLOAD_BYTES + 10)
        with mock.patch("urllib.request.urlopen", return_value=FakeResponse(huge)):
            with self.assertRaises(CoverError):
                cover.download_cover(self.URL)


if __name__ == "__main__":
    unittest.main()
