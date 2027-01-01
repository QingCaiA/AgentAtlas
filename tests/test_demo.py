from contextlib import closing
import json
import sqlite3
import tempfile
from pathlib import Path
import unittest
from zipfile import ZipFile

from agentatlas.adapter import hashfile
from agentatlas.candidate_review import FILE as REVIEW_FILE
from agentatlas.packet_check import verify_packet
from agentatlas.review_pack import compact, export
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

    def test_review_snapshot_and_legacy_records(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "source.db"
            sample(path)
            store = Store(root / "workbench", create=True)
            sync(store, path, apply=True)
            api = Service(store)
            plan = api.call("reviewpack", id="A-DEMO")
            entry = plan["claims"][0]["trace"][0]
            self.assertEqual((entry["id"], entry["origin"]), ("FINITE", "registered"))
            anchor = entry["evidence"][0]
            self.assertEqual((anchor["file"], anchor["line"], anchor["status"]),
                             ("finite.md", 3, "included"))
            self.assertEqual(compact(plan)["registered"], 1)
            # Simulate an earlier public snapshot with no structured claim fields.
            with closing(sqlite3.connect(path)) as db:
                doc = json.loads(db.execute("select doc from studies").fetchone()[0])
                del doc["main_claims"]
                db.execute("update studies set doc=?", (json.dumps(doc),))
                db.commit()
            sync(store, path, apply=True, accept=True)
            old = api.call("reviewpack", id="A-DEMO")
            self.assertEqual(compact(old)["registered"], 0)
            self.assertEqual(old["claims"][0]["trace"][0]["origin"], "candidate")
            self.assertEqual(plan, api.call("reviewpack", id="A-DEMO", rev=plan["rev"]))
            for item in (plan, old):
                dest = root / (item["receipt"] + ".zip")
                summary = export(item, store, dest)
                self.assertEqual(verify_packet(dest)["receipt"], item["receipt"])
                self.assertEqual(summary["status"], "PASS")
                with ZipFile(dest) as archive:
                    self.assertIn("TRACE.md", archive.namelist())
                    self.assertIn("INVENTORY.md", archive.namelist())
                    self.assertIn("sources/" + anchor["sha"] + ".md", archive.namelist())
                with self.assertRaises(FileExistsError):
                    export(item, store, dest)

    def test_agenda_refreshes_review_status_without_changing_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.db"
            sample(path)
            with closing(sqlite3.connect(path)) as db:
                doc = json.loads(db.execute("select doc from studies").fetchone()[0])
                doc["limits"] = "能否去掉有限性条件？"
                db.execute("update studies set doc=?", (json.dumps(doc),))
                db.commit()
            store = Store(Path(folder) / "workbench", create=True)
            sync(store, path, apply=True)
            api = Service(store)
            active = api.call("agenda", mode="active")
            self.assertEqual(active["freshness_counts"], {"current": 1})
            # An inconsistent review file must not be interpreted as proof of closure.
            (store.home / REVIEW_FILE).write_text("{}", encoding="utf-8")
            self.assertEqual(api.call("agenda", mode="active")["total"], 0)
            self.assertEqual(api.call("agenda", mode="stale")["total"], 0)
            pending = api.call("agenda", mode="review")
            self.assertEqual(pending["rev"], active["rev"])
            self.assertEqual(pending["freshness_counts"], {"review": 1})

    def test_no_premise_effect_inferred_from_source_text(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.db"
            sample(path)
            store = Store(Path(folder) / "workbench", create=True)
            sync(store, path, apply=True)
            api = Service(store)
            for mode in ("effects", "shared", "boundaries", "drafts"):
                result = api.call("proofpaths", mode=mode)
                self.assertEqual(result["total"], 0)
                self.assertEqual(result["mode"], mode)
            counts = api.call("use-stats", mode="effects")["counts"]
            self.assertEqual(counts["reviewed_discharged"], 0)
