"""The terminal interface for `try` and `rollback`. Standard library only."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import sys
import textwrap

from . import trial
from .analysis import STRETCHES
from .library import describe

BLOCKS = " ▁▂▃▄▅▆▇█"
CHART = (8.0, 12.5)  # ms; the 120 FPS cap puts a floor at 8.3
BUDGET = 1000 / 90
COLOURS = {
    "you": "38;2;255;210;63",
    "late": "38;2;255;122;102",
    "good": "38;2;185;242;124",
    "quiet": "38;2;140;160;185",
    "strong": "1",
}


class Quit(Exception):
    pass


def interactive():
    return (
        sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb"
    )


def paint(text, style):
    if "NO_COLOR" in os.environ:
        return str(text)
    return f"\x1b[{COLOURS[style]}m{text}\x1b[0m"


def width():
    # Some terminals report no width at all.
    columns = shutil.get_terminal_size((92, 30)).columns or 92
    return max(40, min(columns, 92))


def home(path):
    path, root = str(path), str(Path.home())
    return "~" + path[len(root) :] if path.startswith(root + "/") else path


def wrapped(text, indent="  "):
    return textwrap.wrap(
        text, width() - 2, initial_indent=indent, subsequent_indent=indent
    )


def chart(values, columns, style, rows=2):
    """Frame time along the flight. Taller is slower; coral is over the 90 FPS budget."""
    low, high = CHART
    cells = []
    for c in range(columns):
        part = values[c * len(values) // columns : (c + 1) * len(values) // columns]
        cells.append(max(part or [values[min(c, len(values) - 1)]]))
    lines = []
    for row in range(rows - 1, -1, -1):
        line = ""
        for value in cells:
            level = (min(max(value, low), high) - low) / (high - low) * rows * 8
            block = BLOCKS[round(min(max(level - row * 8, 1 if row == 0 else 0), 8))]
            line += paint(block, "late" if value > BUDGET else style)
        lines.append(line)
    return lines


def flights(first, second):
    """Two flights, one above the other, over the named stretches of the route."""
    each = (width() - 18) // len(STRETCHES)
    lines = []
    for (label, track), style in ((first, "you"), (second, "strong")):
        # Averaged over 1.25 s, like the trace on the site.
        near = [track.fps[max(i - 2, 0) : i + 3] for i in range(len(track.fps))]
        times = [1000 * len(part) / sum(part) for part in near]
        top, bottom = chart(times, each * len(STRETCHES), style)
        lines += [f"  {'':<16}{top}", f"  {label[:15]:<16}{bottom}"]
    names = "".join(f"{name:<{each}}" for name in STRETCHES)
    return [*lines, paint(f"  {'':<16}{names.rstrip()}", "quiet"), ""]


def report_compare(a, b, result):
    lines = ["", *(paint(line, "strong") for line in wrapped(result["title"])), ""]
    lines += [*flights((a["name"], a["flights"][0]), (b["name"], b["flights"][0]))]
    lines += wrapped(result["body"])
    if result.get("where"):
        name = max(len(a["name"]), len(b["name"]))
        lines += [
            "",
            paint(
                "  FPS gained on the other, compared with the whole flight", "strong"
            ),
        ]
        for stretch in result["where"]:
            lead, half = stretch["lead"], stretch["half"]
            better = a["name"] if lead > 0 else b["name"]
            row = f"  {stretch['stretch']:<11}{better:<{name}}  {abs(lead):>4.1f} ± {half:<5.1f}"
            style = ("you" if lead > 0 else "strong") if stretch["sure"] else "quiet"
            lines.append(
                paint(row + ("" if stretch["sure"] else "could be luck"), style)
            )
        lines += [
            "",
            *wrapped("The ± holds for all seven stretches at once, 95% of the time."),
        ]
    print("\n".join(lines) + "\n")


def gap_words(entry):
    gap = entry.get("gap")
    if not gap or not gap.get("total"):
        return "No repeat launches, so the gap to its control flight can't be judged."
    size, way = abs(gap["delta"]), "faster" if gap["delta"] > 0 else "slower"
    lead = f"{size:.1f} FPS {way} than its control flight"
    if gap["verdict"] == "real":
        low, high = size - gap["total"], size + gap["total"]
        return f"{lead}, and the gap is real ({low:.1f} to {high:.1f})."
    if gap["verdict"] == "tie":
        return f"{lead}. That is a tie: relaunching the same setup moves it as much."
    return f"{lead}, which these launches can't confirm."


def setup_view(entry):
    """The measured flight of one setup, next to the control flown in the same session."""
    run = entry["runs"]["candidate"]
    lines = []
    if entry["flights"]:
        lines += flights(
            (entry["name"], entry["flights"][0]), ("Control", entry["flights"][1])
        )
    lines.append(
        f"  {run['average_fps']:.1f} FPS average, {run['worst_5s_fps']:.1f} in the slowest five seconds, "
        f"longest frame {run['max_ms']:.1f} ms"
    )
    return lines + wrapped(gap_words(entry))


KEYS = {
    "\x1b[A": "up", "\x1bOA": "up", "k": "up",
    "\x1b[B": "down", "\x1bOB": "down", "j": "down",
    "\r": "enter", "\n": "enter",
    "\x1b": "quit", "q": "quit", "\x04": "quit",
}  # fmt: skip
typed_ahead = []


@contextmanager
def keyboard():
    """Yields a function that waits for one key. Keys typed early are kept, even for the next list."""
    import termios
    import tty

    fd = sys.stdin.fileno()
    saved = termios.tcgetattr(fd)

    def key():
        if not typed_ahead:
            typed = os.read(fd, 64).decode(errors="ignore") or "q"
            typed_ahead.extend(re.findall(r"\x1b(?:[\[O].)?|[^\x1b]", typed))
        return KEYS.get(typed_ahead.pop(0))

    try:
        # The default way in would discard anything already typed.
        tty.setcbreak(fd, termios.TCSADRAIN)
        yield key
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def menu(title, items, row, detail=lambda item: []):
    """An arrow-key list that redraws in place and leaves its last state behind."""
    with keyboard() as key:
        return _menu(key, title, items, row, detail)


def _menu(key, title, items, row, detail):
    at, drawn = 0, 0
    sys.stdout.write("\x1b[?25l")
    try:
        while True:
            lines = [paint("  " + title, "strong"), ""]
            for i, item in enumerate(items):
                text = row(item)
                lines.append(paint("> " + text, "you") if i == at else "  " + text)
            lines += ["", *detail(items[at]), ""]
            lines.append(
                paint("  Up and down to look, Enter to choose, q to leave", "quiet")
            )
            if drawn:
                sys.stdout.write(f"\x1b[{drawn}A")
            sys.stdout.write("".join(f"\x1b[2K{line}\n" for line in lines) + "\x1b[J")
            sys.stdout.flush()
            drawn = len(lines)
            pressed = key()
            if pressed == "quit":
                raise Quit
            if pressed == "enter":
                return items[at]
            at = (at + {"up": -1, "down": 1}.get(pressed, 0)) % len(items)
    finally:
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()


def choose_setup(entries, question="Which setup do you want to try?"):
    def row(entry):
        fps = entry["runs"]["candidate"]["average_fps"]
        text = describe(entry["metadata"]["candidate"])
        return f"{entry['name']:<16}{fps:>5.1f} FPS  {text}"[: width() - 2]

    return menu(question, entries, row, setup_view)


def choose_source(instances):
    return menu(
        "Which Minecraft should I copy?",
        instances,
        lambda i: (
            f"{i['name']:<30} Minecraft {i['versions'].get('net.minecraft', 'unknown')}"
        ),
    )


def confirm(question):
    print(
        f"\n  {question} " + paint("Enter to go ahead, q to leave", "quiet"), flush=True
    )
    with keyboard() as key:
        if key() != "enter":
            raise Quit


def rows(changes, style):
    if not changes:
        return ["  Nothing to change."]
    # A long tail of raw shader options would bury the settings people know.
    named = [c for c in changes if not c[0].isupper()] or changes
    rest = len(changes) - len(named)
    changes = named
    name = max(len(c[0]) for c in changes) + 2
    old = max(len(c[1]) for c in changes) + 2
    lines = [f"  {n:<{name}}{a:<{old}}" + paint(b, style) for n, a, b in changes]
    return lines + (
        [f"  and {rest} more shader options, listed in the receipt"] if rest else []
    )


def report_trial(entry, result):
    known, words = trial.this_mac(entry)
    lines = [
        "",
        paint(f"  {entry['name']}", "strong")
        + "  "
        + paint(words, "good" if known else "late"),
        "",
    ]
    lines += setup_view(entry)
    lines += [
        "",
        paint("  Changed in the copy", "strong"),
        *rows(result["changes"], "you"),
    ]
    if result["still_to_do"]:
        lines += ["", paint("  Left for you to do", "strong")]
        for item in result["still_to_do"]:
            lines += wrapped(item)
    original = result["original"]
    lines += [
        "",
        paint("  Original untouched. ", "good")
        + f"Its {original['files_checked']} settings files have the same checksums as before.",
        f"  Copy     {home(result['copy'])}",
    ]
    if result["recipe"]:
        lines += textwrap.wrap(result["recipe"], 200, initial_indent="  Recipe   ")
    if result["receipt"]:
        lines += [
            f"  Receipt  {result['receipt']}",
            "",
            "  To put the copy back:",
            paint(
                f'  silicon-shader rollback "{home(result["copy"])}" --closed'.replace(
                    '"~/', '~/"'
                ),
                "you",
            ),
        ]
    print("\n".join(lines) + "\n")


def report_undo(result):
    count = result["files"]
    print(
        "\n".join(
            [
                "",
                paint("  Rolled back", "strong"),
                *rows(result["restored"], "good"),
                "",
                paint("  Verified. ", "good")
                + f"{count} {'file matches its' if count == 1 else 'files match their'} saved checksum{'' if count == 1 else 's'}.",
                "",
            ]
        )
    )
