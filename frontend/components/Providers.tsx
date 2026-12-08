"use client";

import React from "react";
import { AppProvider } from "../context/AppContext";
import CaseDetailModal from "./CaseDetailModal";
import AuthModal from "./AuthModal";
import NewCaseModal from "./NewCaseModal";
import PwaManager from "./PwaManager";

export default function Providers({ children }: { children: React.ReactNode }) {
  return (
    <AppProvider>
      <PwaManager />
      {children}
      <CaseDetailModal />
      <AuthModal />
      <NewCaseModal />
    </AppProvider>
  );
}
