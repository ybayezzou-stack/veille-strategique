import contextlib
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.data_dir = Path(self.temp_dir.name)
        self.articles_path = self.data_dir / "articles.json"
        self.status_path = self.data_dir / "status.json"
        self.articles_path.write_text("[]", encoding="utf-8")
        self.status_path.write_text('{"last_success":null,"categories":{}}', encoding="utf-8")
        self.item = {
            "id": "article-1",
            "category": "reglementaire",
            "title": "Nouvelle règle nationale",
            "summary": "Résumé transmis par le flux RSS.",
            "publisher": "Éditeur",
            "publisher_url": "https://example.fr/",
            "url": "https://news.google.com/article",
            "published_at": "2026-12-16T12:00:00Z",
            "collected_at": "2026-12-16T13:00:00Z",
            "reliability": {"score": 5, "criteria": {}},
        }

    def run_collection(self, result):
        with (
            mock.patch.object(collect, "DATA", self.data_dir),
            mock.patch.object(collect, "fetch", return_value=result),
            mock.patch.object(sys, "argv", ["collect.py", "--category", "reglementaire"]),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            collect.main()

    def test_existing_unchanged_items_keep_their_collection_date(self):
        url = "https://news.google.com/rss"
        self.run_collection((url, [dict(self.item)]))
        first = json.loads(self.articles_path.read_text(encoding="utf-8"))[0]["collected_at"]

        updated_feed_item = dict(self.item, collected_at="2026-12-17T13:00:00Z")
        self.run_collection((url, [updated_feed_item]))

        stored = json.loads(self.articles_path.read_text(encoding="utf-8"))[0]
        status = json.loads(self.status_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["collected_at"], first)
        self.assertNotIn("changed", stored)
        self.assertEqual(status["categories"]["reglementaire"]["new_or_changed"], 0)

    def test_modified_feed_item_is_updated_and_counted_once(self):
        url = "https://news.google.com/rss"
        self.run_collection((url, [dict(self.item)]))
        revised = dict(self.item, title="Titre mis à jour", summary="Résumé révisé.")

        self.run_collection((url, [revised]))

        stored = json.loads(self.articles_path.read_text(encoding="utf-8"))
        status = json.loads(self.status_path.read_text(encoding="utf-8"))
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0]["title"], "Titre mis à jour")
        self.assertTrue(stored[0]["changed"])
        self.assertEqual(status["categories"]["reglementaire"]["new_or_changed"], 1)

    def test_successful_collection_migrates_old_non_department_territories(self):
        previous = dict(self.item, id="legacy", title="Actualité nationale", territory="Occitanie")
        self.articles_path.write_text(json.dumps([previous]), encoding="utf-8")

        self.run_collection(("https://news.google.com/rss", [dict(self.item)]))

        stored = json.loads(self.articles_path.read_text(encoding="utf-8"))
        legacy = next(article for article in stored if article["id"] == "legacy")
        self.assertIsNone(legacy["territory"])

    def test_collection_failure_is_recorded_without_success_timestamp(self):
        with (
            mock.patch.object(collect, "DATA", self.data_dir),
            mock.patch.object(collect, "fetch", side_effect=URLError("blocked")),
            mock.patch.object(sys, "argv", ["collect.py", "--category", "reglementaire"]),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(URLError):
                collect.main()

        status = json.loads(self.status_path.read_text(encoding="utf-8"))
        category = status["categories"]["reglementaire"]
        self.assertIsNone(status["last_success"])
        self.assertIsNone(category["last_success"])
        self.assertTrue(category["errors"])

    def test_score_uses_only_observed_feed_metadata(self):
        score = collect.score_item(
            "https://example.fr/",
            "Éditeur",
            None,
            "2026-12-16T12:00:00Z",
            "Titre",
            "Résumé",
        )
        self.assertEqual(score["score"], 5)
        self.assertEqual(score["criteria"]["Auteur"]["score"], 1)
        self.assertIn("non vérifiée", score["criteria"]["Date"]["reason"])

    def test_temporary_rate_limit_retries_using_retry_after(self):
        headers = email.message.Message()
        headers["Retry-After"] = "1"
        error = HTTPError("https://news.google.com/rss", 429, "Too Many Requests", headers, io.BytesIO())
        response = mock.MagicMock()
        response.status = 200
        response.read.return_value = b"<rss><channel/></rss>"
        response.__enter__.return_value = response

        with (
            mock.patch.object(collect.urllib.request, "urlopen", side_effect=[error, response]) as urlopen,
            mock.patch.object(collect.time, "sleep") as sleep,
        ):
            _, entries = collect.fetch("reglementaire")

        self.assertEqual(entries, [])
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(1)

    def test_territory_is_only_assigned_when_a_department_is_named(self):
        self.assertIsNone(collect.territory_from("Une mesure pour les services à domicile"))
        self.assertIsNone(collect.territory_from("Une agence de Béziers"))
        self.assertEqual(
            collect.territory_from("Une agence de Béziers, dans l'Hérault"),
            "Hérault",
        )
        self.assertEqual(collect.territory_from("Actualité à Mayotte"), "Mayotte")
        self.assertIsNone(collect.territory_from("Une information nationale en Occitanie"))

    def test_department_directory_contains_all_101_departments(self):
        departments = json.loads(
            (Path(__file__).resolve().parents[1] / "data" / "departments.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(departments), 101)
        self.assertEqual(len({department["code"] for department in departments}), 101)
        self.assertEqual(len({department["name"] for department in departments}), 101)
        expected_codes = (
            {f"{code:02}" for code in range(1, 20)}
            | {"2A", "2B"}
            | {str(code) for code in range(21, 96)}
            | {"971", "972", "973", "974", "976"}
        )
        self.assertEqual({department["code"] for department in departments}, expected_codes)


if __name__ == "__main__":
    unittest.main()
