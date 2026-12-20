"""BF. Connect published references to executed development tests.

A source label on a grouped test is a lookup aid, not proof of every effect
in the referenced range. Calls are recorded on the test runner thread only.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
_PIN = "7227b6e892ba46957814ebfdfe6ff78ab7f40d39e4ae64086b1955885624115b"

# One line is a navigable source lead, never a certification of all its subcases.
# Columns are the stage, called module, test method suffix and source labels.
_BINDINGS = """
AD remount fuel_is_separate_and_not_a_player_parameter 21.45 22.5
AD remount both_sides_hand_off_to_breakdown 5.2 8.91-99
AE salvage success_survives_capture_and_recapture 21.51-67
AE salvage tow_same_os_and_repeated_partial_tows 22.11-14 22.5
AF wear mixed_types_and_independent_units 21.11-38
AF wear integer_distribution_matches_minimum_squared_error 21.36
AF workshop tank_field_prepay_and_no_retry 22.11-38
AG rail relay_reuses_capacity_not_riders 8.71-78
AG transit complete_chain 8.91-99 21.45
AH terrain track_road_and_crossings 8.31-49
AH terrain weather_does_not_turn_roads_into_physical_tracks 29.41-46 29.55-58
AI stacking companies_and_batteries 9.12-35
AI column directed_zone_stops_after_entry_and_excludes_noncrossable 10.11-29
AJ orders tie_then_same_winner_all_stages 5.2 7
AJ orders release_exception_lasts_one_window 18
AJ accounts nonparticipating_and_training_recovery 6
AK encounter mixed 11 12 13 14 15
AK gunnery dice_are_ordered_and_barrage_is_bounded 12
AL theater simultaneous_fronts 11 13 14 15
AL fronts exhaustive_split_budget 11
AM morale incapacity_needs_new_entry 6.26
AM morale certain_and_conditional_surrender 17
AM custody recapture_entry_before_second_convoy 28
AN scouting shared_source_limit_and_individual_steps 16.1 16.2
AN patrol sealed_report_and_price 16
AO organization co_located_assignment_cost_and_cohesion 19.22-23
AO organization ancestor_attachment_capacity 19.46
AP refit school_close_and_next_os 17.3
AP refit absorption_cost_and_inheritance 19.6 20.4
AQ calendar return_only_after_verified_departure 20
AR berths diversion_can_use_a_separate_handling_cost 20.15 55.3
AR convoys planning_once_covers_three_windows 5 48 55 56 57
AS engineers exact_fort_crew_and_repair_exception 23 24
AS works rain_pauses_departure_resets 24
AT defenses target_alone_requires_a_reading 8.37 26.26
AT defenses fort_engineer_and_armor 15.35 25
AT minefield first_entry_reveals_later_unit_still_pays 26
AU special escort_and_training 27.88
AU special turn_presence_and_separate_bonuses 17.28 31
AU raiders formation_and_cooldown 27
AV weather calendar_gap_disagreement_override 29
AV fleet sortie_barrage_and_replay 30
AV portage early_cp_and_bombardment 30.55
AW atlas two_readings_and_no_implicit_edges 4.1 8.19
AW borders two_labels_one_limit 4.1 9
AX eligibility morale_uses_the_current_force 17.1
AX muster return_is_not_a_fresh_start 20
AY rulings double_entry_and_previous_overlap_must_agree 15.79
AY rulings gap_stays_blocked_and_surrender_has_no_command_bonus 17.2 17.4 17.5
AZ roster attachment_does_not_reassign 59.2
AZ scenarios inclusive_partial_turns_and_initiative 60.22 60.23 61.2 62.2 63.91 63.92
BA initial choice_order_does_not_change_land_receipt 59 64.2 64.3
BA initial_roster opening_scope_and_source_holds 60.3-7 64.3-5
BB victory held_across_changes_requires_all_hexes_and_whole_turn 64.71
BB victory commonwealth_opens_on_first_stage_and_ignores_other_units 64.72
BB victory exact_score_tiers_high_precision_and_missing_ratio 64.73-76
BC operations reaction_has_a_distinct_owner_and_budget 8
BC battle_link rounding_and_dp_use_toe_not_weighted_strength 15
BC recommission no_repaired_vehicle_counted_twice 21 22
BD campaign one_close_per_os_one_roll_per_gt 5.2 6 7
BD campaign interruption_and_reoccupation_require_a_fresh_turn 64.71
BE short_game partial_campaign_ends_without_rolling_next_initiative 59
BE short_victory objective_uses_distinct_locations_and_certified_route 60.8
BE short_victory core_control_and_ambiguous_cases 61.8
BE short_victory both_cells_required_for_compound_location 62.8
BE short_victory brigade_exception_precedes_any_kind_of_strength 63.9
"""
INDEX = {}
for _line in _BINDINGS.strip().splitlines():
    _step,_module,_test,_refs = _line.split(maxsplit=3)
    INDEX.setdefault(_step,[]).append((_module,_test,_refs))


def _check(ok, why):
    if not ok:
        raise ValueError("BF_TRACE_"+why)


def match(label, names):
    m = re.fullmatch(r"([1-9][0-9]?)(?:\.([0-9]+)(?:-([0-9]+))?)?",label)
    _check(m is not None,"LABEL")
    group,start,end = m.groups()
    start = start or "0"
    end = end or start
    _check(len(start) == len(end) <= 3 and start <= end,"RANGE")
    return {key for key in names if key.startswith(group+".") and
            len(key) == len(group)+1+len(start) and start <= key.split(".")[1] <= end}


def reports():
    stages = {}
    last = None
    for key in sorted(INDEX):
        raw = (ROOT/"harness/land-results"/(key+".json")).read_bytes()
        row = json.loads(raw)
        _check(row["previous"] == last and row["stage"] == "P2-"+key and
               row["scope"] == "DEV-LAND" and row["strict"] == "BLOCKED","CHAIN")
        stages[key] = row
        last = sha256(raw).hexdigest()
    _check(last == _PIN,"EXTERNAL")
    return stages


def link(stage, module, method, refs, observed, subjects):
    ids = [uid for uid in observed if uid.endswith(".test_"+method)]
    _check(len(ids) == 1,"METHOD_"+stage+"_"+method)
    uid, = ids
    calls = [k for k in observed[uid] if k.startswith("land."+module+".")]
    _check(calls,"CALL_"+stage+"_"+module+"_"+method)
    mapped,absent,other = set(),[],[]
    for lbl in refs.split():
        if int(lbl.split(".")[0]) > 32:
            other.append(lbl)
            continue
        resolved = match(lbl,subjects)
        if not resolved:
            absent.append(lbl)
        mapped.update("LAND-"+key for key in resolved)
    return dict(stage=stage,source=refs,module=module,test=uid,calls=sorted(calls),
                ids=sorted(mapped),external=other,unmatched=absent,strict="UNRESOLVED")


class _Observed(unittest.TestResult):
    def __init__(self):
        super().__init__()
        self.passed = {}

    def startTest(self,test):
        super().startTest(test)
        self.calls = set()
        sys.setprofile(self._capture)

    def _capture(self, frame, event, arg):
        if event == "call":
            module = frame.f_globals.get("__name__","")
            name = frame.f_code.co_qualname
            if module.startswith("land.") and "<" not in name:
                self.calls.add(module+"."+name)

    def stopTest(self,test):
        sys.setprofile(None)
        super().stopTest(test)

    def addSuccess(self,test):
        self.passed[test.id()] = sorted(self.calls)
        super().addSuccess(test)


def measure(book):
    ids = [k for row in book.values() for k in row["added_tests"]]
    _check(len(ids) == len(set(ids)) and sys.getprofile() is None,"RUNNER")
    suite = unittest.defaultTestLoader.loadTestsFromNames(ids)
    result = _Observed()
    try:
        suite.run(result)
    finally:
        sys.setprofile(None)
    _check(result.wasSuccessful() and len(ids) == result.testsRun and
           result.passed.keys() == set(ids) and not result.skipped and not result.expectedFailures,
           "TEST_RESULT")
    return result.passed


def run(registry):
    subjects = {rec["id"].removeprefix("LAND-") for rec in registry}
    book = reports()
    observed = measure(book)
    out,links = [],set()
    for step,row in book.items():
        tests = {k:observed[k] for k in row["added_tests"]}
        specs = []
        for module,method,labels in INDEX[step]:
            _check("land/"+module+".py" in row["files"],"MANIFEST")
            item = link(step,module,method,labels,tests,subjects)
            links.update(item["ids"])
            specs.append(item)
        out.append(dict(step=step,source=row["refs"],anchor=row["local"]["anchor"],
                        holds=row["unresolved"],tests=tests,samples=specs))
    candidates = {x["id"] for x in registry if x["groups"]}
    return dict(stages=len(out),tests=len(observed),with_calls=sum(map(bool,observed.values())),
                samples=sum(len(x["samples"]) for x in out),locators=len(links),
                extended=len(links-candidates),union=len(links|candidates),
                unmatched=sum(len(z["unmatched"]) for x in out for z in x["samples"]),
                external=len({v for x in out for z in x["samples"] for v in z["external"]})),out
