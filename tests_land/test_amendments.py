"""Synthetic amendment graph. No source records or archive locations."""
from copy import deepcopy
import unittest

from land.amendments import audit
from land.kernel import digest


def fixture():
    prior = [dict(id=k, priority=p, applied=not p, status=result, reviewed=k=="green",
                  prior=digest(k), strict="UNRESOLVED")
             for k,p,result in [("red",None,"APPLIED_PRIVATE"),
                                ("green",2,"SUPPORTED"), ("blue",1,"HOLD")]]
    reg = [row | dict(prior=digest(row), reviewed=row["id"]=="blue") for row in prior]
    dispositions = [dict(id=row["id"], priority=row["priority"], status=row["status"],
                         sha256=digest(row), population="PRIVATE_APPLIED" if row["applied"]
                         else "UNAPPROVED") for row in reg]
    fields = [dict(id="label", slot=digest("position"), link="red", target="marker",
                   before="first", value="second", proof=digest("evidence"), local_applied=True,
                   strict_approved=False)]
    proposals = [dict(id=digest(["page", "token"]), link="green", stage=10, approved=False,
                      applied=False, strict="UNRESOLVED", before="A", proposed="B", page="page",
                      field="token", page_hash=digest("page"), face=None, form="TOKEN_OR_LABEL")]
    rulings = [dict(id=row["id"], propagate=False, register_hash=digest(row),
                    slots=[], proposals=[], dependencies=[], versions=[]) for row in reg]
    rulings[0]["slots"].append(fields[0]["slot"])
    rulings[1]["proposals"].append(proposals[0]["id"])
    for i, stage in [(1,10),(2,11)]:
        rulings[i]["versions"] = [dict(stage=n, sha256=digest([i,n])) for n in (7,stage)]
    rulings[2]["dependencies"].append(dict(source="blue", target="green", required=True,
                                          reference=digest(reg[1]), reviewed_as="SUPPORTED",
                                          applied=False, propagate=False))
    return [reg,rulings,fields,proposals,deepcopy(reg),dispositions], prior


class AmendmentTests(unittest.TestCase):
    def test_closed_populations_and_order(self):
        data, prior = fixture()
        before = deepcopy(data)
        report = audit(*data, prior=prior)
        self.assertTrue(report["prior_checked"])
        self.assertEqual((report["references"],report["applied_fields"],report["unapproved"],
                          report["required"]), (3,1,2,1))
        self.assertEqual(data, before)
        self.assertFalse(audit(*data)["prior_checked"])
        self.assertEqual(report, audit(*(list(reversed(a)) for a in data),
                                       prior=prior, anchor=report["anchor"]))

    def test_duplicate_or_missing_in_every_set(self):
        for i in range(6):
            for duplicate in (False,True):
                data, prior = fixture()
                if duplicate:
                    data[i].append(deepcopy(data[i][0]))
                else:
                    data[i].pop()
                with self.assertRaises(ValueError):
                    audit(*data, prior=prior)

    def test_policy_and_link_tampering(self):
        for i,k,patch in [(0,0,dict(strict="ACTIVE")), (1,0,dict(propagate=True)),
                          (1,1,dict(versions=[])), (2,0,dict(strict_approved=True)),
                          (2,0,dict(value="first")), (3,0,dict(approved=True)),
                          (3,0,dict(applied=True)), (3,0,dict(field="forged")),
                          (4,2,dict(status="SUPPORTED")), (5,0,dict(population="OTHER_DISPOSITION"))]:
            data, prior = fixture()
            data[i][k].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                audit(*data, prior=prior)

    def test_dependencies_and_snapshot(self):
        for patch in [dict(propagate=True), dict(target="blue"), dict(applied=True),
                      dict(reference=digest("stale")),dict(reviewed_as="PENDING")]:
            data, prior = fixture()
            data[1][2]["dependencies"][0].update(patch)
            with self.assertRaises(ValueError):
                audit(*data, prior=prior)
        data, prior = fixture()
        anchor = audit(*data,prior=prior)["anchor"]
        data[1][2]["dependencies"].clear()
        with self.assertRaises(ValueError):
            audit(*data,prior=prior,anchor=anchor)
        prior[0]["reviewed"] = True
        with self.assertRaises(ValueError):
            audit(*data,prior=prior)

    def test_invalid_prior_even_after_link_rehash(self):
        for patch in (dict(reviewed="YES"), dict(priority=True), dict(prior="no"),
                      dict(status="PENDING", reviewed=True)):
            data, prior = fixture()
            prior[2].update(patch)
            for k in (0, 4):
                data[k][2]["prior"] = digest(prior[2])
            pin = digest(data[0][2])
            data[1][2]["register_hash"] = data[5][2]["sha256"] = pin
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                audit(*data, prior=prior)

    def test_reject_payload_in_place_of_field_or_form(self):
        for i, key in ((2, "value"), (2, "before"), (3, "form")):
            data, prior = fixture()
            data[i][0][key] = {"approved":True}
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit(*data, prior=prior)

    def test_hidden_approvals_and_missing_nested_fields(self):
        for idx, attr in [(2,"approved"), (3,"propagate"), (3,"strict_approved")]:
            data, prior = fixture()
            data[idx][0][attr] = True
            with self.assertRaises(ValueError):
                audit(*data, prior=prior)
        data, prior = fixture()
        del data[3][0]["face"]
        with self.assertRaises(ValueError):
            audit(*data, prior=prior)
