# U1 Project Review

Compare two Snapmaker U1 / OrcaSlicer projects before handing a revised print file to an operator. The report shows which stored settings changed and which build entries differ. It runs locally with Python 3.11 or newer and has no package dependencies.

![Example of the nozzle-profile alert from two controlled files](cover.png)

## A layer-height change with a surprise

An operator requested 0.20 → 0.24 mm. A second edit changed the third nozzle profile from 0.4 to 0.6 mm. Review the intended change and show anything else before handing over the job.

```sh
python3 u1_review.py A.3mf B.3mf --expect-layer 0.20 0.24 --html review.html > review.json
```

Exit 0 means only the requested layer edit was found in the tracked data. Exit 1 flags an unexpected or missing edit. Exit 2 indicates invalid input or an output error. Profile slots are 1-based positions in the saved file. They do not establish which hardware is installed. Check the active machine and toolheads independently.

## Review a change

```sh
python3 u1_review.py before.3mf after.3mf --html review.html > review.json
```

Open `review.html` in a browser. It works offline and can be shared with the print operator after checking the values for private information. The JSON output is suitable for automation.

Add `--fail-on-change` to require review in a scripted workflow. Exit code 1 means the files differ in the tracked data. Exit code 2 means an input, configuration, or output error. A regular comparison returns 0 after generating the report, including when it finds differences.

Both inputs must be Orca project archives with embedded `Metadata/project_settings.config`. A generic 3MF mesh export can omit those settings. Each stored project setting is compared independently. The build-entry table reports byte changes to model XML, model relationships, object and plate settings, and custom per-layer commands. Preview and thumbnail changes are outside the comparison. Different build bytes can reflect serialization and do not establish a change in the printed geometry. The tool does not infer inherited presets, slice the input, run commands, or assess printability. Configuration files above 4 MiB and uncompressed tracked build data above 512 MiB are rejected.

## Reproduce the software results

```sh
python3 verify.py
python3 demo.py demo-output
```

`verify.py` runs fourteen offline checks through the CLI. `demo.py` downloads two small public U1 projects from a pinned [U1 Dry Run revision](https://github.com/DesignMaster-Solutions/u1-dryrun/tree/0c74a8311daebcf3330c130007b7a2c2c7651faf/examples) and checks their SHA-256 hashes. It then generates three pairs of JSON and HTML reports.

- **Controlled setting edit.** A copy of one real Orca project is edited from 0.20 mm to 0.24 mm layer height. The report identifies exactly one changed setting and zero changed build entries.
- **Controlled extra edit.** The same requested height plus one unexpected nozzle edit returns exit 1. The review singles out slot 3 and shows the stored change from 0.4 to 0.6 mm. This is an artificial test file. Never send demo files to a printer.
- **Independent exports.** The tool parses both public U1 projects and reports their stored setting and build-entry differences. These are different projects and serve as format and comparison examples.

The upstream projects are fetched on demand. Their files remain subject to their original license. [OrcaSlicer’s 3MF implementation](https://github.com/OrcaSlicer/OrcaSlicer/blob/main/src/libslic3r/Format/bbs_3mf.cpp) documents the internal member names.

The documented software cases run against real exports and controlled local inputs. Device-level verification is pending. See `hardware-check.md` for the procedure and evidence fields.
