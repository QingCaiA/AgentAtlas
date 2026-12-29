import tempfile
from pathlib import Path
import unittest

from agentatlas.adapter import hashfile
from agentatlas.service import Service
from agentatlas.store import Store
from agentatlas.sync import sync
from demo import sample


class Demo(unittest.TestCase):
    def test_initial_import(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"source.db"
            sample(path)
            sha = hashfile(path)
            store = Store(Path(folder)/"workbench", create=True)
            preview = sync(store, path)
            self.assertEqual(preview["added"], ["A-DEMO"])
            self.assertEqual(store.read()["rev"], 0)
            sync(store, path, apply=True, sha=preview["incoming"], rev=preview["rev"])
            service = Service(store)
            self.assertEqual(service.call("verify")["integrity"], "ok")
            self.assertIn("有限集合", service.call("source", id="A-DEMO", rev=1)["lines"][2])
            self.assertIn("有限", service.call("study", id="A-DEMO")["record"]["limits"])
            self.assertEqual(hashfile(path), sha)
            self.assertTrue(sync(store, path)["identical"])
            self.assertTrue(service.call("modules", q="单射")["results"])
            self.assertEqual(service.call("proofpaths", q="finite")["results"][0]["missing"], ["finite A"])
