"""DK. Synthetic rolling stock and control changes in the convoy window."""
from copy import deepcopy
import unittest

from land import engine,rolling_stock as m
from land.kernel import digest
from tests_land.test_axis_pool import dates


def batch(n=2,at="b",date=None,key="receipt",**kw):
    return dict(proof=digest(key),at=at,date=date or [3,1],stores=7*n,fuel=5*n,
                origin="EUROPE",side="AX")|kw


def window(os=1,events=None,items=None,**kw):
    return dict(date=[3,os],water=[4,1],events=events or [],hostile=[],zones=[],combat=[],
                offers={"x":items or [["a","d",1]]})|kw


def case(**kw):
    return dict(proof=digest("DK"),dates=dates(),line=list("abcdef"),
                track=dict.fromkeys("abcdef","intact"),control=dict.fromkeys("abcdef","AX"),
                limits=dict(minimum=4,stores=7,fuel=5,rate=6,unit=12,sp=3,cargo=21),
                deliveries={"q":batch()},windows=[window(events=[["ACTIVATE","q"]])],
                edition="SEP",ceiling="FREIGHT",direction="SHARED",west="CW_ONLY",
                route="ACTIVE")|kw


def start(v):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),41)


def send(h,op,*args):
    h.submit("m"+str(h.version),h.version,"AX",op,list(args))


def advance(v):
    h=start(v)
    send(h,"NEXT")
    return h


def run(v):
    h=start(v)
    while h.candidates("AX"):
        if h.state["phase"]=="ADVANCE":
            send(h,"NEXT")
        elif ["RESERVE",["x"]] in h.candidates("AX"):
            send(h,"RESERVE","x")
        else:
            send(h,"PASS")
    return h


def release(h):
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


def quote(v):
    return ["RESERVE",["x"]] in advance(v).candidates("AX")


def profile(rows,n=2,**patch):
    return case(deliveries={"q":batch(n)},windows=[window(events=[["ACTIVATE","q"]],items=rows)])|patch


def cross(h,side="CW",role="COMBAT"):
    return ["CROSS",h,side,role]


def series(*later,**kw):
    return case(windows=[window(events=[["ACTIVATE","q"]]),*later])|kw


class Life(unittest.TestCase):
    def test_three_stages_and_a_permanent_debit(self):
        v=series(window(2),window(3))
        h=run(v)
        report=release(h)
        self.assertEqual(len(report["permits"]),3)
        self.assertEqual([a["date"] for a in report["permits"]],[[3,1],[3,2],[3,3]])
        self.assertEqual(report["permits"][0]["demand"],{"E":12,"W":0})
        self.assertEqual(report["permits"][0]["lots"],["q"])
        self.assertEqual(report["active"],{"q":2})
        self.assertFalse(report["lost"])
        self.assertEqual(report["debits"],{"q":[14,10]})
        self.assertFalse(report["strict"] or report["ranked"])
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.version,6)

    def test_one_cut_destroys_before_recapture(self):
        h=run(series(window(2,[cross("c"),cross("c","AX")]),window(3)))
        r=release(h)
        self.assertEqual(r["lost"],{"q":[[3,2],0,2]})
        self.assertFalse(r["active"])
        self.assertEqual(len(r["permits"]),1)
        self.assertEqual(r["debits"],{"q":[14,10]})

    def test_renewal_requires_new_arrival(self):
        v=series(window(2,[cross("c"),cross("c","AX"),["ACTIVATE","r"]]),
                 deliveries={"q":batch(),"r":batch(date=[3,2],key="r")})
        r=release(run(v))
        self.assertEqual(r["active"],{"r":2})
        self.assertEqual(set(r["debits"]),{"q","r"})
        self.assertEqual(r["permits"][-1]["lots"],["r"])
        self.assertIn("q",r["lost"])

    def test_support_passage_does_not_control_rail(self):
        v=series(window(2,[cross("c","CW","SUPPORT")]),window(3,[cross("f")]))
        r=release(run(v))
        self.assertEqual(len(r["permits"]),3)
        self.assertFalse(r["lost"])

    def test_damage_breaks_operation_but_not_control(self):
        v=series(window(2,[["BREAK","c"]]),window(3,[["REPAIR","c"]]))
        r=release(run(v))
        self.assertEqual([a["date"] for a in r["permits"]],[[3,1],[3,3]])
        self.assertFalse(r["lost"])
        for event in (["BUILD","c"],["REPAIR","c"],["BREAK","c"]):
            x=series(window(2,[event]))
            if event[0]=="BREAK":
                x["windows"][1]["events"].append(event)
            with self.assertRaises(ValueError):
                run(x)

    def test_repair_requires_control_and_never_builds(self):
        for condition in ("enemy","gap"):
            v=series(window(2,[["REPAIR","f"]]))
            v["track"]["f"]="damaged" if condition=="enemy" else "gap"
            v["control"]["f"]="CW" if condition=="enemy" else None
            with self.assertRaises(ValueError):
                run(v)

    def test_split_is_not_an_invented_transfer(self):
        h=run(series(window(2,[cross("b")])))
        self.assertEqual(h.state["reasons"],["UNRESOLVED_DK_ISOLATION"])
        self.assertFalse(h.state["lost"])
        with self.assertRaises(ValueError):
            release(h)

    def test_import_on_broken_or_uncontrolled_site(self):
        for change in ("broken","enemy","short"):
            v=case()
            if change=="broken":
                v["track"]["b"]="damaged"
            elif change=="enemy":
                v["control"]["b"]="CW"
            else:
                v["control"]["c"]="CW"
            self.assertEqual(run(v).state["reasons"],["UNRESOLVED_DK_DEPOT"])

    def test_nonoperating_line_and_wrong_edition(self):
        self.assertFalse(quote(case(edition="TEXT")))
        self.assertEqual(run(case(edition="COMMON")).state["reasons"],["UNRESOLVED_DK_EDITION"])
        with self.assertRaises(ValueError):
            start(case(route="HISTORICAL"))


class Capacity(unittest.TestCase):
    def test_convert_before_including_any_personnel(self):
        for n,expect in ((1,False),(2,True),(3,True)):
            self.assertEqual(quote(profile([["a","d",1]],n)),expect)
        self.assertFalse(quote(profile([["a","d",4]],20)))
        self.assertFalse(quote(profile([["a","c",2],["c","e",2]],20)))
        self.assertTrue(quote(profile([["a","d",2]],4)))
        self.assertFalse(quote(profile([["a","d",2]],4,ceiling="ALL")))
        h=run(profile([["a","d",2]],4,ceiling="COMMON"))
        self.assertEqual(h.state["reasons"],["UNRESOLVED_DK_TONS"])
        self.assertFalse(h.state["permits"])

    def test_one_or_both_directions(self):
        arms=[["a","d",1],["e","a",1]]
        self.assertTrue(quote(profile(arms,direction="EACH")))
        self.assertFalse(quote(profile(arms,direction="SHARED")))
        self.assertFalse(quote(profile(arms,6,direction="ONE")))
        self.assertTrue(quote(profile(arms,4,direction="SHARED")))
        self.assertEqual(run(profile(arms,direction="COMMON")).state["reasons"],
                         ["UNRESOLVED_DK_DIRECTION"])

    def test_count_only_connected_capacity(self):
        v=case()
        v["track"]["c"]="damaged"
        v["windows"][0]["offers"]={"x":[["d","e",1]]}
        self.assertFalse(quote(v))
        v["deliveries"]["r"]=batch(at="d",key="r")
        v["windows"][0]["events"].append(["ACTIVATE","r"])
        r=release(run(v))
        self.assertEqual(r["permits"][0]["lots"],["r"])
        self.assertEqual(r["active"],{"q":2,"r":2})

    def test_enemy_cut_variants_never_leak_units(self):
        v=profile([["b","e",1]])
        v["windows"][0].update(hostile=["a"],combat=["a"])
        v["control"]["a"]="CW"
        self.assertTrue(quote(v))
        self.assertFalse(quote(v|dict(west="MIRROR")))
        self.assertEqual(run(v|dict(west="COMMON")).state["reasons"],["UNRESOLVED_DK_CUT"])
        v["windows"][0]["zones"]=["c"]
        self.assertFalse(quote(v))

    def test_monthly_closure_and_date_rollover(self):
        a,b=window(2,water=[3,2]),window(3,water=[3,2])
        v=series(a,b)
        v["windows"][0]["water"]=[3,2]
        self.assertEqual(len(release(run(v))["permits"]),2)
        a["water"]=[3,3]
        with self.assertRaises(ValueError):
            start(v)
        with self.assertRaises(ValueError):
            start(series(window(3)))

    def test_combat_occupant_and_last_passage_must_agree(self):
        v=case()
        v["windows"][0].update(hostile=["f"],combat=["f"])
        with self.assertRaises(ValueError):
            advance(v)

    def test_control_disruption_in_empty_span(self):
        v=profile([["a","b",1],["d","e",1]],5)
        self.assertTrue(quote(v))
        v["windows"][0]["zones"]=["c"]
        self.assertFalse(quote(v))


class Evidence(unittest.TestCase):
    def test_unexecutable_host_events_fail_before_commands(self):
        for changes in ([["REPAIR","f"]],[["BREAK","b"],["BREAK","b"]],
                        [cross("f"),["BREAK","f"],["REPAIR","f"]]):
            with self.assertRaises(ValueError):
                start(series(window(2,changes)))
        v=series(window(2,combat=["f"],hostile=["f"]))
        with self.assertRaises(ValueError):
            start(v)
        # A missing interpretation is still a recorded stop, not an input error.
        v=series(window(2,[cross("b")]))
        self.assertEqual(run(v).state["phase"],"UNRESOLVED")

    def test_ineligible_and_partial_batches(self):
        for patch in (dict(stores=6),dict(fuel=0),dict(origin="CAPTURED"),dict(side="CW"),
                      dict(proof="x"),dict(fuel=True),dict(date=[3,2]),dict(at="x")):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(case(deliveries={"q":batch(**patch)}))

    def test_no_double_spend_or_bypassed_authority(self):
        v=series(window(2,[["ACTIVATE","q"]]))
        with self.assertRaises(ValueError):
            start(v)
        v["deliveries"]["r"]=batch(date=[3,2])
        v["windows"][1]["events"]=[["ACTIVATE","r"]]
        with self.assertRaises(ValueError):
            start(v)
        v=case()
        v["windows"][0]["events"]=[]
        with self.assertRaises(ValueError):
            start(v)
        for bad in (dict(minimum=False),dict(rate=-1),dict(sp=0)):
            v=case()
            v["limits"].update(bad)
            with self.assertRaises(ValueError):
                start(v)

    def test_snapshot_and_future_receipts_are_private(self):
        h=start(series(window(2,[cross("c")])))
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.observe("CW"),{"version":0})
        self.assertNotIn("deliveries",h.observe("AX"))
        self.assertFalse(h.observe("AX").get("active"))
        before=h.record()
        for who,op,a in (("CW","NEXT",[]),("AX","ACTIVATE",["q"]),
                         ("AX","RESERVE",["x"]),("AX","NEXT",[1])):
            with self.assertRaises(ValueError):
                h.submit("try",0,who,op,a)
            self.assertEqual(before,h.record())
        send(h,"NEXT")
        self.assertEqual(h.observe("AX")["active"],{"q":2})
        self.assertNotIn("events",h.observe("AX"))
        self.assertEqual(h.observe("CW"),{"version":1})
        with self.assertRaises(ValueError):
            release(h)
        with self.assertRaises(ValueError):
            h.submit("r",0,"AX","RESERVE",["x"])

    def test_replay_and_ledger_substitution(self):
        h=run(series(window(2,[cross("c"),cross("c","AX")])))
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),h.record())
        for key in ("active","lost","debits","permits","control","track","ledger","index","phase"):
            with self.assertRaises(ValueError):
                m.validate(h.state|{key:None})
        for key in ("before","after","id","args"):
            other=deepcopy(cp)
            other["record"]["events"][0][key]=None
            with self.assertRaises(ValueError):
                m.release(other,expected=digest(other))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,41)
        self.assertFalse(h.disposition().ranked)
