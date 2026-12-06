"""Tests de library/webapi.py. Aucun accès Internet : urlopen est remplacé par de fausses réponses."""
import io
import json
import unittest
import urllib.error
import urllib.parse
from unittest import mock

import helpers  # noqa: F401  (rend le dossier src importable)
from library import webapi
from library.webapi import InfosAlbum, WebApiError

RELEASE_SEARCH = {"releases": [{"id": "abc-123"}]}
RELEASE_DETAIL = {
    "title": "Random Access Memories",
    "artist-credit": [{"name": "Daft Punk"}],
    "date": "2013-05-17",
    "country": "FR",
    "label-info": [{"label": {"name": "Columbia"}}],
    "media": [
        {"tracks": [{"title": "Give Life Back to Music", "length": 274000},
                    {"title": "The Game of Love", "length": 321000}]},
        {"tracks": [{"title": "Bonus", "length": None}]},          # 2e disque, durée inconnue
    ],
}


class FakeResponse(io.BytesIO):
    """Fausse réponse HTTP utilisable avec « with »."""
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def reply(data):
    return FakeResponse(json.dumps(data).encode("utf-8"))


def http_error(code):
    return urllib.error.HTTPError("http://x", code, "erreur", {}, None)


class WebApiTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch("library.webapi.time.sleep")      # pas d'attente réelle
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def test_get_json_ok(self):
        with mock.patch("urllib.request.urlopen", return_value=reply({"a": 1})) as urlopen:
            self.assertEqual(webapi.get_json("http://exemple.org/api", {"q": "é &"}), {"a": 1})
        request = urlopen.call_args[0][0]
        self.assertIn("q=%C3%A9+%26", request.full_url)                      # paramètres encodés
        self.assertIn("L3I-PythonProjet", request.get_header("User-agent"))  # User-Agent exigé par MusicBrainz

    def test_get_json_404_returns_none(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(404)):
            self.assertIsNone(webapi.get_json("http://exemple.org", {}))

    def test_get_json_retries_after_503(self):
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(503), reply({"ok": True})]) as urlopen:
            self.assertEqual(webapi.get_json("http://exemple.org", {}), {"ok": True})
        self.assertEqual(urlopen.call_count, 2)
        self.sleep.assert_called_with(2)

    def test_get_json_other_http_error(self):
        with mock.patch("urllib.request.urlopen", side_effect=http_error(500)):
            with self.assertRaises(WebApiError):
                webapi.get_json("http://exemple.org", {})

    def test_get_json_gives_up_without_internet(self):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("pas de réseau")) as urlopen:
            with self.assertRaises(WebApiError) as ctx:
                webapi.get_json("http://exemple.org", {})
        self.assertEqual(urlopen.call_count, 5)                              # 5 essais puis abandon
        self.assertIn("Internet", str(ctx.exception))

    def test_chercher_album(self):
        with mock.patch("urllib.request.urlopen", side_effect=[reply(RELEASE_SEARCH), reply(RELEASE_DETAIL)]):
            infos = webapi.chercher_album("Daft Punk", "Random Access Memories")
        self.assertEqual(infos["titre"], "Random Access Memories")
        self.assertEqual(infos["artiste"], "Daft Punk")
        self.assertEqual((infos["date"], infos["pays"], infos["label"]), ("2013-05-17", "FR", "Columbia"))
        self.assertTrue(infos["pochette"].endswith("/abc-123/front-500"))
        self.assertEqual([p["numero"] for p in infos["pistes"]], [1, 2, 3])   # numérotation continue sur 2 disques
        self.assertEqual(infos["pistes"][0]["duree"], 274)                    # millisecondes -> secondes
        self.assertEqual(infos["pistes"][2]["duree"], 0)

    def test_chercher_album_keeps_main_artist_only(self):
        with mock.patch("urllib.request.urlopen", side_effect=[reply(RELEASE_SEARCH), reply(RELEASE_DETAIL)]) as urlopen:
            webapi.chercher_album('Daft Punk feat. Pharrell "Williams"', 'Un "album"')
        query = urllib.parse.parse_qs(urllib.parse.urlparse(urlopen.call_args_list[0][0][0].full_url).query)["query"][0]
        self.assertIn("Daft Punk", query)
        self.assertNotIn("feat", query)
        self.assertNotIn("Pharrell", query)
        self.assertEqual(query.count('"'), 4)                                 # guillemets de l'utilisateur retirés

    def test_chercher_album_not_found(self):
        for first in (reply({"releases": []}), None):
            side = [first] if first is not None else [http_error(404)]
            with mock.patch("urllib.request.urlopen", side_effect=side):
                with self.assertRaises(WebApiError) as ctx:
                    webapi.chercher_album("Inconnu", "Inexistant")
            self.assertIn("Aucun album", str(ctx.exception))

    def test_chercher_paroles(self):
        with mock.patch("urllib.request.urlopen", return_value=reply({"plainLyrics": "la la la"})):
            self.assertEqual(webapi.chercher_paroles("Artiste", "Titre"), "la la la")
        with mock.patch("urllib.request.urlopen", return_value=reply({"instrumental": True})):
            self.assertEqual(webapi.chercher_paroles("Artiste", "Titre"), "[Instrumental]")
        with mock.patch("urllib.request.urlopen", side_effect=http_error(404)):
            self.assertIsNone(webapi.chercher_paroles("Artiste", "Titre"))
        with mock.patch("urllib.request.urlopen", side_effect=http_error(500)):
            self.assertIsNone(webapi.chercher_paroles("Artiste", "Titre"))   # une erreur réseau ne plante pas

    def test_objects(self):
        infos = InfosAlbum({"titre": "T", "artiste": "A", "date": "2020", "pays": "FR", "label": "L",
                            "pochette": "http://x/c.jpg",
                            "pistes": [{"numero": 1, "titre": "Un", "duree": 61}]})
        self.assertEqual((infos.title, infos.artist, infos.country, infos.cover_url), ("T", "A", "FR", "http://x/c.jpg"))
        self.assertEqual(infos.tracks[0].position, 1)
        self.assertIsNone(infos.tracks[0].lyrics)
        self.assertIn("1. Un [1:01]", str(infos))

    def test_fetch_album_info_with_and_without_lyrics(self):
        data = {"titre": "T", "artiste": "A", "date": "", "pays": "", "label": "", "pochette": "",
                "pistes": [{"numero": 1, "titre": "Un", "duree": 10}, {"numero": 2, "titre": "Deux", "duree": 20}]}
        with mock.patch("library.webapi.chercher_album", return_value=data), \
                mock.patch("library.webapi.chercher_paroles", side_effect=lambda a, t: f"paroles de {t}") as lyrics:
            with_lyrics = webapi.fetch_album_info("A", "T")
            without = webapi.fetch_album_info("A", "T", with_lyrics=False)
        self.assertEqual([p.lyrics for p in with_lyrics.tracks], ["paroles de Un", "paroles de Deux"])
        self.assertEqual([p.lyrics for p in without.tracks], [None, None])
        self.assertEqual(lyrics.call_count, 2)


if __name__ == "__main__":
    unittest.main()
