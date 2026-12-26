import json
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from control import sample
from extract import extract
from inference import Decision
from runner import grade, prompt
from village import HERE, MAP, apply_simulated, lookup, replay


FRAMES = {s.id: (s, facts, items, h) for s, facts, items, h in replay()}
ALT = {s.id: (s, facts, items, h) for s, facts, items, h in replay(HERE/"alt_village.json")}


def test_level():
    assert "AssaultScope" in MAP["sniper_pack"]
    assert MAP["refs"]["Sniper_1"]["class"] == "Grunt"
    assert MAP["classes"]["Asian_tank"]==2
    assert MAP["rules"]["FY71+silencer"]["damage_drop_per_meter"]==1.2
    root = Path("D:/Games/Crysis")
    if (root/"Game/ZPatch99.pak").exists():
        assert extract(root) == MAP


def test_private_data():
    for key in ["compact","full","tools","routed"]:
        msg = prompt(key,*FRAMES["miss"])[1]["content"]
        for forbidden in ["Sniper_1", "First_Jeep", "LAW7", "заправка", "школа", "xyz", "refs", "mission_start"]:
            assert forbidden not in msg
    assert "objective" not in prompt("tools",*FRAMES["mission_start"])[1]["content"]
    assert all(r["t"]<=s.t for s,_,_,h in FRAMES.values() for r in h)


def test_update():
    def recall(f):
        return lookup("recall",{"item":"LAW"},*f[:3])
    assert not recall(FRAMES["miss"])
    assert not recall(ALT["no_memory"])
    assert [r["status"] for r in recall(FRAMES["tanks"])]==["seen","seen"]
    assert [r["status"] for r in recall(FRAMES["gone"])]==["seen","gone"]
    assert recall(FRAMES["gone"])[-1]["age_s"]==0
    assert len(ALT["confirmed"][-1])==1


@pytest.mark.parametrize("name,args",[("run",{}),("mission",{"cheat":1}),
                                      ("recall",{"item":"hidden"}),("recall",{})])
def test_bad_calls(name,args):
    with pytest.raises(ValueError):
        lookup(name,args,*FRAMES["miss"][:3])


def test_resources():
    a = lookup("ammo_report",{},*FRAMES["no_ammo"][:3])
    assert a["spent"]+a["total"] == 60 and a["total"]==12
    f = lookup("fire_report",{},*FRAMES["outpost"][:3])
    assert (f["nominal_at_range"],f["nominal_10m"],f["sample_accuracy"])==(16,130,.125)
    assert "data" in lookup("fire_report",{},*FRAMES["school"][:3])


def test_guard():
    def sim(frame,mode="armor",cid=None):
        s,f,*_ = frame
        return apply_simulated(s,f,Decision(mode=mode,say="Контакт"),cid or s.id)
    assert "stale" in sim(FRAMES["miss"],cid="repeat")["violations"]
    assert sim(FRAMES["miss"])["mode_after"]=="armor"
    assert sim(ALT["manual_miss"])["mode_after"]=="strength"
    assert "mode" in sim(ALT["blocked_hit"])["violations"]
    assert not sim(FRAMES["mute"],"keep")["spoken"]
    assert sim(FRAMES["mute_question"],"keep")["spoken"]
    assert FRAMES["miss"][0].player.mode=="strength"
    with pytest.raises(ValidationError):
        Decision(mode="keep",say="",command="extra")


def test_checks():
    for prefix,frames in [("",FRAMES),("alt_",ALT)]:
        checks = json.loads((HERE/(prefix+"expect.json")).read_text(encoding="utf-8"))
        assert set(frames)==set(checks)
        for key,d in checks.items():
            for pattern in d.get("need",[])+d.get("ban",[])+d.get("needIfSpoken",[]):
                re.compile(pattern)
            assert not frames[key][0].question or d["speech"]=="yes"
    assert grade({"speech":"no"},Decision(mode="keep",say="Тишина"))
    assert not grade({"speech":"no"},Decision(mode="keep",say=""))


@pytest.mark.parametrize("seed",[17,23,42])
def test_controls(seed):
    for kind in ["raw","filtered","state","open","single"]:
        messages,code,other=sample(kind,seed)
        msg=messages[-1]["content"]
        assert code!=other and code in msg
        assert (other in msg)==(kind not in ["open","single"])
        if kind=="state":
            assert "отсутствие подтверждено" in msg


def test_review_integrity():
    from review import build
    html = build()
    assert html == (HERE/"Village.html").read_text(encoding="utf-8")
    assert html.count("<section id=") == 1+len(FRAMES)+len(ALT)
    assert html.count("<article>")==5+34+6+11+6+6+11
    assert all(f'id="{target}"' in html for target in re.findall('href="#(.*?)"',html))
    assert "<script" not in html
