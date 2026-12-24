# Silicon Shader

Choose the best-looking Minecraft your Mac can run smoothly, and trust the number.

[![Two shader setups split down the middle of the same desert bay. White and yellow gates trace the recorded flight through the sky, coloured by which setup gains there, above a strip that names each stretch of the route.](docs/images/first-screen.jpg)](https://fortunexbt.github.io/minecraft-apple-silicon-framework/)

[Open the site](https://fortunexbt.github.io/minecraft-apple-silicon-framework/) to drag between two shader setups, scrub the same 21 second flight through both, and see where on the route each one gains.

## What it tells you

Two setups can average the same frame rate and still behave differently. Max 32 and Far Horizon are 0.1 FPS apart over the whole flight. Far Horizon gains 3.9 FPS over the beach and 3.6 over the village. Max 32 gains 3.9 over the open bay and 3.2 over the west bay.

Every frame of a flight is placed on the route by its game tick, so the two flights can be compared at the same spot. The route is cut into seven stretches, and a stretch counts only if its gap differs from the flight's average gap by more than relaunching the game can explain. The intervals hold for all seven stretches at once, 95% of the time.

I tested that by trying to fool it:

| Test, on three launches of one unchanged setup | Result |
|---|---|
| Stretches flagged when nothing changed | 0 of 42 |
| 3 FPS slowdown hidden in one stretch, found there | 9 of 42 |
| 4 FPS | 21 of 42 |
| 5 FPS | 35 of 42 |
| 6 FPS | 39 of 42 |
| Stretches blamed that I hadn't slowed | 0 |

Far Horizon has flown only once, so I also compared that flight with all five other borderless flights. It gains over the beach and loses over the open bay against each of them. The gap clears the bar in four of five for the beach and three of five for the bay.

Averages get the same treatment. Relaunching one setup moved its average by up to 1.9 FPS, and gaps under 5 FPS are always called ties.

## Try a setup in a copy

You need Python 3.10 and nothing else. Clone outside Desktop and Documents, because iCloud sync corrupts `.git`.

```sh
git clone https://github.com/fortunexbt/minecraft-apple-silicon-framework.git
cd minecraft-apple-silicon-framework
python3 -m venv .venv && .venv/bin/pip install .
.venv/bin/silicon-shader try
```

![The try command in a terminal: the setup's frame times along the route next to its control flight, the settings it changed, and the rollback command.](docs/images/try.png)

`try` lists the setups, copies your Prism instance, changes the settings in the copy and checks that your own game's settings files are untouched. It ends with the command that puts the copy back. It never launches Minecraft, downloads mods or uploads anything. If a setup needs a different shader pack or mod, it tells you which.

`silicon-shader compare max-32 far-horizon` prints the comparison from the site. Both print JSON in a pipe.

You can also hand [the starter prompt](agents/START.md) to a coding agent with shell access. [docs/WORKFLOW.md](docs/WORKFLOW.md) has the same steps by hand, including other launchers.

## What the numbers leave out

- They come from one Mac, a base M4 MacBook Pro with 10 CPU cores, 10 GPU cores and 24 GiB. The site says when it is working out a number for another Mac and when nobody has flown one.
- Each shared setup has flown once, next to its own control flight. Launch noise comes from three launches of that control. A second flight could prove a finding wrong.
- They time how fast the game produces frames on the CPU side, with a 120 FPS cap. That can differ from what the display shows.
- They're self-reported. The checks catch a wrong route, world or edited file, but nobody has reproduced the runs independently.
- Bedrock, Intel Macs, iPhone, iPad and Windows aren't covered.

Every frame time is in [contributions/](contributions/). [docs/FAIRNESS.md](docs/FAIRNESS.md) explains the comparison rules, [docs/WORKLOAD.md](docs/WORKLOAD.md) the flight, and [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) the older campaign. The Wide View recipe's own result was flown on an earlier route and stays separate.

## Work on it

```sh
python3 -m silicon_shader.site _site
python3 -m http.server 8000 --directory _site
python3 -m unittest discover -s tests -v
```

Read [AGENTS.md](AGENTS.md) first. To share a flight from your own Mac, see [docs/CHALLENGE.md](docs/CHALLENGE.md). Submissions that only add data merge once they validate.

If Silicon Shader is useful to you, you can [support this project](https://fortunexbt.com/support).

## Licence

The code is [MIT](LICENSE). Mods, shaders, the Faithful 32x textures in the screenshots and the B612 font are credited in [THIRD_PARTY.md](THIRD_PARTY.md). This project isn't affiliated with Apple or Prism.

**NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.**
