"""Exact delivery and separately labelled product comparisons on a deadline."""

import math
import random
from collections import defaultdict
from dataclasses import dataclass

from relay_model import quantile
from relay_select import require

RATES = (5.5, 11, 16.5, 22, 44, 128)
SOFTWARE = 3_362_463
LIMIT = 300
RESERVE = 15
EXTRA = 1024
SEED = 20261223
DRAWS = 10_000


@dataclass(frozen=True)
class Scenario:
    kbps: float = 16.5
    sender_cost: int = 5
    outage: int = 0
    timer: str = "cpu_s"
    cold_setup: float | None = None

    def assess(self, r, method):
        if method == "srnx_zstd19" and not r["paired"]:
            return None
        if r["age_s"] is None:
            return Timing(None, None)
        fixed = r["age_s"] + RESERVE + self.outage
        if method == "direct":
            size = r["published_bytes"]
        else:
            size = r[method + "_bytes"]
            fixed += (
                self.sender_cost
                * (
                    r[method + "_encode_" + self.timer]
                    + r[method + "_verify_" + self.timer]
                )
                + r[method + "_decode_" + self.timer]
            )
            if method in ("delivery", "text"):
                size += EXTRA
                if self.cold_setup is not None:
                    size += SOFTWARE
                    fixed += self.cold_setup
        kb = size * 8 / 1000
        rate = kb / (LIMIT - fixed) if fixed < LIMIT else None
        return Timing(fixed + kb / self.kbps, rate)


@dataclass(frozen=True)
class Timing:
    seconds: float | None
    required_kbps: float | None

    @property
    def in_time(self):
        return self.seconds is not None and self.seconds <= LIMIT


def nearest(values, percent):
    """Minimal rate for the requested service level, with failures last."""
    if not values:
        return None
    finite = sorted(x for x in values if x is not None)
    rank = math.ceil(len(values) * percent / 100)
    return finite[rank - 1] if rank <= len(finite) else None


def paired(rows, setup=Scenario(), method="delivery"):
    baseline, proposal = [], []
    for r in rows:
        t = setup.assess(r, method)
        if t is not None:
            baseline.append(setup.assess(r, "direct"))
            proposal.append(t)
    a = sum(t.in_time for t in baseline)
    b = sum(t.in_time for t in proposal)
    return {
        "available": len(baseline),
        "unavailable": len(rows) - len(baseline),
        "invalid_time": sum(t.seconds is None for t in baseline),
        "direct": a,
        "proposed": b,
        "rescued": sum(
            y.in_time and not x.in_time for x, y in zip(baseline, proposal, strict=True)
        ),
        "lost": sum(
            x.in_time and not y.in_time for x, y in zip(baseline, proposal, strict=True)
        ),
        "difference": (b - a) / len(baseline) if baseline else None,
        "direct_95_kbps": nearest([t.required_kbps for t in baseline], 95),
        "proposed_95_kbps": nearest([t.required_kbps for t in proposal], 95),
        "direct_95_s": nearest([t.seconds for t in baseline], 95),
        "proposed_95_s": nearest([t.seconds for t in proposal], 95),
    }


def bootstrap(rows, draws=DRAWS):
    grouped = defaultdict(lambda: defaultdict(list))
    for r in rows:
        grouped[r["group"]][r["site"]].append(r)
    units = []
    for day in sorted(grouped):
        stations = grouped[day]
        require(
            len(stations) == 8 and all(len(v) == 8 for v in stations.values()),
            "Site coverage",
        )
        units.append([paired(stations[key]) for key in sorted(stations)])
    require(
        len(units) == 8 and len({r["site"] for r in rows}) == 64,
        "Independent sites and dates required",
    )
    rng = random.Random(SEED)
    values = {"direct": [], "proposed": [], "difference": []}
    for _ in range(draws):
        a = b = 0
        for _day in range(8):
            group = rng.choice(units)
            for _site in range(8):
                site = rng.choice(group)
                a += site["direct"]
                b += site["proposed"]
        values["direct"].append(a / 512)
        values["proposed"].append(b / 512)
        values["difference"].append((b - a) / 512)
    return {k: [quantile(x, 0.025), quantile(x, 0.975)] for k, x in values.items()}


def gate(stats, intervals):
    n = stats["available"]
    if n != 512:
        return "INCONCLUSIVE", {}
    checks = {
        "on_time": 100 * stats["proposed"] >= 95 * n,
        "improvement": 5 * (stats["proposed"] - stats["direct"]) >= n,
        "lower": intervals["difference"][0] > 0,
    }
    return "PROMISING" if all(checks.values()) else "STOP", checks
