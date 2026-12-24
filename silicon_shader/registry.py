"""Build a public data index from validated, bounded, self-reported contributions."""

import json
from pathlib import Path
import re

from .challenge import MAX_BYTES, validate_bundle
from .community import contract
from .library import build as build_library
from .presentation import validate_presentation
from .workload import WORKLOAD_ID


def validate_entry(entry, filename):
    if not isinstance(entry, dict) or set(entry) not in (
        {"author", "bundle"},
        {"author", "bundle", "presentation"},
    ):
        raise ValueError("Contribution needs author, bundle and optional presentation")
    if "presentation" in entry:
        validate_presentation(entry["presentation"])
    if not isinstance(entry["author"], str) or not re.fullmatch(
        r"[A-Za-z0-9-]{1,39}", entry["author"]
    ):
        raise ValueError("Invalid public GitHub handle")
    errors = validate_bundle(entry["bundle"])
    if errors:
        raise ValueError("; ".join(errors))
    if filename != entry["bundle"]["content_digest"] + ".json":
        raise ValueError("Contribution filename does not match content digest")
    return entry


def build(source, destination):
    root = Path(source)
    entries = []
    published = []
    configuration = contract()
    files = sorted(root.glob("*.json"))
    if len(files) > 2000:
        raise ValueError(
            "Registry exceeds the 2000-entry static-index bound; archive or shard before expanding"
        )
    for path in files:
        if path.is_symlink() or path.stat().st_size > MAX_BYTES:
            raise ValueError("Invalid contribution file")
        entry = validate_entry(json.loads(path.read_text()), path.name)
        published.append(entry)
        # Relative traces remain in the linked file; keep the index small.
        bundle = entry["bundle"]
        entries.append(
            {
                "author": entry["author"],
                "presentation": entry.get("presentation"),
                "digest": bundle["content_digest"],
                "cohort": bundle["cohort_hash"],
                "schema_version": bundle["schema_version"],
                "workload_id": bundle.get("workload_id"),
                "benchmark": "Standard route"
                if bundle["schema_version"] == 2
                else "Earlier route",
                "status": bundle["status"],
                "metadata": bundle["metadata"],
                "runs": {k: v["metrics"] for k, v in bundle["runs"].items()},
                "evidence": "https://github.com/"
                + configuration["repository"]
                + "/blob/main/contributions/"
                + path.name,
            }
        )
    # FPS along each flight, so the CLI can chart a setup and compare any two.
    library = build_library(
        [e for e in published if e["bundle"].get("workload_id") == WORKLOAD_ID]
    )
    tracks = {s["digest"]: s["tracks"] for s in library["setups"] if "tracks" in s}
    for entry in entries:
        if entry["digest"] in tracks:
            entry["tracks"] = tracks[entry["digest"]]
    # Write beside the target and replace, so a crash never leaves a truncated index.
    target = Path(destination)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(
        json.dumps(
            {
                "contract": configuration,
                "noise": library["noise"],
                "entries": entries,
            },
            separators=(",", ":"),
        )
        + "\n"
    )
    temporary.replace(target)
    return {"entries": len(entries), "output": str(destination)}


if __name__ == "__main__":
    import sys

    print(json.dumps(build(sys.argv[1], sys.argv[2])))
