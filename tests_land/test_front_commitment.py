"""FB. One artificial battalion with two possible fronts and a withheld balance."""
from copy import deepcopy
import unittest

from land import engine,front_commitment as m
from land.kernel import digest
from tests_land import test_front_approach as fa
from tests_land.test_strength import facts
from tests_land.test_characteristics import entry,read
from tests_land.test_weapon_profiles import weapon,item,effective


def board():
    d=fa.board()
    q=d["origin"]["source"]
    q["catalog"]["index"]["IT"]["a"]=read(entry("a",role="HQ",maximum="8",
                                            cpa="14",rating="- - - - - 0/(3)"))
    return d


def source(single=False,d=None):
    t=fa.source(d or board())
    trial=fa.reach(fa.game(t),"B1111" if single else "B1011")
    return dict(approach=t,contact=trial,systems={},reading=facts(),threshold=-3,fuel="ASSUMED")


def plan(v):
    return m.bind(v,expected=digest(v))


def start(p):
    return engine.Engine(m.name,m.opening(p,expected=p["seal"]),73)


def staged(p):
    h=start(p)
    for op in ("BACK","NO_FIRE","STAND"):
        fa.send(h,"AX",op)
    return h


def lock(h,parts,first="CW"):
    for side in (first,"AX" if first=="CW" else "CW"):
        if side=="AX":
            fa.send(h,side,"DEFEND")
        else:
            fa.send(h,side,"PARTS",*parts)
    return h.checkpoint()


def result(v,parts,first="CW"):
    cp=lock(staged(plan(v)),parts,first)
    return m.release(v,cp,expected=digest(cp))


class Shares(unittest.TestCase):
    def test_bind_rejects_uncoverable_front(self):
        b=board()
        q=b["origin"]["source"]
        q["army"]["units"]["c"].update(current=1,maximum=1)
        q["loads"]["units"]["c"]["toe"]=1
        q["catalog"]["index"]["CW"]["c"]=read(entry("c",cpa="14",maximum="1"),"CW")
        v=source(d=b)
        with self.assertRaisesRegex(ValueError,"FB_SHARES"):
            plan(v)

    def test_conflicting_entry_cannot_be_resealed(self):
        ref=plan(source())
        for key,value in (("supply","LOW"),("cohesion",-1),("support",{}),
                          ("activated",True),("strict","OPEN")):
            p=deepcopy(ref)
            r=p["entry"]
            r[key]=value
            del r["seal"]
            r["seal"]=p["prior"]=digest(r)
            del p["seal"]
            p["seal"]=digest(p)
            with self.assertRaises(ValueError):
                start(p)
        ref["support"]["B1012"][1]=False
        del ref["seal"]
        ref["seal"]=digest(ref)
        with self.assertRaises(ValueError):
            start(ref)

    def test_single_and_double(self):
        for single in (False,True):
            p=plan(source(single))
            mlist=staged(p).candidates("CW")
            expected=[[x] for x in range(1,9)] if single else [
                    [x,y] for x in range(1,8) for y in range(1,9-x)]
            self.assertEqual(mlist,[["PARTS",x] for x in expected])
            self.assertEqual(len(p["targets"]),2-int(single))
            self.assertTrue(all(x==1 for x in p["minimum"].values()))

    def test_aggregate_not_individual_half(self):
        v=source()
        r=result(v,[1,3])
        self.assertEqual(r["status"],"BASIC")
        self.assertEqual(r["report"]["kind"],"ASSAULT")
        self.assertEqual(r["report"]["held"],4)
        a,b=r["report"]["fronts"].values()
        self.assertEqual((a["raw"],a["points"],a["basic"]),([2,40],[0,5],-5))
        self.assertEqual((b["raw"],b["points"],b["basic"]),([6,40],[1,5],-4))
        self.assertEqual(r["report"]["failed"],[])
        self.assertFalse(r["activated"])

    def test_single_failed_probe_stops_group(self):
        v=source()
        v["threshold"]=-4
        r=result(v,[1,2],"AX")
        self.assertEqual(r["status"],"SHORTFALL")
        self.assertEqual(r["report"]["kind"],"PROBE")
        self.assertEqual(r["report"]["failed"],["B1012"])
        v["threshold"]=-5
        self.assertEqual(result(v,[1,2])["status"],"BASIC")

    def test_single_before_adjustment(self):
        v=source(True)
        x=result(v,[3])
        self.assertEqual(x["status"],"SHORTFALL")
        v["threshold"]=-4
        self.assertEqual(result(v,[3])["status"],"BASIC")
        self.assertEqual(result(v,[4])["report"]["kind"],"ASSAULT")

    def test_exhaustive_splits(self):
        p=plan(source())
        for a in range(1,8):
            for b in range(1,9-a):
                h=staged(p)
                cp=lock(h,[a,b])
                r=h.state["report"]
                self.assertEqual(a+b+r["held"],8)
                self.assertEqual(r["kind"]=="ASSAULT",a+b>=4)
                self.assertEqual(sum(x["raw"][0] for x in r["fronts"].values()),2*(a+b))
                self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)

    def test_reaction_decline_is_not_combat_pass(self):
        h=start(plan(source()))
        for op in ("BACK","NO_FIRE","STAND"):
            self.assertEqual(h.candidates("AX"),[[op,[]]])
            self.assertEqual(h.candidates("CW"),[])
            with self.assertRaises(ValueError):
                fa.send(h,"AX","DEFEND")
            fa.send(h,"AX",op)
        self.assertTrue(h.candidates("CW"))
        self.assertEqual(h.candidates("AX"),[["DEFEND",[]]])

    def test_secrecy_and_order(self):
        p=plan(source())
        outputs=[]
        for actor in ("AX","CW"):
            h=staged(p)
            cp=lock(h,[2,3],actor)
            outputs.append(h.state)
            self.assertEqual(cp["record"]["cursor"],0)
            self.assertFalse(h.disposition().strict)
            for side in ("AX","CW"):
                self.assertNotIn("report",h.observe(side))
                self.assertFalse(h.candidates(side))
        self.assertEqual(*outputs)
        a,b=staged(p),staged(p)
        fa.send(a,"CW","PARTS",1,1)
        fa.send(b,"CW","PARTS",4,4)
        self.assertEqual(a.observe("AX"),b.observe("AX"))
        self.assertEqual(a.candidates("AX"),b.candidates("AX"))
        self.assertFalse(a.candidates("CW"))
        self.assertNotIn("minimum",a.observe("CW"))

    def test_no_leak_through_attacker_menu(self):
        v=source()
        other=v|dict(threshold=-7)
        a,b=staged(plan(v)),staged(plan(other))
        self.assertEqual(a.observe("CW"),b.observe("CW"))
        self.assertEqual(a.candidates("CW"),b.candidates("CW"))

    def test_bad_values_and_duplicate_action(self):
        h=staged(plan(source()))
        base=h.checkpoint()
        for part in ([-1,3],[1,8],[0,3],[3,0],[8],[3,2,1],[True,2],["1",2]):
            with self.assertRaises(ValueError):
                fa.send(h,"CW","PARTS",*part)
            self.assertEqual(h.checkpoint(),base)
        fa.send(h,"AX","DEFEND")
        with self.assertRaises(ValueError):
            fa.send(h,"AX","DEFEND")

    def test_release_rebinds_and_replays(self):
        v=source()
        h=staged(plan(v))
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(v,cp,expected=digest(cp))
        cp=lock(h,[3,5])
        with self.assertRaises(ValueError):
            m.release(v|dict(threshold=-7),cp,expected=digest(cp))
        cp["record"]["events"][3]["args"]=[2,5]
        with self.assertRaises(ValueError):
            m.release(v,cp,expected=digest(cp))

    def test_no_incomplete_contract(self):
        v=source()
        for key,z in (("threshold",False),("threshold",0),("reading",{}),("fuel","FULL"),
                      ("fuel",None),("systems",[])):
            with self.assertRaises(ValueError):
                plan(v|{key:z})
        with self.assertRaises(ValueError):
            m.bind(v,expected=digest("other"))
        v["contact"]["record"]["events"][0]["actor"]="CW"
        with self.assertRaises(ValueError):
            plan(v)

    def test_no_replayed_state_as_start(self):
        p=plan(source())
        h=staged(p)
        lock(h,[1,7])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,19)
        x=h.state
        x["report"]["held"]=2
        with self.assertRaises(ValueError):
            m.validate(x)
        p["minimum"]["B1012"]=0
        with self.assertRaises(ValueError):
            m.opening(p,expected=p["seal"])

    def test_weapon_must_be_the_printed_lot(self):
        raw=weapon("T",nation="IT")
        t=item(raw)
        w=effective(raw)
        lot=dict(model="T",qty=2,fields=w,slot="TK",transport="ORGANIC",land=2,
                 sea=None,restriction=None,assault=True)
        char=read(entry("g",role="TKB",maximum="2",slots="TK2"))
        self.assertEqual(m._weapon(lot,char,{"IT":{"T":t}}),w)
        for key,value in (("slot","AR"),("land",1),("restriction",0),("transport","TRUCK")):
            with self.assertRaises(ValueError):
                m._weapon(lot|{key:value},char,{"IT":{"T":t}})
        w["ratings"]["defense"]+=1
        with self.assertRaises(ValueError):
            m._weapon(lot,char,{"IT":{"T":t}})

    def test_cannot_join_separate_fronts(self):
        with self.assertRaises(ValueError):
            m._fan(dict(sheets="ABC",rows=50,pitch=30),"B1011",["B0912","B1112"])

    def test_small_forces_and_nonzero_rounded_zero(self):
        self.assertEqual(m._powers(2,5,8),[2,5])
        self.assertEqual(m._powers(2,8,8),[0,1])
        self.assertEqual(m._powers(4,12,8),[1,2])

    def test_other_member_present(self):
        positions=dict(c=dict(side="CW",at="B1010"),x=dict(side="CW",at="B0912"))
        grid=dict(sheets="ABC",rows=50,pitch=30)
        with self.assertRaisesRegex(ValueError,"FB_SUPPORT"):
            m._isolated(grid,positions,"c",["B1012"])
