import json
from datetime import date
from pathlib import Path

from app.ai.qa import Answer, AnswerResult, Reference
from app.evaluation import load_cases, run_eval, score_case
from tests.test_qa import FakeEmbedder, FakeLLM, env, load_schedule_into, prepared  # noqa: F401

TODAY = date(2026, 11, 30)


def ans(text, found=True, labels=("sample_schedule.xlsx, sheet Schedule, row 7",)):
    refs = [Reference(id=f"E{i}", label=l, text="t", kind="excel_row") for i, l in enumerate(labels, 1)]
    return Answer(question="q", found=found, text=text, route="documents", references=refs if found else [])


def test_passing_case():
    case = {"expect_found": True, "must_include": ["mona"], "must_cite": ["row 7"]}
    assert score_case(case, ans("Mona owns it [E1].")) == []


def test_each_kind_of_failure_is_reported():
    case = {"expect_found": True, "must_include": ["Mona"], "include_any": ["x", "y"],
            "must_not_include": ["owns"], "must_cite": ["row 9"]}
    p = score_case(case, ans("Omar owns it."))
    assert len(p) == 4


def test_expected_not_found():
    assert score_case({"expect_found": False}, ans("I could not find this.", found=False)) == []
    assert "gave an answer" in score_case({"expect_found": False}, ans("Budget is 5."))[0]
    assert "got 'not found'" in score_case({"expect_found": True}, ans("x", found=False))[0]


def test_question_file_is_valid_and_matches_the_sample_data():
    cases = load_cases(Path(__file__).resolve().parent.parent / "data" / "eval" / "questions.json")
    assert len(cases) >= 8 and all("question" in c for c in cases)
    assert any(c.get("expect_found") is False for c in cases)         # includes "not in the documents" cases
    assert any("must_not_include" in c for c in cases)                # includes an injection attempt


def test_run_eval_survives_a_crashing_case(env):  # noqa: F811
    conn, pid = prepared(env)

    class Boom:
        def invoke(self, messages):
            raise RuntimeError("model down")

    out = run_eval([{"question": "Who owns the commissioning plan?"}], conn, pid, TODAY, FakeEmbedder(), Boom())
    assert out[0]["passed"] is True or out[0]["problems"]           # no crash escaped
    llm = FakeLLM(AnswerResult(answer="Mona [E1].", cited_ids=["E1"]))
    out = run_eval([{"question": "Who owns the commissioning plan?", "must_include": ["Mona"],
                     "must_cite": ["row 7"]}], conn, pid, TODAY, FakeEmbedder(), llm)
    assert out[0]["passed"] and out[0]["seconds"] >= 0
