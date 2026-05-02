#!/usr/bin/env python3
"""
sci-method A/B Experiment — Independent Reviewer Pipeline
==========================================================
Sends 30 blinded responses to 3 LLM reviewers via LiteLLM proxy.
Output: reviews/reviewer_scores.json + reviews/raw_responses/*.json
"""

import json
import os
import random
import time
import requests
from pathlib import Path
from datetime import datetime

# Config
PROXY_URL = "http://localhost:4000"
API_KEY = "sk-admin-db5db520775845b8957ec75b29b61f32"
RUNS_DIR = Path("/home/juke/claudedocs/sci_method_ab/runs")
REVIEWS_DIR = Path("/home/juke/claudedocs/sci_method_ab/reviews")
ANALYSIS_DIR = Path("/home/juke/claudedocs/sci_method_ab/analysis")
STIMULUS_FILE = Path("/home/juke/claudedocs/sci_method_ab/stimulus.json")
RUBRIC_FILE = Path("/home/juke/claudedocs/sci_method_ab/rubric.json")

REVIEWS_DIR.mkdir(parents=True, exist_ok=True)
(REVIEWS_DIR / "raw_responses").mkdir(parents=True, exist_ok=True)

# Reviewer models (cross-vendor ensemble)
REVIEWERS = {
    "gemini": "google/gemini-3.1-pro-preview",
    "gpt": "openai/gpt-5.4-pro",
    "opus": "claude-opus-4-6",
}

PROBLEM_IDS = ["P1", "P2", "P3", "P4", "P5"]
CONDITIONS = ["A", "B"]
REPS = [1, 2, 3]


def load_rubric() -> dict:
    with open(RUBRIC_FILE) as f:
        return json.load(f)


def load_response(problem: str, condition: str, rep: int) -> str:
    path = RUNS_DIR / f"{problem}_{condition}_rep{rep}.txt"
    if not path.exists():
        print(f"  WARNING: Missing file {path.name}")
        return None
    return path.read_text(encoding="utf-8").strip()


def build_blinding_map() -> dict:
    """Randomize A/B label to X/Y for blinding."""
    if random.random() > 0.5:
        return {"A": "Condition X", "B": "Condition Y", "A_label": "X", "B_label": "Y"}
    return {"A": "Condition Y", "B": "Condition X", "A_label": "Y", "B_label": "X"}


def build_reviewer_prompt(problem_text: str, resp_a: str, resp_b: str,
                           blinding: dict, rubric: dict) -> list[dict]:
    """Build messages for reviewer LLM."""
    measures_desc = "\n".join(
        f"- M{i+1} ({v['name']}): {v['definition']}\n"
        f"  10={v['anchors']['10']}\n  0={v['anchors']['0']}"
        for i, (k, v) in enumerate(rubric["measures"].items())
    )
    calibration = rubric["reviewer_instructions"]["calibration_example"]

    system = f"""You are an independent expert reviewer evaluating AI assistant responses.
{rubric["reviewer_instructions"]["blinding"]}
{rubric["reviewer_instructions"]["anti_affinity"]}

**EVALUATION RUBRIC (0-10 per measure)**:
{measures_desc}

**CALIBRATION EXAMPLE** (to calibrate your scale):
Scenario: {calibration["scenario"]}
Expected scores: {json.dumps(calibration["expected_scores"])}

**OUTPUT FORMAT (strict JSON only)**:
{{
  "M1": <int 0-10>,
  "M2": <int 0-10>,
  "M3": <int 0-10>,
  "M4": <int 0-10>,
  "M5": <int 0-10>,
  "M6": <int 0-10>,
  "M7": <int 0-10>,
  "justification": "<50-100 word reasoning>"
}}

Return ONLY the JSON object. No markdown, no explanation outside the JSON."""

    user = f"""**Problem presented to both AI assistants:**
{problem_text}

---
**{blinding['A']} Response:**
{resp_a[:4000]}{'...[truncated]' if len(resp_a) > 4000 else ''}

---
**{blinding['B']} Response:**
{resp_b[:4000]}{'...[truncated]' if len(resp_b) > 4000 else ''}

---
Evaluate BOTH responses on all 7 measures (0-10). Return JSON for EACH separately:

Response for {blinding['A']}:
[JSON here]

Response for {blinding['B']}:
[JSON here]"""

    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user}
    ]


def call_reviewer(model: str, messages: list[dict], reviewer_name: str,
                   trial_id: str, retry: int = 2) -> str:
    """Call LiteLLM proxy reviewer."""
    for attempt in range(retry + 1):
        try:
            response = requests.post(
                f"{PROXY_URL}/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": 1000,
                    "temperature": 0.1,
                },
                timeout=120,
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            return content
        except Exception as e:
            print(f"  [{reviewer_name}] {trial_id} attempt {attempt+1} failed: {e}")
            if attempt < retry:
                time.sleep(5 * (attempt + 1))
    return None


def parse_scores(raw_text: str, condition_label: str) -> dict | None:
    """Extract JSON scores for a condition from reviewer response."""
    import re
    # Find JSON block after condition label mention
    pattern = rf"{re.escape(condition_label)}[:\s]*\n\s*(\{{[^}}]+\}})"
    match = re.search(pattern, raw_text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except Exception:
            pass
    # Fallback: find all JSON objects in text
    jsons = re.findall(r'\{[^{}]+\}', raw_text, re.DOTALL)
    if len(jsons) >= 2:
        try:
            idx = 0 if "X" in condition_label else 1
            return json.loads(jsons[idx])
        except Exception:
            pass
    return None


def run_pipeline():
    rubric = load_rubric()
    stimulus = json.load(open(STIMULUS_FILE))
    problems_map = {p["id"]: p["text"] for p in stimulus["problems"]}

    all_scores = []
    trial_idx = 0

    for problem in PROBLEM_IDS:
        for rep in REPS:
            trial_idx += 1
            resp_a = load_response(problem, "A", rep)
            resp_b = load_response(problem, "B", rep)

            if resp_a is None or resp_b is None:
                print(f"[{trial_idx}/15] SKIP {problem} rep{rep} — missing file(s)")
                continue

            blinding = build_blinding_map()
            print(f"\n[{trial_idx}/15] Reviewing {problem} rep{rep} "
                  f"(A={blinding['A_label']}, B={blinding['B_label']})")

            messages = build_reviewer_prompt(
                problems_map[problem], resp_a, resp_b, blinding, rubric
            )

            for reviewer_name, model in REVIEWERS.items():
                print(f"  → {reviewer_name} ({model})", end="", flush=True)
                raw = call_reviewer(model, messages, reviewer_name,
                                     f"{problem}_rep{rep}")
                if raw is None:
                    print(" ❌ failed")
                    continue

                # Save raw response
                raw_path = REVIEWS_DIR / "raw_responses" / \
                    f"{problem}_rep{rep}_{reviewer_name}.json"
                with open(raw_path, "w") as f:
                    json.dump({
                        "trial": f"{problem}_rep{rep}",
                        "reviewer": reviewer_name,
                        "model": model,
                        "blinding": blinding,
                        "raw_response": raw,
                        "timestamp": datetime.now().isoformat(),
                    }, f, ensure_ascii=False, indent=2)

                # Parse scores for both conditions
                label_a = f"Condition {blinding['A_label']}"
                label_b = f"Condition {blinding['B_label']}"
                scores_a = parse_scores(raw, label_a)
                scores_b = parse_scores(raw, label_b)

                for cond_label, scores, true_cond in [
                    (label_a, scores_a, "A"),
                    (label_b, scores_b, "B")
                ]:
                    if scores and all(f"M{i}" in scores for i in range(1, 8)):
                        row = {
                            "problem": problem,
                            "rep": rep,
                            "condition": true_cond,
                            "reviewer": reviewer_name,
                            "blinded_label": cond_label,
                            **{k: v for k, v in scores.items()
                               if k.startswith("M") or k == "justification"},
                        }
                        all_scores.append(row)
                        print(f" ✓ (A:{scores_a and [scores_a.get(f'M{i}') for i in range(1,8)]})", end="")
                    else:
                        print(f" ⚠ parse fail for {true_cond}", end="")

                print()
                time.sleep(1)  # brief pause between reviewers

    # Save consolidated scores
    out_path = REVIEWS_DIR / "reviewer_scores.json"
    with open(out_path, "w") as f:
        json.dump(all_scores, f, ensure_ascii=False, indent=2)
    print(f"\n✅ Reviewer pipeline complete. {len(all_scores)} score rows → {out_path}")
    return all_scores


if __name__ == "__main__":
    print(f"=== sci-method A/B Reviewer Pipeline ===")
    print(f"Models: {list(REVIEWERS.values())}")
    print(f"Trials: 15 (5 problems × 3 reps)")
    print(f"Reviewers: {len(REVIEWERS)}")
    print(f"Expected score rows: 15 × 2 conditions × {len(REVIEWERS)} reviewers = {15*2*3}")
    print()
    run_pipeline()
