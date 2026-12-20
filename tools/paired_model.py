"""Deadline accounting for two required products per assigned station quarter."""

from collections import Counter, defaultdict

from quarter_model import (
    DRAWS,
    ROUTES,
    assess,
    bootstrap,
    costs,
    paired,
    sensitivity,
    service_gate,
)
from window_model import LIMIT

SEED = 20261225


def combine(obs, nav):
    """Keep the original observation timing fields separate from the paired clock."""
    data = dict(obs)
    data.update(
        pair=nav["pair"],
        nav_id=nav["id"],
        nav_issue=nav.get("problem"),
        observation_acquired=obs["acquired"],
        acquired=obs["acquired"] and "problem" not in nav,
        common_bytes=nav.get("published_bytes"),
        observation_age_s=obs["age_s"],
    )
    if not data["acquired"]:
        data["age_s"] = None
    for route in ROUTES:
        timing = assess(data, route)
        data["observation_" + route + "_on_time"] = obs[route + "_on_time"]
        data[route + "_on_time"] = timing.in_time
        data[route + "_seconds"] = timing.seconds
        data[route + "_remaining_s"] = (
            None if timing.seconds is None else LIMIT - timing.seconds
        )
        data[route + "_required_kbps"] = timing.required_kbps
    return data


def totals(rows):
    out = costs(rows)
    nav = sum(r.get("common_bytes", 0) for r in rows if r["acquired"])
    out.update(observations=out["original"], navigation=nav)
    out["original"] += nav
    for route in ROUTES[1:]:
        data = out[route]
        data["observations"] = data["bytes"]
        data["bytes"] += nav
        data["saving"] = (
            1 - data["bytes"] / out["original"] if out["original"] else None
        )
    return out


def coverage(rows):
    complete = Counter(r["site"] for r in rows if r["acquired"])
    hits = sum(n >= 20 for n in complete.values())
    n = sum(complete.values())
    return {
        "eligible": n >= 310 and hits >= 13,
        "acquired": n,
        "sites_20": hits,
        "by_site": {site: complete[site] for site in sorted({r["site"] for r in rows})},
    }


def report(rows, *, primary, draws=DRAWS):
    result = paired(rows)
    interval = bootstrap(rows, 14, 24, draws=draws, seed=SEED)
    cost = totals(rows)
    support = coverage(rows)
    output = {
        "coverage": support,
        "clock_valid": sum(r["age_s"] is not None for r in rows),
        "complete_grid": sum(r["acquired"] and r["complete_grid"] for r in rows),
        "primary": result,
        "interval": interval,
        "cost": cost,
        "sensitivity": sensitivity(rows),
        "misses": {
            key: [r["id"] // 2 for r in rows if not assess(r, key).in_time]
            for key in ROUTES
        },
    }
    if primary:
        gates = service_gate(
            result, interval["difference"][0], cost, support["eligible"]
        )
        output["decision"] = (
            "PROMISING" if gates["decision"] == "GO" else gates["decision"]
        )
        output["checks"] = gates["checks"]
    for field in ("site", "receiver"):
        groups = defaultdict(list)
        for row in rows:
            groups[row[field]].append(row)
        output["by_" + field] = {
            key: {"timing": paired(groups[key]), "cost": totals(groups[key])}
            for key in sorted(groups)
        }
    return output
