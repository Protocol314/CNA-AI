"""EB. Named formations and the individual rows that actually accompany them."""
import unittest

from land import group_arrivals as m
from land.kernel import digest


def unit(k,parent,at=None,side="AX"):
    return dict(face=k+"-counter",side=side,parent=parent,
                printed=at if at is not None else [2,1],hold=None)


def event(actor,at=None,mode="ALL",less=(),side="AX"):
    return dict(side=side,actor=actor,at=at if at is not None else [2,1],mode=mode,
                less=list(less))


def sample():
    return dict(proof=digest("evidence"),tables={"t":"AX"},
                cards={"a":unit("a","t"),"b":unit("b","t"),"c":unit("c","b")},
                events={"s":event("t")},overrides={})


def resolve(v):
    return m.resolve(v,expected=digest(v))


def at(v,k):
    return resolve(v)["entries"][k]["at"]


def defer():
    v=sample()
    v["events"]["s"]["at"]=[3,1]
    v["overrides"]["s"]=dict(before=[2,1],members=["a","b","c"],
                              readers=[digest("one"),digest("two")],contrast="separate",
                              source=["s","t","AX",[3,1]],proof=digest("exclusive"))
    return v


class Groups(unittest.TestCase):
    def test_entire_formation(self):
        r=resolve(sample())
        self.assertEqual(r["by_event"],{"s":["a","b","c"]})
        self.assertEqual(r["pending"],[])
        self.assertEqual(r["entries"]["c"]["basis"],"GROUP")
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")

    def test_less_excludes_subordinates(self):
        v=sample()
        v["events"]["s"]["less"]=["b"]
        p=resolve(v)
        self.assertEqual(p["pending"],["b","c"])
        self.assertEqual(p["entries"]["c"]["excluded"],["s"])
        self.assertEqual(p["entries"]["c"]["reason"],"EXCLUDED")

    def test_advance_party(self):
        v=sample()
        for k in "bc":
            v["cards"][k]["printed"]=[1,3]
        v["events"].update(s=event("t",less=["b"]),q=event("b",[1,3]))
        p=resolve(v)
        self.assertEqual(p["by_event"],{"s":["a"],"q":["b","c"]})
        self.assertEqual(p["entries"]["c"]["at"],[1,3])
        self.assertEqual(p["entries"]["c"]["excluded"],["s"])

    def test_hq_only_no_child(self):
        v=sample()
        v["events"]={"e":event("b",mode="ONLY")}
        self.assertEqual(resolve(v)["pending"],["a","c"])
        self.assertIsNone(at(v,"c"))

    def test_later_does_not_inherit(self):
        v=sample()
        v["cards"]["b"]["printed"]=[2,2]
        self.assertEqual(resolve(v)["entries"]["b"]["later"],["s"])
        self.assertIsNone(at(v,"b"))
        v["events"]["q"]=event("b",[2,2],mode="ONLY")
        self.assertEqual(at(v,"b"),[2,2])

    def test_unknown_does_not_inherit(self):
        v=sample()
        v["cards"]["a"]["hold"]="SWAP"
        self.assertIsNone(at(v,"a"))
        self.assertEqual(resolve(v)["entries"]["a"]["reason"],"SWAP")

    def test_duplicate_corroboration(self):
        v=sample()
        v["events"]["q"]=event("b")
        r=resolve(v)
        self.assertEqual(r["by_event"],{"s":["a"],"q":["b","c"]})
        self.assertEqual(r["entries"]["b"]["supports"],["q","s"])
        self.assertEqual(r["entries"]["c"]["supports"],["q","s"])
        self.assertEqual(r["entries"]["b"]["basis"],"NAMED")
        self.assertEqual(r["entries"]["c"]["basis"],"GROUP")

    def test_two_direct_records(self):
        v=sample()
        v["events"].update(q=event("b"),z=event("b"))
        self.assertEqual(resolve(v)["pending"],["b","c"])

    def test_unresolved_earlier(self):
        v=sample()
        v["cards"]["c"]["printed"]=[1,3]
        self.assertEqual(resolve(v)["entries"]["c"]["reason"],"EARLY")
        v["events"]["e"]=event("c",[1,3],mode="ONLY")
        self.assertEqual(at(v,"c"),[1,3])
        self.assertEqual(resolve(v)["by_event"]["s"],["a","b"])

    def test_named_mismatch(self):
        v=sample()
        v["events"]["x"]=event("c",[4,3],mode="ONLY")
        self.assertEqual(resolve(v)["entries"]["c"]["reason"],"NAMED_DATE")
        self.assertIsNone(at(v,"c"))

    def test_corroborated_rescheduling(self):
        v=defer()
        p=resolve(v)
        self.assertEqual(p["by_event"],{"s":["a","b","c"]})
        self.assertEqual(p["changed"],["a","b","c"])
        self.assertEqual(p["entries"]["b"]["printed"],[2,1])
        self.assertEqual(p["entries"]["b"]["at"],[3,1])
        v["overrides"]={}
        self.assertEqual(resolve(v)["pending"],["a","b","c"])

    def test_no_partial_redating(self):
        for args in (dict(members=["a"]),dict(before=[1,2]),dict(readers=[digest(1),digest(1)]),
                     dict(members=["a","a","b","c"]),dict(contrast="b"),dict(proof="")):
            v=defer()
            v["overrides"]["s"].update(args)
            with self.subTest(args=args),self.assertRaises(ValueError):
                resolve(v)

    def test_no_redating_mixed_scope(self):
        for kind in ("named","late","hold","less","earlier"):
            v=defer()
            if kind=="named":
                v["events"]["e"]=event("c",mode="ONLY")
            elif kind=="late":
                v["cards"]["b"]["printed"]=[4,3]
            elif kind=="hold":
                v["cards"]["a"]["hold"]="IDENTITY"
            elif kind=="less":
                v["events"]["s"]["less"]=["b"]
            else:
                v["events"]["s"]["at"]=[1,3]
            with self.subTest(kind=kind),self.assertRaises(ValueError):
                resolve(v)

    def test_invalid_scope(self):
        for bad in (event("t",mode="ONLY"),event("b",less=["a"]),event("c",less=["c"]),
                    event("t",less=["a","a"]),event("b",mode="ONLY",less=["c"]),
                    event("x"),event("t",side="CW"),event("t",[2,True]),
                    event("t",[1,1]),event("t",[112,1]),event("t",mode="RETURN")):
            v=sample()
            v["events"]["s"]=bad
            with self.subTest(e=bad),self.assertRaises(ValueError):
                resolve(v)

    def test_hierarchy(self):
        for bad in (dict(parent="b"),dict(parent="c"),dict(parent="u"),dict(side="CW"),
                    dict(printed=[True,2]),dict(hold=True),dict(face="a-counter")):
            v=sample()
            v["cards"]["b"].update(bad)
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                resolve(v)

    def test_equal_slot_does_not_permit_foreign_card(self):
        v=sample()
        v["tables"]["u"]="AX"
        v["cards"]["d"]=unit("d","u")
        self.assertEqual(resolve(v)["pending"],["d"])
        v["events"]["s"]["less"]=["d"]
        with self.assertRaises(ValueError):
            resolve(v)

    def test_exclusion_and_independent_dates(self):
        # Exhaust event order, exclusion closure and the separate arrival of a child.
        for less in ([],["a"],["b"],["c"],["a","b"]):
            for only in (True,False):
                for slot in ([1,3],[2,1],[3,2]):
                    v=sample()
                    v["events"]["s"]["less"]=less
                    v["events"]["q"]=event("b",at=slot,mode="ONLY" if only else "ALL")
                    v["cards"]["b"]["printed"]=slot
                    if not only:
                        v["cards"]["c"]["printed"]=slot
                    r=resolve(v)
                    self.assertEqual(r["entries"]["b"]["at"],slot)
                    self.assertEqual(r["entries"]["a"]["at"],None if "a" in less else [2,1])
                    c=(None if {"b","c"}&set(less) else [2,1]) if only else slot
                    if not only and slot==[2,1] and "c" in less and "b" not in less:
                        c=None
                    self.assertEqual(r["entries"]["c"]["at"],c)
                    paid=sum(r["by_event"].values(),[])
                    self.assertEqual(sorted(paid+r["pending"]),list("abc"))

    def test_no_retarget(self):
        v=defer()
        v["events"]["s"]["at"]=[111,3]
        with self.assertRaises(ValueError):
            resolve(v)
        v=defer()
        v["events"]["q"]=v["events"].pop("s")
        v["overrides"]["q"]=v["overrides"].pop("s")
        with self.assertRaises(ValueError):
            resolve(v)

    def test_no_reused_authority(self):
        v=defer()
        v["tables"]["u"]="CW"
        v["cards"].update(j=unit("j","u",side="CW"),k=unit("k","u",side="CW"))
        v["events"]["q"]=event("u",at=[3,1],side="CW")
        v["overrides"]["q"]=v["overrides"]["s"]|dict(
            members=["j","k"],source=["q","u","CW",[3,1]],contrast="another")
        with self.assertRaises(ValueError):
            resolve(v)

    def test_lower_exclusion(self):
        v=sample()
        v["events"]["q"]=event("b",less=["c"])
        self.assertEqual(resolve(v)["entries"]["c"]["reason"],"SCOPE")
        self.assertIsNone(at(v,"c"))
        v["events"]["z"]=event("c",mode="ONLY")
        self.assertEqual(resolve(v)["by_event"]["z"],["c"])

    def test_reorder(self):
        v=sample()
        v["events"]["q"]=event("b")
        r=resolve(v)
        for t in ("cards","events"):
            v[t]=dict(reversed(v[t].items()))
        self.assertEqual(resolve(v),r)

    def test_no_output_shared_dates(self):
        v=sample()
        v["cards"]["b"]["printed"]=v["events"]["s"]["at"]
        pin=digest(v)
        p=resolve(v)
        self.assertEqual(p.pop("seal"),digest(p))
        b=p["entries"]["b"]
        b["at"][1]=2
        self.assertEqual(p["entries"]["a"]["at"],[2,1])
        self.assertEqual(b["printed"],[2,1])
        self.assertEqual(digest(v),pin)
        v["cards"]["b"]["face"]="other"
        with self.assertRaises(ValueError):
            m.resolve(v,expected=pin)
