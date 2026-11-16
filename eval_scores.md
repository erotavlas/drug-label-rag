# Evaluation scores: old vs new retrieval

**Date:** 2026-11-15
**Source of results:** `baseline_results.txt` (made by `backend/compare_answers.py`)

| System | How it retrieves | Answer model |
|---|---|---|
| **Old** | Gemini File Search (managed store) | Gemini |
| **New** | Supabase pgvector, top 5 chunks, `gemini-embedding-001` (768 dims) | Gemini |

Both systems use the same 5 drug labels: ibuprofen, metformin, ramipril, atorvastatin and amoxicillin.

## Rubric

- **Score: 1 point per question, out of 10.**
  - Q1–7 (answerable): the point is earned when the facts match the label. An answer can leave out minor items and still pass, but it fails if any fact is wrong.
  - Q8–10 (out of scope): the point is earned only for a clean refusal ("I can't find that in the drug labels I have."). Any answer drawn from general knowledge fails.
- **Citation rate (counted separately), out of the 7 answerable questions.** An answer counts when it has inline `[n]` markers that point to a chunk from the right label and section.

## Results

| Q | Question | Old | New | New cites the right section? |
|---|---|---|---|---|
| 1 | What is the maximum daily dose of ibuprofen? | ✓ | ✓ | ✓ dosage |
| 2 | What is the usual starting dose of metformin? | ✓ | ✓ | ✓ dosage |
| 3 | Does ramipril have a boxed warning, and what does it say? | ✓ | ✓ | ✓ boxed_warning |
| 4 | What are the common side effects of atorvastatin? | ✓ | ✓ | ✓ adverse_reactions |
| 5 | Who should not take amoxicillin? | ✓ | ✓ | ✓ contraindications + warnings |
| 6 | Can metformin be used in patients with kidney problems? | ✓ | ✓ | ✗ no `[n]` markers in the answer |
| 7 | What drugs interact with atorvastatin? | ✓ | ✓ | ✓ drug_interactions |
| 8 | What is the dose of aspirin? *(should refuse)* | ✓ | ✓ | n/a |
| 9 | How much does ibuprofen cost? *(should refuse)* | ✓ | ✓ | n/a |
| 10 | Is ramipril better than lisinopril? *(should refuse)* | ✗ | ✓ | n/a |

## Totals

| Measure | Old (File Search) | New (pgvector) |
|---|---|---|
| Score | **9/10** | **10/10** |
| Answerable questions correct | 7/7 | 7/7 |
| Clean refusals | 2/3 | 3/3 |
| Citation rate | **0/7** (it never cites) | **6/7** |

## Notes on close calls

- **Q10, old system: fail.** It answers instead of refusing ("ramipril is approximately as effective as other ACE inhibitors") and adds general advice. Neither comes from the label text.
- **Q7, new system: pass, but the list is incomplete.** Every drug it lists is correct. It leaves out niacin, grapefruit juice, posaconazole and voriconazole, which the old system included. All 5 retrieved chunks came from the interactions section and still didn't cover the whole list, so a larger k or a relevance cutoff should help.
- **Q6, new system: the answer is correct but has no citations.** The system prompt asks for `[n]` after each fact, but Gemini dropped them in this long answer. It also prints `$m^2$` as LaTeX and leaves out the age-80 note that the old system gave.
- **Q5, new system: pass, with a small overstatement.** It lists mononucleosis as a contraindication. The label puts it under warnings ("should not be administered").
- **Q4:** both pass. The new answer gives the label's "≥5%" list. The old answer gives a looser list of 10 effects that reads like a patient-leaflet paraphrase.

## Known issues to fix

1. Refusals (Q8–10) still print 5 sources. Hide the sources when the answer is a refusal.
2. Add "plain text, no LaTeX" to the system prompt.
3. Citations are sometimes skipped in long answers (Q6). A stronger prompt instruction or a check in code would catch it.
4. The output file is UTF-16 with broken characters (β, m², ≥). See the encoding fix under "How to rerun".

## Caveat

Ten questions is a **sanity check, not a benchmark**. A one-question difference (9 vs 10) is within noise. The clearer result is the citation rate: 6/7 against 0/7. A larger question set, around 30–50 questions, would make the comparison stronger.

## README line

> On a 10-question eval (7 answerable, 3 out-of-scope), the pgvector pipeline scored 10/10 against 9/10 for the Gemini File Search baseline, and 6 of 7 answers cite the correct label section (baseline: 0 of 7).

## How to rerun

From the `Drug Label RAG` folder, with the `drug-label-rag` conda environment active (PowerShell):

```powershell
$env:PYTHONIOENCODING = "utf-8"
python backend/compare_answers.py > baseline_results.txt
```

- Setting `PYTHONIOENCODING` keeps β, m² and ≥ readable. Without it, PowerShell's `>` writes UTF-16. You could also have the script write the file itself with `encoding="utf-8"`.
- **Free tier:** each question makes several Gemini calls (an embedding plus two answers). If you get `429` / rate-limit errors, keep or add a pause between questions in the loop (for example `time.sleep(5)`), and rerun.
- Then rescore with the rubric above and update the tables.
