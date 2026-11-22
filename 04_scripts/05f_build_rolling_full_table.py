"""Build ABCD model tables from the full rolling-origin labels (05e_transitions_rolling_full.R).

For each threshold tau the up-crossing label is recomputed from the saved posterior probabilities:
    up = (p_rising_local >= tau) AND (p_rising_local_previous < tau)
so 0.70 / 0.80 / 0.90 need no new INLA fits. The model table is then built with the same code as the
original analysis (05b_build_model_table.build_model_table), so features are identical.

Run from the project root:
    python 04_scripts/05f_build_rolling_full_table.py --tag=full
    python 04_scripts/05f_build_rolling_full_table.py --tag=full --taus 0.70 0.80 0.90

Output per tau:
    02_data/processed/transitions_rolling_full_<tag>_tau0.80.csv   (label file used)
    02_data/processed/model_table_rolling_full_<tag>_tau0.80.csv   (input for 06_models_ABCD.R)
    05_results/transitions/rolling_full_event_counts_<tag>.csv     (events per origin and tau)
"""
import argparse
import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "02_data" / "processed"
RES = ROOT / "05_results" / "transitions"

spec = importlib.util.spec_from_file_location("b05", Path(__file__).with_name("05b_build_model_table.py"))
b05 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b05)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", default="full")
    ap.add_argument("--taus", nargs="+", type=float, default=[0.70, 0.80, 0.90])
    ap.add_argument("--test_origins", nargs="+", type=int, default=[2017, 2018, 2019, 2020],
                    help="origins used only for the printed event summary")
    args = ap.parse_args()

    src = PROC / f"transitions_rolling_full_{args.tag}.csv"
    if not src.is_file():
        raise SystemExit(f"Missing {src}. Run 05e_transitions_rolling_full.R --tag={args.tag} first.")
    t = pd.read_csv(src, dtype={"fips": "string"})
    t["fips"] = t["fips"].str.zfill(5)

    # Integrity checks before anything is scored.
    key = ["fips", "year", "disease"]
    if t.duplicated(key).any():
        raise SystemExit("Duplicate fips-year-disease rows: origins overlap or the file was appended twice.")
    if not (t["year"] == t["forecast_origin"] + 1).all():
        raise SystemExit("year must equal forecast_origin + 1 in every row.")
    n_orig = t["forecast_origin"].nunique()
    n_dis = t["disease"].nunique()
    n_cty = t["fips"].nunique()
    print(f"Labels: {len(t):,} rows | origins {t.forecast_origin.min()}-{t.forecast_origin.max()} ({n_orig}) | "
          f"{n_dis} diseases | {n_cty} counties")
    expected = n_orig * n_dis * n_cty
    if len(t) != expected:
        print(f"WARNING: expected {expected:,} rows for a complete grid, found {len(t):,} "
              f"(a disease may be missing for some origins; this is normal only for very early origins).")

    counts = []
    for tau in args.taus:
        col = "up_tau"
        t[col] = ((t["p_rising_local"] >= tau) & (t["p_rising_local_previous"] < tau)).astype(int)
        lab = PROC / f"transitions_rolling_full_{args.tag}_tau{tau:.2f}.csv"
        t[["fips", "year", "forecast_origin", "disease", "group", "p_rising_local",
           "p_rising_local_previous", col]].to_csv(lab, index=False)
        out = PROC / f"model_table_rolling_full_{args.tag}_tau{tau:.2f}.csv"
        b05.build_model_table(lab, out, col)
        mt = pd.read_csv(out)
        for T in sorted(mt["year"].unique()):
            counts.append({"tau": tau, "origin": int(T), "rows": int((mt.year == T).sum()),
                           "events": int(mt.loc[mt.year == T, "up"].sum()),
                           "train_events_before_origin": int(mt.loc[mt.year <= T - 1, "up"].sum())})
    c = pd.DataFrame(counts)
    RES.mkdir(parents=True, exist_ok=True)
    c.to_csv(RES / f"rolling_full_event_counts_{args.tag}.csv", index=False)

    print("\nEvents at the scored origins (and labelled training events available before each origin):")
    show = c[c["origin"].isin(args.test_origins)].pivot(index="origin", columns="tau",
                                                       values=["events", "train_events_before_origin"])
    print(show.to_string())
    print("\nNext (one command per threshold you want):")
    for tau in args.taus:
        tg = f"rollfull_tau{int(round(tau * 100)):03d}"
        print(f"  Rscript 04_scripts/06_models_ABCD.R --input=02_data/processed/"
              f"model_table_rolling_full_{args.tag}_tau{tau:.2f}.csv --n_test=4 --boot=500 --tag={tg}")


if __name__ == "__main__":
    main()
