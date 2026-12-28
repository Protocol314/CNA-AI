"""Rebuild sealed AD and later development checks. Private input directory required.

Run from the repository root with python -I -B -X utf8. No network calls,
extraction or re-saving of inputs. Only validated summary counts are printed.
"""
from importlib import import_module
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT), str(HERE)]
import land_check
from land.kernel import canonical, digest, require


_MODULES = (
    "return", "salvage", "workshop", "rail", "terrain", "capacity",
    "initiative", "mixed", "fronts", "morale", "patrol", "affiliation",
    "training", "calendar", "landings", "build", "fields", "raids",
    "weather", "borders", "muster", "rulings", "scenarios", "initial",
    "victory",
    "operations",
    "campaign",
    "short",
    "coverage",
    "gate",
    "siting",
    "junctions",
    "passages",
    "site_orders",
    "bindings",
    "service",
    "garrison",
    "grades",
    "editions",
    "season_clock",
    "absence",
    "relief",
    "fallback",
    "disengage",
    "rearguard",
    "exchange",
    "sortie",
    "transitions",
    "field_campaign",
    "patrol_posts",
    "short_dates",
    "strength",
    "vacancies",
    "assault_balance",
    "redirect",
    "corrected",
    "shoreline",
    "corridors",
    "ordinal",
    "availability",
    "realignment",
    "grade_bounds",
    "end_roster",
    "infrastructure",
    "breaching",
    "strongpoints",
    "secondary",
    "commando",
    "interception",
    "fire_lanes",
    "armor_loss",
    "wreckage",
    "sealift",
    "naval",
    "landing",
    "offmap",
    "decoys",
    "leadership",
    "academy",
    "detachments",
    "modernization",
    "axis_pool",
    "cw_pool",
    "settlement",
    "rail_service",
    "rolling_stock",
    "rail_operation",
    "arrival_strength",
    "characteristics",
    "weapon_profiles",
    "loadout",
    "counter_sizes",
    "opening_links",
    "formation_chart",
    "extra_attachments",
    "opening_grades",
    "site_limits",
    "opening_stacks",
    "deployment_search",
    "first_line",
    "entry_identity",
    "entry_dates",
    "group_arrivals",
    "subunit_arrivals",
    "counter_exchanges",
    "artillery_refit",
    "muster_calendar",
    "service_lifecycle",
    "special_post",
    "reserve_trucks",
    "opening_armor",
    "opening_repairs",
    "sheet_distance",
    "seam_options",
    "depot_ground",
    "opening_depots",
    "opening_manifest",
    "opening_ready",
    "opening_lift",
    "opening_roads",
    "opening_march",
    "short_entries",
    "short_placement",
    "short_column",
    "short_objectives",
    "short_training",
    "opening_contacts",
    "front_approach",
    "front_commitment",
    "front_outcome",
    "front_losses",
    "front_guards",
    "front_sequence",
    "front_operation",
)


def verify():
    local = ROOT / "reference_pack/.local"
    require(local.is_dir(), "PRIVATE_INPUT_REQUIRED")
    land_check.verify()
    total = 0
    for i, suffix in enumerate(_MODULES):
        stage = land_check.code(i)
        report = json.loads((land_check.EVIDENCE / (stage+".json")).read_bytes())
        name = "land_"+suffix
        require("harness/"+name+".py" in report["files"], "LOCAL_RUNNER_"+stage)
        frozen = report["local"]
        run = "run-001" if stage == "AD" else "run-"+frozen["anchor"][:16]
        path = local / ("p2-"+stage.lower()) / run / "replay.jsonl"
        archived = list(map(json.loads, path.read_bytes().splitlines()))
        require(digest(archived) == frozen["anchor"], "LOCAL_ARCHIVE_"+stage)
        current, rows = import_module(name).run()
        require(canonical(current) == canonical(frozen) and canonical(rows) == canonical(archived),
                "LOCAL_REBUILD_"+stage)
        total += len(archived)
        print(f"PASS P2-{stage} | {len(archived)} records")
    print(f"PASS | {len(_MODULES)} stages | {total} records")


if __name__ == "__main__":
    verify()
