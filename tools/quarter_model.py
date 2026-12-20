"""Station-clustered five-minute comparisons with explicit missing quarters."""

import random
from collections import Counter, defaultdict

from relay_model import quantile
from relay_select import require
from window_model import EXTRA, LIMIT, RATES, RESERVE, Timing, nearest

SEED = 20261224
DRAWS = 10_000
ROUTES = ("direct", "legacy", "delivery", "text")


def assess(row, route, kbps=16.5, delay=0, sender=5, timer="cpu_s"):
    """Serial time from the final observation, with software already available."""
    require(route in ROUTES and kbps > 0 and min(delay, sender) >= 0, "Scenario")
    if row["age_s"] is None:
        return Timing(None, None)
    fixed = row["age_s"] + RESERVE + delay
    size = row.get("common_bytes", 0)
    if route == "direct":
        size += row["published_bytes"]
    else:
        size += row[route + "_bytes"] + EXTRA
        fixed += (
            sender * (row[route + "_encode_" + timer] + row[route + "_verify_" + timer])
            + row[route + "_decode_" + timer]
        )
        if route == "text":
            fixed += sender * row["gunzip_" + timer]
    kb = 8 * size / 1000
    return Timing(fixed + kb / kbps, kb / (LIMIT - fixed) if fixed < LIMIT else None)


def paired(rows, route="delivery", **scenario):
    direct = [assess(r, "direct", **scenario) for r in rows]
    proposal = [assess(r, route, **scenario) for r in rows]
    a, b = [sum(t.in_time for t in values) for values in (direct, proposal)]
    lost = sum(
        x.in_time and not y.in_time for x, y in zip(direct, proposal, strict=True)
    )
    rescued = sum(
        not x.in_time and y.in_time for x, y in zip(direct, proposal, strict=True)
    )
    p95 = nearest([t.seconds for t in proposal], 95)
    return {
        "assigned": len(rows),
        "missing": sum(not r["acquired"] for r in rows),
        "invalid_time": sum(r["acquired"] and r["age_s"] is None for r in rows),
        "direct": a,
        "proposed": b,
        "lost": lost,
        "rescued": rescued,
        "difference": (b - a) / len(rows),
        "direct_95_s": nearest([t.seconds for t in direct], 95),
        "proposed_95_s": p95,
        "extra_s_at_95": None if p95 is None else LIMIT - p95,
        "direct_95_kbps": nearest([t.required_kbps for t in direct], 95),
        "proposed_95_kbps": nearest([t.required_kbps for t in proposal], 95),
    }


def bootstrap(rows, sites, per_site, draws=DRAWS, seed=SEED):
    by_site = defaultdict(list)
    for r in rows:
        by_site[r["site"]].append(r)
    require(
        len(by_site) == sites and all(len(v) == per_site for v in by_site.values()),
        "Wrong station coverage",
    )
    pairs = [paired(by_site[k]) for k in sorted(by_site)]
    rng = random.Random(seed)
    values = {"direct": [], "proposed": [], "difference": []}
    n = len(rows)
    for _ in range(draws):
        a = b = 0
        for _j in range(sites):
            sample = rng.choice(pairs)
            a += sample["direct"]
            b += sample["proposed"]
        values["direct"].append(a / n)
        values["proposed"].append(b / n)
        values["difference"].append((b - a) / n)
    return {k: [quantile(v, 0.025), quantile(v, 0.975)] for k, v in values.items()}


def costs(rows):
    measured = [r for r in rows if r["acquired"]]
    size = sum(r["published_bytes"] for r in measured)
    out = {"original": size, "acquired": len(measured)}
    for route in ROUTES[1:]:
        data = {"bytes": sum(r[route + "_bytes"] for r in measured)}
        data["saving"] = 1 - data["bytes"] / size if size else None
        data["recipes"] = dict(
            sorted(Counter(r[route + "_recipe"] for r in measured).items())
        )
        for stage in ("encode", "verify", "decode", "extract"):
            for timer in ("cpu_s", "wall_s"):
                key = stage + "_" + timer
                data[key] = sum(r[route + "_" + key] for r in measured)
        out[route] = data
    for timer in ("cpu_s", "wall_s"):
        key = "gunzip_" + timer
        out[key] = sum(r[key] for r in measured)
    return out


def writer(rows):
    measured = [r for r in rows if r["acquired"]]
    active = [r for r in measured if r["legacy_recipe"] != "stored"]
    literal = [r for r in measured if r["legacy_recipe"] == "stored"]
    gained = [
        r
        for r in literal
        if r["delivery_recipe"] == "gzip-128k"
        and r["delivery_bytes"] < r["legacy_bytes"]
    ]
    n_sites = len({r["site"] for r in literal})
    eligible = len(literal) >= 48 and n_sites >= 3
    unchanged = all(r["active_unchanged"] for r in active)
    change = sum(r["legacy_bytes"] - r["delivery_bytes"] for r in measured)
    checks = {
        "preserved": unchanged,
        "recaptured": 10 * len(gained) >= 9 * len(literal),
        "gain": change > 0,
    }
    decision = "GO" if all(checks.values()) else "STOP"
    if not eligible and unchanged:
        decision = "INCONCLUSIVE"
    return {
        "literal_files": len(literal),
        "literal_sites": n_sites,
        "eligible": eligible,
        "previous_matches": len(active),
        "recaptured": len(gained),
        "unchanged_literals": [r["id"] for r in literal if r not in gained],
        "saved_vs_legacy": change,
        "checks": checks,
        "decision": decision,
    }


def coverage(rows, exposure):
    obtained = [r for r in rows if r["acquired"]]
    by_site = Counter(r["site"] for r in obtained)
    by_day = Counter(r["group"] for r in obtained)
    if exposure == "fresh":
        enough = (
            len(obtained) >= 480
            and sum(n >= 44 for n in by_site.values()) >= 9
            and len(by_day) == 2
            and min(by_day.values()) >= 225
        )
    else:
        enough = len(obtained) >= 112 and len(by_site) >= 7
    return {
        "eligible": enough,
        "acquired": len(obtained),
        "by_day": dict(sorted(by_day.items())),
        "by_site": dict(sorted(by_site.items())),
    }


def service_gate(result, lower, total, eligible):
    n = result["assigned"]
    checks = {
        "on_time": 100 * result["proposed"] >= 95 * n,
        "improvement": 5 * (result["proposed"] - result["direct"]) >= n,
        "lower": lower > 0,
        "byte_saving": total["original"] > 0
        and 5 * total["delivery"]["bytes"] <= 3 * total["original"],
    }
    decision = (
        ("GO" if all(checks.values()) else "STOP") if eligible else "INCONCLUSIVE"
    )
    return {"decision": decision, "checks": checks}


def decision(service, writer_gate, *, compatible=True, physical=True):
    if not compatible or "STOP" in (service, writer_gate):
        return "STOP"
    if not physical or "INCONCLUSIVE" in (service, writer_gate):
        return "INCONCLUSIVE"
    require(service == writer_gate == "GO", "Unrecognized status")
    return "GO"


def sensitivity(rows):
    return {
        route: {
            "kbps": {str(k): paired(rows, route, kbps=k) for k in RATES},
            "delay_s": {str(k): paired(rows, route, delay=k) for k in (60, 120)},
            "sender": {str(k): paired(rows, route, sender=k) for k in (1, 10, 20)},
            "wall": paired(rows, route, timer="wall_s"),
        }
        for route in ROUTES[1:]
    }


def summarize(rows, exposure, draws=DRAWS):
    require(
        exposure in ("fresh", "repeat")
        and all(r["exposure"] == exposure for r in rows),
        "Exposure",
    )
    sites, count = (11, 48) if exposure == "fresh" else (8, 16)
    interval = bootstrap(rows, sites, count, draws=draws)
    cost = costs(rows)
    conditions = coverage(rows, exposure)
    status = paired(rows)
    test = service_gate(status, interval["difference"][0], cost, conditions["eligible"])
    effect = writer(rows)
    result = {
        "exposure": exposure,
        "role": "primary" if exposure == "fresh" else "descriptive",
        "coverage": conditions,
        "primary": status,
        "interval": interval,
        "service": test,
        "writer": effect,
        "cost": cost,
        "sensitivity": sensitivity(rows),
        "complete_grid": sum(r["complete_grid"] for r in rows),
        "timed": sum(r["age_s"] is not None for r in rows),
        "misses": [r["id"] for r in rows if not assess(r, "delivery").in_time],
    }
    for key in ("group", "site", "receiver"):
        groups = defaultdict(list)
        for row in rows:
            groups[row[key]].append(row)
        result["by_" + key] = {
            k: {"timing": paired(groups[k]), "cost": costs(groups[k])}
            for k in sorted(groups)
        }
    return result
