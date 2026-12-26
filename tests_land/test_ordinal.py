import unittest

from land import ordinal as o, service
from land.kernel import digest
from tests_land.test_bindings import issue
from tests_land.test_service import ok, row, unit


def sample():
    disputed = issue(uid="c",face="face/c",table="group",at=[1,1],side="CW",mention=None,
                     printed=[9,9,6,None,False],basis="CONFLICTING_ORDINAL",scheduled=[1,1])
    def member(label,n,parent="a"):
        return dict(code=label,ordinal=n,parent=parent,group="group",side="CW",
                    arm="infantry",size="battalion")
    lines = dict(b=member("RT",3),c=member("MX",9),e=member("MX",4,"d"))
    faces = {"face/e":member("MX",4,"d"),"face/c":member("MX",6),"face/b":member("RT",3)}
    return dict(issue=disputed,lines=lines,faces=faces,
                expected={"a":2,"d":1},times=[[1,1],[2,1],[3,1],[5,1]],excluding="d")


def book():
    units = dict(a=unit("a"),b=unit("b","a"),c=unit("c","a",hold=True),d=unit("d"),
                 e=unit("e","d"))
    events = [row("out",2,"a",checks=ok("a","b")),row("back",3,"a",prior=["out"]),
              row("again",5,exclude=["d"],checks=ok("a","b"))]
    return dict(units=units,proof="a"*64,events=events)


def project(src=None,v=None,checks=None):
    args = dict(census=sample() if src is None else src,book=book() if v is None else v)
    return o.project(args,expected=digest(args),facts=checks if checks is not None
                     else {"out":[True,3,4],"again":[True,4,4]})


class Ordinal(unittest.TestCase):
    def test_shared_dictionaries_are_equivalent_to_json(self):
        v = book()
        v["events"][2]["checks"] = v["events"][0]["checks"]
        self.assertEqual(project(v=v),project(v=book()))
        for case in ({"out":[True,2,4]}, {"out":[True,3,4],"again":[False,4,4]}):
            self.assertEqual(project(v=v,checks=case),project(v=book(),checks=case))

    def test_book_without_required_keys_is_rejected(self):
        for k in book():
            v = book()
            del v[k]
            with self.subTest(k=k),self.assertRaises(ValueError):
                project(v=v)

    def test_only_one_nonordinal_match_and_no_name_change(self):
        data = sample()
        proof = o.match(data)
        self.assertEqual(proof["pairs"],{k:"face/"+k for k in "bce"})
        self.assertEqual(proof["disputed"],"c")
        self.assertEqual(proof["strict"],"UNRESOLVED")
        self.assertFalse(proof["renamed"])
        self.assertEqual(data,sample())
        data["faces"] = dict(reversed(data["faces"].items()))
        self.assertEqual(o.match(data),proof)

    def test_missing_or_repeated_line_is_not_unique(self):
        for where in ("faces","lines"):
            src = sample()
            target = src[where]
            del target[next(iter(target))]
            with self.assertRaises(ValueError):
                o.match(src)
            src = sample()
            values = list(src[where].values())
            values[-1]["code"] = values[1]["code"]
            values[-1]["parent"] = values[1]["parent"]
            with self.assertRaises(ValueError):
                o.match(src)

    def test_declared_parent_counts_and_covered_set(self):
        for expected in ({"a":2},{"a":2,"d":True},{"a":2,"d":1,"other":1}):
            with self.assertRaises(ValueError):
                project(sample() | {"expected":expected})
        x = sample()
        del x["lines"]["e"],x["faces"]["face/e"]
        with self.assertRaises(ValueError):
            project(x)

    def test_side_arm_size_and_extra_conflicts_are_not_fuzzy(self):
        for k,v in (("side","AX"),("size","company"),("arm","tank"),("group","other"),
                    ("code","RT."),("ordinal",4),("ordinal",True),("parent","d")):
            q = sample()
            q["faces"]["face/b"][k] = v
            with self.subTest(field=k),self.assertRaises(ValueError):
                o.match(q)

    def test_scope_must_have_a_documented_number_conflict(self):
        for key,value in (("uid","b"),("physical",[]),("face","face/e"),("mention","x"),
                          ("basis","MISPRINT_FOOTNOTE"),("printed",[9,9,7,None,False]),
                          ("printed",[9,9,6,6,False])):
            p = sample()
            p["issue"][key] = value
            with self.subTest(field=key),self.assertRaises(ValueError):
                o.match(p)

    def test_projection_replaces_one_slot_without_duplicating_it(self):
        src,v = sample(),book()
        trial,proof = project(src,v)
        self.assertEqual(src,sample())
        self.assertEqual(v,book())
        proxy = proof["proxy"]
        self.assertEqual(set(trial["units"]),{"a","b","d","e",proxy})
        self.assertNotIn("face/c",sum([u["faces"] for u in trial["units"].values()],[]))
        self.assertNotEqual(trial["proof"],v["proof"])
        self.assertEqual([e["id"] for e in trial["events"]],["out","back","again"])
        first,back,last = service.opening(trial,expected=digest(trial))["plan"]
        self.assertIn(proxy,first["departed"])
        self.assertEqual(back["returned"][proxy],"out")
        self.assertIn(proxy,last["departed"])
        self.assertFalse(proof["activated"])

    def test_failed_first_exit_cannot_reappear(self):
        for facts in ([True,2,4],[False,4,4]):
            v,r = project(checks={"out":facts})
            s = service.opening(v,expected=digest(v))
            self.assertIn(r["proxy"],s["plan"][0]["lost"])
            for e in s["plan"][1:]:
                self.assertNotIn(r["proxy"],e["returned"])
                self.assertNotIn(r["proxy"],e["departed"])
            with self.assertRaises(ValueError):
                project(checks={"out":facts,"again":[True,4,4]})

    def test_changed_duty_set_or_dates_rejected(self):
        for source in (sample() | {"excluding":"a"},sample() | {"times":[[1,1],[2,2],[3,1],[5,1]]},
                       sample() | {"times":[[1,1],[2,1],[3,1],[3,1]]}):
            with self.assertRaises(ValueError):
                project(source)
        for key,value in (("first",[2,1]),("faces",["different"]),("parent","d"),("hold",False)):
            v = book()
            v["units"]["c"][key] = value
            with self.assertRaises(ValueError):
                project(v=v)

    def test_earlier_and_later_unrelated_losses_remain_unchanged(self):
        v = book()
        v["events"][0]["checks"]["b"] = [False,4,4]
        del v["events"][-1]["checks"]["b"]
        trial,proof = project(v=v)
        self.assertEqual(service.opening(trial,expected=digest(trial))["plan"][0]["lost"],["b"])

    def test_named_individual_or_additional_hold_cannot_be_erased(self):
        for e in (row("named",6,"c"),row("other",6,"a",checks=ok("a","b"))):
            v = book()
            v["events"].append(e)
            if e["target"] == "a":
                v["events"][-1]["checks"] = {}
            with self.assertRaises(ValueError):
                project(v=v)

    def test_spliced_service_and_untrusted_checks(self):
        args = dict(census=sample(),book=book())
        expected = digest(args)
        args["book"]["proof"] = "b"*64
        with self.assertRaises(ValueError):
            o.project(args,expected=expected,facts={})
        for check in ({},{"out":[True,2,0]},{"out":[True,3,4]},
                      {"out":[1,4,4],"again":[True,4,4]}):
            with self.assertRaises(ValueError):
                project(checks=check)
