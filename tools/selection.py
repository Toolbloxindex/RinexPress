"""Freeze a deterministic transfer sample from public filenames, before reading data."""

import hashlib
import json
import re
import sys
from pathlib import Path

from public_https import open_public as urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "studies" / "transfer"
SALT = "RinexPress independent 20261220 v1"
EXCLUDE = {"ABMF", "ABPO", "ACRG", "ADIS", "AGGO", "AIRA"}


def groups():
    days = [
        "2025018",
        "2025061",
        "2025150",
        "2025200",
        "2025251",
        "2025320",
        "2026045",
        "2026116",
        "2026150",
        "2026176",
        "2026240",
        "2026310",
    ]
    for day in days:
        stem = "igsm" if day == "2026150" else "igs" + day[2:4] + "_" + day[4:]
        yield (
            "BKG-daily",
            day,
            8,
            stem,
            f"https://igs.bkg.bund.de/root_ftp/IGS/obs/{day[:4]}/{day[4:]}/",
            r"_R_" + day + "0000_01D_30S_MO.crx.gz",
        )
    for day in ["2025320", "2026150"]:
        stem = "nl" + day[2:4] + "_" + day[4:]
        yield (
            "NSGI-daily",
            day,
            12,
            stem,
            f"https://gnss-data.kadaster.nl/data/daily/{day[:4]}/{day[4:]}/",
            r"_R_" + day + "0000_01D_30S_MO.crx.gz",
        )
    for hour in ("00", "03", "06", "09", "12", "15", "18", "21"):
        yield (
            "IGN-hourly",
            "2026150-" + hour,
            1,
            "fr26",
            "https://rgpdata.ign.fr/pub/data/2026/150/data_30/",
            r"_R_2026150" + hour + "00_01H_30S_MO.crx.gz",
        )
    for code, hour in [("a", "00"), ("h", "07")]:
        yield (
            "BKG-1Hz",
            "2026150-" + hour,
            14,
            "igs_hr_" + code,
            "https://igs.bkg.bund.de/root_ftp/IGS/highrate/2026/150/" + code + "/",
            r"_[RS]_2026150" + hour + "00_15M_01S_MO.crx.gz",
        )


def manifest(sources):
    picked = []
    used = set(EXCLUDE)
    for cohort, group, n, key, base, pat in groups():
        pool = sources[key]["filenames"]
        names = [s for s in pool if re.fullmatch("[A-Z0-9]{9}" + pat, s)]
        names.sort(
            key=lambda s: hashlib.sha256((SALT + "|" + s).encode("ascii")).digest()
        )
        remaining = n
        for f in names:
            if f[:4] in used:
                continue
            used.add(f[:4])
            picked.append(
                {
                    "id": len(picked),
                    "cohort": cohort,
                    "group": group,
                    "site": f[:4],
                    "station": f[:9],
                    "url": base + f,
                }
            )
            remaining -= 1
            if remaining == 0:
                break
        if remaining:
            raise ValueError((cohort, group, n, len(names), remaining))
    return picked


def write(p, x):
    data = (json.dumps(x, indent=2, ensure_ascii=True) + "\n").encode()
    if p.exists() and p.read_bytes() != data:
        raise ValueError("Frozen object differs: " + p.name)
    if not p.exists():
        p.write_bytes(data)
    print(p.name, hashlib.sha256(data).hexdigest())


def main(where=None):
    OUT.mkdir(exist_ok=True, parents=True)
    listing = OUT / "inventory.json"
    if listing.exists():
        sources = json.loads(listing.read_text())
    else:
        sources = {}
        for cohort, group, n, key, base, pat in groups():
            if key in sources:
                continue
            html = (
                (Path(where) / (key + ".txt")).read_bytes()
                if where
                else urlopen(base, timeout=40).read(2**24)
            )
            names = sorted(
                set(
                    re.findall(
                        r'href="([A-Z0-9]{9}_[RS]_[0-9]{11}_[A-Z0-9]{3}_[0-9]{2}S_MO\.crx\.gz)"',
                        html.decode("utf-8", errors="ignore"),
                    )
                )
            )
            sources[key] = {"url": base, "filenames": names}
    rows = manifest(sources)
    assert len({q["site"] for q in rows}) == len(rows) == 156
    write(listing, sources)
    write(OUT / "selection.json", rows)
    for cohort in sorted({q["cohort"] for q in rows}):
        s = [q for q in rows if q["cohort"] == cohort]
        print(cohort, len(s), len({q["station"][-3:] for q in s}), "location codes")


if __name__ == "__main__":
    main(*sys.argv[1:])
