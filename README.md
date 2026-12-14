# HRI Investment Experiment Data Analysis Pipeline (NOT VALIDATED)

This repo computes scores from Qualtrics exports and provides a GUI for inspection by participant and phase.

## Implemented Scales
- NASA TLX (weighted TLX from 15 pairwise comparisons + 6 ratings)
- Trust scale (A-J items, reverse coding for A/C/G, component and total scoring)
- Investment scale (6 items, averaged, 0-100)
- Respect / Self-confidence / Perception (already 0-100)

## Files
- `src/scoring/tlx.py`: weighted TLX scoring
- `src/scoring/trust.py`: trust scoring and reverse coding
- `src/scoring/investment.py`: investment averaging
- `src/scoring/psychometrics.py`: direct psychometric exports
- `src/pipeline.py`: CSV loaders, mapping, combined export
- `src/gui.py`: Tkinter GUI to inspect/filter/export scores
- `run_gui.py`: single launcher for GUI use
- `COLUMN_MAPPING.md`: source column mapping (1-based)

## Run GUI
```powershell
python run_gui.py
```

In GUI:
1. Load Break CSV.
2. Optionally load Baseline CSV.
3. Click `Compute Scores` to generate combined results CSV automatically.
4. Filter by participant/phase.
5. Select survey view (`Overview`, `Trust`, `NASA TLX`, `Investment`, `Self/Perception/Respect`) for detailed inspection.
6. Optionally export filtered rows.

## Survey reliability GUI

Launch the separate, general-purpose reliability application:

```powershell
python run_reliability_gui.py
```

Uses Python's standard library (including Tkinter); no NumPy or SciPy installation is required.

1. Choose CSV layout (`auto` detects Qualtrics ImportId metadata), then load a CSV.
2. Select columns in the table (Ctrl/Shift for multiple selection). Enter response bounds,
   reverse-scoring direction, weight, and custom half; click **Include / update**.
   Double-click an included item to load its settings into the editor.
3. Alternatively, use **Investment preset** for the six known Investment question IDs.
   This uses 0–100 bounds and the mean score. Review item directions: the preset marks
   every item positive because the repository does not define negative Investment items.
4. Choose sum, mean, weighted sum, or weighted mean; missing-data handling; and
   odd-even, first-second, or custom split halves. Item order follows CSV column order.
   Negative items are scored as `minimum + maximum - response` before analysis.
5. Set completion and exact-match column filters (for example Phase equals Break 1).
   For text responses, enter a JSON label-to-number mapping. Nonblank invalid values
   and values outside configured bounds produce an error instead of being silently omitted.
6. Calculate, inspect the Results tab, and export. JSON contains all metrics, configuration,
   correlation matrix, scored responses, totals, and retained response numbers (1-based,
   excluding headers/metadata). CSV exports item diagnostics; TXT exports the displayed report.
   Exports reflect the last calculation; recalculate after editing settings.
7. Save/load configurations as JSON. Load the CSV first; configurations require the same
   column names and order to prevent applying settings to the wrong items.

Metrics include raw Cronbach's alpha, average Pearson inter-item correlation,
split-half Pearson correlation and Spearman–Brown correction, item–total correlations,
corrected item–total correlations, their two-sided unadjusted p-values, and alpha if deleted.
Corrected correlations exclude the current item from the configured score.
Alpha and split-half metrics use unweighted reverse-scored items; weights affect totals
and item–total correlations. Constant-item correlations and other undefined metrics are
shown as undefined (null in JSON, blank in CSV). At least three usable responses and two
items are required. No p-values are reported for alpha or the Spearman–Brown coefficient.

Complete-case analysis excludes responses missing any selected item. Optional item-mean
imputation uses the filtered sample; its p-values do not account for imputation uncertainty.
Average inter-item correlation excludes undefined pairs and reports the number used.
The conventional Spearman–Brown correction assumes equal-length halves; unequal splits
are flagged. Pearson p-values assume independent observations: filter repeated participant
submissions to a phase or prepare an appropriate independent sample before interpreting
them. Internal consistency alone does not establish survey validity.

Run calculation checks with `python -m unittest discover -s tests -v`.

## Notes
- The parser skips the first 3 Qualtrics metadata rows.
- Rows are kept when `Finished=True` or `Progress>=100`.
- Baseline rows are assigned phase label `Baseline`.
- Baseline has no TLX or Investment; these remain empty in output.
- Combined results are always written to repo-root `outputs/scores_combined.csv`.
- Trust outputs include:
  - Component X (A+C): perceived motion and pick-up speed, range 2-10
  - Component Y (D+F+H+I): perceived safe co-operation, range 4-20
  - Component Z (B+E+G+J): perceived robot and gripper reliability, range 4-20
  - Total trust score (X+Y+Z), range 10-50
  - Interpretation guidance: low (`<25`), moderate, very high (`>=45`)
