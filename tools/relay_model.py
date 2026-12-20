"""Serial constrained-link model. Durations are seconds and speeds decimal Mbit/s."""

import math
import random
from collections import defaultdict
from dataclasses import asdict, dataclass

from relay_select import require

RATES = (0.5, 1, 2, 5, 20, 100)
EXTRA_BYTES = 256
SEED = 20261222
DRAWS = 10000


@dataclass(frozen=True)
class Receiver:
    size: int
    setup: float


@dataclass(frozen=True)
class Batch:
    files: int
    original: int
    packed: int
    inflate: float
    encode: float
    verify: float
    decode: float
    proposed: bool = True

    def times(self, receiver, cached, cold):
        sender = 0.0 if cached else self.encode + self.verify
        startup = receiver.setup if cold and self.proposed else 0
        software = receiver.size if cold and self.proposed else 0
        transfer = (
            self.packed + software + (EXTRA_BYTES * self.files if self.proposed else 0)
        )
        return sender, self.decode + startup, transfer

    def compare(self, rate, receiver, *, cached=False, cold=True):
        sender, recipient, transfer = self.times(receiver, cached, cold)
        base = wire(self.original, rate) + self.inflate
        proposed = wire(transfer, rate) + sender + recipient
        return {"direct_s": base, "total_s": proposed, "gain": 1 - proposed / base}

    def crossover(self, receiver, *, cached=False, cold=True):
        sender, recipient, transfer = self.times(receiver, cached, cold)
        extra = sender + recipient - self.inflate
        if transfer >= self.original:
            return 0.0
        if extra <= 0:
            return None
        return 8 * (self.original - transfer) / 1e6 / extra

    def summary(self, receiver):
        result = asdict(self)
        result["byte_saving"] = 1 - self.packed / self.original
        for cold in (True, False) if self.proposed else (False,):
            label = "cold" if cold else "installed"
            cases = {}
            for cached in (False, True):
                key = "cached" if cached else "one_off"
                sender, recipient, transfer = self.times(receiver, cached, cold)
                d = {
                    "sender_s": sender,
                    "recipient_s": recipient,
                    "transfer_bytes": transfer,
                    "cross_Mbps": self.crossover(receiver, cached=cached, cold=cold),
                }
                d["scenarios"] = {
                    str(v): self.compare(v, receiver, cached=cached, cold=cold)
                    for v in RATES
                }
                cases[key] = d
            # Repeated cold recipient copies. No credit for shared client caching.
            copies = {}
            for v in RATES:
                route = cases["cached"]["scenarios"][str(v)]
                saving = route["direct_s"] - route["total_s"]
                copies[str(v)] = (
                    None
                    if saving <= 0
                    else math.floor((self.encode + self.verify) / saving) + 1
                )
            cases["copies_to_recover_sender_cpu"] = copies
            result[label] = cases
        return result


def wire(size, rate):
    require(rate > 0 and size >= 0, "Nonpositive link or invalid size")
    return 8 * size / (rate * 1e6)


def aggregate(rows, method="delivery", timer="cpu"):
    require(len(rows) > 0, "Empty batch")

    def total(key):
        return sum(r[key] for r in rows)

    return Batch(
        files=len(rows),
        original=total("published_bytes"),
        packed=total(method + "_bytes"),
        inflate=total("gunzip_" + timer + "_s")
        if method in ("text", "xz6", "zstd19")
        else 0,
        encode=total(method + "_encode_" + timer + "_s"),
        verify=total(method + "_verify_" + timer + "_s"),
        decode=total(method + "_decode_" + timer + "_s"),
        proposed=method in ("text", "delivery"),
    )


def quantile(values, p):
    require(bool(values) and 0 <= p <= 1, "Invalid percentile")
    ordered = sorted(values)
    rank = (len(ordered) - 1) * p
    low = int(rank)
    return ordered[low] + (ordered[min(low + 1, len(values) - 1)] - ordered[low]) * (
        rank - low
    )


def bootstrap(rows, receiver, draws=DRAWS):
    """Date first, then site within the sampled date. Keep eight files per site."""
    by_day = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_day[r["group"]][r["site"]].append(r)
    require(
        len(by_day) == 8 and all(len(v) == 8 for v in by_day.values()), "Date coverage"
    )
    samples = []
    for day in sorted(by_day):
        grouped = by_day[day]
        require(all(len(group) == 8 for group in grouped.values()), "Site coverage")
        samples.append([aggregate(grouped[k]) for k in sorted(grouped)])
    rng = random.Random(SEED)
    values = {"one_off_1": [], "cached_5": [], "bytes": []}
    for _ in range(draws):
        combined = []
        for _ in range(8):
            cluster = rng.choice(samples)
            combined.extend(rng.choice(cluster) for _ in range(8))
        total = Batch(
            512,
            sum(r.original for r in combined),
            sum(r.packed for r in combined),
            0,
            sum(r.encode for r in combined),
            sum(r.verify for r in combined),
            sum(r.decode for r in combined),
        )
        values["one_off_1"].append(total.compare(1, receiver)["gain"])
        values["cached_5"].append(total.compare(5, receiver, cached=True)["gain"])
        values["bytes"].append(1 - total.packed / total.original)
    return {k: [quantile(v, 0.025), quantile(v, 0.975)] for k, v in values.items()}


def gate(exact, days, intervals):
    counts = {
        "nominal_day": all(day["inventory_bytes"] >= 1_000_000_000 for day in days),
        "byte_saving": 5 * exact["packed"] <= 3 * exact["original"],
    }
    for key, tag, rate in (("one_off_1", "one_off", "1"), ("cached_5", "cached", "5")):
        condition = exact["cold"][tag]["scenarios"][rate]
        counts[key] = {
            "practical_effect": 10 * condition["total_s"] <= 9 * condition["direct_s"],
            "positive_lower": intervals[key][0] > 0,
            "dates": sum(
                d["exact"]["cold"][tag]["scenarios"][rate]["gain"] > 0 for d in days
            )
            >= 7,
        }
    valid = (
        exact["files"] == 512
        and len(days) == 8
        and all(day["exact"]["files"] == 64 for day in days)
    )
    all_pass = (
        counts["nominal_day"]
        and counts["byte_saving"]
        and all(all(counts[k].values()) for k in ("one_off_1", "cached_5"))
    )
    return ("PROMISING" if all_pass else "STOP") if valid else "INCONCLUSIVE", counts


def extrapolate(sample, receiver, labels, archive_count):
    """Linear projection by represented published bytes, with actual file-count framing."""
    require(sample.proposed and sample.inflate == 0, "Expected a delivery sample")
    result = {}
    for key, volume in labels.items():
        factor = volume / sample.original
        scaled = Batch(
            archive_count,
            volume,
            round(factor * sample.packed),
            0,
            factor * sample.encode,
            factor * sample.verify,
            factor * sample.decode,
        )
        out = {"direct_Mbps_for_day": 8 * volume / 86400e6}
        for cached in (False, True):
            sender, recipient, transfer = scaled.times(receiver, cached, True)
            budget = 86400 - sender - recipient
            out["cached" if cached else "one_off"] = {
                "sender_s": sender,
                "recipient_s": recipient,
                "wire_bytes": transfer,
                "serial_Mbps_for_day": None
                if budget <= 0
                else 8 * transfer / budget / 1e6,
                "one": scaled.compare(1, receiver, cached=cached),
                "five": scaled.compare(5, receiver, cached=cached),
            }
        result[key] = out
    return result
