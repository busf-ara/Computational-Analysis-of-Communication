"""
Build the final validation set from the team's coding file (prompt_disagreements with final labels).

Per dimension (warm, cold):
    ~25 edge cases    random rows from the disagreements sheet that have a team "Final label",
                      balanced between TRUE and FALSE
    ~25 clear TRUE    random rows from the agreements sheet (both prompts TRUE), skipping rows
                      someone flagged as a possible false positive in the notes column
    ~50 clear FALSE   random rows where both prompts said FALSE

Run (from the disagreements/ folder):
    python make_validation_set.py CODING_FILE.xlsx --text data/warm_explicit.xlsx
The --text file is any annotated 5k file; it supplies the paragraph for the FALSE rows.
"""

import argparse

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

SEED = 123
N_EDGE, N_TRUE, N_FALSE = 25, 25, 50
OUTPUT = "validation_set_final.xlsx"


def as_bool(x):
    s = str(x).strip().upper()
    return True if s in ("TRUE", "1", "1.0") else False if s in ("FALSE", "0", "0.0") else None


def pick_edges(dis):
    d = dis.assign(gold=dis["Final label"].map(as_bool)).dropna(subset=["gold"])
    t, f = d[d.gold == True], d[d.gold == False]
    n_t = min(len(t), (N_EDGE + 1) // 2)          # as balanced as the coded rows allow
    n_f = min(len(f), N_EDGE - n_t)
    out = pd.concat([t.sample(n_t, random_state=SEED), f.sample(n_f, random_state=SEED)])
    return out.assign(source="edge case (prompts disagree)", gold_from="team final label",
                      team_note=out["Note (if they disagree)"])


def pick_true(agr):
    note = agr["Case"] if "Case" in agr else agr["Notes"]
    clean = agr[note.astype(str).str.strip().str.lower() == "both true"]
    out = clean.sample(min(N_TRUE, len(clean)), random_state=SEED)
    return out.assign(gold=True, source="clear TRUE (both prompts TRUE)", gold_from="prompt agreement", team_note=None)


def pick_false(labels, text, dim, used):
    both_false = labels[(labels[f"{dim} explicit"].map(as_bool) == False) & (labels[f"{dim} implicit"].map(as_bool) == False)]
    both_false = both_false[~both_false.row_id.isin(used)]
    out = both_false.sample(N_FALSE, random_state=SEED)[["row_id"]].merge(text, on="row_id", how="left")
    out["explicit label"], out["implicit label"] = "FALSE", "FALSE"
    return out.assign(gold=False, source="clear FALSE (both prompts FALSE)", gold_from="prompt agreement", team_note=None)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("coding_file")
    ap.add_argument("--text", required=True, help="an annotated 5k file with row_id, group, pub, translation, text_block")
    args = ap.parse_args()

    x = pd.ExcelFile(args.coding_file)
    labels = pd.read_excel(x, "All labels")
    text = pd.read_excel(args.text)[["row_id", "group", "pub", "translation", "text_block"]].rename(
        columns={"translation": "Paragraph (English)"})
    parts = []
    for dim in ("warm", "cold"):
        dis = pd.read_excel(x, f"{dim.capitalize()} disagreements")
        agr = pd.read_excel(x, f"{dim.capitalize()} agreements")
        e, t = pick_edges(dis), pick_true(agr)
        f = pick_false(labels, text, dim, set(dis.row_id) | set(agr.row_id))
        for p in (e, t):
            p.drop(columns=[c for c in ("group", "pub", "text_block") if c in p], inplace=True)
            p[["group", "pub", "text_block"]] = p[["row_id"]].merge(text, on="row_id", how="left")[["group", "pub", "text_block"]].values
        part = pd.concat([e, t, f]).sample(frac=1, random_state=SEED).assign(dimension=dim)
        parts.append(part)
        print(f"{dim}: {len(e)} edge ({(e.gold == True).sum()} TRUE / {(e.gold == False).sum()} FALSE), "
              f"{len(t)} clear TRUE, {len(f)} clear FALSE")

    v = pd.concat(parts, ignore_index=True)
    v.insert(0, "val_id", range(len(v)))
    v["gold label"] = v.gold.map({True: "TRUE", False: "FALSE"})
    v = v.rename(columns={"text_block": "German original"})
    cols = ["val_id", "dimension", "gold label", "source", "gold_from", "row_id", "group", "pub", "Paragraph (English)",
            "explicit label", "implicit label", "Why explicit", "Why implicit", "team_note", "German original"]
    v = v[[c for c in cols if c in v]]
    summary = v.groupby(["dimension", "source", "gold label"]).size().rename("rows").reset_index()

    with pd.ExcelWriter(OUTPUT, engine="openpyxl") as w:
        v.to_excel(w, sheet_name="Validation set", index=False)
        summary.to_excel(w, sheet_name="Summary", index=False)
        ws = w.sheets["Validation set"]
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E78")
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        for col, wd in zip("ABCDEFGHIJKLMNO", [7, 9, 9, 26, 16, 8, 8, 12, 70, 9, 9, 40, 40, 40, 50]):
            ws.column_dimensions[col].width = wd
        ws.freeze_panes = "D2"
        ws.auto_filter.ref = ws.dimensions
        w.sheets["Summary"].column_dimensions["B"].width = 34
    print(f"Saved {OUTPUT}: {len(v)} rows")
