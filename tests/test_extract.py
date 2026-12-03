from datetime import date

import pymupdf
import pytest

from app.ai.extract import (ExtractedActivity, ExtractionResult, date_supported,
                            extract_document, verify)


class FakeLLM:
    """Stands in for the model: returns prepared answers, or raises prepared errors."""
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


PAGE_TEXT = ("Foundation design (owner: Mona) was planned to finish on 20 November 2026. "
             "The team now forecasts completion on 27 November 2026. Progress is 85 percent.")


def make_pdf(tmp_path, *page_texts):
    path = tmp_path / "report.pdf"
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontsize=11, fontname="helv")
    doc.save(path)
    return str(path)


def good(**overrides) -> ExtractedActivity:
    data = dict(name="Foundation design", owner="Mona",
                planned_finish=date(2026, 11, 20), forecast_finish=date(2026, 11, 27),
                percent_complete=85, evidence=PAGE_TEXT)
    data.update(overrides)
    return ExtractedActivity(**data)


def run(tmp_path, llm, text=PAGE_TEXT):
    return extract_document(make_pdf(tmp_path, text), llm)


def test_good_extraction_is_accepted_with_source(tmp_path):
    report = run(tmp_path, FakeLLM(ExtractionResult(activities=[good()])))
    assert len(report.activities) == 1 and not report.needs_review
    a = report.activities[0]
    assert a.source.page == 1 and a.source.file == "report.pdf"
    assert a.source.quote.startswith("Foundation design")


def test_invented_date_goes_to_review(tmp_path):
    wrong = good(forecast_finish=date(2026, 12, 4))
    report = run(tmp_path, FakeLLM(ExtractionResult(activities=[wrong])))
    assert not report.activities
    assert any("forecast_finish" in p for p in report.needs_review[0]["problems"])


def test_quote_not_on_page_goes_to_review(tmp_path):
    made_up = good(evidence="Foundation design finished early and under budget.")
    report = run(tmp_path, FakeLLM(ExtractionResult(activities=[made_up])))
    assert "Evidence quote was not found on the page" in report.needs_review[0]["problems"]


def test_percent_not_in_quote_goes_to_review():
    ex = good(percent_complete=95)
    assert any("percent_complete" in p for p in verify(ex, PAGE_TEXT))


def test_owner_not_on_page_goes_to_review():
    ex = good(owner="Karim")
    assert any("Owner 'Karim'" in p for p in verify(ex, PAGE_TEXT))


def test_quote_survives_line_breaks_in_the_pdf(tmp_path):
    long_text = ("Intro. " * 10) + PAGE_TEXT
    report = run(tmp_path, FakeLLM(ExtractionResult(activities=[good()])), text=long_text)
    assert len(report.activities) == 1


def test_finished_but_not_complete_is_rejected_by_activity_rules(tmp_path):
    ex = good(actual_finish=date(2026, 11, 20), percent_complete=85)
    report = run(tmp_path, FakeLLM(ExtractionResult(activities=[ex])))
    assert not report.activities and report.needs_review


def test_retry_then_success(tmp_path):
    llm = FakeLLM(ValueError("bad json"), ExtractionResult(activities=[good()]))
    report = run(tmp_path, llm)
    assert llm.calls == 2 and len(report.activities) == 1


def test_gives_up_after_retries_and_reports_error(tmp_path):
    llm = FakeLLM(ValueError("bad"), ValueError("bad"), ValueError("bad"))
    report = run(tmp_path, llm)
    assert llm.calls == 3
    assert not report.activities and "could not be used" in report.errors[0]["problem"]


def test_scanned_page_is_flagged_and_model_not_called(tmp_path):
    llm = FakeLLM()
    report = extract_document(make_pdf(tmp_path, ""), llm)
    assert llm.calls == 0
    assert "scanned" in report.errors[0]["problem"]


def test_empty_result_is_fine(tmp_path):
    report = run(tmp_path, FakeLLM(ExtractionResult(activities=[])))
    assert not report.activities and not report.needs_review and not report.errors


@pytest.mark.parametrize("text,expected", [
    ("due 20 November 2026", True),
    ("due 20 Nov 2026", True),
    ("due 20/11/2026", True),
    ("due 2026-11-20", True),
    ("due 21 November 2026", False),
    ("due 20 November 2025", False),
    ("due 20 December 2026", False),
])
def test_date_supported(text, expected):
    assert date_supported(date(2026, 11, 20), text) is expected