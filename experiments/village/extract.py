"""Read local level metadata only. Never include the raw map in model context."""
import argparse
import collections
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def extract(root):
    level = root / "Mods/CXPCoop/Game/Levels/Multiplayer/TIA/coop_village/level.pak"
    with zipfile.ZipFile(level) as z:
        raw = z.read("mission_mission0.xml")
    nodes = ET.fromstring(raw).find("Objects")
    result = {"sha256": hashlib.sha256(raw).hexdigest(),
              "classes": {}, "refs": {}, "rules": {}, "objectives": {}}
    counts = collections.Counter()
    for e in nodes:
        cls = e.get("EntityClass")
        name = e.get("Name")
        if cls not in {"MissionObjective", "Grunt", "Mine", "Asian_tank", "Asian_ltv",
                       "LAW", "DSG1", "FY71", "SCAR", "CustomAmmoPickup", "ShiTen", "SpawnPoint"}:
            continue
        counts[cls] += 1
        if cls == "Grunt" and name not in ("Sniper_1", "First_Jeep_1", "First_Jeep_2", "First_Jeep_3"):
            continue
        if cls == "Mine":
            continue
        pos = [round(float(s), 1) for s in e.get("Pos").split(",")]
        ref = {"class": cls, "xyz": pos, "layer": e.get("Layer")}
        if cls == "MissionObjective" and e.find("Properties") is not None:
            ref["goal"] = e.find("Properties").get("mission_MissionID")
        if e.get("Archetype"):
            ref["archetype"] = e.get("Archetype")
        if name in result["refs"]:
            name += "#" + e.get("EntityId")
        result["refs"][name] = ref
    result["classes"] = dict(sorted(counts.items()))
    with zipfile.ZipFile(root / "Game/ZPatch99.pak") as z:
        paths = {s.replace("\\", "/").lower(): s for s in z.namelist()}

        def xml(path):
            return ET.fromstring(z.read(paths[path.lower()]))

        for node in xml("Libs/UI/Objectives_new.xml").find("Village"):
            if node.get("Name"):
                result["objectives"][node.tag] = node.get("Name")
        base = "Scripts/Entities/Items/XML/"
        for weapon in ("FY71", "SCAR"):
            w = xml(base + "Weapons/" + weapon + ".xml")
            def params(node):
                return {p.get("name"): p.get("value") for p in node.findall("./fire/param")}
            defaults = params(w.find('./firemodes/firemode[@type="default"]'))
            mods = params(w.find('.//accessory[@name="Silencer"]//firemode[@type="default"]'))
            for tag, values in [("", defaults), ("+silencer", defaults | mods)]:
                result["rules"][weapon + tag] = {k:float(values[k]) for k in (
                    "damage", "damage_drop_min_distance", "damage_drop_per_meter")}
        result["sniper_pack"] = [c.tag for c in xml("Libs/EquipmentPacks/NK_Sniper_Assault.xml").find("Items")]
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("--out", type=Path, default=HERE / "map.json")
    args = p.parse_args()
    res = extract(args.root)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(res["classes"], res["rules"])
