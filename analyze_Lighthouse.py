import pandas as pd
import altair as alt
import sys
import glob
import os

# --- Configuration ---

# 1. Validation Rules for ALS and Backlight Setting (Display)
# Structure: Level -> { 'als_ranges': [(min, max), ...], 'backlight_target': int }
LEVEL_RULES = {
    0: {'als_ranges': [(200, 300)], 'backlight_target': 0},
    1: {'als_ranges': [(0, 6)],     'backlight_target': 35},
    2: {'als_ranges': [(5, 15), (155, 205)], 'backlight_target': 52},
    3: {'als_ranges': [(12, 32), (105, 160)], 'backlight_target': 70},
    4: {'als_ranges': [(30, 45), (95, 110)],  'backlight_target': 88},
    5: {'als_ranges': [(40, 100)],  'backlight_target': 100}
}

# 2. Validation Rules for Lux Value (Sensor Reading)
# Assumption: Target Lux matches Backlight Target % (Update this if you have a specific calibration table)
# Tolerance: +/- 5 (Absolute units/percentage points)
LUX_TARGETS = {
    0: 0,
    1: 35,
    2: 52,
    3: 70,
    4: 88,
    5: 100
}
LUX_TOLERANCE = 5

# Compatibility fix for newer pandas versions with older Altair
if not hasattr(pd.Series, 'iteritems'):
    pd.Series.iteritems = pd.Series.items

def analyze_lighthouse(file_path):
    print(f"Analyzing {file_path}...")
    
    # --- Load Data ---
    try:
        df = pd.read_csv(file_path)
        # Normalize columns (strip whitespace)
        df.columns = [c.strip() for c in df.columns]
    except Exception as e:
        print(f"Error reading file: {e}")
        return

    # Check for required columns
    required_cols = ['Time', 'Lux Value', 'Level', 'ALS', 'Display']
    if not all(col in df.columns for col in required_cols):
        print(f"Error: Missing columns. Expected {required_cols}")
        return

    # Normalize Time (Convert to relative seconds)
    t0 = df['Time'].iloc[0]
    # Check if nanoseconds (large int) or seconds
    if (df['Time'].iloc[-1] - t0) > 1e9: 
        df['Time_Rel'] = (df['Time'] - t0) / 1e9
    else:
        df['Time_Rel'] = (df['Time'] - t0)

    # --- Validate Data ---
    validation_results = []
    
    for idx, row in df.iterrows():
        lvl = row['Level']
        als = row['ALS']
        disp = row['Display']
        lux = row['Lux Value']
        
        status = "Pass"
        reasons = []

        # Check Level
        if lvl not in LEVEL_RULES:
            status = "Fail"
            reasons.append(f"Undefined Level {lvl}")
        else:
            rule = LEVEL_RULES[lvl]
            
            # Check ALS Range
            als_valid = False
            for (r_min, r_max) in rule['als_ranges']:
                if r_min <= als <= r_max:
                    als_valid = True
                    break
            if not als_valid:
                ranges_str = ", ".join([f"[{r[0]}-{r[1]}]" for r in rule['als_ranges']])
                reasons.append(f"ALS {als} not in {ranges_str}")

            # Check Display (Exact Target)
            if disp != rule['backlight_target']:
                reasons.append(f"Display {disp} != Target {rule['backlight_target']}")
            
            # Check Lux Value (+/- 5 Tolerance)
            target_lux = LUX_TARGETS.get(lvl)
            if target_lux is not None:
                min_lux = target_lux - LUX_TOLERANCE
                max_lux = target_lux + LUX_TOLERANCE
                if not (min_lux <= lux <= max_lux):
                    reasons.append(f"Lux {lux} not in [{min_lux}, {max_lux}]")
        
        if reasons:
            status = "Fail"

        validation_results.append({
            'Row': idx,
            'Time': row['Time_Rel'],
            'Level': lvl,
            'ALS': als,
            'Display': disp,
            'Lux Value': lux,
            'Status': status,
            'Reasons': "; ".join(reasons)
        })

    results_df = pd.DataFrame(validation_results)

    # --- Generate Summary ---
    total = len(results_df)
    passed = len(results_df[results_df['Status'] == 'Pass'])
    failed = total - passed
    
    summary = []
    summary.append(f"Validation Summary: {os.path.basename(file_path)}")
    summary.append("=" * 40)
    summary.append(f"Total Rows: {total}")
    summary.append(f"Passed:     {passed} ({passed/total*100:.1f}%)")
    summary.append(f"Failed:     {failed} ({failed/total*100:.1f}%)")
    summary.append("")
    
    if failed > 0:
        summary.append("Top Failure Reasons:")
        freq = results_df[results_df['Status']=='Fail']['Reasons'].value_counts().head(10)
        summary.append(freq.to_string())
    
    summary_text = "\n".join(summary)
    print(summary_text)
    
    with open('validation_summary.txt', 'w') as f:
        f.write(summary_text)

    # --- Generate Interactive Visualization ---
    print("\nGenerating interactive charts...")
    
    # Base chart with shared X-axis (Time)
    base = alt.Chart(df).encode(x=alt.X('Time_Rel:Q', title='Time (s)'))
    
    # Interactive selection (brush)
    brush = alt.selection_interval(encodings=['x'])

    # 1. Time Series Charts
    c_als = base.mark_line(color='#1f77b4').encode(
        y=alt.Y('ALS:Q', title='ALS'),
        tooltip=['Time_Rel', 'ALS', 'Level']
    ).properties(height=120, width=700, title='ALS').add_selection(brush)

    c_lux = base.mark_line(color='#ff7f0e').encode(
        y=alt.Y('Lux Value:Q', title='Lux Value'),
        tooltip=['Time_Rel', 'Lux Value']
    ).properties(height=120, width=700, title='Lux Value').transform_filter(brush)

    c_disp = base.mark_line(color='#2ca02c').encode(
        y=alt.Y('Display:Q', title='Display'),
        tooltip=['Time_Rel', 'Display']
    ).properties(height=120, width=700, title='Display').transform_filter(brush)
    
    c_lvl = base.mark_line(color='#d62728').encode(
        y=alt.Y('Level:Q', title='Level'),
        tooltip=['Time_Rel', 'Level']
    ).properties(height=120, width=700, title='Level').transform_filter(brush)

    # Combine Time Series
    timeline = alt.vconcat(c_als, c_lux, c_disp, c_lvl).resolve_scale(x='shared')

    # 2. Analysis Charts
    # A. Display vs ALS (Hysteresis Check)
    scatter_curve = alt.Chart(df).mark_circle(size=40, opacity=0.5).encode(
        x=alt.X('ALS:Q', title='ALS'),
        y=alt.Y('Display:Q', title='Display'),
        color=alt.Color('Level:N', title='Level'),
        tooltip=['ALS', 'Display', 'Level']
    ).properties(width=320, height=300, title='Lighting Curve: Display vs ALS').interactive()

    # B. Box Plot of Lux Value by Level (Variance Check)
    box_lux = alt.Chart(df).mark_boxplot(extent='min-max').encode(
        x=alt.X('Level:O', title='Level'),
        y=alt.Y('Lux Value:Q', title='Lux Value Distribution'),
        color=alt.Color('Level:N', legend=None),
        tooltip=['Level', 'Lux Value']
    ).properties(width=320, height=300, title='Lux Value Variance by Level').interactive()

    # Combine all
    charts = timeline & (scatter_curve | box_lux)
    
    # Save
    charts.save('lighthouse_report.json')
    print("Interactive charts saved to 'lighthouse_report.json'.")

if __name__ == "__main__":
    # Automatically find CSV in folder if not provided
    csv_files = glob.glob('*.csv')
    if len(sys.argv) > 1:
        analyze_lighthouse(sys.argv[1])
    elif csv_files:
        print(f"Found CSV files: {csv_files}")
        analyze_lighthouse(csv_files[0])
    else:
        print("No CSV files found in the current directory.")