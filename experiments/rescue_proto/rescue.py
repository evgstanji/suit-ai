"""Read-only Rescue companion. All state belongs to one player and one timeline."""

import re
from dataclasses import dataclass, field
from math import dist
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

Point = tuple[float, float, float]
JAM = "Rescue.Objective_03"
BASE = "Rescue.Objective_04"
GOALS = {JAM: "Уничтожить глушилку.", BASE: "Проникнуть на базу."}
ITEMS = {
    "shells": ("Патроны для дробовика", r"Ammo/Multiple\.shotgunshell\d+"),
    "shotgun": ("Дробовик", r"Shotgun\d+"),
    "launcher": ("Подствольник", r"Attachments\.GrenadeLauncher\d+"),
    "grenade": ("Осколочная граната", r"Weapons\\Explosives\.explosivegrenade\d+"),
}
WEAPONS = {
    "VehicleShiTenV2": "Турель",
    "ShiTen": "Пулемёт",
    "Shotgun": "Дробовик",
    "FY71": "FY71",
    "SMG+silencer": "Пистолет-пулемёт",
}
TOOLS = (
    "mission",
    "jammer",
    "last_hit",
    "health",
    "cancel",
    "ignore",
    *(f"{verb}_{item}" for item in ITEMS for verb in ("watch", "recall")),
)


def map_jammer(pak: Path) -> Point:
    """Static mission landmark only. Never load NPC or loot coordinates into memory."""
    with ZipFile(pak) as archive, archive.open("mission_mission0.xml") as stream:
        for _, entity in ElementTree.iterparse(stream):
            if (
                entity.tag == "Entity"
                and entity.get("Name") == "vehicles.asian_radar_jammer1"
                and entity.get("EntityClass") == "DestroyableObject"
            ):
                x, y, z = map(float, entity.attrib["Pos"].split(","))
                return x, y, z
            entity.clear()
    raise ValueError("В этой версии Rescue нет объекта глушилки")


@dataclass
class Suit:
    player: str = "Nomad"
    landmark: Point | None = None
    hints: bool = True
    epoch: int = 0
    mission: str = ""
    pos: Point | None = None
    hp: int | None = None
    tick: int = 0  # CoopPos is sampled about every five game seconds
    last: tuple[int, str, int] | None = None
    seen: dict[str, Point | None] = field(default_factory=dict)
    watches: set[str] = field(default_factory=set)
    jam_done: bool = False
    closed: bool = False
    hits: int = 0
    last_alert: int = -100

    def reset(self):
        self.__init__(self.player, self.landmark, self.hints, self.epoch + 1)

    def range_to(self, point: Point | None) -> str:
        if self.pos is None or point is None:
            return ""
        return f" По последней позиции ≈{round(dist(self.pos, point))} м по прямой."

    def feed(self, line: str) -> str:
        if line.startswith(
            (
                "Log Started at ",
                "[CoopAI] level:",
                "[CoopSave] loading coop_checkpoint_",
            )
        ):
            self.reset()
        elif line.startswith("System:Quit"):
            self.closed = True
        elif line.startswith("[CoopObjective] "):
            key, _, status = line.removeprefix("[CoopObjective] ").partition(" -> ")
            if status.startswith("activated"):
                if key in GOALS:
                    self.mission = key
                    if key == JAM:
                        self.jam_done = False
                    elif self.hints:
                        return "Новая задача. Проникнуть на базу."
                elif key != "Rescue.Objective_90":
                    self.mission = ""
            else:
                if key == self.mission:
                    self.mission = ""
                if key == JAM and status.startswith("completed"):
                    self.jam_done = True
        elif line.startswith("[CoopObjState] active:"):
            self.mission = next((k for k in GOALS if k in line.split()), "")
            if self.mission == JAM:
                self.jam_done = False
        elif line.startswith("[CoopPos] "):
            self.tick += 1
            m = re.search(
                r" "
                + re.escape(self.player)
                + r"=\(([-\d]+),([-\d]+),([-\d]+)\)hp(-?\d+)",
                line,
            )
            if m:
                x, y, z, self.hp = map(int, m.groups())
                self.pos = (x, y, z)
            else:
                self.pos = self.hp = None
                self.last = None
        elif line.startswith(f"[CoopProp] {self.player}'s left hand:"):
            look = re.search(r"\(looks at (.+), ([\d.]+) m\)", line)
            if look:
                for key, (label, pattern) in ITEMS.items():
                    if re.fullmatch(pattern, look[1]):
                        self.seen[key] = self.pos
                        if key in self.watches and self.hints:
                            self.watches.remove(key)
                            return f"{label} у прицела, {look[2]} м."
        elif line.startswith(f"[Coop] HIT player {self.player} by "):
            hit = re.search(
                r" weapon=(\S+) type=bullet dist=(\d+) .* hp (-?\d+)->(-?\d+)", line
            )
            if hit:
                weapon = WEAPONS.get(hit[1], "Пулевое попадание")
                distance, before, self.hp = map(int, hit.groups()[1:])
                self.hits += 1
                self.last = (self.tick, weapon, distance)
                if self.hp <= 0:
                    self.last = None
                elif self.hints and self.hp < before:
                    if self.hp <= 60 < before:
                        return f"Критический урон. Здоровье {self.hp}."
                    if (
                        hit[1] in ("VehicleShiTenV2", "ShiTen")
                        and self.tick - self.last_alert >= 2
                    ):
                        self.last_alert = self.tick
                        return f"{weapon}. На момент попадания {distance} м."
        return ""

    def call(self, tool: str, *, explicit: bool = True) -> str:
        if tool not in TOOLS or tool == "ignore":
            return ""
        if tool == "mission":
            return GOALS.get(self.mission, "Задача не подтверждена.")
        if tool == "jammer":
            if self.jam_done:
                return "Глушилка уничтожена. " + self.call("mission")
            if self.mission != JAM:
                return "Нет активной задачи по глушилке."
            return (
                "Глушилка." + self.range_to(self.landmark)
                if self.landmark and self.pos
                else "Глушилка — текущая цель. Дальность неизвестна."
            )
        if tool == "last_hit":
            if self.last and self.tick - self.last[0] <= 1:
                return f"Последнее попадание. {self.last[1]}, {self.last[2]} м. Направление неизвестно."
            return "Свежих данных о попадании нет." if explicit else ""
        if tool == "health":
            return (
                f"Последний замер здоровья — {self.hp}."
                if self.hp is not None
                else "Нет замера здоровья."
            )
        if tool == "cancel":
            if explicit:
                self.watches.clear()
                return "Напоминания сняты."
            return ""
        verb, item = tool.split("_", 1)
        label = ITEMS[item][0]
        if verb == "watch":
            if not explicit:
                return ""
            self.watches.add(item)
            return f"{label}. Сообщу при следующем взаимодействии."
        if item not in self.seen:
            return f"{label}. Наблюдений нет."
        return (
            f"{label}. Ранее в прицеле."
            + self.range_to(self.seen[item])
            + " Наличие не подтверждено."
        )
