"""Build the public site: `python3 -m silicon_shader.site OUTPUT`.

The first screen is written into the HTML with its real result, so nothing on it
waits for a script. site/app.js only makes that same state movable.
"""

import base64
from html import escape
import json
from pathlib import Path
import re
import shutil

from . import registry
from .analysis import BIN_TICKS, STRETCHES
from .library import build as build_library
from .verdict import say, say_stretch
from .workload import REFERENCE

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
COUNTS = {2: "two", 3: "three", 4: "four", 5: "five"}
REPOSITORY = "https://github.com/fortunexbt/minecraft-apple-silicon-framework"


def step_path(values):
    """A stepped line across the route, in ticks and milliseconds."""
    path = [f"M0 {values[0]}"]
    for i, value in enumerate(values):
        if i and value != values[i - 1]:
            path.append(f"V{value}")
        path.append(f"H{(i + 1) * BIN_TICKS}")
    return "".join(path)


def band_path(lower, upper):
    back = [f"V{lower[-1]}"]
    for i in range(len(lower) - 1, -1, -1):
        if i < len(lower) - 1 and lower[i] != lower[i + 1]:
            back.append(f"V{lower[i]}")
        back.append(f"H{i * BIN_TICKS}")
    return step_path(upper) + "".join(back) + "Z"


def assemble(entries):
    pictures = json.loads((SITE / "pictures.json").read_text())
    library = build_library(
        [e for e in entries if e["bundle"].get("workload_id") == REFERENCE["id"]]
    )
    for setup in library["setups"]:
        known = pictures["pictures"].get(setup["id"], {})
        setup.update({**pictures["fallback"], **known})
        if setup.get("file"):
            tiny = SITE / f"assets/frames/{setup['file']}-tiny.webp"
            setup["tiny"] = (
                "data:image/webp;base64," + base64.b64encode(tiny.read_bytes()).decode()
            )
        if setup["kind"] == "shared":
            setup["evidence"] = (
                f"{REPOSITORY}/blob/main/contributions/{setup['digest']}.json"
            )
        setup.pop("tracks", None)
        for launch in setup["launches"]:
            low, middle, high = zip(*launch["ribbon"])
            launch["band"] = band_path(low, high)
            launch["line"] = step_path(middle)
    by_id = {s["id"]: s for s in library["setups"]}
    for key, result in library["pairs"].items():
        a, b = (by_id[i] for i in key.split(":"))
        result.update(say(a, b, result))
        for stretch, name in zip(result["where"] or [], STRETCHES):
            stretch["say"] = say_stretch(a, b, stretch, name)
    opening = [i for i in pictures["opening"] if i in by_id]
    library["opening"] = (opening + [i for i in by_id if i not in opening])[:2]
    library["route"] = [
        [*s["position"], s.get("yaw", 180)] for s in REFERENCE["route"]["samples"]
    ]
    library["chips"] = chips()
    return library


def chips():
    """Every released chip with its GPU core options, from the sourced hardware list."""
    listed = {}
    for item in json.loads((ROOT / "docs/hardware.json").read_text())["configurations"]:
        listed.setdefault((item["family"], item["tier"]), set()).add(item["gpu_cores"])
    return [
        {"family": family, "tier": tier, "gpu": sorted(gpu)}
        for (family, tier), gpu in listed.items()
    ]


def pair_of(library, a, b):
    """The stored result for a pair, plus which control launch belongs beside it."""
    result = library["pairs"].get(f"{a['id']}:{b['id']}") or library["pairs"].get(
        f"{b['id']}:{a['id']}"
    )

    def launch(setup, other):
        digests = [run["digest"][:12] for run in setup["launches"]]
        return setup["launches"][
            digests.index(other["id"]) if other["id"] in digests else 0
        ]

    return result, launch(a, b), launch(b, a)


def picture(setup, side):
    alt = escape(
        f"{setup['name']}: a player on the sand above a flooded desert village. {setup.get('look', '')}"
    )
    if not setup.get("file"):
        return f'<img data-picture="{side}" src="{escape(setup["screenshot"])}" alt="{alt}" decoding="async">'
    base = f"assets/frames/{setup['file']}"
    return (
        f'<picture><source type="image/avif" sizes="max(100vw, 140vh)" '
        f'srcset="{base}-1280.avif 1280w, {base}-1920.avif 1920w">'
        f'<img data-picture="{side}" src="{base}-1920.webp" width="1920" height="1080" '
        f'fetchpriority="high" alt="{alt}"></picture>'
    )


def trust_copy(library):
    """The noise story, written from whatever repeats the library holds."""
    controls = [s for s in library["setups"] if s["kind"] == "control"]
    if not controls or not library["calibration"]:
        text = "No setup has been launched twice yet, so launch-to-launch noise is unknown."
        return {"trust.launches": text, "trust.lesson": "", "trust.rates": ""}
    control = max(controls, key=lambda s: len(s["launches"]))
    averages = [str(run["fps"]) for run in control["launches"]]
    fooled = sum(abs(r["delta"]) > r["flight"] for r in library["repeats"])
    odds = library["calibration"]
    percent = lambda x: "under 0.1%" if x < 0.001 else f"{x * 100:.0f}%"  # noqa: E731
    return {
        "trust.launches": f"I launched {escape(control['name'])} {COUNTS.get(len(averages), len(averages))} times and changed nothing in between. "
        f"It averaged {', '.join(averages[:-1])} and {averages[-1]} FPS.",
        "trust.lesson": "Every flight has thousands of frames, so its own average looks certain. Count only that "
        f"noise and {fooled} of the {len(library['repeats'])} comparisons of a setup with itself look like real "
        "differences. Relaunching the game moves the number more than anything inside the flight.",
        "trust.rates": f"I simulated {odds['trials']:,} relaunches of an unchanged setup. Counting only the flight "
        f"invents a difference {percent(odds['same']['flight_only'])} of the time. The rule on this page does it "
        f"{percent(odds['same']['rule'])}. The price is caution: it confirms a true 10 FPS gap "
        f"{percent(odds['gap'][10]['rule'])} of the time, and a true 5 FPS gap only {percent(odds['gap'][5]['rule'])}.",
    }


def stretch_strip(result, flipped):
    """The route in seven blocks, for the opening pair. app.js redraws it for the others."""
    items = []
    for w, name in zip(result["where"] or [], STRETCHES):
        lead = -w["lead"] if flipped else w["lead"]
        side = "a" if lead > 0 else "b"
        items.append(
            f"<li class='{side}{' sure' if w['sure'] else ''}' style='--lead:{abs(lead)};--half:{w['half']}'>"
            f"<i></i><span>{name.capitalize()}</span> <b>+{abs(lead):.1f}</b></li>"
        )
    return "".join(items)


def audit_copy(library):
    audit = library["audit"]
    if not audit:
        text = "No setup has been launched three times yet, so this hasn't been tested."
        return {"audit.same": text, "audit.elsewhere": "", "audit.rows": ""}
    rows = "".join(
        f"<tr><th scope='row'>{size} FPS</th><td><div><i style='--share:{found / tried:.3f}'></i>{found} of {tried}</div></td></tr>"
        for size, found, tried in audit["planted"]
    )
    wrong, blamed = audit["same_flagged"], audit["elsewhere"]
    return {
        "audit.same": "First I compared the unchanged launches with each other. "
        f"It flagged {wrong or 'none'} of {audit['same_cells']} stretches.",
        "audit.elsewhere": "It never blamed a stretch I hadn't touched, but it misses most slowdowns under 4 FPS."
        if not blamed
        else f"It blamed an untouched stretch {blamed} times.",
        "audit.rows": rows,
    }


def recipes(library):
    """One block per setup: the picture, what changed and where to check it."""
    names = {s["id"]: s["name"] for s in library["setups"]}
    blocks = []
    for s in library["setups"]:
        rows = "".join(
            f"<tr><th scope='row'>{escape(k)}</th><td>{escape(old)}</td><td>{escape(new)}</td></tr>"
            for k, old, new in s["changes"]
        )
        if rows:
            base = names.get(s["control"], "Its control")
            table = (
                f"<table><thead><tr><th scope='col'>Setting</th><th scope='col'>{escape(base)}</th>"
                f"<th scope='col'>{escape(s['name'])}</th></tr></thead><tbody>{rows}</tbody></table>"
            )
        else:
            table = f"<p>{escape(s['what'])}. The starting point for the others.</p>"
        image = (
            f"<img src='assets/frames/{s['file']}-480.webp' width='480' height='270' loading='lazy' alt=''>"
            if s.get("file")
            else ""
        )
        links = "".join(
            f"<a href='{escape(s[key])}'>{label}</a>"
            for key, label in (
                ("recipe", "Recipe"),
                ("evidence", "Every frame time"),
                ("screenshot", "Original capture"),
            )
            if s.get(key)
        )
        run = s["launches"][0]
        blocks.append(
            f"<article id='{s['id']}'>{image}<div><h3>{escape(s['name'])}</h3><p>{escape(s.get('look', s['what']))}</p>"
            f"<p>99% of frames took {run['p99']} ms or less. The longest took {run['longest']} ms.</p>"
            f"<p class='links'>{links}</p></div>{table}</article>"
        )
    return "".join(blocks)


def earlier(entries):
    links = [
        f"<a href='{REPOSITORY}/blob/main/contributions/{e['bundle']['content_digest']}.json'>"
        f"{escape((e.get('presentation') or {}).get('title') or 'An earlier setup')}</a>"
        for e in entries
        if e["bundle"].get("workload_id") != REFERENCE["id"]
    ]
    if not links:
        return ""
    return f"One older result was flown on a different route, so it isn't compared here. It's {' and '.join(links)}."


def fields(library, prompt):
    a, b = (
        next(s for s in library["setups"] if s["id"] == i) for i in library["opening"]
    )
    result, run_a, run_b = pair_of(library, a, b)
    values = {
        "title": result["title"],
        "body": result["body"],
        "data": json.dumps(library, separators=(",", ":")).replace("<", "\\u003c"),
        "prompt": escape(prompt),
        "stretches": stretch_strip(
            result, f"{a['id']}:{b['id']}" not in library["pairs"]
        ),
        "sky": b["sky"],
        "sea": b["sea"],
    }
    for side, setup, run in (("a", a, run_a), ("b", b, run_b)):
        values |= {
            f"{side}.{key}": escape(str(setup[key]))
            for key in ("name", "what", "sky", "sea")
        }
        values |= {
            f"{side}.{key}": str(run[key]) for key in ("fps", "worst", "band", "line")
        }
        values[f"{side}.tiny"] = setup.get("tiny", "")
        values[f"{side}.picture"] = picture(setup, side)
    return values


def build(output):
    output = Path(output)
    if output.exists():
        # Only ever replace something this function made.
        if output.resolve() == SITE or not (output / "data.json").is_file():
            raise ValueError("Build into a new folder or over an earlier build")
        shutil.rmtree(output)
    shutil.copytree(
        SITE,
        output,
        ignore=shutil.ignore_patterns("*-tiny.webp", "pictures.json", "terminal.html"),
    )
    registry.build(ROOT / "contributions", output / "data.json")
    entries = [
        json.loads(p.read_text())
        for p in sorted((ROOT / "contributions").glob("*.json"))
    ]
    library = assemble(entries)
    prompt = re.search(
        r"```text\n(.*?)\n```", (ROOT / "agents/START.md").read_text(), re.S
    )[1]
    values = fields(library, prompt) | trust_copy(library) | audit_copy(library)
    values["recipes"] = recipes(library)
    values["earlier"] = earlier(entries)
    values["terminal"] = (SITE / "terminal.html").read_text().rstrip()
    html = (SITE / "index.html").read_text()
    html = re.sub(r"\{\{([a-z.]+)\}\}", lambda m: values[m[1]], html)
    (output / "index.html").write_text(html)
    return {"setups": len(library["setups"]), "output": str(output)}


if __name__ == "__main__":
    import sys

    print(json.dumps(build(sys.argv[1])))
