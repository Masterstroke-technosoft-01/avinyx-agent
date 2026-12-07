import { Department } from "../types";

export const ALL_DEPARTMENTS: Department[] = [
  "Fire Department",
  "Sewerage & Drainage",
  "Water Supply",
  "Water Drainage",
  "Roads & Infrastructure",
  "Electrical & Traffic Signals",
  "Solid Waste & Sanitation",
  "Traffic Control",
];

export const SLUG_TO_DEPT: Record<string, Department> = {
  fire: "Fire Department",
  "fire-department": "Fire Department",
  "sewerage-drainage": "Sewerage & Drainage",
  "water-supply": "Water Supply",
  "water-drainage": "Water Drainage",
  "roads-infrastructure": "Roads & Infrastructure",
  "electrical-signals": "Electrical & Traffic Signals",
  "solid-waste": "Solid Waste & Sanitation",
  "traffic-control": "Traffic Control",
  // Legacy slug aliases so bookmarked URLs continue to resolve
  transportation: "Roads & Infrastructure",
  "public-works": "Roads & Infrastructure",
  sanitation: "Solid Waste & Sanitation",
  electrical: "Electrical & Traffic Signals",
  "public-health": "Water Drainage",
};

export const DEPT_TO_SLUG: Record<Department, string> = {
  "Fire Department": "fire",
  "Sewerage & Drainage": "sewerage-drainage",
  "Water Supply": "water-supply",
  "Water Drainage": "water-drainage",
  "Roads & Infrastructure": "roads-infrastructure",
  "Electrical & Traffic Signals": "electrical-signals",
  "Solid Waste & Sanitation": "solid-waste",
  "Traffic Control": "traffic-control",
};

export const DEPT_CODE_PREFIX: Record<Department, string> = {
  "Fire Department": "FIRE",
  "Sewerage & Drainage": "SEWER",
  "Water Supply": "WATER",
  "Water Drainage": "DRAIN",
  "Roads & Infrastructure": "ROADS",
  "Electrical & Traffic Signals": "ELEC",
  "Solid Waste & Sanitation": "SAN",
  "Traffic Control": "TRAFFIC",
};

export const DEPT_ADMIN_EMAIL: Record<Department, string> = {
  "Fire Department": "dept.fire@civic.gov",
  "Sewerage & Drainage": "dept.sewerage@civic.gov",
  "Water Supply": "dept.water@civic.gov",
  "Water Drainage": "dept.drainage@civic.gov",
  "Roads & Infrastructure": "dept.roads@civic.gov",
  "Electrical & Traffic Signals": "dept.electrical@civic.gov",
  "Solid Waste & Sanitation": "dept.sanitation@civic.gov",
  "Traffic Control": "dept.traffic@civic.gov",
};
