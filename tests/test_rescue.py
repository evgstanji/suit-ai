from experiments.rescue_proto.intent import rules
from experiments.rescue_proto.rescue import BASE, JAM, Suit
from experiments.rescue_proto.rescue_demo import Tail, validated

POS = "[CoopPos] server: Nomad=(0,0,0)hp200"
LOOK = "[CoopProp] Nomad's left hand: a weapon or item (looks at Ammo/Multiple.shotgunshell3, 2.1 m)"
HIT = "[Coop] HIT player Nomad by First_Hut_Jeep_2 weapon=VehicleShiTenV2 type=bullet dist=58 x0.86 dmg=84.0 hp 200->110"


def test_jammer():
    s = Suit(landmark=(3, 4, 0))
    s.feed(POS)
    assert "5 м" not in s.call("jammer")
    s.feed(f"[CoopObjective] {JAM} -> activated (@Rescue_Task_Destroy_Jammer)")
    assert "5 м" in s.call("jammer")
    s.feed(f"[CoopObjective] {JAM} -> completed (@Rescue_Task_Destroy_Jammer)")
    assert "базу" in s.feed(
        f"[CoopObjective] {BASE} -> activated (@Rescue_Task_Infiltrate_Base)"
    )
    assert "уничтожена" in s.call("jammer") and "5 м" not in s.call("jammer")


def test_prop_not_pickup():
    s = Suit()
    assert not s.call("watch_shells", explicit=False)
    assert not s.watches
    s.call("watch_shells")
    assert not s.feed(LOOK.replace("Nomad", "Psycho"))
    assert not s.feed(LOOK.replace("shotgunshell3", "bullet2"))
    assert "2.1" in s.feed(LOOK)
    assert not s.feed(LOOK)
    assert "не подтверждено" in s.call("recall_shells")
    s.call("watch_grenade")
    s.feed("[CoopSave] loading coop_checkpoint_ABC")
    assert not s.seen and not s.watches


def test_no_omniscience():
    s = Suit()
    assert not s.feed(
        "[CXP_AI_COMBAT] X: rifle fire requested at Nomad, 41/49 m, mode 1"
    )
    assert not s.feed(HIT.replace("Nomad", "Psycho"))
    assert not s.last
    assert "58 м" in s.feed(HIT)
    assert not s.feed(HIT)
    assert "Направление неизвестно" in s.call("last_hit")
    s.feed(POS)
    s.feed(POS)
    assert not s.call("last_hit", explicit=False)
    assert "57" in s.feed(HIT.replace("200->110", "117->57"))
    assert not s.feed(HIT.replace("200->110", "58->-12 KILLED"))
    assert not s.last


def test_mute_and_cancel():
    s = Suit(hints=False)
    s.call("watch_shells")
    assert not s.feed(LOOK)
    assert not s.feed(HIT)
    assert "58 м" in s.call("last_hit")
    s.call("cancel")
    s.hints = True
    assert not s.feed(LOOK)


def test_tail(tmp_path):
    path = tmp_path / "Game.log"
    t, s = Tail(path), Suit()
    assert not list(t.read(s))
    path.write_bytes((POS + "\n" + HIT + "\n").encode())
    assert not list(t.read(s)) and s.hp == 110
    s.call("watch_shells")
    with path.open("ab") as f:
        f.write(LOOK.encode())
        f.flush()
        assert not list(t.read(s))
        f.write(b"\n")
    assert len(list(t.read(s))) == 1
    assert not list(t.read(s))
    path.write_bytes(b"Log Started at new round\n")
    assert not list(t.read(s)) and not s.seen and not s.hp


def test_utterances():
    for text in (
        "Эээ, блять!",
        "Я съебываюсь!",
        "Пошел ты нахуй Пророк",
        "Никита меня уже заебал",
        "Ну вот нахуя так делать?",
        "Не сообщай про патроны для дробовика",
    ):
        assert rules(text) == "ignore"
    assert rules("Где эта ебаная глушилка?") == "jammer"
    assert rules("Откуда этот долбаеб стреляет?") == "last_hit"
    assert rules("Костюм, маякни, если увидишь патроны для дробовика") == "watch_shells"
    assert rules("Где видел дробовик?") == "recall_shotgun"


def test_no_false_jammer_or_ambient_write():
    assert validated("jammer", "ignore", False) == "ignore"
    assert validated("watch_shells", "watch_shells", False) == "ignore"
    assert validated("cancel", "ignore", True) == "ignore"
    assert validated("watch_shells", "watch_shells", True) == "watch_shells"
    assert validated("jammer", "jammer", False, False) == "ignore"
    assert validated("last_hit", "ignore", True, False) == "last_hit"
