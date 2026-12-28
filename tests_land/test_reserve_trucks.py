"""EI. Reserve packets are positioned once and do not consume first-line stock."""
from copy import deepcopy
import unittest

from land import engine,opening_stacks,reserve_trucks as m
from land.kernel import digest
from tests_land.test_first_line import close,game,packet


def lot(k,side,role,scope,counts):
    return dict(side=side,role=role,scope=scope,counts=counts,ref=digest(k))


def place(side,region,name=None,kind="OTHER",air="NONE",depot=None):
    return dict(side=side,region=region,name=name,type=kind,facility=air,depot=depot)


def build(complete=True,edit=None):
    v=packet()
    if edit:
        edit(v["start"])
        v["stop"]=opening_stacks.review(v["start"],expected=digest(v["start"]))["seal"]
    prior=game(v)
    if complete:
        close(prior)
    cp=prior.checkpoint()
    sites={"BOX/START":place("AX",None,"store","BOX","AIRFIELD"),
           "A0101":place("AX","west",air="AIRFIELD"),
           "A0506":place("CW","east",air="BASIN"),
           "B1232":place("CW","east","port","CITY","STRIP"),
           "C2101":place("CW","isle")}
    work=[("line1","AX","BOX","store",[1,0,0]),("line2","AX","REGION","west",[0,3,0]),
          ("line3","AX","AIR",None,[2,1,0]),("line4","CW","CITY","port",[0,2,0]),
          ("line5","CW","MAP",None,[0,2,1]),("line6","CW","AIR",None,[1,3,1])]
    return dict(proof=digest("roster"),prior=cp,pin=digest(cp),sites=sites,
                rows={k:lot(k,*args) for k,*args in work})


def start(v):
    return m.opening(v,expected=digest(v))


def exercise(v=None):
    return engine.Engine(m.name,start(build() if v is None else v),18)


def complete(g,priority=("CW","AX"),split=False):
    for side in priority:
        while ops:=g.candidates(side):
            action,row=ops[0 if split else -1]
            g.submit("id"+str(g.version),g.version,side,action,row)
    cp=g.checkpoint()
    return m.release(cp,expected=digest(cp))


class Convoys(unittest.TestCase):
    def test_scopes(self):
        h=exercise()
        d=h.state["data"]["rows"]
        menus={k:r["targets"] for k,r in d.items()}
        self.assertEqual(menus,dict(line1=["BOX/START"],line2=["A0101"],line3=["A0101","BOX/START"],
                                   line4=["B1232"],line5=["A0506","B1232"],line6=["A0506","B1232"]))

    def test_conserve_and_exclude_attached(self):
        h=exercise()
        r=complete(h)
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertFalse(h.disposition().strict)
        ax,cw=r["by"]["AX"],r["by"]["CW"]
        self.assertEqual(ax["attached"],[2,3,0])
        self.assertEqual(ax["reserve"],[3,4,0])
        self.assertEqual(ax["combined"],[5,7,0])
        self.assertEqual(cw["attached"],[0,1,2])
        self.assertEqual(cw["reserve"],[1,7,2])
        self.assertEqual(cw["combined"],[1,8,4])
        merged=cw["positions"]["B1232"]
        self.assertEqual(merged["total"],cw["reserve"])
        self.assertEqual(merged["air"],[1,3,1])
        self.assertEqual(merged["general"],[0,4,1])
        self.assertEqual(merged["road_halves"],2)
        self.assertEqual(h.record()["cursor"],0)

    def test_order_by_side(self):
        self.assertEqual(complete(exercise()),complete(exercise(),priority=("AX","CW")))

    def test_split(self):
        h=exercise()
        r=complete(h,split=True)
        q=complete(exercise())
        self.assertNotEqual(r["by"]["AX"]["positions"],q["by"]["AX"]["positions"])
        for side in ("AX","CW"):
            self.assertEqual(r["by"][side]["combined"],q["by"][side]["combined"])

    def test_depot(self):
        v=build()
        v["sites"]["C2101"]["depot"]=digest("available")
        rows=start(v)["data"]["rows"]
        self.assertIn("C2101",rows["line5"]["targets"])
        self.assertNotIn("C2101",rows["line6"]["targets"])

    def test_town_and_oasis(self):
        for category in ("TOWN","OASIS"):
            v=build()
            v["sites"]["C2101"]["type"]=category
            self.assertIn("C2101",start(v)["data"]["rows"]["line5"]["targets"])

    def test_genuine_combat_required(self):
        def amend(w):
            for source in ("first","second"):
                w["ground"][source]["A0506"][2]="NONE"
        for held in (True,False):
            def patch(w):
                amend(w)
                if held:
                    w["army"]["units"]["2"]["holds"]=["unknown"]
            v=build(edit=patch)
            v["sites"]["A0506"]["facility"]="NONE"
            result=start(v)["data"]["rows"]
            self.assertEqual("A0506" in result["line5"]["targets"],not held)
            self.assertNotIn("A0506",result["line6"]["targets"])

    def test_built_in_city(self):
        def missing(w):
            for k in ("first","second"):
                w["ground"][k]["B1232"][2]="NONE"
        v=build(edit=missing)
        v["sites"]["B1232"]["facility"]="NONE"
        self.assertEqual(start(v)["data"]["rows"]["line6"]["targets"],["A0506"])
        v["inherent"]=dict(name="port",cells=["B1232"],proof=digest("permanent"))
        self.assertEqual(start(v)["data"]["rows"]["line6"]["targets"],["A0506","B1232"])
        for fields in (dict(cells=[]),dict(cells=["B1232","A0506"]),dict(name="elsewhere"),
                       dict(cells=["B1232","B1232"]),dict(proof=None)):
            with self.assertRaises(ValueError):
                start(v|dict(inherent=v["inherent"]|fields))
        with self.assertRaises(ValueError):
            start(build()|dict(inherent=v["inherent"]))

    def test_positive_interval_is_still_present(self):
        for count in (8,[8,8],[1,8],None):
            def patch(w):
                for reading in ("first","second"):
                    w["ground"][reading]["A0506"][2]="NONE"
                w["army"]["units"]["2"]["current"]=count
            v=build(edit=patch)
            v["sites"]["A0506"].update(facility="NONE",region="only")
            v["rows"]["line5"].update(role="REGION",scope="only")
            with self.subTest(count=count):
                s=start(v)
                self.assertEqual(s["status"],"HELD" if count is None else "OPEN")
                self.assertEqual(s["data"]["rows"]["line5"]["targets"],["A0506"] if count else [])

    def test_blocked_does_not_leak(self):
        v=build()
        v["rows"]["line2"]["scope"]="not-listed"
        h=exercise(v)
        self.assertEqual(h.state["status"],"HELD")
        self.assertEqual(h.candidates("AX"),[])
        self.assertTrue(h.candidates("CW"))
        self.assertNotIn("line2",h.observe("CW")["rows"])
        with self.assertRaises(ValueError):
            complete(h)

    def test_untrusted_site(self):
        for key,update in (("A0101",dict(side="CW")),("B1232",dict(facility="AIRFIELD")),
                           ("B1232",dict(type="TOWN",name=None)),("C2101",dict(type="CITY",name="z")),
                           ("A0101",dict(region=None)),("BOX/START",dict(side="CW")),
                           ("A0506",dict(depot=True)),("BOX/START",dict(facility="STRIP"))):
            v=build()
            v["sites"][key].update(update)
            with self.subTest(key=key),self.assertRaises(ValueError):
                start(v)

    def test_conflicting_index(self):
        def other(w):
            w["ground"]["first"]["A0101"][2]="NONE"
        with self.assertRaises(ValueError):
            start(build(edit=other))

    def test_forged_amounts(self):
        for counts in ([0,0,0],[0,2,-1],[0,True,2],[1],[0,2,1,1],None):
            v=build()
            v["rows"]["line1"]["counts"]=counts
            with self.assertRaises(ValueError):
                start(v)

    def test_repeated_origin(self):
        v=build()
        v["rows"]["other"]=deepcopy(v["rows"]["line2"])
        with self.assertRaises(ValueError):
            start(v)
        v=build()
        v["rows"]["line2"]["ref"]=v["rows"]["line1"]["ref"]
        with self.assertRaises(ValueError):
            start(v)

    def test_stale_or_incomplete_prior(self):
        with self.assertRaises(ValueError):
            start(build(False))
        v=build()
        v["prior"]["record"]["tip"]=digest("other")
        with self.assertRaises(ValueError):
            start(v)
        v["pin"]=digest(v["prior"])
        with self.assertRaises(ValueError):
            start(v)
        with self.assertRaises(ValueError):
            m.release(v["prior"],expected=v["pin"])

    def test_large_lot(self):
        v=build()
        v["rows"]["line1"]["counts"]=[135,0,0]
        h=exercise(v)
        self.assertEqual([args[-1] for _,args in h.candidates("AX")],[1,67,135])
        self.assertEqual(complete(h)["by"]["AX"]["reserve"][0],137)

    def test_unauthorized_move(self):
        g=exercise()
        before=g.checkpoint()
        for side,k,where,n in (("AX","line2","A0101",1),("AX","line1","BOX/START",0),
                                ("AX","line1","BOX/START",True),("CW","line1","BOX/START",1),
                                ("AX","line1","A0101",1),("AX","line1","BOX/START",2)):
            with self.assertRaises(ValueError):
                g.submit("who",0,side,"station",[k,"light",where,n])
        self.assertEqual(g.checkpoint(),before)

    def test_replayed_only(self):
        h=exercise()
        op,args=h.candidates("CW")[0]
        h.submit("one",0,"CW",op,args)
        cp=h.checkpoint()
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,18)
        game=engine.restore(cp,expected=digest(cp))
        self.assertEqual(complete(game),complete(h))

    def test_manifest_and_view(self):
        v=build()
        h=exercise(v)
        view=h.observe("CW")
        view["rows"].clear()
        view["attached"][1]+=99
        self.assertNotEqual(view,h.observe("CW"))
        pin=digest(v)
        v["rows"]["line1"]["counts"][0]+=1
        with self.assertRaises(ValueError):
            m.opening(v,expected=pin)
        s=h.state
        s["data"]["rows"]["line3"]["targets"].append("C2101")
        s["seal"]=digest([s["manifest"],s["data"]])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,s,18)

    def test_unexpected_schema(self):
        v=build()
        for f in (dict(sites=None),dict(prior=123),dict(pin=""),dict(rows={}),dict(extra=0)):
            with self.assertRaises(ValueError):
                start(v|f)
