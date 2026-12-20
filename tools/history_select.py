"""Select disjoint dates and fresh external sites using public file lists alone."""

from __future__ import annotations

import collections
import json
import re
import time

from fetch import ROOT, sha, write
from replication_select import BKG, GA, australian_listing, get
from selection import EXCLUDE

OUT = ROOT / "studies/history"
CACHE = ROOT / "cache/history-lists"
BR = "https://geoftp.ibge.gov.br/informacoes_sobre_posicionamento_geodesico/rbmc/dados_RINEX3/"
HOSTS = (BKG, GA, BR)
SALT = "RinexPress 20261220 archival writer trial v5"
SCHEDULE = {
    "BKG": (
        4,
        [
            "2019016",
            "2019101",
            "2019182",
            "2019264",
            "2019343",
            "2020004",
            "2020089",
            "2020170",
            "2020252",
            "2020331",
            "2021007",
            "2021092",
            "2021173",
            "2021255",
            "2021334",
            "2022010",
            "2022095",
            "2022176",
            "2022258",
            "2022337",
            "2023013",
            "2023098",
            "2023179",
            "2023261",
            "2023340",
            "2024016",
            "2024101",
            "2024182",
            "2024264",
            "2024343",
            "2025004",
            "2025089",
            "2025170",
            "2025252",
            "2025331",
            "2026007",
            "2026092",
            "2026173",
            "2026255",
            "2026334",
        ],
    ),
    "GA": (
        6,
        [
            "2024027",
            "2024111",
            "2024184",
            "2024291",
            "2025030",
            "2025114",
            "2025187",
            "2025294",
            "2026033",
            "2026117",
            "2026190",
            "2026297",
        ],
    ),
    "RBMC": (
        5,
        [
            "2024060",
            "2024151",
            "2024210",
            "2024304",
            "2025063",
            "2025154",
            "2025213",
            "2025307",
            "2026066",
            "2026157",
            "2026216",
            "2026311",
        ],
    ),
}
COUNT = sum(k * len(days) for k, days in SCHEDULE.values())


def frame():
    for service, (k, days) in SCHEDULE.items():
        for day in days:
            path = day[:4] + "/" + day[4:] + "/"
            url = {"BKG": BKG, "GA": GA + "public/daily/", "RBMC": BR}[service] + path
            flag = "[RS]" if service == "GA" else "R"
            freq = "15" if service == "RBMC" else "30"
            pattern = (
                r"[A-Z0-9]{9}_"
                + flag
                + "_"
                + day
                + "0000_01D_"
                + freq
                + r"S_MO\.crx\.gz"
            )
            yield service, k, day, url, pattern


def gather():
    CACHE.mkdir(exist_ok=True, parents=True)
    records = {}
    for service, k, day, url, pattern in frame():
        path = CACHE / (day + ".json")
        if not path.is_file():
            if service == "GA":
                names = australian_listing(url.removeprefix(GA))
            else:
                body = get(url).decode("utf-8", "replace")
                names = re.findall(r'(?i)href="([^"/]+)"', body)
            eligible = sorted({n for n in names if re.fullmatch(pattern, n)})
            if len(eligible) < k:
                raise ValueError(f"{day} only {len(eligible)} eligible names")
            write(path, {"url": url, "filenames": eligible})
            time.sleep(0.25)
        record = json.loads(path.read_bytes())
        if day in records or record["url"] != url:
            raise ValueError("Day or provider error")
        records[day] = record
        print(service, day, len(record["filenames"]), "eligible names", flush=True)
    return records


def previous():
    full = set(EXCLUDE)
    seen = {"2025100"}
    for sub in (
        "transfer/selection",
        "replication/selection",
        "edges/selection",
        "west/selection",
    ):
        rows = json.loads((ROOT / ("studies/" + sub + ".json")).read_bytes())
        full.update(r["site"] for r in rows)
        seen.update(r["group"][:7] for r in rows)
    sites = full.copy()
    screen = json.loads((ROOT / "studies/edges/screening.json").read_bytes())
    sites.update(r["site"] for r in screen)
    seen.update(r["group"][:7] for r in screen)
    if len(sites) != 1322 or len(seen) != 87:
        raise ValueError("Changed prior inventories")
    return full, sites, seen


def choose(records):
    full, sites, seen = previous()
    if len(records) != 64:
        raise ValueError("Date count")
    result = []
    used = set()
    for service, k, day, url, pattern in frame():
        if day in seen or records[day]["url"] != url:
            raise ValueError("Reused date")
        seen.add(day)
        available = sorted(
            records[day]["filenames"],
            key=lambda n: sha((SALT + "|" + service + "|" + n).encode("ascii")),
        )
        left = k
        for n in available:
            site = n[:4]
            if not re.fullmatch(pattern, n):
                raise ValueError(n)
            if (
                site in used
                or site in EXCLUDE
                or site
                in {
                    "SPT0",
                    "QUIN",
                    "VILL",
                    "SUTH",
                    "LICC",
                    "GOP6",
                    "DUBI",
                    "JPRE",
                    "IGNP",
                    "KOS1",
                }
            ):
                continue
            if service != "BKG" and site in sites:
                continue
            exposure = "full" if site in full else "prefix" if site in sites else "new"
            used.add(site)
            result.append(
                {
                    "id": len(result),
                    "site": site,
                    "station": n[:9],
                    "cohort": service,
                    "group": day,
                    "prior": exposure,
                    "url": url + n,
                }
            )
            left -= 1
            if not left:
                break
        if left:
            raise ValueError((service, day, left))
    if len(result) != len(used) or len(used) != COUNT:
        raise ValueError("Site count")
    return result


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    file = OUT / "inventory.json"
    manifest = json.loads(file.read_bytes()) if file.exists() else gather()
    selected = choose(manifest)
    write(file, manifest)
    write(OUT / "selection.json", selected)
    print(collections.Counter((r["cohort"], r["prior"]) for r in selected))
    print("selection", sha((OUT / "selection.json").read_bytes()))
