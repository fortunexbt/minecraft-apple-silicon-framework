import json
import os
from pathlib import Path
import pty
import re
import subprocess
import sys
import tempfile
import threading
import unittest

from library_fixture import ROOT
from silicon_shader import registry, trial

sys.path.insert(0, str(ROOT / "scripts"))
from record_terminal import game  # noqa: E402


def snapshot(folder):
    return {
        str(p.relative_to(folder)): p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file()
    }


class TryAndRollback(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.source = game(self.home)
        self.index = self.home / "data.json"
        registry.build(ROOT / "contributions", self.index)
        self.copy = self.home / "copy"

    def start(self, name="max-32", closed=True):
        entries, _ = trial.setups(self.index)
        return trial.start(self.source, self.copy, trial.pick(entries, name), closed)

    def test_the_original_is_never_written(self):
        before = snapshot(self.source)
        result = self.start()
        self.assertEqual(snapshot(self.source), before)
        self.assertTrue(result["original"]["unchanged"])

    def test_the_copy_gets_the_measured_settings(self):
        result = self.start()
        options = (self.copy / ".minecraft/options.txt").read_text()
        self.assertIn("renderDistance:32", options)
        self.assertIn("simulationDistance:6", options)
        scale = json.loads(
            (self.copy / ".minecraft/config/renderscale.json5").read_text()
        )
        self.assertEqual(scale["scale"], 0.5)
        self.assertIn(["View distance", "12 chunks", "32 chunks"], result["changes"])

    def test_what_it_cannot_do_is_listed_not_skipped(self):
        todo = " ".join(self.start("far-horizon")["still_to_do"])
        self.assertIn("Sildur's Vibrant", todo)
        self.assertRegex(todo.lower(), "distant ?horizons")

    def test_rollback_restores_the_exact_files(self):
        before = snapshot(self.source / ".minecraft")
        self.start()
        result = trial.undo(self.copy, closed=True)
        self.assertEqual(snapshot(self.copy / ".minecraft"), before)
        self.assertIn(["View distance", "32 chunks", "12 chunks"], result["restored"])
        with self.assertRaisesRegex(ValueError, "Nothing to roll back"):
            trial.undo(self.copy, closed=True)

    def test_rollback_refuses_a_copy_edited_since(self):
        self.start()
        options = self.copy / ".minecraft/options.txt"
        options.write_text(options.read_text() + "fov:0.5\n")
        with self.assertRaises(ValueError):
            trial.undo(self.copy, closed=True)
        self.assertIn("fov:0.5", options.read_text())

    def test_an_open_game_stops_it(self):
        with self.assertRaises(ValueError):
            self.start(closed=False)
        self.assertFalse(self.copy.exists())

    def terminal(self, *args, keys=b""):
        main, side = pty.openpty()
        env = {**os.environ, "HOME": str(self.home), "PYTHONPATH": str(ROOT)}
        env |= {"TERM": "xterm-256color"}
        command = [sys.executable, "-m", "silicon_shader", *map(str, args)]
        process = subprocess.Popen(
            command, stdin=side, stdout=side, stderr=side, env=env
        )
        os.close(side)
        stuck = threading.Timer(90, process.kill)
        stuck.start()
        self.addCleanup(stuck.cancel)
        output = b""
        while True:
            try:
                chunk = os.read(main, 65536)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
            if keys and b"to choose, q" in output:
                # All at once, the way a fast typist or a script would.
                os.write(main, keys)
                keys = b""
        os.close(main)
        return process.wait(), re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", output.decode())

    def test_choosing_twice_in_one_burst(self):
        code, text = self.terminal("compare", "--index", self.index, keys=b"\r\x1b[B\r")
        self.assertEqual(code, 0, text)
        self.assertIn("Against which?", text)
        self.assertIn("The ± holds for all seven stretches at once", text)

    def test_leaving_changes_nothing(self):
        before = snapshot(self.source)
        code, text = self.terminal(
            "try", "--index", self.index, "--copy", self.copy, keys=b"q"
        )
        self.assertEqual((code, self.copy.exists()), (0, False))
        self.assertIn("Nothing was changed", text)
        self.assertEqual(snapshot(self.source), before)

    def test_pipes_get_json(self):
        command = [
            sys.executable,
            "-m",
            "silicon_shader",
            "compare",
            "max-32",
            "far-horizon",
        ]
        run = subprocess.run(
            [*command, "--index", self.index], capture_output=True, text=True, cwd=ROOT
        )
        self.assertEqual(json.loads(run.stdout)["verdict"], "tie")


if __name__ == "__main__":
    unittest.main()
