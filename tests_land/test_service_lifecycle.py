"""EG. Exercise closed service windows at entry and identity boundaries."""
from copy import deepcopy
import unittest

from land import counter_exchanges,engine,service,service_lifecycle as m
from land.kernel import digest
from tests_land.test_muster_calendar import batch,record


def book_unit(k,t=1,parent="",hold=False):
    return dict(faces=["face/"+k],group="cw",first=[t,1],parent=parent,hold=hold)


def wd(key,t,who,children=()):
    return dict(id=key,at=[t,1],kind="withdraw",target=who,prior=[],exclude=[],add=[],
                checks={k:[True,3,4] for k in (who,*children)})


def exchange(ready=True,active=True):
    units={k:dict(side="CW",first=[1,1],face="face/"+k,parent="a" if k=="b" else None,
                  state="LIVE",toe=1,carry=digest(k)) for k in "abc"}
    cards=dict(x=dict(unit="a",face="face/x",at=[3,1],lead=None,host=None,authority=digest(0)),
               y=dict(unit="b",face="face/y",at=None,lead="c",host="a",authority=digest(1)))
    transfer=dict(link=dict(unit="c",parent="a",at=[3,1])) if active else {}
    operations=dict(leave=dict(at=[5,1],target="x",prior=None,check=[ready,3,4]),
                    back=dict(at=[7,1],target="x",prior="leave",check=None))
    v=dict(proof=digest("cards"),units=units,cards=cards,transfers=transfer,service=operations)
    g=engine.Engine(counter_exchanges.name,counter_exchanges.opening(v,expected=digest(v)),0)
    while g.candidates("CW"):
        (op,args),=g.candidates("CW")
        g.submit("mv"+str(g.version),g.version,"CW",op,args)
    return g.checkpoint()


def data(ready=True,active=True):
    rows={k:record(k,n) for k,n in zip("abcdefgjkxy",(1,1,1,1,2,2,2,2,2,3,None),strict=True)}
    rows["j"]["faces"].append("alternate")
    orders=dict(begin=batch("START",None,"abcd",1),later=batch("NAMED","e","ef"),
                guarded=batch("NAMED","j","j"),special=batch("LOCAL","k","k"))
    census=dict(proof=digest("ledger"),rows=rows,tables={},orders=orders,held={"g":"LATER"},
                outside=[],change={"x":"a","y":"b"},refit=[],secondary={})
    units=dict(a=book_unit("a"),b=book_unit("b"),d=book_unit("d",parent="x"),
               e=book_unit("e",2),f=book_unit("f",2,"e"),g=book_unit("g",2,"e"),
               x=book_unit("x",3),j=book_unit("j",2))
    units["j"]["faces"].append("alternate")
    leave=wd("leave",5,"x",["d"])
    leave["checks"]["x"][0]=ready
    back=dict(id="back",at=[7,1],kind="return",target="x",prior=["leave"],exclude=[],add=[],checks={})
    retire=wd("end",9,"e",["f","g"])
    book=dict(proof=digest("service"),units=units,events=[leave,back,retire])
    return dict(proof=digest("trial"),muster=census,book=book,exchange=exchange(ready,active),
                changes=[dict(event="end",leader="e",at=[10,1])])


def compute(v=None,policy="AGREE"):
    v=data() if v is None else v
    return m.compile_history(v,expected=digest(v),policy=policy)


class Lifecycle(unittest.TestCase):
    def test_unique_physical(self):
        h=compute()
        self.assertEqual(len(h["spans"]),9)
        self.assertNotIn("x",h["spans"])
        self.assertNotIn("y",h["spans"])
        for at,k,new in (([2,3],"a","a"),([3,1],"a","x"),([3,2],"b","y")):
            r=m.at(h,k,at)
            self.assertEqual(r["state"],"PRESENT")
            self.assertEqual(r["current"],new)
            self.assertEqual(r["faces"],["face/"+new])
        self.assertEqual(m.at(h,"j",[1,3])["state"],"BEFORE")
        self.assertEqual(m.at(h,"j",[2,1])["faces"],["face/j","alternate"])
        self.assertFalse(h["activated"])
        self.assertEqual(h["strict"],"UNRESOLVED")

    def test_custody(self):
        h=compute()
        for k in "ad":
            for t,state in ((4,"PRESENT"),(5,"AWAY"),(6,"AWAY"),(7,"PRESENT")):
                row=m.at(h,k,[t,2])
                self.assertEqual(row["state"],state)
                self.assertEqual(row["custody"],"leave" if state=="AWAY" else None)

    def test_no_resurrection(self):
        h=compute(data(False))
        self.assertEqual(m.at(h,"a",[7,1])["state"],"LOST")
        self.assertEqual(m.at(h,"d",[7,1])["state"],"PRESENT")
        self.assertEqual(m.at(h,"a",[111,3])["state"],"LOST")

    def test_untriggered(self):
        h=compute(data(active=False))
        self.assertEqual(m.at(h,"b",[111,3])["current"],"b")
        self.assertEqual(h["pending_swaps"],["y"])

    def test_conflict_scoped(self):
        h=compute()
        for k in "ef":
            self.assertEqual(m.at(h,k,[8,3])["state"],"PRESENT")
            self.assertEqual(m.at(h,k,[9,3])["state"],"UNRESOLVED")
            self.assertEqual(m.at(h,k,[9,3],"SCHEDULE")["state"],"AWAY")
            self.assertEqual(m.at(h,k,[9,3],"NOTE")["state"],"PRESENT")
            self.assertEqual(m.at(h,k,[10,1])["state"],"AWAY")
        for t in range(1,112):
            self.assertEqual(m.at(h,"g",[t,1])["state"],"HELD")

    def test_no_link_on_hold_or_in_absence(self):
        for k in "abcx":
            v=data()
            if k=="c":
                v["book"]["units"][k]=book_unit(k)
            v["book"]["units"][k]["hold"]=True
            with self.subTest(k=k),self.assertRaises(ValueError):
                compute(v)
        for t in [2,3]:
            v=data()
            v["book"]["units"]["c"]=book_unit("c")
            v["book"]["events"].insert(0,wd("gone",t,"c"))
            with self.assertRaises(ValueError):
                compute(v)

    def test_trusted_seal_and_indexed_copy(self):
        h=compute()
        trusted=h["seal"]
        snapshot=m.Timeline(h,expected=trusted)
        h["spans"]["a"]=[]
        h["faces"]["b"]=[]
        h["seal"]=digest({k:v for k,v in h.items() if k!="seal"})
        with self.assertRaises(ValueError):
            m.Timeline(h,expected=trusted)
        self.assertEqual(snapshot.at("a",[4,1])["current"],"x")
        self.assertEqual(snapshot.at("b",[1,1])["faces"],["face/b"])

    def test_alias_policy(self):
        v=data()
        h=compute(v)
        alt=compute(v,"LOCAL")
        self.assertEqual(m.at(h,"k",[2,1])["state"],"HELD")
        self.assertEqual(m.at(alt,"k",[2,1])["state"],"PRESENT")
        self.assertEqual(m.at(alt,"k",[1,3])["state"],"BEFORE")
        self.assertEqual(m.at(alt,"g",[111,3])["state"],"HELD")

    def test_strict_boundaries(self):
        h=compute()
        for unit,when,mode in (("x",[2,1],"AGREE"),("e",[1,False],"AGREE"),
                               ("g",[112,1],"NOTE"),("z",[1,1],"SCHEDULE"),
                               ("f",[1,3],"CHOOSE"),("b",[1,1],"EVERY")):
            with self.assertRaises(ValueError):
                m.at(h,unit,when,mode)

    def test_manifest_and_copy(self):
        v=data()
        before=deepcopy(v)
        h=compute(v)
        self.assertEqual(v,before)
        r=m.at(h,"a",[2,2])
        r["faces"].append("intruder")
        self.assertEqual(m.at(h,"a",[2,2])["faces"],["face/a"])
        v["proof"]=digest("other")
        with self.assertRaises(ValueError):
            m.compile_history(v,expected=digest(before))
        h["policy"]="LOCAL"
        with self.assertRaises(ValueError):
            m.at(h,"a",[2,2])

    def test_real_alias_not_a_new_arrival(self):
        for k,fields in (("a",dict(faces=["elsewhere"])),("x",dict(first=[2,1])),
                         ("f",dict(faces=["alias"])),("j",dict(faces=["face/j"]))):
            v=data()
            v["book"]["units"][k].update(fields)
            with self.subTest(k=k),self.assertRaises(ValueError):
                compute(v)

    def test_unmatched_row(self):
        for k in ("x","j"):
            v=data()
            v["book"]["units"]["proxy"]=v["book"]["units"].pop(k)
            with self.assertRaises(ValueError):
                compute(v)

    def test_service_withdrawal_disagreement(self):
        v=data()
        v["book"]["events"][0]["checks"]["x"]=[True,4,4]
        with self.assertRaises(ValueError):
            compute(v)
        v=data()
        v["exchange"]=exchange(False)
        with self.assertRaises(ValueError):
            compute(v)

    def test_service_time_disagreement(self):
        v=data()
        v["book"]["events"][0]["at"]=[6,1]
        with self.assertRaises(ValueError):
            compute(v)
        v=data()
        v["book"]["events"].pop(1)
        with self.assertRaises(ValueError):
            compute(v)

    def test_service_before_swap(self):
        v=data()
        v["book"]["events"].insert(0,wd("prior",2,"a"))
        with self.assertRaises(ValueError):
            compute(v)
        v=data()
        v["book"]["events"].insert(0,wd("ghost",4,"a"))
        with self.assertRaises(ValueError):
            compute(v)

    def test_not_on_a_conditional_marker(self):
        v=data()
        v["book"]["units"]["y"]=book_unit("y",3)
        with self.assertRaises(ValueError):
            compute(v)

    def test_unannounced_service(self):
        v=data()
        v["book"]["events"].append(wd("again",11,"x",["d"]))
        with self.assertRaises(ValueError):
            compute(v)

    def test_bad_replacement(self):
        for fields in (dict(stamp=[2,2]),dict(faces=["third"]),dict(side="AX")):
            v=data()
            v["muster"]["rows"]["x"].update(fields)
            with self.assertRaises(ValueError):
                compute(v)
        v=data()
        v["exchange"]["record"]["events"][0]["args"]=[[2,3]]
        with self.assertRaises(ValueError):
            compute(v)

    def test_no_excess_claim(self):
        v=data()
        v["muster"]["change"].pop("y")
        del v["muster"]["rows"]["y"]
        with self.assertRaises(ValueError):
            compute(v)

    def test_unique_ledger_ids(self):
        for key in ("k","face/k","begin","end","link"):
            v=data()
            v["book"]["units"]["b"]["group"]=key
            with self.subTest(key=key),self.assertRaises(ValueError):
                compute(v)
        for key in ("k","cw","begin","link","alternate"):
            v=data()
            v["book"]["events"][-1]["id"]=key
            v["changes"][0]["event"]=key
            with self.subTest(key=key),self.assertRaises(ValueError):
                compute(v)

    def test_group_cannot_impersonate_a_conditional_counter(self):
        for alias in ("a","b","y"):
            v=data()
            v["book"]["units"].pop(alias,None)
            v["book"]["units"]["j"]["group"]=alias
            out=wd("foreign",11,alias)
            out["checks"]={"j":[True,3,4]}
            back=dict(id="return",kind="return",at=[12,1],target=alias,exclude=[],add=[],
                      prior=["foreign"],checks={})
            v["book"]["events"].extend((out,back))
            with self.subTest(alias=alias),self.assertRaises(ValueError):
                compute(v)

    def test_schema(self):
        for fields in (dict(extra=False),dict(proof="absent"),dict(book=None),dict(exchange=None),
                       dict(changes=True),dict(muster={})):
            v=data()
            v.update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                compute(v)
