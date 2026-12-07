"""
Convert DataCluster Trash & Garbage dataset (Pascal VOC XML) into standard YOLO format
Splits data into 80% Train and 20% Val inside datasets/sanitation/
"""

import os
import glob
import random
import shutil
import xml.etree.ElementTree as ET
from PIL import Image

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RAW_DIR = os.path.join(PROJECT_ROOT, "datasets", "raw_datacluster_trash")
OUT_DIR = os.path.join(PROJECT_ROOT, "datasets", "sanitation")

IMG_SRC = os.path.join(RAW_DIR, "trash", "trash")
XML_SRC = os.path.join(RAW_DIR, "annotation", "trash annotated")

# Destination directories
IMG_TRAIN = os.path.join(OUT_DIR, "images", "train")
IMG_VAL = os.path.join(OUT_DIR, "images", "val")
LBL_TRAIN = os.path.join(OUT_DIR, "labels", "train")
LBL_VAL = os.path.join(OUT_DIR, "labels", "val")

for d in [IMG_TRAIN, IMG_VAL, LBL_TRAIN, LBL_VAL]:
    os.makedirs(d, exist_ok=True)

xml_files = sorted(glob.glob(os.path.join(XML_SRC, "*.xml")))
random.seed(42)
random.shuffle(xml_files)

split_idx = int(len(xml_files) * 0.8)
train_xmls = xml_files[:split_idx]
val_xmls = xml_files[split_idx:]

def process_item(xml_file, target_img_dir, target_lbl_dir):
    tree = ET.parse(xml_file)
    root = tree.getroot()
    
    filename_elem = root.find("filename")
    img_name = filename_elem.text.strip() if filename_elem is not None else os.path.splitext(os.path.basename(xml_file))[0] + ".jpg"
    img_path = os.path.join(IMG_SRC, img_name)
    
    if not os.path.exists(img_path):
        return False
        
    size_elem = root.find("size")
    if size_elem is not None:
        width = float(size_elem.find("width").text)
        height = float(size_elem.find("height").text)
    else:
        with Image.open(img_path) as im:
            width, height = float(im.width), float(im.height)
            
    if width <= 0 or height <= 0:
        return False
        
    yolo_boxes = []
    for obj in root.findall("object"):
        bndbox = obj.find("bndbox")
        if bndbox is None:
            continue
        xmin = float(bndbox.find("xmin").text)
        ymin = float(bndbox.find("ymin").text)
        xmax = float(bndbox.find("xmax").text)
        ymax = float(bndbox.find("ymax").text)
        
        # Clip to image boundary
        xmin = max(0.0, min(width, xmin))
        ymin = max(0.0, min(height, ymin))
        xmax = max(0.0, min(width, xmax))
        ymax = max(0.0, min(height, ymax))
        
        bw = xmax - xmin
        bh = ymax - ymin
        if bw <= 1 or bh <= 1:
            continue
            
        x_c = (xmin + xmax) / (2.0 * width)
        y_c = (ymin + ymax) / (2.0 * height)
        w_norm = bw / width
        h_norm = bh / height
        
        # Class 0: garbage
        yolo_boxes.append(f"0 {x_c:.6f} {y_c:.6f} {w_norm:.6f} {h_norm:.6f}")
        
    if not yolo_boxes:
        return False
        
    base_name = os.path.splitext(os.path.basename(xml_file))[0]
    # Clean file names by removing spaces/parentheses for safer CLI processing
    clean_name = base_name.replace(" ", "_").replace("(", "").replace(")", "").lower()
    
    # Copy Image
    dest_img = os.path.join(target_img_dir, f"{clean_name}.jpg")
    shutil.copy(img_path, dest_img)
    
    # Write YOLO annotation file
    dest_lbl = os.path.join(target_lbl_dir, f"{clean_name}.txt")
    with open(dest_lbl, "w", encoding="utf-8") as lf:
        lf.write("\n".join(yolo_boxes) + "\n")
        
    return True

train_count = 0
for xf in train_xmls:
    if process_item(xf, IMG_TRAIN, LBL_TRAIN):
        train_count += 1

val_count = 0
for xf in val_xmls:
    if process_item(xf, IMG_VAL, LBL_VAL):
        val_count += 1

print(f"Dataset preparation complete!")
print(f"  Training samples: {train_count}")
print(f"  Validation samples: {val_count}")

# Update sanitation.yaml
yaml_path = os.path.join(OUT_DIR, "sanitation.yaml")
yaml_content = f"""# Sanitation Department: Domestic trash and garbage heaps
path: {OUT_DIR}
train: images/train
val: images/val

names:
  0: garbage
"""
with open(yaml_path, "w", encoding="utf-8") as yf:
    yf.write(yaml_content)

print(f"Updated YAML config: {yaml_path}")
