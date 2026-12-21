"""Independent installed-batch and conditional five-minute decisions."""

import random
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from australia_select import require
from quarter_model import ROUTES, assess, costs, paired, sensitivity, service_gate
from relay_model import EXTRA_BYTES, Receiver, aggregate, quantile
from window_model import LIMIT, nearest

DRAWS = 10_000
SEED = 20261226


def offset(day, slot, modified):
    start = datetime.strptime(day + slot, "%Y%j%H%M").replace(tzinfo=UTC)
    require(
        start.strftime("%Y%j%H%M") == day + slot and modified.endswith("Z"),
        "Clock format",
    )
    timestamp = datetime.fromisoformat(modified)
    return (timestamp - start - timedelta(seconds=900)).total_seconds()


def shifted(row, change=0):
    wait = max(0.0, row["lag_s"] + change)
    age = row["age_s"]
    return row | {"age_s": (None if age is None else age + wait)}


def supplement(row, stamp):
    require(row["id"] == stamp["id"], "Timestamp order")
    lag = offset(row["group"], row["slot"], stamp["last_modified"])
    data = row | {
        "last_modified": stamp["last_modified"],
        "lag_s": lag,
        "wait_s": max(0.0, lag),
    }
    extra = shifted(data)
    for route in ROUTES:
        timing = assess(extra, route)
        data["delayed_" + route + "_seconds"] = timing.seconds
        data["delayed_" + route + "_on_time"] = timing.in_time
    data["zero_cost_delayed"] = extra["age_s"] is not None and extra["age_s"] <= LIMIT
    return data


def batch(rows, route="delivery", timer="cpu"):
    valid = [r for r in rows if r["acquired"]]
    if not valid:
        return None
    require(route in ("legacy", "delivery"), "Exact transfer only")
    run = replace(aggregate(valid, route, timer), proposed=True)
    full = run.summary(Receiver(0, 0))
    del full["cold"]
    return full


def gain(result, key):
    name, rate = ("one_off", "1") if key == "one_off_1" else ("cached", "5")
    return result["installed"][name]["scenarios"][rate]["gain"]


def support(rows):
    by_date = Counter(r["group"] for r in rows if r["acquired"])
    by_site = Counter(r["site"] for r in rows if r["acquired"])
    total = sum(by_date.values())
    sites = sum(n >= 3 for n in by_site.values())
    check = (
        total >= 248
        and len(by_date) == 8
        and min(by_date.values()) >= 30
        and sites >= 60
    )
    return {
        "eligible": check,
        "acquired": total,
        "dates": dict(sorted(by_date.items())),
        "sites_at_least_three": sites,
    }


def site_totals(rows):
    valid = [r for r in rows if r["acquired"]]
    return (
        sum(assess(r, "direct").in_time for r in rows),
        sum(assess(r, "delivery").in_time for r in rows),
        len(valid),
        sum(r["published_bytes"] for r in valid),
        sum(r["delivery_bytes"] for r in valid),
        sum(r["delivery_encode_cpu_s"] + r["delivery_verify_cpu_s"] for r in valid),
        sum(r["delivery_decode_cpu_s"] for r in valid),
    )


def bootstrap(rows, draws=DRAWS):
    clusters = defaultdict(lambda: defaultdict(list))
    for row in rows:
        clusters[row["group"]][row["site"]].append(row)
    require(
        len(clusters) == 8
        and all(
            len(day) == 8 and all(len(site) == 4 for site in day.values())
            for day in clusters.values()
        ),
        "Balanced assignment",
    )
    require(len({r["site"] for r in rows}) == 64, "Site reuse")
    values = [
        [site_totals(clusters[d][k]) for k in sorted(clusters[d])]
        for d in sorted(clusters)
    ]
    stats = defaultdict(list)
    rng = random.Random(SEED)
    for _ in range(draws):
        combined = []
        for _day in range(8):
            cluster = rng.choice(values)
            combined.extend(rng.choice(cluster) for _site in range(8))
        direct, packed, n, original, stored, prep, recovery = map(
            sum, zip(*combined, strict=True)
        )
        stats["direct"].append(direct / 256)
        stats["proposed"].append(packed / 256)
        stats["difference"].append((packed - direct) / 256)
        if original:
            bits = 8 * (stored + EXTRA_BYTES * n)
            stats["bytes"].append(1 - stored / original)
            stats["one_off_1"].append(
                1 - (bits + 1e6 * (prep + recovery)) / (8 * original)
            )
            stats["cached_5"].append(1 - (bits + 5e6 * recovery) / (8 * original))
    return {
        k: [quantile(v, 0.025), quantile(v, 0.975)] for k, v in sorted(stats.items())
    }


def batch_gate(overall, dates, interval, eligible):
    if not eligible:
        return {"decision": "INCONCLUSIVE", "checks": {}}
    checks = {"bytes": 5 * overall["packed"] <= 3 * overall["original"]}
    days = {}
    for key in ("one_off_1", "cached_5"):
        days[key] = sum(gain(row["batch"], key) > 0 for row in dates.values())
        name, rate = ("one_off", "1") if key == "one_off_1" else ("cached", "5")
        case = overall["installed"][name]["scenarios"][rate]
        checks[key] = 10 * case["total_s"] <= 9 * case["direct_s"]
        checks[key + "_dates"] = days[key] >= 7
        checks[key + "_lower"] = interval[key][0] > 0
    return {
        "decision": "GO" if all(checks.values()) else "STOP",
        "checks": checks,
        "faster_dates": days,
    }


def lag_report(rows, seconds):
    extra = [shifted(r, seconds) for r in rows]
    valid = [r for r in extra if r["age_s"] is not None]
    return {
        "zero_cost_ceiling": sum(r["age_s"] <= LIMIT for r in valid),
        "zero_cost_misses": [r["id"] for r in valid if r["age_s"] > LIMIT],
        "timed": len(valid),
        "routes": {route: paired(extra, route) for route in ROUTES[1:]},
    }


def groups(rows, key):
    parts = defaultdict(list)
    for r in rows:
        parts[r[key]].append(r)
    return {
        label: {
            "timing": paired(items),
            "delayed": paired([shifted(r) for r in items]),
            "batch": batch(items),
        }
        for label, items in sorted(parts.items())
    }


def summarize(rows, draws=DRAWS):
    require(
        len(rows) == 256 and [r["id"] for r in rows] == list(range(256)),
        "Assignment order",
    )
    eligible = support(rows)
    intervals = bootstrap(rows, draws)
    observed = costs(rows)
    overall = batch(rows)
    dates = groups(rows, "group")
    gate = batch_gate(overall, dates, intervals, eligible["eligible"])
    timing = paired(rows)
    service = service_gate(
        timing, intervals["difference"][0], observed, eligible["eligible"]
    )
    lags = [r["lag_s"] for r in rows]
    return {
        "decision": gate["decision"],
        "backfill": gate,
        "clock_decision": service,
        "coverage": eligible,
        "timed": sum(r["age_s"] is not None for r in rows),
        "complete_grid": sum(r["complete_grid"] for r in rows),
        "cost": observed,
        "batch": overall,
        "legacy_batch": batch(rows, "legacy"),
        "wall_batch": batch(rows, timer="wall"),
        "interval": intervals,
        "origin": timing,
        "sensitivity": sensitivity(rows),
        "misses": {
            label: [r["id"] for r in rows if not assess(r, label).in_time]
            for label in ROUTES
        },
        "lag_s": {
            "negative": sum(v < 0 for v in lags),
            "minimum": min(lags),
            "median": quantile(lags, 0.5),
            "p95": nearest(lags, 95),
            "maximum": max(lags),
        },
        "delayed": {str(t): lag_report(rows, t) for t in (-30, 0, 30)},
        "by_date": dates,
        "by_source": groups(rows, "source"),
        "by_receiver": groups(rows, "receiver"),
        "by_site": groups(rows, "site"),
    }
