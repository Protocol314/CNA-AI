"""DY. Original source-independent checks for first-line setup."""
from copy import deepcopy
import unittest

from land import engine,first_line as m,opening_stacks
from land.kernel import digest
from tests_land.test_opening_stacks import example,independent


def packet():
    w=example()
    w["ground"]["scale"]["common"]=10
    w["ground"]["scale"]["city"]=12
    who=w["army"]["units"]
    other=independent(3)
    for k in "012":
        u=other["army"]["units"][k]
        u.update(side="CW",at="A0506" if k=="2" else "B1232")
        who[k]=u
        w["services"][k]=other["services"][k]
        w["ground"]["menus"][k]=other["ground"]["menus"][k]
    owners={k:("north" if k=="0" else "other" if k in "12" else "south") for k in who}
    lines=dict(north=dict(side="CW",counts=[0,1,2]),other=dict(side="CW",counts=None),
               south=dict(side="AX",counts=[2,3,0]))
    return dict(start=w,stop=opening_stacks.review(w,expected=digest(w))["seal"],lines=lines,
                by=owners,historical={k:u["physical"] for k,u in who.items()},proof=digest("source"))


def start(v):
    return m.opening(v,expected=digest(v))


def game(v=None):
    return engine.Engine(m.name,start(packet() if v is None else v),14)


def submit(h,side,args):
    h.submit("d"+str(h.version),h.version,side,"attach",args)


def summary(h):
    cp=h.checkpoint()
    return m.summary(cp,expected=digest(cp))


def close(h):
    for side in ("CW","AX"):
        while options:=h.candidates(side):
            submit(h,side,options[-1][1])


class FirstLine(unittest.TestCase):
    def test_ordered_by_side_and_class(self):
        h=game()
        self.assertEqual(len(h.candidates("AX")),20)
        self.assertEqual(h.candidates("CW"),[["attach",["north","medium",k,1]] for k in "01"])
        submit(h,"AX",["south","light","b1",1])
        self.assertEqual(len(h.candidates("AX")),10)
        submit(h,"AX",["south","light","c",1])
        self.assertEqual(len(h.candidates("AX")),30)

    def test_recipient_and_controller(self):
        h=game()
        submit(h,"AX",["south","light","b1",1])
        submit(h,"AX",["south","light","b0",1])
        close(h)
        x=summary(h)
        self.assertEqual(x["controllers"]["a"],[2,3,0])
        self.assertEqual(x["recipients"]["b0"],[1,0,0])
        self.assertEqual(x["recipients"]["b1"],[1,0,0])
        self.assertEqual(x["unmarked"],["other"])
        self.assertFalse(x["activated"])
        self.assertEqual(x["strict"],"UNRESOLVED")
        self.assertFalse(h.disposition().strict or h.disposition().ranked)

    def test_nominal_parent_cannot_take_trucks(self):
        v=packet()
        w=v["start"]
        w["army"]["units"]["b1"]["attached"]=None
        w["ground"]["scale"].update(common=12,city=14)
        v["stop"]=opening_stacks.review(w,expected=digest(w))["seal"]
        h=game(v)
        submit(h,"AX",["south","light","b1",2])
        close(h)
        self.assertEqual(summary(h)["controllers"]["b1"],[2,0,0])

    def test_actual_multiple_sites_share_one_pool(self):
        v=packet()
        v["by"]["2"]="north"
        h=game(v)
        submit(h,"CW",["north","medium","2",1])
        self.assertEqual(len(h.candidates("CW")),6)
        submit(h,"CW",["north","heavy","2",1])
        submit(h,"CW",["north","heavy","1",1])
        self.assertEqual(h.candidates("CW"),[])

    def test_wrong_site_or_overspend_atomic(self):
        h=game()
        before=h.checkpoint()
        for args in (["north","medium","2",1],["north","medium","0",2],["other","medium","1",1],
                     ["north","medium","a",1],["north","light","0",1],["north","heavy","0",1],
                     ["north","medium","0",True],["north","medium","0",0],["south","light","b",2]):
            with self.assertRaises(ValueError):
                submit(h,"CW",args)
            self.assertEqual(h.checkpoint(),before)

    def test_nonhistorical(self):
        v=packet()
        v["historical"]["0"]=None
        h=game(v)
        self.assertEqual(h.candidates("CW"),[["attach",["north","medium","1",1]]])

    def test_missing_eligible_recipient(self):
        v=packet()
        for k in "01":
            v["historical"][k]=None
        h=game(v)
        self.assertEqual(h.state["status"],"HELD")
        self.assertEqual(h.candidates("CW"),[])
        with self.assertRaises(ValueError):
            summary(h)

    def test_unlisted_is_not_a_grant(self):
        v=packet()
        for line in v["lines"].values():
            line["counts"]=None
        h=game(v)
        self.assertEqual(h.candidates("AX"),[])
        self.assertEqual(h.candidates("CW"),[])
        r=summary(h)
        self.assertEqual(r["unmarked"],["north","other","south"])
        self.assertEqual(r["controllers"],{})

    def test_explicit_empty_has_no_amount(self):
        v=packet()
        v["lines"]["north"]["counts"]=[0,0,0]
        h=game(v)
        self.assertEqual(h.candidates("CW"),[])
        close(h)
        self.assertEqual(summary(h)["unmarked"],["other"])

    def test_only_private_side(self):
        h=game()
        a=h.observe("AX")
        self.assertNotIn("north",str(a))
        a.pop("version")
        submit(h,"CW",["north","medium","0",1])
        b=h.observe("AX")
        b.pop("version")
        self.assertEqual(a,b)
        self.assertNotIn("south",str(h.observe("CW")))

    def test_cross_side_submission_commutes(self):
        h=game()
        close(h)
        t=game()
        for side in ("AX","CW"):
            while ops:=t.candidates(side):
                submit(t,side,ops[-1][1])
        self.assertEqual(h.state,t.state)
        self.assertEqual(summary(t),summary(h))

    def test_initial_or_forged_continuation(self):
        h=game()
        submit(h,"AX",["south","light","d",1])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,14)
        with self.assertRaises(ValueError):
            summary(h)

    def test_invalid_history_or_seal(self):
        h=game()
        close(h)
        for field,value in (("status","OPEN"),("seal","x"),("source","{}")):
            with self.assertRaises(ValueError):
                m.validate(h.state|{field:value})
        d=h.state
        d["orders"]["AX"][0][-1]+=1
        with self.assertRaises(ValueError):
            m.validate(d)

    def test_forged_record_and_replay(self):
        h=game()
        close(h)
        j=h.checkpoint()
        self.assertEqual(h.state,engine.restore(j,expected=digest(j)).state)
        self.assertEqual(j["record"]["cursor"],0)
        j["record"]["events"][0]["args"][-1]=0
        with self.assertRaises(ValueError):
            engine.restore(j,expected=digest(j))

    def test_bounds_and_pin(self):
        v=packet()
        snap=deepcopy(v)
        with self.assertRaises(ValueError):
            m.opening(v,expected=digest("other"))
        start(v)
        self.assertEqual(v,snap)
        for counts in ([1,0],[-1,0,0],[False,0,1],[None]*3,["0",1,0]):
            v=packet()
            v["lines"]["south"]["counts"]=counts
            with self.assertRaises(ValueError):
                start(v)

    def test_physical_or_row_mismatch(self):
        for field,value in (("by","unknown"),("by","south"),("historical","f1"),
                            ("historical",True)):
            v=packet()
            v[field]["0"]=value
            with self.assertRaises(ValueError):
                start(v)
        for field in ("by","historical","lines"):
            v=packet()
            del v[field][next(iter(v[field]))]
            with self.assertRaises(ValueError):
                start(v)

    def test_held_before_overflow_or_forged_review(self):
        v=packet()
        v["stop"]=digest("wrong")
        with self.assertRaises(ValueError):
            start(v)
        w=v["start"]
        w["ground"]["scale"]["common"]=5
        v["stop"]=opening_stacks.review(w,expected=digest(w))["seal"]
        with self.assertRaises(ValueError):
            start(v)

    def test_large_unusual_totals_keep_a_finite_menu(self):
        v=packet()
        v["lines"]["north"]["counts"]=[0,2048,0]
        h=game(v)
        choices=h.candidates("CW")
        self.assertLessEqual(len(choices),140)
        for k in "01":
            allowed={args[-1] for _,args in choices if args[2]==k}
            self.assertTrue({1,1024,2048}<=allowed)
        submit(h,"CW",["north","medium","0",1024])
        submit(h,"CW",["north","medium","0",1])
        submit(h,"CW",["north","medium","1",1023])
        close(h)
        self.assertEqual(summary(h)["recipients"]["0"],[0,1025,0])

    def test_block_does_not_disable_opposite_side(self):
        v=packet()
        v["historical"].update({"0":None,"1":None})
        a,b=game(),game(v)
        self.assertEqual(a.observe("AX"),b.observe("AX"))
        self.assertEqual(a.candidates("AX"),b.candidates("AX"))
        close(b)
        self.assertTrue(b.state["orders"]["AX"])
        self.assertEqual(b.state["status"],"HELD")
        with self.assertRaises(ValueError):
            summary(b)

    def test_malformed_resealed_card(self):
        for attr in ("counts","targets","sites","side"):
            d=game().state
            del d["cards"]["north"][attr]
            d["seal"]=digest([d["manifest"],d["cards"]])
            with self.assertRaises(ValueError):
                m.validate(d)

    def test_handoff_requires_verified_checkpoint(self):
        h=game()
        close(h)
        cp=h.checkpoint()
        pin=digest(cp)
        cp["record"]["events"][0]["args"][2]="0"
        with self.assertRaises(ValueError):
            m.summary(cp,expected=pin)
        with self.assertRaises(ValueError):
            m.summary(cp,expected=digest(cp))
        d=h.state
        d["orders"]["CW"][0][2]="0"
        with self.assertRaises(ValueError):
            m.summary(d,expected=digest(d))

    def test_unknown_new_input(self):
        for extra in [dict(proof="other"),dict(fuel=8),dict(by=[])]:
            with self.assertRaises(ValueError):
                start(packet()|extra)
