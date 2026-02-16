"""Reference conversion of integrated, dimensional full-car loads at zero yaw.

No flow solver or validation of CFD accuracy. Only the reference system,
comparison prerequisites and arithmetic are checked here.
"""
import argparse
import json
from math import isfinite
from pathlib import Path

CONVENTION = {
    "axes": "x_downstream_z_up",
    "moment_origin": "mid_wheelbase_on_ground",
    "domain": "full_car",
    "yaw_deg": 0,
}
SCALES = ("speed_mps", "density_kg_m3", "area_m2", "wheelbase_m")


def finite_number(value, name):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("Expected finite number for " + name)
    return value


def validate(run):
    if not isinstance(run, dict) or not isinstance(run.get("id"), str) or not run["id"].strip():
        raise ValueError("Missing run id")
    ref = run.get("reference")
    if not isinstance(ref, dict) or set(ref) != set(CONVENTION).union(SCALES, {"setup_id"}):
        raise ValueError("Invalid reference fields")
    if not isinstance(ref["setup_id"], str) or not ref["setup_id"].strip():
        raise ValueError("Missing common setup_id")
    finite_number(ref["yaw_deg"], "yaw_deg")
    for name, value in CONVENTION.items():
        if ref[name] != value:
            raise ValueError("Unsupported convention: " + name)
    for name in SCALES:
        if finite_number(ref[name], name) <= 0:
            raise ValueError("Nonpositive reference: " + name)
    for name in ("fx_n", "fz_n", "my_nm"):
        finite_number(run.get(name), name)


def metrics(run):
    ref = run["reference"]
    speed = ref["speed_mps"]
    length = ref["wheelbase_m"]
    q_area = 0.5 * ref["density_kg_m3"] * speed ** 2 * ref["area_m2"]
    drag, lift, moment = (run[k] for k in ("fx_n", "fz_n", "my_nm"))
    if not isfinite(q_area * length) or q_area * length == 0:
        raise ValueError("Invalid dynamic pressure or length scale")
    return {
        "cd": drag / q_area,
        "cda_m2": drag / q_area * ref["area_m2"],
        "cl": lift / q_area,
        "cm_y": moment / (q_area * length),
        "drag_n": drag,
        "drag_power_w": drag * speed,
        "downforce_n": -lift,
        "front_load_n": -lift / 2 - moment / length,
        "rear_load_n": -lift / 2 + moment / length,
    }


def compare(data):
    if not isinstance(data, dict) or data.get("schema") != "axle-pair/1":
        raise ValueError("Expected schema axle-pair/1")
    if data.get("source") not in ("synthetic", "integrated"):
        raise ValueError("Expected source synthetic or integrated")
    a, b = data.get("a"), data.get("b")
    validate(a)
    validate(b)
    if a["id"] == b["id"]:
        raise ValueError("Run ids must be distinct")
    if a["reference"] != b["reference"]:
        raise ValueError("Incompatible A/B references or setup_id")
    first, second = metrics(a), metrics(b)
    delta = {k: second[k] - first[k] for k in first}
    for group in (first, second, delta):
        for k, v in group.items():
            finite_number(v, k)
    return {"source": data["source"], "status": "arithmetic_only",
            "a_id": a["id"], "b_id": b["id"],
            "a": first, "b": second, "delta_b_minus_a": delta}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.file.read_text(encoding="utf-8-sig"))
        result = compare(data)
        for group in ("a", "b", "delta_b_minus_a"):
            result[group] = {k: round(v, 9) for k, v in result[group].items()}
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, ArithmeticError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
