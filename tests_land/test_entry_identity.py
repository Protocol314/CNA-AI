"""DZ. Distinguish the scan, arrival ruling and campaign evidence."""
from copy import deepcopy
from itertools import permutations,product
import unittest

from land import entry_identity as m
from land.kernel import digest


def sample():
    ids={}
    reads={}
    for i,k in enumerate("abc",1):
        at=[1,1] if i==1 else [i,1]
        ids[k]=dict(face="f"+k,position=[1,i,1],locator=["book",i,1,1],
                    legacy=at.copy(),expected=at.copy(),use="OPENING" if i==1 else "FUTURE",
                    events=[["start","initial",at.copy()]] if i==1 else [])
        reads[k]=dict(face="f"+k,position=[1,i,1],locator=["book",i,1,1],
                      piece=[k,"post","platoon","line",False],
                      line=[k,k,"post","platoon","line",False,at.copy()],patches=[])
    return dict(proof=digest("base"),readers=[digest("desk"),digest("other")],
                index=ids,first=reads,second=deepcopy(reads),authorized={})


def ruling(v,key,field,old,new,ticket="note"):
    for side in ("first","second"):
        v[side][key]["patches"].append(deepcopy([ticket,field,old,new]))
    v["authorized"][ticket]=[key,v["index"][key]["face"],field,old,new]


def resolve(v):
    return m.resolve(v,expected=digest(v))


def row(v,k="a"):
    return resolve(v)["entries"][k]


class Identity(unittest.TestCase):
    def test_no_new_arrival_from_date(self):
        r=resolve(sample())
        self.assertEqual(r["opening"],["a"])
        self.assertEqual(r["entries"]["a"]["events"],["start"])
        self.assertEqual(r["entries"]["b"]["events"],[])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertFalse(r["activated"])

    def test_scan_is_not_the_correction(self):
        v=sample()
        v["index"]["a"]["legacy"]=[8,3]
        for t in ("first","second"):
            v[t]["a"]["line"][-1]=[6,2]
        self.assertEqual(row(v)["reason"],"DATE")
        ruling(v,"a","date",[6,2],[1,1])
        r=row(v)
        self.assertEqual(r["status"],"JOINED")
        self.assertEqual([r[k] for k in ("legacy","printed","at")],[[8,3],[6,2],[1,1]])
        self.assertEqual(r["events"],["start"])

    def test_no_legacy_reinforcement_or_early_return(self):
        v=sample()
        for kind,time in (("arrive",[5,2]),("initial",[1,1])):
            v["index"]["a"]["events"].append(["later",kind,time])
            self.assertEqual(row(v)["reason"],"EVENT")
            self.assertFalse(resolve(v)["opening"])
            v["index"]["a"]["events"].pop()

    def test_same_parent_and_distinct_printed_abbreviation(self):
        v=sample()
        for t in ("first","second"):
            v[t]["a"]["line"][1]="b"
        self.assertEqual(row(v)["label"],"NAME_ONLY")
        for t in ("first","second"):
            v[t]["a"]["piece"][1]="foreign"
        self.assertEqual(row(v)["reason"],"IDENTITY")

    def test_distinct_designation_but_correct_abbreviation(self):
        v=sample()
        for t in ("first","second"):
            v[t]["a"]["line"][0]="other"
        self.assertEqual(row(v)["label"],"SHORT")

    def test_no_name_match(self):
        v=sample()
        for t in ("first","second"):
            v[t]["a"]["piece"][0]="foreign"
        self.assertEqual(row(v)["reason"],"IDENTITY")

    def test_same_number_different_size_or_type(self):
        for i,value in ((2,"hq"),(3,"battery"),(4,True)):
            v=sample()
            for t in ("first","second"):
                v[t]["a"]["piece"][i]=value
            self.assertEqual(row(v)["reason"],"IDENTITY")

    def test_stripe_and_symbol_fixes_are_local(self):
        v=sample()
        for t in ("first","second"):
            v[t]["a"]["line"][5]=True
            v[t]["b"]["piece"][3]="other"
        self.assertFalse(resolve(v)["opening"])
        ruling(v,"a","stripe",False,True)
        self.assertEqual(row(v,"b")["status"],"UNRESOLVED")
        ruling(v,"b","symbol","other","line","arm")
        self.assertEqual(resolve(v)["pending"],[])
        self.assertEqual(row(v,"b")["tickets"],["arm"])

    def test_ship_cannot_receive_land_grant(self):
        v=sample()
        actor=v["index"]["a"]
        actor.update(use="NAVAL",events=[])
        for t in ("first","second"):
            r=v[t]["a"]
            r["piece"][3]=r["line"][4]="naval"
            r["line"][-1]=None
        self.assertEqual(row(v)["status"],"JOINED")
        self.assertFalse(resolve(v)["opening"])
        self.assertIsNone(row(v)["at"])
        actor["use"]="OPENING"
        self.assertEqual(row(v)["status"],"UNRESOLVED")

    def test_wrong_temporal_scope(self):
        v=sample()
        v["index"]["a"].update(events=[],use="FUTURE")
        v["index"]["b"]["use"]="OPENING"
        self.assertEqual(resolve(v)["pending"],["a","b"])

    def test_independent_disagreement_blocks_only_its_record(self):
        v=sample()
        v["second"]["b"]["line"][0]="x"
        self.assertEqual(row(v,"b")["reason"],"READING")
        self.assertEqual(resolve(v)["opening"],["a"])

    def test_no_unapproved_or_cross_target_patch(self):
        v=sample()
        ruling(v,"a","date",[1,1],[3,2])
        for target in (["a","fb"],["b","fb"]):
            v["authorized"]["note"][:2]=target
            with self.assertRaises(ValueError):
                resolve(v)
        v["authorized"]={}
        with self.assertRaises(ValueError):
            resolve(v)

    def test_wrong_before_value_or_unsupported_field(self):
        for arg in (("date",[2,3],[1,1]),("stripe",True,False),("stripe",False,1),
                    ("parent","post","x"),("symbol","line","line")):
            v=sample()
            ruling(v,"a",*arg)
            with self.assertRaises(ValueError):
                resolve(v)

    def test_two_patches_to_one_field(self):
        v=sample()
        ruling(v,"a","stripe",False,True)
        ruling(v,"a","stripe",True,False,"reverse")
        with self.assertRaises(ValueError):
            resolve(v)

    def test_duplicate_event_position_or_origin(self):
        for key in ("events","locator","position","face"):
            v=sample()
            for view in ("index","first","second"):
                if key in v[view]["b"]:
                    v[view]["b"][key]=deepcopy(v[view]["a"][key])
            with self.assertRaises(ValueError):
                resolve(v)

    def test_no_partial_or_swapped_reads(self):
        v=sample()
        v["first"]["a"]["face"]="fb"
        with self.assertRaises(ValueError):
            resolve(v)
        del v["first"]["a"]
        with self.assertRaises(ValueError):
            resolve(v)

    def test_independent_sources(self):
        v=sample()
        v["readers"]*=2
        with self.assertRaises(ValueError):
            resolve(v)
        v=sample()
        v["readers"][1]=v["readers"][0]
        with self.assertRaises(ValueError):
            resolve(v)
        v=sample()
        v["second"]["a"]["piece"]=v["first"]["a"]["piece"]
        with self.assertRaises(ValueError):
            resolve(v)

    def test_unreadable_time_and_invalid_stage(self):
        for at in (None,[1,False],[0,1],[112,1],[1,4],"D"):
            v=sample()
            v["index"]["a"]["expected"]=at
            with self.assertRaises(ValueError):
                resolve(v)

    def test_original_remains_immutable(self):
        v=sample()
        u=deepcopy(v)
        r=resolve(v)
        seal=r.pop("seal")
        self.assertEqual(seal,digest(r))
        self.assertEqual(v,u)
        r["entries"]["a"]["at"][1]=3
        self.assertEqual(v,u)
        with self.assertRaises(ValueError):
            m.resolve(v,expected=digest(r))

    def test_counter_equivalence_is_not_identity(self):
        v=sample()
        for t in ("first","second"):
            for field in ("piece","line"):
                v[t]["b"][field][0]="a"
        self.assertEqual(resolve(v)["pending"],["a","b"])

    def test_extra_patch_outside_scope(self):
        v=sample()
        v["authorized"]["note"]=["a","fa","stripe",False,True]
        with self.assertRaises(ValueError):
            resolve(v)

    def test_ambiguous_interchange_with_unused_alternative(self):
        v=sample()
        for side in ("first","second"):
            x=v[side]
            x["a"]["line"][1]="b"
            x["b"]["line"][1]="a"
            x["c"]["line"][1]="b"
        self.assertEqual(resolve(v)["pending"],["a","b"])
        self.assertFalse(resolve(v)["opening"])

    def test_three_way_interchange(self):
        v=sample()
        for side in ("first","second"):
            for i,j in zip("abc","bca"):
                v[side][i]["line"][1]=j
        self.assertEqual(resolve(v)["pending"],["a","b","c"])

    def test_matching_question_marks_cannot_supply_evidence(self):
        for field in range(4):
            v=sample()
            for side in ("first","second"):
                v[side]["a"]["piece"][field]="?"
                v[side]["a"]["line"][field+1]="?"
            self.assertEqual(row(v)["reason"],"UNREAD")

    def test_no_opening_from_undocumented_slot(self):
        v=sample()
        v["index"]["a"]["events"]=[]
        self.assertEqual(row(v)["reason"],"EVENT")
        v["index"]["a"]["deployment"]=digest("confirmed setup")
        self.assertEqual(resolve(v)["opening"],["a"])
        self.assertEqual(row(v)["events"],[])

    def test_all_cross_labels_against_permutations(self):
        keys="abc"
        for labels in product(keys,repeat=3):
            v=sample()
            for k,tag in zip(keys,labels):
                for side in ("first","second"):
                    v[side][k]["line"][1]=tag
            ambiguous=set()
            for order in permutations(keys):
                if all(x in (k,t) for k,t,x in zip(keys,labels,order)):
                    ambiguous.update(k for k,x in zip(keys,order) if k!=x)
            self.assertEqual(resolve(v)["pending"],sorted(ambiguous))

    def test_future_event_must_match_its_slot(self):
        v=sample()
        b=v["index"]["b"]
        b["events"]=[["b1","initial",[2,1]]]
        self.assertEqual(row(v,"b")["reason"],"EVENT")
        b["events"]=[["b1","arrive",[2,1]]]
        self.assertEqual(row(v,"b")["status"],"JOINED")
