"""DU. Preserve uncertainty without counting a subordinate twice."""
from copy import deepcopy
from itertools import product
import unittest

from land import opening_grades as m
from land.kernel import digest


def unit(k,grade,kind,assigned=None,attached=None,at="port",maximum=8,current=8,slots=None):
    return dict(grade=grade,level="brigade" if grade=="super" else grade,kind=kind,
                side="AX",physical="f"+k,at=at,assigned=assigned,attached=attached,
                maximum=maximum,current=current,slots=slots or [],holds=[])


def head(k,grade,slots,parent=None):
    return unit(k,grade,"hq",parent,parent,maximum=None,current=None,slots=slots)


def setup():
    units=dict(a=head("a","division",[3]),b=head("b","brigade",[3],"a"),
               c=head("c","super",[3],"a"),d=unit("d","brigade","single","a","a"))
    for parent in ("b","c"):
        for i in range(3):
            k=parent+str(i)
            units[k]=unit(k,"battalion","gun" if i==1 else "line",parent,parent)
    weights=dict(chart=[9,7,4,2,0],shell=[7,2,2,0,None],truck=[8,2],supply=[2,1])
    return dict(units=units,singles={"d":"fd"},weights=weights,proof=digest("verified"))


def report(v):
    return m.assess(v,expected=digest(v))


def grade(v,key):
    return report(v)["grades"][key]


class OpeningGrades(unittest.TestCase):
    def test_whole_roster(self):
        r=report(setup())
        self.assertEqual(r["pieces"],{"a":[9]})
        self.assertEqual(r["grades"]["a"]["bounds"],[3,3])
        self.assertEqual(r["grades"]["a"]["effective"],"division")
        self.assertEqual(r["grades"]["b"]["weights"],[4])
        self.assertEqual(r["grades"]["c"]["weights"],[7])
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")

    def test_line_and_gun_boundaries(self):
        for i in range(1,9):
            v=setup()
            for k,n in (("b0",4),("b1",2)):
                v["units"][k]["current"]=i
                r=grade(v,k)
                self.assertEqual(r["shell"],i<n)
                self.assertEqual(r["weights"],[0 if i<n else 2])

    def test_range_straddles_threshold(self):
        v=setup()
        v["units"]["b0"]["current"]=[3,5]
        r=report(v)
        self.assertIsNone(r["grades"]["b0"]["shell"])
        self.assertEqual(r["grades"]["b0"]["weights"],[0,2])
        self.assertFalse(r["grades"]["b"]["shell"])
        self.assertEqual(r["grades"]["b"]["bounds"],[2,3])
        self.assertEqual(r["uncertain"],["b0"])

    def test_several_possible_divisors(self):
        v=setup()
        v["units"]["b"]["slots"]=[3,5]
        self.assertIsNone(grade(v,"b")["shell"])
        self.assertEqual(grade(v,"b")["weights"],[2,4])
        self.assertFalse(grade(v,"a")["shell"])
        v["units"]["b"]["slots"]=[3,4]
        self.assertFalse(grade(v,"b")["shell"])

    def test_equal_half_division(self):
        v=setup()
        v["units"]["a"]["slots"]=[4]
        v["units"]["d"]["attached"]=None
        r=report(v)
        self.assertEqual(r["pieces"],{"a":[7],"d":[4]})
        self.assertTrue(r["grades"]["a"]["shell"])

    def test_unknown_nominal_complement(self):
        v=setup()
        for slots in ([],[0],[0,3]):
            v["units"]["a"]["slots"]=slots
            self.assertIsNone(grade(v,"a")["shell"])
            self.assertEqual(grade(v,"a")["weights"],[7,9])

    def test_extra_attached_member_counts_at_actual_parent(self):
        v=setup()
        v["units"]["b0"]["attached"]="c"
        v["units"]["b2"]["attached"]="a"
        r=report(v)["grades"]
        self.assertEqual(r["b"]["bounds"],[1,1])
        self.assertEqual(r["c"]["bounds"],[4,4])
        self.assertEqual(r["a"]["bounds"],[2,2])

    def test_no_body_no_stack(self):
        v=setup()
        for k in ("d","b0","b1","b2","c0","c1","c2"):
            v["units"][k]["attached"]=None
        r=report(v)
        self.assertEqual(r["pieces"]["a"],[0])
        self.assertEqual(r["grades"]["a"]["weights"],[0])
        self.assertFalse(r["grades"]["a"]["active"])
        self.assertEqual(r["grades"]["c"]["weights"],[0])
        self.assertEqual(len(r["pieces"]),8)

    def test_company_provides_body_not_battalion(self):
        v=setup()
        for k in ("b0","b1","b2"):
            v["units"][k]["attached"]=None
        v["units"]["tiny"]=unit("tiny","company","company",None,"b",maximum=None,current=None)
        r=report(v)["grades"]
        self.assertTrue(r["b"]["active"])
        self.assertEqual(r["b"]["weights"],[2])
        self.assertEqual(r["b"]["bounds"],[0,0])
        self.assertEqual(r["tiny"]["weights"],[0])

    def test_unconfirmed_single(self):
        v=setup()
        v["units"]["d"]["current"]=7
        for n in (7,None,[7,8]):
            v["units"]["d"]["current"]=n
            self.assertIsNone(grade(v,"d")["effective"])
            self.assertEqual(grade(v,"d")["weights"],[2,4])

    def test_two_member_exception_and_surplus(self):
        v=setup()
        v["units"]["b"]["slots"]=[2]
        v["units"]["b2"].update(assigned=None,attached=None)
        v["units"]["b1"]["current"]=1
        self.assertFalse(grade(v,"b")["shell"])
        v["units"]["b2"].update(attached="b",current=1)
        self.assertIsNone(grade(v,"b")["shell"])
        v["units"]["b1"]["current"]=2
        self.assertFalse(grade(v,"b")["shell"])

    def test_partial_subtree_holds_reach_only_its_piece(self):
        v=setup()
        v["units"]["c"].update(attached=None)
        v["units"]["c1"]["holds"]=["CODE"]
        v["units"]["b0"]["holds"]=["TRAINING"]
        r=report(v)
        self.assertEqual(r["pending"],{"a":["b0"],"c":["c1"]})
        self.assertEqual(r["uncertain"],[])

    def test_unknown_child_propagates_only_where_needed(self):
        v=setup()
        v["units"]["b0"]["current"]=None
        v["units"]["b1"]["current"]=1
        v["units"]["c"]["attached"]=None
        r=report(v)
        self.assertEqual(r["uncertain"],["a","b","b0"])
        self.assertEqual(r["pieces"],{"a":[7,9],"c":[7]})

    def test_unquantified_live_unit_has_at_least_one_point(self):
        for k,cut in (("b0",2),("b1",4)):
            for ceiling in range(1,cut+2):
                v=setup()
                v["units"][k].update(maximum=ceiling,current=None,holds=["STRENGTH"])
                r=report(v)
                self.assertIs(r["grades"][k]["shell"],False if ceiling<=cut else None)
                self.assertIn(k,r["pending"]["a"])

    def test_actual_strength_not_known(self):
        v=setup()
        v["units"]["b1"].update(maximum=None,current=None)
        self.assertIsNone(grade(v,"b1")["shell"])
        v["units"]["b1"]["current"]=2
        with self.assertRaises(ValueError):
            report(v)

    def test_unknown_empty_brigade_never_counts_as_effective(self):
        for slots in ([],[0],[0,3],[3]):
            v=setup()
            v["units"]["b"]["slots"]=slots
            for k in ("d","b0","b1","b2"):
                v["units"][k]["attached"]=None
            r=report(v)
            self.assertFalse(r["grades"]["b"]["active"])
            self.assertEqual(r["grades"]["a"]["bounds"],[1,1])
            self.assertEqual(r["pieces"]["a"],[7])

    def test_seal_covers_pending_and_representatives(self):
        a,b=setup(),setup()
        a["units"]["b0"]["attached"]=None
        b["units"]["b2"]["attached"]=None
        self.assertNotEqual(report(a)["seal"],report(b)["seal"])
        x=report(a)
        a["units"]["b1"]["holds"]=["REVIEW"]
        y=report(a)
        self.assertNotEqual(x["seal"],y["seal"])
        self.assertEqual(y["seal"],digest({k:v for k,v in y.items() if k!="seal"}))

    def test_nonpositive_and_over_ceiling_never_become_live(self):
        for strength in (0,-1,9,[2,9],[4,3],[0,1],[False,1],False,"N",[2],[]):
            v=setup()
            v["units"]["b0"]["current"]=strength
            with self.assertRaises(ValueError):
                report(v)

    def test_duplicate_face_or_mismatched_special(self):
        for k,physical in (("a","fb"),("d","new"),("c","fd")):
            v=setup()
            v["units"][k]["physical"]=physical
            with self.assertRaises(ValueError):
                report(v)
        v=setup()
        v["singles"]={"a":"fa"}
        with self.assertRaises(ValueError):
            report(v)

    def test_cannot_assign_to_abstracted_single(self):
        for attr in ("assigned","attached"):
            v=setup()
            v["units"]["b0"][attr]="d"
            with self.assertRaises(ValueError):
                report(v)

    def test_bad_hq(self):
        for delta in (dict(maximum=4),dict(current=2),dict(slots=[3,3]),dict(slots=[True]),
                      dict(slots=[-1]),dict(grade="super"),dict(kind="line")):
            v=setup()
            v["units"]["a"].update(delta)
            with self.assertRaises(ValueError):
                report(v)

    def test_bad_battalion(self):
        for delta in (dict(at="off"),dict(grade="super"),dict(kind="hq"),dict(holds=[None]),
                      dict(slots=[3]),dict(side="CW"),dict(maximum=False)):
            v=setup()
            v["units"]["b1"].update(delta)
            with self.assertRaises(ValueError):
                report(v)

    def test_weight_chart_not_trusted(self):
        v=setup()
        v["weights"]["shell"][1]=0
        with self.assertRaises(ValueError):
            report(v)

    def test_impossible_nominal_table(self):
        v=setup()
        v["units"]["a"]["slots"]=[2]
        with self.assertRaises(ValueError):
            report(v)

    def test_pin_snapshot_and_permutation(self):
        v=setup()
        original=deepcopy(v)
        r=report(v)
        v["units"]=dict(reversed(v["units"].items()))
        self.assertEqual(report(v),r)
        r["pieces"]["a"].clear()
        self.assertEqual(original,v)
        for field in ("units","proof","weights","singles"):
            with self.assertRaises(ValueError):
                m.assess(v|{field:None},expected=digest(v))

    def test_exhaustive_subtree_uncertainty(self):
        for values in product((1,8,None),repeat=3):
            v=setup()
            for i,n in enumerate(values):
                v["units"]["b"+str(i)]["current"]=n
            possible={sum(t)<2 for t in product(*([False,True] if x is None else [x==8]
                                                  for x in values))}
            self.assertEqual(grade(v,"b")["shell"],possible.pop() if len(possible)==1 else None)
