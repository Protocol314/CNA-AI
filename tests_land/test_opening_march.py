"""ET. An artificial detachment, with no real geography or rates."""
import unittest

from land import engine,opening_march as m,opening_stacks
from tests_land.test_site_limits import sample
from tests_land.test_characteristics import entry,read
from land.kernel import digest
from tests_land.test_opening_lift import data,finish,game as assign
from tests_land.test_opening_ready import seal,refresh
from tests_land.test_opening_roads import agreement,build


def draft():
    road=agreement()
    road["rules"].update(nonmotor_max=14,voluntary_factor="5/4",repeat_radius=2,
            bonus_limit=7,collapse=-6,idle_gain=3,vacate_gain=2,static_cpa=4,company_max=3)
    v=data()
    for k in ("c","d"):
        v["source"]["army"]["units"][k]["at"]="B1010"
    return dict(origin=v,ground=road,unit="c")


def prepare(d):
    v=d["origin"]
    q=v["source"]
    q["base"].pop("trucks",None)
    b=refresh(q)["base"]
    a=build(d["ground"])
    cells=a["board"]["cells"]
    ground=sample()
    locs={u["at"] for u in q["army"]["units"].values()}
    ground["sites"]={k:"LAND" for k in locs}
    ground["menus"]={k:list(sorted(locs)) for k in b["units"]}
    scale=a["rules"]["terrain"]
    ground["scale"].update(common=scale["clear"][3],city=12,
                            mountain=min(scale["rough"][3],scale["clear"][3]-1))
    for key in ("first","second"):
        ground[key]={at:["CITY" if at not in cells else
                         "MOUNTAIN" if cells[at]["land"]=="rough" else "COMMON",False,"NONE"]
                     for at in sorted(locs)}
    stacks=dict(proof=digest("dw"),army=q["army"],services={
                k:r["service"] for k,r in b["units"].items()},company_max=3,
                ground=ground,omitted=[],nonland={},special={})
    stop=opening_stacks.review(stacks,expected=digest(stacks))
    b["stop"]=stop["seal"]
    h=assign(v)
    finish(h)
    return dict(source=v,stop=stop,stacks=stacks,area=a,member=d["unit"],lift=h.checkpoint(),
                grid=dict(sheets="ABCDE",rows=60,pitch=33))


def plan(v):
    return m.bind(v,expected=digest(v))


def make(v=None,sky="normal"):
    p=plan(prepare(v or draft()))
    return engine.Engine(m.name,m.opening(p,sky,expected=p["seal"]),7)


def step(h,*args):
    h.submit(f"s{h.version}",h.version,"CW","STEP",list(args))


def end(h):
    h.submit("stop",h.version,"CW","STOP",[])
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


class Independent(unittest.TestCase):
    def test_quiet_members(self):
        p=plan(prepare(draft()))
        self.assertEqual(p["member"],"c")
        self.assertEqual(p["origin"],"B1010")
        self.assertEqual(p["encumbered"],[])
        self.assertEqual(p["free"]["B1010"],5)
        self.assertEqual(p["cap"],"35/2")
        self.assertEqual(p.pop("seal"),digest(p))

    def test_follow_links(self):
        h=make()
        step(h,"B1011","track")
        step(h,"B1111","road")
        step(h,"B1010","track")
        r=end(h)
        self.assertEqual((r["at"],r["spent"],r["cohesion"]),("B1010","16/3",0))
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r.pop("seal"),digest(r))

    def test_limit_and_immediate_debit(self):
        h=make()
        for k in ("B1110","B1010","B1110","B1010"):
            step(h,k,"")
        self.assertEqual((h.state["spent"],h.state["cohesion"]),("16",-2))
        self.assertEqual(h.candidates("CW"),[["STOP",[]]])
        with self.assertRaisesRegex(ValueError,"ILLEGAL_ORDER"):
            step(h,"B1111","track")
        self.assertEqual(end(h)["spent"],"16")

    def test_fractional_before_overrun(self):
        h=make()
        step(h,"B1111","track")
        self.assertEqual(h.state["spent"],"4/3")
        self.assertEqual(h.state["cohesion"],0)

    def test_collapse(self):
        d=draft()
        d["ground"]["rules"]["collapse"]=-1
        d["ground"]["rules"]["voluntary_factor"]="2"
        d["origin"]["rates"]["limit"]="2"
        h=make(d)
        for k in ("B1110","B1010")*2:
            step(h,k,"")
        self.assertEqual(h.candidates("CW"),[["STOP",[]]])

    def test_stay(self):
        h=make()
        r=end(h)
        self.assertEqual(r["spent"],"0")
        self.assertEqual(r["steps"],[])
        self.assertFalse(h.integrated)
        self.assertEqual(h.disposition().scope,"OPENING_MARCH_REVIEW")
        self.assertEqual(h.candidates("CW"),[])

    def test_already_has_empty_trucks(self):
        d=draft()
        d["origin"]["source"]["base"]["units"]["c"]["received"]=[0,0,1]
        with self.assertRaises(ValueError):
            make(d)

    def test_friendly_stops(self):
        d=draft()
        d["origin"]["source"]["army"]["units"]["d"]["at"]="B1011"
        d["ground"]["rules"]["terrain"]["rough"][3]=3
        p=plan(prepare(d))
        self.assertEqual(p["encumbered"],["B1011"])
        h=make(d)
        self.assertNotIn(["STEP",["B1011","track"]],h.candidates("CW"))
        self.assertIn(["STEP",["B1111","track"]],h.candidates("CW"))

    def test_no_double_count_on_return(self):
        d=draft()
        d["ground"]["rules"]["terrain"]["clear"][3]=4
        h=make(d)
        step(h,"B1110","")
        step(h,"B1010","")
        self.assertEqual(end(h)["at"],"B1010")

    def test_enemy_nearby_outside_window(self):
        d=draft()
        v=d["origin"]["source"]
        v["army"]["units"]["d"].update(side="AX",at="B1013")
        v["arrival"]["units"]["d"]["source"]["side"]="AX"
        v["loads"]["units"]["d"]["nation"]="IT"
        v["catalog"]["index"]["IT"]={"d":read(entry("d",cpa="14",maximum="8"),"IT")}
        h=make(d)
        self.assertNotIn(["STEP",["B1011","track"]],h.candidates("CW"))
        self.assertIn(["STEP",["B1110",""]],h.candidates("CW"))
        v["army"]["units"]["d"]["at"]="B1012"
        with self.assertRaises(ValueError):
            make(d)

    def test_weather(self):
        h=make(sky="sand")
        step(h,"B1011","track")
        self.assertEqual(h.state["spent"],"6")
        h=make(sky="rain")
        step(h,"B1011","track")
        step(h,"B1111","road")
        self.assertEqual(h.state["spent"],"10/3")

    def test_no_information_for_opponent(self):
        h=make()
        self.assertEqual(h.observe("AX"),dict(version=0))
        self.assertEqual(h.candidates("AX"),[])
        self.assertFalse(set(h.observe("CW"))&{"proof","base","seeds","lift","positions"})
        with self.assertRaises(ValueError):
            h.submit("try",0,"AX","STOP",[])

    def test_no_tariff_injection(self):
        h=make()
        cp=h.checkpoint()
        for args in (["B1110","road"],["B1011","road"],["B1011","track",1],["B1414",""]):
            with self.assertRaises(ValueError):
                step(h,*args)
        self.assertEqual(cp,h.checkpoint())

    def test_unchanged_original(self):
        v=prepare(draft())
        before=digest(v)
        p=plan(v)
        h=engine.Engine(m.name,m.opening(p,"normal",expected=p["seal"]),4)
        step(h,"B1110","")
        end(h)
        self.assertEqual(digest(v),before)

    def test_replay_and_tamper(self):
        h=make()
        step(h,"B1011","track")
        cp=h.checkpoint()
        g=engine.restore(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,g.state,7)
        self.assertEqual(end(h),end(g))
        cp=h.checkpoint()
        cp["record"]["events"][0]["args"][1]=""
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))

    def test_enemy_on_same_distant_site(self):
        d=draft()
        v=d["origin"]["source"]
        v["army"]["units"]["d"].update(side="AX",at="A0101")
        v["arrival"]["units"]["d"]["source"]["side"]="AX"
        v["loads"]["units"]["d"]["nation"]="IT"
        v["catalog"]["index"]["IT"]={"d":read(entry("d",cpa="14",maximum="8"),"IT")}
        with self.assertRaises(ValueError):
            make(d)

    def test_rebound_bad_stop(self):
        for mode in ("OVER","DEPENDENT","MISSING","DISCOUNT"):
            v=prepare(draft())
            w=v["stop"]
            if mode=="DISCOUNT":
                w["sites"]["B1010"]["outcomes"]=[[3,0]]
            elif mode=="MISSING":
                del w["sites"]["A0101"]["status"]
            else:
                w["sites"]["A0101"]["status"]=mode
            v["source"]["source"]["base"]["stop"]=seal(w)["seal"]
            h=assign(v["source"])
            finish(h)
            v["lift"]=h.checkpoint()
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                plan(v)

    def test_evidence_mismatch(self):
        for field in ("site","cost","stop","name","limit","date"):
            v=prepare(draft())
            if field=="site":
                v["stop"]["sites"]["B1010"]["pieces"]=["c"]
            if field=="cost":
                v["lift"]["record"]["events"][0]["args"]=["c"]
            if field=="stop":
                v["stop"]["sites"]["B1010"]["status"]="OVER"
                seal(v["stop"])
            if field=="name":
                v["member"]="a"
            if field=="limit":
                v["area"]["rules"]["voluntary_factor"]="3"
            if field=="date":
                v["source"]["source"]["base"]["date"]=[2,1]
            with self.subTest(field=field),self.assertRaises(ValueError):
                plan(v)
