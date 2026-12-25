"""Compare two Snapmaker U1 / OrcaSlicer 3MF project archives."""

import argparse
import hashlib
import html
import json
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile


PROJECT_SETTINGS = "Metadata/project_settings.config"
MODEL_SETTINGS = "Metadata/model_settings.config"
LAYER_COMMANDS = "Metadata/custom_gcode_per_layer.xml"
MAX_CONFIG_BYTES = 4 * 1024 * 1024
MAX_MODEL_BYTES = 512 * 1024 * 1024

KEY_SETTINGS = {
    "printer_model": "Machine",
    "printer_variant": "Machine",
    "nozzle_diameter": "Machine",
    "bed_type": "Machine",
    "filament_type": "Material",
    "filament_colour": "Material",
    "nozzle_temperature": "Material",
    "nozzle_temperature_initial_layer": "Material",
    "filament_max_volumetric_speed": "Material",
    "layer_height": "Process",
    "initial_layer_print_height": "Process",
    "wall_loops": "Process",
    "sparse_infill_density": "Process",
    "enable_support": "Process",
    "support_type": "Process",
    "wipe_tower": "Process",
    "prime_tower_width": "Process",
}

PROFILE_LABELS = {
    "printer_settings_id",
    "print_settings_id",
    "filament_settings_id",
    "version",
}


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"repeated project setting: {key}")
        fields[key] = value
    return fields


def read_project(path):
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            config = [entry for entry in entries if entry.filename == PROJECT_SETTINGS]
            if len(config) != 1:
                raise ValueError(f"expected one {PROJECT_SETTINGS} entry; export as an Orca project")
            if config[0].file_size > MAX_CONFIG_BYTES:
                raise ValueError("project settings exceed 4 MiB")
            settings = json.loads(archive.read(config[0]), object_pairs_hook=unique_fields)
            if not isinstance(settings, dict):
                raise ValueError("project settings must contain a JSON object")
            json.dumps(settings, allow_nan=False)

            model_entries = [
                entry for entry in entries
                if entry.filename in (MODEL_SETTINGS, LAYER_COMMANDS)
                or (
                    entry.filename.lower().startswith("3d/")
                    and entry.filename.lower().endswith((".model", ".rels"))
                )
            ]
            if sum(entry.file_size for entry in model_entries) > MAX_MODEL_BYTES:
                raise ValueError("uncompressed model data exceeds 512 MiB")
            models = {}
            for entry in model_entries:
                if entry.filename in models:
                    raise ValueError(f"duplicate build entry: {entry.filename}")
                with archive.open(entry) as handle:
                    models[entry.filename] = hashlib.file_digest(handle, "sha256").hexdigest()
    except (BadZipFile, OSError, RuntimeError, ValueError) as error:
        raise ValueError(f"{Path(path).name}: {error}") from error
    return settings, models


def state(mapping, key):
    return {"present": key in mapping, "value": mapping.get(key)}


def compare(before_path, after_path):
    before, old_models = read_project(before_path)
    after, new_models = read_project(after_path)
    changes = []
    all_keys = before.keys() | after.keys()
    ordered_keys = [key for key in KEY_SETTINGS if key in all_keys]
    ordered_keys.extend(sorted(all_keys - KEY_SETTINGS.keys()))
    for key in ordered_keys:
        old = state(before, key)
        new = state(after, key)
        if json.dumps(old, sort_keys=True) == json.dumps(new, sort_keys=True):
            continue
        area = KEY_SETTINGS.get(key, "Profile labels" if key in PROFILE_LABELS else "Other settings")
        changes.append({"setting": key, "area": area, "before": old, "after": new})
    build = []
    for name in sorted(old_models.keys() | new_models.keys()):
        old = old_models.get(name)
        new = new_models.get(name)
        if old != new:
            status = "added" if old is None else "removed" if new is None else "modified"
            build.append({"path": name, "change": status, "before_sha256": old, "after_sha256": new})
    slots = []
    for row in changes:
        if row["setting"] != "nozzle_diameter":
            continue
        left, right = (row[key]["value"] for key in ("before", "after"))
        if isinstance(left, list) and isinstance(right, list):
            for i in range(max(len(left), len(right))):
                old = left[i] if i < len(left) else None
                new = right[i] if i < len(right) else None
                if i >= min(len(left), len(right)) or old != new:
                    slots.append({"slot": i + 1, "before": old, "after": new})
    return {
        "nozzle_profile_deltas": slots,
        "before": Path(before_path).name,
        "after": Path(after_path).name,
        "settings_changed": changes,
        "build_entries_changed": build,
    }


def printable(value):
    if not value["present"]:
        return "— absent —"
    return json.dumps(value["value"], ensure_ascii=False, sort_keys=True)


def check_layer_edit(report, expected):
    from decimal import Decimal, InvalidOperation
    def mm(x):
        try:
            value = Decimal(str(x))
            if value.is_finite() and value > 0:
                return value
        except InvalidOperation:
            pass
        raise ValueError("expected positive, finite layer heights")
    old, new = map(mm, expected)
    if old == new:
        raise ValueError("expected a change between different layer heights")
    changes = report["settings_changed"]
    reasons = [row["setting"] for row in changes if row["setting"] != "layer_height"]
    layer = next((r for r in changes if r["setting"] == "layer_height"), None)
    if not layer or (mm(layer["before"]["value"]), mm(layer["after"]["value"])) != (old, new):
        reasons.append("layer_height")
    reasons.extend(row["path"] for row in report["build_entries_changed"])
    report["review"] = {"from_mm": expected[0], "to_mm": expected[1],
                        "matches": not reasons, "unexpected": reasons}
    return bool(reasons)


def render(report):
    escape = html.escape
    settings = report["settings_changed"]
    build = report["build_entries_changed"]
    setting_rows = "".join(
        f"<tr><td>{escape(row['area'])}</td><th scope='row'><code>{escape(row['setting'])}</code></th>"
        f"<td><code>{escape(printable(row['before']))}</code></td>"
        f"<td><code>{escape(printable(row['after']))}</code></td></tr>"
        for row in settings
    ) or "<tr><td colspan='4'>No stored setting changes.</td></tr>"
    build_rows = "".join(
        f"<tr><th scope='row'><code>{escape(row['path'])}</code></th>"
        f"<td>{escape(row['change'])}</td><td><code>{escape(row['before_sha256'] or '—')}</code></td>"
        f"<td><code>{escape(row['after_sha256'] or '—')}</code></td></tr>"
        for row in build
    ) or "<tr><td colspan='4'>No tracked build entry changes.</td></tr>"
    panel = ""
    if "review" in report:
        check = report["review"]
        label = "Check before slicing" if not check["matches"] else "Matches requested edit"
        note = ", ".join(check["unexpected"]) or "No extra changes in the tracked entries"
        panel = f"""<aside class="{'hold' if not check['matches'] else 'ok'}">
        <small>REQUESTED LAYER HEIGHT &nbsp; / &nbsp; {escape(check['from_mm'])} → {escape(check['to_mm'])} mm</small>
        <h2>{label}</h2><p>{escape(note)}</p></aside>"""
    slots = report.get("nozzle_profile_deltas", [])
    if slots:
        panel += '<section><h2>Nozzle profile changes</h2>' + ''.join(
            f"<b>Slot {x['slot']}</b> &nbsp; {escape(str(x['before']))} → {escape(str(x['after']))} mm<br>"
            for x in slots) + '<p>1-based profile positions. Verify the installed toolheads separately.</p></section>'
    style = """
    :root {color-scheme:light; color:#182c2b; background:#eef3ed; font:16px/1.55 system-ui,sans-serif}
    * {box-sizing:border-box} body {margin:0} main {max-width:1160px; padding:clamp(16px,4vw,44px); margin:auto}
    header {background:#153836; color:#fff; padding:clamp(20px,3vw,36px); border-radius:18px}
    h1 {margin:0 0 16px; font-size:clamp(1.9rem,5vw,3.1rem); letter-spacing:-.045em}
    h2 {margin:0 0 16px; font-size:1.35rem} p {margin:.5em 0}
    .files,.metrics {display:flex; gap:12px; flex-wrap:wrap} .files span {min-width:0; overflow-wrap:anywhere}
    strong {color:inherit} .metrics {margin:16px 0} .metrics div {flex:1 1 200px; background:#daeae1; padding:14px 24px; border-radius:12px}
    .metrics strong {display:block; font-size:1.5rem} section {background:#fff; padding:clamp(14px,3vw,30px); margin-top:16px; border-radius:12px}
    .table {overflow:auto} table {border-collapse:collapse; width:100%; min-width:460px; text-align:left}
    th,td {padding:10px; vertical-align:top; border-bottom:1px solid #e2eae6; max-width:300px; overflow-wrap:anywhere}
    thead th {font-size:.84rem; color:#365451} code {font: .82rem/1.4 ui-monospace,monospace}
    aside {padding:22px 28px;margin:16px 0;border-radius:12px;overflow-wrap:anywhere}
    .hold {background:#ffebce;color:#7c3408;border-left:6px solid #d67329}
    .ok {background:#d1eddb;color:#154934;border-left:6px solid #368353}
    small {font-weight:650;letter-spacing:.09em} aside h2 {margin:6px 0 0} aside p {margin:0}
    @media print {.table{overflow:visible}table{min-width:0;table-layout:fixed}tr{break-inside:avoid}}
    footer {padding:16px 4px; color:#365451; font-size:.9rem}
    """
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>U1 Project Review</title><style>{style}</style></head>
<body><main>
<header><h1>U1 Project Review</h1><div class="files">
<span><strong>Before</strong> {escape(report['before'])}</span>
<span><strong>After</strong> {escape(report['after'])}</span></div></header>{panel}
<div class="metrics"><div><strong>{len(settings)}</strong> setting change{'' if len(settings)==1 else 's'}</div>
<div><strong>{len(build)}</strong> build entry change{'' if len(build)==1 else 's'}</div></div>
<section><h2>Stored print settings</h2><div class="table">
<table><thead><tr><th scope="col">Area</th><th scope="col">Setting</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
<tbody>{setting_rows}</tbody></table></div></section>
<section><h2>Build entries</h2><div class="table">
<table><thead><tr><th scope="col">3MF entry</th><th scope="col">Change</th><th scope="col">Before SHA-256</th><th scope="col">After SHA-256</th></tr></thead>
<tbody>{build_rows}</tbody></table></div></section>
<footer>Reports stored settings and changes to build entry bytes. It does not slice, simulate, or determine printability.</footer>
</main></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--html", type=Path, help="write a standalone review report")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--expect-layer", nargs=2, metavar=("FROM_MM", "TO_MM"),
                       help="exit 1 unless the only tracked edit is this layer-height change")
    group.add_argument("--fail-on-change", action="store_true", help="exit 1 if settings or build entries changed")
    args = parser.parse_args()
    try:
        report = compare(args.before, args.after)
        mismatch = check_layer_edit(report, args.expect_layer) if args.expect_layer else False
        if args.html is not None:
            if any(args.html.resolve() == Path(path).resolve() or
                   (args.html.exists() and args.html.samefile(path)) for path in (args.before, args.after)):
                raise ValueError("HTML output must differ from both input paths")
            args.html.write_text(render(report), encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(2, f"u1_review: {error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    return int(mismatch or (args.fail_on_change and bool(report["settings_changed"] or report["build_entries_changed"])))


if __name__ == "__main__":
    sys.exit(main())
