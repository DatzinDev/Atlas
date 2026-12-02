import json
import tempfile
import unittest
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from benchmarks.soak import main, pick

MIX = [dict(case="page", weight=4), dict(case="tile", weight=4), dict(case="filter", weight=2)]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"features": []}')

    def log_message(self, *args):
        pass


class SoakTest(unittest.TestCase):
    def test_pick_is_deterministic_and_follows_the_weights(self):
        first = [pick(MIX, 7, i)["case"] for i in range(5000)]
        self.assertEqual(first, [pick(MIX, 7, i)["case"] for i in range(5000)])
        share = {k: v / 5000 for k, v in Counter(first).items()}
        for case, expected in (("page", 0.4), ("tile", 0.4), ("filter", 0.2)):
            self.assertAlmostEqual(share[case], expected, delta=0.03)

    def test_invalid_plans_are_rejected_before_any_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            expected = Path(tmp, "expected.json")
            expected.write_text("{}")
            entry = dict(case="page", weight=1, url="http://x/", expected=str(expected))
            base = dict(engine="fixture", concurrency=2, duration=1, mix=[entry])
            plans = (
                {**base, "mix": [{**entry, "url": "ftp://x/"}]},
                {**base, "mix": [{**entry, "url": "http://user:pw@x/"}]},
                {**base, "concurrency": 33},
                {**base, "engine": "geoserver"},
                {**base, "mix": [{**entry, "kind": "gs-json"}]},
                {**base, "engine": "rust", "mix": [{**entry, "case": "other"}]},
            )
            for plan in plans:
                path = Path(tmp, "plan.json")
                path.write_text(json.dumps(plan))
                with (
                    patch("benchmarks.soak.request_sample") as sample,
                    self.assertRaises(SystemExit),
                ):
                    main(["--plan", str(path), "--output", str(Path(tmp, "out.jsonl"))])
                sample.assert_not_called()
            big = Path(tmp, "big.json")
            big.write_bytes(b" " * (32 * 1024 * 1024 + 1))
            path.write_text(json.dumps({**base, "mix": [{**entry, "expected": str(big)}]}))
            with self.assertRaises(SystemExit):
                main(["--plan", str(path), "--output", str(Path(tmp, "out.jsonl"))])
            body = Path(tmp, "body.json")
            body.write_text("not json")
            path.write_text(json.dumps({**base, "mix": [{**entry, "body": str(body)}]}))
            with self.assertRaises(SystemExit):
                main(["--plan", str(path), "--output", str(Path(tmp, "out.jsonl"))])

    def test_run_writes_mix_samples_and_per_case_summary(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                expected = Path(tmp, "expected.json")
                expected.write_text('{"features": []}')
                url = f"http://127.0.0.1:{server.server_port}/"
                mix = [dict(m, url=url, expected=str(expected)) for m in MIX]
                plan = Path(tmp, "plan.json")
                plan.write_text(
                    json.dumps(
                        dict(engine="fixture", concurrency=2, duration=0.3, warmup=1, mix=mix)
                    )
                )
                output = Path(tmp, "soak.jsonl")
                self.assertEqual(main(["--plan", str(plan), "--output", str(output)]), 0)
                rows = [json.loads(line) for line in output.read_text().splitlines()]
                summary = rows[-1]
                self.assertTrue(summary["finished"])
                self.assertGreater(summary["samples"], 3)
                self.assertEqual(set(summary["by_case"]), {"page", "tile", "filter"})
                self.assertEqual(summary["counts"]["valid"], summary["samples"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
