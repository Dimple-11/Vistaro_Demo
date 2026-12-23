import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "./lib/auth";
import { ThemeProvider } from "./lib/theme";
import { LoginPage } from "./features/auth/LoginPage";
import { SignupPage } from "./features/auth/SignupPage";
import { OnboardingPage } from "./features/onboarding/OnboardingPage";
import { OrbitDashboardPage } from "./features/orbit/OrbitDashboardPage";
import { SettingsPage } from "./features/settings/SettingsPage";
import { SentinelPage } from "./features/sentinel/SentinelPage";
import { MemoryPage } from "./features/memory/MemoryPage";
import { ProductOverviewPage } from "./features/products/ProductOverviewPage";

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
      <Route path="/login" element={<LoginPage />} />
      <Route path="/signup" element={<SignupPage />} />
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
        path="/app/lens"
        element={
          <ProtectedRoute>
            <ProductOverviewPage productKey="lens" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/dream"
        element={
          <ProtectedRoute>
            <ProductOverviewPage productKey="dream" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/leads"
        element={
          <ProtectedRoute>
            <ProductOverviewPage productKey="lead_master" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/store"
        element={
          <ProtectedRoute>
            <ProductOverviewPage productKey="store_manager" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/app/engagement"
        element={
          <ProtectedRoute>
            <ProductOverviewPage productKey="engagement" />
          </ProtectedRoute>
        }
      />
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
        path="/app/settings"
        element={
          <ProtectedRoute>
            <SettingsPage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/app/orbit" replace />} />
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
