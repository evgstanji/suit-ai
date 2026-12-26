INFANTRY_AMMO = frozenset({"rocket", "scargrenade", "gaussbullet"})

GLOSSARY: dict[str, str] = {
    # Вооружение техники
    "tank125": "125-мм танковый снаряд",
    "towmissile": "управляемая противотанковая ракета БТР",
    "helicoptermissile": "авиационная ракета «воздух — земля»",
    "tank30": "30-мм снаряд автоматической пушки",
    # Переносное вооружение
    "rocket": "LAW (ручной гранатомёт)",
    "scargrenade": "подствольная 40-мм граната (НЕ ручная граната)",
    "gaussbullet": "винтовка Гаусса",
    # Бронетехника
    "US_tank": "американский танк",
    "Asian_tank": "корейский танк",
    "US_apc": "американский БТР",
    "Asian_apc": "корейский БТР",
    "Asian_aaa": "корейская зенитная самоходная установка",
}


def get_entity_description(entity_name: str) -> str:
    return GLOSSARY.get(entity_name, f"Неизвестный объект «{entity_name}»")
