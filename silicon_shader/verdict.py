"""Compare two setups and put the answer in words. The site and the CLI both use this."""

from .analysis import STRETCHES, contrast, locate


def between(a, b, noise):
    """Average FPS of `a` minus `b`, by the shortest fair route between the two.

    Each side needs `hardware`, `control` and `flights`: its own flight and the control
    flown beside it. A control setup has no flights of its own and is compared through
    the other side's pair.
    """
    if a["hardware"] != b["hardware"] or not (a["flights"] or b["flights"]):
        return None
    same = a["control"] == b["control"]
    if a["flights"] and b["flights"] and same:
        # Same conditions, so the two launches compare directly.
        plus, minus, route = [a["flights"][0]], [b["flights"][0]], "direct"
    else:
        plus, minus = [], []
        for side, own, other in ((a, plus, minus), (b, minus, plus)):
            if side["flights"]:
                own.append(side["flights"][0])
                other.append(side["flights"][1])
        whole = a["flights"] and b["flights"]
        route = "pair" if same and not whole else "controls"
    return {**weigh(plus, minus, noise), "route": route}


def weigh(plus, minus, noise):
    return {
        **contrast(plus, minus, (noise["sd"], noise["df"])),
        "where": locate(plus, minus, (noise["stretch_sd"], noise["stretch_df"])),
    }


def places(names):
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def sure(where, sign):
    """Settled stretches where the lead has this sign, in route order."""
    return [
        name
        for w, name in zip(where or [], STRETCHES)
        if w["sure"] and w["lead"] * sign > 0
    ]


def along(faster, slower, where, sign, tie):
    """Where on the route the gap moves. `sign` turns the stored leads towards `faster`."""
    better, worse = sure(where, sign), sure(where, -sign)
    if not where:
        return ""
    if not better and not worse:
        return "No single stretch of the route stands out from launch noise."
    if tie:
        parts = [
            f"{name} does best over the {places(names)}"
            for name, names in ((faster, better), (slower, worse))
            if names
        ]
        return ", ".join(parts) + "."
    parts = [
        f"{word} over the {places(names)}"
        for word, names in (("widest", better), ("narrowest", worse))
        if names
    ]
    return "The gap is " + " and ".join(parts) + "."


def window(side):
    return "borderless" if side["window"] == "borderless" else "in exclusive fullscreen"


def say(a, b, result):
    """The verdict in words. Reads the same whichever side each setup is on."""
    if not result:
        return {
            "title": f"{a['name']} and {b['name']} flew on different Macs.",
            "body": "Compare the pictures. Their frame rates say more about the machines than the setups.",
        }
    sign = 1 if result["delta"] >= 0 else -1
    faster, slower = (a, b) if sign > 0 else (b, a)
    gap = abs(result["delta"])
    if result["total"] is None:
        return {
            "title": f"{faster['name']} averaged {gap:.1f} FPS more in one pair.",
            "body": "No setup has been launched twice yet, so nobody knows how much of that is luck.",
        }
    low, high = gap - result["total"], gap + result["total"]
    own = ""
    if result["route"] == "controls":
        own = (
            f"{a['name']} flew {window(a)} and {b['name']} {window(b)}, "
            "so each is scored against a control flight in its own window mode. "
        )
    tie = result["verdict"] == "tie"
    where = along(faster["name"], slower["name"], result["where"], sign, tie)
    if tie:
        traded = sure(result["where"], 1) and sure(result["where"], -1)
        title = f"{a['name']} and {b['name']} tie" + (
            " on average, but trade places on the way."
            if traded
            else ". Pick the picture you like."
        )
        close = (
            "less than a relaunch can move"
            if gap <= 3
            else "under the 5 I count as a tie"
        )
        body = f"{own}They average {gap:.1f} FPS apart, {close}. {where}"
    elif result["verdict"] == "real":
        title = (
            f"{faster['name']} is faster than {slower['name']}, and the gap is real."
        )
        body = (
            f"{own}{faster['name']} leads by {gap:.1f} FPS. With launch-to-launch luck counted, the true gap "
            f"is between {low:.1f} and {high:.1f}. {where}"
        )
    else:
        title = f"{faster['name']} may be faster than {slower['name']}. These flights can't settle it."
        body = (
            f"{own}{faster['name']} leads by {gap:.1f} FPS, and the true gap could be anywhere from "
            f"{-low:.1f} the other way to {high:.1f}. {where}"
        )
    return {"title": title, "body": body.strip()}


def say_stretch(a, b, stretch, name):
    """One stretch of the route, in a sentence."""
    lead, half = abs(stretch["lead"]), stretch["half"]
    better, other = (a, b) if stretch["lead"] > 0 else (b, a)
    claim = f"Over the {name}, {better['name']} gains {lead:.1f} FPS on {other['name']}"
    if stretch["sure"]:
        return f"{claim} compared with the whole flight, give or take {half:.1f}."
    return f"{claim}, give or take {half:.1f}. That could be luck."
