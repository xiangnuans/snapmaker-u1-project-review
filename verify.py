"""Run the offline regression checks for U1 Project Review."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from u1_review import PROJECT_SETTINGS


ROOT = Path(__file__).resolve().parent


def create_project(path, settings, model=b"<model />", preview=b"preview"):
    with ZipFile(path, "w") as archive:
        if settings is not None:
            archive.writestr(PROJECT_SETTINGS, json.dumps(settings))
        archive.writestr("3D/3dmodel.model", model)
        archive.writestr("Metadata/plate_1.png", preview)
    return path


def invoke(before, after, *options):
    result = subprocess.run(
        [sys.executable, str(ROOT / "u1_review.py"), str(before), str(after), *map(str, options)],
        encoding="utf-8", capture_output=True,
    )
    report = json.loads(result.stdout) if result.stdout else None
    return result.returncode, report, result.stderr


def verify(folder):
    settings = {"printer_model": "Snapmaker U1", "nozzle_diameter": ["0.4"] * 4, "layer_height": "0.2"}
    before = create_project(folder / "A.3mf", settings)

    nozzle = create_project(folder / "nozzle.3mf", {**settings, "nozzle_diameter": ["0.6"] * 4})
    code, report, _ = invoke(before, nozzle, "--fail-on-change")
    assert code == 1
    assert [item["setting"] for item in report["settings_changed"]] == ["nozzle_diameter"]
    assert report["settings_changed"][0]["after"]["value"] == ["0.6"] * 4
    assert not report["build_entries_changed"]
    print("PASS four-toolhead nozzle change and exit 1")

    preview = create_project(folder / "preview.3mf", settings, preview=b"another preview")
    code, report, _ = invoke(before, preview, "--fail-on-change")
    assert code == 0 and not report["settings_changed"] and not report["build_entries_changed"]
    print("PASS preview-only changes do not fail a comparison")

    model = create_project(folder / "model.3mf", settings, model=b"<model><mesh /></model>")
    code, report, _ = invoke(before, model)
    assert code == 0 and not report["settings_changed"]
    assert report["build_entries_changed"][0]["change"] == "modified"
    print("PASS model-entry changes are returned separately")

    diff = {key: value for key, value in settings.items() if key != "layer_height"}
    missing_key = create_project(folder / "missing-key.3mf", diff)
    code, report, _ = invoke(before, missing_key)
    assert code == 0 and report["settings_changed"][0]["after"]["present"] is False
    print("PASS missing setting is distinct from a value")

    invalid = create_project(folder / "plain-mesh.3mf", None)
    code, _, error = invoke(before, invalid)
    assert code == 2 and "export as an Orca project" in error
    print("PASS missing Orca metadata returns exit 2 with guidance")

    unsafe_as_html = create_project(folder / "markup.3mf", {**settings, "printer_model": "<script>example</script>"})
    report_path = folder / "report.html"
    code, _, _ = invoke(before, unsafe_as_html, "--html", report_path)
    report = report_path.read_text()
    assert code == 0 and "&lt;script&gt;example&lt;/script&gt;" in report
    assert "<script>" not in report
    original = before.read_bytes()
    code, _, _ = invoke(before, model, "--html", before)
    assert code == 2 and before.read_bytes() == original
    print("PASS HTML escapes settings and cannot overwrite input")


    expected = ("--expect-layer", "0.20", "0.24")
    target = {**settings, "layer_height": "0.24"}
    ok = create_project(folder / "planned.3mf", target)
    code, report, _ = invoke(before, ok, *expected)
    assert code == 0 and report["review"]["matches"]
    print("PASS exact planned change with decimal normalization")
    code, report, _ = invoke(before, before, *expected)
    assert code == 1 and report["review"]["unexpected"] == ["layer_height"]
    print("PASS no-op fails an expected edit")
    code, report, _ = invoke(ok, before, *expected)
    assert code == 1 and not report["review"]["matches"]
    print("PASS reversed inputs fail an expected edit")
    mixed = create_project(folder / "mixed.3mf", {**target, "nozzle_diameter": ["0.4","0.4","0.6","0.4"]})
    code, report, _ = invoke(before, mixed, *expected)
    assert code == 1 and report["review"]["unexpected"] == ["nozzle_diameter"]
    assert report["nozzle_profile_deltas"] == [{"slot":3, "before":"0.4", "after":"0.6"}]
    print("PASS profile slot 3 delta is isolated")
    moved = create_project(folder / "moved.3mf", target, model=b"<model><object /></model>")
    code, report, _ = invoke(before, moved, *expected)
    assert code == 1 and report["review"]["unexpected"] == ["3D/3dmodel.model"]
    print("PASS extra build changes are flagged")
    for bad in ["0.2", "NaN", "-1", "Infinity", "invalid"]:
        assert invoke(before, ok, "--expect-layer", "0.2", bad)[0] == 2
    print("PASS invalid or identical expected dimensions are rejected")
    alias = folder / "alias.html"
    os.link(before, alias)
    assert invoke(before, ok, "--html", alias)[0] == 2 and before.read_bytes() == original
    print("PASS alternate path to original input is protected")
    invalid = folder / "duplicate.3mf"
    with ZipFile(invalid, "w") as z:
        z.writestr(PROJECT_SETTINGS, '{"layer_height": "0.20", "layer_height": "0.24"}')
    assert invoke(before, invalid)[0] == 2
    print("PASS duplicate settings cannot hide ambiguity")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temporary:
        verify(Path(temporary))
