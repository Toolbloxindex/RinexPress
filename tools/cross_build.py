"""Cross-build checks. Both systems must independently agree on the source bytes."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rinexpress import archive


def main(data, folder, tag):
    folder.mkdir(exist_ok=True, parents=True)
    records = []
    for src in json.loads((ROOT / "studies/development/inputs.json").read_text()):
        p = data / src["url"].split("/")[-1]
        z = p.read_bytes()
        assert hashlib.sha256(z).hexdigest() == src["source_sha256"]
        raw = gzip.decompress(z)
        out = archive.encode(z)
        assert (
            archive.decode(out) == z and archive.decode(out, payload_only=True) == raw
        )
        path = folder / (p.name[:9] + "-" + tag + ".rxp")
        path.write_bytes(out)
        h = hashlib.sha256(out).hexdigest()
        r = dict(station=p.name[:9], archive_sha256=h, **archive.inspect(out))
        for candidate in folder.glob(p.name[:9] + "-*.rxp"):
            if candidate == path:
                continue
            other = candidate.read_bytes()
            if archive.decode(other) != z:
                raise AssertionError("Cross-platform mismatch")
            r["other_encoder_matches"] = out == other
        records.append(r)
        print(
            r["station"],
            r["recipe"],
            r["archive_bytes"],
            r.get("other_encoder_matches", "first build"),
            flush=True,
        )
    (folder / (tag + ".json")).write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
