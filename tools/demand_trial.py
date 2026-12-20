"""Cold-wire on-demand profiling of one known packet. Received code stays inert."""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import demand_checks
from demand_checks import CHECKS, install, package, restore_gnu
from demand_package import (
    BRIDGE,
    BRIDGE_PIN,
    CATALOG_PIN,
    full,
    inventory,
    local_archive,
    planned_mask,
    software,
    subset,
)
from native_gzip import GZIP_PIN
from native_link import (
    ENGINE,
    ROOT,
    TOOL_HASH,
    WINDOWS,
    elapsed_cpu,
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
from receiver_choice import ALL, BIT, inspect_packet, members
from receiver_trial import timed

OUT = ROOT / "studies/demand"
WORK = ROOT / "build/demand-study"
JOBS = ("direct", "full", "demand", "demand", "full", "direct", "gnu", "gnu")


def controls(evidence):
    catalog = inventory()
    require(len(evidence["masks"]) == ALL + 1, "Missing combinations")
    for mask, row in enumerate(evidence["masks"]):
        expected = catalog[str(mask)]
        labels = ["gzip-zlib", *(k for k, bit in BIT.items() if mask & bit)]
        require(
            row["mask"] == mask
            and row["verified"]
            and row["sha256"] == expected["sha256"]
            and row["files"] == 1 + mask.bit_count()
            and row["software_bytes"] == expected["with_command_bytes"]
            and row["recipes"] == sorted(labels)
            and min(row["wall_s"], row["cpu_s"]) > 0,
            "Synthetic mask result",
        )
    require(
        evidence["rejected"]
        == [
            "Profile identity",
            "Incorrect pinned index",
            "Only the installed classic substitution is supported",
            "Invalid writer mask",
            "Unexpected object",
            "Object hash",
        ],
        "Negative controls",
    )
    gnu = evidence["gnu"]
    if gnu["verified"]:
        require(
            gnu["mask"] == 0
            and gnu["gzip"] == GZIP_PIN
            and gnu["header_bytes"] > 10
            and gnu["rejected"] == "GNU source mismatch",
            "System writer control",
        )


def prepare(source, selected, library):
    verify(source, selected)
    packet = WORK / "packet"
    receipt = invoke(library, "prepare", source, packet)
    verify(source, selected)
    require(receipt["indexSHA256"] == WINDOWS["index"], "Unexpected index")
    return receipt


def sender(j, route, packet, pin):
    stream = {p.name: p.read_bytes() for p in sorted(packet.iterdir())}
    require(sha(pack(stream)) == WINDOWS["packet"], "Unexpected data frame")
    if route == "full":
        files = full()
        choice = {"mask": ALL, "recipes": [], "required": None}
    else:
        files, choice = package(packet, pin, WORK / f"send{j:02d}", route == "gnu")
    keys = [f"software-{i + 1}" for i in range(len(files))]
    wire = pack(stream | dict(zip(keys, files.values(), strict=True)))
    info = {
        "mask": choice["mask"],
        "recipes": choice["recipes"],
        "required": choice["required"],
        "software_bytes": sum(len(b) for b in files.values()),
        "software_sha256": [sha(v) for v in files.values()],
    }
    return wire, tuple(stream) + tuple(keys), info


def recipient(j, route, incoming, dest, pin):
    catalog = inventory()
    if route == "full":
        mask = ALL
        assets = full()
    else:
        needed, _ = inspect_packet(dest, pin, local_archive())
        mask = planned_mask(needed, route == "gnu")
        assets = software(subset(mask, catalog), route == "gnu")
    require(
        incoming == {f"software-{i + 1}": b for i, b in enumerate(assets.values())},
        "Software identity mismatch",
    )
    # Only independently reconstructed local material can be installed.
    library = install(WORK / f"receiver{j:02d}", mask, assets["receiver.zip"], catalog)
    result = WORK / f"restored{j:02d}"
    if route == "gnu":
        receipt = restore_gnu(library, dest, result, pin)
    else:
        receipt = invoke(library, "restore", dest, result, pin)
    return result, receipt


def attempt(j, route, selected, original, pin):
    if route == "direct":
        wire = pack(original)
        require(sha(wire) == WINDOWS["direct"], "Unexpected direct frame")
        allowed = tuple(original)
        plan = {
            "mask": None,
            "recipes": [],
            "required": None,
            "software_bytes": 0,
            "software_sha256": [],
        }
        sent = {"cpu_s": 0.0, "wall_s": 0.0}
    else:
        (wire, allowed, plan), sent = timed(
            lambda: sender(j, route, WORK / "packet", pin)
        )
    start, cpu = time.perf_counter(), elapsed_cpu()
    arrived, duration = paced(wire, 1)
    complete = time.perf_counter()
    files = recover(arrived, allowed)
    require(sha(arrived) == sha(wire), "Transfer changed")
    incoming = {}
    for i in range(len(plan["software_sha256"])):
        key = f"software-{i + 1}"
        incoming[key] = files.pop(key)
    require(not any(k.startswith("software-") for k in files), "Undeclared software")
    destination = WORK / f"r{j:02d}"
    destination.mkdir()
    for name, data in files.items():
        (destination / name).write_bytes(data)
    if route == "direct":
        finished, record = destination, None
    else:
        finished, record = recipient(j, route, incoming, destination, pin)
    identities = verify(finished, selected)
    end = time.perf_counter()
    return {
        "id": j,
        "route": route,
        "plan": plan,
        "sender": sent,
        "wire_bytes": len(wire),
        "wire_sha256": sha(wire),
        "wire_s": duration,
        "elapsed_s": end - start,
        "receiver_s": end - complete,
        "cpu_s": elapsed_cpu() - cpu,
        "restored": identities,
        "receipt": record,
    }


def run(cache):
    from native_abi import inspect
    from relay_package import SOURCE

    begin = time.monotonic()
    require(
        sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1,
        "Single Linux CPU",
    )
    abi = inspect(SOURCE)
    require(
        abi["python"] == "3.14.4"
        and abi["machine"] == "x86_64"
        and abi["sys_zstd"] == "1.5.7",
        "Runtime",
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
    original = {p.name: p.read_bytes() for p in sorted(source.iterdir())}
    trusted()
    library = install(WORK / "sender", ALL, full()["receiver.zip"], inventory())
    receipt, charge = timed(lambda: prepare(source, selected, library))
    used = {
        p.name: sha(p.read_bytes())
        for p in (
            Path(__file__),
            BRIDGE,
            demand_checks.BUILDER,
            ROOT / "tools/demand_checks.py",
            ROOT / "tools/receiver_choice.py",
            ROOT / "tools/native_pacing.py",
            ROOT / "tools/native_link.py",
            ROOT / "tools/native_copy.py",
        )
    }
    env = {
        "cpu": next(iter(os.sched_getaffinity(0))),
        "abi": abi,
        "engine": ENGINE,
        "command": TOOL_HASH,
        "catalog": CATALOG_PIN,
        "prepare": charge,
        "receipt": receipt,
        "artifacts": used,
    }
    store(WORK / "environment.json", env)
    for j, key in enumerate(JOBS):
        require(time.monotonic() - begin < 1670, "Budget expired")
        try:
            require(key != "gnu" or evidence["gnu"]["verified"], "GNU control failed")
            row = attempt(j, key, selected, original, receipt["indexSHA256"])
        except (ValueError, OSError, subprocess.SubprocessError) as err:
            row = {"id": j, "route": key, "error": type(err).__name__}
            if key != "gnu":
                store(WORK / f"r{j:02d}.json", row)
                raise
        store(WORK / f"r{j:02d}.json", row)
        verify(source, selected)
        print(j, "complete", flush=True)
    require(time.monotonic() - begin <= 1800, "Budget exceeded")
    store(WORK / "summary.json", analyze(WORK))
    print("Completed", len(JOBS), "transfers in", time.monotonic() - begin, "s.")


def valid_pairing(elapsed, software_bytes, paced_ok):
    demand, full_values, direct = [elapsed[k] for k in ("demand", "full", "direct")]
    require(len(demand) == len(full_values) == len(direct) == 2, "Incomplete pairs")
    conditions = {
        "software": 4 * software_bytes["demand"] <= software_bytes["full"],
        "direct": all(10 * s <= 9 * b for s, b in zip(demand, direct, strict=True)),
        "full": all(10 * s <= 9 * b for s, b in zip(demand, full_values, strict=True)),
    }
    decision = "PROMISING" if all(conditions.values()) else "STOP"
    return {"decision": decision if paced_ok else "INCONCLUSIVE", "checks": conditions}


def verify_plan(route, row, evidence, previous):
    plan = row["plan"]
    if route == "direct":
        require(
            row["wire_sha256"] == WINDOWS["direct"]
            and row["wire_bytes"] == previous["wire"]["direct"]["bytes"]
            and plan["mask"] is None
            and not plan["software_sha256"]
            and not plan["software_bytes"],
            "Direct frame",
        )
        return
    mask = {"full": ALL, "demand": 1, "gnu": 0}[route]
    require(
        plan["mask"] == mask
        and members(mask) == previous["catalog"][str(mask)]["members"],
        "Mask",
    )
    if route != "full":
        require(
            plan["required"] == 1 and plan["recipes"] == ["gzip-classic-32k"],
            "Packet recipes",
        )
    expected = previous["catalog"][str(mask)]
    software_bytes = expected["with_command_bytes"]
    hashes = [expected["sha256"], TOOL_HASH]
    if route == "gnu":
        hashes.append(BRIDGE_PIN)
        software_bytes += BRIDGE.stat().st_size
        require(software_bytes == evidence["gnu"]["software_bytes"], "GNU charge")
    else:
        stored = previous["wire"]["selected" if route == "demand" else "full"]
        require(row["wire_sha256"] == stored["sha256"], "Historical wire identity")
    require(
        plan["software_sha256"] == hashes and plan["software_bytes"] == software_bytes,
        "Software charges",
    )
    base = (
        previous["wire"]["full"]["bytes"]
        - previous["methods"]["full"]["software_bytes"]
        - 104
    )
    require(
        row["wire_bytes"] == base + software_bytes + 52 * len(hashes), "Wire charge"
    )


def analyze(folder):
    evidence = load(folder / "checks.json")
    controls(evidence)
    env = load(folder / "environment.json")
    previous = load(ROOT / "studies/receiver/environment.json")
    require(
        env["engine"] == ENGINE
        and env["command"] == TOOL_HASH
        and env["catalog"] == CATALOG_PIN
        and env["artifacts"]["native_gzip.py"]
        == sha(BRIDGE.read_bytes())
        == BRIDGE_PIN,
        "Implementation identity",
    )
    receipt = env["receipt"]
    require(
        all(
            receipt[k] == previous["receipt"][k]
            for k in (
                "files",
                "packed",
                "originals",
                "sourceBytes",
                "metadataBytes",
                "packetBytes",
                "indexSHA256",
            )
        )
        and receipt["indexSHA256"] == WINDOWS["index"],
        "Prepared packet",
    )
    work = env["prepare"]
    require(min(work["cpu_s"], work["wall_s"]) > 0, "Preparation duration")
    selected = panel()
    valid = True
    system_valid = True
    cpu = work["cpu_s"]
    routes = {k: [] for k in sorted(set(JOBS))}
    charges = {}
    timings = {k: [] for k in routes}
    issues = []
    for j, key in enumerate(JOBS):
        row = load(folder / f"r{j:02d}.json")
        require(row["route"] == key and row["id"] == j, "Schedule")
        if "error" in row:
            require(key == "gnu", "Primary failure")
            issues.append(row)
            continue
        require(row["restored"] == selected, "Original identity")
        verify_plan(key, row, evidence, previous)
        packing = row["sender"]
        if key == "direct":
            require(
                row["receipt"] is None and packing["wall_s"] == packing["cpu_s"] == 0,
                "Direct setup",
            )
            sender = 0
        else:
            require(
                all(
                    row["receipt"][k] == receipt[k]
                    for k in ("files", "sourceBytes", "packetBytes", "indexSHA256")
                )
                and min(packing["cpu_s"], packing["wall_s"]) > 0,
                "Recovery or package preparation",
            )
            sender = work["wall_s"] + packing["wall_s"]
        require(
            row["elapsed_s"] + 1e-6 >= row["wire_s"] + row["receiver_s"]
            and min(row["wire_s"], row["receiver_s"], row["cpu_s"]) > 0,
            "Duration",
        )
        cpu += packing["cpu_s"] + row["cpu_s"]
        ratio = row["wire_s"] * 125000 / row["wire_bytes"]
        if key == "gnu":
            system_valid &= 0.99 <= ratio <= 1.15
        else:
            valid &= 0.99 <= ratio <= 1.15
        total = sender + row["elapsed_s"]
        times = {
            "id": j,
            "sender_s": sender,
            "wire_s": row["wire_s"],
            "receiver_s": row["receiver_s"],
            "nonwire_s": total - row["wire_s"],
            "total_s": total,
            "pacing": ratio,
            "wire_bytes": row["wire_bytes"],
        }
        timings[key].append(total)
        routes[key].append(times)
        charges[key] = row["plan"]["software_bytes"]
    verdict = valid_pairing(timings, charges, valid)
    for route in ("demand", "full", "gnu"):
        for i, row in enumerate(routes[route]):
            ref = routes["direct"][i]
            gain = ref["wire_bytes"] - row["wire_bytes"]
            extra = row["nonwire_s"] - ref["nonwire_s"]
            row["work_s"] = extra
            row["budget_at_1_mbps_s"] = 8 * gain / 1e6
            row["break_even_mbps"] = (
                8 * gain / 1e6 / extra if extra > 0 and gain > 0 else None
            )
            row["gain_direct"] = 1 - row["total_s"] / ref["total_s"]
            row["gain_full"] = 1 - row["total_s"] / routes["full"][i]["total_s"]
    return {
        **verdict,
        "gnu": ("STOP" if issues else "VERIFIED" if system_valid else "INCONCLUSIVE"),
        "gnu_issues": issues,
        "pacing_valid": valid,
        "software_bytes": charges,
        "timed_cpu_s": cpu,
        "routes": routes,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("step", choices=("test", "run", "check"))
    p.add_argument("--cache", type=Path, default=ROOT / "cache/relay")
    args = p.parse_args()
    checks()
    os.environ["GOMAXPROCS"] = "1"
    if args.step == "test":
        require(
            sys.platform == "linux" and len(os.sched_getaffinity(0)) == 1,
            "Single Linux CPU",
        )
        demand_checks.run()
        controls(load(CHECKS))
    if args.step == "run":
        run(args.cache)
    if args.step == "check":
        result = analyze(OUT)
        require(result == load(OUT / "summary.json"), "Changed decision")
        print(result["decision"], result["checks"], "GNU", result["gnu"])
