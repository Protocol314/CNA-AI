"""ED. Exercise renaming, transfer-triggered swaps and service custody."""
from copy import deepcopy
import unittest

from land import counter_exchanges as m,engine
from land.kernel import digest


def unit(k,side="AX",parent=None,state="LIVE",points=2):
    return dict(side=side,face="old/"+k,parent=parent,first=[1,1],state=state,
                toe=points,carry=digest(["assets",k]))


def card(k,n=None,lead=None,host=None):
    return dict(unit=k,face="new/"+k,at=[n,2] if n else None,lead=lead,host=host,
                authority=digest(["rule",k]))


def transfer(k,head,n=5):
    return dict(unit=k,parent=head,at=[n,2])


def order(at,prior=None):
    return dict(target="w2",at=[at,1],prior=prior,check=None if prior else [True,3,4])


def packet():
    units=dict(d=unit("d"),a=unit("a",parent="d"),h=unit("h"),s=unit("s",parent="h"),
               z=unit("z"),w=unit("w","CW"))
    cards=dict(d2=card("d",5),a2=card("a",lead="h",host="d"),w2=card("w",4))
    return dict(proof=digest("packet"),units=units,cards=cards,
                transfers={"link":transfer("h","d")},
                service={"withdraw":order(6),"rejoin":order(8,"withdraw")})


def game(v=None):
    v=packet() if v is None else v
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),19)


def advance(g,side):
    (op,args),=g.candidates(side)
    g.submit("e"+str(g.version),g.version,side,op,args)


def finish(g,order=("CW","AX")):
    for side in order:
        while g.candidates(side):
            advance(g,side)
    cp=g.checkpoint()
    return m.release(cp,expected=digest(cp))


class Exchanges(unittest.TestCase):
    def test_same_identity(self):
        r=finish(game())
        self.assertEqual(r["roster"]["d"]["current"],"d2")
        self.assertEqual(r["roster"]["a"]["current"],"a2")
        self.assertEqual(r["roster"]["a"]["parent"],"h")
        self.assertEqual(r["roster"]["h"]["parent"],"d")
        self.assertEqual(r["roster"]["s"]["parent"],"h")
        self.assertEqual(r["roster"]["w"]["face"],"new/w")
        self.assertEqual(r["retired"],["old/a","old/d","old/w"])
        self.assertEqual(len(r["roster"]),6)
        self.assertFalse(r["activated"])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertEqual(r.pop("seal"),digest(r))

    def test_no_grant(self):
        v=packet()
        for n in (0,1,64):
            v["units"]["d"]["toe"]=n
            r=finish(game(v))
            for k,x in v["units"].items():
                self.assertEqual(r["roster"][k]["toe"],x["toe"])
                self.assertEqual(r["roster"][k]["carry"],x["carry"])

    def test_no_assignment(self):
        v=packet()
        v["transfers"].clear()
        r=finish(game(v))
        self.assertEqual(r["roster"]["d"]["current"],"d2")
        self.assertEqual(r["roster"]["a"]["current"],"a")
        self.assertEqual(r["roster"]["a"]["parent"],"d")
        self.assertEqual(r["pending"],{"a2":"CONDITION"})

    def test_unrelated_assignment(self):
        v=packet()
        v["transfers"]["link"]["parent"]="z"
        r=finish(game(v))
        self.assertEqual(r["pending"],{"a2":"CONDITION"})
        self.assertNotIn("old/a",r["retired"])

    def test_trigger_time(self):
        v=packet()
        for n in (2,5,7):
            v["transfers"]["link"]["at"]=[n,2]
            r=finish(game(v))
            self.assertEqual(r["changes"]["a2"],[n,2])
            self.assertEqual(r["changes"]["d2"],[5,2])
            self.assertEqual(r["roster"]["a"]["parent"],"h")

    def test_second_link_no_duplicate(self):
        v=packet()
        v["transfers"].update(move=transfer("h","z",6),back=transfer("h","d",7))
        r=finish(game(v))
        self.assertEqual(r["changes"]["a2"],[5,2])
        self.assertEqual(r["retired"].count("old/a"),1)

    def test_held_target(self):
        for state in ("GONE","HELD"):
            v=packet()
            v["units"]["a"].update(state=state,toe=0)
            r=finish(game(v))
            self.assertEqual(r["pending"],{"a2":state})
            self.assertEqual(r["roster"]["a"]["current"],"a")
            self.assertEqual(r["roster"]["a"]["state"],state)

    def test_gone_fixed(self):
        v=packet()
        v["units"]["w"].update(state="GONE",toe=0)
        v["service"]={}
        r=finish(game(v))
        self.assertEqual(r["pending"],{"w2":"GONE"})
        self.assertEqual(r["roster"]["w"]["state"],"GONE")

    def test_served(self):
        g=game()
        advance(g,"CW")
        self.assertEqual(g.state["roster"]["w"]["state"],"LIVE")
        advance(g,"CW")
        self.assertEqual(g.state["roster"]["w"]["state"],"AWAY")
        self.assertEqual(g.state["roster"]["w"]["custody"],"withdraw")
        r=finish(g)
        self.assertEqual(r["roster"]["w"]["state"],"LIVE")
        self.assertIsNone(r["roster"]["w"]["custody"])
        self.assertEqual(r["returns"],{"rejoin":"withdraw"})

    def test_failed_withdrawal(self):
        for check in ([False,4,4],[True,2,4]):
            v=packet()
            v["service"]["withdraw"]["check"]=check
            r=finish(game(v))
            self.assertEqual(r["roster"]["w"]["state"],"LOST")
            self.assertEqual(r["returns"],{})

    def test_away_stays_away(self):
        v=packet()
        del v["service"]["rejoin"]
        r=finish(game(v))
        self.assertEqual(r["roster"]["w"]["state"],"AWAY")
        self.assertEqual(r["roster"]["w"]["custody"],"withdraw")

    def test_service_needs_replacement(self):
        v=packet()
        v["units"]["w"].update(state="GONE",toe=0)
        with self.assertRaises(ValueError):
            game(v)
        for k in ("w","d2","other"):
            v=packet()
            v["service"]["withdraw"]["target"]=k
            with self.assertRaises(ValueError):
                game(v)

    def test_wrong_service(self):
        for key,fields in (("withdraw",dict(at=[4,1])),("rejoin",dict(prior="bad")),
                           ("rejoin",dict(at=[6,1])),("withdraw",dict(check=[True,1,0])),
                           ("rejoin",dict(check=[])),("withdraw",dict(check=[1,3,4]))):
            v=packet()
            v["service"][key].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                game(v)

    def test_no_second_return(self):
        v=packet()
        v["service"]["ghost"]=order(9,"withdraw")
        with self.assertRaises(ValueError):
            game(v)

    def test_slot_or_face_conflict(self):
        for fields in (dict(face="old/a"),dict(face="new/d"),dict(unit="d"),
                       dict(unit="d2"),dict(authority=digest(["rule","d"]))):
            v=packet()
            v["cards"]["w2"].update(fields)
            with self.assertRaises(ValueError):
                game(v)
        for key in ("a","link","withdraw"):
            v=packet()
            v["cards"][key]=v["cards"].pop("w2")
            with self.assertRaises(ValueError):
                game(v)

    def test_command_chain(self):
        for fields in (dict(parent="s"),dict(parent="h"),dict(parent="w"),
                       dict(parent="other"),dict(unit="d2"),dict(at=[8,0])):
            v=packet()
            v["transfers"]["link"].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                game(v)

    def test_simultaneous_cycle(self):
        v=packet()
        v["transfers"]["opposite"]=transfer("d","h")
        with self.assertRaises(ValueError):
            game(v)
        v["transfers"]["opposite"]=transfer("h","z")
        with self.assertRaises(ValueError):
            game(v)

    def test_ambiguous_transfer(self):
        v=packet()
        v["transfers"]["conflict"]=transfer("a","z")
        with self.assertRaises(ValueError):
            game(v)
        v=packet()
        v["units"]["a"]["parent"]="z"
        with self.assertRaises(ValueError):
            game(v)

    def test_before_start(self):
        for uid in ("a","w","h","d"):
            v=packet()
            v["units"][uid]["first"]=[10,1]
            with self.subTest(uid=uid),self.assertRaises(ValueError):
                game(v)

    def test_unavailable(self):
        for uid in ("d","h"):
            v=packet()
            v["units"][uid]["state"]="HELD"
            with self.assertRaises(ValueError):
                game(v)

    def test_wrong_trigger(self):
        for fields in (dict(at=[2,3]),dict(host="h"),dict(host="a"),dict(lead="a"),
                       dict(lead="w"),dict(host=None),dict(lead="ghost")):
            v=packet()
            v["cards"]["a2"].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                game(v)

    def test_schema(self):
        for fields in (dict(first=[True,1]),dict(toe=True),dict(toe=-1),dict(grant=1),
                       dict(state="GONE"),dict(parent="a"),dict(parent="w"),
                       dict(side="XX"),dict(carry="unsealed")):
            v=packet()
            v["units"]["a"].update(fields)
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                game(v)

    def test_visibility_and_authority(self):
        g=game()
        menu=g.candidates("CW")
        self.assertEqual(menu,[["settle",[[4,2]]]])
        self.assertNotIn("old/a",repr(g.observe("CW")))
        self.assertNotIn("new/w",repr(g.observe("AX")))
        self.assertNotIn("withdraw",repr(g.observe("CW")))
        before=g.record()
        for action,args in (("settle",[[5,2]]),("replace",["w2"]),("settle",[[4,2],1])):
            with self.assertRaises(ValueError):
                g.submit("ev",0,"CW",action,args)
        self.assertEqual(before,g.record())

    def test_replay_only(self):
        g=game()
        advance(g,"CW")
        with self.assertRaises(ValueError):
            engine.Engine(m.name,g.state,1)
        cp=g.checkpoint()
        with self.assertRaises(ValueError):
            m.release(cp,expected=digest(cp))
        cp["record"]["events"][0]["args"][0][1]=1
        with self.assertRaises(ValueError):
            engine.restore(cp,expected=digest(cp))

    def test_order_and_replay(self):
        a,b=game(),game()
        r=finish(a)
        self.assertEqual(r,finish(b,("AX","CW")))
        cp=a.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).record(),a.record())
        self.assertEqual(a.record()["cursor"],0)
        self.assertEqual(a.candidates("CW"),[])
        self.assertEqual(a.state["status"],"REVIEWED")

    def test_link_time_is_independent(self):
        r=finish(game())
        r["roster"]["d"]["linked"][0]=109
        self.assertEqual(r["roster"]["d"]["first"],[1,1])

    def test_exact_date_for_direct_application(self):
        g=game()
        advance(g,"CW")
        for fields in ([[6,True]],[[6,1.0]],[[6,1],[]],None):
            s=g.state
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                m.apply(s,"CW","settle",fields,None)
            self.assertEqual(s,g.state)

    def test_unreviewed_cascade(self):
        v=packet()
        v["cards"]["s2"]=card("s",lead="a",host="h")
        with self.assertRaisesRegex(ValueError,"UNRESOLVED_ED_CASCADE"):
            game(v)

    def test_pins(self):
        v=packet()
        before=deepcopy(v)
        g=game(v)
        self.assertEqual(v,before)
        v["units"]["d"]["toe"]=0
        with self.assertRaises(ValueError):
            m.opening(v,expected=digest(before))
        self.assertEqual(finish(g)["roster"]["d"]["toe"],2)
        with self.assertRaises(ValueError):
            m.release(g.checkpoint(),expected=digest(v))
