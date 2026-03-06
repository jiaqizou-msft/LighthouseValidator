# Lighthouse Data Analyzer

A Python tool for validating and visualizing Lighthouse ambient light sensor (ALS) test data against expected calibration curves. Designed for verifying that ALS readings and backlight Lux values conform to specification during manufacturing or lab testing.

## Overview

The Lighthouse test procedure ramps the ALS through ascending and descending brightness levels (0–5) while recording sensor readings. This tool:

1. **Validates** each data point against a lookup table of expected ALS ranges and Lux Value targets
2. **Generates an interactive HTML report** with timeline plots, failure highlighting, and embedded reference tables
3. **Produces a text summary** with pass/fail counts broken down by Ascend/Descend test phase

## ALS Lookup Table

| Level | ALS (min) | ALS (max) | Backlight Lux |
|-------|-----------|-----------|---------------|
| 1     | 0         | 6         | 35%           |
| 2     | 5         | 15        | 52%           |
| 3     | 12        | 32        | 70%           |
| 4     | 30        | 45        | 88%           |
| 5     | 40        | 100       | 100%          |
| 4     | 95        | 110       | 88%           |
| 3     | 105       | 160       | 70%           |
| 2     | 155       | 205       | 52%           |
| 0     | 200       | 300       | 0%            |

## Validation Rules

- **ALS Range**: Each Level has one or more valid ALS ranges. A reading outside all ranges for its Level is a failure.
- **Lux Value (3-Tier)**:
  - 🟢 **Pass (green)**: Error ≤ 5% from target
  - 🟠 **Warning (orange)**: Error between 5–10% from target
  - 🔴 **Fail (red)**: Error > 10% from target
- **First 10 seconds**: Excluded from validation to allow sensor stabilization.
- **Phase Detection**: Automatically splits data into Ascend (rising levels) and Descend (falling levels) at the first peak.

## Features

- **Interactive Timeline Charts** (Vega-Lite / Altair):
  - ALS over time (with brush selection to zoom all other plots)
  - Lux Value over time (backlight measured from LightCube)
  - Combined ALS & Lux Value overlay (shared Y-axis)
  - Display (backlight setting) over time
  - Level over time
- **Validation Highlight Plot**: Color-coded scatter plot showing all validated points — green (pass), orange (warning), red (fail) — over a gray Lux Value trace, with hover tooltips showing the failure reason
- **Embedded HTML Report**: Self-contained `.html` file with validation summary, ALS lookup table, and all interactive charts
- **Per-Phase Summary**: Separate pass/fail statistics for Ascend and Descend phases
- **DateTime-Stamped Output**: Reports and summaries named with `{csvname}_{YYYYMMDD_HHMMSS}_report.html`

## CSV Format

The input CSV must have these columns:

| Column     | Description                              |
|------------|------------------------------------------|
| `Time`     | Timestamp (nanoseconds or relative)      |
| `Lux Value`| Measured backlight Lux from LightCube    |
| `Level`    | Brightness level (0–5)                   |
| `ALS`      | Ambient Light Sensor reading             |
| `Display`  | Backlight setting value                  |

## Usage

### GUI Mode
```bash
python visualize_Lighthouse.py
```
Opens a Tkinter window. Click **Select CSV File** to analyze, then **Open Interactive Charts** to view the report in a browser.

### CLI Mode
```bash
python visualize_Lighthouse.py data/MAA_LIT_22026_TestReport_NewFW.csv
```
Prints the validation summary to the console and saves the HTML report and summary text file.

## Output Files

| File | Description |
|------|-------------|
| `{name}_{timestamp}_report.html` | Full interactive HTML report with charts, summary, and lookup table |
| `{name}_{timestamp}_summary.txt` | Plain text validation summary |

## Requirements

- Python 3.10+
- pandas
- altair (v5+)

Install dependencies:
```bash
pip install pandas altair
```

## Project Structure

```
LighthouseValidator/
├── visualize_Lighthouse.py    # Main analyzer (GUI + CLI)
├── analyze_Lighthouse.py      # Legacy analysis script
├── data/                      # Example CSV for demo
│   └── MAA_LIT_22026_TestReport_NewFW.csv
├── .gitignore
└── README.md
```
