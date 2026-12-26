INFANTRY_AMMO = frozenset({"rocket", "scargrenade", "gaussbullet"})

GLOSSARY: dict[str, str] = {
    # Вооружение техники
    "tank125": "Обычный танковый снаряд для корейского и американского танка",
    "towmissile": "управляемая противотанковая ракета БМП (нет у танка)",
    "helicoptermissile": "авиационная ракета «воздух — земля»",
    "tank30": "штатный боеприпас автопушки в БМП",
    # Переносное вооружение
    "rocket": "ракета для LAW (ручной гранатомет)",
    "scargrenade": "подствольная граната (НЕ ручная граната) для винтовок SCAR и FY71",
    "gaussbullet": "обычный боеприпас для винтовки Гаусса",
    # Бронетехника
    "US_tank": "американский танк",
    "Asian_tank": "корейский танк",
    "US_apc": "американский БМП",
    "Asian_apc": "корейский БМП",
    "Asian_aaa": "корейская зенитная самоходная установка",
}


def get_entity_description(entity_name: str) -> str:
    return GLOSSARY.get(entity_name, f"Неизвестный объект «{entity_name}»")
