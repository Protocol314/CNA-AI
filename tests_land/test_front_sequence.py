"""FF. A two-target engagement with actual parent dice and artificial prices."""
from copy import deepcopy
import unittest

from land import engine,front_guards as guard,front_sequence as m
from land.kernel import digest
from tests_land import test_front_losses as fd,test_front_guards as fe
from tests_land import test_front_outcome as fc


def chain(parts=(1,4),seed=9,capture=True,chart=True,timing="POST",stop=False,masked=False):
    v,orders=fd.ticket(parts,capture=capture)
    if masked:
        ticket=v["commitment"]
        a=ticket["approach"]
        for reader in ("first","second"):
            a[reader]["B1011"]["opposed"]["B1112"]=["down",""]
        a["rules"]["crossing"]["up"]=[None,5,3]
        ticket["contact"]=fd.fb.fa.reach(fd.fb.fa.game(a))
        orders=fd.fb.lock(fd.fb.staged(fd.fb.plan(ticket)),list(parts))
    b=v["book"]
    b["rules"].update(forced_row=-7,surrender_row=-4 if stop else -6)
    if chart:
        b["chart"]["-4"]=[[66,-2]]
    for row in b["close"]["columns"]:
        row["engage"]=[] if capture else list(range(2,13))
    b["certificate"]["table"]=digest(b["close"])
    p=fc.plan(v,orders)
    first=fc.run(p,seed=seed).checkpoint()
    loss=fd.choose(fd.game(first)).checkpoint()
    rules=fe.terms()|dict(timing=timing)
    plan=fe.plan([v,orders,first,loss,rules])
    h=engine.Engine(guard.name,guard.opening(plan,expected=plan["seal"]),seed)
    if h.candidates("AX"):
        fe.accept(h)
    return v,orders,first,loss,rules,h.checkpoint()


def start(data):
    loss,post=data[3],data[-1]
    s=m.opening(loss,post,expected=digest([loss,post]))
    return engine.Engine(m.name,s,loss["seed"])


def play(h,who):
    op,args=h.candidates(who)[0]
    h.submit("k"+str(h.version),h.version,who,op,args)
    return h


def finish(h):
    for who in ("CW","AX","AX"):
        if h.candidates(who):
            play(h,who)
    return h


class Next(unittest.TestCase):
    def test_only_remaining_target(self):
        h=start(chain())
        self.assertEqual(h.candidates("CW"),[["FIGHT",["B1112"]]])
        self.assertFalse(h.candidates("AX"))
        before=h.checkpoint()
        for who,op,args in (("AX","FIGHT",["B1112"]),("CW","FIGHT",["B1012"]),
                            ("CW","PARTS",[1,2]),("AX","ACCEPT",["b"])):
            with self.assertRaises(ValueError):
                h.submit("bad",0,who,op,args)
            self.assertEqual(h.checkpoint(),before)

    def test_post_and_shares_carry(self):
        h=start(chain())
        first=h.state["post"]["start"]["plan"]["receipt"]["settlement"]
        self.assertEqual(first["attack"]["cohesion"],-4)
        play(h,"CW")
        b=h.state["report"]
        self.assertEqual(b["attack"],dict(probe=False,price=0,spent="16",cohesion=-4))
        self.assertEqual(b["morale"][0]["shift"],-2)
        self.assertEqual(b["pending"],[])
        self.assertEqual(b["size"][0],"battalion")
        self.assertEqual(set(b["defense"]["posted"]),{"d"})
        self.assertFalse(h.candidates("CW"))

    def test_no_second_when_escort_is_unresolved(self):
        with self.assertRaisesRegex(ValueError,"FF_INTAKE"):
            start(chain(timing="COMMON"))

    def test_no_second_after_single(self):
        with self.assertRaisesRegex(ValueError,"FF_SINGLE"):
            start(chain((4,)))

    def test_capture_order_and_cursors(self):
        source=chain(seed=5)
        h=start(source)
        cursor=source[3]["record"]["cursor"]
        self.assertEqual(h.record()["cursor"],cursor)
        play(h,"CW")
        event=h.record()["events"][0]
        self.assertEqual(event["draws"][0]["index"],cursor)
        self.assertEqual(sum(d["accepted"] for d in event["draws"]),8)
        play(h,"AX")
        self.assertEqual(h.state["phase"],"TRANSFER")
        self.assertEqual(h.candidates("AX"),[["ACCEPT",["d"]]])
        self.assertEqual(sum(d["accepted"] for d in h.record()["events"][1]["draws"]),1)
        play(h,"AX")
        self.assertFalse(h.record()["events"][2]["draws"])
        self.assertEqual(h.state["phase"],"COMPLETE")
        self.assertFalse(h.candidates("AX") or h.candidates("CW"))

    def test_conservation_across_both_sites(self):
        for parts in ((1,4),(4,4),(5,2)):
            inputs=chain(parts)
            h=finish(start(inputs))
            cp=h.checkpoint()
            r=m.release(*inputs,cp,expected=digest(cp))
            ledger=r["ledger"]
            a=ledger["attack"]
            self.assertEqual(len(ledger["sites"]),2)
            self.assertEqual(a["after"]+a["other"]+a["captives"],8)
            self.assertEqual(a["held"],8-sum(parts))
            self.assertEqual(a["spent"],"16")
            self.assertEqual(a["shell"],a["after"]<4)
            self.assertFalse(r["activated"] or h.disposition().strict)
            sites=list(ledger["sites"].values())
            self.assertNotEqual(sites[0]["guard"]["guard"]["id"],sites[1]["guard"]["guard"]["id"])
            for x in sites:
                self.assertEqual(sum(x["field"].values())+1+x["defense"]["loss"],8)

    def test_only_actual_transfer_needs_reverse_tariff(self):
        for capture in (False,True):
            d=chain((3,4),capture=capture,masked=True)
            h=start(d)
            self.assertEqual(h.state["phase"],"NEXT")
            finish(h)
            if capture:
                self.assertEqual(h.state["phase"],"BLOCKED")
                self.assertEqual(h.state["reason"],"UNRESOLVED_FE_PATH")
            else:
                self.assertEqual(h.state["phase"],"COMPLETE")

    def test_earlier_engaged_does_not_refund_or_skip(self):
        inputs=chain((1,4),capture=False)
        h=finish(start(inputs))
        self.assertEqual(h.version,2)
        l=m._ledger(h.state)
        self.assertTrue(all(z["engaged"] and not z["guard"] for z in l["sites"].values()))
        self.assertEqual(l["sites"]["B1012"]["remaining"],0)
        self.assertEqual(l["attack"]["captives"],0)
        self.assertFalse(h.record()["events"][1]["draws"])

    def test_morale_missing_preserves_prefix(self):
        inputs=chain(chart=False)
        h=finish(start(inputs))
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertEqual(h.state["reason"],"UNRESOLVED_MORALE_ROW")
        self.assertEqual(sum(d["accepted"] for d in h.record()["events"][0]["draws"]),2)
        cp=h.checkpoint()
        self.assertIsNone(m.release(*inputs,cp,expected=digest(cp))["ledger"])

    def test_collapse_scope_before_draws(self):
        inputs=chain(stop=True)
        h=start(inputs)
        self.assertEqual(h.state["phase"],"BLOCKED")
        self.assertFalse(h.candidates("CW"))
        self.assertEqual(h.record()["cursor"],inputs[3]["record"]["cursor"])
        self.assertEqual(h.version,0)

    def test_original_seed_and_pending_receipt(self):
        inputs=chain()
        h=start(inputs)
        with self.assertRaisesRegex(ValueError,"FF_SEED"):
            engine.Engine(m.name,h.state,0)
        cp=play(h,"CW").checkpoint()
        with self.assertRaisesRegex(ValueError,"FF_INCOMPLETE"):
            m.release(*inputs,cp,expected=digest(cp))
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,inputs[3]["seed"])

    def test_no_mixing_or_rewriting(self):
        inputs=list(chain())
        old=deepcopy(inputs)
        inputs[-1]=chain((2,5))[-1]
        with self.assertRaises(ValueError):
            start(inputs)
        inputs=old
        inputs[3]["record"]["events"][0]["args"][0][1]+=1
        with self.assertRaises(ValueError):
            start(inputs)

    def test_secrecy_and_state_tampering(self):
        h=finish(start(chain()))
        for actor in ("AX","CW"):
            self.assertEqual(set(h.observe(actor)),{"at","phase","version"})
        for k in ("handoff","report","transfer","settlement","quote","orders","phase"):
            state=h.state
            state[k]=None
            with self.assertRaises(ValueError):
                m.validate(state)
        c=h.checkpoint()
        self.assertEqual(engine.restore(c,expected=digest(c)).state,h.state)
        c["record"]["events"][0]["draws"][0]["index"]=0
        with self.assertRaises(ValueError):
            engine.restore(c,expected=digest(c))
