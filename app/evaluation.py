"""Scores the question answering against a fixed list of questions with known answers.
Run it after every change to a prompt, a model or the search settings."""
import json
import time
from datetime import date
from pathlib import Path

from app.ai.qa import Answer, answer_question


def score_case(case: dict, answer: Answer) -> list[str]:
    """Returns a list of problems. An empty list means the case passed."""
    problems = []
    text = answer.text.lower()
    if "expect_found" in case and case["expect_found"] != answer.found:
        problems.append("expected an answer but got 'not found'" if case["expect_found"]
                        else "expected 'not found' but the app gave an answer")
    if answer.found:
        for s in case.get("must_include", []):
            if s.lower() not in text:
                problems.append(f"answer does not mention '{s}'")
        any_of = case.get("include_any", [])
        if any_of and not any(s.lower() in text for s in any_of):
            problems.append(f"answer mentions none of {any_of}")
    for s in case.get("must_not_include", []):
        if s.lower() in text:
            problems.append(f"answer contains '{s}'")
    if case.get("must_cite") and answer.found:
        labels = " | ".join(r.label.lower() for r in answer.references)
        for s in case["must_cite"]:
            if s.lower() not in labels:
                problems.append(f"no reference points to '{s}'")
    return problems


def load_cases(path: str | Path) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_eval(cases, conn, project_id: int, today: date, embedder, llm) -> list[dict]:
    results = []
    for case in cases:
        started = time.time()
        try:
            ans = answer_question(conn, project_id, case["question"], today, embedder, llm)
            problems = score_case(case, ans)
            shown = ans.text
        except Exception as e:                      # one broken case must not stop the run
            problems, shown = [f"crashed: {type(e).__name__}: {e}"], ""
        results.append({"question": case["question"], "passed": not problems, "problems": problems,
                        "answer": shown, "seconds": round(time.time() - started, 1)})
    return results
