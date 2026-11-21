"""
generate a test batch of exercises and prepare the rating workbook.

Run from the backend/ folder (with GEMINI_API_KEY set):
    python3 generate_batch.py                 # 4 levels x 4 categories x 2 types = 32 exercises
    python3 generate_batch.py --repeats 2     # 64 exercises
    python3 generate_batch.py --delay 10      # wait longer between calls (free-tier rate limits)

Output (in backend/results/):
    batch_exercises.json         all generated exercises with model, attempts and rejections
    exercise_evaluation.xlsx     the rating workbook:
        Guide        how to rate, the rating criteria, one example
        Exercises    one row per exercise; the yellow columns are filled in by hand
        Summary      results calculated by formulas from your ratings
        Rejections   every AI reply that failed the automatic checks

The exercises are also stored in the SQLite database (mode "batch").
"""

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import db
from generator import GenerationError, describe_mode, fake_mode, generate
from learner_model import CATEGORIES

LEVELS = ["A1", "A2", "B1", "B2"]
TYPES = ["multiple_choice", "gap_fill"]
RESULTS = Path(__file__).resolve().parent / "results"

# Rating criteria. Used for the dropdowns and the Guide sheet.

CRITERIA = [
    # header, allowed values, definition
    ("Grammatically correct", ["Yes", "No"],
     "The sentence, the options and the correct answer are free of grammatical and spelling errors."),
    ("Tests the category", ["Yes", "No"],
     "The gap actually tests the requested category (e.g. a preposition item is not really a vocabulary item)."),
    ("CEFR level", ["Too easy", "Appropriate", "Too hard"],
     "Vocabulary, grammar and sentence length fit the requested CEFR level."),
    ("Exactly one correct answer", ["Yes", "No"],
     "Only the given answer fits; no distractor (or other word for a gap fill) would also be acceptable."),
    ("Explanation quality (1-5)", [1, 2, 3, 4, 5],
     "1 = wrong or misleading, 3 = correct but vague, 5 = correct, clear and helpful for a learner."),
]
ACCEPT_RULE = ("An exercise counts as acceptable when it is grammatically correct, tests the category, "
               "fits the level, has exactly one correct answer and an explanation rated 3 or higher.")

# Styles

FONT = "Arial"
BOLD = Font(name=FONT, bold=True)
NORMAL = Font(name=FONT)
TITLE = Font(name=FONT, bold=True, size=14)
HEADER_FILL = PatternFill("solid", fgColor="DDE3EC")
INPUT_FILL = PatternFill("solid", fgColor="FFF2B3")     # yellow = fill in by hand
WRAP = Alignment(wrap_text=True, vertical="top")
THIN = Side(style="thin", color="B7BEC8")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def style_header(ws, row, ncols):
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = BOLD
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = BOX


# Generation

def run_batch(repeats: int, delay: float):
    jobs = [(lvl, cat, typ) for _ in range(repeats) for lvl in LEVELS for cat in CATEGORIES for typ in TYPES]
    records, failures = [], []
    print(f"Mode: {describe_mode()}  |  {len(jobs)} exercises requested\n")

    for i, (level, category, exercise_type) in enumerate(jobs, 1):
        label = f"[{i}/{len(jobs)}] {level} {category} {exercise_type}"
        try:
            result = generate(level, category, exercise_type)
        except GenerationError as err:
            print(f"{label}: FAILED ({err})")
            failures.append({"level": level, "category": category, "exercise_type": exercise_type,
                             "reason": str(err)})
        else:
            exercise_id = db.save_exercise(result, "batch")
            ex = result.exercise
            records.append({
                "exercise_id": exercise_id, "level": ex.level, "category": ex.category,
                "exercise_type": ex.exercise_type, "question": ex.question, "options": ex.options,
                "correct_answer": ex.correct_answer, "explanation": ex.explanation,
                "source": result.source, "model": result.model, "attempts": result.attempts,
                "rejections": result.rejections, "prompt_version": result.prompt_version,
            })
            note = f" ({result.attempts} attempts)" if result.attempts > 1 else ""
            print(f"{label}: ok{note}")
        if i < len(jobs) and not fake_mode():
            time.sleep(delay)

    return jobs, records, failures


# Workbook

def write_guide(wb, requested, generated):
    ws = wb.active
    ws.title = "Guide"
    ws["A1"] = "Evaluation of AI-generated exercises"
    ws["A1"].font = TITLE
    lines = [
        f"Generated on {datetime.now():%d %B %Y, %H:%M} with: {describe_mode()}.",
        f"Exercises requested: {requested}; generated: {generated} (written by generate_batch.py).",
        "",
        "How to rate: open the sheet 'Exercises' and fill in the YELLOW columns L to Q for every row,",
        "using the dropdowns. Do not change the grey columns. 'Summary' updates automatically.",
        "",
        ACCEPT_RULE,
    ]
    for i, text in enumerate(lines, start=3):
        ws.cell(row=i, column=1, value=text).font = NORMAL

    row = len(lines) + 4
    ws.cell(row=row, column=1, value="Criterion").font = BOLD
    ws.cell(row=row, column=2, value="Values").font = BOLD
    ws.cell(row=row, column=3, value="Definition").font = BOLD
    style_header(ws, row, 3)
    for name, values, definition in CRITERIA:
        row += 1
        ws.cell(row=row, column=1, value=name)
        ws.cell(row=row, column=2, value=" / ".join(str(v) for v in values))
        ws.cell(row=row, column=3, value=definition)
        for col in range(1, 4):
            c = ws.cell(row=row, column=col)
            c.font, c.alignment, c.border = NORMAL, WRAP, BOX

    row += 2
    ws.cell(row=row, column=1, value="Example of a rated row").font = BOLD
    example = [
        ("Question", "She arrived ___ the airport two hours early."),
        ("Options / answer", "at | in | on | to   ->   at"),
        ("Grammatically correct", "Yes"),
        ("Tests the category", "Yes"),
        ("CEFR level", "Appropriate"),
        ("Exactly one correct answer", "Yes"),
        ("Explanation quality (1-5)", "4"),
        ("Comment", "Clear; explanation could name the rule 'at + specific place'."),
        ("Acceptable (calculated)", "Yes"),
    ]
    for label, value in example:
        row += 1
        ws.cell(row=row, column=1, value=label).font = NORMAL
        ws.cell(row=row, column=2, value=value).font = NORMAL

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 80


EX_HEADERS = ["ID", "Level", "Category", "Type", "Question", "Options", "Correct answer",
              "Explanation", "Model", "Attempts", "Rejected attempts"] + \
             [c[0] for c in CRITERIA] + ["Comment", "Acceptable"]
COL = {h: get_column_letter(i + 1) for i, h in enumerate(EX_HEADERS)}


def write_exercises(wb, records):
    ws = wb.create_sheet("Exercises")
    ws.append(EX_HEADERS)
    style_header(ws, 1, len(EX_HEADERS))
    ws.freeze_panes = "F2"

    first_rating = len(EX_HEADERS) - len(CRITERIA) - 1   # 1-based index of the first rating column
    for r, rec in enumerate(records, start=2):
        ws.append([
            rec["exercise_id"], rec["level"], rec["category"], rec["exercise_type"].replace("_", " "),
            rec["question"], " | ".join(rec["options"]) if rec["options"] else "(gap fill)",
            rec["correct_answer"], rec["explanation"], rec["model"] or rec["source"], rec["attempts"],
            "\n".join(rec["rejections"]),
        ] + [None] * (len(CRITERIA) + 1))
        g, m, l, o, e = (COL[CRITERIA[i][0]] for i in range(5))
        ws[f"{COL['Acceptable']}{r}"] = (
            f'=IF(COUNTA({g}{r}:{e}{r})<5,"",IF(AND({g}{r}="Yes",{m}{r}="Yes",{l}{r}="Appropriate",'
            f'{o}{r}="Yes",{e}{r}>=3),"Yes","No"))'
        )
        for col in range(1, len(EX_HEADERS) + 1):
            cell = ws.cell(row=r, column=col)
            cell.font, cell.alignment, cell.border = NORMAL, WRAP, BOX
            if first_rating <= col < len(EX_HEADERS):
                cell.fill = INPUT_FILL

    last = max(len(records) + 1, 2)
    for name, values, definition in CRITERIA:
        letter = COL[name]
        dv = DataValidation(type="list", formula1='"' + ",".join(str(v) for v in values) + '"',
                            allow_blank=True, showErrorMessage=True,
                            errorTitle="Invalid rating", error="Please choose a value from the list.")
        dv.add(f"{letter}2:{letter}{last}")
        ws.add_data_validation(dv)
        ws[f"{letter}1"].comment = Comment(definition, "Rating guide")

    acc = COL["Acceptable"]
    ws.conditional_formatting.add(f"{acc}2:{acc}{last}", FormulaRule(
        formula=[f'{acc}2="Yes"'], fill=PatternFill("solid", fgColor="D3F0D9")))
    ws.conditional_formatting.add(f"{acc}2:{acc}{last}", FormulaRule(
        formula=[f'{acc}2="No"'], fill=PatternFill("solid", fgColor="F7D6D6")))

    widths = {"ID": 6, "Level": 7, "Category": 13, "Type": 13, "Question": 42, "Options": 26,
              "Correct answer": 15, "Explanation": 44, "Model": 18, "Attempts": 9,
              "Rejected attempts": 34, "Comment": 30, "Acceptable": 11}
    for h, letter in COL.items():
        ws.column_dimensions[letter].width = widths.get(h, 14)
    return last


def write_summary(wb, last, requested):
    ws = wb.create_sheet("Summary")
    ex = "Exercises!"

    def rng(header):
        letter = COL[header]
        return f"{ex}${letter}$2:${letter}${last}"

    ws["A1"] = "Summary of the evaluation"
    ws["A1"].font = TITLE
    ws["A2"] = "All values are formulas: they update as you rate the exercises."
    ws["A2"].font = Font(name=FONT, italic=True)

    pct, dec = "0.0%", "0.00"
    rows = [
        ("Generation (automatic checks)", None, None),
        ("Exercises requested", requested, "0"),
        ("Exercises generated", f"=COUNT({rng('ID')})", "0"),
        ("Valid at the first attempt", f'=IFERROR(COUNTIF({rng("Attempts")},1)/COUNT({rng("Attempts")}),"")', pct),
        ("Needed at least one new attempt", f'=COUNTIF({rng("Attempts")},">1")', "0"),
        ("Average attempts per exercise", f'=IFERROR(AVERAGE({rng("Attempts")}),"")', dec),
        ("Rejected AI replies (see Rejections)", "=COUNTA(Rejections!$A$2:$A$1000)", "0"),
        (None, None, None),
        ("Manual rating", None, None),
        ("Exercises rated", f'=COUNTIF({rng("Acceptable")},"Yes")+COUNTIF({rng("Acceptable")},"No")', "0"),
    ]
    for name, values, _ in CRITERIA:
        r = rng(name)
        if values == ["Yes", "No"]:
            rows.append((f"{name}: share Yes",
                         f'=IFERROR(COUNTIF({r},"Yes")/(COUNTIF({r},"Yes")+COUNTIF({r},"No")),"")', pct))
        elif name == "CEFR level":
            for v in values:
                rows.append((f"CEFR level: {v}", f'=IFERROR(COUNTIF({r},"{v}")/COUNTA({r}),"")', pct))
        else:
            rows.append(("Explanation quality: average (1-5)", f'=IFERROR(AVERAGE({r}),"")', dec))
    rows.append(("Acceptable exercises (all criteria met)",
                 f'=IFERROR(COUNTIF({rng("Acceptable")},"Yes")/{{RATED}},"")', pct))

    r = 4
    rated_cell = f"B{4 + [x[0] for x in rows].index('Exercises rated')}"
    for label, value, fmt in rows:
        if isinstance(value, str):
            value = value.replace("{RATED}", rated_cell)
        if label is not None:
            a = ws.cell(row=r, column=1, value=label)
            if value is None:
                a.font = BOLD
                a.fill = HEADER_FILL
                ws.cell(row=r, column=2).fill = HEADER_FILL
            else:
                a.font = NORMAL
                b = ws.cell(row=r, column=2, value=value)
                b.font, b.number_format = NORMAL, fmt
        r += 1
    if requested is not None:
        ws["C5"] = "written by generate_batch.py"
        ws["C5"].font = Font(name=FONT, italic=True, color="7A828E")

    # Breakdown tables
    def breakdown(start_row, title, header, values, display=None):
        ws.cell(row=start_row, column=1, value=title).font = BOLD
        heads = [header, "Exercises", "Valid at first attempt", "Rated", "Acceptable", "Explanation (avg)"]
        for c, h in enumerate(heads, 1):
            ws.cell(row=start_row + 1, column=c, value=h)
        style_header(ws, start_row + 1, len(heads))
        key = rng(header)
        for i, v in enumerate(values):
            row = start_row + 2 + i
            shown = display[i] if display else v
            ws.cell(row=row, column=1, value=shown)
            k = f"$A{row}"
            acc, att, expl = rng("Acceptable"), rng("Attempts"), rng("Explanation quality (1-5)")
            cells = [
                f"=COUNTIF({key},{k})",
                f'=IFERROR(COUNTIFS({key},{k},{att},1)/B{row},"")',
                f'=COUNTIFS({key},{k},{acc},"Yes")+COUNTIFS({key},{k},{acc},"No")',
                f'=IFERROR(COUNTIFS({key},{k},{acc},"Yes")/D{row},"")',
                f'=IFERROR(AVERAGEIFS({expl},{key},{k}),"")',
            ]
            fmts = ["0", pct, "0", pct, dec]
            for c, (f, fm) in enumerate(zip(cells, fmts), 2):
                cell = ws.cell(row=row, column=c, value=f)
                cell.number_format = fm
            for c in range(1, 7):
                ws.cell(row=row, column=c).font = NORMAL
                ws.cell(row=row, column=c).border = BOX
        return start_row + 3 + len(values)

    nxt = breakdown(r + 1, "By CEFR level", "Level", LEVELS)
    nxt = breakdown(nxt, "By category", "Category", CATEGORIES)
    breakdown(nxt, "By exercise type", "Type", ["multiple choice", "gap fill"])

    ws.column_dimensions["A"].width = 42
    for letter in "BCDEF":
        ws.column_dimensions[letter].width = 18


def write_rejections(wb, records, failures):
    ws = wb.create_sheet("Rejections")
    heads = ["Exercise ID", "Level", "Category", "Type", "Rejected reply (model: problems)"]
    ws.append(heads)
    style_header(ws, 1, len(heads))
    for rec in records:
        for reason in rec["rejections"]:
            ws.append([rec["exercise_id"], rec["level"], rec["category"],
                       rec["exercise_type"].replace("_", " "), reason])
    for f in failures:
        ws.append(["none", f["level"], f["category"], f["exercise_type"].replace("_", " "),
                   "NO VALID EXERCISE: " + f["reason"]])
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font, cell.alignment, cell.border = NORMAL, WRAP, BOX
    for letter, w in zip("ABCDE", [12, 8, 14, 15, 90]):
        ws.column_dimensions[letter].width = w


def build_workbook(path, requested, records, failures):
    wb = Workbook()
    write_guide(wb, requested, len(records))
    last = write_exercises(wb, records)
    write_summary(wb, last, requested)
    write_rejections(wb, records, failures)
    wb.save(path)


# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate and prepare the evaluation batch.")
    parser.add_argument("--repeats", type=int, default=1, help="how often each combination is generated")
    parser.add_argument("--delay", type=float, default=6, help="seconds between LLM calls (rate limits)")
    args = parser.parse_args()

    db.init_db()
    RESULTS.mkdir(exist_ok=True)
    if fake_mode():
        print("WARNING: fake mode. Set GEMINI_API_KEY (and unset USE_FAKE) for a real evaluation.\n")

    jobs, records, failures = run_batch(args.repeats, args.delay)

    (RESULTS / "batch_exercises.json").write_text(
        json.dumps({"mode": describe_mode(), "requested": len(jobs), "exercises": records,
                    "failures": failures}, indent=2, ensure_ascii=False))
    xlsx = RESULTS / "exercise_evaluation.xlsx"
    build_workbook(xlsx, len(jobs), records, failures)

    first = sum(1 for r in records if r["attempts"] == 1)
    print(f"\n{len(records)}/{len(jobs)} exercises generated, {first} valid at the first attempt, "
          f"{len(failures)} failed.")
    print(f"Rating workbook: {xlsx}")


if __name__ == "__main__":
    main()
