import pandas as pd
import altair as alt
import sys
import os
import webbrowser
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, scrolledtext, messagebox

# --- Configuration ---

# 1. Validation Rules for ALS and Backlight Setting (Display)
LEVEL_RULES = {
    0: {'als_ranges': [(200, 300)], 'backlight_target': 0},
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
LUX_TOLERANCE = 5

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

        # Check Level
        if lvl not in LEVEL_RULES:
            reasons.append(f"Undefined Level {lvl}")
        else:
            rule = LEVEL_RULES[lvl]
            # Check ALS
            if not any(r[0] <= als <= r[1] for r in rule['als_ranges']):
                ranges = ", ".join([f"[{r[0]}-{r[1]}]" for r in rule['als_ranges']])
                reasons.append(f"ALS {als} not in {ranges}")
            # Check Lux Value against target
            tgt = LUX_TARGETS.get(lvl)
            if tgt is not None:
                if not (tgt - LUX_TOLERANCE <= lux <= tgt + LUX_TOLERANCE):
                    reasons.append(f"Lux {lux} not in [{tgt-LUX_TOLERANCE}, {tgt+LUX_TOLERANCE}]")
        
        status = "Fail" if reasons else "Pass"
        results.append({'Status': status, 'Reasons': "; ".join(reasons), 'Phase': row['Phase']})

    results_df = pd.DataFrame(results)

    # Summary Generation
    total = len(results_df)
    passed = len(results_df[results_df['Status'] == 'Pass'])
    failed = total - passed
    
    summary = []
    summary.append(f"FILE: {os.path.basename(file_path)}")
    summary.append(f"(First 10 seconds excluded from validation)")
    summary.append("-" * 40)
    summary.append(f"Total Rows: {total}")
    summary.append(f"Passed:     {passed} ({passed/total*100:.1f}%)")
    summary.append(f"Failed:     {failed} ({failed/total*100:.1f}%)")
    summary.append("-" * 40)
    
    # Per-phase summary
    for phase in ['Ascend', 'Descend']:
        phase_results = results_df[results_df['Phase'] == phase]
        if len(phase_results) > 0:
            p_total = len(phase_results)
            p_passed = len(phase_results[phase_results['Status'] == 'Pass'])
            p_failed = p_total - p_passed
            summary.append(f"\n[{phase}] Rows: {p_total} | Passed: {p_passed} ({p_passed/p_total*100:.1f}%) | Failed: {p_failed} ({p_failed/p_total*100:.1f}%)")
            if p_failed > 0:
                freq = phase_results[phase_results['Status']=='Fail']['Reasons'].value_counts().head(5)
                for reason, count in freq.items():
                    summary.append(f"  [{count}] {reason}")
    
    if failed > 0:
        summary.append(f"\n{'='*40}")
        summary.append("ALL TOP FAILURE REASONS:")
        freq = results_df[results_df['Status']=='Fail']['Reasons'].value_counts().head(10)
        summary.append(freq.to_string())
    else:
        summary.append("\nValidation Successful!")
    
    summary_text = "\n".join(summary)

    # Visualization Generation
    # Note: We limit rows for visualization if data is huge to prevent browser crashes, 
    # but for ~2500 rows it is fine.
    
    base = alt.Chart(df).encode(x=alt.X('Time_Rel:Q', title='Time (s)'))
    brush = alt.selection_interval(encodings=['x'], name='brush_select')

    # Timeline plots (ALS and Lux Value support zoom)
    c_als = base.mark_line(color='#1f77b4').encode(
        y=alt.Y('ALS:Q', title='ALS'), tooltip=['Time_Rel', 'ALS', 'Level']
    ).properties(height=100, width=600, title='ALS').add_selection(brush).interactive()

    c_lux = base.mark_line(color='#ff7f0e').encode(
        y=alt.Y('Lux Value:Q', title='Lux Value'), tooltip=['Time_Rel', 'Lux Value']
    ).properties(height=100, width=600, title='Lux Value').transform_filter(brush).interactive()

    c_disp = base.mark_line(color='#2ca02c').encode(
        y=alt.Y('Display:Q', title='Display'), tooltip=['Time_Rel', 'Display']
    ).properties(height=100, width=600, title='Display').transform_filter(brush)
    
    c_lvl = base.mark_line(color='#d62728').encode(
        y=alt.Y('Level:Q', title='Level'), tooltip=['Time_Rel', 'Level']
    ).properties(height=100, width=600, title='Level').transform_filter(brush)

    timeline = alt.vconcat(c_als, c_lux, c_disp, c_lvl).resolve_scale(x='shared')

    # Scatter Plots - separated by Ascend/Descend
    df_asc = df[df['Phase'] == 'Ascend']
    df_desc = df[df['Phase'] == 'Descend']

    # Lux Value vs ALS
    scatter_lux_asc = alt.Chart(df_asc).mark_circle(size=50, opacity=0.5).encode(
        x=alt.X('ALS:Q', title='ALS'),
        y=alt.Y('Lux Value:Q', title='Lux Value'),
        color=alt.Color('Level:N'),
        tooltip=['ALS', 'Lux Value', 'Level']
    ).properties(width=280, height=250, title='Lux Value vs ALS (Ascend)').interactive()

    scatter_lux_desc = alt.Chart(df_desc).mark_circle(size=50, opacity=0.5).encode(
        x=alt.X('ALS:Q', title='ALS'),
        y=alt.Y('Lux Value:Q', title='Lux Value'),
        color=alt.Color('Level:N'),
        tooltip=['ALS', 'Lux Value', 'Level']
    ).properties(width=280, height=250, title='Lux Value vs ALS (Descend)').interactive()

    # Level vs ALS
    scatter_lvl_asc = alt.Chart(df_asc).mark_circle(size=50, opacity=0.5).encode(
        x=alt.X('ALS:Q', title='ALS'),
        y=alt.Y('Level:Q', title='Level'),
        color=alt.Color('Level:N'),
        tooltip=['ALS', 'Level']
    ).properties(width=280, height=250, title='Level vs ALS (Ascend)').interactive()

    scatter_lvl_desc = alt.Chart(df_desc).mark_circle(size=50, opacity=0.5).encode(
        x=alt.X('ALS:Q', title='ALS'),
        y=alt.Y('Level:Q', title='Level'),
        color=alt.Color('Level:N'),
        tooltip=['ALS', 'Level']
    ).properties(width=280, height=250, title='Level vs ALS (Descend)').interactive()

    chart = timeline & (scatter_lux_asc | scatter_lux_desc) & (scatter_lvl_asc | scatter_lvl_desc)
    
    return summary_text, chart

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
            # Save Chart
            try:
                chart.save(self.current_chart_file)
                with open(summary_file, 'w') as f:
                    f.write(summary)
                self.btn_show_viz.config(state=tk.NORMAL)
                messagebox.showinfo("Success", f"Analysis complete.\nReport: {self.current_chart_file}\nSummary: {summary_file}\nClick 'Open Interactive Charts' to view graphs.")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to save chart: {e}")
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
            c.save(chart_file)
            with open(summary_file, 'w') as f:
                f.write(s)
            print(f"Chart saved to {chart_file}")
            print(f"Summary saved to {summary_file}")
    else:
        root = tk.Tk()
        app = LighthouseAnalyzerGUI(root)
        root.mainloop()