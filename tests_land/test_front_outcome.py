"""FC. Artificial close-assault chart, prices and independent hypothetical troops."""
from copy import deepcopy
import unittest

from land import engine,front_outcome as m
from land.kernel import digest
from tests_land import test_front_commitment as fb
from tests_land.test_corrected import sample
from tests_land.test_opening_grades import setup


def board():
    d=fb.board()
    q=d["origin"]["source"]
    q["army"]["units"]["a"].update(level="brigade",grade="brigade",slots=[1])
    q["marks"]["units"]["a"].update(level="brigade",grade="brigade",mark="RH4",stack=4,shell=2)
    for k,r in q["arrival"]["units"].items():
        n=1 if k=="c" else -1
        r.update(morale=[n,n])
        r["printing"].update(basic=n,entry=None)
    return d


def book():
    raw,c=sample()
    t=raw["tables"]["close"]
    t["sizes"]=[["brigade","battalion",1],["brigade","company",3],["battalion","company",1]]
    c["table"]=digest(t)
    return dict(close=t,certificate=c,chart={"0":[[12,2],[66,0]],"-2":[[66,-1]]},
                rules=dict(faces=6,min_morale=-2,max_morale=2,low_row=-9,high_row=4,
                           surrender_row=-4,forced_row=-6,ratio=4,fallback=-7),
                cost=dict(attack=6,probe=3,defend=4,defend_probe=3,refund=3,reduced=1,
                          threshold=-5,probe_worse_than=-4),
                shifts={"":0,"up":-1,"down":2},proof=digest("sample"))


def ticket(parts=(4,)):
    v=fb.source(len(parts)==1,d=board())
    v["threshold"]=-5
    return dict(book=book(),commitment=v),fb.lock(fb.staged(fb.plan(v)),list(parts))


def plan(v,cp):
    return m.bind(v,cp,expected=digest([v,cp]))


def start(p,seed=7):
    return engine.Engine(m.name,m.opening(p,expected=p["seal"]),seed)


def run(p,i=0,seed=7):
    h=start(p,seed)
    fb.fa.send(h,"CW","FIGHT",p["commit"]["targets"][i])
    return h


def faces(p,x):
    tape=iter(x)
    return m._resolve(p,p["commit"]["targets"][0],lambda n:next(tape))


class First(unittest.TestCase):
    def test_full_department_or_one_marker(self):
        p=plan(*ticket((3,2)))
        self.assertEqual(p["sites"]["B1012"]["grade"],"brigade")
        self.assertEqual(p["sites"]["B1112"]["grade"],"battalion")
        self.assertEqual(p["sites"]["B1012"]["pace"],dict(a=14,b=14))

    def test_only_participating_children(self):
        units=setup()["units"]
        active={k for k in units if k.startswith(("b","c")) and len(k)==2}
        for k in active:
            units[k]["kind"]="line"
        self.assertEqual(m._grade(units,"a",active),"division")
        with self.assertRaises(ValueError):
            m._grade(units,"a",{k for k in active if k[0]=="b"})
        units["c"]["attached"]=None
        with self.assertRaises(ValueError):
            m._grade(units,"a",active)

    def test_order_choice_and_one_charge(self):
        p=plan(*ticket((2,5)))
        h=start(p)
        self.assertEqual(h.candidates("CW"),[["FIGHT",[x]] for x in ("B1012","B1112")])
        self.assertFalse(h.candidates("AX"))
        for i in range(2):
            g=run(p,i)
            r=g.state["report"]
            self.assertEqual(r["attack"],dict(probe=False,price=6,spent="16",cohesion=-2))
            self.assertEqual(r["size"][0],("company","battalion")[i])
            self.assertEqual(r["pending"],[("B1112","B1012")[i]])
            self.assertEqual(set(r["defense"]["posted"]),set(("ab","d")[i]))
            self.assertFalse(g.candidates("CW"))
            self.assertFalse(g.disposition().strict)

    def test_priced_after_terrain_and_morale(self):
        p=plan(*ticket())
        r=faces(p,[1,1,6,1,2,2,6,1])
        self.assertEqual((r["terrain"],r["size"]),(-1,["battalion","battalion"]))
        self.assertEqual(r["attack"]["spent"],"10")
        self.assertEqual(r["differential"]["morale"],3)
        self.assertEqual(r["differential"]["ratio"],-1)
        self.assertEqual(r["differential"]["basic"],-4)
        self.assertEqual(r["differential"]["column"],1)
        self.assertEqual(r["defense"],dict(quote=4,net=4,refund=0,posted={"d":4}))

    def test_one_adjustment_after_netting(self):
        p=plan(*ticket())
        r=faces(p,[6,1,6,1,4,5,2,3])
        self.assertEqual(r["differential"]["column"],0)
        c=r["result"]
        self.assertTrue(c["capt_a"] and c["capt_d"])
        self.assertFalse(c["engaged"] or c["provisional_contact"])
        self.assertEqual(c["retreat"],1)
        self.assertEqual([c["loss_a"],c["loss_d"]],[10,30])

    def test_probe_suppresses_contact_and_engagement(self):
        for n in (1,3,4):
            p=plan(*ticket((n,)))
            r=faces(p,[6,6,6,6,4,5,4,6])
            self.assertTrue(r["result"]["printed_engagement"])
            self.assertEqual(r["result"]["engaged"],n>=4)
            self.assertFalse(r["result"]["provisional_contact"])
            self.assertEqual(r["attack"]["price"],3 if n<4 else 6)
            r=faces(p,[6,6,6,6,6,6,4,6])
            self.assertEqual(r["result"]["provisional_contact"],n>=4)

    def test_cash_boundaries_at_adjusted_result(self):
        c=book()["cost"]
        for probe in (False,True):
            for final in (-6,-5,-4,-3):
                charge=m._bill(c,probe,final)
                self.assertEqual(charge["net"],(1 if final<=-5 else 4)-int(probe))
                self.assertEqual(charge["net"]+charge["refund"],charge["quote"])

    def test_held_order_cannot_enter(self):
        v,cp=ticket((1,))
        v["commitment"]["threshold"]=-3
        v["book"]["cost"].update(threshold=-3,probe_worse_than=-2)
        held=fb.lock(fb.staged(fb.plan(v["commitment"])),[1])
        with self.assertRaisesRegex(ValueError,"FC_MISSING"):
            plan(v,held)
        with self.assertRaises(ValueError):
            plan(v,cp)

    def test_defending_cycle_cannot_be_assumed_away(self):
        v,cp=ticket()
        v["book"]["cost"].update(defend=16,reduced=13)
        with self.assertRaisesRegex(ValueError,"FC_SITE"):
            plan(v,cp)

    def test_profile_and_input(self):
        v,cp=ticket()
        for key,payload in (("proof",None),("shifts",{}),("certificate",{}),
                            ("rules",{}),("cost",{"attack":True})):
            x=deepcopy(v)
            x["book"][key]=payload
            with self.assertRaises(ValueError):
                plan(x,cp)
        with self.assertRaises(ValueError):
            m.bind(v,cp,expected=digest(v))
        with self.assertRaises(ValueError):
            m._rating(dict(arrival=dict(units={"u":{"morale":[1,0]}})),"u")

    def test_columns_not_visible_before_or_after(self):
        v,cp=ticket()
        h=start(plan(v,cp))
        alt=deepcopy(v)
        alt["book"]["shifts"]["up"]=-4
        g=start(plan(alt,cp))
        for who in ("CW","AX"):
            self.assertEqual(h.observe(who),g.observe(who))
            self.assertEqual(h.candidates(who),g.candidates(who))
        for game in (g,h):
            fb.fa.send(game,"CW","FIGHT","B1112")
            for who in ("CW","AX"):
                self.assertEqual(set(game.observe(who)),{"phase","at","version"})

    def test_gaps_cannot_disclose_kind(self):
        games=[]
        for amounts in ((1,1),(2,2)):
            v,cp=ticket(amounts)
            v["book"]["chart"]["-2"]=[[66,None]]
            games.append(run(plan(v,cp)))
        self.assertEqual([h.state["phase"] for h in games],["ROLLED","BLOCKED"])
        for who in ("AX","CW"):
            self.assertEqual(games[0].observe(who),games[1].observe(who))
            self.assertEqual(games[0].candidates(who),games[1].candidates(who))

    def test_unique_and_present_sizes(self):
        for extra in (None,["brigade","company",1],["company","brigade",1]):
            v,cp=ticket((1,4))
            t=v["book"]["close"]
            if extra is None:
                del t["sizes"][1]
            else:
                t["sizes"].append(extra)
            v["book"]["certificate"]["table"]=digest(t)
            with self.assertRaises(ValueError):
                plan(v,cp)

    def test_bad_table_before_first_order(self):
        for field in ("min_morale","faces","caps","gaps","engage","ratio","morale_band"):
            v,cp=ticket()
            b=v["book"]
            t=b["close"]
            if field in ("min_morale","faces"):
                del b["rules"][field]
            elif field=="caps":
                t["columns"][0]["attack"]=[False,66]
            elif field=="gaps":
                t["gaps"]=[[1,"wrong",42,41]]
            elif field=="engage":
                t["columns"][0]["engage"]=[1]
            elif field=="morale_band":
                b["chart"]["0"][0][0]=False
            else:
                t["ratio"]=1
            b["certificate"]["table"]=digest(t)
            with self.subTest(key=field),self.assertRaises(ValueError):
                plan(v,cp)

    def test_participant_training_held_even_under_hq(self):
        b=board()
        x=b["origin"]["source"]["arrival"]["units"]["b"]
        x["printing"]["entry"]=0
        x["morale"][1]=0
        v=fb.source(False,b)
        v["threshold"]=-5
        cp=fb.lock(fb.staged(fb.plan(v)),[3,3])
        with self.assertRaisesRegex(ValueError,"FC_TRAINING"):
            plan(dict(book=book(),commitment=v),cp)

    def test_gap_preserves_rolls_and_ends(self):
        v,cp=ticket()
        b=v["book"]
        b["close"]["gaps"]=[[x["lo"],"defend",11,66] for x in b["close"]["columns"]
                              if x["lo"]!=b["close"]["correction"]["column"]]
        b["certificate"]["table"]=digest(b["close"])
        h=run(plan(v,cp))
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertEqual(h.state["report"]["blocked"],"UNRESOLVED_CRT_GAP")
        self.assertIsNone(h.state["report"]["result"])
        self.assertEqual(sum(x["accepted"] for x in h.record()["events"][0]["draws"]),8)
        self.assertFalse(h.candidates("CW"))

    def test_unread_morale_stops_before_crt(self):
        v,cp=ticket()
        v["book"]["chart"]["0"]=[[66,None]]
        h=run(plan(v,cp))
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertEqual(len(h.state["report"]["dice"]),1)
        self.assertIsNone(h.state["report"]["defense"])
        self.assertIsNone(h.state["report"]["differential"])

    def test_no_wrong_orders_or_draws(self):
        p=plan(*ticket())
        h=start(p)
        before=h.checkpoint()
        for who,op,argv in (("AX","FIGHT",["B1112"]),("CW","ATTACK",["B1112"]),
                            ("CW","FIGHT",["B1012"]),("CW","FIGHT",[]),("CW","FIGHT",[True])):
            with self.assertRaises(ValueError):
                fb.fa.send(h,who,op,*argv)
            self.assertEqual(h.checkpoint(),before)

    def test_canonical_outcome(self):
        p=plan(*ticket())
        h=run(p)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,3)
        for key,z in (("defense",{}),("dice",[]),("pending",["B1012"]),("blocked","x"),
                      ("terrain",True),("size",[]),("result",None)):
            s=h.state
            s["report"][key]=z
            with self.assertRaises(ValueError):
                m.validate(s)

    def test_rebind_receipt_and_event(self):
        v,cp=ticket()
        p=plan(v,cp)
        h=run(p)
        end=h.checkpoint()
        final=m.release(v,cp,end,expected=digest(end))
        self.assertEqual(final["report"],h.state["report"])
        self.assertFalse(final["activated"])
        x=start(p).checkpoint()
        with self.assertRaises(ValueError):
            m.release(v,cp,x,expected=digest(x))
        alt=deepcopy(v)
        alt["book"]["shifts"]["down"]+=1
        with self.assertRaises(ValueError):
            m.release(alt,cp,end,expected=digest(end))
        end["record"]["events"][0]["draws"][0]["raw"]^=1
        with self.assertRaises(ValueError):
            m.release(v,cp,end,expected=digest(end))
