"""A two-stage processing pipeline with a paced link and at most two frames in flight."""

from collections import Counter
from itertools import combinations_with_replacement
from math import factorial, prod
from typing import NamedTuple

from cadence_inventory import NS, require

CLOSE = 900 * NS
FRAMING = 256
RATES = (500, 1000, 2000, 5000, 20000)
PRIMARY = 2000
SEQUENCES = 8**8


class Sample(NamedTuple):
    raw: int
    payload: int
    prepare: int
    decode: int


class Object(NamedTuple):
    filename: str
    source: str
    raw: int
    release: int
    measured: Sample | None


class Job(NamedTuple):
    size: int
    prepare: int
    decode: int
    release: int


def ceil_ratio(x, y):
    return (x + y - 1) // y


def profile(slot):
    data = [r.measured for r in slot if r.measured is not None]
    require(
        len(data) == 8 and all(x.raw > 0 for x in data), "Eight positive observations"
    )
    return data


def totals(samples):
    return Sample(*[sum(parts) for parts in zip(*samples, strict=True)])


def predicted(raw, reference):
    n = reference.raw
    return Sample(
        raw,
        ceil_ratio(raw * reference.payload, n),
        ceil_ratio(raw * reference.prepare, n),
        ceil_ratio(raw * reference.decode, n),
    )


def schedule(slot, route="archive", timing="ready", origin=0):
    require(
        route in ("archive", "direct", "stress", "pass_unknown", "supported"), "Route"
    )
    require(timing in ("ready", "nominal", "modified"), "Release scenario")
    tested = profile(slot)
    rate = totals(tested)
    represented = {r.source for r in slot if r.measured is not None}
    order = sorted(
        slot,
        key=lambda r: (max(0, r.release) if timing == "modified" else 0, r.filename),
    )
    jobs = []
    for item in order:
        release = origin
        if timing == "modified":
            release += max(0, item.release)
        if timing == "nominal":
            release += 120 * NS
        if (
            route == "direct"
            or route == "pass_unknown"
            and item.measured is None
            or route == "supported"
            and item.source not in represented
        ):
            jobs.append(Job(item.raw, 0, 0, release))
            continue
        _, payload, prepare, decode = item.measured or predicted(item.raw, rate)
        if route == "stress":
            payload, prepare, decode = (
                ceil_ratio(v * 5, 4) for v in (payload, prepare, decode)
            )
        jobs.append(Job(payload + FRAMING, prepare, decode, release))
    return jobs


def simulate(jobs, kbps):
    """Integer ns. Sending waits for recipient completion two files back."""
    require(kbps > 0 and jobs, "Schedule")
    sender = wire = receiver = serial = 0
    send_start = send_stop = previous = last = 0
    for size, prep, decode, release in jobs:
        occupied = ceil_ratio(size * 8_000_000, kbps)
        prepared = max(release, send_start) + prep
        send_start = max(prepared, send_stop, previous)
        send_stop = send_start + occupied
        previous, last = last, max(send_stop, last) + decode
        serial = max(serial, release) + prep + occupied + decode
        sender += prep
        receiver += decode
        wire += occupied
    lower = max(sender, wire, receiver)
    require(lower <= last <= serial, "Pipeline bounds")
    return {
        "finish_ns": last,
        "serial_ns": serial,
        "ideal_ns": lower,
        "sender_ns": sender,
        "wire_ns": wire,
        "receiver_ns": receiver,
        "limiter": max((sender, "sender"), (receiver, "receiver"), (wire, "wire"))[1],
    }


def minimum_rate(jobs):
    """Smallest whole decimal kb/s for this clock, up to 10^9 kb/s."""
    low, high = 0, 1_000_000_000
    if simulate(jobs, high)["finish_ns"] > CLOSE:
        return None
    while low + 1 < high:
        candidate = (low + high) // 2
        if simulate(jobs, candidate)["finish_ns"] <= CLOSE:
            high = candidate
        else:
            low = candidate
    return high


def as_seconds(values):
    return {
        k.removesuffix("_ns") + "_s": v / NS
        for k, v in values.items()
        if k.endswith("_ns")
    } | {"limiter": values["limiter"]}


def gate(raw_bytes, archive_bytes, direct, proposed, pressure):
    require(len(direct) == len(proposed) == 32 and len(pressure) == 8, "All windows")
    direct_pass = sum(t <= CLOSE for t in direct)
    proposed_pass = sum(t <= CLOSE for t in proposed)
    checks = {
        "nominal": proposed_pass >= 30,
        "direct": direct_pass <= 16,
        "saving": raw_bytes > 0 and 20 * archive_bytes <= 13 * raw_bytes,
        "stress": all(t < 4 * CLOSE for t in pressure),
    }
    return {
        "decision": "PROMISING" if all(checks.values()) else "STOP",
        "checks": checks,
        "direct": direct_pass,
        "proposed": proposed_pass,
        "stressed_hours": sum(t < 4 * CLOSE for t in pressure),
        "raw_bytes": raw_bytes,
        "wire_bytes": archive_bytes,
        "saving": 1 - archive_bytes / raw_bytes,
    }


def multiplicities():
    """Each multiset represents exactly 8! divided by the product of its count factorials."""
    for sample in combinations_with_replacement(range(8), 8):
        den = prod(factorial(n) for n in Counter(sample).values())
        yield sample, factorial(8) // den


def tails(counts, mass):
    require(
        sum(counts.values()) == mass and min(counts.values()) >= 0, "Resampling mass"
    )
    values = []
    total = 0
    for point in sorted(counts):
        total += counts[point]
        if not values and total * 40 >= mass:
            values.append(point)
        if total * 40 >= 39 * mass:
            values.append(point)
            break
    require(len(values) == 2, "Percentiles")
    return values


def weighted_finish(template, parameters):
    """Specialization of the bounded recurrence at 2 Mb/s, with all objects held."""
    original, body, encode, decode = parameters
    send_start = send_stop = previous = last = 0
    for raw, measured in template:
        if measured is None:
            packed = (body * raw + original - 1) // original
            prep = (encode * raw + original - 1) // original
            recover = (decode * raw + original - 1) // original
        else:
            _, packed, prep, recover = measured
        send_start = max(send_start + prep, send_stop, previous)
        send_stop = send_start + (packed + FRAMING) * 4000
        previous, last = last, max(send_stop, last) + recover
    return last


def resample(slots):
    """Hold the observed transfers fixed. Vary only the projection on all other files."""
    require(len(slots) == 4, "Complete hour")
    profile_set = [profile(slot) for slot in slots]
    templates = [[(r.raw, r.measured) for r in slot] for slot in slots]
    for slot, records, template in zip(slots, profile_set, templates, strict=True):
        check = simulate(schedule(slot), PRIMARY)["finish_ns"]
        require(
            weighted_finish(template, totals(records)) == check,
            "Specialized recurrence",
        )
    spread = [Counter() for _ in slots]
    hits = Counter()
    for draw, weight in multiplicities():
        success = 0
        for i, observed in enumerate(profile_set):
            params = totals([observed[j] for j in draw])
            finish = weighted_finish(templates[i], params)
            spread[i][finish] += weight
            success += finish <= CLOSE
        hits[success] += weight
    require(sum(hits.values()) == SEQUENCES, "Incomplete draw support")
    return hits, [
        {
            "central_s": [t / NS for t in tails(distribution, SEQUENCES)],
            "within": sum(m for t, m in distribution.items() if t <= CLOSE),
            "range_s": [min(distribution) / NS, max(distribution) / NS],
        }
        for distribution in spread
    ]


def combine(histograms):
    require(len(histograms) == 8, "Date count")
    result = Counter({0: 1})
    for histogram in histograms:
        require(sum(histogram.values()) == SEQUENCES, "Date total")
        total = Counter()
        for earlier, m in result.items():
            for current, n in histogram.items():
                total[earlier + current] += m * n
        result = total
    denominator = SEQUENCES ** len(histograms)
    passed = sum(m for count, m in result.items() if count >= 30)
    return {
        "denominator": str(denominator),
        "counts": {str(k): str(v) for k, v in sorted(result.items())},
        "central": tails(result, denominator),
        "counts_at_least_30": str(passed),
        "fraction_at_least_30": passed / denominator,
    }
