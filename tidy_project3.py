#!/usr/bin/env python3
"""tidy_project3.py - tidy the project3 folder without deleting anything.

Run from inside the project3 folder (the one that holds 04_scripts and 02_data):

    python tidy_project3.py            # dry run: only prints what it would do
    python tidy_project3.py --apply    # does it

What it does
  1. Moves redundant result folders and stray files into _to_delete_<date>/ (recoverable).
     The three backup copies are only moved if their key tables are byte-identical to 05_results.
  2. Restores 00_check_raw_data.py and 01c_build_analysis_panel.py to 04_scripts (copied from the archive),
     and removes them from tools/cleanup.ps1 so that script does not move them away again.
  3. Replaces 04_scripts/run_data_pipeline.py with a version that matches what is actually implemented.
  4. Fixes stale file names in 00_docs/00_overview.md, 00_docs/12_run_order.md and the pytest hint
     in 04_scripts/test_leakage.py.

After --apply: run  python -m pytest 04_scripts -q,  then  python tools/make_manifest.py  (file hashes changed),
then commit on a new commit and a new tag. Do not move or rename anything the frozen tags point to.
Review the dry run first. Delete _to_delete_<date>/ yourself once you are happy.
"""
import argparse
import hashlib
import re
import shutil
import sys
from datetime import date
from pathlib import Path

NEW_RUNNER = r'''"""Run the data-build and transition steps in dependency order.

Run from the project folder:
    python 04_scripts/run_data_pipeline.py

This runner covers the data build (00-04) and the transition fit (05_transitions.R).
The model table, the models and the checks (05b onward) are run with run_from_07.py and
the stage recipes in 00_docs/12_run_order.md; they are listed at the end of this run.
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

PYTHON_STEPS = [
    ("00_check_raw_data.py", ["--require-all"]),
    ("01_build_panel.py", []),
    ("01b_build_wonder_mortality.py", []),
    ("03_disease_groups.py", []),
    ("01c_build_analysis_panel.py", []),
    ("02_data_gate.py", []),
    ("04_simulation.py", []),
]

FOLLOW_ON = [
    "python 04_scripts/05b_build_model_table.py   (builds the model table; options in 00_docs/12_run_order.md)",
    "python run_from_07.py --from 6              (models, lead time, validation, spatial checks, placebos, tables)",
    "python run_from_07.py --dry-run             (shows the steps without running them)",
]

statuses = []


def run_python_step(script, args):
    print("\n" + "=" * 70 + f"\n{script}\n" + "=" * 70, flush=True)
    result = subprocess.run(
        [sys.executable, str(HERE / script), *args],
        cwd=ROOT,
        check=False,
    )
    if result.returncode:
        if script == "00_check_raw_data.py" and result.returncode == 2:
            print(
                "\nSTOPPED: one or more raw-data requirements are missing. "
                "See 00_docs/09_raw_data_check.md, fix those inputs, and rerun."
            )
        else:
            print(
                f"\nSTOPPED at {script} (exit code {result.returncode}). "
                "Fix the error above, then rerun the pipeline."
            )
        raise SystemExit(result.returncode)
    statuses.append((script, "COMPLETED"))


def check_r_dependencies():
    rscript = shutil.which("Rscript")
    if not rscript:
        return None, ["Rscript (not found on PATH)"]

    required = ["INLA", "dplyr", "readr", "Matrix", "sn"]
    adjacency = ROOT / "02_data" / "interim" / "ca_county_adjacency.csv"
    if not adjacency.exists():
        required.extend(["sf", "spdep", "tigris"])
    expression = (
        "required <- c("
        + ", ".join(repr(package) for package in required)
        + "); missing <- required[!vapply(required, requireNamespace, "
        + "logical(1), quietly=TRUE)]; "
        + "if (length(missing)) { cat(paste(missing, collapse='\\n')); "
        + "quit(status=2) }"
    )
    result = subprocess.run(
        [rscript, "-e", expression],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        missing = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if not missing:
            missing = ["R package preflight failed"]
        return rscript, missing
    return rscript, []


def run_transition_analysis():
    print("\n" + "=" * 70 + "\n05_transitions.R\n" + "=" * 70, flush=True)
    rscript, missing = check_r_dependencies()
    if missing:
        detail = ", ".join(missing)
        print(f"BLOCKED: 05_transitions.R requires unavailable dependencies: {detail}")
        statuses.append(("05_transitions.R", f"BLOCKED ({detail})"))
        return False

    result = subprocess.run(
        [rscript, str(HERE / "05_transitions.R")],
        cwd=ROOT,
        check=False,
    )
    if result.returncode:
        statuses.append(("05_transitions.R", f"FAILED (exit code {result.returncode})"))
        print(f"FAILED: 05_transitions.R exited with code {result.returncode}.")
        return False
    statuses.append(("05_transitions.R", "COMPLETED"))
    return True


for script, args in PYTHON_STEPS:
    run_python_step(script, args)

run_transition_analysis()

print("\nPipeline execution summary")
print("-" * 70)
for script, status in statuses:
    print(f"{status:16} {script}")

incomplete = [status for _, status in statuses if status != "COMPLETED"]
if incomplete:
    print("\nPipeline is incomplete: a step was blocked or failed (see above).")
    raise SystemExit(1)

print("\nData build and transition fit completed. Next steps:")
for line in FOLLOW_ON:
    print("  " + line)
'''

# folders that duplicate 05_results (verified by hash before moving)
IDENTICAL_COPIES = ["05_results_stage1_final", "05_results_s1_backup", "05_results_s1_backup3"]
HASH_FILES = ["model_scores_lfo.csv", "model_delta_auc_lfo.csv", "oof_predictions_lfo.csv"]
# superseded intermediate runs (nothing reads them); recoverable from the trash folder
SUPERSEDED = ["05_results_v1", "05_results_local"]
KEEP_RESULTS = ["05_results", "05_results_stage2", "05_results_stage3",
                "05_results_origoutcome_run", "05_results_addons"]
STRAY_FILES = ["run_from_07.py.bak", "text.md", "TASK.JSON", "check_ext_hiv.py"]
STRAY_DIRS = [".pytest_cache", ".pydevice", "04_scripts/__pycache__"]
EMPTY_DIRS = ["tests", "archive", "04_scripts/utils"]
ARCHIVE = Path("02_data/archive/cleanup_2026-11-05")
RESTORE = ["00_check_raw_data.py", "01c_build_analysis_panel.py"]


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="Tidy the project3 folder (nothing is deleted).")
    ap.add_argument("--apply", action="store_true", help="make the changes (default is a dry run)")
    a = ap.parse_args()
    root = Path.cwd()
    if not (root / "04_scripts").is_dir() or not (root / "02_data").is_dir():
        sys.exit("Run this from inside the project3 folder (it must contain 04_scripts and 02_data).")

    trash = root / f"_to_delete_{date.today().isoformat()}"
    mode = "APPLY" if a.apply else "DRY RUN"
    print(f"== tidy_project3 ({mode}) in {root}\n")

    def to_trash(rel, why):
        src = root / rel
        if not src.exists():
            return
        dst = trash / rel
        print(f"  move   {rel}  ->  {trash.name}/   [{why}]")
        if a.apply:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))

    # 1. redundant result folders
    print("1. Redundant result folders")
    main_tables = root / "05_results" / "tables"
    for name in IDENTICAL_COPIES:
        d = root / name
        if not d.exists():
            continue
        same = all(
            (d / "tables" / f).exists() and (main_tables / f).exists() and sha(d / "tables" / f) == sha(main_tables / f)
            for f in HASH_FILES
        )
        if same:
            to_trash(name, "identical key tables to 05_results")
        else:
            print(f"  SKIP   {name}: key tables differ from 05_results, check by hand")
    for name in SUPERSEDED:
        to_trash(name, "superseded intermediate run; confirm before emptying the trash")
    print("  keep   " + ", ".join(n for n in KEEP_RESULTS if (root / n).exists()))

    # stale logs copied into every results folder
    print("\n2. Stale run logs in tables/ (the real logs are in logs/)")
    for name in KEEP_RESULTS:
        t = root / name / "tables"
        if not t.is_dir():
            continue
        for p in sorted(t.glob("model_*_run.log")):
            if "hiv17" in p.name:
                continue
            to_trash(f"{name}/tables/{p.name}", "stale log from the first run")

    # stray files and folders
    print("\n3. Stray files and folders")
    for rel in STRAY_FILES + STRAY_DIRS:
        to_trash(rel, "stray or generated")
    env = root / "environment"
    if env.is_dir() and all(p.stat().st_size == 0 for p in env.rglob("*") if p.is_file()):
        to_trash("environment", "all files are 0 bytes (fill with real versions or drop)")
    for rel in EMPTY_DIRS:
        d = root / rel
    if d.is_dir() and not any(d.iterdir()):
        print(f"  SKIP {rel}/ [empty folder; preserved]")
    # restore scripts
    print("\n4. Restore data-build scripts that the runner needs")
    for name in RESTORE:
        dst = root / "04_scripts" / name
        src = root / ARCHIVE / name
        if dst.exists():
            print(f"  ok     04_scripts/{name} already there")
        elif src.exists():
            print(f"  copy   {ARCHIVE.as_posix()}/{name}  ->  04_scripts/")
            if a.apply:
                shutil.copy2(src, dst)
        else:
            print(f"  MISSING {name} (not in 04_scripts or the archive folder)")

    # text patches
    print("\n5. Text fixes")

    def patch_bytes(rel, pairs):
        p = root / rel
        if not p.exists():
            print(f"  skip   {rel} (not found)")
            return
        data = p.read_bytes()
        new = data
        for old, rep in pairs:
            new = new.replace(old.encode(), rep.encode())
        if new == data:
            print(f"  ok     {rel} (nothing to change)")
            return
        print(f"  patch  {rel}")
        if a.apply:
            p.write_bytes(new)

    patch_bytes("00_docs/00_overview.md", [("22_tripod_probast.md", "20_tripod_probast.md"),
                                           ("23_environment.md", "19_environment.md")])
    patch_bytes("00_docs/12_run_order.md", [("23_environment.md", "19_environment.md")])
    patch_bytes("04_scripts/test_leakage.py", [("python -m pytest tests -q", "python -m pytest 04_scripts -q")])

    cp = root / "tools" / "cleanup.ps1"
    if cp.exists():
        text = cp.read_bytes().decode("utf-8", errors="surrogateescape")
        pat = re.compile(r'(\s*"\.tmp_raw_check\.txt"),(\r?\n)\s*"04_scripts/01c_build_analysis_panel\.py",'
                         r'(\r?\n)\s*"04_scripts/00_check_raw_data\.py"')
        if pat.search(text):
            print("  patch  tools/cleanup.ps1 (stop it moving 00_check_raw_data.py and 01c_build_analysis_panel.py)")
            if a.apply:
                cp.write_bytes(pat.sub(lambda m: m.group(1), text).encode("utf-8", errors="surrogateescape"))
        else:
            print("  ok     tools/cleanup.ps1 (nothing to change)")

    rp = root / "04_scripts" / "run_data_pipeline.py"
    if rp.exists() and rp.read_text(encoding="utf-8", errors="ignore").replace("\r\n", "\n") == NEW_RUNNER:
        print("  ok     04_scripts/run_data_pipeline.py already updated")
    else:
        print("  replace 04_scripts/run_data_pipeline.py (old copy kept in the trash folder)")
        if a.apply:
            if rp.exists():
                (trash / "04_scripts").mkdir(parents=True, exist_ok=True)
                shutil.copy2(rp, trash / "04_scripts" / "run_data_pipeline.py.old")
            rp.write_text(NEW_RUNNER, encoding="utf-8")

    print()
    if a.apply:
        print("Done. Next: python -m pytest 04_scripts -q ; python tools/make_manifest.py ; "
              "python run_from_07.py --dry-run ; then commit and add a NEW tag.")
    else:
        print("Dry run only, nothing changed. Re-run with --apply when the list looks right.")


if __name__ == "__main__":
    main()
