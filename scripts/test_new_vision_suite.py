import os
import sys
import glob

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.services.vision_analyzer import analyze_image_multi_spectral

def run_tests():
    test_dir = "tests/test_images"
    print("=" * 85)
    print(" COMPREHENSIVE VISION TEST SUITE - FALSE-POSITIVE & OBJECT VALIDATION")
    print("=" * 85)
    print(f"{'IMAGE':<20} | {'SEV':<4} | {'INTENT':<25} | {'DEPARTMENT':<18} | {'EMERG':<6} | {'CONF'}")
    print("-" * 85)

    expected = {
        "traffic_cones.jpg": {"intent": "road_safety_equipment", "severity": 3, "department": "Transportation", "is_emergency": False},
        "vehicles.jpg": {"intent": "no_civic_hazard_detected", "severity": 2, "department": "Transportation", "is_emergency": False},
        "buildings.jpg": {"intent": "no_civic_hazard_detected", "severity": 1, "department": "Public Works", "is_emergency": False},
        "shadows.jpg": {"intent": "no_civic_hazard_detected", "severity": 1, "department": "Public Works", "is_emergency": False},
        "fire.jpg": {"intent": "hazardous_emergency", "severity": 10, "department": "Fire Department", "is_emergency": True},
        "smoke.jpg": {"intent": "hazardous_emergency", "severity": 10, "department": "Fire Department", "is_emergency": True},
        "potholes.jpg": {"intent": "road_hazard_pothole", "severity": 7, "department": "Transportation", "is_emergency": False},
        "waterlogging.jpg": {"intent": "water_drainage_issue", "severity": 8, "department": "Water Supply", "is_emergency": False},
        "clean_street.jpg": {"intent": "no_civic_hazard_detected", "severity": 1, "department": "Public Works", "is_emergency": False},
    }

    correct = 0
    total = len(expected)

    for fname, exp in expected.items():
        fpath = os.path.join(test_dir, fname)
        if not os.path.exists(fpath):
            continue
        res = analyze_image_multi_spectral(fpath)
        p_sev = res["severity"]
        p_intent = res["intent"]
        p_dept = res["department"]
        p_emerg = res["is_emergency"]
        p_conf = res.get("confidence", 0.0)

        match = (p_intent == exp["intent"] and p_sev == exp["severity"] and p_dept == exp["department"] and p_emerg == exp["is_emergency"])
        if match:
            correct += 1
            status = "PASS"
        else:
            status = f"FAIL (exp {exp['intent']}, {exp['severity']})"

        print(f"{fname:<20} | {p_sev:<4} | {p_intent:<25} | {p_dept:<18} | {str(p_emerg):<6} | {p_conf:.2f} | {status}")

    print("=" * 85)
    print(f"Accuracy: {correct}/{total} ({correct/total*100:.1f}%)")
    print("=" * 85)

if __name__ == "__main__":
    run_tests()
