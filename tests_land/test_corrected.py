"""CG. A toy overlap deliberately outside the published correction coordinates."""
from copy import deepcopy
import unittest

from land import engine,corrected as cg,redirect
from land.kernel import digest
from tests_land.test_assault_balance import setup,terms,run,count
from tests_land.test_fallback import reload
from tests_land.test_redirect import finish,unarmored


def sample(v=None,column=1):
    if v is None:
        v = unarmored()
    t = v["tables"]["close"]
    row = t["columns"][0] | dict(attack=[26,66],defend=[26,66],capt_a=[9],capt_d=[5],
                                 engage=[9],retreat=[[5],[],[]])
    t.update(columns=[row | dict(lo=lo,hi=hi) for lo,hi in
                      [(None,-1)]+[(n,n) for n in range(column+1)]+[(column+1,None)]],loss=[30,10],
             correction=dict(column=column,loss=10,printed=21,corrected=31,id="SEP-034-1"))
    name = "defend/"+str(column)
    raw = dict(faces=6,proof=digest("synthetic"),rows={name:[[11,26,30],[21,66,10]]},
               fix=dict(id="SEP-034-1",row=name,before=[21,66,10],after=[31,66,10]))
    cert = dict(edition=raw,table=digest(t),status="APPLIED_PRIVATE",strict=False)
    return v,cert


def make(data=None,*,profile="LOCAL",seed=5):
    v,cert = data or sample()
    r = terms()
    baseline = redirect.opening(v,rules=r,mode="ACTUAL",ratio=[1,2],proof=digest([r,[1,2]]))
    start = cg.opening(baseline,cert=cert,expected=digest(cert),profile=profile)
    return engine.Engine(cg.name,start,seed)


class Corrected(unittest.TestCase):
    def test_pinned_column_after_declined_or_accepted_transfer(self):
        for n in (0,1):
            v = unarmored()
            v["tables"]["barrage"] = setup(pin=True)["tables"]["barrage"]
            h = finish(run(make(sample(v,3+n),seed=0),fire=["AX"]),n)
            self.assertEqual(h.state["report"]["case"],"ALL_PINNED")
            self.assertEqual(h.state["report"]["diff"]["raw_a"],12+n*8)
            self.assertEqual(h.state["application"]["dice"],[2,3,2,3])
            self.assertEqual(count(h),6)
            self.assertEqual(h.state,reload(h).state)

    def test_unbounded_zero_and_duplicate_retreat_rejected_at_setup(self):
        for problem in ("zero","overlap","repeated"):
            v,c = sample()
            t = v["tables"]["close"]
            if problem == "zero":
                del t["columns"][1]
                t["columns"][0]["hi"] = 0
            else:
                t["columns"][2]["retreat"] = ([[5],[5],[]] if problem == "overlap"
                                                else [[5,5],[],[]])
            c["table"] = digest(t)
            with self.subTest(problem=problem),self.assertRaises(ValueError):
                make((v,c))

    def test_pair_and_sum_preserved(self):
        p = finish(run(make(profile="PRINTED")))
        q = finish(run(make()))
        self.assertEqual(p.state["reason"],"UNRESOLVED_CRT_OVERLAP")
        self.assertEqual(p.state["prior"],q.state["prior"])
        self.assertEqual(q.state["phase"],"DONE")
        self.assertEqual(p.record()["cursor"],q.record()["cursor"])
        self.assertEqual(count(p),4)
        self.assertEqual(q.state["application"]["dice"],[5,4,2,3])
        result = q.state["report"]["result"]
        self.assertEqual(result,dict(loss_a=10,loss_d=30,capt_a=True,capt_d=True,
                                     engaged=False,retreat=1))
        self.assertEqual(result,q.observe("CW")["result"])
        self.assertEqual(q.state,reload(q).state)
        self.assertFalse(q.disposition().strict)

    def test_no_replacement_roll_or_new_command(self):
        h = finish(run(make()))
        old = h.checkpoint()
        self.assertFalse(h.candidates("AX"))
        with self.assertRaises(ValueError):
            h.submit("repeat",h.version,"CW","APPLY",[])
        self.assertEqual(old,h.checkpoint())
        with self.assertRaises(ValueError):
            engine.Engine(cg.name,h.state,7)

    def test_normal_two_sided_fire_uses_the_same_certificate(self):
        h = run(make(sample(setup(0),0)))
        self.assertEqual(count(h),8)
        self.assertEqual(h.state["application"]["dice"],[6,3,2,3])
        self.assertEqual(h.state["report"]["diff"]["raw_a"],12)
        self.assertEqual(h.state["report"]["diff"]["raw_d"],12)
        self.assertEqual(h.state["report"]["result"]["loss_d"],30)
        self.assertEqual(h.state,reload(h).state)

    def test_pinned_exception_recovers_its_own_column(self):
        v = setup(0,pin=True)
        del v["units"]["CWt"]
        h = run(make(sample(v,3),seed=0),{"AXt":[0,3]},fire=["AX"])
        self.assertEqual(count(h),6)
        self.assertEqual(h.state["application"]["dice"],[2,3,2,3])
        self.assertEqual(h.state["report"]["case"],"ALL_PINNED")
        self.assertEqual(h.state["report"]["diff"]["raw_d"],0)
        self.assertEqual(h.state,reload(h).state)

    def test_skip_nonoverlapping_roll(self):
        h = finish(run(make(seed=19)))
        self.assertEqual(h.state["phase"],"DONE")
        self.assertFalse(h.state["application"])
        self.assertEqual(h.state["report"],h.state["prior"]["report"])
        self.assertEqual(count(h),4)
        self.assertEqual(h.state,reload(h).state)

    def test_unrelated_gap_survives_even_with_valid_authority(self):
        v,cert = sample(setup(0))
        t = v["tables"]["close"]
        t["gaps"] = [[0,"defend",21,26]]
        cert["table"] = digest(t)
        h = run(make((v,cert)))
        self.assertEqual(h.state["reason"],"UNRESOLVED_CRT_GAP")
        self.assertFalse(h.state["application"])
        self.assertEqual(count(h),8)
        self.assertEqual(h.state,reload(h).state)

    def test_grid_precisely_one_row(self):
        v,c = sample()
        data = cg.verify(v["tables"]["close"],c,expected=digest(c))
        self.assertEqual(data["changed"],[["defend/1",x] for x in range(21,27)])
        self.assertFalse(data["local"]["overlap"])
        self.assertFalse(data["approved"])

    def test_do_not_promote_an_unapplied_entry(self):
        for key,value in (("strict",True),("strict",0),("status","SPLIT"),
                          ("status","HOLD"),("table",digest("another"))):
            v,c = sample()
            c[key] = value
            with self.assertRaises(ValueError):
                make((v,c))
        with self.assertRaises(ValueError):
            make(profile="STRICT")

    def test_corrupt_interval_prior_upper_bound_or_column(self):
        for field in ("id","row","start","end","column","rate","other","hole","twice"):
            v,c = sample()
            t = v["tables"]["close"]
            d = c["edition"]
            f = d["fix"]
            if field == "id":
                f["id"] = "unapproved"
            elif field == "row":
                f["row"] = "attack/1"
            elif field == "start":
                f["after"][0] = 32
            elif field == "end":
                f["after"][1] = 65
            elif field == "column":
                t["correction"]["column"] = 0
            elif field == "rate":
                t["columns"][2]["defend"] = [25,66]
            elif field == "other":
                d["rows"]["defend/2"] = [[11,66,10]]
            elif field == "hole":
                t["gaps"] = [[1,"defend",24,24]]
            else:
                d["rows"]["defend/1"][1] = f["after"]
            c["table"] = digest(t)
            with self.subTest(field=field),self.assertRaises(ValueError):
                make((v,c))

    def test_do_not_leak_approval_or_rejected_dice(self):
        h = finish(run(make()))
        for side in ("AX","CW"):
            self.assertFalse({"application","dice","cert","prior","report"} & h.observe(side).keys())
            self.assertEqual(h.observe(side)["phase"],"DONE")
        before = h.checkpoint()
        before["record"]["events"][-1]["draws"][-1]["raw"] += 1
        with self.assertRaises(ValueError):
            engine.restore(before,expected=digest(before))

    def test_state_copy_and_source_are_checked(self):
        h = finish(run(make()))
        for key in ("report","application","seal","profile","reason","expected"):
            s = h.state
            s[key] = {} if type(s[key]) is dict else "stale"
            with self.subTest(k=key),self.assertRaises(ValueError):
                cg.validate(s)
        v,c = sample()
        copy = deepcopy(c)
        c["edition"]["rows"]["defend/1"][0][2] = 31
        with self.assertRaises(ValueError):
            cg.verify(v["tables"]["close"],c,expected=digest(copy))
