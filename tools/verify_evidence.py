"""Recompute the retained studies offline with the Python standard library."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "studies"
CORE = ("transfer", "replication", "west", "history")
REQUIRED = {
    "quarter",
    "stamps",
    "rivals",
    "orders",
    "guard",
    "australia",
    "paired",
    "visibility",
    "flow",
    "dispatch",
    "early",
    "cadence",
    "gzip128",
    "demand",
    "native-link",
    "relay",
    "receiver",
    "window",
    "tracks",
    "classic",
    "development",
    "edges",
    "history",
    "packet",
    "link",
    "replication",
    "space-ids",
    "sparse-zero",
    "transfer",
    "west",
    "writers",
}


def require(condition, where):
    if not condition:
        raise ValueError(where)


def check_package():
    manifest = ROOT / "MANIFEST.sha256"
    if not manifest.exists():
        return
    seen = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        file = (ROOT / name).resolve()
        require(
            file.is_relative_to(ROOT) and name not in seen, "Unexpected manifest path"
        )
        require(
            hashlib.sha256(file.read_bytes()).hexdigest() == digest,
            f"Changed file {name}",
        )
        seen.add(name)
    require(
        {"RinexPress.html", "History.bundle", "REVISION", "tools/verify_evidence.py"}
        <= seen,
        "Incomplete package contents",
    )
    print(f"PASS  All {len(seen)} listed package files", flush=True)


def check_plans():
    locks = sorted(STUDIES.glob("*/plan.lock.json"))
    require(REQUIRED <= {p.parent.name for p in locks}, "Missing locked plan")
    for p in locks:
        raw = p.with_name("plan.json").read_bytes()
        lock = json.loads(p.read_bytes())
        require(
            lock["snapshot"] == json.loads(raw)
            and lock["sha256"] == hashlib.sha256(raw).hexdigest(),
            f"Plan mismatch for {p.parent.name}",
        )
    print(f"PASS  {len(locks)} plan digests and snapshots", flush=True)


def run(*args):
    command = list(map(str, args))
    result = subprocess.run(command, cwd=ROOT, capture_output=True, check=False)
    label = " ".join(
        (Path(x).name if Path(x).is_absolute() or i == 0 else x)
        for i, x in enumerate(command)
        if x not in ("-E", "-B", "-S", "-X", "utf8")
    )
    if result.returncode:
        for output in (result.stdout, result.stderr):
            print(output.decode("utf8", "replace")[-2000:], file=sys.stderr)
        raise RuntimeError(f"Check failed ({result.returncode}): {label}")
    print(f"PASS  {label}", flush=True)


def py(script, *args):
    # No site-packages, bytecode, PYTHONPATH, optimization or environment hooks.
    run(
        sys.executable, "-B", "-E", "-S", "-X", "utf8", "tools/" + script + ".py", *args
    )


def demo_data(path):
    html = path.read_text(encoding="utf-8")
    marker = '<script id="studyData"'
    require(html.count(marker) == 1, "Missing or duplicate demo records")
    text = html.split(marker, 1)[1].split(">", 1)[1].split("</script>", 1)[0]
    return json.loads(text)


def run_checks(directory, node, demo):
    check_package()
    check_plans()
    trials = list(CORE)
    py("analyze", "--source", "studies/transfer", "--check")
    py("compatibility")
    py("repeat_check")
    py("edge_analysis", "--check")
    py("edge_analysis", "--check", "--secondary")
    for trial in trials[1:]:
        py(trial + "_analysis", "--check")
        py("cross_audit", trial)
    py("west_influence", "--check")
    py("history_sensitivity", "--check")
    py("copy_study", "check")
    py("link", "check")
    py("preflate_verify")
    for step in (
        "relay_select",
        "relay_inventory_check",
        "relay_analysis",
        "relay_pipeline",
        "window_analysis",
        "receiver_sensitivity",
        "track_analysis",
    ):
        py(step, "--check")
    py("native_link", "check")
    py("receiver_trial", "check")
    py("gzip128_probe", "check")
    py("quarter_select", "--check")
    py("quarter_refetch")
    py("quarter_analysis", "--check")
    py("demand_trial", "check")
    for step in [
        "paired_select",
        "paired_analysis",
        "profile_sources",
        "australia_select",
        "australia_analysis",
        "cadence_inventory",
        "cadence_analysis",
        "visibility_select",
        "visibility_analysis",
        "visibility_history",
        "visibility_budget",
        "rival_select",
        "rival_analysis",
        "guard_analysis",
        "stamp_analysis",
        "stamp_context",
        "flow_report",
        "flow_sensitivity",
    ]:
        settings = ["--check"]
        if step == "cadence_analysis":
            settings.extend(["--australia", "studies/australia"])
        if step == "stamp_analysis":
            settings.append("--combined")
        py(step, *settings)
    py("flow_chart", "--check")
    py("dispatch_report", "--check", "--check-source")
    py("dispatch_switch", "--check")
    run(
        sys.executable, "-B", "-I", "-S", "examples/checked-batch/check.py",
        "--check-source",
    )
    py("paired_refetch")
    py("australia_refetch")
    run(
        sys.executable,
        "-B",
        "-I",
        "-S",
        "studies/receiver6/replay.py",
        "--check-source",
    )
    path = directory / "study.json"
    py("web_dataset", "--trials", *trials, "--out", path)
    data = json.loads(path.read_bytes())
    rows = data["rows"]
    matched = sum(r["paired"] for r in rows)
    require(len({r["sourceHash"] for r in rows}) == len(rows), "Duplicate downloads")
    if demo:
        require(
            demo_data(demo) == data, "Demo evidence differs from the current tables"
        )
        print("PASS  All embedded demo records agree with the regenerated tables")
    if node:
        for trial in trials:
            run(node, "tools/audit.cjs", trial)
        run(node, "tools/web_dataset_test.cjs", path)
        run(node, "tools/relay_audit.cjs")
        run(node, "tools/quarter_audit.cjs")
        run(node, "tools/dispatch_audit.cjs", "--switches")
        for stem in [
            "paired_audit",
            "australia_selection",
            "australia_audit",
            "cadence_audit",
            "visibility_audit",
            "visibility_history_check",
            "visibility_budget_check",
            "rival_audit",
            "guard_audit",
            "stamp_audit",
            "stamp_context_check",
            "early_audit",
            "early_finish_check",
            "flow_audit",
            "flow_sensitivity_check",
        ]:
            run(node, "tools/" + stem + ".cjs")
        run(node, "tools/web_relay_test.cjs", path)
        run(
            node,
            "--single-threaded",
            "--max-old-space-size=144",
            "studies/review/audit.cjs",
        )
        if demo:
            run(node, "--max-old-space-size=150", "tools/bundle_test.cjs", demo)
            run(node, "--max-old-space-size=150", "tools/copy_test.cjs")
    print(
        f"OK    {len(rows)} downloads in {len(trials)} trials, "
        f"{matched} paired, {len(rows) - matched} without a verified specialist pair."
    )
    print("Recomputed from stored measurements. No station downloads or timing reruns.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", type=Path, help="Compare records in the local HTML")
    parser.add_argument(
        "--node",
        action="store_true",
        help=(
            "Run independent JS checks and, if --demo is given, exercise its bundled "
            "WebAssembly worker. Use trusted demo files only."
        ),
    )
    args = parser.parse_args()
    node = shutil.which("node") if args.node else None
    if args.node and not node:
        parser.error("--node requires an installed Node.js")
    if not args.demo and (ROOT / "RinexPress.html").is_file():
        args.demo = ROOT / "RinexPress.html"
    with tempfile.TemporaryDirectory(prefix="rinexpress-check-") as out:
        run_checks(Path(out), node, args.demo.resolve() if args.demo else None)


if __name__ == "__main__":
    main()
