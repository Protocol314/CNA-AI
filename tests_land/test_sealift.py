"""CX. Fictional ports. Every plan is limited to a single personnel window."""
import unittest

from land import engine,sealift as m
from land.kernel import digest


def port(**changes):
    return dict(side="CW",open=True,used=False,obstructed=True,level=6,maximum=6,incoming=6,outgoing=7,
                tons=720,landed=0,loaded=0,available=9,space=10)|changes


def troop(**changes):
    return dict(at="s",start="s",side="CW",spent=0,cpa=14,forced=0,bombarded=False,
                load=2,release=1,occupy=2,scheduled=False)|changes


def scene(edition="ERR_BASE"):
    rates = dict(threshold=[3,4],supply=[2,3],reduce=[1,4],exception=1,cut=[1,12])
    return dict(edition=edition,rules=rates,proof=digest("bound"),os=18,units={"u":troop()},
                ports={"s":port(),"d":port()},plans={"sd":["s","d",["u"]]})


def start(v):
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),0)


def send(h,op="TRANSFER",key="sd"):
    h.submit("send"+str(h.version),h.version,"CW",op,[key] if op=="TRANSFER" else [])


def quote(v,plan="sd"):
    return m.assess(m.opening(v,expected=digest(v)),plan)


class SealiftTests(unittest.TestCase):
    def test_atomic_dual_ledger_and_cost(self):
        v = scene()
        v["ports"]["s"].update(landed=100,loaded=55)
        v["ports"]["d"].update(landed=40,loaded=10)
        h = start(v)
        send(h)
        s = h.state
        self.assertEqual(s["units"]["u"]["at"],"d")
        self.assertEqual(s["units"]["u"]["spent"],"14")
        self.assertEqual([s["ports"][p]["space"] for p in ("s","d")],[11,8])
        self.assertEqual([s["ports"][p]["available"] for p in ("s","d")],[7,7])
        self.assertEqual(s["balances"],{"s":565,"d":550})
        self.assertEqual(s["ports"]["s"]["landed"],100)
        self.assertEqual(s["ports"]["d"]["loaded"],10)
        self.assertTrue(all(x["used"] for x in s["ports"].values()))
        self.assertEqual(h.candidates("CW"),[["END",[]]])

    def test_zero_point_restriction_distinct_from_no_landing(self):
        v = scene("COMMON")
        v["ports"]["d"].update(incoming=0,available=0)
        self.assertEqual(quote(v)["status"],"ILLEGAL")
        v["units"]["u"]["load"] = 0
        self.assertEqual(quote(v)["status"],"OFFER")
        v["ports"]["d"]["incoming"] = None
        self.assertEqual(quote(v)["status"],"ILLEGAL")
        v["ports"]["d"]["incoming"] = 0
        v["ports"]["s"]["outgoing"] = None
        self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_zero_lot_still_consumes_both_port_windows(self):
        v = scene("COMMON")
        v["ports"]["d"]["incoming"] = 0
        v["units"]["u"].update(load=0,release=0,occupy=0)
        v["units"]["z"] = troop(load=0)
        v["plans"]["extra"] = ["s","d",["z"]]
        v["plans"]["both"] = ["s","d",["u","z"]]
        self.assertEqual(quote(v,"both")["status"],"ILLEGAL")
        h = start(v)
        send(h)
        self.assertEqual(h.candidates("CW"),[["END",[]]])
        self.assertEqual(h.state["units"]["z"]["at"],"s")

    def test_control_open_and_prior_reservation_on_either_end(self):
        for p in ("s","d"):
            for changes in (dict(side="AX"),dict(open=False),dict(used=True),dict(level=0),
                            dict(available=1)):
                v = scene()
                v["ports"][p].update(changes)
                self.assertEqual(quote(v)["status"],"ILLEGAL",changes)

    def test_unit_start_and_spent(self):
        for changes in (dict(start="d"),dict(at="d"),dict(spent="1/2"),dict(scheduled=True),
                        dict(side="AX"),dict(bombarded=True,forced=2,spent=1)):
            v = scene()
            v["units"]["u"].update(changes)
            self.assertEqual(quote(v)["status"],"ILLEGAL",changes)

    def test_barrage_expenditure_not_erased(self):
        v = scene()
        v["units"]["u"].update(bombarded=True,forced="3/2")
        h = start(v)
        send(h)
        self.assertEqual(h.state["units"]["u"]["spent"],"31/2")
        self.assertEqual(h.state["ledger"][0]["excess"],{"u":"3/2"})
        v["edition"] = "SHEET"
        self.assertEqual(quote(v)["status"],"ILLEGAL")
        v["edition"] = "COMMON"
        self.assertEqual(quote(v)["status"],"UNRESOLVED")

    def test_no_cost_bombardment_needs_no_exemption(self):
        v = scene("SHEET")
        v["units"]["u"].update(bombarded=True)
        self.assertEqual(quote(v)["status"],"OFFER")

    def test_destination_needs_both_space_and_personnel_capacity(self):
        for changes in (dict(incoming=3),dict(space=3),dict(available=3)):
            v = scene()
            v["units"]["b"] = troop()
            v["plans"]["sd"][2].append("b")
            v["ports"]["d"].update(changes)
            self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_source_limit_is_outgoing_only(self):
        v = scene()
        v["ports"]["s"].update(incoming=None,outgoing=2,landed=720)
        v["ports"]["d"].update(outgoing=None)
        self.assertEqual(quote(v)["status"],"OFFER")
        v["ports"]["s"]["outgoing"] = 1
        self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_port_damage_threshold_and_supply_rounding(self):
        v = scene()
        for level,expected in ((0,False),(4,False),(5,True),(6,True)):
            v["ports"]["s"].update(level=level,tons=721)
            self.assertEqual(quote(v)["status"]=="OFFER",expected)
        v["ports"]["s"]["level"] = 5
        self.assertEqual(quote(v)["balances"]["s"],601)
        v["ports"]["d"].update(level=5,tons=721)
        self.assertEqual(quote(v)["balances"]["d"],501)

    def test_partial_air_damage_is_distinct_from_an_obstructed_harbor(self):
        v = scene()
        v["ports"]["s"].update(level=3,obstructed=False)
        self.assertEqual(quote(v)["status"],"OFFER")
        v["ports"]["s"]["level"] = 0
        self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_printed_zero_footnote_is_not_a_temporary_limit(self):
        v = scene("COMMON")
        v["ports"]["d"].update(incoming=1,level=5)
        v["units"] = {"u":troop(load=0),"z":troop(load=0)}
        v["plans"]["sd"][2].append("z")
        self.assertEqual(quote(v)["status"],"OFFER")
        v["ports"]["d"]["incoming"] = 0
        self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_proportional_damage_and_threshold_only_differ(self):
        v = scene("SHEET")
        v["ports"]["s"].update(level=5,outgoing=2)
        self.assertEqual(quote(v)["status"],"ILLEGAL")
        v["edition"] = "ERR_BASE"
        self.assertEqual(quote(v)["status"],"OFFER")
        v["edition"] = "COMMON"
        self.assertEqual(quote(v)["status"],"UNRESOLVED")

    def test_net_or_gross_threshold(self):
        v = scene()
        v["units"]["u"].update(load=5)
        v["ports"]["d"].update(landed=300)
        self.assertEqual(quote(v)["status"],"OFFER")
        v["edition"] = "ERR_NET"
        self.assertEqual(quote(v)["status"],"ILLEGAL")
        v["edition"] = "ERR_BASE"
        v["ports"]["d"].update(landed=480)
        self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_exact_threshold_and_only_inbound_supplies(self):
        v = scene()
        v["units"]["u"].update(load=3)
        v["ports"]["d"].update(incoming=3,landed=479)
        self.assertEqual(quote(v)["status"],"OFFER")
        v["ports"]["d"]["landed"] += 1
        self.assertEqual(quote(v)["status"],"ILLEGAL")
        v["ports"]["d"].update(loaded=480,landed=0)
        self.assertEqual(quote(v)["status"],"OFFER")

    def test_small_port_exception_and_stock_overrun(self):
        v = scene()
        v["units"]["u"]["load"] = 1
        v["ports"]["d"].update(incoming=1,landed=660)
        self.assertEqual(quote(v)["balances"]["d"],0)
        v["ports"]["d"]["landed"] += 1
        self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_sheet_and_errata_agree_on_move_but_not_tonnage(self):
        v = scene("COMMON")
        self.assertEqual(quote(v)["status"],"UNRESOLVED")
        h = start(v)
        self.assertEqual(h.candidates("CW"),[["END",[]]])
        self.assertEqual(h.observe("CW")["held"],["sd"])
        with self.assertRaises(ValueError):
            send(h)
        self.assertEqual(h.version,0)
        self.assertEqual(h.observe("AX"),{"version":0})

    def test_intersection_on_hard_denial(self):
        v = scene("COMMON")
        v["ports"]["s"].update(open=False)
        self.assertEqual(quote(v)["status"],"ILLEGAL")

    def test_intersecting_and_disjoint_plans(self):
        v = scene()
        v["ports"].update(e=port(),f=port())
        v["units"]["other"] = troop(start="e",at="e")
        v["units"]["back"] = troop(start="d",at="d")
        v["plans"].update(e1=["e","s",["other"]],e2=["e","f",["other"]],d1=["d","s",["back"]])
        h = start(v)
        send(h)
        self.assertEqual(h.candidates("CW"),[["TRANSFER",["e2"]],["END",[]]])
        send(h,key="e2")
        send(h,"END")
        self.assertEqual(h.state["phase"],"DONE")
        self.assertEqual(h.candidates("CW"),[])
        self.assertEqual(len(h.state["ledger"]),2)
        self.assertEqual(h.record()["cursor"],0)
        s = h.state
        s["ledger"].reverse()
        with self.assertRaises(ValueError):
            m.validate(s)

    def test_private_inputs_and_live_balances_do_not_alias(self):
        v = scene()
        h = start(v)
        v["ports"]["s"]["open"] = False
        view = h.observe("CW")
        view["units"]["u"]["load"] = 0
        send(h)
        self.assertEqual(h.state["units"]["u"]["load"],2)
        self.assertEqual(h.candidates("AX"),[])
        self.assertFalse(h.disposition().strict)

    def test_roundtrip_with_sealed_initial_window(self):
        h = start(scene())
        send(h)
        cp = h.checkpoint()
        other = engine.restore(cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,0)
        for game in (h,other):
            send(game,"END")
        self.assertEqual(other.record(),h.record())

    def test_state_alterations_rejected(self):
        h = start(scene())
        send(h,"END")
        with self.assertRaises(ValueError):
            m.validate(h.state|dict(phase="CONVOY"))
        h = start(scene())
        send(h)
        for field,value in (("balances",{}),("ledger",[]),("units",scene()["units"]),
                            ("ports",scene()["ports"])):
            with self.assertRaises(ValueError):
                m.validate(h.state|{field:value})

    def test_invalid_manifest_inputs(self):
        v = scene()
        with self.assertRaises(ValueError):
            m.opening(v,expected=digest(None))
        for key,value in (("proof","X"),("edition","GUESS"),("os",0),("os",334),
                          ("plans",{"x":["s","s",["u"]]}),("plans",{"x":["s","d",["u","u"]]}),
                          ("rules",v["rules"]|dict(cut=[1,0])),("rules",v["rules"]|dict(cut=[2,1]))):
            with self.assertRaises(ValueError):
                start(v|{key:value})

    def test_invalid_capacity_and_forced_expenditure(self):
        for group,k,changes in (("ports","s",dict(level=7)),("ports","s",dict(incoming=-1)),
                                ("units","u",dict(forced=1)),("units","u",dict(load=True)),
                                ("ports","s",dict(landed=391,loaded=330)),
                                ("ports","s",dict(loaded=602,level=5))):
            v = scene()
            v[group][k].update(changes)
            with self.assertRaises(ValueError):
                start(v)
