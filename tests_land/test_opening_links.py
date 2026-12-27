"""DR. Independent assignments, deployments and represented subtrees."""
from copy import deepcopy
import unittest

from land import opening_links as m
from land.kernel import digest


def unit(k,level,at="west",hq=False):
    return dict(level=level,at=at,physical="p"+k,side="CW",hq=hq,origin="s"+k,
                holds=[],part=None,aliases=[])


def setup():
    people=dict(a=unit("a","division",hq=True),b=unit("b","brigade",hq=True),
                c=unit("c","battalion"),d=unit("d","battalion","port"),
                e=unit("e","company"),f=unit("f","brigade","port",True))
    rows={k:["s"+k,{"b":"a","c":"b","d":"b","e":"a"}.get(k)]
          for k in people}
    return dict(people=people,readers=[digest("alpha"),digest("beta")],
                first=rows,second=deepcopy(rows),direct={},detached=[],proof=digest(people))


def project(v):
    return m.project(v,expected=digest(v))


def assign(v,k,p):
    v["first"][k][1]=v["second"][k][1]=p


def direct(v,k,parent,alias=None):
    v["direct"][k]=[parent,alias]
    if alias:
        v["people"][k]["aliases"].append(alias)


class Opening(unittest.TestCase):
    def test_nested_snapshot(self):
        r=project(setup())
        self.assertEqual(r["groups"],{"a":["a","b","c","e"],"d":["d"],"f":["f"]})
        self.assertEqual(r["roots"]["c"],"a")
        self.assertEqual(r["units"]["d"]["assigned"],"b")
        self.assertIsNone(r["units"]["d"]["attached"])
        self.assertEqual(r["counts"],dict(assigned=4,attached=3,remote=1,other=0,detached=0))

    def test_parent_at_another_hex(self):
        v=setup()
        direct(v,"d","f","secondary")
        r=project(v)
        self.assertEqual((r["units"]["d"]["assigned"],r["roots"]["d"]),("b","f"))
        self.assertEqual(r["counts"]["other"],1)
        self.assertEqual(sum(map(len,r["groups"].values())),6)
        self.assertNotIn("secondary",r["units"])

    def test_detachment_overrides_colocation(self):
        v=setup()
        v["detached"]=["b"]
        r=project(v)
        self.assertEqual(r["roots"]["c"],"b")
        self.assertEqual(r["counts"]["detached"],1)
        self.assertEqual(r["units"]["b"]["assigned"],"a")

    def test_prior_unknown_kept_separately_from_tree(self):
        v=setup()
        v["people"]["c"]["holds"]=["DATE"]
        r=project(v)
        self.assertEqual(r["pending"],["a"])
        self.assertIn("c",r["groups"]["a"])

    def test_with_and_without_assignment(self):
        v=setup()
        v["second"]["c"][1]="a"
        r=project(v)
        self.assertEqual(r["uncertain"],["c"])
        self.assertEqual(r["roots"]["c"],"c")
        self.assertIsNone(r["units"]["c"]["assigned"])
        self.assertEqual(r["pending"],["a","c"])

    def test_prior_trees_touched_by_uncertain_parent(self):
        v=setup()
        v["second"]["d"][1]="f"
        r=project(v)
        self.assertEqual(r["pending"],["a","d","f"])

    def test_unread_assignment_does_not_erase_explicit_attachment(self):
        v=setup()
        v["second"]["d"][1]=None
        direct(v,"d","f")
        r=project(v)
        self.assertEqual(r["roots"]["d"],"f")
        self.assertEqual(r["pending"],["a","f"])

    def test_nonland_special_no_tree(self):
        v=setup()
        v["people"]["d"]["level"]=None
        assign(v,"d",None)
        r=project(v)
        self.assertNotIn("d",r["roots"])
        self.assertEqual(r["excluded"],["d"])

    def test_unquantified_company_not_a_second_copy(self):
        v=setup()
        v["people"]["c"]["part"]=dict(host="f",at="port",companies=1,total=7,points=None)
        r=project(v)
        self.assertEqual(r["pending"],["a","f"])
        self.assertEqual(len(r["units"]),6)
        self.assertEqual(r["parts"]["c"]["total"],7)
        self.assertEqual(r["groups"]["f"],["f"])

    def test_can_split_for_accounting_with_quantity(self):
        v=setup()
        v["people"]["c"]["part"]=dict(host="f",at="port",companies=1,total=7,points=3)
        r=project(v)
        self.assertEqual(r["parts"]["c"]["remaining"],4)
        self.assertEqual(r["pending"],["a","f"])
        self.assertFalse(r["activated"])

    def test_explicit_detach_survives_two_local_nominal_options(self):
        v=setup()
        v["second"]["c"][1]="a"
        v["detached"]=["c"]
        result=project(v)
        self.assertEqual(result["pending"],["a","c"])
        self.assertEqual(result["roots"]["c"],"c")
        v["second"]["c"][1]="f"
        with self.assertRaises(ValueError):
            project(v)

    def test_excluded_review_trail(self):
        v=setup()
        v["people"]["d"].update(level=None,holds=["IDENTITY"])
        assign(v,"d",None)
        self.assertEqual(project(v)["omitted"]["d"]["holds"],["IDENTITY"])

    def test_no_multiple_company_conversion(self):
        v=setup()
        v["people"]["c"]["part"]=dict(host="f",at="port",companies=2,total=7,points=3)
        with self.assertRaises(ValueError):
            project(v)

    def test_split_locality_and_arithmetic(self):
        for delta in (dict(host="b"),dict(companies=0),dict(points=0),dict(points=True),
                      dict(total=3,points=4),dict(points=7),dict(at="west"),dict(host="d")):
            v=setup()
            v["people"]["c"]["part"]=dict(host="f",at="port",companies=1,total=7,points=1)|delta
            with self.assertRaises(ValueError):
                project(v)

    def test_cross_hex_direct_attachment_is_rejected(self):
        v=setup()
        direct(v,"c","f")
        with self.assertRaises(ValueError):
            project(v)

    def test_nominal_parent_must_be_higher_and_real(self):
        for dst in ("c","e","other","d","b"):
            v=setup()
            assign(v,"b",dst)
            with self.assertRaises(ValueError):
                project(v)

    def test_cannot_inject_one_invalid_nominal_parent(self):
        v=setup()
        v["first"]["b"][1]="c"
        with self.assertRaises(ValueError):
            project(v)

    def test_single_counter_cannot_host(self):
        v=setup()
        v["people"]["b"]["hq"]=False
        with self.assertRaises(ValueError):
            project(v)

    def test_side_and_colocation(self):
        v=setup()
        v["people"]["a"]["side"]="AX"
        with self.assertRaises(ValueError):
            project(v)

    def test_cover_exact_and_order_independent(self):
        for k in ("first","second"):
            v=setup()
            del v[k]["a"]
            with self.assertRaises(ValueError):
                project(v)
        v=setup()
        v["first"]=dict(reversed(v["first"].items()))
        self.assertEqual(project(v),project(setup()))

    def test_proof_and_reader_identity(self):
        for change in ("reader","alias","place"):
            v=setup()
            if change=="reader":
                v["readers"][0]=v["readers"][1]
            if change=="alias":
                v["second"]["c"]=v["first"]["c"]
            if change=="place":
                v["first"]["b"][0]="sa"
            with self.assertRaises(ValueError):
                project(v)

    def test_single_writer_contract(self):
        v=setup()
        pin=digest(v)
        r=project(v)
        r["units"]["b"]["at"]="elsewhere"
        self.assertEqual(digest(v),pin)
        self.assertEqual(r["strict"],"UNRESOLVED")
        v["people"]["c"]["at"]="port"
        with self.assertRaises(ValueError):
            m.project(v,expected=pin)

    def test_physical_collision(self):
        v=setup()
        v["people"]["c"]["physical"]="pa"
        with self.assertRaises(ValueError):
            project(v)

    def test_invalid_alias_does_not_become_new_reference(self):
        for alias in ("sa","sc","swapped","dangling"):
            v=setup()
            direct(v,"d","f",alias)
            if alias=="swapped":
                v["people"]["b"]["aliases"]=v["people"]["d"]["aliases"]
            if alias=="dangling":
                del v["direct"]["d"]
            with self.assertRaises(ValueError):
                project(v)

    def test_opposed_or_duplicate_explicit_orders(self):
        for flags in (["c","c"],["x"],["d"]):
            v=setup()
            v["detached"]=flags
            direct(v,"d","f")
            with self.assertRaises(ValueError):
                project(v)
