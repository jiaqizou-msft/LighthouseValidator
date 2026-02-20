# Lighthouse Data Analyzer

A Python tool for validating and visualizing Lighthouse sensor test data.

## Features
- **Validation**: Checks ALS ranges and Lux Value against expected targets per Level
- **Phase Detection**: Automatically separates Ascend vs Descend test phases
- **Interactive Charts**: Vega/Altair timeline plots with zoom, scatter plots by phase
- **GUI & CLI**: Launch the GUI or pass a CSV file as argument for CLI mode

## Usage

### GUI Mode
```bash
python visualize_Lighthouse.py
```

### CLI Mode
```bash
python visualize_Lighthouse.py data/MAA_LIT_22026_TestReport_NewFW.csv
```

## Requirements
- Python 3.10+
- pandas
- altair
- tkinter (included with Python)

## Output
- `{name}_{timestamp}_report.html` — Interactive Vega chart
- `{name}_{timestamp}_summary.txt` — Validation summary text
