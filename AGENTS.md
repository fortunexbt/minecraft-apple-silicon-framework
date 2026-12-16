# Working on Silicon Shader

Keep this a small CLI and agent pack. No GUI, daemon, telemetry or launcher replacement unless it solves a demonstrated setup problem.

- Work in this repository or explicit disposable fixtures. Never mutate a user's live Prism instance, save, options, runtime or accepted fallback. Close the exact instance before copying or changing it; a stale PID or timed-out command is not proof it stopped.
- Run `python3 -m unittest discover -s tests -v`. Sampler changes also run its synthetic smoke. No actual game/GPU benchmark is part of CI or ordinary implementation verification.
- Configuration edits require a managed isolated instance and receipt. Preserve full shader properties and correctness fixes. Never silently replace mod/shader versions or launch hooks.
- Captures must verify instance, actual save folder, dimension, scene, framebuffer, scaling, foreground focus, throttle state, route and visual validity. CPU frame production is not GPU presentation, displayed or generated FPS.
- `time_ms` in threshold summaries means whole durations of intervals above the threshold. Report absolute >33/50/100 ms separately from local abrupt outliers. Do not sell normal gradual FPS changes as hitches.
- Baseline first; reuse valid matched evidence. Short representative segments, material settings changes and a finite stopping condition. No arbitrary frame quotas or JVM matrices.
- A clean copy is not a tested daily setup. Normal gameplay, inventory, block interaction and save/reload require an explicit operator check. Do not mark them complete from config inspection.
- Public files must contain no private paths, private account details, tokens, worlds, raw logs, runtimes or third-party binaries. Use attributed download manifests/patch recipes and verify licenses. Never infer a redistribution license from a download link. The selected public Minecraft name/UUID is allowed in the reviewed submission presentation for its skin face.
- Keep public performance claims scoped to the actual machine, scene, version and metric. Unknown hardware or game mappings remain unverified.
- Do not create credentials, accept terms, submit promotional posts or publish new releases without direct user authority.
- Kill only a process whose command line contains the lab path. Never use `pkill java` or similar.
- Keep `agents/START.md` under about 350 words and the skill under about 1,800, and update both when a command changes.
- Put campaign lessons into `docs/EXPERIMENTS.md` before lab folders are discarded. `.work/` is gitignored.

## Review evidence

Share PR review evidence as a GitHub PR artifact with [`gh pr-artifact`](https://github.com/github/gh-pr-artifact). If `gh pr-artifact --help` fails, install it with `gh extension install github/gh-pr-artifact`.

- One agent publishes per PR. Each meaningful change gets one `review-evidence` artifact covering what changed, why it matters and proof a reviewer can reproduce: commands, output, and before/after media that match. `TESTED_SHA` must be the full 40-character SHA you tested:
  `gh pr-artifact publish "$PR_URL" --name review-evidence --commit "$TESTED_SHA" --body-file review.md` (add `--attach shot.png` for each screenshot or clip `review.md` references).
- Reuse evidence the diff did not invalidate, and redo only the parts it did. Never point old proof at a new SHA, and never put private data in an artifact.
- Give reviewers the artifact URL along with the diff. The reviewer opens that exact artifact version and checks that its commit SHA is non-empty and equals the live PR head (`gh pr view "$PR_URL" --json headRefOid`). The reviewer also confirms media renders and independently checks the riskiest claim. Missing or stale evidence is a review gap, not a pass.
- If PR artifacts are unavailable (preview access is per user), note the gap in the PR and use the repo's existing review channel.
