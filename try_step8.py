import argparse
import time
from pathlib import Path

from app import config
from app.ai.extract import build_llm, check_ollama, extract_document

parser = argparse.ArgumentParser()
parser.add_argument("pdf", nargs="?", default="data/sample/sample_report.pdf")
parser.add_argument("--model", default=config.CHAT_MODEL)
args = parser.parse_args()

problem = check_ollama(args.model)
if problem:
    raise SystemExit(problem)

print(f"Reading {args.pdf} with model {args.model} (this can take a few minutes on a CPU)...")
start = time.time()
report = extract_document(args.pdf, build_llm(args.model))
print(f"Finished in {time.time() - start:.0f} seconds\n")

print(f"ACCEPTED ({len(report.activities)})")
for a in report.activities:
    kind = "milestone" if a.is_milestone else "activity "
    print(f"  p{a.source.page} {kind} {a.name:<24} owner={a.owner}  planned={a.planned_finish}"
          f"  forecast={a.forecast_finish}  progress={a.percent_complete}")
    if a.blocker:
        print(f"       blocker: {a.blocker}")

print(f"\nNEEDS REVIEW ({len(report.needs_review)})")
for item in report.needs_review:
    print(f"  p{item['page']} {item['extracted']['name']}: {'; '.join(item['problems'])}")

print(f"\nERRORS ({len(report.errors)})")
for e in report.errors:
    print(f"  p{e['page']}: {e['problem']}")

out = Path("data/extracted") / (Path(args.pdf).stem + ".json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
print(f"\nSaved {out}")