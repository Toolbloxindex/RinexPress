"""Assign disjoint station-days for paired Brazilian observation and navigation."""

import argparse
import json
from collections import Counter

from fetch import ROOT, sha, write
from history_select import previous
from quarter_select import DATES, FRESH, previous_codes, require
from track_select import DAYS, TEMPORAL

OUT = ROOT / "studies/paired"
BASE = "https://geoftp.ibge.gov.br/informacoes_sobre_posicionamento_geodesico/rbmc/dados_RINEX3_1s/"
SALT = "RinexPress Brazilian paired stations 20261225 v1"
# Official IBGE RBMC 1-second table transcribed before any station access.
TABLE = [
    "AMTE",
    "APMA",
    "BABJ",
    "BABR",
    "BAIC",
    "BAPA",
    "BELE",
    "BOAV",
    "BRAZ",
    "CEFE",
    "CEFT",
    "CORU",
    "CUIB",
    "ESNV",
    "GOGY",
    "GOJA",
    "GUAI",
    "IFSC",
    "IMPZ",
    "ITAI",
    "MABA",
    "MGBH",
    "MGJA",
    "MGLA",
    "MGMC",
    "MGTO",
    "MGUB",
    "MSDR",
    "MSGR",
    "MTGA",
    "MTJI",
    "NAUS",
    "NEIA",
    "PAAR",
    "PBCG",
    "PBJP",
    "PERC",
    "PITN",
    "POAL",
    "POLI",
    "POVE",
    "PPTE",
    "PRGU",
    "RIOB",
    "RJCG",
    "RJNI",
    "RNNA",
    "ROGU",
    "ROJI",
    "RSCL",
    "RSPF",
    "SALU",
    "SAVO",
    "SCCA",
    "SCAQ",
    "SCCR",
    "SEAJ",
    "SJSP",
    "SPC1",
    "TOGU",
    "TOPL",
    "UFPR",
    "VICO",
]
ELIGIBLE = set(
    [
        "CEFT",
        "MABA",
        "MGMC",
        "MGUB",
        "MSDR",
        "MTJI",
        "PAAR",
        "PBJP",
        "PERC",
        "PITN",
        "RIOB",
        "SCCR",
        "SJSP",
        "TOGU",
    ]
)
PRODUCTS = {"observations": "MO.crx.gz", "navigation": "MN.rnx.gz"}


def excluded():
    _, seen = previous_codes()
    seen.update(FRESH)
    _, _, dates = previous()
    for part in ("history/selection", "tracks/screening", "relay/inputs"):
        rows = json.loads((ROOT / "studies" / (part + ".json")).read_bytes())
        dates.update(r["group"] for r in rows)
    dates.update(d for days in DAYS.values() for d in days)
    dates.update(TEMPORAL)
    dates.update(DATES)
    require(
        len(seen) == 1650 and len(dates) == 190,
        "Previous station codes or dates changed",
    )
    return seen, dates


def rank(label):
    return sha((SALT + "|" + label).encode())


def assignments():
    seen, excluded_dates = excluded()
    require(
        len(TABLE) == len(set(TABLE)) == 63 and set(TABLE) - seen == ELIGIBLE,
        "Eligibility changed",
    )
    out = []
    for index, site in enumerate(sorted(ELIGIBLE, key=rank)):
        # Draw one station-day from each successive 24-day bin, fixed before data.
        days = {f"2026{d:03d}" for d in range(index * 24 + 1, index * 24 + 25)}
        date = min(days - excluded_dates, key=rank)
        start = 6 * (index % 4)
        for hour in range(start, start + 6):
            for minute in (0, 15, 30, 45):
                slot = f"{hour:02d}{minute:02d}"
                for product, suffix in PRODUCTS.items():
                    name = f"{site}00BRA_R_{date}{slot}_15M_01S_{suffix}"
                    url = BASE + date[:4] + "/" + date[4:] + f"/{hour:02d}/" + name
                    out.append(
                        {
                            "id": len(out),
                            "pair": len(out) // 2,
                            "site": site,
                            "station": site + "00BRA",
                            "cohort": "RBMC-1Hz",
                            "group": date,
                            "slot": slot,
                            "source": "R",
                            "product": product,
                            "url": url,
                        }
                    )
    require(len(out) == len({r["url"] for r in out}) == 672, "Paired schedule")
    require(len({r["group"] for r in out}) == 14, "Assigned dates")
    require(
        Counter(r["site"] for r in out) == {s: 48 for s in ELIGIBLE}, "Assigned codes"
    )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check", action="store_true")
    rowset = assignments()
    dest = OUT / "selection.json"
    if p.parse_args().check:
        require(json.loads(dest.read_bytes()) == rowset, "Selection changed")
    else:
        require(not dest.exists(), "Already assigned")
        write(dest, rowset)
    print("Fixed 336 paired station quarters", sha(dest.read_bytes()))
    for r in rowset[::48]:
        print(r["site"], r["group"], r["slot"])
