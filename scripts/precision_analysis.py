# PILS UWB Precision Analysis Tool - Simple Version
# Compares before/after optimization tests

import pandas as pd
import numpy as np
import sys

def analyze_uwb_test(csv_path, ground_truth_x, ground_truth_y, label="Test"):
    print(f"\n{'='*60}")
    print(f"  PILS UWB ANALYSIS: {label}")
    print(f"{'='*60}")
    
    try:
        df = pd.read_csv(csv_path)
        print(f"File: {csv_path}")
        print(f"Total samples: {len(df)}")
    except Exception as e:
        print(f"Error loading file: {e}")
        return None
    
    x_col = 'x'
    y_col = 'y'
    time_col = 'timestamp'
    
    print(f"Ground Truth: ({ground_truth_x:.2f}, {ground_truth_y:.2f})")
    print()
    
    # FREQUENCY ANALYSIS
    print("-" * 40)
    print("FREQUENCY ANALYSIS")
    print("-" * 40)
    
    df['timestamp_dt'] = pd.to_datetime(df[time_col])
    df['dt'] = df['timestamp_dt'].diff().dt.total_seconds()
    
    duration_seconds = (df['timestamp_dt'].max() - df['timestamp_dt'].min()).total_seconds()
    total_samples = len(df)
    avg_hz = total_samples / duration_seconds if duration_seconds > 0 else 0
    
    dt_clean = df['dt'].dropna()
    dt_clean = dt_clean[(dt_clean > 0.001) & (dt_clean < 1.0)]
    instant_hz = 1.0 / dt_clean
    
    print(f"Duration: {duration_seconds:.1f} seconds")
    print(f"Total samples: {total_samples}")
    print(f"Average Hz: {avg_hz:.2f} Hz")
    print(f"Median Hz: {instant_hz.median():.2f} Hz")
    print()
    
    # PRECISION ANALYSIS
    print("-" * 40)
    print("PRECISION ANALYSIS (Static)")
    print("-" * 40)
    
    df['error_x'] = df[x_col] - ground_truth_x
    df['error_y'] = df[y_col] - ground_truth_y
    df['error_2d'] = np.sqrt(df['error_x']**2 + df['error_y']**2)
    
    rmse = np.sqrt((df['error_2d']**2).mean()) * 100
    mae = df['error_2d'].mean() * 100
    std = df['error_2d'].std() * 100
    cep50 = df['error_2d'].quantile(0.50) * 100
    cep95 = df['error_2d'].quantile(0.95) * 100
    max_error = df['error_2d'].max() * 100
    
    print(f"RMSE: {rmse:.2f} cm")
    print(f"MAE (Mean): {mae:.2f} cm")
    print(f"Std Dev: {std:.2f} cm")
    print(f"CEP 50%: {cep50:.2f} cm")
    print(f"CEP 95%: {cep95:.2f} cm")
    print(f"Max Error: {max_error:.2f} cm")
    print()
    
    # JITTER ANALYSIS
    print("-" * 40)
    print("JITTER ANALYSIS")
    print("-" * 40)
    
    jitter_x = df[x_col].std() * 100
    jitter_y = df[y_col].std() * 100
    jitter_avg = (jitter_x + jitter_y) / 2
    
    print(f"Jitter X: +/-{jitter_x:.2f} cm")
    print(f"Jitter Y: +/-{jitter_y:.2f} cm")
    print(f"Average Jitter: +/-{jitter_avg:.2f} cm")
    print()
    
    # POSITION STATS
    print("-" * 40)
    print("POSITION STATISTICS")
    print("-" * 40)
    print(f"Mean X: {df[x_col].mean():.3f} m (error: {(df[x_col].mean() - ground_truth_x)*100:.1f} cm)")
    print(f"Mean Y: {df[y_col].mean():.3f} m (error: {(df[y_col].mean() - ground_truth_y)*100:.1f} cm)")
    
    return {
        'label': label,
        'samples': total_samples,
        'duration_s': duration_seconds,
        'hz_avg': avg_hz,
        'hz_median': instant_hz.median(),
        'rmse_cm': rmse,
        'mae_cm': mae,
        'std_cm': std,
        'cep50_cm': cep50,
        'cep95_cm': cep95,
        'max_error_cm': max_error,
        'jitter_avg_cm': jitter_avg,
    }


def compare_tests(before, after):
    print(f"\n{'='*60}")
    print("  COMPARISON: BEFORE vs AFTER OPTIMIZATIONS")
    print(f"{'='*60}\n")
    
    print(f"{'Metric':<25} {'BEFORE':<12} {'AFTER':<12} {'CHANGE':<15}")
    print("-" * 65)
    
    def row(metric, key, lower_better=True):
        b, a = before[key], after[key]
        diff = a - b
        pct = (diff / b * 100) if b != 0 else 0
        sym = "[OK]" if (diff < 0 if lower_better else diff > 0) else "[--]"
        print(f"{metric:<25} {b:<12.2f} {a:<12.2f} {diff:+.2f} ({pct:+.1f}%) {sym}")
    
    row("Hz (Average)", 'hz_avg', lower_better=False)
    row("RMSE (cm)", 'rmse_cm')
    row("MAE (cm)", 'mae_cm')
    row("Std Dev (cm)", 'std_cm')
    row("CEP 50% (cm)", 'cep50_cm')
    row("CEP 95% (cm)", 'cep95_cm')
    row("Max Error (cm)", 'max_error_cm')
    row("Jitter Avg (cm)", 'jitter_avg_cm')
    print("-" * 65)
    print("\n[OK] = Improved  [--] = Worse\n")


if __name__ == "__main__":
    GROUND_TRUTH_X = 4.03
    GROUND_TRUTH_Y = 1.95
    BEFORE_FILE = r"data\raw\uwb_positions_20251205_123142.csv"
    
    print("\n" + "PILS UWB PRECISION ANALYSIS TOOL".center(60))
    print("="*60)
    
    before_results = analyze_uwb_test(BEFORE_FILE, GROUND_TRUTH_X, GROUND_TRUTH_Y, "BEFORE Optimizations")
    
    if len(sys.argv) > 1:
        after_file = sys.argv[1]
        after_results = analyze_uwb_test(after_file, GROUND_TRUTH_X, GROUND_TRUTH_Y, "AFTER Optimizations")
        if before_results and after_results:
            compare_tests(before_results, after_results)
    else:
        print("\n" + "-"*60)
        print("TIP: Run with new CSV to compare:")
        print("   python scripts/precision_analysis.py <path_to_new_csv>")
        print("-"*60)
