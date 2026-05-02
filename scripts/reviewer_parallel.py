#!/usr/bin/env python3
"""Parallel reviewer pipeline — all 90 calls concurrently (thread pool)."""

import json, time, requests, re
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

PROXY_URL = "http://localhost:4000"
API_KEY = "sk-admin-db5db520775845b8957ec75b29b61f32"
RUNS_DIR = Path("/home/juke/claudedocs/sci_method_ab/runs")
REVIEWS_DIR = Path("/home/juke/claudedocs/sci_method_ab/reviews")
STIMULUS_FILE = Path("/home/juke/claudedocs/sci_method_ab/stimulus.json")
RUBRIC_FILE = Path("/home/juke/claudedocs/sci_method_ab/rubric.json")
CACHE_DIR = REVIEWS_DIR / "raw_v2"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

REVIEWERS = {
    "gemini": "google/gemini-2.5-pro",
    "gpt": "gpt-4o",
    "sonnet": "claude-sonnet-4-6",
}

def load_rubric():
    return json.load(open(RUBRIC_FILE))

def build_prompt(problem_text, response, rubric):
    measures = "\n".join(
        f"M{i+1} ({v['name']}): 0={v['anchors']['0'][:60]} | 10={v['anchors']['10'][:60]}"
        for i, (k, v) in enumerate(rubric["measures"].items())
    )
    return f"""Evaluate this AI response objectively. Score 0-10 per measure.

PROBLEM: {problem_text[:800]}

RESPONSE: {response[:3000]}{"...[truncated]" if len(response) > 3000 else ""}

MEASURES:
{measures}

Return ONLY JSON (no markdown):
{{"M1":<int>,"M2":<int>,"M3":<int>,"M4":<int>,"M5":<int>,"M6":<int>,"M7":<int>,"justification":"<30 words>"}}"""

def parse_scores(text):
    text = re.sub(r'```(?:json)?', '', text).strip()
    m = re.search(r'\{[^{}]+\}', text, re.DOTALL)
    if m:
        try:
            d = json.loads(m.group())
            if all(f"M{i}" in d for i in range(1, 8)):
                return d
        except:
            pass
    return None

def evaluate_single(task):
    problem, condition, rep, rev_name, model, problem_text, response_text, rubric = task
    trial_id = f"{problem}_{condition}_rep{rep}_{rev_name}"
    out_file = CACHE_DIR / f"{trial_id}.json"

    # Use cache if valid
    if out_file.exists():
        try:
            ex = json.load(open(out_file))
            if ex.get("scores") and all(f"M{i}" in ex["scores"] for i in range(1, 8)):
                return trial_id, ex["scores"], "cached"
        except:
            pass

    prompt = build_prompt(problem_text, response_text, rubric)
    for attempt in range(3):
        try:
            resp = requests.post(
                f"{PROXY_URL}/v1/chat/completions",
                headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": 4000, "temperature": 0.0},
                timeout=120,
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"].strip()
            scores = parse_scores(raw)
            record = {"trial": trial_id, "problem": problem, "rep": rep,
                      "condition": condition, "reviewer": rev_name, "model": model,
                      "raw": raw, "scores": scores, "timestamp": datetime.now().isoformat()}
            out_file.write_text(json.dumps(record, ensure_ascii=False, indent=2))
            return trial_id, scores, "new"
        except Exception as e:
            if attempt < 2:
                time.sleep(2 ** attempt)
    return trial_id, None, "failed"

def run():
    rubric = load_rubric()
    problems_map = {p["id"]: p["text"] for p in json.load(open(STIMULUS_FILE))["problems"]}

    # Build all tasks
    tasks = []
    for problem in ["P1","P2","P3","P4","P5"]:
        for rep in [1,2,3]:
            for condition in ["A","B"]:
                rf = RUNS_DIR / f"{problem}_{condition}_rep{rep}.txt"
                if not rf.exists():
                    continue
                response = rf.read_text(encoding="utf-8").strip()
                for rev_name, model in REVIEWERS.items():
                    tasks.append((problem, condition, rep, rev_name, model,
                                  problems_map[problem], response, rubric))

    print(f"=== Parallel Reviewer Pipeline ({len(tasks)} tasks, {len(REVIEWERS)} reviewers) ===")
    all_scores = []
    done, cached_count, failed = 0, 0, 0

    with ThreadPoolExecutor(max_workers=20) as executor:
        futures = {executor.submit(evaluate_single, t): t for t in tasks}
        for future in as_completed(futures):
            trial_id, scores, status = future.result()
            done += 1
            if scores:
                t = futures[future]
                all_scores.append({"problem": t[0], "rep": t[2], "condition": t[1],
                                    "reviewer": t[3], **scores})
                if status == "cached":
                    cached_count += 1
                print(f"[{done}/{len(tasks)}] {trial_id} {status} M1={scores.get('M1')} M3={scores.get('M3')} M5={scores.get('M5')}")
            else:
                failed += 1
                print(f"[{done}/{len(tasks)}] {trial_id} FAILED")

    out = REVIEWS_DIR / "reviewer_scores_v2.json"
    out.write_text(json.dumps(all_scores, ensure_ascii=False, indent=2))
    print(f"\n✅ {len(all_scores)} rows saved ({cached_count} cached, {failed} failed) → {out}")

if __name__ == "__main__":
    run()
