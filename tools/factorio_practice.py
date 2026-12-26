"""Inspect an offline Factorio practice receipt against the draft SchoolOps catalog."""
import argparse
import json
from pathlib import Path

PILOT_ROOT = Path("curriculum/pilots/factorio")
REPO_ROOT = Path(__file__).resolve().parents[1]
MAX_RECEIPT_BYTES = 1024
MAX_CATALOG_BYTES = 4096


def _claim(activity_id, version):
    return {
        "schema": "schoolops.factorio.practice.v1",
        "activity_id": activity_id,
        "mod_version": version,
        "result": "completed",
    }


# Known, original draft catalog schemas only. Metadata never approves content,
# authorizes a provider export, or elevates an unsigned practice receipt.
KNOWN_CATALOGS = {
    PILOT_ROOT: {
        "status": "draft",
        "resource_id": "R-FACTORIO-001",
        "expected_receipt": _claim("L-FACTORIO-SMELTING-01", "0.2.0"),
        "additional_expected_receipts": [_claim("L-FACTORIO-SMELTING-01", "0.3.0")],
    },
    PILOT_ROOT / "ratio-loading-bay": {
        "status": "draft",
        "resource_id": "R-FACTORIO-002",
        "expected_receipt": _claim("L-FACTORIO-RATIO-01", "0.3.0"),
    },
    PILOT_ROOT / "factory-supply-order": {
        "status": "draft",
        "resource_id": "R-FACTORIO-003",
        "expected_receipt": _claim("L-FACTORIO-SUPPLY-01", "0.3.0"),
    },
}
REGISTERED_ACTIVITIES = tuple(KNOWN_CATALOGS)


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _load_known_catalog(directory):
    catalog = REPO_ROOT / directory / "activity.json"
    with catalog.open("rb") as source:
        data = source.read(MAX_CATALOG_BYTES + 1)
    if len(data) > MAX_CATALOG_BYTES:
        raise ValueError("activity catalog exceeds size limit")

    def reject_nonfinite(_):
        raise ValueError("non-finite activity catalog value")

    activity = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields,
                          parse_constant=reject_nonfinite)
    # Exact equality also rejects unknown fields, content-rights assertions,
    # version additions, activity swaps and non-draft teaching status.
    if type(activity) is not dict or activity != KNOWN_CATALOGS[directory]:
        raise ValueError("activity catalog differs from supported draft metadata")
    return activity


# Only this original, reviewed-for-software draft sequence is supported.
# The course contract cannot approve teaching or introduce new runtime handlers.
COURSE_PATH = PILOT_ROOT / "guided-course.json"
KNOWN_COURSE = {
    "schema": "schoolops.factorio.guided-course.v1",
    "status": "draft",
    "content_kind": "original_synthetic_fixture",
    "steps": [
        {"activity_id": "L-FACTORIO-SMELTING-01", "resource_id": "R-FACTORIO-001", "runtime_key": "smelting", "label": "Smelting", "evidence": "historical_production_and_reasoning", "requires": []},
        {"activity_id": "L-FACTORIO-RATIO-01", "resource_id": "R-FACTORIO-002", "runtime_key": "ratio", "label": "Ratio Loading", "evidence": "live_inventory_and_reasoning", "requires": ["L-FACTORIO-SMELTING-01"]},
        {"activity_id": "L-FACTORIO-SUPPLY-01", "resource_id": "R-FACTORIO-003", "runtime_key": "supply", "label": "Supply Order", "evidence": "live_inventory_and_reasoning", "requires": ["L-FACTORIO-RATIO-01"]},
    ],
}


def load_guided_course(root=None):
    root = REPO_ROOT if root is None else Path(root)
    with (root / COURSE_PATH).open("rb") as source:
        data = source.read(MAX_CATALOG_BYTES + 1)
    if len(data) > MAX_CATALOG_BYTES:
        raise ValueError("guided course exceeds size limit")
    course = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    if type(course) is not dict or course != KNOWN_COURSE:
        raise ValueError("guided course differs from supported draft sequence")
    return course


def guided_course_lua(root=None):
    """Deterministic runtime projection of validated metadata; no executable input."""
    steps = load_guided_course(root)["steps"]
    rows = []
    for step in steps:
        fields = ", ".join(f'{key} = {json.dumps(step[key])}'
                           for key in ("activity_id", "resource_id", "runtime_key", "label", "evidence"))
        prerequisites = ", ".join(json.dumps(item) for item in step["requires"])
        rows.append("  {" + fields + ", requires = {" + prerequisites + "}},")
    return "\n".join(("-- BEGIN SCHOOLOPS GUIDED COURSE", "local course_steps = {",
                       *rows, "}", "-- END SCHOOLOPS GUIDED COURSE"))



# Versioned extension of the existing guided-course projection. Keep v1 course
# bytes stable for the independently accepted, older producer lock.
RATIO_MATERIAL_PATH = PILOT_ROOT / "ratio-material.json"
KNOWN_RATIO_MATERIAL = {
    "schema": "schoolops.factorio.ratio-material.v1",
    "status": "draft",
    "content_kind": "original_synthetic_fixture",
    "activity_id": "L-FACTORIO-RATIO-01",
    "prerequisite_activity_id": "L-FACTORIO-SMELTING-01",
    "policy": "observed-two-furnace-output-v1",
    "evidence": "production_handoff_live_balanced_inventory_and_reasoning",
    "iron_batch": 15,
    "copper_batch": 15,
    "reference_iron": 2,
    "reference_copper": 3,
    "shipment_total": 15,
    "raw_iron_ore": 15,
    "raw_copper_ore": 15,
    "raw_coal": 6,
    "raw_furnaces": 1,
    "raw_burner_inserters": 1,
}


def load_ratio_material(root=None):
    root = REPO_ROOT if root is None else Path(root)
    course = load_guided_course(root)
    with (root / RATIO_MATERIAL_PATH).open("rb") as source:
        data = source.read(MAX_CATALOG_BYTES + 1)
    if len(data) > MAX_CATALOG_BYTES:
        raise ValueError("ratio material contract exceeds size limit")
    spec = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    if (type(spec) is not dict or spec != KNOWN_RATIO_MATERIAL
            or any(type(spec[k]) is not type(v) for k, v in KNOWN_RATIO_MATERIAL.items())):
        raise ValueError("ratio material contract differs from supported draft metadata")
    smelting, ratio, _ = course["steps"]
    if (ratio["activity_id"] != spec["activity_id"]
            or smelting["activity_id"] != spec["prerequisite_activity_id"]
            or ratio["requires"] != [spec["prerequisite_activity_id"]]):
        raise ValueError("ratio material prerequisites differ from the guided course")
    return spec


def ratio_material_lua(root=None):
    """Deterministic exact projection; all fields are data, never executable input."""
    spec = load_ratio_material(root)
    rows = [f"  {key} = {json.dumps(spec[key])}," for key in KNOWN_RATIO_MATERIAL]
    return "\n".join(("-- BEGIN SCHOOLOPS RATIO MATERIAL", "local material_spec = {",
                       *rows, "}", "-- END SCHOOLOPS RATIO MATERIAL"))


# This is another original practice path for an existing activity, not a new
# receipt, external provider export, canonical unit, or classroom authorization.
ORDINARY_SUPPLY_PATH = PILOT_ROOT / "ordinary-supply.json"
KNOWN_ORDINARY_SUPPLY = {
    "schema": "schoolops.factorio.ordinary-supply.v1",
    "status": "draft",
    "content_kind": "original_synthetic_fixture",
    "activity": "L-FACTORIO-SUPPLY-01",
    "resource_id": "R-FACTORIO-003",
    "revision": "ordinary-world-supply-v1",
    "policy": "observed-production-and-live-allocation",
    "count": 17,
    "per_crate": 4,
    "reserve": 5,
    "roles": ["furnace","crate1","crate2","crate3","reserve"],
    "item": "iron-plate",
    "furnace": "stone-furnace",
    "containers": ["wooden-chest","iron-chest","steel-chest"],
    "arithmetic": ["17 - 3 = 14","17 - 3 x 4 = 5","17 + 12 = 29"],
    "vocabulary": ["Stock kept for a later need","Stock already dispatched"],
    "correct_arithmetic": 2,
    "correct_vocabulary": 1,
}


def load_ordinary_supply(root=None):
    root = REPO_ROOT if root is None else Path(root)
    course = load_guided_course(root)
    with (root / ORDINARY_SUPPLY_PATH).open("rb") as source:
        data = source.read(MAX_CATALOG_BYTES + 1)
    if len(data) > MAX_CATALOG_BYTES:
        raise ValueError("ordinary supply exceeds size limit")
    spec = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    if (type(spec) is not dict or spec != KNOWN_ORDINARY_SUPPLY
            or any(type(spec[k]) is not type(v) for k, v in KNOWN_ORDINARY_SUPPLY.items())):
        raise ValueError("ordinary supply differs from supported original draft metadata")
    supply = course["steps"][2]
    if (supply["activity_id"] != spec["activity"] or supply["resource_id"] != spec["resource_id"]
            or spec["count"] != 3 * spec["per_crate"] + spec["reserve"]):
        raise ValueError("ordinary supply does not match the existing course activity")
    return spec


def ordinary_supply_lua(root=None):
    spec = load_ordinary_supply(root)
    def literal(value):
        if type(value) is list:
            return "{" + ", ".join(json.dumps(item) for item in value) + "}"
        return json.dumps(value)
    rows = [f"  {key} = {literal(spec[key])}," for key in KNOWN_ORDINARY_SUPPLY]
    return "\n".join(("-- BEGIN SCHOOLOPS ORDINARY SUPPLY", "local spec = {",
                       *rows, "}", "-- END SCHOOLOPS ORDINARY SUPPLY"))


# Optional extension of the existing supply practice, not a new receipt or unit.
THROUGHPUT_PATH = PILOT_ROOT / "factory-throughput.json"
KNOWN_THROUGHPUT = {
    "schema": "schoolops.factorio.factory-throughput.v1",
    "status": "draft",
    "content_kind": "original_synthetic_fixture",
    "prerequisite_activity": "L-FACTORIO-SUPPLY-01",
    "revision": "factory-throughput-v1",
    "policy": "two-observed-iron-output-windows",
    "min_ticks": 600,
    "max_ticks": 3600,
    "choices": [
        "More plates for the same amount of time",
        "More plates regardless of elapsed time"
    ],
    "correct": 1
}

def load_throughput(root=None):
    root = REPO_ROOT if root is None else Path(root)
    supply = load_ordinary_supply(root)
    with (root / THROUGHPUT_PATH).open("rb") as source:
        data = source.read(MAX_CATALOG_BYTES + 1)
    if len(data) > MAX_CATALOG_BYTES:
        raise ValueError("throughput metadata exceeds size limit")
    spec = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    if (type(spec) is not dict or spec != KNOWN_THROUGHPUT
            or any(type(spec[k]) is not type(v) for k, v in KNOWN_THROUGHPUT.items())
            or spec["prerequisite_activity"] != supply["activity"]):
        raise ValueError("throughput differs from supported original draft metadata")
    return spec


def throughput_lua(root=None):
    spec = load_throughput(root)
    def literal(value):
        if type(value) is list:
            return "{" + ", ".join(json.dumps(item) for item in value) + "}"
        return json.dumps(value)
    rows = [f"  {key} = {literal(spec[key])}," for key in KNOWN_THROUGHPUT]
    return "\n".join(("-- BEGIN SCHOOLOPS FACTORY THROUGHPUT", "local throughput_spec = {",
                       *rows, "}", "-- END SCHOOLOPS FACTORY THROUGHPUT"))


def inspect_receipt(path):
    with path.open("rb") as source:
        data = source.read(MAX_RECEIPT_BYTES + 1)
    if len(data) > MAX_RECEIPT_BYTES:
        raise ValueError("receipt is too large")
    receipt = json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
    # Validate all known catalog entries before classifying any receipt; an
    # unrelated malformed or promoted manifest must not pass unnoticed.
    catalogs = {directory: _load_known_catalog(directory) for directory in REGISTERED_ACTIVITIES}
    for directory, activity in catalogs.items():
        supported = [activity["expected_receipt"], *activity.get("additional_expected_receipts", [])]
        if any(receipt == expected for expected in supported):
            return {
                "schoolops_record": (directory / "README.md").as_posix(),
                "resource_id": activity["resource_id"],
                "activity_id": receipt["activity_id"],
                "material_status": activity["status"],
                "evidence": "unverified_practice_completion_claim"
            }
    raise ValueError("receipt does not match the supported activity, schema, version and completion claim")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path, nargs="?")
    projection = parser.add_mutually_exclusive_group()
    projection.add_argument("--guided-course-lua", action="store_true")
    projection.add_argument("--ratio-material-lua", action="store_true")
    projection.add_argument("--ordinary-supply-lua", action="store_true")
    projection.add_argument("--throughput-lua", action="store_true")
    args = parser.parse_args()
    if args.guided_course_lua or args.ratio_material_lua or args.ordinary_supply_lua or args.throughput_lua:
        if args.receipt is not None:
            parser.error("choose receipt inspection or course projection")
        try:
            print(throughput_lua() if args.throughput_lua else
                  ordinary_supply_lua() if args.ordinary_supply_lua else
                  guided_course_lua() if args.guided_course_lua else ratio_material_lua())
        except (ValueError, OSError, RecursionError) as error:
            parser.exit(2, f"Invalid draft Factorio contract ({type(error).__name__}).\n")
        return
    if args.receipt is None:
        parser.error("receipt is required")
    try:
        result = inspect_receipt(args.receipt)
    except (ValueError, OSError, RecursionError) as error:
        parser.exit(2, f"Invalid or unreadable practice receipt ({type(error).__name__}).\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
