"""DC. Synthetic opening times, command bonuses and raid table."""
from copy import deepcopy
import unittest

from land import engine,leadership as m
from land.kernel import digest


def rules(**patch):
    return dict(faces=6,absent_sum=11,absent_initiative=2,cpa=14,cpa_bonus=3,morale_bonus=1,
                bounds=[-2,2],allowance=20,rommel_cost=7,campaign_limit=3,scenario_limit=1,personal=1,temporary=2,
                rommel=["temp","guard","temp","guard","no","no","temp","no","guard","no","permanent"],
                cw=[[1,5,2],[6,111,4]],ax=dict(leader=5,german=2,other=1))|patch


def mission(os=2,gt=3,**patch):
    return dict(at=[gt,os],team="west",left=10,combat=False,hq=False,confirmed=True,
                personal=False)|patch


def frame(**patch):
    return dict(post="x",positions={"u":"x","v":"y"},cost=0,contact=None,approach="NONE")|patch


def watch(gt=3,os=1,**patch):
    return dict(at=[gt,os],units={"u":[8,2],"v":[7,-2]},frames=[frame(),frame(contact="u")])|patch


def scene(**patch):
    patch.setdefault("windows",[m["at"] for m in patch.get("raids",[])])
    return dict(first=3,last=6,arrival=[2,2],entry=[2,3],id="HQ",campaign=True,attempts=0,
                german=[True]*4,raids=[],escorts=[],preset="",edition="COMMON",guard="COMMON",
                rules=rules(),proof=digest("staff"))|patch


def start(v=None,seed=1):
    v=scene() if v is None else v
    return engine.Engine(m.name,m.opening(v,expected=digest(v)),seed)


def send(h,op="TURN"):
    h.submit("stage"+str(h.version),h.version,"AX" if op=="TURN" else "CW",op,[])


def finish(h):
    for _ in range(500):
        if h.state["phase"] in ("CLOSED","UNRESOLVED"):
            return h
        send(h,"TURN" if h.state["phase"]=="TURN" else "SKIP")
    raise AssertionError("no terminal")


def fixed(tag="no",**kw):
    return scene(raids=[mission()],rules=rules(absent_sum=2,rommel=[tag]*11),**kw)


def result(h):
    cp=h.checkpoint()
    return m.release(cp,expected=digest(cp))


class CommandTests(unittest.TestCase):
    def test_start_through_arrival(self):
        v=scene(first=1,last=4,german=[False]*4,preset="CW",raids=[mission(2,2),mission(3,2)])
        h=start(v)
        send(h)
        self.assertEqual(h.record()["cursor"],0)
        self.assertEqual(h.state["turns"][0]["winner"],"CW")
        send(h)
        self.assertEqual(h.state["phase"],"RAID")
        self.assertEqual(h.candidates("CW"),[["SKIP",[]]])
        send(h,"SKIP")
        self.assertIn(["RAID",[]],h.candidates("CW"))
        send(h,"SKIP")
        t=result(finish(h))["turns"]
        self.assertEqual([r["dice"] for r in t[:2]],[[],[]])
        self.assertEqual([r["ratings"]["AX"] for r in t[:2]],[1,1])
        self.assertTrue(all(len(r["dice"])==2 for r in t[2:]))

    def test_without_map_entry_never_roll_for_presence(self):
        h=finish(start(scene(entry=None,german=[False]*4)))
        self.assertTrue(all(t["dice"]==[] and not t["present"] and t["ratings"]["AX"]==1
                            for t in result(h)["turns"]))

    def test_absence_expires_and_can_recur(self):
        observations=set()
        for seed in range(64):
            h=start(scene(last=4,german=[True]*2),seed)
            a,b=result(finish(h))["turns"]
            for row in (a,b):
                away=sum(row["dice"])==11
                self.assertEqual(row["present"],not away)
                self.assertEqual(row["ratings"]["AX"],2 if away else 5)
            observations.add((a["present"],b["present"]))
        self.assertIn((False,True),observations)
        self.assertIn((True,False),observations)

    def test_presence_is_not_initiative_reroll(self):
        ties=0
        for seed in range(18):
            h=finish(start(seed=seed))
            for r in result(h)["turns"]:
                self.assertEqual(len(r["dice"]),2)
                ties+=len(r["scores"])-1
                self.assertTrue(all(x==y for x,y in r["scores"][:-1]))
                a,b=r["scores"][-1]
                self.assertNotEqual(a,b)
                self.assertEqual(r["winner"],"AX" if a>b else "CW")
        self.assertGreater(ties,0)

    def test_temporary_affects_next_two_determinations(self):
        h=start(fixed("temp"))
        send(h)
        send(h,"RAID")
        self.assertEqual(h.state["pending"],2)
        t=result(finish(h))["turns"]
        self.assertEqual([r["reduced"] for r in t],[False,True,True,False])
        self.assertEqual([r["ratings"]["AX"] for r in t[:3]],[5,2,2])
        self.assertTrue(all(r["dice"] for r in t))
        self.assertEqual([r["ratings"]["CW"] for r in t],[2,2,2,4])

    def test_repeated_wound_only_extends_window(self):
        v=fixed("temp")
        v["raids"].append(mission(1,4))
        v["windows"].append([4,1])
        h=start(v)
        for _ in range(2):
            send(h)
            send(h,"RAID")
        self.assertEqual(h.state["pending"],2)
        self.assertEqual(h.state["attempts"],2)
        self.assertTrue(all(t["reduced"] for t in result(finish(h))["turns"][1:]))

    def test_permanent_removal_excludes_presence_draw_and_further_attacks(self):
        v=fixed("permanent")
        v["raids"].extend([mission(3,3,team="r"),mission(1,4)])
        v["windows"].extend([[3,3],[4,1]])
        h=start(v)
        send(h)
        send(h,"RAID")
        self.assertTrue(h.state["removed"])
        self.assertEqual(h.candidates("CW"),[["SKIP",[]]])
        self.assertEqual("RAID",h.state["phase"])
        out=result(finish(h))
        self.assertEqual(out["attempts"],1)
        self.assertTrue(all(r["dice"]==[] and r["ratings"]["AX"]==2 for r in out["turns"][1:]))

    def test_permanent_versus_general_no_german(self):
        for ed,expected in (("COMMON",None),("GENERAL",1),("CHART",2)):
            h=start(fixed("permanent",edition=ed,german=[False]*4))
            send(h)
            send(h,"RAID")
            pos=h.record()["cursor"]
            send(h)
            if expected is None:
                self.assertEqual(h.state["phase"],"UNRESOLVED")
                self.assertEqual(h.record()["cursor"],pos)
                self.assertFalse(h.candidates("AX"))
                with self.assertRaises(ValueError):
                    result(h)
            else:
                self.assertEqual(h.state["turns"][1]["ratings"]["AX"],expected)

    def test_counter_itself_is_not_silently_its_own_guard(self):
        for policy,expected in (("COMMON",None),("OTHER",False),("SELF",True)):
            v=fixed("guard",guard=policy)
            h=start(v)
            send(h)
            send(h,"RAID")
            self.assertEqual(h.state["raids"][-1]["lost"],expected)
            self.assertEqual(h.state["phase"],"UNRESOLVED" if expected is None else "TURN")
            self.assertEqual(h.state["attempts"],1)
            self.assertEqual(h.state["raids"][-1]["left"],3)

    def test_separate_guard_and_exhaustion_resolve_in_all_profiles(self):
        for patch in (dict(combat=True),dict(hq=True),dict(left=7)):
            v=fixed("guard")
            v["raids"]=[mission(**patch),mission(3)]
            v["windows"].append([3,3])
            h=start(v)
            send(h)
            send(h,"RAID")
            self.assertTrue(h.state["raids"][-1]["lost"])
            self.assertEqual(h.state["dead"],["west"])
            self.assertEqual(h.candidates("CW"),[["SKIP",[]]])
            self.assertEqual(result(finish(h))["attempts"],1)

    def test_guard_presence_hidden_before_roll(self):
        outputs=[]
        for flag in (True,False):
            v=fixed("guard")
            v["raids"][0]["hq"]=flag
            h=start(v)
            send(h)
            outputs.append([h.observe("CW"),h.candidates("CW")])
        self.assertEqual(*outputs)
        self.assertFalse({"rolls","dice","plan","german","guard","hq","combat","seed"}&outputs[0][0].keys())

    def test_scenario_and_campaign_caps(self):
        for campaign,prior,eligible in ((True,2,True),(False,0,True),(False,1,False)):
            v=fixed(campaign=campaign,attempts=prior,entry=[2,2])
            v["raids"].append(mission(3,team="east"))
            v["windows"].append([3,3])
            h=start(v)
            send(h)
            self.assertEqual(["RAID",[]] in h.candidates("CW"),eligible)
            send(h,"RAID" if eligible else "SKIP")
            self.assertEqual(h.candidates("CW"),[["SKIP",[]]])
            self.assertEqual(result(finish(h))["attempts"],prior+int(eligible))

    def test_insufficient_entry_credit_and_no_unconfirmed_target(self):
        for patch in (dict(confirmed=False),dict(left=6)):
            h=start(scene(raids=[mission(**patch)]))
            send(h)
            old=h.record()
            with self.assertRaises(ValueError):
                send(h,"RAID")
            self.assertEqual(h.record(),old)
            self.assertEqual(h.candidates("CW"),[["SKIP",[]]])

    def test_personal_modifier_no_off_table_clamp(self):
        found=False
        for seed in range(150):
            v=fixed()
            v["raids"][0]["personal"]=True
            h=start(v,seed)
            send(h)
            if len(h.candidates("CW"))==1:
                continue
            send(h,"RAID")
            r=h.state["raids"][-1]
            self.assertEqual(r["total"],sum(r["dice"])+1)
            if r["total"]>12:
                self.assertEqual(h.state["phase"],"UNRESOLVED")
                self.assertEqual(h.state["reason"],"UNRESOLVED_DC_TABLE")
                self.assertEqual(r["left"],3)
                found=True
                break
        self.assertTrue(found)

    def test_skipping_does_not_consume_attempts_or_random_numbers(self):
        h=start(fixed())
        send(h)
        i=h.record()["cursor"]
        send(h,"SKIP")
        self.assertEqual(h.record()["cursor"],i)
        self.assertFalse(h.state["raids"])
        self.assertEqual(h.state["attempts"],0)

    def test_stack_bonus_and_command_cap(self):
        f=frame(positions={"u":"x","v":"x"},contact="u",approach="OTHER")
        h=finish(start(scene(escorts=[watch(frames=[frame(),f])])))
        row,=result(h)["escorts"]
        self.assertEqual(row["maximum"],{"u":11,"v":7})
        self.assertEqual(row["effects"][1]["morale"],{"u":3,"v":-1})
        self.assertEqual(row["effects"][1]["retreat_zoc"],True)
        self.assertTrue(row["effects"][1]["react"])
        self.assertFalse(row["effects"][0]["react"])
        self.assertEqual(row["effects"][0]["morale"],{})

    def test_return_to_same_position_does_not_restore_escort(self):
        w=watch(frames=[frame(),frame(post="y",cost=7),frame(cost=7,contact="u",approach="LRDG")])
        h=finish(start(scene(escorts=[w])))
        row,=result(h)["escorts"]
        self.assertEqual(row["maximum"],{"u":8,"v":7})
        self.assertEqual(row["spent"],14)
        self.assertFalse(row["effects"][-1]["react"])
        self.assertFalse(row["effects"][-1]["retreat_zoc"])
        self.assertEqual(row["effects"][-1]["morale"],{"u":3})

    def test_absence_cannot_authorize_any_unit(self):
        for v in (scene(entry=None),scene(entry=[3,2])):
            v["escorts"]=[watch()]
            h=finish(start(v))
            row,=result(h)["escorts"]
            self.assertFalse(row["present"])
            self.assertEqual(row["maximum"],{"u":8,"v":7})
            self.assertEqual(row["effects"][-1]["morale"],{})

    def test_arrival_window_bars_full_stage_bonus(self):
        h=finish(start(scene(entry=[3,1],escorts=[watch(),watch(os=2)])))
        a,b=result(h)["escorts"]
        self.assertEqual([a["maximum"]["u"],b["maximum"]["u"]],[8,11])
        self.assertEqual(a["effects"][-1]["morale"],{"u":3})
        self.assertFalse(h.state["turns"][0]["present"])

    def test_raid_changes_only_later_contacts(self):
        h=start(fixed("permanent",escorts=[watch(),watch(os=3)]))
        send(h)
        self.assertEqual(len(h.state["escorts"]),1)
        send(h,"RAID")
        a,b=result(finish(h))["escorts"]
        self.assertEqual([a["present"],b["present"]],[True,False])
        self.assertEqual([a["maximum"]["u"],b["maximum"]["u"]],[11,8])

    def test_bad_frame_or_omitted_movement_charge(self):
        bad = [frame(cost=15),frame(cost=True),frame(contact="other"),frame(approach="SECRET"),
               frame(positions={"u":"x"}),frame(post="z")]
        for f in bad:
            with self.assertRaises(ValueError):
                start(scene(escorts=[watch(frames=[frame(),f])]))
        with self.assertRaises(ValueError):
            start(scene(escorts=[watch(units={"u":[3,4],"v":[1,0]})]))

    def test_reject_invalid_or_simultaneous_contract(self):
        for patch in (dict(preset="CW"),dict(first=True),dict(last=112),dict(entry=[2,1]),
                      dict(arrival=[3,0]),dict(german=[1]*4),dict(german=[True]),
                      dict(raids=[mission(),mission()]),dict(raids=[mission(4)]),
                      dict(raids=[mission(1)],escorts=[watch()]),dict(guard="ALWAYS"),
                      dict(escorts=[watch(6),watch(3)]),dict(raids=[mission(left=True)]),
                      dict(raids=[mission(team="HQ")]),dict(rules=rules(rommel=["no"]*10)),
                      dict(rules=rules(cw=[[1,4,1],[4,111,1]])),dict(rules=rules(cpa_bonus=-1)),
                      dict(proof="none"),dict(edition="APPLIED"),dict(extra=1)):
            with self.assertRaises(ValueError,msg=str(patch)):
                start(scene(**patch))

    def test_incomplete_and_changed_receipts_rejected(self):
        h=start(fixed())
        send(h)
        with self.assertRaises(ValueError):
            result(h)
        send(h,"RAID")
        finish(h)
        cp=h.checkpoint()
        self.assertEqual(engine.restore(cp,expected=digest(cp)).state,h.state)
        for key,value in (("attempts",0),("pending",1),("removed",True),("turns",[]),
                          ("raids",[]),("phase","TURN"),("ledger",[])):
            with self.assertRaises(ValueError):
                m.validate(h.state|{key:value})
        for field in ("events","tip","state","cursor"):
            c=deepcopy(cp)
            c["record"][field]=[]
            with self.assertRaises(ValueError):
                m.release(c,expected=digest(c))
        self.assertFalse(result(h)["strict"])
        self.assertFalse(h.disposition().ranked)
        with self.assertRaises(ValueError):
            engine.Engine(m.name,h.state,1)

    def test_no_player_override(self):
        h=start(fixed())
        with self.assertRaises(ValueError):
            h.submit("forced",0,"CW","TURN",[])
        with self.assertRaises(ValueError):
            h.submit("bad",0,"AX","TURN",[1])
        send(h)
        with self.assertRaises(ValueError):
            h.submit("bad",0,"CW","RAID",[])
        self.assertEqual(h.version,1)

    def test_credit_limit_includes_fractional_movement(self):
        for left in (21,"41/2","0/0","1e9","-1/2"):
            with self.assertRaises(ValueError):
                start(scene(raids=[mission(left=left)]))
        for left in ("13/2","15/2",20):
            h=start(scene(raids=[mission(left=left)],rules=rules(absent_sum=2,rommel=["no"]*11)))
            send(h)
            if left=="13/2":
                self.assertEqual(h.candidates("CW"),[["SKIP",[]]])
            else:
                send(h,"RAID")
                self.assertFalse(h.state["dead"])
                self.assertEqual(h.state["raids"][0]["left"],"1/2" if left=="15/2" else 13)

    def test_exact_escort_mileage(self):
        for last in ("27/2","29/2"):
            w=watch(frames=[frame(),frame(post="y",cost="1/2"),frame(cost=last)])
            if last=="29/2":
                with self.assertRaises(ValueError):
                    start(scene(escorts=[w]))
            else:
                row,=result(finish(start(scene(escorts=[w]))))["escorts"]
                self.assertEqual(row["spent"],14)

    def test_invalid_second_draw_keeps_state(self):
        s=start().state
        initial=deepcopy(s)
        for second in (None,False,7,-1,"2"):
            stream=iter([1,second])
            with self.assertRaises(ValueError):
                m.apply(s,"AX","TURN",[],lambda n:next(stream))
            self.assertEqual(s,initial)

    def test_prior_attempts_must_fit_elapsed_time(self):
        for extra in (dict(entry=None),dict(entry=[3,1]),dict(entry=[3,3]),
                      dict(first=1,last=4),dict(entry=[2,3],attempts=2)):
            with self.assertRaises(ValueError):
                start(scene(**({"attempts":1}|extra)))
        self.assertEqual(start(scene(entry=[2,3],attempts=1)).state["attempts"],1)
        for r in (rules(morale_bonus=2),rules(temporary=3)):
            with self.assertRaises(ValueError):
                start(scene(rules=r))

    def test_public_window_with_or_without_mission(self):
        observations=[]
        for raids in ([],[mission(confirmed=False)],[mission(left=0)],[mission()]):
            h=start(scene(windows=[[3,2]],raids=raids))
            send(h)
            observations.append([h.observe("AX"),h.candidates("AX")])
            send(h,"SKIP")
        self.assertTrue(all(x==observations[0] for x in observations))
        for windows in ([],[[3,2],[3,2]],[[3,1],[3,2]],[[3,3],[3,2]],[[3,2],[3,4]]):
            with self.assertRaises(ValueError):
                start(scene(windows=windows,raids=[mission()],escorts=[watch()]))
