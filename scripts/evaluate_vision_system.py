"""
Civic System AI - Model Evaluation & Performance Benchmark Suite
Calculates: Accuracy, Precision, Recall, F1-Score, Inference Latency, and Confusion Matrix.
"""

import os
import sys
import time
import glob
import json
from collections import defaultdict

# Add project root to path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(PROJECT_ROOT)

from app.services.vision_analyzer import analyze_image_multi_spectral

# Ground-truth mapping for known benchmark test dataset
GROUND_TRUTH_BENCHMARK = {
    "media_1795072328749_037baf2e.jpg": {"intent": "road_hazard_pothole", "severity": 7, "department": "Roads & Infrastructure"},
    "media_1795242297320_6ccf1413.png": {"intent": "hazardous_emergency", "severity": 10, "department": "Electrical & Traffic Signals"},
    "media_1795242718079_3e7b7239.png": {"intent": "hazardous_emergency", "severity": 10, "department": "Fire Department"},
    "media_1795244881735_8240e12f.png": {"intent": "open_manhole_hazard", "severity": 9, "department": "Sewerage & Drainage"},
    "media_1795245836511_e2dbde9e.jpg": {"intent": "open_manhole_hazard", "severity": 9, "department": "Sewerage & Drainage"},
    "media_1795257743060_4b018e90.webp": {"intent": "hazardous_emergency", "severity": 10, "department": "Fire Department"},
    "media_1795259666611_c3f168ae.jpg": {"intent": "pipeline_burst_drainage", "severity": 9, "department": "Water Supply"},
    "media_1795260909557_de8a58b9.jpg": {"intent": "pipeline_burst_drainage", "severity": 9, "department": "Water Supply"},
    "media_1795409254745_7e1ffce7.jpg": {"intent": "hazardous_emergency", "severity": 10, "department": "Fire Department"},
}

def run_evaluation():
    print("=" * 75)
    print(" CIVIC AI VISION SYSTEM - EVALUATION REPORT")
    print("=" * 75)

    uploads_dir = r"C:\Users\Masterstroke\.gemini\antigravity\brain\f2da1c48-ace2-4e12-a0a0-916ff0421c3f\.user_uploaded"
    
    total_samples = 0
    correct_intent = 0
    correct_dept = 0
    correct_severity = 0
    total_time_ms = 0.0

    class_stats = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    results_table = []

    for fname, gt in GROUND_TRUTH_BENCHMARK.items():
        fpath = os.path.join(uploads_dir, fname)
        if not os.path.exists(fpath):
            continue

        total_samples += 1
        t0 = time.perf_counter()
        pred = analyze_image_multi_spectral(fpath)
        lat_ms = (time.perf_counter() - t0) * 1000.0
        total_time_ms += lat_ms

        p_intent = pred.get("intent", "unknown")
        p_dept = pred.get("department", "unknown")
        p_sev = pred.get("severity", 0)

        match_intent = (p_intent == gt["intent"])
        match_dept = (p_dept == gt["department"])
        match_sev = (p_sev == gt["severity"])

        if match_intent: correct_intent += 1
        if match_dept: correct_dept += 1
        if match_sev: correct_severity += 1

        # Class metrics
        gt_class = gt["intent"]
        if match_intent:
            class_stats[gt_class]["tp"] += 1
        else:
            class_stats[gt_class]["fn"] += 1
            class_stats[p_intent]["fp"] += 1

        results_table.append({
            "file": fname[:24] + "...",
            "target": gt_class,
            "pred": p_intent,
            "dept_ok": "✓" if match_dept else "✗",
            "sev": f"{p_sev}/{gt['severity']}",
            "lat": f"{lat_ms:.1f}ms"
        })

    if total_samples == 0:
        print("No evaluation samples found.")
        return

    # Print summary table
    print(f"\n{'IMAGE SAMPLE':<28} | {'GROUND TRUTH':<24} | {'PREDICTION':<24} | {'DEPT':<5} | {'SEV':<5} | {'LATENCY'}")
    print("-" * 105)
    for row in results_table:
        print(f"{row['file']:<28} | {row['target']:<24} | {row['pred']:<24} | {row['dept_ok']:<5} | {row['sev']:<5} | {row['lat']}")

    # Overall Metrics
    acc_intent = (correct_intent / total_samples) * 100.0
    acc_dept = (correct_dept / total_samples) * 100.0
    acc_sev = (correct_severity / total_samples) * 100.0
    avg_lat = total_time_ms / total_samples

    print("\n" + "=" * 75)
    print(" OVERALL PERFORMANCE SUMMARY")
    print("=" * 75)
    print(f"Total Evaluated Samples : {total_samples}")
    print(f"Intent Classification Acc: {acc_intent:.1f}%")
    print(f"Department Routing Acc   : {acc_dept:.1f}%")
    print(f"Severity Scoring Acc     : {acc_sev:.1f}%")
    print(f"Average Inference Latency: {avg_lat:.1f} ms / image (CPU)")

    # Per-Class Precision & Recall
    print("\n" + "=" * 75)
    print(" PER-CATEGORY METRICS (PRECISION & RECALL)")
    print("=" * 75)
    print(f"{'CATEGORY':<28} | {'PRECISION':<12} | {'RECALL':<12} | {'F1-SCORE'}")
    print("-" * 75)
    for c_name, stats in class_stats.items():
        tp = stats["tp"]
        fp = stats["fp"]
        fn = stats["fn"]
        prec = tp / float(tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / float(tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
        print(f"{c_name:<28} | {prec*100:>10.1f}% | {rec*100:>10.1f}% | {f1*100:>10.1f}%")
    print("=" * 75)

if __name__ == "__main__":
    run_evaluation()
