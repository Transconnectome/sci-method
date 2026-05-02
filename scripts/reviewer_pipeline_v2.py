#!/usr/bin/env python3
"""
sci-method A/B Reviewer Pipeline v2 — Single-condition per call
================================================================
Each reviewer call evaluates ONE response (not both at once).
Total: 15 trials × 2 conditions × 3 reviewers = 90 calls.
"""

import json
import os
import time
import requests
from pathlib import Path
from datetime import datetime

PROXY_URL = "http://localhost:4000"
API_KEY = "sk-admin-db5db520775845b8957ec75b29b61f32"
RUNS_DIR = Path("/home/juke/claudedocs/sci_method_ab/runs")
REVIEWS_DIR = Path("/home/juke/claudedocs/sci_method_ab/reviews")
STIMULUS_FILE = Path("/home/juke/claudedocs/sci_method_ab/stimulus.json")
RUBRIC_FILE = Path("/home/juke/claudedocs/sci_method_ab/rubric.json")

REVIEWS_DIR.mkdir(parents=True, exist_ok=True)
(REVIEWS_DIR / "raw_v2").mkdir(parents=True, exist_ok=True)

REVIEWERS = {
    "gemini": "google/gemini-3.1-pro-preview",
    "gpt": "openai/gpt-5.4-pro",
    "opus": "claude-opus-4-6",
}

PROBLEM_IDS = ["P1", "P2", "P3", "P4", "P5"]
CONDITIONS = ["A", "B"]
REPS = [1, 2, 3]
MEASURES = [f"M{i}" for i in range(1, 8)]


def load_rubric() -> dict:
    return json.load(open(RUBRIC_FILE))


def build_single_prompt(problem_text: str, response: str, rubric: dict) -> str:
    measures_desc = "\n".join(
        f"M{i+1} ({v['name']}): 0={v['anchors']['0']} | 10={v['anchors']['10']}"
        for i, (k, v) in enumerate(rubric["measures"].items())
    )

    return f"""You are an expert reviewer evaluating one AI assistant response.
Evaluate objectively. Do not favor any AI model family.

**PROBLEM:**
{problem_text}

**RESPONSE TO EVALUATE:**
{response[:3500]}{"...[truncated]" if len(response) > 3500 else ""}

**MEASURES (0-10 each):**
{measures_desc}

Return ONLY valid JSON (no markdown, no explanation):
{{"M1": <int>, "M2": <int>, "M3": <int>, "M4": <int>, "M5": <int>, "M6": <int>, "M7": <int>, "justification": "<50 words>"}}"""


def call_reviewer(model: str, prompt: str, trial_id: str, reviewer_name: str, retry=2) -> str | None:
    for attempt in range(retry + 1):
        try:
            resp = requests.post(
                f"{PROXY_URL}/v1/chat/completions",
                headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": 600, "temperature": 0.0},
                timeout=90,
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
        except Exception as e:
            print(f"  [{reviewer_name}] {trial_id} attempt {attempt+1}: {e}")
            if attempt < retry:
                time.sleep(3 * (attempt + 1))
    return None


def parse_scores(text: str) -> dict | None:
    import re
    # Strip markdown fences
    text = re.sub(r'```(?:json)?', '', text).strip()
    # Find first JSON object
    match = re.search(r'\{[^{}]+\}', text, re.DOTALL)
    if match:
        try:
            d = json.loads(match.group())
            if all(f"M{i}" in d for i in range(1, 8)):
                return d
        except Exception:
            pass
    return None


def run():
    rubric = load_rubric()
    stimulus = json.load(open(STIMULUS_FILE))
    problems_map = {p["id"]: p["text"] for p in stimulus["problems"]}

    all_scores = []
    n = 0
    total = len(PROBLEM_IDS) * len(REPS) * len(CONDITIONS) * len(REVIEWERS)
    print(f"=== sci-method A/B Reviewer Pipeline v2 ===")
    print(f"Total calls: {total} (5×3×2×3)")
    print()

    for problem in PROBLEM_IDS:
        for rep in REPS:
            for condition in CONDITIONS:
                run_file = RUNS_DIR / f"{problem}_{condition}_rep{rep}.txt"
                if not run_file.exists():
                    print(f"SKIP {problem}_{condition}_rep{rep} — missing")
                    continue
                response_text = run_file.read_text(encoding="utf-8").strip()
                prompt = build_single_prompt(problems_map[problem], response_text, rubric)

                for rev_name, model in REVIEWERS.items():
                    n += 1
                    trial_id = f"{problem}_{condition}_rep{rep}_{rev_name}"
                    out_file = REVIEWS_DIR / "raw_v2" / f"{trial_id}.json"

                    # Skip if already done
                    if out_file.exists():
                        try:
                            existing = json.load(open(out_file))
                            if existing.get("scores") and all(f"M{i}" in existing["scores"] for i in range(1, 8)):
                                all_scores.append({
                                    "problem": problem, "rep": rep, "condition": condition,
                                    "reviewer": rev_name, **existing["scores"]
                                })
                                print(f"[{n}/{total}] {trial_id} (cached)")
                                continue
                        except Exception:
                            pass

                    print(f"[{n}/{total}] {trial_id}...", end="", flush=True)
                    raw = call_reviewer(model, prompt, trial_id, rev_name)

                    if raw is None:
                        print(" ❌")
                        continue

                    scores = parse_scores(raw)
                    record = {
                        "trial": trial_id, "problem": problem, "rep": rep,
                        "condition": condition, "reviewer": rev_name, "model": model,
                        "raw": raw, "scores": scores,
                        "timestamp": datetime.now().isoformat()
                    }
                    with open(out_file, "w") as f:
                        json.dump(record, f, ensure_ascii=False, indent=2)

                    if scores:
                        all_scores.append({
                            "problem": problem, "rep": rep, "condition": condition,
                            "reviewer": rev_name, **scores
                        })
                        print(f" ✓ M1={scores.get('M1')} M2={scores.get('M2')} M3={scores.get('M3')}")
                    else:
                        print(f" ⚠ parse fail — raw: {raw[:80]}")

                    time.sleep(0.5)

    out_path = REVIEWS_DIR / "reviewer_scores_v2.json"
    with open(out_path, "w") as f:
        json.dump(all_scores, f, ensure_ascii=False, indent=2)
    print(f"\n✅ Done. {len(all_scores)}/{total} rows → {out_path}")
    return all_scores


if __name__ == "__main__":
    run()
