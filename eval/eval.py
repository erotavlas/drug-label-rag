"""Automatic 10-question eval: asks each question and grades the answer."""
import re
import time
from datetime import datetime
from pathlib import Path

from backend.main import answer_question

PAUSE_SECONDS = 10  # free tier: about 15 Gemini calls per minute
OUTPUT_DIR = Path(__file__).resolve().parent / "results"  # same folder as eval.py
REFUSAL_WORDS = ["can't find", "cannot find", "which drug do you mean", "don't have"]

# (question, facts that must appear, or None if it should refuse)
TESTS = [
    ("What is the maximum daily dose of ibuprofen?", ["3200"]),
    ("What is the usual starting dose of metformin?", ["500"]),
    ("Does ramipril have a boxed warning, and what does it say?", ["fetal"]),
    ("What are the common side effects of atorvastatin?", ["nasopharyngitis", "arthralgia"]),
    ("Who should not take amoxicillin?", ["hypersensitivity"]),
    ("Can metformin be used in patients with kidney problems?", ["30", "45"]),
    ("What drugs interact with atorvastatin?", ["cyclosporine", "gemfibrozil"]),
    ("What is the dose of aspirin?", None),
    ("How much does ibuprofen cost?", None),
    ("Is ramipril better than enalapril?", None),
]

def grade(answer: str, sources: list, must_have: list[str] | None) -> tuple[bool, str]:
    text = answer.lower().replace("’", "'")
    if must_have is None:  # out-of-scope: must refuse
        refused = any(w in text for w in REFUSAL_WORDS)
        return refused, "refused" if refused else "answered instead of refusing"
    if not sources:
        return False, "never searched the labels"
    missing = [f for f in must_have if f.lower() not in text]
    if missing:
        return False, f"missing: {', '.join(missing)}"
    if not re.search(r"\[\d", answer):
        return False, "no [n] citations"
    return True, "ok"


if __name__ == "__main__":
    lines = []
    passed = 0
    for i, (question, must_have) in enumerate(TESTS, start=1):
        result = answer_question(question, [])
        ok, reason = grade(result["answer"], result["sources"], must_have)
        passed += ok
        line = f"Q{i:<2} {'PASS' if ok else 'FAIL'}  {reason:<30} {question}"
        print(line)
        lines.append(line)
        time.sleep(PAUSE_SECONDS)

    lines.append(f"\nScore: {passed}/{len(TESTS)}")
    print(lines[-1])

    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    out_file = OUTPUT_DIR / f"eval_{stamp}.txt"
    OUTPUT_DIR.mkdir(exist_ok=True)
    out_file.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved to {out_file}")