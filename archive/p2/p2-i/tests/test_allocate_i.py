"""Hand examples with invented percentages, independent of the private charts."""
from copy import deepcopy
from dataclasses import asdict
from itertools import product
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/p) for p in ("p2-i","p2-e","p2-b")]

import allocate_i as ledger
import clash


TABLE = dict(refused_percent=10,overrun_start=2,columns=[{}, {}, {}],
             prisoners=[0,25,40,50,75,100])


def unit(side,at,n):
    return dict(side=side,at=at,toe=n,maximum=n,assault=1,defense=1,size="battalion",
                stack=1,lost=0,captured=0,cohesion=0,spent="0",engaged=[])


def sample(side="CW",*,ax=(3,7,10),cw=(10,10),rate=20,retreat=0,steps=None,
           die=None,overrun=False,withheld=()):
    units = dict(a=unit("AX","o",ax[0]),b=unit("AX","o",ax[1]),c=unit("AX","p",ax[2]),
                 d=unit("CW","x",cw[0]),e=unit("CW","x",cw[1]),t=unit("CW","elsewhere",9))
    shares = {k:u["toe"] for k,u in units.items() if k!="t" and k not in withheld}
    totals = [sum(n for k,n in shares.items() if units[k]["side"]==s) for s in ("AX","CW")]
    diff = clash.Differential(*totals,*totals,0,0,0,0,2 if overrun else 1,0)
    result = clash.Result(rate,rate,die is not None and side=="AX",
                          die is not None and side=="CW",False,retreat)
    return dict(units=units,shares=shares,side=side,result=asdict(result),
                differential=asdict(diff),steps=dict(d=0,e=0) if steps is None else steps,
                dice={} if die is None else {side:die},table=deepcopy(TABLE))


class Allocation(unittest.TestCase):
    def test_side_rounding_and_empty_owner_choice(self):
        for side,overrun,expected in (("AX",False,1),("CW",False,0),("CW",True,1)):
            s = sample(side,rate=10,ax=(4,5,3),cw=(4,5),withheld=("c",),overrun=overrun)
            choices = ledger.options(**s)
            self.assertEqual(len(choices),2 if expected else 1)
            for claim in choices:
                self.assertEqual(sum(n for _,n,_ in claim),expected)
                ledger.validate(**s,claim=claim)
            if not expected:
                self.assertEqual(choices,((),))
                with self.assertRaises(ValueError):
                    ledger.validate(**s,claim=(("d",0,0),))

    def test_origin_share_exact_and_owner_freedom_within_origin(self):
        s = sample("AX",ax=(3,7,5))
        choices = ledger.options(**s)
        self.assertEqual(choices,((("a",2,0),("c",1,0)),
                                  (("a",1,0),("b",1,0),("c",1,0)),
                                  (("b",2,0),("c",1,0))))
        for wrong in ((("a",3,0),),(("a",1,0),("c",2,0))):
            with self.assertRaises(ValueError):
                ledger.validate(**s,claim=wrong)
        # A partial attacking counter cannot donate uncommitted TOE.
        s["shares"].update(a=1,b=9)
        s["units"]["b"].update(toe=9,maximum=9)
        self.assertEqual(ledger.options(**s),choices[1:])

    def test_fractional_origin_split_blocks_both_entry_points(self):
        s = sample("AX",rate=15)
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_ORIGIN_ROUNDING"):
            ledger.options(**s)
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_ORIGIN_ROUNDING"):
            ledger.validate(**s,claim=(("a",1,0),("c",2,0)))

    def test_interleaved_origins_and_one_absent_counter(self):
        s = sample("AX",ax=(5,10,5))
        s["units"]["b"]["at"] = "second"
        s["units"]["c"]["at"] = "third"
        s["units"]["z"] = unit("AX","o",5)
        s["units"]["absent"] = unit("AX","o",5)
        s["shares"]["z"] = 5
        s["differential"]["raw_a"] = 25
        options = ledger.options(**s)
        self.assertEqual(len(options),3)
        for claim in options:
            by_key = {k:n for k,n,_ in claim}
            self.assertNotIn("absent",by_key)
            self.assertEqual(by_key.get("a",0)+by_key.get("z",0),2)
            self.assertEqual((by_key["b"],by_key["c"]),(2,1))
            ledger.validate(**s,claim=claim)
        s["units"] = dict(reversed(s["units"].items()))
        s["shares"] = dict(reversed(s["shares"].items()))
        self.assertEqual(options,ledger.options(**s))

    def test_capture_total_is_included_once_not_rounded_per_origin(self):
        s = sample("AX",die=2)
        choices = ledger.options(**s)
        self.assertEqual(len(choices),7)
        self.assertIn((("a",2,0),("c",2,1)),choices)
        self.assertIn((("a",2,1),("c",2,0)),choices)
        for claim in choices:
            self.assertEqual(sum(n for _,n,_ in claim),4)
            self.assertEqual(sum(c for _,_,c in claim),1)
            ledger.validate(**s,claim=claim)
        with self.assertRaises(ValueError):
            ledger.validate(**s,claim=(("a",2,1),("c",2,1)))

    def test_small_complete_distribution_against_cartesian_product(self):
        for side,rate,die in product(("AX","CW"),(0,50,100),(1,2,4,6)):
            s = sample(side,ax=(1,1,2),cw=(2,2),rate=rate,die=die)
            keys = ("a","b","c") if side=="AX" else ("d","e")
            expected = set()
            loss = 4*rate//100
            prisoners = (loss*TABLE["prisoners"][die-1]+99)//100
            for counts in product(*(range(1+s["shares"][k]) for k in keys)):
                if sum(counts)!=loss or side=="AX" and counts[-1]*2!=loss:
                    continue
                for taken in product(*(range(n+1) for n in counts)):
                    if sum(taken)==prisoners:
                        expected.add(tuple((k,n,c) for k,n,c in zip(keys,counts,taken) if n))
            choices = ledger.options(**s)
            self.assertEqual(len(choices),len(expected))
            self.assertEqual(set(choices),expected)

    def test_equal_shortfall_rounds_combined_rate_once(self):
        # Seven at 5 percent plus a 10 percent shortfall incurs one.
        s = sample(rate=5,cw=(3,4),retreat=2,steps=dict(d=1,e=1))
        self.assertEqual(ledger.options(**s),((("d",1,0),),(("e",1,0),)))

    def test_different_shortfalls_add_exact_local_minima_to_pooled_base(self):
        s = sample(rate=15,retreat=2,steps=dict(d=0,e=2))
        choices = ledger.options(**s)
        # Pooled ordinary three, plus two on d. No transfer of d's surcharge.
        self.assertEqual(choices,((("d",5,0),),(("d",4,0),("e",1,0)),
                                  (("d",3,0),("e",2,0)),(("d",2,0),("e",3,0))))
        with self.assertRaises(ValueError):
            ledger.validate(**s,claim=(("d",1,0),("e",4,0)))
        mixed = sample(rate=0,cw=(9,11),retreat=1,steps=dict(d=0,e=1))
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_REFUSAL_ROUNDING"):
            ledger.options(**mixed)
        mixed = sample(rate=0,cw=(5,10),retreat=2,steps=dict(d=0,e=2))
        self.assertEqual(ledger.options(**mixed),((("d",1,0),),))

    def test_overrun_and_capture_include_exact_surcharge(self):
        s = sample(rate=5,cw=(10,20),retreat=2,steps=dict(d=1,e=2),die=4,overrun=True)
        # Ceiling of 1.5 ordinary plus 1 on d, of which 2 are prisoners.
        options = ledger.options(**s)
        self.assertIn((("d",1,0),("e",2,2)),options)
        self.assertNotIn((("e",3,2),),options)
        for claim in options:
            self.assertEqual(sum(n for _,n,_ in claim),3)
            self.assertEqual(sum(c for _,_,c in claim),2)
            ledger.validate(**s,claim=claim)

    def test_ordinary_withheld_receiver_adds_no_weight(self):
        s = sample(rate=50,cw=(4,6),withheld=("e",))
        self.assertEqual(ledger.options(**s),((("d",2,0),),(("d",1,0),("e",1,0)),(("e",2,0),)))
        with self.assertRaises(ValueError):
            ledger.validate(**s,claim=(("t",2,0),))
        for steps in (dict(d=0,e=0),dict(d=0,e=1)):
            bad = sample(retreat=1,steps=steps,withheld=("e",))
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_REFUSAL_SCOPE"):
                ledger.options(**bad)
        for flag in ("pinned","retreated"):
            bad = deepcopy(s)
            bad["units"]["e"][flag] = True
            with self.assertRaisesRegex(ValueError,"UNRESOLVED"):
                ledger.options(**bad)

    def test_partial_defender_cannot_lose_unassigned_quantity(self):
        s = sample(rate=50,cw=(8,6))
        s["shares"]["d"] = 2
        s["differential"]["raw_d"] = 8
        self.assertEqual(ledger.options(**s),((("d",2,0),("e",2,0)),
                                              (("d",1,0),("e",3,0)),(("e",4,0),)))
        with self.assertRaises(ValueError):
            ledger.validate(**s,claim=(("d",4,0),))
        s["result"]["retreat"] = 1
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_REFUSAL_SCOPE"):
            ledger.options(**s)

    def test_overrun_with_held_defense_has_distinct_unresolved_pool(self):
        for held in (("e",),()):
            s = sample(overrun=True,withheld=held)
            if not held:
                s["shares"]["e"] -= 1
                s["differential"]["raw_d"] -= 1
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_OVERRUN_SCOPE"):
                ledger.options(**s)
            with self.assertRaisesRegex(ValueError,"UNRESOLVED_OVERRUN_SCOPE"):
                ledger.validate(**s,claim=(("d",2,0),))

    def test_untrusted_rows_and_schema_leave_inputs_intact(self):
        s = sample(rate=10,die=2)
        old = deepcopy(s)
        for claim in ((("d",True,1),("e",1,0)),(("d",2,True),),(("d",1,2),("e",1,-1)),
                      (("d",1,0),("d",1,1)),(("e",1,0),("d",1,1)),[["d",2,1]],
                      (("a",2,1),),(("d",1,1),),(("d",2,0),),()):
            with self.assertRaises(ValueError):
                ledger.validate(**s,claim=claim)
        for patch in (dict(steps=dict(d=0)),dict(steps=dict(d=0,e=1)),dict(side="other"),
                      dict(dice=dict(CW=True)),dict(dice={}),dict(dice=dict(CW=1,AX=1)),
                      dict(shares=s["shares"]|{"e":True}),dict(shares=s["shares"]|{"z":1}),
                      dict(result=s["result"]|{"loss_d":-1}),
                      dict(differential=s["differential"]|{"raw_d":12})):
            with self.assertRaises(ValueError):
                ledger.options(**(s|patch))
        self.assertEqual(s,old)

    def test_ceiling_and_search_bound(self):
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_LOSS_CEILING"):
            ledger.options(**sample(rate=100,retreat=1))
        with self.assertRaisesRegex(ValueError,"LIMIT"):
            ledger.options(**sample(rate=50,cw=(30000,30000)))
