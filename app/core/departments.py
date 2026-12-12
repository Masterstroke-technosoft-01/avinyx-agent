"""The departments the app assigns cases to, and the older names still found in the database / old cases."""
from typing import Optional

DEPARTMENTS = {
    "Roads & Infrastructure": "Potholes, road damage",
    "Solid Waste & Sanitation": "Garbage and litter",
    "Water Drainage": "Flooding, waterlogging",
    "Sewerage & Drainage": "Open manholes, sewage",
    "Water Supply": "Pipeline bursts",
    "Fire Department": "Fire, smoke",
    "Traffic Control": "Traffic congestion",
    "Electrical & Traffic Signals": "Streetlights, traffic signals (manual complaints)",
}

ALIASES = {
    "transportation": "Roads & Infrastructure",
    "public works": "Roads & Infrastructure",
    "roads": "Roads & Infrastructure",
    "sanitation": "Solid Waste & Sanitation",
    "solid waste": "Solid Waste & Sanitation",
    "public health": "Water Drainage",
    "drainage": "Water Drainage",
    "sewerage": "Sewerage & Drainage",
    "fire": "Fire Department",
    "traffic": "Traffic Control",
    "electrical & power": "Electrical & Traffic Signals",
    "electrical": "Electrical & Traffic Signals",
}


def normalize_department(name: Optional[str]) -> Optional[str]:
    """Exact app department name for `name` (case-insensitive, old names mapped), or None if unknown."""
    if not name:
        return None
    key = name.strip().lower()
    for d in DEPARTMENTS:
        if d.lower() == key:
            return d
    return ALIASES.get(key)
