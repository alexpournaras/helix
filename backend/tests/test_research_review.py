"""E3.3 blinded review (PLAN E3.3): drawing claims, grading, the gate score, and that the page never receives the
system's verdicts. Synthetic data; the page server runs on loopback only."""

import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from eval import review as V


def claim(case, n, verification="supported"):
    return {"case": case, "claim_id": n, "title": "t", "claim": f"claim {case} {n}", "quote": "q", "paragraph": "p",
            "verification": verification}


class DrawTests(unittest.TestCase):
    def test_a_named_set_keeps_its_own_claims_and_grades(self):
        # 12-08: the fresh v4 claims are graded as a new set; the first set's grades stay where they are.
        import contextlib
        import io
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(V, "OUT", Path(tmp)):
            (Path(tmp) / "grades.json").write_text(json.dumps({"R001": {"grade": "faithful"}}), "utf-8")
            (Path(tmp) / "fresh").mkdir()
            (Path(tmp) / "fresh" / "claims.json").write_text(json.dumps({"claims": [claim("a.x", 1) | {"ref": "R001"}]}),
                                                           "utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                V.main(["score", "--set", "fresh"])
            got = json.loads(buf.getvalue())
            self.assertEqual((got["claims"], got["graded"]), (1, 0))  # the first set's R001 grade isn't read
            self.assertTrue((Path(tmp) / "grades.json").exists())

    def test_case_of_a_kept_folder(self):
        self.assertEqual(V.case_of(Path("helix-eval-skin.hand-dermatitis-xghagcip")), "skin.hand-dermatitis")
        self.assertEqual(V.case_of(Path("helix-eval-neurology.face-numbness-episodes-x_x9_166")),
                         "neurology.face-numbness-episodes")

    def test_round_robin_covers_every_investigation_and_is_stable(self):
        pools = {"a.x": [claim("a.x", i) for i in range(50)], "b.y": [claim("b.y", i) for i in range(3)],
                 "c.z": [claim("c.z", i) for i in range(20)]}
        got = V.draw(pools, 12, 7)
        self.assertEqual(len(got), 12)
        per = {k: sum(1 for c in got if c["case"] == k) for k in pools}
        self.assertEqual(per, {"a.x": 5, "b.y": 3, "c.z": 4})  # b.y runs out after 3
        self.assertEqual([c["ref"] for c in got], [f"R{i:03d}" for i in range(1, 13)])
        self.assertEqual(got, V.draw(pools, 12, 7))

    def test_fewer_claims_than_asked(self):
        self.assertEqual(len(V.draw({"a.x": [claim("a.x", 1)]}, 60, 1)), 1)


class FolderTests(unittest.TestCase):
    def make(self, root: Path, name: str, status: str, active: int) -> None:
        d = root / name
        d.mkdir()
        conn = sqlite3.connect(d / "research.sqlite3")
        conn.execute("CREATE TABLE investigations (status TEXT)")
        conn.execute("CREATE TABLE evidence_claims (status TEXT)")
        conn.execute("INSERT INTO investigations VALUES (?)", (status,))
        conn.executemany("INSERT INTO evidence_claims VALUES ('active')", [()] * active)
        conn.commit()
        conn.close()

    def test_complete_folders_with_active_claims_one_per_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make(root, "helix-eval-skin.rash-aaaa1111", "complete", 3)
            self.make(root, "helix-eval-ent.ring-bbbb2222", "complete", 0)  # no claims
            self.make(root, "helix-eval-ent.ring-cccc3333", "active", 5)  # still running
            got = [p.name for p in V.default_folders(root)]
        self.assertEqual(got, ["helix-eval-skin.rash-aaaa1111"])


class ScoreTests(unittest.TestCase):
    def test_rates_leave_out_unclear_and_need_sixty_claims_from_three_systems(self):
        claims = [{**claim(f"s{i % 3}.c", i), "ref": f"R{i:03d}"} for i in range(62)]
        grades = {}
        for n, c in enumerate(claims):
            g = "unclear" if n == 0 else "unfaithful" if n == 1 else "partial" if n < 4 else "faithful"
            V.save_grade(grades, c["ref"], g)
        s = V.score(claims, grades)
        self.assertEqual((s["graded"], s["judged"], s["faithful"], s["partial"], s["unfaithful"]), (62, 61, 58, 2, 1))
        self.assertAlmostEqual(s["faithful_rate"], 58 / 61)
        self.assertEqual(s["systems"], ["s0", "s1", "s2"])
        self.assertTrue(s["passed"])  # 95.1% faithful, 1.6% unfaithful
        V.save_grade(grades, claims[5]["ref"], "unfaithful")
        self.assertFalse(V.score(claims, grades)["passed"])  # 2 unfaithful of 61 = 3.3%

    def test_a_bad_grade_is_refused(self):
        with self.assertRaises(ValueError):
            V.save_grade({}, "R001", "great")


class PageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        claims = [{**claim("skin.rash", 1, "partial"), "ref": "R001"}]
        (self.out / "claims.json").write_text(json.dumps({"claims": claims}), "utf-8")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), V.make_handler(self.out))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def post(self, body: dict) -> int:
        req = urllib.request.Request(self.base + "/api/grade", json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code

    def test_the_page_gets_no_verdicts_and_grades_are_saved(self):
        got = json.loads(urllib.request.urlopen(self.base + "/api/claims").read())
        self.assertEqual(set(got["claims"][0]), set(V.PUBLIC))
        self.assertNotIn("partial", json.dumps(got["claims"]))
        self.assertEqual(self.post({"ref": "R001", "grade": "faithful", "note": "ok"}), 200)
        saved = json.loads((self.out / "grades.json").read_text("utf-8"))
        self.assertEqual(saved["R001"]["grade"], "faithful")

    def test_unknown_claims_and_bad_grades_are_refused(self):
        self.assertEqual(self.post({"ref": "R999", "grade": "faithful"}), 400)
        self.assertEqual(self.post({"ref": "R001", "grade": "yes"}), 400)
        self.assertFalse((self.out / "grades.json").exists())


if __name__ == "__main__":
    unittest.main()
