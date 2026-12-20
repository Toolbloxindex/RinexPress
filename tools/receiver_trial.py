"""Audit whether selecting compatible prebuilt software changes cold delivery."""

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

from native_link import (
    ENGINE,
    ROOT,
    TOOL,
    TOOL_HASH,
    WINDOWS,
    elapsed_cpu,
    install,
    invoke,
    panel,
    trusted,
)
from native_pacing import (
    checks,
    load,
    paced,
    pack,
    recover,
    require,
    sha,
    store,
    verify,
)
from receiver_checks import CHECKS, test
from receiver_choice import (
    ALL,
    BIT,
    catalog,
    inspect_packet,
    install_trusted,
    mask_for,
    members,
)

WORK = ROOT / "build/receiver-study"
OUT = ROOT / "studies/receiver"
JOBS = ("direct", "full", "selected", "selected", "full", "direct")


def controls(evidence):
    require(
        evidence["trusted_zip"] == ENGINE
        and set(evidence["cases"]) == {*BIT, "gzip-zlib"}
        and sorted(evidence["tests"])
        == sorted(["Object hash"] * 5 + ["Unexpected object", "Object recipe"]),
        "Negative controls",
    )
    for k, case in evidence["cases"].items():
        require(
            case["full"]
            and case["subset"]
            and case["crx_without_helpers"]
            and case["missing_helper_rejected"] == (k in BIT)
            and case["mask"] == BIT.get(k, 0),
            "Writer verification",
        )


def timed(fn):
    start, cpu = time.perf_counter(), elapsed_cpu()
    result = fn()
    return result, {"wall_s": time.perf_counter() - start, "cpu_s": elapsed_cpu() - cpu}


def select(route, packet, receipt, library, inventory):
    variants, summary = inventory
    if route == "selected":
        mask, labels = inspect_packet(packet, receipt["indexSHA256"], library)
    else:
        mask, labels = ALL, []
    blob = variants[mask]
    command = TOOL.read_bytes()
    require(
        sha(command) == TOOL_HASH and sha(blob) == summary[str(mask)]["sha256"],
        "Source package changed",
    )
    return mask, labels, {"software-1": blob, "software-2": command}


def trial(j, source, table, inventory, selected, digest):
    route = JOBS[j]
    wire, stream, mask, software = table[route]
    start, cpu = time.perf_counter(), elapsed_cpu()
    arrived, duration = paced(wire, 1)
    complete = time.perf_counter()
    files = recover(arrived, stream)
    destination = WORK / f"r{j:02d}"
    destination.mkdir()
    if software:
        for name, trusted_blob in software.items():
            require(files.pop(name) == trusted_blob, "Wire software mismatch")
    for name, data in files.items():
        (destination / name).write_bytes(data)
    if route == "direct":
        finished = destination
        record = None
    else:
        local = install_trusted(WORK / f"library{j:02d}", mask, inventory)
        finished = WORK / f"restored{j:02d}"
        record = invoke(local, "restore", destination, finished, digest)
    identities = verify(finished, selected)
    end = time.perf_counter()
    result = {
        "id": j,
        "route": route,
        "wire_bytes": len(arrived),
        "wire_s": duration,
        "elapsed_s": end - start,
        "receiver_s": end - complete,
        "cpu_s": elapsed_cpu() - cpu,
        "wire_sha256": sha(arrived),
        "restored": identities,
        "receipt": record,
    }
    store(WORK / f"r{j:02d}.json", result)
    verify(source, selected)
    print(
        j,
        route,
        "total excluding sender preparation",
        round(end - start, 3),
        "s",
        flush=True,
    )


def run(cache):
    from native_abi import inspect
    from relay_package import SOURCE

    require(
        sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1,
        "Use one Linux CPU",
    )
    abi = inspect(SOURCE)
    require(
        abi["python"] == "3.14.4"
        and abi["machine"] == "x86_64"
        and abi["sys_zstd"] == "1.5.7",
        "Different runtime",
    )
    evidence = load(CHECKS)
    controls(evidence)
    selected = panel()
    WORK.mkdir(exist_ok=False)
    store(WORK / "checks.json", evidence)
    source = WORK / "original"
    source.mkdir()
    for name in selected:
        shutil.copyfile(cache / name, source / name)
    verify(source, selected)
    trusted_pkg = trusted()
    local = install(WORK / "trusted", trusted_pkg, "receiver_full")
    library = sys.modules["receiver_full.archive"]
    inventory, prebuild = timed(catalog)
    packet = WORK / "packet"
    receipt, prepare = timed(lambda: invoke(local, "prepare", source, packet))
    verify(source, selected)
    original = {p.name: p.read_bytes() for p in sorted(source.iterdir())}
    stream = {p.name: p.read_bytes() for p in sorted(packet.iterdir())}
    direct = pack(original)
    table = {"direct": (direct, original, None, {})}
    provenance = {}
    for route in ("full", "selected"):
        decision, charge = timed(
            lambda k=route: select(k, packet, receipt, library, inventory)
        )
        mask, labels, software = decision
        packet_stream = stream | software
        wire = pack(packet_stream)
        table[route] = (wire, packet_stream, mask, software)
        provenance[route] = {
            "mask": mask,
            "recipes": labels,
            "selection": charge,
            "software_bytes": sum(len(b) for b in software.values()),
        }
    environment = {
        "cpu": next(iter(os.sched_getaffinity(0))),
        "abi": abi,
        "engine": ENGINE,
        "command": TOOL_HASH,
        "catalog": inventory[1],
        "prebuild": prebuild,
        "prepare": prepare,
        "receipt": receipt,
        "methods": provenance,
        "packet_sha256": sha(pack(stream)),
        "wire": {
            name: {"bytes": len(data[0]), "sha256": sha(data[0])}
            for name, data in table.items()
        },
    }
    store(WORK / "environment.json", environment)
    begin = time.monotonic()
    for j in range(len(JOBS)):
        require(time.monotonic() - begin < 1680, "Expired")
        trial(j, source, table, inventory, selected, receipt["indexSHA256"])
    require(time.monotonic() - begin <= 1800, "Paced time limit exceeded")
    store(WORK / "summary.json", analyze(WORK))
    print("Completed six paced transfers in", time.monotonic() - begin, "s.")


def decide(times, software, prebuild, valid):
    selected, direct, full = times["selected"], times["direct"], times["full"]
    require(len(selected) == len(direct) == len(full) == 2, "Incomplete schedule")
    checks = {
        "size": 4 * software["selected"] <= software["full"],
        "vs_direct": all(
            10 * s <= 9 * d for s, d in zip(selected, direct, strict=True)
        ),
        "vs_full": all(10 * s <= 9 * f for s, f in zip(selected, full, strict=True)),
    }
    return {
        "decision": ("PROMISING" if all(checks.values()) else "STOP")
        if valid
        else "INCONCLUSIVE",
        "checks": checks,
        "pacing_valid": valid,
        "times_s": dict(times),
        "software_bytes": software,
        "vs_direct": [1 - s / d for s, d in zip(selected, direct, strict=True)],
        "vs_full": [1 - s / f for s, f in zip(selected, full, strict=True)],
        "vs_direct_including_prebuild": [
            1 - (s + prebuild) / d for s, d in zip(selected, direct, strict=True)
        ],
    }


def analyze(folder):
    controls(load(folder / "checks.json"))
    selected = panel()
    env = load(folder / "environment.json")
    variants = env["catalog"]
    require(len(variants) == 32, "Incomplete catalog")
    for i in range(32):
        item = variants[str(i)]
        require(
            item["members"] == members(i)
            and len(item["sha256"]) == 64
            and item["zip_bytes"] + TOOL.stat().st_size == item["with_command_bytes"],
            "Variant",
        )
    require(
        variants[str(ALL)]["sha256"] == ENGINE == env["engine"]
        and variants[str(ALL)]["with_command_bytes"] == 3_362_463
        and env["command"] == sha(TOOL.read_bytes()) == TOOL_HASH,
        "Software identity",
    )
    methods = env["methods"]
    require(
        methods["full"]["mask"] == ALL
        and methods["selected"]["mask"] == mask_for(methods["selected"]["recipes"]),
        "Chosen variant",
    )
    software = {}
    for name, choice in methods.items():
        software[name] = variants[str(choice["mask"])]["with_command_bytes"]
        require(choice["software_bytes"] == software[name], "Software totals")
    require(
        env["wire"]["full"]["bytes"] - software["full"]
        == env["wire"]["selected"]["bytes"] - software["selected"],
        "Framing mismatch",
    )
    elapsed = {"full": [], "selected": [], "direct": []}
    valid = True
    receipt = env["receipt"]
    require(receipt["files"] == 16 and receipt["sourceBytes"] == 10_689_094, "Sender")
    for j, name in enumerate(JOBS):
        rec = load(folder / f"r{j:02d}.json")
        wire = env["wire"][name]
        require(
            rec["id"] == j
            and rec["route"] == name
            and rec["restored"] == selected
            and rec["wire_bytes"] == wire["bytes"]
            and rec["wire_sha256"] == wire["sha256"]
            and rec["elapsed_s"] + 1e-6 >= rec["wire_s"] + rec["receiver_s"]
            and min(rec["wire_s"], rec["receiver_s"], rec["cpu_s"]) > 0,
            "Trial evidence",
        )
        if name != "direct":
            require(
                all(
                    rec["receipt"][k] == receipt[k]
                    for k in ("files", "packetBytes", "sourceBytes", "indexSHA256")
                ),
                "Packet differs",
            )
        valid &= 0.99 <= rec["wire_s"] * 125000 / rec["wire_bytes"] <= 1.15
        sender = (
            0
            if name == "direct"
            else (env["prepare"]["wall_s"] + methods[name]["selection"]["wall_s"])
        )
        elapsed[name].append(rec["elapsed_s"] + sender)
    result = decide(elapsed, software, env["prebuild"]["wall_s"], valid)
    result["total_catalog_zip_bytes"] = sum(x["zip_bytes"] for x in variants.values())
    result["matches_previous_node"] = {
        "index": receipt["indexSHA256"] == WINDOWS["index"],
        "packet": env["packet_sha256"] == WINDOWS["packet"],
        "direct": env["wire"]["direct"]["sha256"] == WINDOWS["direct"],
    }
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=("test", "run", "check"))
    p.add_argument("--cache", type=Path, default=ROOT / "cache/relay")
    a = p.parse_args()
    checks()
    os.environ["GOMAXPROCS"] = "1"
    if a.step == "test":
        test()
    if a.step == "run":
        run(a.cache)
    if a.step == "check":
        result = analyze(OUT)
        require(result == load(OUT / "summary.json"), "Recomputed decision changed")
        print(result["decision"], result["checks"])
