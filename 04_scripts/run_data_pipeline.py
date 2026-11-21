"""Run the data-build and transition steps in dependency order.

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
