# HRI Investment Survey Analysis

Python tools for scoring Qualtrics exports from the HRI investment experiment and reviewing the resulting participant/phase data. The pipeline scores weighted NASA-TLX, trust, investment, and the direct 0–100 Respect, Self-confidence, and Perception measures.

## Requirements

Python 3 with Tkinter. The application otherwise uses only the Python standard library.

## Folder structure

```text
inputs/                 Place Qualtrics CSV exports here (not tracked by Git)
outputs/                Generated score exports (not tracked by Git)
src/
  pipeline.py           CSV loading, row filtering, mapping, and combined export
  gui.py                Score-review GUI
  run_pipeline.py       Command-line scorer
  reliability_gui.py    Survey reliability GUI
  scoring/              NASA-TLX, trust, investment, and direct-score functions
run_gui.py              Launch the score-review GUI
run_reliability_gui.py  Launch the reliability GUI
COLUMN_MAPPING.md       Mapping for the survey version used to build this project
```

## Use

Put your Qualtrics CSV export(s) in `inputs/`, then either launch the GUI:

```powershell
python run_gui.py
```

Load the Break CSV, optionally load the Baseline CSV, and select **Compute Scores**. The combined data are written to `outputs/scores_combined.csv`.

Or run the scorer directly:

```powershell
python src/run_pipeline.py --break-csv inputs/Break.csv --baseline-csv inputs/Baseline.csv --out outputs/scores_combined.csv
```

The loader skips Qualtrics’ first three metadata rows and retains only responses with `Finished=True`/`1` or `Progress >= 100`. Baseline rows receive the phase `Baseline`; they do not contain TLX or investment scores.

## Column mapping: adapt it for your survey export

The included mapping matches one specific Qualtrics survey export, documented in [COLUMN_MAPPING.md](COLUMN_MAPPING.md). It will not automatically fit another experiment, even when the questions are similar: Qualtrics column order and question IDs can change.

Update the `BreakMapping` and `BaselineMapping` defaults in `src/pipeline.py` to match your export. These fields identify the participant ID, phase, completion filters, TLX pairwise choices and ratings, investment items, direct measures, trust items, and (for Break rows) qualitative responses.

The Python mapping uses **zero-based** column indexes: the first CSV column is `0`. `COLUMN_MAPPING.md` uses **one-based** positions for easier spreadsheet inspection, so subtract one when copying a position into `pipeline.py`. For example, a documented Participant ID in column 18 is `participant_id = 17` in the code. Verify the first header row in your exported CSV before scoring, and preserve the required contiguous ranges: 15 TLX pairwise columns, 6 TLX rating columns, 6 investment columns, and 10 trust columns.

## Scoring

- **NASA-TLX:** 15 pairwise choices weight the six ratings; the weighted score is `sum(weight × rating) / 15`.
- **Trust:** A–J Likert items are scored 1–5; A, C, and G are reverse-coded. The output includes components, total (10–50), mean, and normalized 0–100 score.
- **Investment:** mean of six 0–100 items.
- **Respect, Self-confidence, Perception:** exported directly as 0–100 values.

## Survey reliability GUI

Launch the separate reliability tool with:

```powershell
python run_reliability_gui.py
```

1. Load a Qualtrics or ordinary CSV, select the survey-item columns, then set response bounds, optional reverse scoring, weights, and split-half assignments.
2. Choose a score method, missing-data handling, response filters, and—when items have text responses—a JSON label-to-number mapping.
3. Select **Calculate** to view Cronbach's alpha, inter-item and item-total correlations, split-half statistics, and alpha if an item is deleted. Export the completed calculation as JSON, CSV diagnostics, or a text report.

The **Investment preset** is only for the HRI Investment Scale and its six known investment question IDs. It sets 0–100 bounds and a mean score; use manual selection and configuration for any other questionnaire. **Save configuration** and **Load configuration** store or restore your selected items and settings; a configuration can be loaded only with a CSV that has the same columns in the same order. Use the in-app **?** button for a guide to every control.

### Repeated-response Monte Carlo alpha

If participants have repeated survey responses, open the **Monte Carlo alpha** tab, choose the participant-ID column, and run 100, 1,000, or 10,000 repetitions. Each repetition randomly selects one complete response per participant and calculates Cronbach's alpha on that participant-level sample. The tab shows a histogram with the mean-alpha reference line and reports the empirical alpha distribution, including its mean, standard deviation, percentiles, and binned counts. It does not assume that the distribution is normal. The current item configuration and response filters apply; rows without a participant ID or a complete selected-item response are excluded.

## Note

Review the mappings and scoring assumptions against your study instrument before using results for analysis or reporting.
