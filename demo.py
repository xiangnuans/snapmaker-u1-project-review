"""Fetch pinned public U1 projects and regenerate the demonstration reports."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from u1_review import PROJECT_SETTINGS, compare, render, check_layer_edit


REPO = "https://raw.githubusercontent.com/DesignMaster-Solutions/u1-dryrun"
REVISION = "0c74a8311daebcf3330c130007b7a2c2c7651faf"
SAMPLE_SHA256 = {
    "no-sparse-layers-project.3mf": "54db8d8b1f492df6b6f7ff21fc141b734eca24dbaa11ffae71a9cc702b21b721",
    "tower-right-edge-orca-2.4.1.3mf": "4fd9b34ccbc7a7ac275cad445b8b77386171549b599b3d77dfd69385a5292f7a",
}


def get_sample(directory, name, expected):
    path = directory / name
    if not path.exists():
        with urlopen(f"{REPO}/{REVISION}/examples/{name}", timeout=20) as response:
            data = response.read(1024 * 1024)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch for {name}")
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch for {name}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    samples = args.output / "samples"
    samples.mkdir(exist_ok=True)
    left, right = [get_sample(samples, name, digest) for name, digest in SAMPLE_SHA256.items()]
    variant = samples / "no-sparse-layers-layer-height-024.3mf"
    with ZipFile(left) as source, ZipFile(variant, "w") as output:
        settings = json.loads(source.read(PROJECT_SETTINGS))
        if settings["layer_height"] != "0.2":
            raise ValueError("unexpected layer height in the controlled baseline")
        settings["layer_height"] = "0.24"
        for entry in source.infolist():
            data = json.dumps(settings) if entry.filename == PROJECT_SETTINGS else source.read(entry)
            output.writestr(entry, data)

    edited = compare(left, variant)
    drift = samples / "controlled-nozzle-drift.3mf"
    with ZipFile(variant) as source, ZipFile(drift, "w") as output:
        settings = json.loads(source.read(PROJECT_SETTINGS))
        assert settings["nozzle_diameter"] == ["0.4"] * 4
        settings["nozzle_diameter"][2] = "0.6"
        for entry in source.infolist():
            data = json.dumps(settings) if entry.filename == PROJECT_SETTINGS else source.read(entry)
            output.writestr(entry, data)
    mixed = compare(left, drift)
    if check_layer_edit(edited, ["0.20", "0.24"]):
        raise ValueError("planned layer edit did not match")
    if not check_layer_edit(mixed, ["0.20", "0.24"]):
        raise ValueError("unexpected nozzle edit was missed")
    assert mixed["review"]["unexpected"] == ["nozzle_diameter"]
    assert mixed["nozzle_profile_deltas"] == [{"slot":3, "before":"0.4", "after":"0.6"}]
    different = compare(left, right)
    if [row["setting"] for row in edited["settings_changed"]] != ["layer_height"] or edited["build_entries_changed"]:
        raise ValueError("controlled change did not isolate layer height")
    if not different["build_entries_changed"]:
        raise ValueError("public sample changes were not detected")
    for name, report in (("layer-height-change", edited), ("controlled-nozzle-drift", mixed), ("two-public-u1-projects", different)):
        (args.output / f"{name}.html").write_text(render(report), encoding="utf-8")
        (args.output / f"{name}.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(name, len(report["settings_changed"]), "settings,", len(report["build_entries_changed"]), "build entries")


if __name__ == "__main__":
    main()
