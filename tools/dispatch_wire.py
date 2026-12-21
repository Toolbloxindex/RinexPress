"""One additional decimal 8 Mb/s application ceiling. Feedback retains its byte charge."""

from flow_plan import require
from flow_wire import ACK, HEADER, STEP_MS


def deadline_ns(size, mbps):
    require(type(size) is int and size > 0 and mbps == 8, "Wire schedule")
    return (8000 * size + mbps - 1) // mbps


def boundaries(size, mbps):
    """(payload end, ns since slot start), including ACK budget in the last slot."""
    require(size >= HEADER.size + 1, "Truncated packet")
    step = mbps * 1000 * STEP_MS // 8
    for end in range(step, size, step):
        yield end, deadline_ns(end, mbps)
    yield size, deadline_ns(size + ACK.size, mbps)
