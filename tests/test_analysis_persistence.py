import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as crawler_app


class AnalysisPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.history_dir = Path(self.temp_dir.name) / "Crawl history"
        self.history_dir.mkdir()
        self.scrape_path = self.history_dir / "scraped_example_com_20261224_120000.md"
        self.scrape_path.write_text(
            "## Example home — https://example.com/\n"
            "**Meta:** Example site\n"
            "### Headings\n"
            "- Example heading\n"
            "### Content\n"
            "Example content\n",
            encoding="utf-8",
        )
        self.base_dir_patcher = patch.object(crawler_app, "BASE_DIR", Path(self.temp_dir.name))
        self.base_dir_patcher.start()
        crawler_app.app.config["TESTING"] = True
        self.client = crawler_app.app.test_client()

    def tearDown(self):
        self.base_dir_patcher.stop()
        self.temp_dir.cleanup()

    def test_analysis_is_saved_and_reused_for_history_link(self):
        generated_report = {
            "company_name": "Example",
            "domain": "example.com",
            "overview": {"what_they_do": "Example service"},
            "features": [],
        }
        with patch.object(crawler_app, "_analyze_ollama", return_value=generated_report) as analyze:
            first_response = self.client.post(
                "/api/analyze",
                json={"file": self.scrape_path.name, "provider": "ollama"},
            )
            second_response = self.client.post(
                "/api/analyze",
                json={"file": self.scrape_path.name, "provider": "ollama"},
            )

        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 200)
        self.assertEqual(first_response.json, second_response.json)
        self.assertEqual(
            first_response.json["pages_reviewed"],
            [{"title": "Example home", "url": "https://example.com/"}],
        )
        self.assertEqual(analyze.call_count, 1)

        cache_path = self.history_dir / "scraped_example_com_20261224_120000.analysis.json"
        self.assertTrue(cache_path.exists())
        self.assertEqual(json.loads(cache_path.read_text(encoding="utf-8")), first_response.json)

    def test_invalid_cached_analysis_returns_an_api_error(self):
        cache_path = crawler_app._analysis_cache_path(self.scrape_path)
        cache_path.write_text("not json", encoding="utf-8")

        with patch.object(crawler_app, "_analyze_ollama") as analyze:
            response = self.client.post(
                "/api/analyze",
                json={"file": self.scrape_path.name, "provider": "ollama"},
            )

        self.assertEqual(response.status_code, 500)
        self.assertIn("Could not read saved analysis", response.json["error"])
        analyze.assert_not_called()


if __name__ == "__main__":
    unittest.main()
