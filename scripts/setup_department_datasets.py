"""
Civic System AI - Department Dataset Directory & Configuration Generator
Creates structured YOLO folders and dataset configurations for all 5 municipal departments
plus the unified Civic Master multi-task dataset.
"""

import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BASE_DATASETS_DIR = os.path.join(PROJECT_ROOT, "datasets")

DEPARTMENTS = {
    "sanitation": {
        "yaml_name": "sanitation.yaml",
        "classes": {
            0: "overflowing_garbage",
            1: "scattered_litter",
            2: "plastic_waste_heap",
            3: "dustbin_overflow"
        },
        "desc": "Sanitation Department: Domestic trash, garbage heaps, plastics, and solid waste accumulation"
    },
    "transportation": {
        "yaml_name": "transportation.yaml",
        "classes": {
            0: "pothole",
            1: "road_crack",
            2: "traffic_cone",
            3: "traffic_signal_defect"
        },
        "desc": "Transportation Department: Road potholes, surface fractures, road safety equipment, and traffic signals"
    },
    "water_supply": {
        "yaml_name": "water_supply.yaml",
        "classes": {
            0: "open_manhole",
            1: "pipeline_burst_geyser",
            2: "street_waterlogging",
            3: "drainage_blockage"
        },
        "desc": "Water Supply Department: Open manholes, high-pressure geysers, pipe leaks, and street flooding"
    },
    "electrical_power": {
        "yaml_name": "electrical_power.yaml",
        "classes": {
            0: "active_flame",
            1: "smoke_plume",
            2: "live_wire",
            3: "electrical_spark"
        },
        "desc": "Electrical & Power Department: Fire outbreaks, smoke plumes, dangling live wires, and high-voltage sparks"
    },
    "public_works": {
        "yaml_name": "public_works.yaml",
        "classes": {
            0: "damaged_sidewalk",
            1: "fallen_tree_blockage",
            2: "broken_street_furniture",
            3: "structural_wall_crack"
        },
        "desc": "Public Works Department: Damaged sidewalks, fallen trees, broken benches, and civic infrastructure"
    },
    "civic_master": {
        "yaml_name": "civic_master.yaml",
        "classes": {
            0: "pothole",
            1: "road_crack",
            2: "open_manhole",
            3: "pipeline_burst",
            4: "active_flame",
            5: "smoke_plume",
            6: "live_wire",
            7: "overflowing_garbage",
            8: "waterlogging",
            9: "traffic_cone"
        },
        "desc": "Civic Master: Unified multi-department model covering all municipal civic hazards"
    }
}

def setup_directories():
    os.makedirs(BASE_DATASETS_DIR, exist_ok=True)
    created_folders = []

    for dept_key, info in DEPARTMENTS.items():
        dept_dir = os.path.join(BASE_DATASETS_DIR, dept_key)
        for sub in ["images/train", "images/val", "labels/train", "labels/val"]:
            full_sub = os.path.join(dept_dir, sub)
            os.makedirs(full_sub, exist_ok=True)
            # Add a .gitkeep so empty directories are preserved
            gitkeep_path = os.path.join(full_sub, ".gitkeep")
            if not os.path.exists(gitkeep_path):
                with open(gitkeep_path, "w") as gf:
                    gf.write("")

        # Write department YAML config
        yaml_path = os.path.join(dept_dir, info["yaml_name"])
        yaml_lines = [
            f"# {info['desc']}",
            f"# Path is relative to the YAML location or project root",
            f"path: {dept_dir}",
            f"train: images/train",
            f"val: images/val",
            "",
            "names:"
        ]
        for cls_id, cls_name in info["classes"].items():
            yaml_lines.append(f"  {cls_id}: {cls_name}")
        yaml_lines.append("")

        with open(yaml_path, "w", encoding="utf-8") as yf:
            yf.write("\n".join(yaml_lines))

        created_folders.append(dept_key)

    # Create README in datasets folder with copy-paste commands
    readme_path = os.path.join(BASE_DATASETS_DIR, "README.md")
    readme_content = """# Municipal Department Datasets

This directory organizes training datasets by municipal department for clean, modular machine learning workflows.

## Directory Structure

```text
datasets/
├── sanitation/          # Domestic trash, garbage heaps, plastics
│   ├── images/ (train, val)
│   ├── labels/ (train, val)
│   └── sanitation.yaml
├── transportation/      # Potholes, road cracks, traffic cones, signals
│   ├── images/ (train, val)
│   ├── labels/ (train, val)
│   └── transportation.yaml
├── water_supply/        # Open manholes, pipeline bursts, street flooding
│   ├── images/ (train, val)
│   ├── labels/ (train, val)
│   └── water_supply.yaml
├── electrical_power/    # Active fires, smoke plumes, live wires, sparks
│   ├── images/ (train, val)
│   ├── labels/ (train, val)
│   └── electrical_power.yaml
├── public_works/        # Damaged sidewalks, fallen trees, broken furniture
│   ├── images/ (train, val)
│   ├── labels/ (train, val)
│   └── public_works.yaml
└── civic_master/        # Unified master multi-task model
    ├── images/ (train, val)
    ├── labels/ (train, val)
    └── civic_master.yaml
```

## How to Train by Department

### 1. Train Sanitation (Garbage / Domestic Trash):
```bash
python scripts/train_civic_model.py --data datasets/sanitation/sanitation.yaml --model yolov8 --epochs 25 --device 0
```

### 2. Train Transportation (Indian Road Potholes):
```bash
python scripts/train_civic_model.py --data datasets/transportation/transportation.yaml --model yolov8-seg --epochs 25 --device 0
```

### 3. Train Water Supply (Manholes & Geysers):
```bash
python scripts/train_civic_model.py --data datasets/water_supply/water_supply.yaml --model yolov8-seg --epochs 25 --device 0
```

### 4. Train Electrical & Power (Fire, Smoke & Sparks):
```bash
python scripts/train_civic_model.py --data datasets/electrical_power/electrical_power.yaml --model yolov8-seg --epochs 25 --device 0
```

### 5. Train Civic Master (All Departments Combined):
```bash
python scripts/train_civic_model.py --data datasets/civic_master/civic_master.yaml --model yolov8-seg --epochs 30 --device 0
```
"""
    with open(readme_path, "w", encoding="utf-8") as rf:
        rf.write(readme_content)

    print(f"Successfully configured {len(created_folders)} department dataset directories!")
    for f in created_folders:
        print(f"  ✓ datasets/{f}/")

if __name__ == "__main__":
    setup_directories()
