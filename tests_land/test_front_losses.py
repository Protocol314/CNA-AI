"""FD. Artificial casualty and capture fixtures and exact mixed-rating choice sets."""
from copy import deepcopy
from itertools import product
import unittest

from land import engine,front_losses as m
from land.kernel import digest
from tests_land import test_front_commitment as fb,test_front_outcome as fc
from tests_land.test_characteristics import entry,read


def ticket(parts=(4,),*,capture=True,retreat=False,defender=False,attack="1"):
    b=fc.board()
    q=b["origin"]["source"]
    face=entry("c",cpa="14",maximum="8",rating="- - - - - "+attack+"/5")
    q["catalog"]["index"]["CW"]["c"]=read(face,"CW")
    v=fb.source(len(parts)==1,b)
    v["threshold"]=-5
    book=fc.book()
    t=book["close"]
    t.update(dp=2,dp_percent=40,prisoners=[20,20,30,60,60,90])
    t.update(loss=[50,25])
    t["correction"]["loss"]=25
    edit=book["certificate"]["edition"]
    for row in edit["rows"]["defend/1"]:
        row[2]=50 if row[2]==30 else 25
    for key in ("before","after"):
        edit["fix"][key][2]=25
    sums=list(range(2,13))
    for row in t["columns"]:
        row.update(capt_a=sums if capture else [],capt_d=sums if defender else [],
                   retreat=[sums if retreat else [],[],[]])
    book["certificate"]["table"]=digest(t)
    return dict(book=book,commitment=v),fb.lock(fb.staged(fb.plan(v)),list(parts))


def began(parts=(4,),seed=9,**kw):
    v,cp=ticket(parts,**kw)
    p=fc.plan(v,cp)
    first=fc.run(p,seed=seed).checkpoint()
    return v,cp,first


def game(cp):
    return engine.Engine(m.name,m.opening(cp,expected=digest(cp)),cp["seed"])


def choose(h,index=0):
    op,args=h.candidates("AX")[index]
    h.submit("loss",0,"AX",op,args)
    return h


def settle(*args,**kw):
    return choose(game(began(*args,**kw)[2])).state["settlement"]


class Casualties(unittest.TestCase):
    def test_assigned_portion_exhausted(self):
        s=settle((1,4))
        a=s["attack"]
        self.assertEqual((a["before"],a["assigned"],a["loss"],a["after"]),(8,1,1,7))
        self.assertEqual(a["held"],3)
        self.assertEqual(a["pending"],{"B1112":4})
        self.assertEqual((a["dp"],a["cohesion"]),(2,-4))
        self.assertFalse(a["shell"])

    def test_different_rounding_and_loss_before_capture(self):
        s=settle((3,),seed=1)
        a,d=s["attack"],s["defense"]
        self.assertEqual((a["loss"],a["captives"],a["other"]),(2,1,1))
        self.assertEqual((d["loss"],d["raw"],d["after"]),(2,10,6))
        self.assertEqual(d["units"]["d"]["after"],6)
        self.assertEqual(s["claim"],dict(owner="CW",captor="AX",at="B1111",target="B1112",
                                       unit="c",count=1,assigned=False))

    def test_transfer_starts_at_captured_units_last_hex(self):
        s=settle((2,3))
        q=s["claim"]
        self.assertEqual((q["at"],q["target"]),("B1011","B1012"))
        self.assertFalse(q["assigned"])
        self.assertEqual(q["target"],s["at"])

    def test_one_point_probe_and_full_assault(self):
        for n in range(1,9):
            s=settle((n,))
            a=s["attack"]
            self.assertEqual(a["loss"],(n+3)//4)
            self.assertEqual(a["captives"]+a["other"],a["loss"])
            self.assertEqual(a["dp"],2 if 5*a["loss"]>=2*n else 0)
            self.assertEqual(s["contact"],n>=4)
            self.assertFalse(s["engaged"])

    def test_only_event_consumes_extra_die(self):
        for trigger in (True,False):
            first=began(seed=5,capture=trigger)[2]
            h=game(first)
            cursor=first["record"]["cursor"]
            self.assertEqual(cursor,9)
            self.assertEqual(h.record()["cursor"],cursor)
            choose(h)
            s=h.state["settlement"]
            self.assertEqual(s["die"],2 if trigger else None)
            self.assertEqual(h.record()["cursor"],cursor+int(trigger))
            self.assertEqual(s["claim"] is not None,trigger)
            self.assertEqual(s["defense"]["dp"],2)
            if trigger:
                self.assertEqual(h.record()["events"][0]["draws"][0]["index"],cursor)

    def test_still_engaged_after_losses(self):
        a=settle(seed=5)
        self.assertTrue(a["engaged"])
        self.assertFalse(a["contact"])
        b=settle((1,),seed=5)
        self.assertFalse(b["contact"] or b["engaged"])

    def test_unsupported_branch_cannot_remove_anything(self):
        for kw in (dict(retreat=True),dict(defender=True),dict(attack="2")):
            first=began(**kw)[2]
            with self.assertRaisesRegex(ValueError,"FD_SCOPE"):
                game(first)

    def test_all_exact_allocations(self):
        pool=dict(x=dict(close=3,steps=3),y=dict(close=2,steps=4),z=dict(close=1,steps=3))
        for points in range(21):
            want=[]
            for x,y,z in product(range(4),range(5),range(4)):
                if 3*x+2*y+z==points:
                    want.append([[key,n] for key,n in zip("xyz",(x,y,z)) if n])
            self.assertEqual(m._menu(points,pool),sorted(want))
        for n in (1,4,9,12):
            with self.assertRaisesRegex(ValueError,"FD_ABSORPTION"):
                m._menu(n,{"y":pool["y"]} if n!=4 else {"x":pool["x"]})

    def test_grades_at_threshold(self):
        self.assertTrue(m._after(9,5)["shell"])
        self.assertFalse(m._after(8,4)["shell"])
        self.assertIsNone(m._after(1,1)["shell"])
        for n in (-1,True,10):
            with self.assertRaises(ValueError):
                m._after(9,n)

    def test_bad_parent(self):
        v,cp,first=began()
        with self.assertRaises(ValueError):
            game(cp)
        with self.assertRaises(ValueError):
            game(fc.start(fc.plan(v,cp)).checkpoint())
        with self.assertRaises(ValueError):
            m.opening(first,expected=digest(cp))
        first["record"]["cursor"]+=1
        with self.assertRaises(ValueError):
            game(first)

    def test_cursor_pinned_and_parent_rebuilt(self):
        _,_,first=began()
        s=game(first).state
        with self.assertRaises(ValueError):
            engine.Engine(m.name,s,first["seed"]+1)
        s["parent"]["record"]["cursor"]=0
        with self.assertRaises(ValueError):
            engine.Engine(m.name,s,first["seed"])

    def test_only_owner_can_assign(self):
        first=began()[2]
        h=game(first)
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.candidates("AX"),[["REMOVE",[["d",2]]]])
        baseline=h.checkpoint()
        for who,rows in (("CW",[["d",2]]),("AX",[["d",1]]),("AX",[["c",2]]),
                         ("AX",[["d",1],["d",1]]),("AX",[]),("AX",[["d",False]])):
            with self.assertRaises(ValueError):
                h.submit("bad",0,who,"REMOVE",rows)
            self.assertEqual(baseline,h.checkpoint())
        choose(h)
        with self.assertRaises(ValueError):
            h.submit("repeat",1,"AX","REMOVE",[["d",2]])

    def test_observe_and_copy(self):
        h=game(began()[2])
        for side in ("AX","CW"):
            self.assertEqual(set(h.observe(side)),{"phase","version","at"})
        offer=h.candidates("AX")
        offer[0][1][0][1]=0
        choose(h)
        for side,n in (("AX",2),("CW",1)):
            self.assertEqual(h.observe(side),dict(phase="SETTLED",version=1,at="B1112",loss=n))
            self.assertFalse(h.candidates(side))
        self.assertFalse(h.disposition().strict)

    def test_data_immutable(self):
        first=began()[2]
        g=choose(game(first))
        for field in ("rows","receipt","quote","phase","settlement"):
            s=g.state
            s[field]=None
            with self.assertRaises(ValueError):
                m.validate(s)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,g.state,first["seed"])
        altered=g.state
        altered["settlement"]["attack"]["captives"]=False
        with self.assertRaises(ValueError):
            m.validate(altered)

    def test_direct_validation_pins_capture_draw_and_outcome(self):
        s=choose(game(began()[2])).state
        s["settlement"]["die"]=1
        with self.assertRaises(ValueError):
            m.validate(s)
        s=game(began()[2]).state
        first=s["receipt"]
        first["report"]["result"]["loss_a"]=20
        del first["seal"]
        first["seal"]=digest(first)
        with self.assertRaises(ValueError):
            m.validate(s)

    def test_no_guard_or_transfer_on_mutual_destruction(self):
        v,orders=ticket((8,))
        book=v["book"]
        book["close"]["loss"][0]=100
        book["certificate"]["edition"]["rows"]["defend/1"][0][2]=100
        book["certificate"]["table"]=digest(book["close"])
        parent=fc.run(fc.plan(v,orders),seed=0).checkpoint()
        x=choose(game(parent)).state["settlement"]
        self.assertEqual([x[k]["after"] for k in ("attack","defense")],[0,0])
        self.assertFalse(x["contact"] or x["engaged"] or x["claim"]["assigned"])
        self.assertEqual(x["claim"]["count"],x["attack"]["captives"])

    def test_full_source_and_parent_replayed(self):
        v,orders,first=began()
        g=game(first)
        before=g.checkpoint()
        with self.assertRaises(ValueError):
            m.release(v,orders,first,before,expected=digest(before))
        cp=choose(g).checkpoint()
        final=m.release(v,orders,first,cp,expected=digest(cp))
        self.assertEqual(final["settlement"],g.state["settlement"])
        self.assertFalse(final["activated"])
        v2=deepcopy(v)
        v2["book"]["shifts"]["down"]+=1
        with self.assertRaises(ValueError):
            m.release(v2,orders,first,cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            m._inspect(began(seed=3)[2],cp,expected=digest(cp))
        cp["record"]["events"][0]["draws"][0]["index"]-=1
        with self.assertRaises(ValueError):
            m.release(v,orders,first,cp,expected=digest(cp))
