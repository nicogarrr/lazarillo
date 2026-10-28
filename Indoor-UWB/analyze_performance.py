import argparse
import os
import sys

import pandas as pd
import numpy as np


def analyze_uwb_data(csv_file, ground_truth_x, ground_truth_y, output_file):
    try:
        # Read CSV
        df = pd.read_csv(csv_file, on_bad_lines='skip')
        
        # Convert timestamp to datetime
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        # Calculate Total Samples (moved back)
        total_samples = len(df)
        if total_samples < 2:
            print("Not enough data to calculate frequency")
            return

        duration = (df['timestamp'].iloc[-1] - df['timestamp'].iloc[0]).total_seconds()
        
        # Jitter & Frequency Analysis (PC Side)
        time_diffs_pc = df['timestamp'].diff().dropna().dt.total_seconds()
        avg_frequency_pc = 1.0 / time_diffs_pc.mean() if time_diffs_pc.mean() > 0 else 0
        jitter_pc = time_diffs_pc.std()

        # Jitter & Frequency Analysis (Device Side)
        # device_timestamp is in ms
        if 'device_timestamp' in df.columns and df['device_timestamp'].notna().any():
            # Handle potential wraparound of millis() if necessary (unlikely for short runs but good practice)
            # Just taking diffs
            df['device_ts_diff'] = df['device_timestamp'].diff()
            
            # Filter huge jumps (restarts or wraps) - simplistic check
            valid_diffs = df['device_ts_diff'][(df['device_ts_diff'] > 0) & (df['device_ts_diff'] < 1000)]
            
            if len(valid_diffs) > 0:
                avg_diff_ms = valid_diffs.mean()
                std_diff_ms = valid_diffs.std()
                avg_frequency_device = 1000.0 / avg_diff_ms if avg_diff_ms > 0 else 0
                jitter_device_ms = std_diff_ms
            else:
                avg_frequency_device = 0
                jitter_device_ms = 0
        else:
            avg_frequency_device = 0
            jitter_device_ms = 0
            avg_diff_ms = 0

        # Filter for valid X, Y (for precision)
        df_pos = df.dropna(subset=['x', 'y'])
        
        # Calculate Errors
        df_pos['error_x'] = df_pos['x'] - ground_truth_x
        df_pos['error_y'] = df_pos['y'] - ground_truth_y
        df_pos['distance_error'] = np.sqrt(df_pos['error_x']**2 + df_pos['error_y']**2)
        
        mean_error = df_pos['distance_error'].mean()
        rmse = np.sqrt((df_pos['distance_error']**2).mean())
        std_x = df_pos['x'].std()
        std_y = df_pos['y'].std()
        
        rms_x = np.sqrt((df_pos['error_x']**2).mean())
        rms_y = np.sqrt((df_pos['error_y']**2).mean())
        
        # Drift Analysis (First 10s vs Last 10s)
        window_size = 380 # approx 10 seconds at 38Hz
        if len(df_pos) > 2 * window_size:
            start_x = df_pos['x'].iloc[:window_size].mean()
            start_y = df_pos['y'].iloc[:window_size].mean()
            end_x = df_pos['x'].iloc[-window_size:].mean()
            end_y = df_pos['y'].iloc[-window_size:].mean()
            drift_x = end_x - start_x
            drift_y = end_y - start_y
        else:
            drift_x = 0
            drift_y = 0

        # Report to file
        with open(output_file, 'w') as f:
            f.write(f"ANALYSIS REPORT (ENHANCED)\n")
            f.write(f"==========================\n")
            f.write(f"File: {csv_file}\n")
            f.write(f"Ground Truth: ({ground_truth_x}, {ground_truth_y})\n")
            f.write(f"Total Samples: {total_samples}\n")
            f.write(f"Duration: {duration:.2f} s\n\n")

            f.write(f"FREQUENCY & JITTER (TIMING)\n")
            f.write(f"===========================\n")
            f.write(f"PC Reception Frequency:   {avg_frequency_pc:.2f} Hz\n")
            f.write(f"PC Jitter (Std Dev):      {jitter_pc*1000:.2f} ms\n")
            if avg_frequency_device > 0:
                f.write(f"Device Generation Freq:   {avg_frequency_device:.2f} Hz (Source: device_timestamp)\n")
                f.write(f"Device Jitter (Std Dev):  {jitter_device_ms:.2f} ms\n")
                f.write(f"Avg Device Cycle Time:    {avg_diff_ms:.2f} ms\n")
            else:
                f.write(f"Device Timing Data:       Unavailable or Invalid\n")
            f.write(f"\n")
            
            f.write(f"PRECISION METRICS\n")
            f.write(f"=================\n")
            f.write(f"Mean Position Error (Accuracy): {mean_error:.4f} m\n")
            f.write(f"RMSE (Root Mean Square Error): {rmse:.4f} m\n")
            f.write(f"Standard Deviation X: {std_x:.4f} m\n")
            f.write(f"Standard Deviation Y: {std_y:.4f} m\n")
            f.write(f"CEP95 (95% Circular Error Prob): {np.percentile(df_pos['distance_error'], 95):.4f} m\n")
            
            f.write(f"\nSTABILITY & DRIFT (First 10s vs Last 10s)\n")
            f.write(f"=========================================\n")
            f.write(f"Drift X: {drift_x*100:.2f} cm\n")
            f.write(f"Drift Y: {drift_y*100:.2f} cm\n")
            
            f.write(f"\nNOTE ON ANCHOR TIMING:\n")
            f.write(f"Specific timing between individual anchor responses is NOT available in the CSV.\n")
            f.write(f"The 'device_timestamp' represents the end of the full ranging cycle (all anchors).\n")
        
        print(f"Analysis complete. Written to {output_file}")

    except FileNotFoundError:
        print(f"Error: CSV file not found: {csv_file}")
        sys.exit(1)
    except Exception as e:
        print(f"Error analyzing data: {e}")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Analyze a UWB positions CSV against a ground-truth point.")
    parser.add_argument("csv_file",
                        help="Path to uwb_positions_*.csv")
    parser.add_argument("--gt-x", type=float, default=3.9,
                        help="Ground-truth X in meters (default: 3.9)")
    parser.add_argument("--gt-y", type=float, default=2.0,
                        help="Ground-truth Y in meters (default: 2.0)")
    parser.add_argument("--output", "-o", default="analysis_report.txt",
                        help="Report output file (default: analysis_report.txt)")
    args = parser.parse_args()

    analyze_uwb_data(args.csv_file, args.gt_x, args.gt_y, args.output)
