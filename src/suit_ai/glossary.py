GLOSSARY: dict[str, str] = {
    # Ammo classes
    "tank125":  "125mm main cannon shell used by US and KPA tanks",
    "towmissile": "Laser-guided anti-tank missile mounted on US and KPA APCs",
    "rocket": "Unguided anti-tank rocket fired from the portable LAW launcher",
    "helicoptermissile": "Air-to-ground missile fired by US and KPA helicopters and VTOLs",
    "tank30": "30mm autocannon round used by APCs and anti-aircraft vehicles",
    "scargrenade": "40mm explosive grenade fired from an under-barrel rifle launcher",
    "gaussbullet": "Hyper-velocity electromagnetic slug fired by the Gauss Rifle",

    # Armored vehicle classes
    "US_tank": "US main battle tank (M5A2 Abrams)",
    "Asian_tank": "North Korean main battle tank (T-108)",
    "US_apc": "US armored personnel carrier / infantry combat vehicle (M2 Bradley / LAV-25)",
    "Asian_apc": "North Korean armored personnel carrier / infantry combat vehicle",
    "Asian_aaa": "North Korean self-propelled anti-aircraft artillery vehicle (SPAAA)",
}


def get_entity_description(entity_name: str) -> str:
    return GLOSSARY.get(entity_name, f"Unknown entity {entity_name}")