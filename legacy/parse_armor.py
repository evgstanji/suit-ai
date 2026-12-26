import argparse
import os
import xml.etree.ElementTree as ET
from functools import cache
from pathlib import Path
from typing import TypedDict

from dotenv import load_dotenv

if __package__:
    from .glossary import INFANTRY_AMMO, get_entity_description
else:
    from glossary import INFANTRY_AMMO, get_entity_description

VEHICLE_METADATA = {"class", "turretZ", "nearMiss"}
ARMOR_PART_NAMES = {
    "hullFront": "лоб корпуса",
    "hullRoof": "крыша корпуса",
    "hullRear": "корма корпуса",
    "hullBottom": "днище корпуса",
    "hullSide": "борт корпуса",
    "turretFront": "лоб башни",
    "turretRoof": "крыша башни",
    "turretSide": "борт башни",
    "turretRear": "корма башни",
}

GENITIVE = {
    "лоб": "лба",
    "крыша": "крыши",
    "корма": "кормы",
    "днище": "днища",
    "борт": "борта",
}


def get_armor_part_name(key: str) -> str:
    return ARMOR_PART_NAMES.get(key, key)


def format_zones(zones: list[str], *, genitive: bool = False) -> str:
    """Объединить одноимённые зоны корпуса и башни."""
    groups: dict[str, list[str]] = {}
    for key in zones:
        zone, _, part = get_armor_part_name(key).partition(" ")
        groups.setdefault(zone, []).append(part)

    names = []
    for zone, parts in groups.items():
        name = GENITIVE.get(zone, zone) if genitive else zone
        names.append(f"{name} {' и '.join(parts)}".strip())
    return ", ".join(names)


class Ammo(TypedDict):
    name: str
    penetration: int
    penetration_drop_at_100m: float
    ricochet_angle: int | None
    damage_the_crew: bool


def get_armor_xml_path() -> Path:
    load_dotenv()
    scripts_dir = os.getenv("CRYSIS_SCRIPTS_DIR")
    if not scripts_dir or not scripts_dir.strip():
        raise RuntimeError(
            "Не задана переменная CRYSIS_SCRIPTS_DIR. Проверьте файл .env."
        )

    path = (
        Path(scripts_dir).expanduser()
        / "Entities"
        / "Vehicles"
        / "CXP_VehicleArmor.xml"
    )
    if not path.is_file():
        raise FileNotFoundError(f"Файл брони не найден: {path}")
    return path


@cache
def load_armor_data() -> tuple[dict[str, dict[str, int]], list[Ammo]]:
    root = ET.parse(get_armor_xml_path()).getroot()
    vehicles = {
        vehicle.attrib["class"]: {
            key: int(value)
            for key, value in vehicle.attrib.items()
            if key not in VEHICLE_METADATA
        }
        for vehicle in root.findall("./Vehicles/Vehicle")
    }
    ammo_list: list[Ammo] = []
    for ammo in root.findall("./AmmoList/Ammo"):
        ricochet = ammo.get("ricochet")
        ammo_list.append(
            {
                "name": ammo.attrib["class"],
                "penetration": int(ammo.attrib["penetration"]),
                "penetration_drop_at_100m": float(ammo.attrib["drop"]),
                "ricochet_angle": int(ricochet) if ricochet is not None else None,
                "damage_the_crew": ammo.get("crew") == "1",
            }
        )
    return vehicles, ammo_list


def analyze_penetration(
    vehicle_class: str,
    distance_m: int = 0,
    infantry_only: bool = True,
    *,
    portable_only: bool | None = None,
) -> str:
    """Сравнить пробитие с общими зонами брони. portable_only — синоним infantry_only."""
    if portable_only is not None:
        infantry_only = portable_only

    if distance_m < 0:
        return "Дистанция не может быть меньше 0"

    vehicles, ammo_list = load_armor_data()
    plates = vehicles.get(vehicle_class)
    if plates is None:
        available = ", ".join(sorted(vehicles)) or "нет"
        return f"Неизвестный класс машины «{vehicle_class}». Доступные классы: {available}."

    lines = [f"{get_entity_description(vehicle_class)}, дистанция {distance_m} м"]
    distance_hundreds = distance_m / 100
    for ammo in ammo_list:
        if infantry_only and ammo["name"] not in INFANTRY_AMMO:
            continue

        penetration = max(
            0.0,
            ammo["penetration"] - ammo["penetration_drop_at_100m"] * distance_hundreds,
        )
        penetrated = []
        blocked = []
        for plate, thickness in plates.items():
            if penetration >= thickness:
                penetrated.append(plate)
            else:
                blocked.append(plate)

        if not penetrated:
            result = "не пробивает ни одной зоны"
        elif not blocked:
            result = "пробивает всё"
        elif len(blocked) < len(penetrated):
            result = "пробивает всё, кроме: " + format_zones(blocked, genitive=True)
        else:
            result = "пробивает только: " + format_zones(penetrated)

        if ammo["damage_the_crew"] and penetrated:
            result += " (при пробитии поражает экипаж)"
        lines.append(
            f"{get_entity_description(ammo['name'])} ({penetration:g} мм) — {result}"
        )

    lines.append(
        "Ручные гранаты, C4 и мины в таблице пробития не учитываются "
        "(действуют по отдельной механике, в т.ч. поджог внешних баков)."
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Анализ пробития брони игровой техники"
    )
    parser.add_argument(
        "vehicle_class", nargs="?", help="класс машины (по умолчанию все)"
    )
    parser.add_argument(
        "distance_m", nargs="?", type=int, default=0, help="дистанция в метрах"
    )
    parser.add_argument(
        "--all-ammo", action="store_true", help="включить вооружение техники"
    )
    args = parser.parse_args()

    try:
        if args.vehicle_class is None:
            vehicles, _ = load_armor_data()
            vehicle_classes = list(vehicles)
        else:
            vehicle_classes = [args.vehicle_class]

        for vehicle_class in vehicle_classes:
            print(
                analyze_penetration(
                    vehicle_class, args.distance_m, infantry_only=not args.all_ammo
                )
            )
    except (RuntimeError, FileNotFoundError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
