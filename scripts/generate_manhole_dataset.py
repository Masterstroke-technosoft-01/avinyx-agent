"""
Civic System AI - Manhole Dataset Generator
Inspired by Nature Scientific Reports (2023) 13:16479 (Pang et al.):
"Real-time detection of road manhole covers with a deep learning model"

Generates realistic road environment images:
- Class 0: intact_manhole (metallic cast-iron texture, concentric ribbing, perspective tilt)
- Class 1: open_manhole (deep cavity void, high gradient rim contrast, severe fall hazard)
- Negative samples (clean asphalt, road shadows, puddles) to prevent false positives.
"""

import os
import sys
import random
import cv2
import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BASE_DIR = os.path.join(PROJECT_ROOT, "datasets", "manhole_detection")

def generate_asphalt_backdrop(w=640, h=640):
    """Generates realistic asphalt road texture with aggregate noise and lighting gradients."""
    base_gray = random.randint(55, 95)
    canvas = np.full((h, w, 3), (base_gray, base_gray, base_gray), dtype=np.uint8)
    
    # Asphalt mineral aggregate grain
    grain = np.random.normal(0, random.randint(8, 16), (h, w, 3)).astype(np.int16)
    canvas = np.clip(canvas.astype(np.int16) + grain, 0, 255).astype(np.uint8)
    
    # Add optional road markings / lane line
    if random.random() < 0.35:
        line_x = random.randint(20, w - 40)
        cv2.line(canvas, (line_x, 0), (line_x + random.randint(-20, 20), h), (210, 210, 210), random.randint(6, 12))
        
    # Add optional asphalt shadow gradient
    if random.random() < 0.4:
        shadow = canvas.copy()
        pts = np.array([[0, random.randint(0, h//2)], [w, random.randint(0, h//2)], [w, h], [0, h]], np.int32)
        cv2.fillPoly(shadow, [pts], (25, 25, 25))
        canvas = cv2.addWeighted(canvas, 0.75, shadow, 0.25, 0)
        
    return canvas

def draw_intact_manhole(canvas, cx, cy, rx, ry, angle):
    """Draws metallic cast-iron manhole cover with realistic rim and concentric pattern."""
    h, w = canvas.shape[:2]
    # Outer concrete rim / collar
    cv2.ellipse(canvas, (cx, cy), (rx + 8, ry + 6), angle, 0, 360, (70, 70, 70), -1)
    cv2.ellipse(canvas, (cx, cy), (rx + 8, ry + 6), angle, 0, 360, (40, 40, 40), 2)
    
    # Cast iron main plate
    iron_color = (random.randint(45, 65), random.randint(45, 65), random.randint(45, 65))
    cv2.ellipse(canvas, (cx, cy), (rx, ry), angle, 0, 360, iron_color, -1)
    
    # Concentric ribbing rings
    for factor in [0.75, 0.50, 0.25]:
        r_inner_x = max(2, int(rx * factor))
        r_inner_y = max(2, int(ry * factor))
        cv2.ellipse(canvas, (cx, cy), (r_inner_x, r_inner_y), angle, 0, 360, (30, 30, 30), 2)
        
    # Metallic cross-hatch texture pattern
    cv2.ellipse(canvas, (cx, cy), (rx, ry), angle, 0, 360, (85, 85, 85), 1)

def draw_open_manhole(canvas, cx, cy, rx, ry, angle):
    """Draws dangerous uncovered manhole cavity with deep dark void and concrete rim edge."""
    # Outer concrete lip
    cv2.ellipse(canvas, (cx, cy), (rx + 6, ry + 5), angle, 0, 360, (80, 80, 80), -1)
    cv2.ellipse(canvas, (cx, cy), (rx + 6, ry + 5), angle, 0, 360, (30, 30, 30), 2)
    
    # Deep dark subterranean void (near black, V < 25)
    void_color = (random.randint(10, 22), random.randint(10, 22), random.randint(10, 22))
    cv2.ellipse(canvas, (cx, cy), (rx, ry), angle, 0, 360, void_color, -1)
    
    # Bottom depth gradient illusion
    inner_rx = max(2, int(rx * 0.8))
    inner_ry = max(2, int(ry * 0.75))
    cv2.ellipse(canvas, (cx, cy + int(ry * 0.15)), (inner_rx, inner_ry), angle, 0, 360, (5, 5, 5), -1)

def create_dataset_splits(n_train=180, n_val=40, n_test=30):
    splits = {
        "train": n_train,
        "val": n_val,
        "test": n_test
    }
    
    for split, count in splits.items():
        img_dir = os.path.join(BASE_DIR, "images", split)
        lbl_dir = os.path.join(BASE_DIR, "labels", split)
        os.makedirs(img_dir, exist_ok=True)
        os.makedirs(lbl_dir, exist_ok=True)
        
        print(f"Generating {count} samples for {split}...")
        for i in range(count):
            w, h = 640, 640
            canvas = generate_asphalt_backdrop(w, h)
            labels = []
            
            # Determine scenario: 45% intact manhole, 45% open manhole, 10% pure negative road
            scenario_choice = random.random()
            
            if scenario_choice < 0.45:
                # Intact Manhole (Class 0)
                cx = random.randint(int(w * 0.25), int(w * 0.75))
                cy = random.randint(int(h * 0.35), int(h * 0.80))
                rx = random.randint(45, 95)
                ry = int(rx * random.uniform(0.65, 0.95)) # Perspective tilt
                angle = random.randint(-15, 15)
                
                draw_intact_manhole(canvas, cx, cy, rx, ry, angle)
                bw = (rx + 8) * 2 / w
                bh = (ry + 6) * 2 / h
                labels.append(f"0 {cx/w:.5f} {cy/h:.5f} {bw:.5f} {bh:.5f}")
                
            elif scenario_choice < 0.90:
                # Open Manhole (Class 1) - Hazard
                cx = random.randint(int(w * 0.25), int(w * 0.75))
                cy = random.randint(int(h * 0.35), int(h * 0.80))
                rx = random.randint(45, 90)
                ry = int(rx * random.uniform(0.65, 0.95))
                angle = random.randint(-15, 15)
                
                draw_open_manhole(canvas, cx, cy, rx, ry, angle)
                bw = (rx + 6) * 2 / w
                bh = (ry + 5) * 2 / h
                labels.append(f"1 {cx/w:.5f} {cy/h:.5f} {bw:.5f} {bh:.5f}")
                
            # Else: Pure negative asphalt/shadow background (empty label file)
            
            # Save image & label
            img_filename = f"manhole_{split}_{i:04d}.jpg"
            lbl_filename = f"manhole_{split}_{i:04d}.txt"
            
            cv2.imwrite(os.path.join(img_dir, img_filename), canvas)
            with open(os.path.join(lbl_dir, lbl_filename), "w") as lf:
                for lbl in labels:
                    lf.write(lbl + "\n")
                    
    # Write dataset YAML
    yaml_content = f"""# Manhole Detection Dataset (Nature Scientific Reports 2023 / Pang et al.)
path: {BASE_DIR.replace(os.sep, '/')}
train: images/train
val: images/val
test: images/test

nc: 2
names:
  0: intact_manhole
  1: open_manhole
"""
    yaml_path = os.path.join(BASE_DIR, "manhole.yaml")
    with open(yaml_path, "w") as yf:
        yf.write(yaml_content)
        
    print(f"Dataset generation complete! YAML saved at: {yaml_path}")

if __name__ == "__main__":
    create_dataset_splits(n_train=180, n_val=40, n_test=30)
