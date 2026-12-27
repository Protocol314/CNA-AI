"""DL. A fictitious closed roster and line on the two-sided OS clock."""
import unittest

from land import atlas,campaign,engine,initial,operations,rail_operation as m
from land.kernel import SIDES,Session,digest
from tests_land.test_axis_pool import dates
from tests_land.test_campaign import setup
from tests_land.test_operations import close,lead,send,walk


def outages(rows):
    # Reserve the trailing OS of the last campaign week in each month.
    return [[i,3] for i,d in enumerate(rows,1) if i==len(rows) or d[:2]!=rows[i][:2]]


def conf(*,other="",links=True,extra=1,west="",**kwargs):
    d = setup(**kwargs)
    c = d["setup"]["config"]
    line = list("abcdefgh")
    if links:
        reading = dict(cells=c["board"]["cells"],edges=[[a,b,o,"rail"]
                       for a,b,o,_ in c["board"]["edges"]])
        if west:
            reading["cells"][west]["west"] = True
        c["board"] = atlas.build(reading,reading)
    if other:
        c["catalog"]["u"] = dict(c["catalog"]["r"])
        c["pieces"]["u"] = dict(c["pieces"]["r"],physical="u",stack=extra)
        c["entries"].append(dict(id="u",sites=[other]))
        c["plans"]["CW"]["start"]["at"]["u"] = other
        d["spec"]["counters"]["u"] = dict(d["spec"]["counters"]["r"])
    w = c.pop("window")
    start = initial.opening(**c,provenance=w["provenance"],initiative=w["initiative"])
    h = Session(initial,start,d["seed"])
    for k in SIDES:
        send(h,k,"PLACE","start")
    d["spec"]["idle"] = sorted(operations.EMPTY-{"RAIL"})
    v = dict(proof=digest("sample"),dates=dates(),water=outages(dates()),line=line,
             track=dict.fromkeys(line,"intact"),cap=3,capacity="COMMON",recovery="SEP",
             offers={"east":{"r":"h"},"west":{"r":"d"}})
    return d | dict(setup=start,receipt=h.record(),service=v)


def start(d=None,**kwargs):
    d = d if d is not None else conf(**kwargs)
    return engine.Engine(m.name,m.opening(**d,expected=digest(d["service"])),d["seed"])


def enter(h,first="CW"):
    lead(h,first)
    if first=="AX":
        close(h,"AX")
        send(h,"CW","START")
    send(h,"CW","FINISH_MOVES")
    send(h,"CW","END")


def finish(h,label="east"):
    send(h,"CW","LOAD",label) if label else send(h,"CW","PASS_RAIL")
    send(h,"CW","HANDOFF")
    if h.state["node"]=="III.F":
        send(h,"AX","START")
        close(h,"AX")


class Window(unittest.TestCase):
    def test_separate_origin_and_profile(self):
        d = conf()
        h = start(d)
        self.assertEqual(h.disposition().scope,"RAIL_OPERATION_REVIEW")
        self.assertFalse(h.integrated)
        with self.assertRaises(ValueError):
            engine.Engine(campaign.name,h.state,1)
        with self.assertRaises(ValueError):
            campaign.opening(**{k:v for k,v in d.items() if k!="service"})

    def test_no_host_edits(self):
        d = conf()
        pin = digest(d["service"])
        d["service"]["cap"]+=1
        with self.assertRaises(ValueError):
            m.opening(**d,expected=pin)

    def test_physical_track(self):
        with self.assertRaises(ValueError):
            start(links=False)
        for row in ("abd","abcba","hz","abcdefg"):
            d = conf()
            d["service"]["line"] = list(row)
            d["service"]["track"] = dict.fromkeys(row,"intact")
            d["service"]["offers"] = {"x":{"r":row[-1]}}
            with self.assertRaises(ValueError):
                start(d)

    def test_month_required_once(self):
        for patch in (lambda a:a.pop(),lambda a:a.reverse(),lambda a:a.append([1,1]),
                      lambda a:a.__setitem__(0,[1,True])):
            d = conf()
            patch(d["service"]["water"])
            with self.assertRaises(ValueError):
                start(d)

    def test_order_scope(self):
        for riders in ({"l":"f"},{"z":"h"},{"r":"z"},{}):
            d = conf()
            d["service"]["offers"]["x"]=riders
            with self.assertRaises(ValueError):
                start(d)

    def test_cannot_flip_enemy_cut(self):
        d = conf(ax="h",cw="e")
        d["service"]["line"].reverse()
        with self.assertRaisesRegex(ValueError,"DL_DIRECTION"):
            start(d)

    def test_forbidden_intermediate_station(self):
        h = start(west="g")
        enter(h)
        self.assertEqual(h.observe("CW")["trains"],{"west":{"r":"d"}})

    def test_through_train_cannot_cross_west_between_passengers(self):
        d = conf(cw="g",other="c",west="e")
        d["service"]["offers"] = {"both":{"u":"d","r":"h"},"one":{"r":"h"}}
        h = start(d)
        enter(h)
        self.assertEqual(h.observe("CW")["trains"],{"one":{"r":"h"}})

    def test_clock_alignment(self):
        d = conf()
        log = d["spec"]["outcome"]["ledger"]
        log["calendar"] = [[12*y+m,w] for y,m,w in dates()]
        start(d)
        log["calendar"] = [[12*(y+1)+m,w] for y,m,w in dates()]
        with self.assertRaisesRegex(ValueError,"DL_DATES"):
            start(d)

    def test_actor_and_window(self):
        h = start()
        self.assertNotIn("trains",h.observe("CW"))
        enter(h)
        self.assertEqual(h.state["node"],"III.J")
        self.assertEqual(h.state["via"],["END","ACK"])
        self.assertEqual(h.candidates("AX"),[])
        self.assertEqual(h.observe("CW")["trains"],{"east":{"r":"h"},"west":{"r":"d"}})
        self.assertNotIn("trains",h.observe("AX"))
        self.assertNotIn("water",h.observe("CW"))
        h.observe("CW")["trains"].clear()
        self.assertEqual(len(h.candidates("CW")),3)
        old = h.record()
        for actor,op,args in (("AX","LOAD",["east"]),("CW","HANDOFF",[]),
                              ("CW","LOAD",["east","west"]),("CW","LOAD",[{"r":"e"}])):
            with self.assertRaises(ValueError):
                send(h,actor,op,*args)
            self.assertEqual(old,h.record())

    def test_water(self):
        d = conf()
        d["service"]["water"][0]=[1,1]
        h = start(d)
        enter(h)
        self.assertEqual(h.candidates("CW"),[["PASS_RAIL",[]]])
        finish(h,None)
        enter(h)
        self.assertIn(["LOAD",["east"]],h.candidates("CW"))

    def test_broken_rail_or_enemy_control(self):
        for k in ("gap","damaged"):
            d = conf()
            d["service"]["track"]["g"]=k
            h = start(d)
            enter(h)
            self.assertEqual(h.observe("CW")["trains"],{"west":{"r":"d"}})
        h = start(ax="c")
        enter(h)
        self.assertEqual(h.observe("CW")["trains"],{"east":{"r":"h"}})
        h = start(ax="h",cw="e")
        enter(h)
        self.assertEqual(h.observe("CW")["trains"],{})

    def test_live_enemy_movement_not_initial_snapshot(self):
        h = start()
        lead(h)
        send(h,"AX","MARCH","l",walk("b","c"))
        close(h,"AX")
        send(h,"CW","START")
        send(h,"CW","FINISH_MOVES")
        send(h,"CW","END")
        self.assertEqual(h.observe("CW")["trains"],{"east":{"r":"h"}})

    def test_no_motorized_rider(self):
        h = start(motor="r")
        enter(h)
        self.assertEqual(h.observe("CW")["trains"],{})

    def test_no_previous_spending(self):
        h = start()
        lead(h,"CW")
        send(h,"CW","MARCH","r",walk("e"))
        send(h,"CW","FINISH_MOVES")
        send(h,"CW","END")
        self.assertEqual(h.observe("CW")["trains"],{})

    def test_reserve_may_not_ride(self):
        h = start()
        send(h,"AX","FIRST","CW")
        send(h,"AX","DETERMINE")
        send(h,"CW","HOLD","r")
        send(h,"CW","START")
        send(h,"CW","FINISH_MOVES")
        send(h,"CW","END")
        self.assertEqual(h.observe("CW")["trains"],{})

    def test_uncertain_control_blocks_affected_train_without_losing_pass(self):
        from unittest.mock import patch
        h = start()
        enter(h)
        original = m.column.zones
        def uncertain(grid,side,at,**kwargs):
            if at=="g":
                raise ValueError("UNRESOLVED_MIXED_ZOC")
            return original(grid,side,at,**kwargs)
        with patch.object(m.column,"zones",uncertain):
            self.assertIn(["PASS_RAIL",[]],h.candidates("CW"))
            send(h,"CW","LOAD","east")
        self.assertEqual(h.state["reason"],"UNRESOLVED_MIXED_ZOC")
        self.assertEqual(h.state["positions"]["r"]["at"],"f")

    def test_nonrider_counts_toward_stop_limit(self):
        h = start(other="h",extra=11)
        enter(h)
        self.assertEqual(h.observe("CW")["trains"],{"west":{"r":"d"}})

    def test_shared_load(self):
        d = conf(other="d")
        d["service"].update(cap=1,offers={"x":{"r":"h","u":"g"},"y":{"r":"d","u":"f"}})
        h = start(d)
        enter(h)
        self.assertEqual(h.observe("CW")["trains"],{"y":{"r":"d","u":"f"}})
        finish(h,"y")
        self.assertEqual(h.state["positions"]["u"]["at"],"f")
        self.assertEqual(h.state["positions"]["r"]["at"],"d")

    def test_segment_conflict_before_movement(self):
        d = conf(other="c")
        d["service"].update(cap=1,offers={"x":{"u":"d","r":"h"}})
        h = start(d)
        enter(h)
        send(h,"CW","LOAD","x")
        self.assertEqual(h.state["reason"],"UNRESOLVED_DJ_THROUGH")
        self.assertEqual(h.state["positions"]["r"]["at"],"f")
        self.assertFalse(h.candidates("CW"))

    def test_dismount_before_other_portion(self):
        h = start()
        enter(h)
        send(h,"CW","LOAD","west")
        self.assertEqual(h.state["positions"]["r"]["at"],"d")
        self.assertEqual(h.state["turn"]["units"]["r"]["spent"],"0")
        self.assertEqual(h.candidates("CW"),[["HANDOFF",[]]])
        send(h,"CW","HANDOFF")
        send(h,"AX","START")
        # A friendly march must stop when it reaches the newly projected zone.
        paths = [a[1] for op,a in h.candidates("AX") if op=="MARCH"]
        self.assertIn(walk("b","c"),paths)
        self.assertFalse(any(len(p)>2 and p[:2]==walk("b","c") for p in paths))

    def test_two_sided_close(self):
        for first in SIDES:
            for recovery,want in (("BODY",0),("SEP",-2)):
                d = conf()
                d["service"]["recovery"] = recovery
                h = start(d)
                enter(h,first)
                finish(h)
                s = h.state
                self.assertEqual([s["completed"],s["portions"],s["date"]],[1,2,[1,2]])
                self.assertEqual(s["turn"]["units"]["r"]["cohesion"],want)
                self.assertEqual(s["turn"]["units"]["l"]["cohesion"],0)
                self.assertEqual(s["last"]["carry"],campaign._carry(s))
                self.assertEqual(s["rail_last"]["trips"],{"r":"h"})
                self.assertEqual(s["rail_last"]["cohesion"],{"r":want})
                self.assertEqual(s["origins"]["r"],"h")

    def test_ambiguous_recovery_stops_before_close(self):
        d = conf()
        d["service"]["recovery"]="COMMON"
        h = start(d)
        enter(h,"AX")
        finish(h)
        s=h.state
        self.assertEqual(s["status"],"BLOCKED")
        self.assertEqual(s["reason"],"UNRESOLVED_DJ_RECOVERY")
        self.assertEqual([s["completed"],s["portions"]],[0,1])
        self.assertIsNone(s["last"])
        self.assertEqual(s["turn"]["units"]["l"]["cohesion"],-2)
        for k in SIDES:
            self.assertFalse(h.candidates(k))

    def test_no_train_no_conflict(self):
        d = conf()
        d["service"]["recovery"]="COMMON"
        h = start(d)
        enter(h)
        finish(h,None)
        self.assertEqual(h.state["rail_last"]["trips"],{})
        self.assertEqual(h.state["turn"]["units"]["r"]["cohesion"],0)

    def test_later_cost_not_an_idle_unit(self):
        h = start()
        enter(h)
        send(h,"CW","LOAD","west")
        send(h,"CW","HANDOFF")
        send(h,"AX","START")
        send(h,"AX","MARCH","l",walk("b","c"))
        self.assertEqual(h.candidates("CW"),[["PASS",[]]])
        send(h,"CW","PASS")
        send(h,"AX","FINISH_MOVES")
        send(h,"AX","ASSAULT","l","r")
        self.assertNotEqual(h.state["turn"]["units"]["r"]["spent"],"0")
        send(h,"AX","LOCK")
        send(h,"AX","END")
        send(h,"AX","HANDOFF")
        self.assertEqual(h.state["reason"],"UNRESOLVED_DJ_LATER")
        self.assertEqual(h.state["completed"],0)

    def test_advance_across_turn(self):
        h = start()
        for k in ("east","west","east"):
            enter(h)
            finish(h,k)
        self.assertEqual(h.state["date"],[2,1])
        self.assertEqual(h.state["rail_last"]["at"],[1,3])
        self.assertEqual(h.state["origins"]["r"],"h")
        cp = h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,1)
        next(r for r in cp["record"]["events"] if r["action"]=="LOAD")["args"]=["west"]
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))

    def test_receipt_mutations(self):
        h = start()
        enter(h)
        finish(h)
        for change in (lambda s:s["rail_last"]["trips"].clear(),
                       lambda s:s["origins"].update(r="d"),
                       lambda s:s["service"]["water"].pop()):
            bad = h.state
            change(bad)
            with self.assertRaises(ValueError):
                m.validate(bad)
