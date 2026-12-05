import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import { ScrollToHash } from "@/app/ScrollToHash";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { RedirectIfAuthenticated, RequireAuth } from "@/features/auth/RequireAuth";
import { PublicLayout } from "@/layouts/PublicLayout";
import { AccountPage } from "@/pages/app/AccountPage";
import { AdminPage } from "@/pages/app/AdminPage";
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
import { VerifyEmailPage } from "@/pages/auth/VerifyEmailPage";
import { NotificationsPage } from "@/features/notifications/Notifications";
import { LandingPage } from "@/pages/LandingPage";
import { DiscoverPage } from "@/pages/food/DiscoverPage";
import { DonationDetailPage } from "@/pages/food/DonationDetailPage";
import { DonationEditorPage } from "@/pages/food/DonationEditorPage";
import { MyDonationsPage } from "@/pages/food/MyDonationsPage";
import { MyPickupsPage, NgoRequestsPage } from "@/pages/food/NgoAndPickupPages";
import { EwasteRequestDetailPage, MyEwasteRequestsPage, RecyclerRequestsPage } from "@/pages/ewaste/EwasteRequestPages";
import { NewEwasteRequestPage } from "@/pages/ewaste/NewEwasteRequestPage";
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
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route path="notifications" element={<RequireAuth><NotificationsPage /></RequireAuth>} />

        <Route path="set-password" element={<RequireAuth allowPending="password"><SetPasswordPage /></RequireAuth>} />
        <Route path="onboarding" element={<RequireAuth allowPending="onboarding"><OnboardingPage /></RequireAuth>} />
        <Route path="dashboard" element={<RequireAuth><DashboardPage /></RequireAuth>} />
        <Route path="account" element={<RequireAuth><AccountPage /></RequireAuth>} />
        <Route path="food/donations" element={<RequireAuth role="food_donor"><MyDonationsPage /></RequireAuth>} />
        <Route path="food/donations/new" element={<RequireAuth role="food_donor"><DonationEditorPage /></RequireAuth>} />
        <Route path="food/donations/:id/edit" element={<RequireAuth role="food_donor"><DonationEditorPage /></RequireAuth>} />
        <Route path="food/donations/:id" element={<RequireAuth><DonationDetailPage /></RequireAuth>} />
        <Route path="food/discover" element={<RequireAuth role="ngo"><DiscoverPage /></RequireAuth>} />
        <Route path="food/requests" element={<RequireAuth role="ngo"><NgoRequestsPage /></RequireAuth>} />
        <Route path="ewaste/requests" element={<RequireAuth role="citizen"><MyEwasteRequestsPage /></RequireAuth>} />
        <Route path="ewaste/requests/new" element={<RequireAuth role="citizen"><NewEwasteRequestPage /></RequireAuth>} />
        <Route path="ewaste/requests/:id" element={<RequireAuth><EwasteRequestDetailPage /></RequireAuth>} />
        <Route path="ewaste/recycler" element={<RequireAuth role="recycler"><RecyclerRequestsPage /></RequireAuth>} />
        <Route path="pickups" element={<RequireAuth><MyPickupsPage /></RequireAuth>} />
        <Route path="admin" element={<RequireAuth role="admin"><AdminPage /></RequireAuth>} />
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
