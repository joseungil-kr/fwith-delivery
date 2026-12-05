"""Offline tests; do not contact IndexNow or use a real key."""
import importlib.util
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock

HOST = "https://fwith.kr"
NS = "http://www.sitemaps.org/schemas/sitemap/0.9"
SCRIPT = Path(__file__).resolve().parents[2] / "tools/generator/indexnow.py"


class SitemapIndexNowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.post = Mock(return_value=types.SimpleNamespace(status_code=200))
        config = {"site": {"domain": "fwith.kr", "indexnow": {
            "key": "test-key", "endpoints": ["https://indexnow.invalid"],
        }}}
        mock_modules = {
            "requests": types.SimpleNamespace(post=self.post, RequestException=RuntimeError),
            "yaml": types.SimpleNamespace(safe_load=lambda _: config),
        }
        spec = importlib.util.spec_from_file_location("indexnow_under_test", SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        # Replace only the two optional vendor modules while loading the script.
        # Do not replace the entire sys.modules around stdlib/C-extension imports.
        prior = {name: sys.modules.get(name) for name in mock_modules}
        try:
            sys.modules.update(mock_modules)
            spec.loader.exec_module(self.module)
        finally:
            for name, module in prior.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module
        self.module.SITEMAP = self.root / "sitemap.xml"
        self.module.SUBMITTED = self.root / "receipt.txt"
        self.module.CONFIG_PATH = self.root / "site.yaml"
        self.module.CONFIG_PATH.write_text("offline-test", encoding="utf-8")

    def xml(self, name, root, tag, locations):
        body = "".join(f"<{tag}><loc>{loc}</loc></{tag}>" for loc in locations)
        (self.root / name).write_text(
            f'<{root} xmlns="{NS}">{body}</{root}>', encoding="utf-8")

    def pages(self, name, urls):
        self.xml(name, "urlset", "url", urls)

    def index(self, names):
        self.xml("sitemap.xml", "sitemapindex", "sitemap", [HOST + "/" + n for n in names])

    def run_main(self):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.module.main()

    def test_flat_urlset(self):
        self.pages("sitemap.xml", [HOST + "/new/"])
        self.run_main()
        self.assertEqual(self.post.call_args.kwargs["json"]["urlList"], [HOST + "/new/"])

    def test_split_submits_only_new_page(self):
        self.index(["sitemap-core.xml", "sitemap-01.xml"])
        self.pages("sitemap-core.xml", [HOST + "/old/"])
        self.pages("sitemap-01.xml", [HOST + "/new/", HOST + "/old/"])
        self.module.SUBMITTED.write_text(HOST + "/old/\n", encoding="utf-8")
        self.run_main()
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.kwargs["json"]["urlList"], [HOST + "/new/"])
        self.assertEqual(self.module.SUBMITTED.read_text(encoding="utf-8").splitlines(),
                         [HOST + "/old/", HOST + "/new/"])

    def test_all_1361_known_with_eight_xml_receipts(self):
        urls = [f"{HOST}/page/{i}/" for i in range(1361)]
        names = ["sitemap-core.xml"] + [f"sitemap-{i:02}.xml" for i in range(1, 8)]
        self.index(names)
        slices = [urls[:100]] + [urls[i:i + 200] for i in range(100, 1361, 200)]
        for name, pages in zip(names, slices):
            self.pages(name, pages)
        data = "\n".join(urls + [HOST + "/" + n for n in names]) + "\n"
        self.module.SUBMITTED.write_text(data, encoding="utf-8")
        self.run_main()
        self.post.assert_not_called()
        self.assertEqual(self.module.SUBMITTED.read_text(encoding="utf-8"), data)

    def test_missing_child_prevents_partial_submission(self):
        self.index(["sitemap-core.xml", "sitemap-01.xml"])
        self.pages("sitemap-core.xml", [HOST + "/new/"])
        with self.assertRaises(SystemExit):
            self.run_main()
        self.post.assert_not_called()

    def test_foreign_child_prevents_submission(self):
        self.xml("sitemap.xml", "sitemapindex", "sitemap", ["https://example.invalid/sitemap-core.xml"])
        with self.assertRaises(SystemExit):
            self.run_main()
        self.post.assert_not_called()

    def test_non_page_and_foreign_urls_prevent_submission(self):
        for url in [HOST + "/sitemap.xml", "https://example.invalid/other/"]:
            with self.subTest(url=url):
                self.index(["sitemap-core.xml"])
                self.pages("sitemap-core.xml", [HOST + "/new/", url])
                with self.assertRaises(SystemExit):
                    self.run_main()
                self.post.assert_not_called()

    def test_invalid_xml_prevents_submission(self):
        self.index(["sitemap-core.xml"])
        (self.root / "sitemap-core.xml").write_text("<urlset>", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.run_main()
        self.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
