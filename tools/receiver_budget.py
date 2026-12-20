"""Read a verified local copy packet and calculate the time left for extra work.

The modeled framing is the one used in the registered loopback demonstrations.
No packet contents are executed or extracted and no network connection is made.
"""

import argparse
import json
import math
import sys
from pathlib import Path

from native_copy import index_of, obj
from native_link import ENGINE, ROOT, TOOL_HASH
from native_pacing import require
from receiver_choice import ALL, inspect_packet, members

STUDY = ROOT / "studies/receiver/environment.json"


def overhead(name):
    """Two lengths, name and SHA-256 per item, as in native_pacing.pack."""
    return 42 + len(name.encode("ascii"))


def lengths(records, index_bytes):
    original = sum(r["bytes"] + overhead(r["name"]) for r in records)
    packet = index_bytes + overhead("index.json") + overhead("index.sha256")
    packet += sum(
        r["stored"] + overhead(obj(i, r["kind"])) for i, r in enumerate(records)
    )
    return original, packet


def quote(original, packet, software, mbps, work=None):
    """One serialized transfer. Additional work includes sender and receiver."""
    require(math.isfinite(mbps) and 1e-6 <= mbps <= 1e9, "Invalid link speed")
    require(
        work is None or math.isfinite(work) and (work == 0 or work >= 1e-9),
        "Expected zero or at least one nanosecond of finite work",
    )
    require(
        all(type(x) is int and x > 0 for x in (original, packet))
        and type(software) is int
        and 0 <= software <= 10**12,
        "Invalid transfer size",
    )
    extra = (
        software + overhead("software-1") + overhead("software-2") if software else 0
    )
    size = packet + extra
    saving = original - size
    per_byte = 8 / 1e6 / mbps
    result = {
        "mbps": mbps,
        "direct_wire_bytes": original,
        "packet_wire_bytes": packet,
        "software_bytes": software,
        "software_wire_bytes": extra,
        "combined_wire_bytes": size,
        "wire_bytes_saved": saving,
        "direct_wire_s": original * per_byte,
        "combined_wire_s": size * per_byte,
        "work_budget_s": saving * per_byte,
        "timing": "no_byte_advantage" if saving <= 0 else "work_not_measured",
    }
    if work is not None:
        net = saving * per_byte - work
        result.update(
            work_s=work,
            net_s_saved=net,
            break_even_mbps=(saving * 8 / 1e6) / work if work and saving > 0 else None,
            timing="faster" if net > 0 else "tie" if net == 0 else "slower",
        )
    return result


def software_bytes(mask, environment):
    require(
        environment["engine"] == ENGINE and environment["command"] == TOOL_HASH,
        "Unknown software catalog",
    )
    item = environment["catalog"][str(mask)]
    require(item["members"] == members(mask), "Member list changed")
    return item["with_command_bytes"]


def report(args):
    sys.path.insert(0, str(ROOT / "src"))
    from rinexpress import archive

    records, digest, index_bytes = index_of(args.packet, args.pin)
    mask, labels = inspect_packet(args.packet, digest, archive)
    direct, packed = lengths(records, index_bytes)
    route = args.receiver
    software = 0
    if args.software_bytes is not None:
        route = "custom"
        software = args.software_bytes
    elif route != "installed":
        profile = mask if route == "linux-subset" else ALL
        software = software_bytes(profile, json.loads(STUDY.read_bytes()))
    result = quote(direct, packed, software, args.mbps, args.work_seconds)
    result.update(
        receiver=route,
        files=len(records),
        index_sha256=digest,
        archive_recipes=labels,
        required_mask=mask,
        verification="Pinned object identities and headers only. Full recovery is still required.",
    )
    return result


def display(info):
    print(
        f"{info['files']} files at {info['mbps']:g} Mb/s with {info['receiver']} receiver"
    )
    print(f"Direct        {info['direct_wire_bytes']:>12,} bytes")
    print(f"Packet        {info['packet_wire_bytes']:>12,} bytes")
    print(f"Software      {info['software_wire_bytes']:>12,} bytes")
    print(f"Wire saving   {info['wire_bytes_saved']:>12,} bytes")
    if info["software_wire_bytes"]:
        print(
            "Software includes two wrapper records. The matching runtime is assumed present."
        )
    if info["work_budget_s"] > 0:
        print(
            f"To finish sooner, all extra work must take less than {info['work_budget_s']:.3f} s."
        )
    else:
        print("Direct transfer is at least as small before any processing cost.")
    if "work_s" in info:
        print(
            f"With {info['work_s']:.3f} extra seconds, modeled saving is {info['net_s_saved']:.3f} s."
        )
        if info["break_even_mbps"] is not None:
            print(f"Break-even throughput is {info['break_even_mbps']:.3f} Mb/s.")
    print(
        "Assumes serial processing and the demonstration framing. Keep the originals."
    )
    print(info["verification"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet", type=Path)
    p.add_argument("--pin", required=True, help="Independently retained index SHA-256")
    p.add_argument(
        "--mbps",
        type=float,
        required=True,
        help="Application throughput in decimal Mb/s",
    )
    choices = p.add_mutually_exclusive_group()
    choices.add_argument(
        "--receiver",
        choices=("installed", "linux-all", "linux-subset"),
        default="installed",
    )
    choices.add_argument(
        "--software-bytes", type=int, help="Other receiver + command, before framing"
    )
    p.add_argument(
        "--work-seconds",
        type=float,
        help="Extra elapsed sender, setup and recovery time over direct",
    )
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    try:
        info = report(args)
        if args.json:
            print(json.dumps(info, indent=2, allow_nan=False))
        else:
            display(info)
    except (OSError, ValueError, TypeError, KeyError, ImportError) as error:
        p.error(str(error))
