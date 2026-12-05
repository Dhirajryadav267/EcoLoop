import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import { ScrollToHash } from "@/app/ScrollToHash";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { RedirectIfAuthenticated, RequireAuth } from "@/features/auth/RequireAuth";
import { PublicLayout } from "@/layouts/PublicLayout";
import { AccountPage } from "@/pages/app/AccountPage";
import { AdminVerificationsPage } from "@/pages/app/AdminVerificationsPage";
import { DashboardPage } from "@/pages/app/DashboardPage";
import { OnboardingPage } from "@/pages/app/OnboardingPage";
import { LoginPage } from "@/pages/auth/LoginPage";
import {
  AuthCallbackPage,
  ForgotPasswordPage,
  ResetPasswordPage,
  SetPasswordPage,
} from "@/pages/auth/PasswordPages";
import { RegisterPage } from "@/pages/auth/RegisterPage";
import { LandingPage } from "@/pages/LandingPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { StatusPage } from "@/pages/StatusPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route index element={<LandingPage />} />
        <Route path="status" element={<StatusPage />} />

        <Route path="login" element={<RedirectIfAuthenticated><LoginPage /></RedirectIfAuthenticated>} />
        <Route path="register" element={<RedirectIfAuthenticated><RegisterPage /></RedirectIfAuthenticated>} />
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
        <Route path="auth/callback" element={<AuthCallbackPage />} />

        <Route path="set-password" element={<RequireAuth allowPending="password"><SetPasswordPage /></RequireAuth>} />
        <Route path="onboarding" element={<RequireAuth allowPending="onboarding"><OnboardingPage /></RequireAuth>} />
        <Route path="dashboard" element={<RequireAuth><DashboardPage /></RequireAuth>} />
        <Route path="account" element={<RequireAuth><AccountPage /></RequireAuth>} />
        <Route path="admin/verifications" element={<RequireAuth role="admin"><AdminVerificationsPage /></RequireAuth>} />

        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export function App() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { retry: 1, staleTime: 30_000, refetchOnWindowFocus: false } },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <ScrollToHash />
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
