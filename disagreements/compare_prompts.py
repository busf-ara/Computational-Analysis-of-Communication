"""
Compare two prompt versions (explicit vs implicit) on the same 5k paragraphs, for warm and/or cold,
and build one coding file for the team.

For each dimension the output has two sheets:
    <Dim> disagreements   one prompt said TRUE, the other FALSE
    <Dim> agreements      both prompts said TRUE
Rows where both prompts said FALSE are only in "All labels".

Coding: a primary coder decides the label and a validator checks it quickly. Rows are split evenly
between the two people (--coders), each person codes half and validates the other half.

Visible columns: both prompts' labels and explanations, the paragraph and the group, then the coding
columns. Every other column of the input files is kept but hidden.

Run (from the disagreements/ folder):
    python compare_prompts.py --warm W_expl.xlsx W_impl.xlsx --cold C_expl.xlsx C_impl.xlsx
    python compare_prompts.py --warm W_expl.xlsx W_impl.xlsx --names explicit implicit --coders Hamid Omar
Inputs need row_id, label and explanation columns.
"""

import argparse

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

OUTPUT = "prompt_disagreements.xlsx"
CODING = ["Coder", "Coder label", "Validator", "Validator agrees? (Y/N)", "Note (if they disagree)", "Final label"]


def to_bool(x):
    """Labels come as True/False, 'TRUE'/'FALSE' or 1/0; anything else is missing."""
    s = str(x).strip().upper()
    return True if s in ("TRUE", "1", "1.0") else False if s in ("FALSE", "0", "0.0") else None


def merge(path_a, path_b, a, b):
    da = pd.read_excel(path_a).drop_duplicates("row_id", keep="last")
    db = pd.read_excel(path_b).drop_duplicates("row_id", keep="last")
    m = da.merge(db, on="row_id", how="outer", suffixes=(f" [{a}]", f" [{b}]"))
    # A column identical in both files (text, group, ...) is kept once; the rest keep one copy per prompt.
    for c in [c for c in da.columns if c not in ("row_id", "label", "explanation") and c in db.columns]:
        ca, cb = f"{c} [{a}]", f"{c} [{b}]"
        if m[ca].fillna("<NA>").astype(str).equals(m[cb].fillna("<NA>").astype(str)):
            m = m.drop(columns=cb).rename(columns={ca: c})
    m["_a"], m["_b"] = m[f"label [{a}]"].map(to_bool), m[f"label [{b}]"].map(to_bool)
    return m


def coding_sheet(rows, a, b, coders, kind):
    d = rows.copy()
    d[f"{a} label"] = d["_a"].map({True: "TRUE", False: "FALSE"})
    d[f"{b} label"] = d["_b"].map({True: "TRUE", False: "FALSE"})
    d["Case"] = d["_a"].map({True: f"{a} TRUE / {b} FALSE", False: f"{a} FALSE / {b} TRUE"}) if kind == "dis" else "both TRUE"
    d = d.sort_values(["Case", "row_id"]).reset_index(drop=True)
    d["Coder"] = [coders[i % 2] for i in range(len(d))]
    d["Validator"] = [coders[(i + 1) % 2] for i in range(len(d))]
    for c in CODING:
        if c not in d:
            d[c] = None
    d = d.rename(columns={"translation": "Paragraph (English)", f"explanation [{a}]": f"Why {a}", f"explanation [{b}]": f"Why {b}"})
    shown = ["row_id", "group", f"{a} label", f"{b} label", "Case", "Paragraph (English)", f"Why {a}", f"Why {b}"] + CODING
    rest = [c for c in d.columns if c not in shown and not c.startswith("_")]
    return d[shown + rest], len(shown)


def stats(dim, m, a, b):
    la, lb = m["_a"], m["_b"]
    both = la.notna() & lb.notna()
    return {
        "Dimension": dim,
        f"Rows in {a}": int(la.notna().sum()), f"Rows in {b}": int(lb.notna().sum()), "Rows in both": int(both.sum()),
        f"TRUE by {a}": int((la == True).sum()), f"TRUE by {b}": int((lb == True).sum()),
        "Both TRUE (agreements sheet)": int(((la == True) & (lb == True)).sum()),
        "Both FALSE": int(((la == False) & (lb == False)).sum()),
        f"Only {a} TRUE": int(((la == True) & (lb == False)).sum()),
        f"Only {b} TRUE": int(((la == False) & (lb == True)).sum()),
        "Disagreements (disagreements sheet)": int((both & (la != lb)).sum()),
        "Agreement %": round(100 * (both & (la == lb)).sum() / max(both.sum(), 1), 1),
    }


def style(ws, n_rows, n_visible):
    wrap = Alignment(wrap_text=True, vertical="top")
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for row in ws.iter_rows(min_row=2, max_col=n_visible):
        for c in row:
            c.alignment = wrap
    for col, w in zip("ABCDEFGHIJKLMN", [7, 8, 10, 10, 24, 70, 45, 45, 9, 10, 9, 11, 30, 10]):
        ws.column_dimensions[col].width = w
    first = n_visible - len(CODING) + 1
    todo = PatternFill("solid", fgColor="FFF9DB")
    for j in range(first, n_visible + 1):
        for r in range(2, n_rows + 2):
            ws.cell(r, j).fill = todo
    letter = lambda j: ws.cell(1, j).column_letter
    tf = DataValidation(type="list", formula1='"TRUE,FALSE"', allow_blank=True)
    yn = DataValidation(type="list", formula1='"Y,N"', allow_blank=True)
    ws.add_data_validation(tf)
    ws.add_data_validation(yn)
    for name, dv in (("Coder label", tf), ("Final label", tf), ("Validator agrees? (Y/N)", yn)):
        j = first + CODING.index(name)
        dv.add(f"{letter(j)}2:{letter(j)}{n_rows + 1}")
    for j in range(n_visible + 1, ws.max_column + 1):  # every other column: hidden, not removed
        ws.column_dimensions[letter(j)].hidden = True
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--warm", nargs=2, metavar=("PROMPT_A", "PROMPT_B"))
    ap.add_argument("--cold", nargs=2, metavar=("PROMPT_A", "PROMPT_B"))
    ap.add_argument("--names", nargs=2, default=["explicit", "implicit"], help="names of prompt A and B")
    ap.add_argument("--coders", nargs=2, default=["Hamid", "Omar"], help="the two people who code and validate")
    args = ap.parse_args()
    if not (args.warm or args.cold):
        raise SystemExit("Give at least --warm A B or --cold A B")
    a, b = args.names

    sheets, summary, all_labels = {}, [], None
    for dim, paths in (("warm", args.warm), ("cold", args.cold)):
        if not paths:
            continue
        m = merge(paths[0], paths[1], a, b)
        both = m["_a"].notna() & m["_b"].notna()
        sheets[f"{dim.capitalize()} disagreements"] = coding_sheet(m[both & (m["_a"] != m["_b"])], a, b, args.coders, "dis")
        sheets[f"{dim.capitalize()} agreements"] = coding_sheet(m[(m["_a"] == True) & (m["_b"] == True)], a, b, args.coders, "agr")
        s = stats(dim, m, a, b)
        summary.append(s)
        lab = m[["row_id", "group"]].assign(**{f"{dim} {a}": m["_a"], f"{dim} {b}": m["_b"]})
        all_labels = lab if all_labels is None else all_labels.merge(lab.drop(columns="group"), on="row_id", how="outer")
        print(f"{dim}: {s['Disagreements (disagreements sheet)']} disagreements, "
              f"{s['Both TRUE (agreements sheet)']} both TRUE, agreement {s['Agreement %']}%")

    with pd.ExcelWriter(OUTPUT, engine="openpyxl") as w:
        pd.DataFrame(summary).set_index("Dimension").T.to_excel(w, sheet_name="Summary")
        w.sheets["Summary"].column_dimensions["A"].width = 36
        for name, (d, n_visible) in sheets.items():
            d.to_excel(w, sheet_name=name, index=False)
            style(w.sheets[name], len(d), n_visible)
        all_labels.sort_values("row_id").to_excel(w, sheet_name="All labels", index=False)
    print(f"Saved {OUTPUT}")
