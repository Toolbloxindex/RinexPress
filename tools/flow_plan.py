"""Build the two immutable engineering panels and exact 30-run schedule."""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies/flow"
CACHE = ROOT / "cache/flow"
PLAN = "25030d5a671ce6701b666cea2886501a1f5fa3ae42be6ca7275aff0409328dbe"
SOURCE = "763d34324f1c163032fd855333e2eecfc8c79dd02cc30d2e67b8fad6fb0b885b"
CANDIDATE = "b273ca3d2b3a0381af2c68d8379c6e0a4be5c420"
LISTS = {
    "FR": "9ae639240c42d8f469242a3f4de2d2aa5e6c7245f8f16c9ec3b8df78b731ba03",
    "AU": "fd3e20fcdd0773e27e583d8330f2337f1b3f1a1439c1d3725d5b383c1b01adc3",
}
INDICES = {
    "FR": [64, 65, 66, 67, 196, 197, 198, 199, 328, 329, 330, 331, 460, 461, 462, 463],
    "AU": [0, 3, 32, 35, 64, 67, 96, 99, 128, 131, 160, 163, 192, 195, 224, 227],
}
FIELDS = (
    "id",
    "site",
    "group",
    "slot",
    "url",
    "published_bytes",
    "source_sha256",
    "crx_sha256",
)
MAX_BYTES = 16_000_000
INPUTS = "33919eb93915cd2d1a69fd304d5efd0fffa6737ecb59f2d894e2207fb48019ea"
ROUTES = ("direct", "serial", "pipeline")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, digest=None):
    data = path.read_bytes()
    if digest is not None:
        require(sha(data) == digest, "Unexpected digest " + path.name)
    return json.loads(data)


def formatted(data):
    return (json.dumps(data, indent=2, allow_nan=False) + "\n").encode()


def archive(path, data):
    if path.exists():
        require(path.read_bytes() == data, "Cannot change " + str(path))
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(data)


def schedule():
    runs = []
    for panel, mbps in [
        ("FR", 1),
        ("AU", 5),
        ("FR", 5),
        ("AU", 1),
        ("FR", 20),
        ("AU", 20),
    ]:
        for iteration in range(1 if mbps == 20 else 2):
            for route in ROUTES if not iteration else reversed(ROUTES):
                runs.append(
                    {
                        "index": len(runs),
                        "panel": panel,
                        "mbps": mbps,
                        "round": iteration + 1,
                        "route": route,
                    }
                )
    return runs


def filename(row):
    name = row["url"].rsplit("/", 1)[1]
    require(re.fullmatch(r"[A-Z0-9_]+\.crx\.gz", name), "Untrusted filename")
    return name


def project(panel, origin):
    rows = read(origin, LISTS[panel])
    index = {r["id"]: r for r in rows}
    return [{k: index[i][k] for k in FIELDS} for i in INDICES[panel]]


def pin(australia, software):
    sources = read(software, SOURCE)
    require(sources["commits"]["candidate"] == CANDIDATE, "Wrong release")
    hashes = {
        "src/rinexpress/__init__.py": "d1a6ef271d53fe9516804d50be9f6b36b844172e1880e979c92a74b7480373c0"
    }
    for kind in ("candidate", "binaries"):
        for key, digest in sources[kind].items():
            if key.startswith("src/") and not key.endswith((".dll", ".exe")):
                hashes[key] = digest
    data = {
        "plan_sha256": PLAN,
        "candidate": CANDIDATE,
        "source_evidence_sha256": SOURCE,
        "release": hashes,
        "studies": LISTS,
        "panels": {
            "FR": project("FR", ROOT / "studies/relay/loopback.json"),
            "AU": project("AU", australia),
        },
        "schedule": schedule(),
    }
    for k, digest in hashes.items():
        require(sha((ROOT / k).read_bytes()) == digest, "Source mismatch " + k)
    archive(OUT / "inputs.json", formatted(data))


def verify(path=OUT / "inputs.json"):
    protocol = read(OUT / "plan.lock.json")
    require(
        protocol["sha256"] == PLAN
        and protocol["snapshot"] == read(OUT / "plan.json", PLAN),
        "Plan changed",
    )
    data = read(path, INPUTS)
    require(
        data["plan_sha256"] == PLAN and data["schedule"] == schedule(),
        "Invalid schedule",
    )
    require(
        data["candidate"] == CANDIDATE and data["source_evidence_sha256"] == SOURCE,
        "Wrong release",
    )
    require(
        data["studies"] == LISTS and set(data["panels"]) == set(LISTS), "Panel identity"
    )
    seen = set()
    for panel, rows in data["panels"].items():
        require([r["id"] for r in rows] == INDICES[panel], "Changed panel order")
        for r in rows:
            require(
                set(r) == set(FIELDS) and 0 < r["published_bytes"] <= MAX_BYTES,
                "Identity fields",
            )
            require(
                filename(r).startswith(r["site"])
                and r["group"] + r["slot"] in filename(r),
                "Invalid station",
            )
            for key in ("source_sha256", "crx_sha256"):
                value = r[key]
                require(
                    re.fullmatch(r"[0-9a-f]{64}", value) and value not in seen,
                    "Duplicate source",
                )
                seen.add(value)
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--australia", type=Path, default=ROOT / "studies/australia/inputs.json"
    )
    p.add_argument(
        "--software", type=Path, default=ROOT / "studies/receiver6/sources.json"
    )
    p.add_argument("--pin", action="store_true")
    args = p.parse_args()
    if args.pin:
        pin(args.australia, args.software)
    data = verify()
    for panel, src in (
        ("AU", args.australia),
        ("FR", ROOT / "studies/relay/loopback.json"),
    ):
        require(
            data["panels"][panel] == project(panel, src), "Source projection changed"
        )
        print(panel, len(data["panels"][panel]), "files")
    print("Identity", sha((OUT / "inputs.json").read_bytes()))
