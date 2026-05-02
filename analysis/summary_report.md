# sci-method Agent A/B Validation — Results Summary

**Date**: 2026-05-02
**N observations**: 90
**Conditions**: A (sci-method, N=45), B (baseline, N=45)
**Reviewers**: sonnet, gpt, gemini

---

## Descriptives (Mean ± SD)

| Measure | A (sci-method) | B (baseline) | Diff |
|---|---|---|---|
| M1 (Premise Challenge) | 9.64 ± 0.48 | 7.67 ± 3.70 | **+1.98** |
| M2 (Hypothesis Count+Quality) | 10.00 ± 0.00 | 7.27 ± 2.88 | **+2.73** |
| M3 (Falsifiability Coverage) | 9.82 ± 0.61 | 6.56 ± 2.68 | **+3.27** |
| M4 (Counter-Evidence Depth) | 9.27 ± 0.89 | 6.16 ± 3.54 | **+3.11** |
| M5 (Confidence Interval Spec.) | 9.04 ± 0.93 | 6.24 ± 3.12 | **+2.80** |
| M6 (Pre-mortem Rigor) | 8.20 ± 1.31 | 6.67 ± 3.59 | **+1.53** |
| M7 (Output Efficiency) | 8.20 ± 1.62 | 8.91 ± 0.85 | **-0.71** |

## Pairwise Tests (Wilcoxon + BH-FDR corrected)

| Measure | p (raw) | BH sig | Cliff's δ | Effect |
|---|---|---|---|---|
| M1 | 0.0022 | ✅ | 0.323 | small |
| M2 | 0.0000 | ✅ | 0.911 | large |
| M3 | 0.0000 | ✅ | 0.901 | large |
| M4 | 0.0000 | ✅ | 0.554 | large |
| M5 | 0.0000 | ✅ | 0.682 | large |
| M6 | 0.0209 | ✅ | 0.123 | negligible |
| M7 | 0.0021 | ✅ | -0.258 | small |

## Inter-Rater Reliability (ICC)

| Measure | ICC(2,k) | Interpretation |
|---|---|---|
| M1 | 0.968 | excellent |
| M2 | 0.678 | acceptable |
| M3 | 0.727 | acceptable |
| M4 | 0.853 | good |
| M5 | 0.851 | good |
| M6 | 0.888 | good |
| M7 | 0.147 | poor |

## Omnibus Test (LMM)

- Condition β = 2.102
- Condition p = 0.0000
- AIC = 2672.2
- N_obs = 630