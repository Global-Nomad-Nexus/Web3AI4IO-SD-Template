"""Small offline fixtures for packaging and the path and integrity checks."""
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import prepare as p


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "checkout"
        self.out = Path(tmp.name) / "publication"

    def put(self, name, data):
        f = self.source / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        return {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}

    def create(self):
        for name in [f"{p.CORE}/DATA_RIGHTS.md", f"{p.CORE}/{p.RIGHTS}",
                     f"{p.CORE}/metadata/data_dictionary.csv",
                     *[f"{p.ECO}/metadata/{n}" for n in ("fields.csv", "inventory.csv",
                                                          "SOURCES.md", "METHODS.md", "reproduction.csv")]]:
            self.put(name, b"fixture")
        header = b"x,y\r\n"
        data = b'1,"text\nline"\r\n'
        tables = []
        for key in p.CORE_TABLES:
            table = {"id": f"p3_v6/{key}", "rows": 2, "columns": ["x", "y"],
                     "bytes": len(header + data * 2), "sha256": hashlib.sha256(header + data * 2).hexdigest()}
            if key == "creation_events":
                table["alias_of"] = "p3_v6/registry"
            else:
                table["parts"] = []
                table["header_bytes"] = len(header)
                for i in (1, 2):
                    path = f"data/p3_v6/{key}/part-{i:04}.csv.gz"
                    entry = self.put(f"{p.CORE}/{path}", gzip.compress(header + data))
                    table["parts"].append({**entry, "path": path, "rows": 1})
            tables.append(table)
        tables.append({"id": "legacy_7day_72h/not_in_scope"})
        self.put(f"{p.CORE}/metadata/tables.json", json.dumps({"tables": tables}).encode())
        eco = []
        for path in p.ECO_FILES:
            payload = header + data if path.endswith(".csv") else b"PAR1fixturePAR1"
            entry = self.put(f"{p.ECO}/data/{path}", payload)
            eco.append({**entry, "path": path, "columns": ["x", "y"], "rows": 1})
        self.put(f"{p.ECO}/metadata/manifest.json", json.dumps(eco).encode())

    def test_selected_release(self):
        self.create()
        p.prepare(self.source, self.out, "e" * 40)
        card = (self.out / "README.md").read_text()
        self.assertEqual(card.count("- config_name:"), 46)
        self.assertEqual(card.count("registry/part-0001.csv.gz"), 2)
        self.assertFalse(any("creation_events" in f.name for f in self.out.rglob("*")))
        self.assertNotIn("legacy_7day_72h", (self.out / p.CORE / "metadata/tables.json").read_text())
        self.assertEqual(len(list(self.out.rglob("*.parquet"))), 6)

    def test_bad_shard(self):
        self.create()
        shard = self.source / p.CORE / "data/p3_v6/registry/part-0001.csv.gz"
        shard.write_bytes(b"!" + shard.read_bytes()[1:])
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            p.prepare(self.source, self.out, "e" * 40)

    def test_paths(self):
        self.put("data/file", b"ok")
        (self.source / "link").symlink_to(self.source / "data")
        for path in ["link/file", "../data/file", "/data/file", "data/../data/file"]:
            with self.assertRaises(ValueError):
                p.file_at(self.source, path)


if __name__ == "__main__":
    unittest.main()
