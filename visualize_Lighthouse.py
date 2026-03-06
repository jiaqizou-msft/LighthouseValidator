import pandas as pd
import altair as alt
import json
import sys
import os
import webbrowser
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox

# --- Configuration ---

# Disable Altair's 5000 row limit
alt.data_transformers.disable_max_rows()

# 1. Validation Rules for ALS and Backlight Setting (Display)
LEVEL_RULES = {
    0: {'als_ranges': [(200, float('inf'))], 'backlight_target': 0},
    1: {'als_ranges': [(0, 6)],     'backlight_target': 35},
    2: {'als_ranges': [(5, 15), (155, 205)], 'backlight_target': 52},
    3: {'als_ranges': [(12, 32), (105, 160)], 'backlight_target': 70},
    4: {'als_ranges': [(30, 45), (95, 110)],  'backlight_target': 88},
    5: {'als_ranges': [(40, 100)],  'backlight_target': 100}
}

# 2. Validation Rules for Lux Value
# Tolerance: +/- 5% (Absolute percentage points)
LUX_TARGETS = {
    0: 0,
    1: 35,
    2: 52,
    3: 70,
    4: 88,
    5: 100
}
LUX_TOLERANCE_WARN = 5    # Orange threshold (5-10%)
LUX_TOLERANCE_FAIL = 10   # Red threshold (>10%)

# --- Analysis Logic ---

def perform_analysis(file_path):
    """
    Reads the CSV, validates data, and generates summary text & chart object.
    Returns: (summary_text, chart_object)
    """
    try:
        df = pd.read_csv(file_path)
        df.columns = [c.strip() for c in df.columns] # Clean headers
    except Exception as e:
        return f"Error reading file:\n{e}", None

    required = ['Time', 'Lux Value', 'Level', 'ALS', 'Display']
    if not all(c in df.columns for c in required):
        return f"Error: CSV missing columns.\nExpected: {required}", None

    # Normalize Time (x100 to convert to seconds)
    t0 = df['Time'].iloc[0]
    if (df['Time'].iloc[-1] - t0) > 1e9: # Handle nanoseconds
        df['Time_Rel'] = (df['Time'] - t0) / 1e9 * 100
    else:
        df['Time_Rel'] = (df['Time'] - t0) * 100

    # Detect Ascend/Descend phases
    max_level = df['Level'].max()
    first_max_idx = (df['Level'] == max_level).idxmax()
    after_peak = df.loc[first_max_idx:]
    drop_mask = after_peak['Level'] < max_level
    if drop_mask.any():
        split_idx = drop_mask.idxmax()
        df['Phase'] = 'Ascend'
        df.loc[split_idx:, 'Phase'] = 'Descend'
    else:
        df['Phase'] = 'Ascend'

    # Validation (ignore first 10 seconds)
    df_valid = df[df['Time_Rel'] >= 10].copy()
    results = []
    for idx, row in df_valid.iterrows():
        lvl = row['Level']
        als = row['ALS']
        lux = row['Lux Value']
        
        reasons = []
        status = 'Pass'

        # Check Level
        if lvl not in LEVEL_RULES:
            reasons.append(f"Undefined Level {lvl}")
            status = 'Fail'
        else:
            rule = LEVEL_RULES[lvl]
            # Check ALS
            if not any(r[0] <= als <= r[1] for r in rule['als_ranges']):
                ranges = ", ".join([f"[{r[0]}-{'inf' if r[1] == float('inf') else r[1]}]" for r in rule['als_ranges']])
                reasons.append(f"ALS {als} not in {ranges}")
                status = 'Fail'
            # Check Lux Value against target (3-tier)
            tgt = LUX_TARGETS.get(lvl)
            if tgt is not None:
                lux_error = abs(lux - tgt)
                if lux_error > LUX_TOLERANCE_FAIL:
                    reasons.append(f"Lux {lux} error {lux_error:.1f} > {LUX_TOLERANCE_FAIL} (target {tgt})")
                    status = 'Fail'
                elif lux_error > LUX_TOLERANCE_WARN:
                    reasons.append(f"Lux {lux} error {lux_error:.1f} > {LUX_TOLERANCE_WARN} (target {tgt})")
                    if status == 'Pass':
                        status = 'Warning'
        
        results.append({'Status': status, 'Reasons': "; ".join(reasons), 'Phase': row['Phase']})

    results_df = pd.DataFrame(results)

    # Summary Generation
    total = len(results_df)
    passed = len(results_df[results_df['Status'] == 'Pass'])
    warned = len(results_df[results_df['Status'] == 'Warning'])
    failed = len(results_df[results_df['Status'] == 'Fail'])
    
    summary = []
    summary.append(f"FILE: {os.path.basename(file_path)}")
    summary.append(f"(First 10 seconds excluded from validation)")
    summary.append(f"  Green: <={LUX_TOLERANCE_WARN}% error | Orange: {LUX_TOLERANCE_WARN}-{LUX_TOLERANCE_FAIL}% | Red: >{LUX_TOLERANCE_FAIL}%")
    summary.append("-" * 40)
    summary.append(f"Total Rows: {total}")
    summary.append(f"Passed:     {passed} ({passed/total*100:.1f}%)  [green]")
    summary.append(f"Warnings:   {warned} ({warned/total*100:.1f}%)  [orange]")
    summary.append(f"Failed:     {failed} ({failed/total*100:.1f}%)  [red]")
    summary.append("-" * 40)
    
    # Per-phase summary
    for phase in ['Ascend', 'Descend']:
        phase_results = results_df[results_df['Phase'] == phase]
        if len(phase_results) > 0:
            p_total = len(phase_results)
            p_passed = len(phase_results[phase_results['Status'] == 'Pass'])
            p_warned = len(phase_results[phase_results['Status'] == 'Warning'])
            p_failed = len(phase_results[phase_results['Status'] == 'Fail'])
            summary.append(f"\n[{phase}] Rows: {p_total} | Pass: {p_passed} ({p_passed/p_total*100:.1f}%) | Warn: {p_warned} ({p_warned/p_total*100:.1f}%) | Fail: {p_failed} ({p_failed/p_total*100:.1f}%)")
            p_issues = phase_results[phase_results['Status'].isin(['Fail', 'Warning'])]
            if len(p_issues) > 0:
                freq = p_issues['Reasons'].value_counts().head(5)
                for reason, count in freq.items():
                    summary.append(f"  [{count}] {reason}")
    
    if failed > 0 or warned > 0:
        summary.append(f"\n{'='*40}")
        if failed > 0:
            summary.append("TOP FAILURE REASONS (red):")
            freq = results_df[results_df['Status']=='Fail']['Reasons'].value_counts().head(10)
            summary.append(freq.to_string())
        if warned > 0:
            summary.append("\nTOP WARNING REASONS (orange):")
            freq = results_df[results_df['Status']=='Warning']['Reasons'].value_counts().head(10)
            summary.append(freq.to_string())
    else:
        summary.append("\nAll points within 5% tolerance! Validation Successful!")
    
    summary_text = "\n".join(summary)

    # --- Add validation status back to df for failure highlighting ---
    df['Status'] = 'Skipped'
    df['Fail_Reason'] = ''
    df.loc[df_valid.index, 'Status'] = [r['Status'] for r in results]
    df.loc[df_valid.index, 'Fail_Reason'] = [r['Reasons'] for r in results]

    # Keep only columns needed for visualization to reduce HTML size
    df = df[['Time_Rel', 'ALS', 'Lux Value', 'Display', 'Level', 'Phase', 'Status', 'Fail_Reason']].copy()

    # Visualization Generation
    base = alt.Chart(df).encode(x=alt.X('Time_Rel:Q', title='Time (s)'))
    brush = alt.selection_interval(encodings=['x'], name='brush_select')

    # 1. ALS plot (brush selector lives here)
    c_als = base.mark_line(color='#1f77b4').encode(
        y=alt.Y('ALS:Q', title='ALS'),
        tooltip=['Time_Rel', 'ALS', 'Level']
    ).properties(height=150, width=700, title='ALS').add_selection(brush).interactive()

    # 2. Lux Value plot (Backlight measured from LightCube)
    c_lux = base.mark_line(color='#ff7f0e').encode(
        y=alt.Y('Lux Value:Q', title='Lux Value'),
        tooltip=['Time_Rel', 'Lux Value', 'Level']
    ).properties(height=150, width=700, title='Lux Value (Backlight from LightCube)').transform_filter(brush).interactive()

    # 3. Combined ALS + Lux Value (shared Y-axis, zoom together)
    # Use transform_fold to avoid doubling data rows
    c_combined = alt.Chart(df).transform_fold(
        ['ALS', 'Lux Value'],
        as_=['Signal', 'Value']
    ).mark_line().encode(
        x=alt.X('Time_Rel:Q', title='Time (s)'),
        y=alt.Y('Value:Q', title='ALS / Lux Value'),
        color=alt.Color('Signal:N', scale=alt.Scale(
            domain=['ALS', 'Lux Value'],
            range=['#1f77b4', '#ff7f0e']
        )),
        tooltip=['Time_Rel', 'Signal:N', 'Value:Q', 'Level']
    ).properties(height=200, width=700, title='Combined: ALS & Lux Value').transform_filter(brush).interactive()

    # Display timeline
    c_disp = base.mark_line(color='#2ca02c').encode(
        y=alt.Y('Display:Q', title='Display'), tooltip=['Time_Rel', 'Display']
    ).properties(height=100, width=700, title='Display').transform_filter(brush)

    # Level timeline
    c_lvl = base.mark_line(color='#d62728').encode(
        y=alt.Y('Level:Q', title='Level'), tooltip=['Time_Rel', 'Level']
    ).properties(height=100, width=700, title='Level').transform_filter(brush)

    timeline = alt.vconcat(c_als, c_lux, c_combined, c_disp, c_lvl)

    # --- Validation Highlight Plot (3-tier: red / orange / green) ---
    fail_count = (df['Status'] == 'Fail').sum()
    warn_count = (df['Status'] == 'Warning').sum()
    pass_count = (df['Status'] == 'Pass').sum()

    # Gray background line (full Lux trace)
    val_bg = alt.Chart(df).mark_line(color='#cccccc', strokeWidth=1).encode(
        x=alt.X('Time_Rel:Q', title='Time (s)'),
        y=alt.Y('Lux Value:Q', title='Lux Value')
    )

    # Separate layers per status to guarantee correct colors
    def _status_points(status_val, color_hex):
        return alt.Chart(df).transform_filter(
            alt.FieldEqualPredicate(field='Status', equal=status_val)
        ).mark_point(color=color_hex, size=60, filled=True, opacity=0.8).encode(
            x='Time_Rel:Q',
            y='Lux Value:Q',
            tooltip=['Time_Rel', 'ALS', 'Lux Value', 'Level', 'Status', 'Fail_Reason']
        )

    pts_pass = _status_points('Pass', '#2ca02c')     # green
    pts_warn = _status_points('Warning', '#ff8c00')   # orange
    pts_fail = _status_points('Fail', '#d62728')       # red

    fail_chart = alt.layer(val_bg, pts_pass, pts_warn, pts_fail).properties(
        height=200, width=700,
        title=f'Validation Results ({pass_count} pass [green], {warn_count} warn [orange], {fail_count} fail [red])'
    ).interactive()

    chart = (timeline & fail_chart)

    return summary_text, chart


def save_report_html(chart, summary_text, output_path):
    """Save a full HTML report with embedded Vega chart, lookup table, and summary."""
    spec_json = chart.to_json()
    summary_escaped = summary_text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Lighthouse Validation Report</title>
<script src="https://cdn.jsdelivr.net/npm/vega@5"></script>
<script src="https://cdn.jsdelivr.net/npm/vega-lite@5"></script>
<script src="https://cdn.jsdelivr.net/npm/vega-embed@6"></script>
<style>
  body {{ font-family: Arial, sans-serif; margin: 30px; background: #fafafa; }}
  h1 {{ color: #222; border-bottom: 2px solid #333; padding-bottom: 8px; }}
  h2 {{ color: #444; margin-top: 30px; }}
  .summary-box {{ background: #f0f0f0; padding: 18px; border-radius: 6px;
                  white-space: pre-wrap; font-family: 'Consolas', monospace;
                  font-size: 13px; line-height: 1.5; border: 1px solid #ccc; }}
  .lookup-table {{ border-collapse: collapse; margin: 12px 0; }}
  .lookup-table th {{ background: #4a4a2a; color: #fff; padding: 8px 16px; }}
  .lookup-table td {{ border: 1px solid #bbb; padding: 6px 16px; text-align: center; }}
  .lookup-table tr:nth-child(even) {{ background: #f5f5f5; }}
  .lookup-table tr:hover {{ background: #e8e8d8; }}
  .section {{ display: flex; gap: 40px; flex-wrap: wrap; align-items: flex-start; }}
  #vis {{ margin-top: 20px; }}
</style>
</head>
<body>
<h1>Lighthouse Validation Report</h1>
<p>Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>

<div class="section">
<div>
<h2>Validation Summary</h2>
<div class="summary-box">{summary_escaped}</div>
</div>

<div>
<h2>ALS Lookup Table</h2>
<table class="lookup-table">
  <tr><th>Level</th><th>ALS (min)</th><th>ALS (max)</th><th>Backlight Lux</th></tr>
  <tr><td>1</td><td>0</td><td>6</td><td>35%</td></tr>
  <tr><td>2</td><td>5</td><td>15</td><td>52%</td></tr>
  <tr><td>3</td><td>12</td><td>32</td><td>70%</td></tr>
  <tr><td>4</td><td>30</td><td>45</td><td>88%</td></tr>
  <tr><td>5</td><td>40</td><td>100</td><td>100%</td></tr>
  <tr><td>4</td><td>95</td><td>110</td><td>88%</td></tr>
  <tr><td>3</td><td>105</td><td>160</td><td>70%</td></tr>
  <tr><td>2</td><td>155</td><td>205</td><td>52%</td></tr>
  <tr><td>0</td><td>200</td><td>&infin;</td><td>0%</td></tr>
</table>
</div>
</div>

<h2>Interactive Charts</h2>
<div id="vis"></div>
<script>
  var spec = {spec_json};
  vegaEmbed('#vis', spec, {{actions: true}}).catch(console.error);
</script>
</body>
</html>"""
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(html)

# --- GUI Application ---

class LighthouseAnalyzerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Lighthouse Data Analyzer")
        self.root.geometry("700x600")

        # Top Frame: Controls
        frame_top = tk.Frame(root, pady=10)
        frame_top.pack()

        self.btn_load = tk.Button(frame_top, text="Select CSV File", command=self.load_file, width=20, bg="#dddddd")
        self.btn_load.pack(side=tk.LEFT, padx=10)

        self.btn_show_viz = tk.Button(frame_top, text="Open Interactive Charts", command=self.open_viz, width=25, bg="#aaffaa", state=tk.DISABLED)
        self.btn_show_viz.pack(side=tk.LEFT, padx=10)

        self.lbl_file = tk.Label(root, text="No file selected", fg="gray")
        self.lbl_file.pack()

        # Middle: Summary Text
        self.txt_summary = scrolledtext.ScrolledText(root, width=80, height=25)
        self.txt_summary.pack(padx=10, pady=10)
        
        # State
        self.current_chart_file = None

    def load_file(self):
        file_path = filedialog.askopenfilename(filetypes=[("CSV Files", "*.csv"), ("All Files", "*.*")])
        if not file_path:
            return

        self.lbl_file.config(text=f"Analyzing: {os.path.basename(file_path)}", fg="black")
        self.root.update()

        # Run Analysis
        summary, chart = perform_analysis(file_path)
        
        # Update Text
        self.txt_summary.delete(1.0, tk.END)
        self.txt_summary.insert(tk.END, summary)

        # Generate datetime-stamped filenames
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        self.current_chart_file = f"{base_name}_{timestamp}_report.html"
        summary_file = f"{base_name}_{timestamp}_summary.txt"

        if chart:
            # Save Chart + Summary + Lookup Table as full HTML report
            try:
                save_report_html(chart, summary, self.current_chart_file)
                with open(summary_file, 'w', encoding='utf-8') as f:
                    f.write(summary)
                self.btn_show_viz.config(state=tk.NORMAL)
                messagebox.showinfo("Success", f"Analysis complete.\nReport: {self.current_chart_file}\nSummary: {summary_file}\nClick 'Open Interactive Charts' to view graphs.")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to save report: {e}")
        else:
            self.btn_show_viz.config(state=tk.DISABLED)

    def open_viz(self):
        if os.path.exists(self.current_chart_file):
            webbrowser.open('file://' + os.path.realpath(self.current_chart_file))
        else:
            messagebox.showerror("Error", "Chart file not found.")

if __name__ == "__main__":
    # If a file is passed as argument, analyze it immediately (CLI mode), else launch GUI
    if len(sys.argv) > 1 and sys.argv[1].endswith('.csv'):
        print(f"CLI Mode: Analyzing {sys.argv[1]}...")
        s, c = perform_analysis(sys.argv[1])
        print(s)
        if c:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_name = os.path.splitext(os.path.basename(sys.argv[1]))[0]
            chart_file = f"{base_name}_{timestamp}_report.html"
            summary_file = f"{base_name}_{timestamp}_summary.txt"
            save_report_html(c, s, chart_file)
            with open(summary_file, 'w', encoding='utf-8') as f:
                f.write(s)
            print(f"Report saved to {chart_file}")
            print(f"Summary saved to {summary_file}")
    else:
        root = tk.Tk()
        app = LighthouseAnalyzerGUI(root)
        root.mainloop()