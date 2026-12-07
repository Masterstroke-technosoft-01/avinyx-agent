"""
Test script verifying Dual-Target Fire & Smoke Detection with MLCA Attention
on the uploaded building fire benchmark image.
"""
import os
import sys
import json

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(PROJECT_ROOT)

from app.services.vision_analyzer import analyze_image_multi_spectral

def main():
    img_path = r"C:\Users\Masterstroke\.gemini\antigravity\brain\f2da1c48-ace2-4e12-a0a0-916ff0421c3f\.user_uploaded\media_1795409254745_7e1ffce7.jpg"
    
    if not os.path.exists(img_path):
        print(f"Image not found at {img_path}")
        return

    result = analyze_image_multi_spectral(img_path)

    print("=" * 70)
    print(" DUAL FLAME & SMOKE PLUME DETECTION REPORT")
    print("=" * 70)
    print(f"Intent Classified    : {result['intent']}")
    print(f"Severity Rating      : {result['severity']} / 10 (Critical Emergency)")
    print(f"Department Assigned  : {result['department']}")
    print(f"Tags Detected        : {result['tags']}")
    print(f"Description          : {result['description']}")
    
    print("\n--- DUAL TARGET DETECTIONS ---")
    detections = result.get("hazard_detections", {})
    flame = detections.get("flame", {})
    smoke = detections.get("smoke_plume", {})

    print(f"Flame Detected       : {flame.get('detected')} (Confidence: {flame.get('confidence')})")
    print(f"Flame Area Coverage  : {flame.get('area_coverage')}")
    print(f"Flame Bounding Box   : {flame.get('bounding_box')}")
    print(f"Flame Polygon Vertices: {len(flame.get('normalized_polygon', []))} points")

    print(f"\nSmoke Plume Detected : {smoke.get('detected')} (Confidence: {smoke.get('confidence')})")
    print(f"Smoke Area Coverage  : {smoke.get('area_coverage')}")
    print(f"Smoke Density Rating : {smoke.get('density')}")
    print(f"Smoke Bounding Box   : {smoke.get('bounding_box')}")

    print("\n--- MLCA ATTENTION WEIGHTS ---")
    print(json.dumps(result.get("mlca_attention", {}), indent=2))

    print("\n--- PROACTIVE DISPATCH RECOMMENDATION ---")
    print(json.dumps(result.get("dispatch_recommendation", {}), indent=2))
    print("=" * 70)

if __name__ == "__main__":
    main()
