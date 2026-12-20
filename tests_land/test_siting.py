"""Invented formations and terrain. No archived locations or names."""
from copy import deepcopy
import unittest

from land import siting
from land.kernel import digest


def fixture():
    def row(sites, **parts):
        return dict(side="CW",sites=sites,direct=[],groups=[],special=[],attached=[],
                    excluded=[],people=[]) | parts

    rows = {"camp":row(["C0101"],direct=["base"],excluded=["guest"],people=["base"]),
            "motor":row(["D0102"],groups=["armor"],attached=["guest"]),
            "port":row(["C0606"],special=["garrison"]),
            "choice":row(["D0607","D0608"],direct=["lead"],people=["lead"])}
    def person(uid, **kw):
        return dict(side="CW",physical="p"+uid,table="group",oa="o"+uid,activated=False,
                    attachments=[],exclusions=[],rows=[],sites=[]) | kw

    people = {k:person(k) for k in ("base","lead","guest","line","split","guns","err","child")}
    people["base"].update(rows=["camp"],sites=["C0101"])
    people["lead"].update(rows=["choice"],sites=rows["choice"]["sites"].copy())
    people["guest"].update(attachments=["motor"],exclusions=["camp"])
    links = {k:dict(kind=role,row=r,host=p,part=part) for k,role,r,p,part in [
        ("guest","ATTACHED","motor","armor",None),("line","MEMBER","camp","base",None),
        ("split","SPLIT","camp","base","motor"),("guns","GARRISON","port","garrison",None),
        ("err","CORRECTION","port","garrison",None),("child","MEMBER","choice","lead",None)]}
    correction = dict(row="port",printed="C0606",mapped="A0606")
    return dict(roster=dict(people=people,rows=rows,strict="UNRESOLVED",approved=False),links=links,
                exceptions={"err":"garrison"},surface={"C0606":"HOLD","A0606":"COAST"},cities=["A0606"],
                corrections=[correction])


def bind(v):
    return siting.resolve(v,expected=digest(v))


class Opening(unittest.TestCase):
    def test_every_undated_link_has_one_primary_position(self):
        v = fixture()
        original = deepcopy(v)
        state = bind(v)
        self.assertEqual(set(state["units"]),set(v["roster"]["people"]))
        self.assertEqual(sum(map(len,state["rows"].values())),8)
        self.assertEqual(state["units"]["guest"]["primary"],["D0102"])
        self.assertNotIn("guest",state["rows"]["camp"])
        self.assertEqual(state["units"]["err"]["role"],"CORRECTION")
        self.assertEqual(v,original)
        self.assertFalse(state["activated"])
        self.assertEqual(state["strict"],"UNRESOLVED")

    def test_part_is_not_a_second_whole_or_a_target_choice(self):
        r = bind(fixture())
        u = r["units"]["split"]
        self.assertEqual(u["primary"],["C0101"])
        self.assertEqual(u["detached"],["D0102"])
        self.assertEqual(u["mode"],"SPLIT")
        self.assertNotIn("split",r["rows"]["motor"])
        self.assertEqual(r["units"]["child"]["mode"],"CHOICE")
        self.assertEqual(r["units"]["child"]["primary"],["D0607","D0608"])
        self.assertEqual(r["units"]["line"]["mode"],"SINGLE")

    def test_one_sheet_correction_preserves_original(self):
        v = fixture()
        r = bind(v)
        for k in ("err","guns"):
            self.assertEqual(r["units"][k]["primary"],["A0606"])
            self.assertEqual(r["units"][k]["printed"],["C0606"])
        self.assertEqual(v["surface"],{"C0606":"HOLD","A0606":"COAST"})

    def test_order_independent_and_no_shared_state(self):
        value = fixture()
        state = bind(value)
        value["links"] = dict(reversed(list(value["links"].items())))
        self.assertEqual(state,bind(value))
        state["units"]["guns"]["primary"].clear()
        self.assertEqual(state["units"]["err"]["primary"],["A0606"])
        self.assertEqual(bind(value)["units"]["guns"]["primary"],["A0606"])

    def test_digest_pins_all_inputs(self):
        v = fixture()
        pin = digest(v)
        for field in v:
            with self.subTest(field=field),self.assertRaises(ValueError):
                siting.resolve(v | {field:None},expected=pin)

    def test_unconfirmed_or_overbroad_correction(self):
        for change in (dict(printed="D0606"),dict(mapped="A0607"),dict(mapped="C0606"),
                       dict(row="choice"),dict(approved=True)):
            v = fixture()
            v["corrections"][0].update(change)
            with self.assertRaises(ValueError):
                bind(v)
        for key,value in (("cities",[]),("surface",{}),("surface",{"C0606":"HOLD"}),
                          ("surface",{"C0606":"HOLD","A0606":"UNKNOWN"})):
            with self.assertRaises(ValueError):
                bind(fixture() | {key:value})

    def test_unreviewed_row_keeps_its_hold(self):
        state = bind(fixture() | {"corrections":[]})
        self.assertEqual(state["units"]["err"]["mode"],"HOLD")
        self.assertEqual(state["units"]["err"]["printed"],["C0606"])

    def test_schema_does_not_substitute_a_string_for_a_list(self):
        for field in ("people","direct","groups","special","attached","excluded"):
            v = fixture()
            v["roster"]["rows"]["camp"][field] = "a"
            with self.assertRaises(ValueError):
                bind(v)

    def test_new_attachment_cannot_override_prior_silently(self):
        v = fixture()
        v["roster"]["rows"]["motor"]["attached"].append("base")
        v["roster"]["people"]["base"].update(attachments=["motor"])
        with self.assertRaises(ValueError):
            bind(v)

    def test_prior_review_notes_are_retained(self):
        v = fixture()
        v["roster"]["people"]["base"]["hold"] = ["REVIEW","D06"]
        self.assertEqual(bind(v)["units"]["base"]["source_holds"],["D06","REVIEW"])

    def test_no_rebinding_or_unsplitting_under_external_commitment(self):
        for k,change in (("split",dict(kind="MEMBER",part=None)),
                         ("line",dict(host="lead",row="choice"))):
            v = fixture()
            external = digest(v)
            v["links"][k].update(change)
            with self.assertRaisesRegex(ValueError,"BH_MANIFEST"):
                siting.resolve(v,expected=external)

    def test_inventory_and_ownership_tampering(self):
        for change in (dict(side="AX"),dict(physical="pbase"),dict(activated=True),
                       dict(table="other"),dict(oa="olead"),dict(exclusions=["camp"])):
            v = fixture()
            v["roster"]["people"]["line"].update(change)
            with self.assertRaises(ValueError):
                bind(v)

    def test_forbidden_implicit_inheritance(self):
        for change in (dict(host="line"),dict(row="port"),dict(part="motor"),
                       dict(host="armor"),dict(kind="UNKNOWN"),dict(approved=True)):
            v = fixture()
            v["links"]["line"].update(change)
            with self.assertRaises(ValueError):
                bind(v)

    def test_no_bypass_of_detachment_or_assignment(self):
        for name,changes in (("guest",dict(row="camp")),("guest",dict(host="other")),
                             ("split",dict(part="camp")),("split",dict(part=None)),
                             ("guns",dict(host="base")),("err",dict(kind="GARRISON"))):
            v = fixture()
            v["links"][name].update(changes)
            with self.assertRaises(ValueError):
                bind(v)
        with self.assertRaises(ValueError):
            bind(fixture() | {"exceptions":{}})

    def test_both_index_directions(self):
        for edit in (lambda v:v["links"].pop("line"),
                     lambda v:v["links"].update(base=v["links"]["line"]),
                     lambda v:v["roster"]["rows"]["camp"]["people"].clear(),
                     lambda v:v["roster"]["rows"]["motor"]["attached"].clear(),
                     lambda v:v["roster"]["people"]["base"].update(sites=["X"])):
            v = fixture()
            edit(v)
            with self.assertRaises(ValueError):
                bind(v)

    def test_unknown_input_never_grants_execution(self):
        for edit in (dict(strict="PASS"),dict(approved=True)):
            v = fixture()
            v["roster"].update(edit)
            with self.assertRaises(ValueError):
                bind(v)
        with self.assertRaises(ValueError):
            bind(fixture() | {"activated":True})
