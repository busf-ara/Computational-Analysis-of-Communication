# Prompt disagreements

`compare_prompts.py` compares two prompt versions (explicit vs implicit) on the same 5k paragraphs,
for warm and cold, and builds one coding file for the team.

    python compare_prompts.py --warm W_expl.xlsx W_impl.xlsx --cold C_expl.xlsx C_impl.xlsx
    python compare_prompts.py --warm W_expl.xlsx W_impl.xlsx --coders Hamid Omar

Inputs need `row_id`, `label` and `explanation` columns (the format of the annotation notebooks).
Output `prompt_disagreements.xlsx`:

- **Summary**: counts and agreement per dimension
- **Warm/Cold disagreements**: one prompt TRUE, the other FALSE
- **Warm/Cold agreements**: both prompts TRUE
- **All labels**: every paragraph, every label

Coding sheets show both labels, both explanations, the paragraph and the group, then
`Coder`, `Coder label`, `Validator`, `Validator agrees? (Y/N)`, `Note (if they disagree)` and `Final label`.
Rows are split evenly: each of the two people codes half and validates the other half.
Every other input column is kept but hidden. Data files stay out of Git.

Run of 21 Nov (new prompts):

| | warm | cold |
|---|---|---|
| TRUE explicit / implicit | 183 / 305 | 348 / 530 |
| both TRUE | 174 | 329 |
| disagreements | 140 (9 only explicit, 131 only implicit) | 220 (19 only explicit, 201 only implicit) |
| agreement | 97.1% | 95.4% |
