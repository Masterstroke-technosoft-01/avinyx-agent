"use client";

import React, { createContext, useContext, useState, useEffect, useCallback, useMemo, useRef } from "react";
import { usePathname } from "next/navigation";
import {
  CivicCase,
  User,
  Employee,
  Department,
  UserRole,
  CaseStatus,
  CasePriority,
  AppNotification,
  CaseRemark,
  CaseFeedback,
  AuditLogEntry,
  ToastNotification,
} from "../types";
import {
  INITIAL_CASES,
  INITIAL_USERS,
  EMPLOYEES,
  INITIAL_NOTIFICATIONS,
  DEPARTMENTS,
  INITIAL_AUDIT_LOGS,
} from "../data/mockData";

interface CreateCaseInput {
  title: string;
  description: string;
  department: Department;
  address: string;
  ward: string;
  lat?: number;
  lng?: number;
  priority?: CasePriority;
  images: string[];
  videos?: string[];
  file?: File | null;
}

export interface RegisterWorkerInput {
  fullName: string;
  email: string;
  password: string;
  phone?: string;
  department: Department;
  employeeCode: string;
  designation: string;
}

function mapBackendWorkerToEmployee(w: any): Employee {
  const statusNorm = w.status === "busy" ? "busy" : w.status === "on_leave" ? "on_leave" : "active";
  return {
    id: String(w.id),
    employeeCode: w.employee_code || undefined,
    name: w.full_name || "Department Officer",
    email: w.email || `${(w.employee_code || "worker").toLowerCase()}@civic.gov`,
    phone: w.phone_number || "+91 98000 00000",
    department: (w.department_name as Department) || "Roads & Infrastructure",
    designation: w.designation || "Field Officer",
    assignedCasesCount: w.active_cases_count ?? 0,
    status: statusNorm,
  };
}

export function mapBackendCaseToCivicCase(b: any): CivicCase {
  const images = (b.attachments || []).map((att: any) => {
    const u = att.file_url || "";
    return u.startsWith("http") ? u : `/${u}`;
  });
  if (images.length === 0) {
    images.push("https://images.unsplash.com/photo-1515162816999-a0c47dc192f7?auto=format&fit=crop&q=80&w=600");
  }

  const priorityNum = b.priority || b.ai_severity || 5;
  let priorityStr: CasePriority = "Medium";
  if (priorityNum >= 9) priorityStr = "Emergency";
  else if (priorityNum >= 7) priorityStr = "High";
  else if (priorityNum <= 4) priorityStr = "Low";

  let statusStr: CaseStatus = "Pending";
  if (b.status === "requires_dispatch" || b.status === "in_progress") statusStr = "In Progress";
  else if (b.status === "closed" || b.status === "Resolved") statusStr = "Resolved";
  else if (b.status === "duplicate" || b.status === "Rejected") statusStr = "Rejected";

  return {
    id: String(b.id),
    title: b.title || "Civic Grievance",
    description: b.description || "Grievance details",
    department: (b.assigned_department as Department) || "Roads & Infrastructure",
    citizenId: String(b.citizen_id || "citizen"),
    citizenName: "Citizen User",
    citizenEmail: "citizen@city.gov",
    location: {
      address: b.ward || "Ward not given",
      ward: b.ward || "Ward 12 - Kothrud / Karve Road",
      lat: b.latitude ?? 18.5204,
      lng: b.longitude ?? 73.8567,
    },
    status: statusStr,
    priority: priorityStr,
    createdAt: b.created_at || new Date().toISOString(),
    dueDate: new Date(Date.now() + 3 * 24 * 60 * 60 * 1000).toISOString(),
    images: images,
    boundingBoxes: b.bounding_boxes,
    aiConfidence: b.ai_confidence,
    remarks: [
      {
        id: `rem-${Date.now()}`,
        authorName: "AI Autonomous Dispatcher",
        authorRole: "System Agent",
        text: `Automated assessment: Intent [${b.ai_intent || "unclassified"}], Severity [${b.ai_severity || 5}/10].`,
        timestamp: b.created_at || new Date().toISOString(),
      }
    ],
    aiAnalysis: {
      detectedCategory: b.ai_intent || "Civic Hazard",
      confidence: 0.94,
      suggestedPriority: priorityStr,
      detectedHazards: [b.ai_intent || "civic_issue"].filter(Boolean),
      estimatedResolutionDays: priorityStr === "Emergency" ? 1 : 3,
    }
  };
}

interface AppContextType {
  currentUser: User | null;
  isAuthReady: boolean;
  users: User[];
  cases: CivicCase[];
  employees: Employee[];
  notifications: AppNotification[];
  departments: Department[];
  activeView: string;
  setActiveView: (view: string) => void;
  selectedCase: CivicCase | null;
  setSelectedCase: (c: CivicCase | null) => void;
  isAuthModalOpen: boolean;
  setIsAuthModalOpen: (open: boolean) => void;
  isNewCaseModalOpen: boolean;
  setIsNewCaseModalOpen: (open: boolean) => void;
  authModalMode: "login" | "register" | "forgot" | "reset";
  setAuthModalMode: (mode: "login" | "register" | "forgot" | "reset") => void;

  // Auth Operations
  login: (email: string, password?: string, role?: UserRole) => boolean;
  authenticateUser: (
    email: string,
    password: string,
    role?: UserRole
  ) => Promise<{ ok: boolean; user?: User; error?: string }>;
  registerCitizen: (name: string, email: string, password?: string, phone?: string) => boolean;
  registerCitizenAccount: (
    name: string,
    email: string,
    password: string,
    phone?: string
  ) => Promise<{ ok: boolean; user?: User; error?: string }>;
  logout: () => void;
  switchDemoRole: (role: UserRole, department?: Department) => void;
  forgotPassword: (email: string) => boolean;
  resetPassword: (email: string, otp: string, newPass: string) => boolean;

  // Case Operations
  createCase: (input: CreateCaseInput) => CivicCase;
  addBackendCase: (backendData: any) => CivicCase;
  addCivicCase: (caseObj: CivicCase) => void;
  updateCaseStatus: (
    caseId: string,
    status: CaseStatus,
    remarkText?: string,
    resolutionImage?: string
  ) => void;
  assignCase: (caseId: string, department: Department, employeeId?: string) => void;
  deleteCase: (caseId: string) => void;
  reopenCase: (caseId: string, reason: string) => void;
  submitFeedback: (caseId: string, rating: number, comment: string) => void;
  addRemark: (caseId: string, text: string, attachmentUrl?: string) => void;

  // User & Worker Management
  createUser: (user: Omit<User, "id" | "createdAt">) => void;
  deleteUser: (userId: string) => void;
  registerWorker: (input: RegisterWorkerInput) => Promise<{ ok: boolean; message: string }>;

  // Audit Logs & Bulk Operations
  auditLogs: AuditLogEntry[];
  toasts: ToastNotification[];
  addToast: (title: string, message: string, type?: ToastNotification["type"]) => void;
  removeToast: (id: string) => void;
  bulkUpdateStatus: (caseIds: string[], status: CaseStatus, remarkText?: string) => void;
  exportCasesReport: (format?: "csv" | "json") => void;
  isAuditModalOpen: boolean;
  setIsAuditModalOpen: (open: boolean) => void;

  // Notifications
  markNotificationRead: (id: string) => void;
  markAllNotificationsRead: () => void;
  unreadNotificationsCount: number;
}

const AppContext = createContext<AppContextType | undefined>(undefined);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  // Load initial states with localStorage persistence if in browser
  const [currentUser, setCurrentUser] = useState<User | null>(null);
  const [isAuthReady, setIsAuthReady] = useState(false);
  const currentUserRef = useRef<User | null>(null);
  currentUserRef.current = currentUser;
  const [users, setUsers] = useState<User[]>(INITIAL_USERS);
  const [cases, setCases] = useState<CivicCase[]>(INITIAL_CASES);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>(INITIAL_AUDIT_LOGS);
  const [toasts, setToasts] = useState<ToastNotification[]>([]);
  const [isAuditModalOpen, setIsAuditModalOpen] = useState(false);
  const [employees, setEmployees] = useState<Employee[]>(EMPLOYEES);
  const [notifications, setNotifications] = useState<AppNotification[]>(INITIAL_NOTIFICATIONS);
  const [activeView, setActiveView] = useState<string>("dashboard");
  const [selectedCase, setSelectedCase] = useState<CivicCase | null>(null);

  // Auth & Creation Modal States
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [isNewCaseModalOpen, setIsNewCaseModalOpen] = useState(false);
  const [authModalMode, setAuthModalMode] = useState<"login" | "register" | "forgot" | "reset">("login");

  const pathname = usePathname();

  const syncBackendCases = useCallback(async () => {
    try {
      const user = currentUserRef.current;
      const token = typeof window !== "undefined" ? localStorage.getItem("civic_access_token") : null;
      const useScopedEndpoint = Boolean(
        token && (user?.role === "super_admin" || user?.role === "dept_admin")
      );
      const endpoint = useScopedEndpoint ? "/api/backend/cases/" : "/api/backend/cases/feed/public";
      const res = await fetch(
        endpoint,
        useScopedEndpoint && token ? { headers: { Authorization: `Bearer ${token}` } } : undefined
      );

      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data)) {
          let liveCases = data.map(mapBackendCaseToCivicCase);
          if (user?.role === "dept_admin" && user.department) {
            liveCases = liveCases.filter((c) => c.department === user.department);
          }
          setCases((prev) => {
            const prevById = new Map(prev.map((c) => [c.id, c]));
            const mergedLive = liveCases.map((live) => {
              const old = prevById.get(live.id);
              if (!old) return live;
              return {
                ...live,
                assignedEmployee: old.assignedEmployee ?? live.assignedEmployee,
                assignedEmployeeName: old.assignedEmployeeName ?? live.assignedEmployeeName,
                feedback: old.feedback ?? live.feedback,
                remarks: old.remarks.length > live.remarks.length ? old.remarks : live.remarks,
              };
            });
            const liveIds = new Set(mergedLive.map((c) => c.id));
            const nonDuplicatePrev = prev.filter((c) => !liveIds.has(c.id));
            return [...mergedLive, ...nonDuplicatePrev];
          });
        }
      }
    } catch {
      // FastAPI backend on port 8001 is offline; local storage & mock state is seamlessly active
    }
  }, []);

  // Load from localStorage and sync live persistent cases from backend API
  useEffect(() => {
    try {
      const savedUser = localStorage.getItem("civic_current_user");
      const savedCases = localStorage.getItem("civic_cases");
      const savedUsers = localStorage.getItem("civic_users");
      const savedNotifs = localStorage.getItem("civic_notifications");

      if (savedUser) {
        const user = JSON.parse(savedUser);
        // A sign-in saved by another version of the app can lack the name
        if (user?.email) setCurrentUser({ ...user, name: user.name || user.email.split("@")[0] });
      }
      if (savedCases) setCases(JSON.parse(savedCases));
      if (savedUsers) setUsers(JSON.parse(savedUsers));
      if (savedNotifs) setNotifications(JSON.parse(savedNotifs));
    } catch (e) {
      console.warn("Could not load from localStorage:", e);
    } finally {
      setIsAuthReady(true);
    }

    async function syncBackendWorkers() {
      try {
        const res = await fetch("/api/backend/auth/workers");
        if (res.ok) {
          const data = await res.json();
          if (Array.isArray(data) && data.length > 0) {
            const liveWorkers = data.map(mapBackendWorkerToEmployee);
            setEmployees((prev) => {
              const liveEmails = new Set(liveWorkers.map((w) => w.email.toLowerCase()));
              const liveIds = new Set(liveWorkers.map((w) => w.id));
              const nonDupPrev = prev.filter(
                (e) => !liveIds.has(e.id) && !liveEmails.has(e.email.toLowerCase())
              );
              return [...liveWorkers, ...nonDupPrev];
            });
          }
        }
      } catch {
        // Backend offline; keep local employee roster
      }
    }
    syncBackendCases();
    syncBackendWorkers();
    const intervalId = setInterval(syncBackendCases, 15000);
    window.addEventListener("focus", syncBackendCases);
    return () => {
      clearInterval(intervalId);
      window.removeEventListener("focus", syncBackendCases);
    };
  }, [syncBackendCases]);

  // Refresh live backend cases immediately when navigating or switching authenticated user
  useEffect(() => {
    if (isAuthReady) {
      syncBackendCases();
    }
  }, [pathname, activeView, currentUser?.id, currentUser?.role, currentUser?.department, isAuthReady, syncBackendCases]);

  // Sync back to localStorage only after initial hydration
  useEffect(() => {
    if (!isAuthReady) return;
    try {
      if (currentUser) localStorage.setItem("civic_current_user", JSON.stringify(currentUser));
      else localStorage.removeItem("civic_current_user");
      localStorage.setItem("civic_cases", JSON.stringify(cases));
      localStorage.setItem("civic_users", JSON.stringify(users));
      localStorage.setItem("civic_notifications", JSON.stringify(notifications));
    } catch (e) {
      console.warn("Could not save to localStorage:", e);
    }
  }, [isAuthReady, currentUser, cases, users, notifications]);

  // Auth Functions
  const login = (email: string, password?: string, role?: UserRole): boolean => {
    const found = users.find((u) => u.email.toLowerCase() === email.toLowerCase().trim());
    if (found) {
      const resolvedUser: User = role && found.role !== role ? { ...found, role } : found;
      setCurrentUser(resolvedUser);
      setIsAuthModalOpen(false);
      return true;
    }
    const newUser: User = {
      id: `usr-citizen-${Date.now().toString().slice(-4)}`,
      name: email.split("@")[0],
      email: email.trim(),
      role: role || "citizen",
      phone: "+91 90000 00000",
      createdAt: new Date().toISOString().split("T")[0],
    };
    setUsers((prev) => [newUser, ...prev]);
    setCurrentUser(newUser);
    setIsAuthModalOpen(false);
    return true;
  };

  const authenticateUser = async (
    email: string,
    password: string,
    role?: UserRole
  ): Promise<{ ok: boolean; user?: User; error?: string }> => {
    const cleanEmail = email.trim().toLowerCase();
    if (!cleanEmail || !password) {
      return { ok: false, error: "Please enter both email and password." };
    }

    try {
      const formBody = new URLSearchParams({
        username: cleanEmail,
        password,
      });
      const res = await fetch("/api/backend/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: formBody.toString(),
      });

      if (res.ok) {
        const tokenData = await res.json();
        const token = tokenData?.access_token;
        if (token) {
          localStorage.setItem("civic_access_token", token);
        }

        let backendUser: any = null;
        if (token) {
          const meRes = await fetch("/api/backend/auth/me", {
            headers: { Authorization: `Bearer ${token}` },
          });
          if (meRes.ok) {
            backendUser = await meRes.json();
          }
        }

        const mappedRole: UserRole =
          backendUser?.user_type === "super_admin"
            ? "super_admin"
            : backendUser?.user_type === "department_worker"
            ? "dept_admin"
            : "citizen";

        if (role && mappedRole !== role) {
          localStorage.removeItem("civic_access_token");
          return {
            ok: false,
            error:
              role === "super_admin"
                ? "Super Admin credentials required."
                : role === "dept_admin"
                ? "Valid department credentials required. Citizens cannot log into department consoles."
                : "Please use the Department or Super Admin portal for staff accounts.",
          };
        }

        const authenticatedUser: User = {
          id: String(backendUser?.id || `usr-${Date.now().toString().slice(-6)}`),
          name:
            users.find((u) => u.email.toLowerCase() === cleanEmail)?.name ||
            cleanEmail.split("@")[0],
          email: backendUser?.email || cleanEmail,
          role: mappedRole,
          department: (backendUser?.department_name as Department) || undefined,
          phone: backendUser?.phone_number || "+91 90000 00000",
          createdAt: (backendUser?.created_at || new Date().toISOString()).split("T")[0],
        };

        setUsers((prev) => {
          const others = prev.filter((u) => u.email.toLowerCase() !== cleanEmail);
          return [authenticatedUser, ...others];
        });
        setCurrentUser(authenticatedUser);
        setIsAuthModalOpen(false);
        return { ok: true, user: authenticatedUser };
      }

      const errData = await res.json().catch(() => null);
      return {
        ok: false,
        error: errData?.detail || "Invalid email or password.",
      };
    } catch {
      // Backend offline fallback: allow built-in demo accounts only with exact demo password
      const demoMatch = users.find(
        (u) => u.email.toLowerCase() === cleanEmail && (!role || u.role === role)
      );
      const validDemoPass =
        demoMatch?.role === "citizen"
          ? password === "password123" || password === "citizen123"
          : password === "admin123";
      if (demoMatch && validDemoPass) {
        setCurrentUser(demoMatch);
        setIsAuthModalOpen(false);
        return { ok: true, user: demoMatch };
      }
      return {
        ok: false,
        error: "Unable to reach authentication server or invalid credentials.",
      };
    }
  };

  const registerCitizen = (name: string, email: string, password?: string, phone?: string): boolean => {
    const cleanEmail = email.trim().toLowerCase();
    const existing = users.find((u) => u.email.toLowerCase() === cleanEmail);
    if (existing) return false;

    const newUser: User = {
      id: `usr-citizen-${Date.now().toString().slice(-4)}`,
      name,
      email: cleanEmail,
      role: "citizen",
      phone: phone || "+91 98000 00000",
      createdAt: new Date().toISOString().split("T")[0],
    };
    setUsers((prev) => [newUser, ...prev]);
    setCurrentUser(newUser);
    setIsAuthModalOpen(false);
    return true;
  };

  const registerCitizenAccount = async (
    name: string,
    email: string,
    password: string,
    phone?: string
  ): Promise<{ ok: boolean; user?: User; error?: string }> => {
    const cleanEmail = email.trim().toLowerCase();
    try {
      const res = await fetch("/api/backend/auth/register/citizen", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: cleanEmail,
          password,
          full_name: name.trim(),
          phone_number: phone?.trim() || null,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        return {
          ok: false,
          error: errData?.detail || "Registration failed. This email may already be registered.",
        };
      }

      const createdProfile = await res.json();

      // Obtain bearer token & open backend session
      let token: string | undefined;
      try {
        const loginRes = await fetch("/api/backend/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/x-www-form-urlencoded" },
          body: new URLSearchParams({ username: cleanEmail, password }).toString(),
        });
        if (loginRes.ok) {
          const tok = await loginRes.json();
          token = tok?.access_token;
          if (token) localStorage.setItem("civic_access_token", token);
        }
      } catch {
        // Proceed with registered citizen profile even if session token call fails
      }

      const newUser: User = {
        id: String(createdProfile?.user_id || createdProfile?.id || `usr-citizen-${Date.now().toString().slice(-4)}`),
        name: createdProfile?.full_name || name.trim(),
        email: cleanEmail,
        role: "citizen",
        phone: createdProfile?.phone_number || phone?.trim() || "+91 98000 00000",
        createdAt: (createdProfile?.created_at || new Date().toISOString()).split("T")[0],
      };

      setUsers((prev) => [newUser, ...prev.filter((u) => u.email.toLowerCase() !== cleanEmail)]);
      setCurrentUser(newUser);
      setIsAuthModalOpen(false);
      return { ok: true, user: newUser };
    } catch {
      const existing = users.find((u) => u.email.toLowerCase() === cleanEmail);
      if (existing) {
        return { ok: false, error: "An account with this email already exists." };
      }
      const fallbackUser: User = {
        id: `usr-citizen-${Date.now().toString().slice(-4)}`,
        name: name.trim(),
        email: cleanEmail,
        role: "citizen",
        phone: phone?.trim() || "+91 98000 00000",
        createdAt: new Date().toISOString().split("T")[0],
      };
      setUsers((prev) => [fallbackUser, ...prev]);
      setCurrentUser(fallbackUser);
      setIsAuthModalOpen(false);
      return { ok: true, user: fallbackUser };
    }
  };

  const logout = () => {
    try {
      localStorage.removeItem("civic_access_token");
    } catch {
      // ignore storage errors
    }
    setCurrentUser(null);
    setIsAuthModalOpen(false);
    setAuthModalMode("login");
  };

  const switchDemoRole = (role: UserRole, department?: Department) => {
    if (role === "super_admin") {
      const admin = users.find((u) => u.role === "super_admin") || INITIAL_USERS[0];
      setCurrentUser(admin);
    } else if (role === "dept_admin") {
      const targetDept = department || "Roads & Infrastructure";
      const deptAdmin =
        users.find((u) => u.role === "dept_admin" && u.department === targetDept) ||
        INITIAL_USERS[1];
      setCurrentUser(deptAdmin);
    } else {
      const citizen =
        users.find((u) => u.role === "citizen") ||
        INITIAL_USERS.find((u) => u.role === "citizen") ||
        INITIAL_USERS[INITIAL_USERS.length - 1];
      setCurrentUser(citizen);
    }
    setActiveView("dashboard");
  };

  const forgotPassword = (email: string): boolean => {
    // Simulates sending reset OTP email
    const found = users.some((u) => u.email.toLowerCase() === email.toLowerCase());
    return found;
  };

  const resetPassword = (email: string, otp: string, newPass: string): boolean => {
    // Simulates validating 6-digit OTP
    if (otp.length === 6) {
      return true;
    }
    return false;
  };

  // Case Operations
  const createCase = (input: CreateCaseInput): CivicCase => {
    const newId = `CASE-2026-${Math.floor(1000 + Math.random() * 9000)}`;
    const now = new Date();
    const dueDate = new Date(now.getTime() + 3 * 24 * 60 * 60 * 1000); // 3 days SLA

    // AI Classification Mock
    const priority = input.priority || "Medium";
    const newCase: CivicCase = {
      id: newId,
      title: input.title,
      description: input.description,
      department: input.department,
      citizenId: currentUser?.id || "usr-citizen-1",
      citizenName: currentUser?.name || "Citizen User",
      citizenEmail: currentUser?.email || "citizen@civic.gov",
      citizenPhone: currentUser?.phone || "+91 98000 00000",
      location: {
        address: input.address,
        ward: input.ward,
        lat: input.lat || 18.5204,
        lng: input.lng || 73.8567,
      },
      status: "Pending",
      priority: priority,
      createdAt: now.toISOString(),
      dueDate: dueDate.toISOString(),
      images: input.images.length > 0 ? input.images : [
        "https://images.unsplash.com/photo-1515162816999-a0c47dc192f7?auto=format&fit=crop&q=80&w=600"
      ],
      videos: input.videos || [],
      remarks: [
        {
          id: `rem-${Date.now()}`,
          authorName: "System AI Agent",
          authorRole: "Automated Ingestion",
          text: `Grievance registered and routed to ${input.department}. Automated duplicate check clear.`,
          timestamp: now.toISOString(),
        },
      ],
      aiAnalysis: {
        detectedCategory: `${input.department} Service Request`,
        confidence: 0.94,
        suggestedPriority: priority,
        detectedHazards: ["unresolved_civic_grievance"],
        estimatedResolutionDays: 3,
      },
    };

    setCases((prev) => [newCase, ...prev]);

    // Push notification
    const newNotif: AppNotification = {
      id: `notif-${Date.now()}`,
      title: "Complaint Registered",
      message: `Your grievance #${newId} has been submitted to ${input.department}.`,
      caseId: newId,
      timestamp: "Just now",
      isRead: false,
      type: "info",
    };
    setNotifications((prev) => [newNotif, ...prev]);

    // Live backend dispatch over HTTP (FastAPI multi-spectral vision agent)
    (async () => {
      try {
        const formData = new FormData();
        formData.append("title", input.title);
        formData.append("description", input.description);
        if (input.lat) formData.append("latitude", String(input.lat));
        if (input.lng) formData.append("longitude", String(input.lng));
        if (input.ward) formData.append("ward", input.ward);
        if (input.file) {
          formData.append("file", input.file);
        }

        const res = await fetch("/api/backend/cases", {
          method: "POST",
          body: formData,
        });

        if (res.ok) {
          const backendData = await res.json();
          const liveCase = mapBackendCaseToCivicCase(backendData);
          setCases((prev) => [liveCase, ...prev.filter((c) => c.id !== newCase.id && c.id !== liveCase.id)]);
        }
      } catch {
        // Backend API offline; running in local optimistic mode
      }
    })();

    return newCase;
  };

  const addCivicCase = (caseObj: CivicCase) => {
    setCases((prev) => [caseObj, ...prev.filter((c) => c.id !== caseObj.id)]);
    const newNotif: AppNotification = {
      id: `notif-${Date.now()}`,
      title: "AI Incident Logged",
      message: `Case #${caseObj.id} registered: ${caseObj.title}`,
      caseId: caseObj.id,
      timestamp: "Just now",
      isRead: false,
      type: "info",
    };
    setNotifications((prev) => [newNotif, ...prev]);
  };

  const addBackendCase = (backendData: any): CivicCase => {
    const liveCase = mapBackendCaseToCivicCase(backendData);
    addCivicCase(liveCase);
    return liveCase;
  };

  const updateCaseStatus = (
    caseId: string,
    status: CaseStatus,
    remarkText?: string,
    resolutionImage?: string
  ) => {
    setCases((prev) =>
      prev.map((c) => {
        if (c.id === caseId) {
          const updatedRemarks = [...c.remarks];
          if (remarkText) {
            updatedRemarks.push({
              id: `rem-${Date.now()}`,
              authorName: currentUser?.name || "Department Official",
              authorRole: currentUser?.role === "super_admin" ? "Super Admin" : "Dept Admin",
              text: remarkText,
              timestamp: new Date().toISOString(),
              attachmentUrl: resolutionImage,
            });
          }

          const resolutionImages = c.resolutionImages ? [...c.resolutionImages] : [];
          if (resolutionImage) {
            resolutionImages.push(resolutionImage);
          }

          return {
            ...c,
            status,
            resolvedAt: status === "Resolved" ? new Date().toISOString() : c.resolvedAt,
            remarks: updatedRemarks,
            resolutionImages,
          };
        }
        return c;
      })
    );

    // Dispatch to live backend Active Learning override endpoint
    (async () => {
      try {
        const res = await fetch(`/api/backend/cases/${caseId}/supervisor-override`, {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            status: status,
            supervisor_notes: remarkText || `Status transitioned to ${status}`,
          }),
        });
        if (res.ok) {
          await syncBackendCases();
        }
      } catch (e) {
        // Ignored if offline
      }
    })();

    // Add alert notification
    const updatedCase = cases.find((c) => c.id === caseId);
    if (updatedCase) {
      setNotifications((prev) => [
        {
          id: `notif-${Date.now()}`,
          title: `Case Status: ${status}`,
          message: `Case #${caseId} has been updated to "${status}".`,
          caseId,
          timestamp: "Just now",
          isRead: false,
          type: status === "Resolved" ? "success" : status === "Rejected" ? "warning" : "info",
        },
        ...prev,
      ]);
    }
  };

  const assignCase = (caseId: string, department: Department, employeeId?: string) => {
    const emp = employees.find((e) => e.id === employeeId);
    setCases((prev) =>
      prev.map((c) => {
        if (c.id === caseId) {
          const remarks = [...c.remarks];
          remarks.push({
            id: `rem-${Date.now()}`,
            authorName: currentUser?.name || "Admin",
            authorRole: currentUser?.role || "Admin",
            text: `Case assigned to ${department} ${emp ? `(Field Officer: ${emp.name})` : ""}`,
            timestamp: new Date().toISOString(),
          });
          return {
            ...c,
            department,
            assignedEmployee: emp?.id,
            assignedEmployeeName: emp?.name,
            status: "In Progress",
            remarks,
          };
        }
        return c;
      })
    );

    // Sync assignment to backend and trigger worker email notification
    (async () => {
      try {
        const res = await fetch(`/api/backend/cases/${caseId}/assign`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            department,
            worker_id: employeeId || null,
            worker_email: emp?.email || null,
          }),
        });
        if (res.ok) {
          const data = await res.json();
          const emails: string[] = Array.isArray(data?.notified_emails) ? data.notified_emails : [];
          addToast(
            "Case Assigned",
            emails.length > 0
              ? `Assigned to ${emp?.name || department}. Notification sent to ${emails.join(", ")}.`
              : `Assigned to ${emp?.name || department}.`,
            "success"
          );
          await syncBackendCases();
        }
      } catch {
        // Backend offline or demo-only case ID; local assignment remains active
      }
    })();
  };

  const deleteCase = (caseId: string) => {
    setCases((prev) => prev.filter((c) => c.id !== caseId));
    if (selectedCase?.id === caseId) setSelectedCase(null);
  };

  const reopenCase = (caseId: string, reason: string) => {
    setCases((prev) =>
      prev.map((c) => {
        if (c.id === caseId) {
          const remarks = [...c.remarks];
          remarks.push({
            id: `rem-${Date.now()}`,
            authorName: currentUser?.name || "Citizen",
            authorRole: "Citizen",
            text: `Complaint Reopened by citizen. Reason: ${reason}`,
            timestamp: new Date().toISOString(),
          });
          return {
            ...c,
            status: "In Progress",
            isReopened: true,
            reopenReason: reason,
            remarks,
          };
        }
        return c;
      })
    );
  };

  const submitFeedback = (caseId: string, rating: number, comment: string) => {
    setCases((prev) =>
      prev.map((c) => {
        if (c.id === caseId) {
          return {
            ...c,
            feedback: {
              rating,
              comment,
              timestamp: new Date().toISOString(),
            },
          };
        }
        return c;
      })
    );
  };

  const addRemark = (caseId: string, text: string, attachmentUrl?: string) => {
    setCases((prev) =>
      prev.map((c) => {
        if (c.id === caseId) {
          const remarks = [
            ...c.remarks,
            {
              id: `rem-${Date.now()}`,
              authorName: currentUser?.name || "Official",
              authorRole:
                currentUser?.role === "super_admin"
                  ? "Super Admin"
                  : currentUser?.role === "dept_admin"
                  ? "Dept Admin"
                  : "Citizen",
              text,
              attachmentUrl,
              timestamp: new Date().toISOString(),
            },
          ];
          return { ...c, remarks };
        }
        return c;
      })
    );
  };

  // User Management
  const createUser = (userData: Omit<User, "id" | "createdAt">) => {
    const newUser: User = {
      ...userData,
      id: `usr-${Date.now()}`,
      createdAt: new Date().toISOString().split("T")[0],
    };
    setUsers((prev) => [newUser, ...prev]);
  };

  const deleteUser = (userId: string) => {
    setUsers((prev) => prev.filter((u) => u.id !== userId));
  };

  const registerWorker = async (
    input: RegisterWorkerInput
  ): Promise<{ ok: boolean; message: string }> => {
    const normalizedEmail = input.email.trim().toLowerCase();
    try {
      const res = await fetch("/api/backend/auth/register/worker", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: normalizedEmail,
          password: input.password,
          full_name: input.fullName,
          department_name: input.department,
          employee_code: input.employeeCode,
          designation: input.designation,
          phone_number: input.phone || null,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        const detail = errData?.detail || `Failed to register worker (HTTP ${res.status}).`;
        return { ok: false, message: String(detail) };
      }

      const created = await res.json();
      const newEmp = mapBackendWorkerToEmployee({
        ...created,
        email: created.email || normalizedEmail,
        department_name: created.department_name || input.department,
      });

      setEmployees((prev) => [
        newEmp,
        ...prev.filter((e) => e.id !== newEmp.id && e.email.toLowerCase() !== newEmp.email.toLowerCase()),
      ]);
      addToast("Worker Registered", `${newEmp.name} added to ${input.department}.`, "success");
      return { ok: true, message: `${newEmp.name} (${input.employeeCode}) registered in ${input.department}.` };
    } catch {
      // Offline / local demo fallback
      const dup = employees.some(
        (e) =>
          e.email.toLowerCase() === normalizedEmail ||
          (e.employeeCode && e.employeeCode.toUpperCase() === input.employeeCode.toUpperCase())
      );
      if (dup) {
        return { ok: false, message: "A worker with this email or employee code already exists locally." };
      }
      const fallbackEmp: Employee = {
        id: `emp-${Date.now()}`,
        employeeCode: input.employeeCode,
        name: input.fullName,
        email: normalizedEmail,
        phone: input.phone || "+91 98000 00000",
        department: input.department,
        designation: input.designation,
        assignedCasesCount: 0,
        status: "active",
      };
      setEmployees((prev) => [fallbackEmp, ...prev]);
      addToast("Worker Registered (Local)", `${fallbackEmp.name} added to ${input.department}.`, "success");
      return { ok: true, message: `${fallbackEmp.name} registered locally in ${input.department}.` };
    }
  };

  // Toast System
  const addToast = (title: string, message: string, type: ToastNotification["type"] = "info") => {
    const id = `toast-${Date.now()}-${Math.random()}`;
    const newToast: ToastNotification = { id, title, message, type, timestamp: "Just now" };
    setToasts((prev) => [...prev, newToast]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  };

  const removeToast = (id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  };

  // Bulk Operations
  const bulkUpdateStatus = (caseIds: string[], status: CaseStatus, remarkText?: string) => {
    setCases((prev) =>
      prev.map((c) => {
        if (caseIds.includes(c.id)) {
          const updatedRemarks = [...c.remarks];
          if (remarkText) {
            updatedRemarks.push({
              id: `rem-${Date.now()}-${c.id}`,
              authorName: currentUser?.name || "System Admin",
              authorRole: currentUser?.role === "super_admin" ? "Super Admin" : "Dept Admin",
              text: remarkText,
              timestamp: new Date().toISOString(),
            });
          }
          return {
            ...c,
            status,
            remarks: updatedRemarks,
            resolvedAt: status === "Resolved" ? new Date().toISOString() : c.resolvedAt,
          };
        }
        return c;
      })
    );

    const auditEntry: AuditLogEntry = {
      id: `aud-${Date.now()}`,
      timestamp: new Date().toISOString(),
      action: "BULK_STATUS_UPDATE",
      actorName: currentUser?.name || "Staff",
      actorRole: currentUser?.role || "Admin",
      details: `Bulk shifted ${caseIds.length} tickets to ${status}. Notes: ${remarkText || "None"}`,
      ipAddress: "127.0.0.1",
    };
    setAuditLogs((prev) => [auditEntry, ...prev]);
    addToast("Bulk Update Success", `Updated ${caseIds.length} complaints to ${status}`, "success");
  };

  // Report Export
  const exportCasesReport = (format: "csv" | "json" = "csv") => {
    if (format === "json") {
      const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(cases, null, 2));
      const downloadAnchor = document.createElement("a");
      downloadAnchor.setAttribute("href", dataStr);
      downloadAnchor.setAttribute("download", `civic_cases_export_${new Date().toISOString().split("T")[0]}.json`);
      document.body.appendChild(downloadAnchor);
      downloadAnchor.click();
      downloadAnchor.remove();
      addToast("Export Complete", "Exported cases in JSON format", "info");
      return;
    }

    const headers = ["Case ID", "Title", "Department", "Citizen", "Ward", "Status", "Priority", "Created At"];
    const rows = cases.map((c) => [
      c.id,
      `"${c.title.replace(/"/g, '""')}"`,
      c.department,
      `"${c.citizenName}"`,
      `"${c.location.ward}"`,
      c.status,
      c.priority,
      c.createdAt,
    ]);
    const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows.map((e) => e.join(","))].join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `municipal_cases_report_${new Date().toISOString().split("T")[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    link.remove();
    addToast("Export Complete", "Downloaded Municipal Cases CSV Report", "success");
  };

  // Notifications
  const markNotificationRead = (id: string) => {
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, isRead: true } : n)));
  };

  const markAllNotificationsRead = () => {
    setNotifications((prev) => prev.map((n) => ({ ...n, isRead: true })));
  };

  const visibleCases = useMemo(() => {
    if (!currentUser) return [];
    if (currentUser.role === "super_admin") return cases;
    if (currentUser.role === "dept_admin" && currentUser.department) {
      return cases.filter((c) => c.department === currentUser.department);
    }
    return cases;
  }, [cases, currentUser]);

  const unreadNotificationsCount = notifications.filter((n) => !n.isRead).length;

  return (
    <AppContext.Provider
      value={{
        currentUser,
        isAuthReady,
        users,
        cases: visibleCases,
        employees,
        notifications,
        auditLogs,
        toasts,
        addToast,
        removeToast,
        bulkUpdateStatus,
        exportCasesReport,
        isAuditModalOpen,
        setIsAuditModalOpen,
        departments: DEPARTMENTS,
        activeView,
        setActiveView,
        selectedCase,
        setSelectedCase,
        isAuthModalOpen,
        setIsAuthModalOpen,
        isNewCaseModalOpen,
        setIsNewCaseModalOpen,
        authModalMode,
        setAuthModalMode,
        login,
        authenticateUser,
        registerCitizen,
        registerCitizenAccount,
        logout,
        switchDemoRole,
        forgotPassword,
        resetPassword,
        createCase,
        addBackendCase,
        addCivicCase,
        updateCaseStatus,
        assignCase,
        deleteCase,
        reopenCase,
        submitFeedback,
        addRemark,
        createUser,
        deleteUser,
        registerWorker,
        markNotificationRead,
        markAllNotificationsRead,
        unreadNotificationsCount,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) throw new Error("useApp must be used within an AppProvider");
  return context;
};
