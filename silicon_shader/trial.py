"""Try a shared setup in a copy, and put the copy back. The original is never written."""

import re

from . import instances
from .analysis import STRETCHES, Track
from .catalog import read_index
from .common import digest, properties, read
from .discover import discover, hardware_info
from .doctor import mod_inventory
from .library import (
    config_id,
    short_name,
    PROPERTY_NAMES,
    SETTING_NAMES,
    setting_value,
    shader_name,
)
from .verdict import between, say, weigh
from .workload import WORKLOAD_ID

OPTION_NAMES = {
    "renderDistance": "render_distance",
    "simulationDistance": "simulation_distance",
    "maxFps": "cap",
}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def plain(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def setups(index=None):
    """Standard-route setups, smoothest first, and the launch noise to judge them by."""
    index = read_index(index)
    entries = [e for e in index["entries"] if e.get("workload_id") == WORKLOAD_ID]
    noise = index.get("noise")
    for entry in entries:
        metadata = entry["metadata"]
        entry["name"] = short_name(entry)
        entry["slug"] = slug(entry["name"])
        entry["hardware"] = metadata["hardware"]
        entry["control"] = config_id(metadata, "baseline")
        settings = metadata["candidate"]["settings"]
        entry["window"] = settings["visual_properties"].get("window_mode", "exclusive")
        # An index published before the rebuild has averages but no flights.
        entry["flights"] = [Track(**t) for t in entry.get("tracks", [])]
        if entry["flights"]:
            own, control = ([flight] for flight in entry["flights"])
            entry["gap"] = weigh(own, control, noise)
    entries.sort(key=lambda e: -e["runs"]["candidate"]["worst_5s_fps"])
    return entries, noise


def compare(a, b, noise):
    """Any two shared setups, along the route and overall."""
    if not (a["flights"] and b["flights"]):
        raise ValueError(
            "The published index has no flights yet; pass --index data.json"
        )
    if a is b:
        raise ValueError("Choose two different setups")
    result = between(a, b, noise)
    words = say(a, b, result)
    if result:
        for stretch, name in zip(result["where"] or [], STRETCHES):
            stretch["stretch"] = name
    return {"a": a["name"], "b": b["name"], **words, **(result or {})}


def pick(entries, wanted):
    found = [
        e
        for e in entries
        if wanted in (e["slug"], e["name"], e["digest"], e["digest"][:12])
    ]
    if len(found) != 1:
        raise ValueError(
            f"No single setup called {wanted!r}. Choose one of: "
            + ", ".join(e["slug"] for e in entries)
        )
    return found[0]


def sources(prism=None):
    """Prism instances that could be copied. Copies made by this tool are not offered."""
    return [
        i for i in discover(prism)["instances"] if "error" not in i and not i["managed"]
    ]


def this_mac(entry):
    """Whether the numbers were measured on this kind of Mac, in one sentence."""
    here, there = hardware_info(), entry["metadata"]["hardware"]
    label = lambda h: " ".join(  # noqa: E731
        [h["family"]] + ([] if h["tier"] == "base" else [h["tier"].title()])
    )
    if not here.get("family"):
        return (
            False,
            "I couldn't read this Mac's chip, so treat the FPS as someone else's.",
        )
    if (here["family"], here["tier"]) != (there["family"], there["tier"]):
        return (
            False,
            f"Measured on an {label(there)}. Nobody has flown it on an {label(here)}, so expect a different FPS.",
        )
    if here["gpu_cores"] != there["gpu_cores"]:
        return (
            False,
            f"Measured on an {label(there)} with {there['gpu_cores']} GPU cores. Yours has {here['gpu_cores']}.",
        )
    return (
        True,
        f"Measured on the same chip as yours, an {label(there)} with {there['gpu_cores']} GPU cores.",
    )


def plan(instance, entry):
    """What can be set in this instance, and what is left for the player to do."""
    game = instances.game_dir(instance)
    now = instances.current_profile(instance)
    target = entry["metadata"]["candidate"]
    settings = target["settings"]
    profile, rows, manual = {}, [], []

    options = {}
    for option, name in OPTION_NAMES.items():
        old, new = now["options"].get(option), settings[name]
        if option == "maxFps" and not new:
            continue
        if old != new:
            options[option] = new
            before = setting_value(name, old) if old is not None else "not set"
            rows.append([SETTING_NAMES[name], before, setting_value(name, new)])
    if options:
        profile["options"] = options

    old, new = now.get("scale"), settings["scale"]
    if old is None:
        if new != 1:
            manual.append(
                f"Install the RenderScale mod, then set the internal scale to {new * 100:g}%."
            )
    elif old != new:
        profile["scale"] = new
        rows.append(
            ["Internal scale", setting_value("scale", old), setting_value("scale", new)]
        )

    pack = properties(game / "config/iris.properties").get("shaderPack", "")
    wanted = target["shader"]
    if all(plain(word) in plain(pack) for word in wanted["name"].split("-")):
        path = game / "shaderpacks" / (pack + ".txt")
        existing = properties(path)
        # Iris stores only what differs from the pack, in capitals for MakeUp.
        shared = {
            k: str(v)
            for k, v in settings["visual_properties"].items()
            if re.fullmatch(r"[A-Z][A-Z0-9_]+", k)
        }
        different = {k: v for k, v in shared.items() if existing.get(k) != v}
        if existing and different:
            profile["shader_properties"] = existing | shared
            rows += [
                [PROPERTY_NAMES.get(k, k), existing.get(k, "default"), v]
                for k, v in different.items()
            ]
        elif different:
            manual.append(
                "Open the shader options once in Iris so they can be edited, then run this again."
            )
    else:
        manual.append(
            f"Select {shader_name(wanted)} {wanted['version']} in Iris"
            + (
                f" (this instance uses {pack})."
                if pack
                else " (no pack is selected now)."
            )
        )

    base = entry["metadata"]["baseline"]["mods"]
    installed = {plain(m["id"]) for m in mod_inventory(game) if m["id"]}
    for mod, version in target["mods"].items():
        if mod not in base and plain(mod) not in installed:
            manual.append(f"Install the mod {mod} {version}.")
    return {"profile": profile, "changes": rows, "manual": manual}


def fingerprint(instance):
    """Digests of every settings file a trial could possibly touch."""
    game = instances.game_dir(instance)
    files = [game / "options.txt", game / "config/renderscale.json5"]
    files += [
        game / "config/iris.properties",
        *sorted((game / "shaderpacks").glob("*.txt")),
    ]
    return {str(f.relative_to(game)): digest(f) for f in files if f.is_file()}


def start(source, destination, entry, closed=False):
    """Copy, change the copy, and confirm the original did not move."""
    before = fingerprint(source)
    copy = instances.isolate(source, destination, closed)
    todo = plan(copy, entry)
    receipt = (
        instances.apply_profile(copy, todo["profile"], closed)
        if todo["profile"]
        else None
    )
    if fingerprint(source) != before:
        raise ValueError(
            "The original's settings changed during the copy. Close the game and check it."
        )
    return {
        "setup": entry["name"],
        "copy": str(copy),
        "receipt": receipt and receipt["id"],
        "changes": todo["changes"],
        "still_to_do": todo["manual"],
        "recipe": (entry.get("presentation") or {}).get("recipe_url"),
        "original": {
            "path": str(source),
            "files_checked": len(before),
            "unchanged": True,
        },
        "performance": "Not measured on this Mac",
    }


def latest_receipt(copy):
    path, _ = instances.managed(copy)
    receipts = sorted(
        (path / ".silicon-shader/history").glob("*/receipt.json"),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True,
    )
    for file in receipts:
        if read(file)["state"] in ("applied", "rolling-back"):
            return read(file)["id"]
    raise ValueError("Nothing to roll back in this copy")


def _values(copy):
    """Every setting a receipt can hold, by the name a player would recognise."""
    now = instances.current_profile(copy)
    values = {
        SETTING_NAMES[OPTION_NAMES[k]]: setting_value(OPTION_NAMES[k], v)
        for k, v in now["options"].items()
        if k in OPTION_NAMES
    }
    if now.get("scale") is not None:
        values["Internal scale"] = setting_value("scale", now["scale"])
    game = instances.game_dir(instances.managed(copy)[0])
    pack = properties(game / "config/iris.properties").get("shaderPack", "")
    options = properties(game / "shaderpacks" / (pack + ".txt"))
    return values | {PROPERTY_NAMES.get(k, k): v for k, v in options.items()}


def undo(copy, receipt=None, closed=False):
    receipt = receipt or latest_receipt(copy)
    before = _values(copy)
    result = instances.rollback(copy, receipt, closed)
    after = _values(copy)
    return {
        "copy": str(copy),
        "receipt": receipt,
        "restored": [
            [name, before.get(name, "not set"), after.get(name, "default")]
            for name in before | after
            if before.get(name) != after.get(name)
        ],
        "files": len(result["files"]),
        "state": result["state"],
    }
