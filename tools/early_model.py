"""Integer-nanosecond producer, link and receiver scheduling for the early-source study."""

from dataclasses import dataclass

NS = 1_000_000_000
CLOSE = 900 * NS
LIMIT = 300 * NS
RESERVE = 15 * NS
LEADS = (900, 300, 120, 60, 30, 0)
DELAYS = (0, 30, 60)
RATES = (5500, 11000, 16500, 22000, 44000)


def wire(size, bps):
    if bps <= 0 or size < 0:
        raise ValueError("Invalid link")
    return (size * 8 * NS + bps - 1) // bps


def baseline(previous, bps):
    packed = previous["methods"]["delivery"]
    seconds = (
        5 * (packed["encode"]["cpu_s"] + packed["verify"]["cpu_s"])
        + packed["decode"]["cpu_s"]
    )
    return {
        "direct": CLOSE + RESERVE + wire(previous["published_bytes"], bps),
        "delivery": CLOSE
        + RESERVE
        + wire(packed["size"] + 1024, bps)
        + round(seconds * NS),
    }


@dataclass(frozen=True)
class Schedule:
    # Each link interval waits for the actual source block and its own predecessor.
    # Absolute finish(open) = max(ready_finish, open + occupancy + postprocess).
    ready_finish: int
    occupancy: int
    postprocess: int

    def finish(self, lead):
        if not 0 <= lead <= CLOSE:
            raise ValueError("Lead outside capture")
        return max(self.ready_finish, CLOSE - lead + self.occupancy + self.postprocess)

    def latest(self, target):
        if self.ready_finish > target:
            return None
        return target - self.occupancy - self.postprocess

    def before_close(self, target):
        start = self.latest(target)
        return None if start is None else max(0, CLOSE - start)


def schedule(data, bps, delay_s):
    if delay_s < 0:
        raise ValueError("Early arrivals cannot precede recording")
    cpu = link = occupied = 0
    for job in data["jobs"]:
        epoch = job["ticks"] * 100 + delay_s * NS
        available = max(CLOSE if job["close"] else 0, epoch)
        cpu = max(cpu, available) + 5 * job["sender_ns"]
        transfer = wire(job["wire_bytes"], bps)
        occupied += transfer
        link = max(link, cpu) + transfer
    fixed = data["receiver_ns"] + RESERVE
    return Schedule(link + fixed, occupied, fixed)
