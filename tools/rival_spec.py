"""Shared file-level comparison sets and complete-pair rules."""

import math

from rival_select import require

BASE = ("gzip9", "xz6", "zstd9", "zstd19", "brotli9")
STACKS = BASE[1:]
DIRECT = ("srnx", "scan", "all")
EXTRA = ("xz9e", "zstd22", "brotli11")
PPMD = "ppmd8"
CANDIDATES = ("rxp", "arc", "delivery", "arc_delivery")
LAYERS = ("prior", "orders", "ppmd", "deep")


def methods(layer):
    require(layer in LAYERS, "Invalid layer")
    extension = () if layer in ("prior", "orders") else (PPMD,)
    if layer == "deep":
        extension += EXTRA
    direct = DIRECT[:2] if layer == "prior" else DIRECT
    return (
        *BASE,
        *extension,
        *direct,
        *(tag + "_" + method for tag in direct for method in (*STACKS, *extension)),
    )


def valid(method, name):
    if not method.get("verified"):
        return False
    require(type(method["size"]) is int and method["size"] > 0, "Invalid size")
    for stage in ("encode", "decode"):
        for clock in ("cpu_s", "wall_s"):
            value = method[stage][clock]
            require(
                math.isfinite(value) and value >= 0 and (clock == "cpu_s" or value > 0),
                "Invalid timer",
            )
    if name in DIRECT:
        for stage in ("encoder", "decoder", "compare", "compare_restored"):
            require(method[stage]["status"] == 0, "Unverified observation comparison")
    return True


def complete(record, layer):
    return all(valid(record["methods"].get(k, {}), k) for k in methods(layer))


def best(record, layer):
    require(complete(record, layer), "Incomplete controls")
    sizes = {"published": record["published_bytes"]}
    sizes.update({key: record["methods"][key]["size"] for key in methods(layer)})
    winner = min(sizes, key=sizes.get)
    return winner, sizes[winner]


def stages(record, name, stage="decode", clock="cpu_s"):
    """Sequential measured cost, including conversion where required."""
    if name == "published":
        return 0
    key = name.split("_")[0]
    pipeline = [name]
    if key in DIRECT and key != name:
        pipeline.append(key)
    total = sum(record["methods"][k][stage][clock] for k in pipeline)
    if key in DIRECT and record["reference_input"] == "converted" and stage == "encode":
        total += record["conversion_time"][clock]
    return total
