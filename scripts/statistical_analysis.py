#!/usr/bin/env python3
"""
sci-method A/B Experiment — Statistical Analysis
=================================================
Inputs: reviews/reviewer_scores.json
Outputs:
  analysis/descriptives.json
  analysis/wilcoxon_results.json
  analysis/icc_results.json
  analysis/omnibus_lmm.json
  analysis/summary_report.md
"""

import json
import numpy as np
import pandas as pd
from pathlib import Path
from scipy import stats
from scipy.stats import wilcoxon, shapiro

REVIEWS_DIR = Path("/home/juke/claudedocs/sci_method_ab/reviews")
ANALYSIS_DIR = Path("/home/juke/claudedocs/sci_method_ab/analysis")
ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)

MEASURES = [f"M{i}" for i in range(1, 8)]
MEASURE_NAMES = {
    "M1": "Premise Challenge",
    "M2": "Hypothesis Count+Quality",
    "M3": "Falsifiability Coverage",
    "M4": "Counter-Evidence Depth",
    "M5": "Confidence Interval Spec.",
    "M6": "Pre-mortem Rigor",
    "M7": "Output Efficiency",
}


def cliffs_delta(a, b):
    """Non-parametric effect size: Cliff's delta."""
    n_a, n_b = len(a), len(b)
    count = sum(1 if ai > bi else (-1 if ai < bi else 0)
                for ai in a for bi in b)
    return count / (n_a * n_b)


def interpret_cliffs(d: float) -> str:
    abs_d = abs(d)
    if abs_d < 0.147:
        return "negligible"
    elif abs_d < 0.330:
        return "small"
    elif abs_d < 0.474:
        return "medium"
    else:
        return "large"


def cohens_d(a, b):
    """Cohen's d effect size."""
    n_a, n_b = len(a), len(b)
    if n_a < 2 or n_b < 2:
        return None
    pooled_std = np.sqrt(((n_a-1)*np.var(a,ddof=1) + (n_b-1)*np.var(b,ddof=1)) / (n_a+n_b-2))
    if pooled_std == 0:
        return 0.0
    return (np.mean(a) - np.mean(b)) / pooled_std


def icc_two_way_absolute(data_matrix):
    """ICC(2,1) absolute agreement — reviewers × subjects."""
    # data_matrix: rows=subjects, cols=reviewers
    n, k = data_matrix.shape
    grand_mean = np.mean(data_matrix)
    ss_total = np.sum((data_matrix - grand_mean)**2)
    row_means = np.mean(data_matrix, axis=1)
    col_means = np.mean(data_matrix, axis=0)
    ss_rows = k * np.sum((row_means - grand_mean)**2)
    ss_cols = n * np.sum((col_means - grand_mean)**2)
    ss_error = ss_total - ss_rows - ss_cols
    ms_rows = ss_rows / (n - 1) if n > 1 else 0
    ms_cols = ss_cols / (k - 1) if k > 1 else 0
    ms_error = ss_error / ((n-1)*(k-1)) if n > 1 and k > 1 else 0
    # ICC(2,1) absolute
    icc = (ms_rows - ms_error) / (ms_rows + (k-1)*ms_error + k*(ms_cols-ms_error)/n) \
          if ms_rows > 0 else 0
    return float(np.clip(icc, -1, 1))


def run_analysis():
    scores_path = REVIEWS_DIR / "reviewer_scores_v2.json"
    if not scores_path.exists():
        print("❌ reviewer_scores.json not found. Run reviewer_pipeline.py first.")
        return

    df = pd.DataFrame(json.load(open(scores_path)))
    print(f"Loaded {len(df)} score rows")
    print(f"Conditions: {df['condition'].value_counts().to_dict()}")
    print(f"Reviewers: {df['reviewer'].unique()}")
    print()

    results = {
        "metadata": {
            "n_rows": len(df),
            "n_A": int((df['condition']=='A').sum()),
            "n_B": int((df['condition']=='B').sum()),
            "reviewers": df['reviewer'].unique().tolist(),
            "problems": df['problem'].unique().tolist(),
        },
        "descriptives": {},
        "wilcoxon": {},
        "cliffs_delta": {},
        "cohens_d": {},
        "bh_fdr_corrected": {},
        "icc": {},
        "omnibus": {},
    }

    # ── Descriptives per measure × condition ──
    print("=== DESCRIPTIVES ===")
    for m in MEASURES:
        if m not in df.columns:
            print(f"  {m}: missing in data")
            continue
        for cond in ["A", "B"]:
            vals = df[df['condition']==cond][m].dropna().tolist()
            results["descriptives"][f"{m}_{cond}"] = {
                "mean": float(np.mean(vals)) if vals else None,
                "sd": float(np.std(vals, ddof=1)) if len(vals)>1 else None,
                "median": float(np.median(vals)) if vals else None,
                "n": len(vals),
            }
        a_mean = results["descriptives"][f"{m}_A"]["mean"]
        b_mean = results["descriptives"][f"{m}_B"]["mean"]
        print(f"  {m} ({MEASURE_NAMES.get(m,m)}): A={a_mean:.2f}, B={b_mean:.2f}, diff={a_mean-b_mean:.2f}" if a_mean and b_mean else f"  {m}: insufficient data")

    # ── Pairwise Wilcoxon signed-rank + Cliff's delta ──
    print("\n=== PAIRWISE WILCOXON + EFFECT SIZE ===")
    p_values = {}
    for m in MEASURES:
        if m not in df.columns:
            continue
        a_vals = df[df['condition']=='A'][m].dropna().tolist()
        b_vals = df[df['condition']=='B'][m].dropna().tolist()
        min_n = min(len(a_vals), len(b_vals))
        if min_n < 5:
            print(f"  {m}: insufficient n ({min_n})")
            continue
        a_arr = np.array(a_vals[:min_n])
        b_arr = np.array(b_vals[:min_n])
        diff = a_arr - b_arr
        if np.all(diff == 0):
            p_val = 1.0
            stat = 0.0
        else:
            try:
                stat, p_val = wilcoxon(diff, alternative='two-sided')
            except Exception as e:
                p_val = None
                stat = None
        d_cliff = cliffs_delta(a_vals, b_vals)
        d_cohen = cohens_d(a_vals, b_vals)
        results["wilcoxon"][m] = {"statistic": float(stat) if stat else None, "p": float(p_val) if p_val else None}
        results["cliffs_delta"][m] = {"delta": float(d_cliff), "interpretation": interpret_cliffs(d_cliff)}
        results["cohens_d"][m] = float(d_cohen) if d_cohen is not None else None
        if p_val:
            p_values[m] = p_val
            sig = "*" if p_val < 0.05 else ""
            print(f"  {m}: W={stat:.1f}, p={p_val:.4f}{sig}, Cliff's δ={d_cliff:.3f} ({interpret_cliffs(d_cliff)}), Cohen's d={d_cohen:.3f}")

    # ── Benjamini-Hochberg FDR correction ──
    if p_values:
        sorted_m = sorted(p_values.items(), key=lambda x: x[1])
        k = len(sorted_m)
        bh_threshold = 0.05
        bh_results = {}
        for i, (m, p) in enumerate(sorted_m):
            bh_crit = (i+1)/k * bh_threshold
            bh_results[m] = {"p_raw": float(p), "bh_critical": float(bh_crit), "significant_bh": bool(p <= bh_crit)}
        results["bh_fdr_corrected"] = bh_results
        print(f"\n  BH-FDR corrected (q=0.05):")
        for m, v in bh_results.items():
            sig = "✓" if v["significant_bh"] else "✗"
            print(f"    {m}: p={v['p_raw']:.4f}, BH_crit={v['bh_critical']:.4f} {sig}")

    # ── ICC (2-way absolute, per measure) ──
    print("\n=== INTER-RATER RELIABILITY (ICC) ===")
    reviewers = df['reviewer'].unique().tolist()
    for m in MEASURES:
        if m not in df.columns or len(reviewers) < 2:
            continue
        # Build matrix: rows = unique (problem, condition, rep), cols = reviewers
        icc_rows = []
        for (problem, condition, rep), group in df.groupby(['problem','condition','rep']):
            row_scores = []
            for rev in reviewers:
                rev_score = group[group['reviewer']==rev][m].tolist()
                row_scores.append(float(rev_score[0]) if rev_score else np.nan)
            if not any(np.isnan(s) for s in row_scores):
                icc_rows.append(row_scores)
        if len(icc_rows) < 3:
            continue
        mat = np.array(icc_rows)
        icc_val = icc_two_way_absolute(mat)
        interp = "excellent" if icc_val > 0.9 else "good" if icc_val > 0.75 else \
                 "acceptable" if icc_val > 0.6 else "poor"
        results["icc"][m] = {"icc_2k": float(icc_val), "interpretation": interp, "n_subjects": len(icc_rows)}
        print(f"  {m}: ICC(2,k)={icc_val:.3f} ({interp})")

    # ── Omnibus: LMM or ANOVA proxy ──
    print("\n=== OMNIBUS TEST (approximation) ===")
    try:
        import statsmodels.formula.api as smf
        df_clean = df.dropna(subset=MEASURES).copy()
        for m in MEASURES:
            if m in df_clean.columns:
                df_clean[m] = pd.to_numeric(df_clean[m], errors='coerce')
        df_long = df_clean.melt(
            id_vars=['problem','condition','rep','reviewer'],
            value_vars=[m for m in MEASURES if m in df_clean.columns],
            var_name='measure', value_name='score'
        ).dropna(subset=['score'])
        df_long['condition_bin'] = (df_long['condition']=='A').astype(int)
        if len(df_long) > 10:
            try:
                lmm = smf.mixedlm("score ~ condition_bin + measure",
                                   df_long, groups=df_long['problem'])
                lmm_fit = lmm.fit(reml=False)
                cond_pval = float(lmm_fit.pvalues.get('condition_bin', np.nan))
                cond_coef = float(lmm_fit.params.get('condition_bin', np.nan))
                results["omnibus"] = {
                    "test": "LMM (condition as fixed, problem as random)",
                    "condition_coefficient": cond_coef,
                    "condition_p": cond_pval,
                    "aic": float(lmm_fit.aic),
                    "n_obs": len(df_long),
                }
                print(f"  LMM: condition β={cond_coef:.3f}, p={cond_pval:.4f}, AIC={lmm_fit.aic:.1f}")
            except Exception as e:
                print(f"  LMM failed: {e}")
                results["omnibus"] = {"error": str(e)}
    except ImportError:
        print("  statsmodels not available for LMM")

    # ── Save all results ──
    with open(ANALYSIS_DIR / "full_results.json", "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    # ── Summary markdown ──
    generate_summary_md(results, df)
    print(f"\n✅ Analysis complete → {ANALYSIS_DIR}/")


def generate_summary_md(results: dict, df: pd.DataFrame):
    lines = [
        "# sci-method Agent A/B Validation — Results Summary",
        f"\n**Date**: {pd.Timestamp.now().strftime('%Y-%m-%d')}",
        f"**N observations**: {results['metadata']['n_rows']}",
        f"**Conditions**: A (sci-method, N={results['metadata']['n_A']}), B (baseline, N={results['metadata']['n_B']})",
        f"**Reviewers**: {', '.join(results['metadata']['reviewers'])}",
        "\n---\n",
        "## Descriptives (Mean ± SD)\n",
        "| Measure | A (sci-method) | B (baseline) | Diff |",
        "|---|---|---|---|",
    ]
    for m in MEASURES:
        a = results["descriptives"].get(f"{m}_A", {})
        b = results["descriptives"].get(f"{m}_B", {})
        if a.get("mean") and b.get("mean"):
            diff = a["mean"] - b["mean"]
            lines.append(
                f"| {m} ({MEASURE_NAMES.get(m,m)}) | "
                f"{a['mean']:.2f} ± {a.get('sd',0):.2f} | "
                f"{b['mean']:.2f} ± {b.get('sd',0):.2f} | "
                f"**{diff:+.2f}** |"
            )
    lines.append("\n## Pairwise Tests (Wilcoxon + BH-FDR corrected)\n")
    lines.append("| Measure | p (raw) | BH sig | Cliff's δ | Effect |")
    lines.append("|---|---|---|---|---|")
    for m in MEASURES:
        wil = results["wilcoxon"].get(m, {})
        bh = results["bh_fdr_corrected"].get(m, {})
        cd = results["cliffs_delta"].get(m, {})
        if wil.get("p") is not None:
            sig = "✅" if bh.get("significant_bh") else "—"
            lines.append(
                f"| {m} | {wil['p']:.4f} | {sig} | "
                f"{cd.get('delta',0):.3f} | {cd.get('interpretation','-')} |"
            )
    lines.append("\n## Inter-Rater Reliability (ICC)\n")
    lines.append("| Measure | ICC(2,k) | Interpretation |")
    lines.append("|---|---|---|")
    for m, v in results.get("icc", {}).items():
        lines.append(f"| {m} | {v['icc_2k']:.3f} | {v['interpretation']} |")
    omni = results.get("omnibus", {})
    if "condition_p" in omni:
        lines.append("\n## Omnibus Test (LMM)")
        lines.append(f"\n- Condition β = {omni['condition_coefficient']:.3f}")
        lines.append(f"- Condition p = {omni['condition_p']:.4f}")
        lines.append(f"- AIC = {omni['aic']:.1f}")
        lines.append(f"- N_obs = {omni['n_obs']}")
    summary_path = ANALYSIS_DIR / "summary_report.md"
    with open(summary_path, "w") as f:
        f.write("\n".join(lines))
    print(f"  Summary → {summary_path}")


if __name__ == "__main__":
    run_analysis()
