"""Turn validated contributions into setups that can be compared with each other."""

import re

from .analysis import (
    Flight,
    STRETCHES,
    audit,
    calibrate,
    launch_noise,
    stretch_noise,
    BINS,
    BIN_TICKS,
    TIE_FPS,
)
from .challenge import _hash
from .verdict import between, weigh

SETTING_NAMES = {
    "scale": "Internal scale",
    "render_distance": "View distance",
    "simulation_distance": "Simulation distance",
    "cap": "Frame cap",
    "filter": "Scaler filter",
}


def _configuration(metadata, side):
    return {"hardware": metadata["hardware"], **metadata[side]}


def config_id(metadata, side):
    return _hash(_configuration(metadata, side))[:12]


# What the pack and mod options behind the published setups actually do.
PROPERTY_NAMES = {
    "REFLECTION_SLIDER": "Reflections",
    "AOSTEPS": "Ambient occlusion steps",
    "V_CLOUDS": "Volumetric clouds",
    "dh_horizontal_quality": "Distant terrain quality",
    "dh_lod_radius_chunks": "Distant terrain radius",
    "dh_max_horizontal_resolution": "Distant terrain detail",
}

MOD_NAMES = {"distanthorizons": "Distant Horizons"}


def property_name(name):
    return PROPERTY_NAMES.get(name, name)


def short_name(entry):
    """The part of a submitted title before its description."""
    title = (entry.get("presentation") or {}).get("title") or "Untitled setup"
    return re.sub(r"^M\d+ (?=\S)", "", title.split(" - ")[0]).strip()


def shader_name(shader):
    name = shader["name"].replace("-", " ").replace("UltraFast", "Ultra Fast")
    return name.replace("Sildurs", "Sildur's")


def setting_value(name, value):
    if name == "scale":
        return f"{value * 100:g}%"
    if name.endswith("distance"):
        return f"{value} chunks"
    if name == "cap":
        return f"{value} FPS" if value else "none"
    return str(value)


def changes(before, after):
    """Plain rows of what a setup changes, from the public settings of a pair."""
    rows = []
    if before["shader"] != after["shader"]:
        rows.append(
            ["Shader pack", shader_name(before["shader"]), shader_name(after["shader"])]
        )
    for name, label in SETTING_NAMES.items():
        old, new = before["settings"][name], after["settings"][name]
        if old != new:
            rows.append([label, setting_value(name, old), setting_value(name, new)])
    old, new = (x["settings"]["visual_properties"] for x in (before, after))
    if before["shader"] == after["shader"]:
        for name in sorted(set(old) | set(new)):
            if old.get(name) != new.get(name):
                rows.append(
                    [
                        property_name(name),
                        old.get(name, "default"),
                        new.get(name, "default"),
                    ]
                )
    else:
        for name in sorted(set(new) - set(old) - {"profile"}):
            rows.append([property_name(name), "not set", str(new[name])])
    for name in sorted(set(before["mods"]) | set(after["mods"])):
        old, new = before["mods"].get(name), after["mods"].get(name)
        if old != new:
            rows.append(
                [
                    MOD_NAMES.get(name, name) + " mod",
                    old or "not installed",
                    new or "removed",
                ]
            )
    return rows


def describe(side):
    """One configuration in a few words. Takes a pair's baseline or candidate."""
    settings = side["settings"]
    lod = settings["visual_properties"].get("dh_lod_radius_chunks")
    distance = f"{settings['render_distance']} chunks"
    if lod:
        distance += f" plus distant terrain to {lod}"
    return (
        f"{shader_name(side['shader'])}, {distance}, {settings['scale'] * 100:g}% scale"
    )


def _launch(flight, digest):
    m = flight.metrics
    return {
        "digest": digest,
        "fps": round(m["average_fps"], 1),
        "worst": round(m["worst_5s_fps"], 1),
        "p95": round(m["p95_ms"], 1),
        "p99": round(m["p99_ms"], 1),
        "longest": round(m["max_ms"], 1),
        "over33": m["over_33"]["count"],
        "ribbon": flight.ribbon(),
        "events": flight.events(),
    }


def _setup(identifier, metadata, side, launches):
    side_data = metadata[side]
    settings = side_data["settings"]
    return {
        "id": identifier,
        "hardware": metadata["hardware"],
        "minecraft": metadata["minecraft"],
        "shader": shader_name(side_data["shader"]),
        "shader_version": side_data["shader"]["version"],
        "settings": {k: v for k, v in settings.items() if k != "visual_properties"},
        "window": settings["visual_properties"].get("window_mode", "exclusive"),
        "what": describe(side_data),
        "launches": [_launch(*launch) for launch in launches],
    }


def build(entries):
    """`entries` are validated standard-route contributions, bundles included."""
    setups, flights, controls = [], {}, {}
    for entry in entries:
        bundle = entry["bundle"]
        metadata = bundle["metadata"]
        digest = bundle["content_digest"][:12]
        control = config_id(metadata, "baseline")
        candidate = Flight(bundle["runs"]["candidate"])
        baseline = Flight(bundle["runs"]["baseline"])
        flights[digest] = (candidate, baseline)
        controls.setdefault(control, []).append((baseline, metadata, digest))
        setups.append(
            {
                **_setup(digest, metadata, "candidate", [(candidate, digest)]),
                "kind": "shared",
                "name": short_name(entry),
                "author": entry["author"],
                "recipe": (entry.get("presentation") or {}).get("recipe_url"),
                "screenshot": (entry.get("presentation") or {}).get("screenshot_url"),
                "digest": bundle["content_digest"],
                "control": control,
                "tracks": [
                    {
                        "average": round(f.average, 3),
                        "fps": [round(x, 2) for x in f.fps],
                    }
                    for f in (candidate, baseline)
                ],
                "changes": changes(metadata["baseline"], metadata["candidate"]),
            }
        )
    noise = launch_noise(
        [[f.average for f, _, _ in runs] for runs in controls.values()]
    )
    local = stretch_noise([[f for f, _, _ in runs] for runs in controls.values()])
    noises = {
        "sd": noise[0],
        "df": noise[1],
        "stretch_sd": local[0],
        "stretch_df": local[1],
    }
    # A control flown more than once is a setup in its own right, and the best measured.
    for control, runs in controls.items():
        if len(runs) > 1:
            launches = [(flight, digest) for flight, _, digest in runs]
            setups.append(
                {
                    **_setup(control, runs[0][1], "baseline", launches),
                    "kind": "control",
                    "name": "Control " + control[:4],
                    "control": control,
                    "changes": [],
                }
            )

    pairs = {}
    for i, a in enumerate(setups):
        for b in setups[i + 1 :]:
            result = between(
                *({**s, "flights": flights.get(s["id"])} for s in (a, b)), noises
            )
            if result:
                pairs[a["id"] + ":" + b["id"]] = result

    repeats = []
    for runs in controls.values():
        for i in range(len(runs)):
            for j in range(i + 1, len(runs)):
                repeats.append(
                    {
                        **weigh([runs[i][0]], [runs[j][0]], noises),
                        "a": round(runs[i][0].average, 1),
                        "b": round(runs[j][0].average, 1),
                    }
                )
    return {
        "bins": BINS,
        "bin_ticks": BIN_TICKS,
        "tie_fps": TIE_FPS,
        "stretches": STRETCHES,
        "noise": noises,
        "audit": audit([f for f, _, _ in max(controls.values(), key=len, default=[])]),
        "setups": setups,
        "pairs": pairs,
        "repeats": repeats,
        "calibration": calibrate(noise, max(r["flight"] for r in repeats) / 1.96)
        if repeats
        else None,
    }
