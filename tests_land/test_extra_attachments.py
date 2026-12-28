"""DT. A remote nominal assignment is different from a vacancy or an extra."""
from copy import deepcopy
import unittest

from land import extra_attachments as m
from land.kernel import digest


def option(total=2,brigades=0,only=None,**caps):
    return dict(total=total,brigades=brigades,only=only,limits=caps)


def period(start=1,stop=111,*options):
    return dict(start=start,stop=stop,options=list(options) or [option()])


def unit(k,level,role,attached=None,assigned=None,code=None):
    return dict(physical="p"+k,side="AX",at="town",level=level,role=role,shell=False,
                assigned=assigned,attached=attached,code=code)


def setup():
    u=dict(a=unit("a","division","head",code="big"),
           b=unit("b","brigade","head","a","a","small"),
           x=unit("x","battalion","gun","b","b"),
           y=unit("y","battalion","infantry","b"),
           z=unit("z","battalion","tank","a","b"))
    rules={"big":dict(side="AX",level="division",periods=[period()]),
           "small":dict(side="AX",level="brigade",periods=[period()])}
    return dict(units=u,rules=rules,at=[1,1],ratio=4,free=1,replacements=[],historical=[],proof=digest("x"))


def scope(v,*options):
    v["rules"]["big"]["periods"]=[period(1,111,*options)]


def audit(v):
    return m.audit(v,expected=digest(v))


def top(v):
    return audit(v)["reports"]["a"]


def companies(n):
    v=setup()
    for k in "yz":
        del v["units"][k]
    for i in range(n):
        k="u"+str(i)
        v["units"][k]=unit(k,"company","infantry","b")
    return v


def repl(v,k,host):
    site=digest(["slot",k,host])
    receipt=digest([v["proof"],v["at"],k,host,site,v["units"][k],v["units"][host]])
    v["replacements"].append([k,host,site,receipt])


class Extra(unittest.TestCase):
    def test_tree(self):
        r=audit(setup())
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r["reports"]["b"]["extras"],["y"])
        self.assertEqual(r["reports"]["a"]["extras"],["y","z"])
        self.assertEqual(r["reports"]["a"]["status"],"FIT")

    def test_attached_elsewhere(self):
        v=setup()
        v["units"]["z"].update(attached=None,at="port")
        self.assertEqual(top(v)["extras"],["y"])
        self.assertEqual(audit(v)["reports"]["b"]["extras"],["y"])

    def test_detaching_lower_host(self):
        v=setup()
        v["units"]["b"]["attached"]=None
        self.assertEqual(top(v)["extras"],["z"])
        self.assertEqual(audit(v)["reports"]["b"]["extras"],["y"])

    def test_replacement_excludes_subtree_but_not_local_test(self):
        v=setup()
        v["units"]["b"]["assigned"]=None
        self.assertEqual(top(v)["status"],"OVER")
        repl(v,"b","a")
        self.assertEqual(top(v)["extras"],["z"])
        self.assertEqual(audit(v)["reports"]["b"]["extras"],["y"])

    def test_replacement_cannot_be_remote_or_assigned(self):
        for child,host in (("x","b"),("b","a"),("z","b"),("x","a"),("a","a")):
            v=setup()
            repl(v,child,host)
            with self.assertRaises(ValueError):
                audit(v)

    def test_replacement_receipt(self):
        for data in ("absent","dupe","repeat","copy"):
            v=setup()
            repl(v,"y","b")
            if data=="absent":
                v["replacements"][0][-1]=None
            else:
                repl(v,"z","a")
                if data=="dupe":
                    v["replacements"][1][-1]=v["replacements"][0][-1]
                elif data=="repeat":
                    v["replacements"][1][:2]=["y","b"]
                else:
                    v["replacements"][1][-1]=v["proof"]
            with self.assertRaises(ValueError):
                audit(v)

    def test_total_boundary_with_companies(self):
        for total in range(4):
            for n in range(16):
                v=companies(n)
                scope(v,option(total))
                self.assertEqual(top(v)["status"],"FIT" if n<=total*4+1 else "OVER")

    def test_company_bonus_does_not_remove_restriction(self):
        v=companies(1)
        scope(v,option(0,infantry=0))
        self.assertEqual(top(v)["status"],"OVER")

    def test_two_type_readings_kept(self):
        v=companies(2)
        scope(v,option(1,infantry=1))
        r=top(v)
        self.assertEqual(r["status"],"DISPUTED")
        self.assertFalse(r["pieces"])
        self.assertTrue(r["equivalents"])
        self.assertEqual(r["extras"],["u0","u1"])

    def test_no_cross_option_pooling(self):
        v=setup()
        scope(v,option(2,infantry=1,tank=0),option(2,infantry=0,tank=1))
        self.assertEqual(top(v)["status"],"OVER")
        v["units"]["z"]["role"]="heavy"
        self.assertEqual(top(v)["status"],"FIT")

    def test_attached_brigade_is_separate(self):
        v=setup()
        v["units"]["b"]["assigned"]=None
        scope(v,option(1,1),option(6))
        self.assertEqual(top(v)["status"],"OVER")
        v["units"]["y"]["assigned"]="b"
        self.assertEqual(top(v)["status"],"FIT")

    def test_artillery_only(self):
        v=setup()
        scope(v,option(2,only="artillery"))
        v["units"]["z"]["role"]="artillery"
        v["units"]["y"]["role"]="gun"
        self.assertEqual(top(v)["status"],"OVER")
        v["units"]["y"]["role"]="artillery"
        self.assertEqual(top(v)["status"],"FIT")
        scope(v,option(2,gun=1))
        self.assertEqual(top(v)["status"],"OVER")

    def test_battalion_receives_individual_company(self):
        v=companies(2)
        v["units"]["x"]["code"]="lower"
        v["rules"]["lower"]=dict(level="battalion",side="AX",periods=[period(1,111,option(1))])
        for k in ("u0","u1"):
            v["units"][k]["attached"]="x"
        r=audit(v)["reports"]
        self.assertEqual(r["x"]["status"],"OVER")
        self.assertEqual(r["b"]["status"],"FIT")
        self.assertEqual(r["a"]["extras"],["u0","u1"])

    def test_single_counter_brigade_cannot_hide_units(self):
        v=setup()
        v["units"]["b"].update(code=None,role="single")
        with self.assertRaises(ValueError):
            audit(v)
        for k in "xyz":
            del v["units"][k]
        self.assertNotIn("b",audit(v)["reports"])
        v["units"]["b"]["code"]="small"
        with self.assertRaises(ValueError):
            audit(v)

    def test_no_battalion_vacancy_without_eligible_regular_slots(self):
        v=companies(1)
        v["units"]["u0"]["attached"]="x"
        repl(v,"u0","x")
        with self.assertRaises(ValueError):
            audit(v)

    def test_no_unverified_battalion_assignments(self):
        v=companies(2)
        v["units"]["x"]["code"]="lower"
        v["rules"]["lower"]=dict(level="battalion",side="AX",periods=[period(1,111,option(1))])
        for k in ("u0","u1"):
            v["units"][k].update(attached="x",assigned="x")
        with self.assertRaises(ValueError):
            audit(v)

    def test_order_of_arrival_proof_may_bind_company_to_battalion(self):
        v=companies(2)
        v["units"]["u0"].update(assigned="x",attached="x")
        v["units"]["u1"].update(attached="x")
        source=digest(["exception","x","u0"])
        proof=digest([v["proof"],v["at"],"u0","x",source,v["units"]["u0"],v["units"]["x"]])
        v["historical"]=[["u0","x",source,proof]]
        self.assertEqual(audit(v)["reports"]["x"]["extras"],["u1"])
        v["historical"]*=2
        with self.assertRaises(ValueError):
            audit(v)

    def test_no_orphan_waivers(self):
        v=setup()
        source=digest("claim")
        proof=digest([v["proof"],v["at"],"x","b",source,v["units"]["x"],v["units"]["b"]])
        v["historical"]=[["x","b",source,proof]]
        with self.assertRaises(ValueError):
            audit(v)

    def test_cannot_retarget_sealed_replacement(self):
        v=setup()
        repl(v,"z","a")
        v["replacements"][0][:2]=["y","b"]
        with self.assertRaises(ValueError):
            audit(v)

    def test_unrated_host_has_no_default(self):
        v=setup()
        v["units"]["b"]["code"]=None
        self.assertEqual(audit(v)["reports"]["b"]["status"],"NO_TABLE")

    def test_unknown_class_or_shell(self):
        for data in (dict(role=None),dict(shell=None),dict(shell=True)):
            v=setup()
            v["units"]["y"].update(data)
            self.assertEqual(top(v)["status"],"UNRATED")
        v=setup()
        v["units"]["x"]["shell"]=True
        self.assertEqual(top(v)["status"],"FIT")

    def test_specific_dates(self):
        v=setup()
        v["rules"]["big"]["periods"]=[period(1,3,option(1)),period(5,111,option(2))]
        for n,status in ((1,"OVER"),(3,"OVER"),(4,"NO_PERIOD"),(5,"FIT"),(111,"FIT")):
            for os in range(1,4):
                v["at"]=[n,os]
                self.assertEqual(top(v)["status"],status)

    def test_locality_and_rank(self):
        for key,delta in (("b",dict(side="CW")),("b",dict(assigned="z")),
                          ("b",dict(attached="y")),("y",dict(at="port")),
                          ("b",dict(code="big")),("a",dict(code="else"))):
            v=setup()
            v["units"][key].update(delta)
            with self.assertRaises(ValueError):
                audit(v)

    def test_bad_ledger(self):
        for delta in (dict(physical="pa"),dict(role="unknown"),dict(shell=0),
                      dict(assigned="a",role="head"),dict(level="company",code="small")):
            v=setup()
            v["units"]["x"].update(delta)
            with self.assertRaises(ValueError):
                audit(v)

    def test_boundary_data(self):
        for delta in (dict(free=-1),dict(ratio=True),dict(ratio=0),dict(at=[1,False]),
                      dict(at=[1,4]),dict(at=[0,1]),dict(at=[112,2]),dict(proof="unset")):
            v=setup()|delta
            with self.assertRaises(ValueError):
                audit(v)

    def test_bad_slots_even_when_inactive(self):
        for opt in (option(-1),option(True),option(1,-1),option(only="x"),option(unknown=1),
                    option(tank=-1),option(tank=True),dict(total=1),None):
            v=setup()
            v["rules"]["big"]["periods"]=[period(1,3),period(5,10,opt)]
            with self.assertRaises(ValueError):
                audit(v)

    def test_invalid_table(self):
        for ranges in ([],[period(0,1)],[period(1,3),period(3,111)],[period(2,1)],
                       [period(1,1),period(3,112)],[period(True,1)]):
            v=setup()
            v["rules"]["big"]["periods"]=ranges
            with self.assertRaises(ValueError):
                audit(v)

    def test_pinned_roster_not_modified(self):
        v=setup()
        pin=digest(v)
        r=audit(v)
        v2=deepcopy(v)
        v2["units"]=dict(reversed(v2["units"].items()))
        self.assertEqual(audit(v2),r)
        r["reports"]["a"]["extras"].clear()
        self.assertEqual(digest(v),pin)
        v["units"]["x"]["assigned"]=None
        with self.assertRaises(ValueError):
            m.audit(v,expected=pin)
