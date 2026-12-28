"""EE. Refit choices on a synthetic clock with sealed per-stage facts."""
from copy import deepcopy
import unittest

from land import artillery_refit as m,engine
from land.kernel import digest


def clock(t):
    return [1+t//3,1+t%3]


def data(t=12,basis="AGREE",steps=2):
    heads={"division":dict(parent=None,role="ARMOUR",active=True),
           "support":dict(parent="division",role="GROUP",active=True),
           "other":dict(parent=None,role="INFANTRY",active=True)}
    limits=dict(origin="standard",result="mobile",cap=5,weeks=steps,base="first",
                early=clock(14),normal=clock(17),site="workshop",face="alternate")
    roster={}
    proof=digest("scenario")
    facts={}
    for k in ("first","second"):
        roster[k]=dict(side="CW",role="HORSE",first=clock(2),face="token/"+k,
                       assigned="support",attached=None,live=True,site="workshop",
                       stock={"standard":3,"other":1})
        facts[k]=[dict(unit=k,at=clock(i),site="workshop",live=True,loss=0)
                  for i in range(t,min(333,t+3*steps))]
    v=dict(proof=proof,limits=limits,start=clock(t),basis=basis,roster=roster,
           heads=heads,facts=facts,terms=digest([proof,limits,roster["first"]["face"]]))
    certify(v)
    return v


def certify(v):
    for k,rows in v["facts"].items():
        for r in rows:
            r["proof"]=digest([v["proof"],k,v["roster"][k]["face"],
                               r["at"],r["site"],r["live"],r["loss"]])


def game(v=None):
    v=data() if v is None else v
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),4)


def command(g,action,args,side="CW"):
    g.submit(f"step{g.version}",g.version,side,action,args)


def work(g,key="first"):
    command(g,"begin",[key])
    while g.state["status"]=="WORK":
        (op,args),=g.candidates("CW")
        command(g,op,args)


def release(g):
    cp=g.checkpoint()
    return m.release(cp,expected=digest(cp))


def complete(v,unit="first",swap=True):
    g=game(v)
    work(g,unit)
    command(g,"finish",[swap])
    return release(g)


class Refit(unittest.TestCase):
    def test_alternate_marker(self):
        v=data()
        r=complete(v,"second")
        self.assertEqual(r["unit"],"second")
        self.assertEqual(r["previous"],"token/second")
        self.assertEqual(r["current"],"alternate")
        self.assertEqual(r["stock"],{"mobile":3,"other":1})
        self.assertEqual(r["restored"],0)
        self.assertEqual(r["spent"],0)
        self.assertEqual(r["entered"],3)
        self.assertEqual(r["closed"],clock(17))
        self.assertEqual(r["available"],clock(18))
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertFalse(r["activated"])
        self.assertEqual(r.pop("seal"),digest(r))

    def test_keep_counter(self):
        r=complete(data(),swap=False)
        self.assertEqual(r["current"],r["previous"])
        self.assertEqual(r["stock"],{"mobile":3,"other":1})

    def test_carry_pre_refit_loss(self):
        for left in (1,3,5):
            for i in (0,2,5):
                v=data()
                v["roster"]["first"]["stock"]["standard"]=left
                v["facts"]["first"][i]["loss"]=left
                certify(v)
                r=complete(v)
                self.assertEqual(r["stock"],{"other":1,"mobile":left})
                self.assertEqual(r["restored"],left)
                self.assertEqual(r["entered"],left)
                self.assertEqual(r["spent"],0)

    def test_multiple_losses(self):
        v=data()
        v["facts"]["first"][2]["loss"]=1
        v["facts"]["first"][4]["loss"]=1
        certify(v)
        g=game(v)
        work(g)
        self.assertEqual(g.state["status"],"READY")
        self.assertEqual(g.state["remaining"],1)
        command(g,"finish",[True])
        r=release(g)
        self.assertEqual((r["restored"],r["stock"]["mobile"]),(2,3))
        self.assertEqual(g.record()["cursor"],0)

    def test_other_models_alone_do_not_qualify(self):
        v=data()
        for stock in ({"other":3},{"standard":6},{"standard":1,"mobile":2},{}):
            v["roster"]["second"]["stock"]=stock
            self.assertNotIn(["begin",["second"]],game(v).candidates("CW"))

    def test_no_first_turn_grant(self):
        g=game(data(2))
        self.assertEqual(g.candidates("CW"),[["decline",[]]])
        command(g,"decline",[])
        self.assertIsNone(release(g)["unit"])
        self.assertEqual(g.candidates("CW"),[])

    def test_two_thresholds(self):
        for k,t in (("first",14),("second",17)):
            for basis in ("CLOSE","HANDOFF","AGREE"):
                for last in range(t-2,t+2):
                    v=data(last-5,basis)
                    g=game(v)
                    allowed=last>=t or last==t-1 and basis=="HANDOFF"
                    self.assertEqual(["begin",[k]] in g.candidates("CW"),allowed)
                    if last==t-1 and basis=="AGREE":
                        self.assertEqual(g.observe("CW")["barriers"][k],"BOUNDARY")

    def test_all_operation_starts(self):
        for t in (12,13,14):
            r=complete(data(t))
            self.assertEqual(r["available"],clock(t+6))

    def test_clock_end(self):
        v=data(327)
        self.assertEqual(game(v).candidates("CW"),[["decline",[]]])
        v["basis"]="CLOSE"
        self.assertIsNone(complete(v)["available"])
        self.assertEqual(game(data(328,"CLOSE")).candidates("CW"),[["decline",[]]])

    def test_chain_not_attachment(self):
        v=data()
        k=v["roster"]["first"]
        k.update(assigned="other",attached="division")
        self.assertNotIn(["begin",["first"]],game(v).candidates("CW"))
        k.update(assigned="support",attached="other")
        self.assertIn(["begin",["first"]],game(v).candidates("CW"))
        v["heads"]["division"]["active"]=False
        self.assertEqual(game(v).candidates("CW"),[["decline",[]]])

    def test_opening_filters(self):
        for fields in (dict(assigned=None),dict(site="elsewhere"),dict(live=False),
                       dict(role="OTHER"),dict(first=clock(13))):
            v=data()
            v["roster"]["first"].update(fields)
            with self.subTest(fields=fields):
                self.assertNotIn(["begin",["first"]],game(v).candidates("CW"))

    def test_first_unproved_stage_stops(self):
        for fields in (dict(live=False),dict(site="elsewhere"),None):
            v=data()
            facts=v["facts"]["first"]
            if fields is None:
                del facts[3:]
            else:
                facts[3].update(fields)
                certify(v)
            g=game(v)
            work(g)
            self.assertEqual(g.state["status"],"HELD")
            self.assertEqual(g.state["done"],3)
            self.assertEqual(g.candidates("CW"),[])
            with self.assertRaises(ValueError):
                release(g)

    def test_same_marker_no_second_use(self):
        g=game()
        work(g)
        command(g,"finish",[False])
        self.assertEqual(g.candidates("CW"),[])
        with self.assertRaises(ValueError):
            command(g,"begin",["second"])
        with self.assertRaises(ValueError):
            command(g,"finish",[True])

    def test_not_a_new_member(self):
        for fields in (dict(face="alternate"),dict(face="token/second"),dict(side="AX"),
                       dict(role="unknown"),dict(first=[0,2])):
            v=data()
            v["roster"]["first"].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                game(v)

    def test_inconsistent_losses(self):
        for loss in (-1,4,True):
            v=data()
            v["facts"]["first"][0]["loss"]=loss
            certify(v)
            with self.assertRaises(ValueError):
                game(v)
        v=data()
        for r in v["facts"]["first"]:
            r["loss"]=1
        certify(v)
        with self.assertRaises(ValueError):
            game(v)

    def test_misdated_or_duplicate_source(self):
        for fields in (dict(at=clock(13)),dict(proof=digest(["second",13])),
                       dict(unit="second"),dict(at=[5,True]),dict(live=1),dict(spent=0)):
            v=data()
            v["facts"]["first"][0].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                game(v)
        v=data()
        v["facts"]["second"].pop(1)
        with self.assertRaises(ValueError):
            game(v)

    def test_opening_manifest(self):
        for fields in (dict(start=[True,1]),dict(start=clock(333)),dict(basis="guess"),
                       dict(assigned="other"),dict(proof="test")):
            v=data()
            v.update(fields)
            with self.assertRaises(ValueError):
                game(v)
        for fields in (dict(early=clock(18)),dict(weeks=True),dict(cap=-1),
                       dict(result="standard"),dict(base="ghost")):
            v=data()
            v["limits"].update(fields)
            with self.assertRaises(ValueError):
                game(v)

    def test_bad_roster(self):
        for fields in (dict(stock={"standard":True}),dict(stock={"standard":-1}),
                       dict(assigned="wrong"),dict(attached="wrong"),dict(live=1)):
            v=data()
            v["roster"]["first"].update(fields)
            with self.assertRaises(ValueError):
                game(v)
        v=data()
        v["heads"]["support"]["parent"]="support"
        with self.assertRaises(ValueError):
            game(v)

    def test_observation(self):
        v=data()
        v["facts"]["first"][4]["loss"]=1
        certify(v)
        g=game(v)
        self.assertEqual(g.observe("AX"),{"version":0})
        self.assertEqual(g.candidates("AX"),[])
        self.assertNotIn("facts",g.observe("CW"))
        self.assertNotIn(v["facts"]["first"][4]["proof"],repr(g.observe("CW")))
        command(g,"begin",["first"])
        for _ in range(4):
            (op,args),=g.candidates("CW")
            command(g,op,args)
        self.assertEqual(g.observe("CW")["remaining"],3)

    def test_host_authority(self):
        g=game()
        before=g.record()
        for op,args,side in (("begin",["first"],"AX"),("finish",[True],"CW"),
                             ("begin",["first",5],"CW"),("post",[],"CW")):
            with self.assertRaises(ValueError):
                command(g,op,args,side)
        self.assertEqual(before,g.record())
        work(g)
        for args in ([1],[True,1],[]):
            with self.assertRaises(ValueError):
                command(g,"finish",args)

    def test_only_replay_can_continue(self):
        g=game()
        command(g,"begin",["first"])
        with self.assertRaises(ValueError):
            engine.Engine(m.name,g.state,0)
        cp=g.checkpoint()
        with self.assertRaises(ValueError):
            release(g)
        cp["record"]["events"][0]["args"][0]="second"
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))

    def test_eligibility_is_bound_to_the_source(self):
        for key,new in (("base","second"),("early",clock(12)),("face","substitute")):
            v=data(9)
            v["limits"][key]=new
            with self.subTest(key=key),self.assertRaises(ValueError):
                game(v)

    def test_receipt_cannot_be_reused_for_a_different_loss(self):
        for key,new in (("site","other"),("live",False),("loss",2)):
            v=data(18,steps=1)
            v["facts"]["first"][1][key]=new
            with self.subTest(key=key),self.assertRaises(ValueError):
                game(v)

    def test_proof_and_copies(self):
        v=data()
        prior=deepcopy(v)
        g=game(v)
        self.assertEqual(v,prior)
        v["roster"]["first"]["stock"]["standard"]=1
        with self.assertRaises(ValueError):
            m.opening(v,expected=digest(prior))
        work(g)
        command(g,"finish",[True])
        r=release(g)
        r["stock"]["mobile"]=17
        self.assertEqual(release(g)["stock"]["mobile"],3)
        with self.assertRaises(ValueError):
            m.release(g.checkpoint(),expected=digest(v))
