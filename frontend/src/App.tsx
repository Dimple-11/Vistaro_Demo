import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./lib/auth";
import { ThemeProvider } from "./lib/theme";
import { LoginPage } from "./features/auth/LoginPage";
import { SignupPage } from "./features/auth/SignupPage";
import { OnboardingPage } from "./features/onboarding/OnboardingPage";
import { OrbitDashboardPage } from "./features/orbit/OrbitDashboardPage";
import { GoalDetailPage } from "./features/orbit/GoalDetailPage";
import { SettingsPage } from "./features/settings/SettingsPage";
import { SentinelPage } from "./features/sentinel/SentinelPage";
import { MemoryPage } from "./features/memory/MemoryPage";
import { ClarityPage } from "./features/clarity/ClarityPage";
import { MusePage } from "./features/muse/MusePage";
import { LlmsGeneratorPage } from "./features/muse/LlmsGeneratorPage";
import { LeadMasterPage } from "./features/leads/LeadMasterPage";
import { PublicLeadFormPage } from "./features/leads/PublicLeadFormPage";
import { StoreManagerPage } from "./features/store/StoreManagerPage";
import { PublicStorePage } from "./features/store/PublicStorePage";
import { PulsePage } from "./features/pulse/PulsePage";
import { LandingPage } from "./features/landing/LandingPage";
import { PilotMetricsPage } from "./features/pilot/PilotMetricsPage";
import { VistaroDashboardPage } from "./features/dashboard/VistaroDashboardPage";

const queryClient = new QueryClient();

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        Loading workspace...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/signup" element={<SignupPage />} />
      <Route path="/lead-form/:workspaceSlug" element={<PublicLeadFormPage />} />
      <Route path="/store/:workspaceSlug" element={<PublicStorePage />} />
      <Route path="/llms" element={<LlmsGeneratorPage />} />
      <Route
        path="/app/dashboard"
        element={
          <ProtectedRoute>
            <VistaroDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/onboarding"
        element={
          <ProtectedRoute>
            <OnboardingPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/orbit"
        element={
          <ProtectedRoute>
            <OrbitDashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/orbit/goals/:goalId"
        element={
          <ProtectedRoute>
            <GoalDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/clarity"
        element={
          <ProtectedRoute>
            <ClarityPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/muse"
        element={
          <ProtectedRoute>
            <MusePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/leads"
        element={
          <ProtectedRoute>
            <LeadMasterPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/store"
        element={
          <ProtectedRoute>
            <StoreManagerPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/pulse"
        element={
          <ProtectedRoute>
            <PulsePage />
          </ProtectedRoute>
        }
      />
      <Route path="/app/lens" element={<Navigate to="/app/clarity" replace />} />
      <Route path="/app/dream" element={<Navigate to="/app/muse" replace />} />
      <Route path="/app/engagement" element={<Navigate to="/app/pulse" replace />} />
      <Route
        path="/app/sentinel"
        element={
          <ProtectedRoute>
            <SentinelPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/memory"
        element={
          <ProtectedRoute>
            <MemoryPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/pilot"
        element={
          <ProtectedRoute>
            <PilotMetricsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/settings"
        element={
          <ProtectedRoute>
            <SettingsPage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/app/dashboard" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
