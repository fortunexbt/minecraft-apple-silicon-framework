#!/usr/bin/env python3
"""Record the session shown on the site: the real CLI, in a real terminal, on a throwaway game.

Writes site/terminal.html. Run it from the repository after changing `try` or `rollback`:
    python3 scripts/record_terminal.py
"""

from html import escape
import json
import os
from pathlib import Path
import pty
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from silicon_shader import registry  # noqa: E402

SIZE = (60, 92)


def game(home):
    """An empty Prism instance on Wide View's shader options. No Minecraft files."""
    path = home / "Library/Application Support/PrismLauncher/instances/My Minecraft"
    files = {
        "mmc-pack.json": json.dumps(
            {"components": [{"uid": "net.minecraft", "version": "26.3"}]}
        ),
        "instance.cfg": "[General]\nname=My Minecraft\n",
        ".minecraft/options.txt": "renderDistance:12\nsimulationDistance:8\nmaxFps:120\n",
        ".minecraft/config/renderscale.json5": '{"scale":0.75,"irisScale":0.75,"targetFrameRate":0}',
        ".minecraft/config/iris.properties": "shaderPack=MakeUp-UltraFast-9.5f.zip\n",
        ".minecraft/shaderpacks/MakeUp-UltraFast-9.5f.zip.txt": (
            ROOT / "recipes/m4-wide24/shader-overrides.properties"
        ).read_text(),
    }
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text)
    return path


def session(args, home):
    import fcntl
    import struct
    import termios

    main, side = pty.openpty()
    fcntl.ioctl(side, termios.TIOCSWINSZ, struct.pack("HHHH", *SIZE, 0, 0))
    env = {
        **os.environ,
        "HOME": str(home),
        "PYTHONPATH": str(ROOT),
        "TERM": "xterm-256color",
    }
    env.pop("NO_COLOR", None)
    process = subprocess.Popen(
        [sys.executable, "-m", "silicon_shader", *args],
        stdin=side,
        stdout=side,
        stderr=side,
        env=env,
    )
    os.close(side)
    output = b""
    while True:
        try:
            chunk = os.read(main, 65536)
        except OSError:
            break
        if not chunk:
            break
        output += chunk
    if process.wait():
        raise SystemExit(output.decode())
    return output.decode().replace("\r\n", "\n")


def html(text):
    out, open_span = "", False
    for part in re.split(r"(\x1b\[[0-9;]*m)", text):
        code = re.fullmatch(r"\x1b\[([0-9;]*)m", part)
        if not code:
            out += escape(part, quote=False)
            continue
        if open_span:
            out += "</span>"
        rgb = re.fullmatch(r"38;2;(\d+);(\d+);(\d+)", code[1])
        style = (
            "color:#%02x%02x%02x" % tuple(map(int, rgb.groups()))
            if rgb
            else "font-weight:700"
        )
        open_span = code[1] != "0"
        if open_span:
            out += f'<span style="{style}">'
    # Neighbouring chart cells share a colour, so fold their spans together.
    return re.sub(
        r'(<span style="([^"]*)">[^<]*)</span>(?=<span style="\2">)', r"\1\0", out
    )


def main():
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder).resolve()
        path = game(home)
        index = home / "data.json"
        registry.build(ROOT / "contributions", index)
        first = session(["try", "max-32", "--closed", "--index", str(index)], home)
        copy = str(path) + " Max 32"
        second = session(["rollback", copy, "--closed"], home)
    prompt = '<span class="typed">$ {}</span>\n'
    shown = '~/"' + copy[len(str(home)) + 1 :] + '"'
    text = prompt.format("silicon-shader try max-32 --closed") + html(first)
    text += prompt.format(
        f"silicon-shader rollback {escape(shown, quote=False)} --closed"
    ) + html(second)
    text = re.sub(r'</span>\0<span style="[^"]*">', "", text).replace("\0", "")
    assert folder not in text, "a private path leaked into the recording"
    (ROOT / "site/terminal.html").write_text(text.rstrip() + "\n")
    print(re.sub(r"<[^>]+>", "", text))


if __name__ == "__main__":
    main()
