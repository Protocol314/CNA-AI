"""EH. Test the organization boundary independently of the service deadline."""
from copy import deepcopy
import unittest

from land import muster_calendar,special_post as m
from land.kernel import digest
from tests_land.test_muster_calendar import batch,record
from tests_land.test_opening_grades import head
from tests_land.test_opening_stacks import independent,posting,record as station
from tests_land.test_service_lifecycle import book_unit,compute,data,wd


def initial(link=True,n=5,departure=None,owner="CW"):
    x=independent(n)
    posting(x)
    site="A0101"
    x["special"]={"post":site}
    pair=["0","1"]
    units=x["army"]["units"]
    rows={}
    for k,u in units.items():
        part=k not in pair
        u.update(side="CW",physical="face/"+k,assigned="post" if link and not part else None,
                 attached="post" if link or part else None,holds=[] if part else ["SUPERIOR"])
        x["services"][k]=station(u)
        rows[k]=dict(physical=u["physical"],kind="infantry",side="CW",level="battalion",
                     site=site,assigned=None if part else "post",attached="post" if part else None)
    units["post"]=dict(head("post","brigade",[2]),side="CW",physical="face/post",at=site)
    x["services"]["post"]=dict(station(units["post"]),post=site,marked=True)
    p=dict(proof=digest("special"),site=site,base="post",physical="face/post",units=rows,
           assigned=pair,shift=[3,2],dissolve=[6,3],
           chart=[[3,5,1,2,2,None],[4,4,1,1,2,2]])
    ledger=data()
    ledger["muster"]["rows"].update({k:record(k,1,owner) for k in units})
    ledger["muster"]["orders"]["garrison"]=batch("START",None,units,1,owner)
    if departure:
        k,t=departure
        ledger["book"]["units"][k]=book_unit(k)
        ledger["book"]["events"].append(wd("absent",t,k))
        ledger["book"]["events"].sort(key=lambda e:e["at"])
    h=compute(ledger)
    source=ledger["muster"]
    origin=muster_calendar.resolve(source,expected=digest(source))
    return dict(post=p,layout=x,history=h,pin=h["seal"],proof=digest("opening"),maximum=5,
                origin=origin,assaults={})


def run(v):
    return m.Calendar(v,expected=digest(v))


class SpecialPost(unittest.TestCase):
    def test_only_attached_are_exempt(self):
        for linked in (False,True):
            v=initial(linked)
            q=run(v).organization([1,1,1])
            self.assertEqual(q["mode"],"GARRISON")
            self.assertEqual(set(q["at_post"]),{"post","2","3","4"}|({"0","1"} if linked else set()))
            self.assertEqual(q["assigned"],["0","1"])
            self.assertEqual(q["limits"],"WITHIN")
            self.assertEqual(q["stop"]["outcomes"],[[0 if linked else 4,0]])
            self.assertEqual(q["stop"]["status"],"FIT")

    def test_mobile_and_table_boundaries(self):
        x=run(initial())
        for t in (0,1):
            self.assertEqual(x.organization([3,1,t])["mode"],"GARRISON")
            for os in (2,3):
                r=x.organization([3,os,t])
                self.assertEqual(r["limits"],"UNRESOLVED")
                self.assertEqual(r["mode"],"MOBILE")
                self.assertTrue(r["voluntary"])
                self.assertEqual(r["at_post"],[])
                self.assertEqual(r["stop"]["outcomes"],[[4,0]])
            self.assertEqual(x.organization([4,1,t])["limits"],"EXCESS")
        y=run(initial(n=4))
        self.assertEqual(y.organization([3,2,1])["limits"],"WITHIN")

    def test_two_distinct_ceilings(self):
        for n,expected in ((5,"WITHIN"),(6,"UNRESOLVED"),(7,"UNRESOLVED"),(8,"EXCESS")):
            x=run(initial(n=n))
            r=x.organization([1,2,1])
            self.assertEqual(r["limits"],expected)

    def test_one_assault_only(self):
        v=initial()
        v["assaults"]=dict(attack=dict(target="post",at=[2,2],proof=digest("contact")))
        x=run(v)
        for gt in range(1,3):
            for os in range(1,4):
                r=x.organization([gt,os,1])
                self.assertEqual(r["voluntary"],[gt,os]==[2,2])
                self.assertEqual(r["stop"]["outcomes"],[[0,0]])

    def test_misplaced_assault(self):
        for edit in (dict(at=[3,2]),dict(at=[2,True]),dict(target="3"),dict(proof=[]),dict(cost=0)):
            v=initial()
            v["assaults"]["a"]=dict(target="post",at=[2,2],proof=digest("contact"))|edit
            with self.assertRaises(ValueError):
                run(v)
        v=initial()
        v["assaults"]=dict.fromkeys(["one","two"],dict(target="post",at=[2,2],proof=digest(0)))
        with self.assertRaises(ValueError):
            run(v)

    def test_organization_before_and_after(self):
        for link in (False,True):
            h=run(initial(link))
            before=h.organization([6,3,0])
            end=h.organization([6,3,1])
            self.assertEqual(end["detached"],before["attached"])
            self.assertEqual(end["mode"],"RETIRED")
            self.assertEqual(end["limits"],"INACTIVE")
            self.assertFalse(end["voluntary"])
            self.assertEqual(end["assigned"]+end["attached"]+end["at_post"],[])
            self.assertEqual(end["held"],["0","1"])
            self.assertEqual(end["stop"]["pieces"],list("01234"))
            self.assertEqual(end["stop"]["outcomes"],[[10,0]])
            self.assertEqual(end["stop"]["status"],"OVER")
            self.assertEqual(h.organization([7,1,0])["detached"],[])
            r=h.result()
            self.assertEqual(r["exit"]["independent"],[])
            self.assertIsNone(r["exit"]["cost"])
            self.assertFalse(r["activated"])
            self.assertEqual(r["strict"],"UNRESOLVED")

    def test_only_hq_retired(self):
        x=run(initial(departure=("3",10)))
        self.assertEqual(x.service("post",[6,2])["state"],"PRESENT")
        for t in ([6,3],[7,1],[111,3]):
            self.assertEqual(x.service("post",t),dict(state="DISBANDED",current=None,
                                                       faces=[],custody=None))
            self.assertEqual(x.service("0",t)["state"],"PRESENT")
        self.assertEqual(x.service("3",[10,1])["custody"],"absent")
        self.assertEqual(x.service("a",[7,1])["current"],"x")

    def test_no_departure_or_later_head_order(self):
        for pair in (("0",3),("3",6),("post",10)):
            with self.assertRaises(ValueError):
                run(initial(departure=pair))

    def test_wrong_station(self):
        for k in ("first","second"):
            v=initial()
            v["layout"]["ground"][k]["A0101"][1]=False
            with self.assertRaises(ValueError):
                run(v)
        v=initial()
        v["layout"]["services"]["post"].update(marked=False,post=None)
        with self.assertRaises(ValueError):
            run(v)

    def test_partial_tree(self):
        for k,fields in (("0",dict(attached=None)),("3",dict(attached=None)),
                         ("2",dict(assigned="post")),("post",dict(physical="bad"))):
            v=initial()
            v["layout"]["army"]["units"][k].update(fields)
            with self.subTest(k=k),self.assertRaises(ValueError):
                run(v)

    def test_initial_pair_evidence(self):
        v=initial(False)
        v["layout"]["army"]["units"]["0"]["holds"]=[]
        with self.assertRaises(ValueError):
            run(v)

    def test_stale_history(self):
        v=initial()
        v["history"]["spans"]["post"]=[]
        with self.assertRaises(ValueError):
            run(v)
        v=initial()
        v["history"]["faces"]["2"]=["other"]
        v["history"]["seal"]=v["pin"]=digest({k:u for k,u in v["history"].items() if k!="seal"})
        with self.assertRaises(ValueError):
            run(v)

    def test_boundaries(self):
        h=run(initial())
        for t in ([1,1],[112,1,0],[5,4,0],[2,1,True],[2,1,2],[1,0,0]):
            with self.assertRaises(ValueError):
                h.organization(t)
        with self.assertRaises(ValueError):
            h.service("post",[1,False])

    def test_immutable(self):
        v=initial()
        before=deepcopy(v)
        x=run(v)
        self.assertEqual(v,before)
        v["post"]["dissolve"][0]=45
        with self.assertRaises(ValueError):
            m.Calendar(v,expected=digest(before))
        x.result()["exit"]["held"].clear()
        x.organization([6,3,1])["stop"]["pieces"].clear()
        self.assertEqual(len(x.result()["exit"]["held"]),2)
        self.assertEqual(len(x.organization([6,3,1])["stop"]["pieces"]),5)

    def test_foreign_calendar(self):
        with self.assertRaises(ValueError):
            run(initial(owner="AX"))
        v=initial()
        v["origin"]=initial(owner="AX")["origin"]
        with self.assertRaises(ValueError):
            run(v)

    def test_exit_carries_missing_superior(self):
        v=initial(n=3)
        for k in ("0","1"):
            v["layout"]["army"]["units"][k]["holds"]=[]
        r=run(v).organization([6,3,1])
        self.assertEqual(r["held"],["0","1"])
        self.assertTrue(set(r["held"])<=set(r["stop"]["pending"]))

    def test_no_future_location(self):
        x=run(initial(n=4,departure=("3",7)))
        self.assertEqual(x.organization([6,3,1])["stop"]["status"],"OVER")
        self.assertIsNone(x.organization([7,1,0])["stop"])
        self.assertIsNone(x.organization([8,1,1])["stop"])
        self.assertEqual(x.service("3",[8,1])["state"],"AWAY")

    def test_unsealed_origin(self):
        v=initial()
        v["origin"]["units"]["post"]["side"]="AX"
        with self.assertRaises(ValueError):
            run(v)

    def test_schema(self):
        v=initial()
        for bad in (dict(post=None),dict(maximum=True),dict(layout={}),dict(pin="invalid"),
                    dict(assaults=[]),dict(history=None),dict(extra=None),dict(proof=False)):
            with self.assertRaises(ValueError):
                run(v|bad)
