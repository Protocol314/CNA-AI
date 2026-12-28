"""EQ. Development-only personnel tests with artificial profile and receipt chains."""
from copy import deepcopy
import unittest

from land import opening_ready as m,opening_grades
from land.kernel import digest
from tests_land.test_characteristics import entry,read
from tests_land.test_opening_grades import unit,head,setup
from tests_land.test_opening_stacks import record


def seal(v,key="seal"):
    v[key]=digest({k:x for k,x in v.items() if k!=key})
    return v


def refresh(v):
    b=v["base"]
    army=v["army"]
    grades=opening_grades.assess(army,expected=digest(army))
    b["roots"]=grades["pieces"]
    delivered={}
    for k,u in army["units"].items():
        r=b["units"].setdefault(k,dict(service=record(u),received=[0]*3,extra=None))
        h=k
        while army["units"][h]["attached"]:
            h=army["units"][h]["attached"]
        r.update(unit=deepcopy(u),grade=grades["grades"][k],controller=h)
        delivered.setdefault(h,[0]*3)
        for i,n in enumerate(r["received"]):
            delivered[h][i]+=n
    for k,r in b["units"].items():
        r["controlled"]=delivered.get(k,[0]*3)
    for k,d in v["loads"]["units"].items():
        d["source"]=seal(v["arrival"]["units"][k],"receipt")["receipt"]
        q=v["marks"]["units"][k]
        q["loadout"]=digest(d)
        seal(q)
    for key in ("marks","loads"):
        v[key]["seal"]=digest(v[key]["units"])
    v["catalog"]["seal"]=digest(v["catalog"]["index"])
    seal(v["identity"])
    seal(b)
    return v


def packet():
    common=dict(activated=False,strict="UNRESOLVED")
    army=setup()
    army.update(singles={},units={"a":head("a","division",[2]),
               "b":unit("b","battalion","line","a","a"),
               "c":unit("c","battalion","line"),"d":unit("d","battalion","line")})
    proof=digest("reader")
    v=dict(army=army,proof=digest("host"),
           base=dict(units={},stop=digest("capacity"),date=[1,1],special={},omitted={},
                     holds=["ENTRY"],**common),school=dict(students=[],teacher=None,proof=proof),
           identity=dict(proof=proof,opening=[],pending=[],entries={},**common),
           arrival=dict(evidence=proof,units={},**common),loads=dict(units={},**common),
           marks=dict(units={},proof=proof,**common),catalog=dict(index={"CW":{}},strict="UNRESOLVED"))
    for k,u in army["units"].items():
        u["side"]="CW"
        u["at"]="A0101"
        h=k=="a"
        role="HQ" if h else "INB"
        prof=read(entry(k,cpa="14",maximum="8",role=role),"CW")
        v["catalog"]["index"]["CW"][k]=prof
        v["marks"]["units"][k]=dict(subject=k,proof=proof,role=role,face=u["physical"],
                issues=[],mark="DH9" if h else "B2",stack=9 if h else 2,hq=h,garrison=False,
                grade=u["grade"],level=u["level"],engineer=False,shell=7 if h else 0)
        v["loads"]["units"][k]=dict(nation="CW",code=k,pace=14,audit="NONE",issues=[],lots=[],toe=8)
        v["arrival"]["units"][k]=dict(source=dict(side="CW",physical=u["physical"],at=[1,1],
                locator=["sample",2,1,ord(k)],review=False),code=k,kind="NORMAL",toe=None,
                subject=k,activated=False,evidence=proof,printing=dict(basic=2,entry=0,code=k,strength="N"),
                morale=[2,0],lots=[])
    return refresh(v)


def correct(v,k="c"):
    v["marks"]["units"][k]["issues"]=["IDENTITY","ENTRY_REVIEW"]
    v["loads"]["units"][k]["issues"]=["REVIEW","DATE"]
    v["army"]["units"][k]["holds"]=["ENTRY_REVIEW","IDENTITY"]
    v["identity"]["entries"][k]=dict(use="OPENING",legacy=[3,1],printed=[3,1],at=[1,1],
                piece=[k,"-","II","line",False],face="f"+k,tickets=["case"],reason=None,status="JOINED")
    v["identity"]["opening"].append(k)
    v["arrival"]["units"][k]["source"].update(at=[3,1],review=True)
    return refresh(v)


def course(v):
    for k in ("a","b"):
        v["army"]["units"][k]["holds"].append("TRAINING")
    v["school"].update(students=["a","b"],teacher="c")
    return refresh(v)


def screen(v):
    return m.screen(v,expected=digest(v))


class Screen(unittest.TestCase):
    def setUp(self):
        self.v=packet()

    def test_personnel(self):
        r=screen(self.v)
        self.assertEqual(r["roots"]["a"]["members"],["a","b"])
        self.assertEqual([k for k,t in r["roots"].items() if t["foot"]],["c","d"])
        self.assertEqual(r["units"]["b"]["morale"],[2,0])
        self.assertEqual(r["roots"]["a"]["rates"],[14])
        self.assertEqual(r["strict"],"UNRESOLVED")
        self.assertFalse(r["activated"])
        self.assertEqual(r.pop("seal"),digest(r))

    def test_development_only(self):
        v=correct(self.v)
        r=screen(v)
        self.assertEqual(r["units"]["c"]["resolved"],["ENTRY_REVIEW","IDENTITY"])
        self.assertEqual(r["units"]["c"]["pending"],[])
        self.assertEqual(r["units"]["c"]["tickets"],["case"])
        self.assertFalse(r["roots"]["c"]["foot"])
        self.assertEqual(r["carry"],["ENTRY"])

    def test_scope(self):
        v=correct(self.v)
        v["loads"]["units"]["c"]["issues"].append("SPLIT")
        v["army"]["units"]["c"]["holds"].append("SUPERIOR")
        r=screen(refresh(v))
        self.assertEqual(r["units"]["c"]["pending"],["ENTRY_REVIEW","SUPERIOR"])

    def test_unrelated_entry(self):
        v=correct(self.v)
        v["identity"]["entries"]["c"]["face"]="fd"
        with self.assertRaisesRegex(ValueError,"EQ_PAIR"):
            screen(refresh(v))

    def test_original_date(self):
        v=correct(self.v)
        v["identity"]["entries"]["c"]["legacy"]=[2,1]
        with self.assertRaisesRegex(ValueError,"EQ_LEGACY"):
            screen(refresh(v))

    def test_date_without_ticket(self):
        v=correct(self.v)
        v["identity"]["entries"]["c"]["tickets"]=[]
        with self.assertRaisesRegex(ValueError,"EQ_TICKET"):
            screen(refresh(v))

    def test_reused_ticket(self):
        with self.assertRaisesRegex(ValueError,"EQ_TICKET"):
            screen(correct(correct(self.v),"d"))

    def test_full_class(self):
        v=course(self.v)
        r=screen(v)
        self.assertTrue(r["course"]["colocated"])
        self.assertEqual(r["roots"]["a"]["held"],["a","b"])
        self.assertEqual(r["course"]["students"],["a","b"])
        v["army"]["units"]["c"]["at"]="A0102"
        self.assertFalse(screen(refresh(v))["course"]["colocated"])

    def test_instructor(self):
        v=course(self.v)
        v["school"]["teacher"]="b"
        with self.assertRaisesRegex(ValueError,"EQ_TEACHER"):
            screen(v)

    def test_missing_student(self):
        v=course(self.v)
        v["school"]["students"].pop()
        with self.assertRaisesRegex(ValueError,"EQ_STUDENTS"):
            screen(v)

    def test_official_unavailable(self):
        for key in ("marks","arrival","loads","base","identity"):
            v=packet()
            v[key]["activated"]=True
            with self.assertRaises(ValueError):
                screen(refresh(v))

    def test_speed(self):
        self.v["loads"]["units"]["b"]["pace"]=17
        with self.assertRaisesRegex(ValueError,"EQ_PACE"):
            screen(refresh(self.v))

    def test_morale(self):
        self.v["arrival"]["units"]["b"]["morale"]=[2,2]
        with self.assertRaisesRegex(ValueError,"EQ_MORALE"):
            screen(refresh(self.v))

    def test_shell(self):
        self.v["army"]["units"]["c"]["current"]=2
        with self.assertRaisesRegex(ValueError,"EQ_STRENGTH"):
            screen(refresh(self.v))
        self.v["loads"]["units"]["c"]["toe"]=2
        r=self.v["arrival"]["units"]["c"]
        r.update(kind="UNDER",toe=2)
        r["printing"]["strength"]="U2"
        self.assertFalse(screen(refresh(self.v))["roots"]["c"]["foot"])

    def test_flags(self):
        for flag in (dict(received=[0,1,0]),dict(extra={"qty":1})):
            v=packet()
            v["base"]["units"]["c"].update(flag)
            self.assertFalse(screen(refresh(v))["roots"]["c"]["foot"])
        for field in ("assigned","at"):
            v=packet()
            v["army"]["units"]["c"][field]="a" if field=="assigned" else "BOX/BASE"
            self.assertFalse(screen(refresh(v))["roots"]["c"]["foot"])

    def test_missing_member(self):
        del self.v["marks"]["units"]["b"]
        with self.assertRaisesRegex(ValueError,"EQ_ROSTER"):
            screen(self.v)

    def test_source(self):
        v=self.v
        v["loads"]["units"]["c"]["source"]=digest("unrelated")
        v["loads"]["seal"]=digest(v["loads"]["units"])
        with self.assertRaisesRegex(ValueError,"EQ_FACE"):
            screen(v)

    def test_wrong_formation(self):
        b=self.v["base"]
        b["units"]["b"]["controller"]="b"
        seal(b)
        with self.assertRaisesRegex(ValueError,"EQ_CONTROL"):
            screen(self.v)

    def test_truck_receipt(self):
        b=self.v["base"]
        b["units"]["a"]["controlled"][0]=1
        seal(b)
        with self.assertRaisesRegex(ValueError,"EQ_RECEIPTS"):
            screen(self.v)

    def test_alias(self):
        original=deepcopy(self.v)
        r=screen(self.v)
        r["units"]["b"]["morale"][0]=7
        r["carry"].clear()
        self.assertEqual(original,self.v)

    def test_borrowed_characteristics(self):
        v=self.v
        v["catalog"]["index"]["CW"]["f"]=read(entry("f",cpa="99",maximum="8"),"CW")
        v["loads"]["units"]["c"].update(code="f",pace=99)
        with self.assertRaisesRegex(ValueError,"EQ_CODE"):
            screen(refresh(v))

    def test_unrecorded_future(self):
        v=self.v
        v["arrival"]["units"]["c"]["source"]["at"]=[7,2]
        with self.assertRaisesRegex(ValueError,"EQ_DATE"):
            screen(refresh(v))

    def test_pending_member(self):
        v=self.v
        v["identity"]["pending"]=["c"]
        with self.assertRaisesRegex(ValueError,"EQ_OPENING"):
            screen(refresh(v))

    def test_blank_identifier(self):
        for bad in (dict(piece=[None]*4+[False]),dict(printed=None),dict(at=[True,1])):
            v=correct(packet())
            v["identity"]["entries"]["c"].update(bad)
            with self.assertRaisesRegex(ValueError,"EQ_PAIR"):
                screen(refresh(v))

    def test_held_for_possible_class(self):
        v=course(self.v)
        self.assertFalse(screen(v)["roots"]["c"]["foot"])
        v["army"]["units"]["c"]["at"]="A0102"
        self.assertFalse(screen(refresh(v))["roots"]["c"]["provisional"])

    def test_cohort_constraints(self):
        for field in ("motor","pure","zero_plus"):
            v=packet()
            v["base"]["units"]["c"]["service"][field]=True
            self.assertFalse(screen(refresh(v))["roots"]["c"]["provisional"])
        v=packet()
        v["army"]["units"]["c"]["at"]="WAREHOUSE"
        with self.assertRaisesRegex(ValueError,"EQ_LOCATION"):
            screen(refresh(v))

    def test_unknown_motor_is_not_confirmed(self):
        v=self.v
        v["base"]["units"]["c"]["service"]["motor"]=None
        row=screen(refresh(v))["roots"]["c"]
        self.assertFalse(row["foot"])
        self.assertTrue(row["provisional"])

    def test_weapon_count(self):
        for n in (-1,0,True,None,1):
            v=packet()
            r=dict(qty=n,model="G",fields=dict(cpa=14),restriction=None)
            a=v["arrival"]["units"]["c"]
            d=v["loads"]["units"]["c"]
            a["lots"]=[["G",n,None]]
            d.update(audit="CHECKED",lots=[r])
            if type(n) is int and n==1:
                d["lots"].append(deepcopy(r))
                a["lots"].append(["G",n,None])
            with self.assertRaisesRegex(ValueError,"EQ_EQUIPMENT"):
                screen(refresh(v))

    def test_inconsistent_headcount(self):
        self.v["loads"]["units"]["c"]["toe"]=5
        self.v["army"]["units"]["c"]["current"]=5
        with self.assertRaisesRegex(ValueError,"EQ_AMOUNT"):
            screen(refresh(self.v))

    def test_pin(self):
        with self.assertRaisesRegex(ValueError,"EQ_PIN"):
            m.screen(self.v,expected=digest(None))
