import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import { ScrollToHash } from "@/app/ScrollToHash";
import { AuthProvider } from "@/features/auth/AuthProvider";
import { FullPageSpinner, RedirectIfAuthenticated, RequireAuth } from "@/features/auth/RequireAuth";
import { AppLayout } from "@/layouts/AppLayout";
import { ApiDocsPage } from "@/pages/app/ApiDocsPage";
import { PublicLayout } from "@/layouts/PublicLayout";
import { DashboardPage } from "@/pages/app/DashboardPage";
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
import { EwastePage, FoodRescuePage } from "@/pages/InfoPages";
import { LandingPage } from "@/pages/LandingPage";
import { MyDonationsPage } from "@/pages/food/MyDonationsPage";
import { MyPickupsPage, NgoRequestsPage } from "@/pages/food/NgoAndPickupPages";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { StatusPage } from "@/pages/StatusPage";

// Heavier pages (maps, charts, long forms) load on demand.
const AccountPage = lazy(() => import("@/pages/app/AccountPage").then((m) => ({ default: m.AccountPage })));
const AdminPage = lazy(() => import("@/pages/app/AdminPage").then((m) => ({ default: m.AdminPage })));
const AdminVerificationsPage = lazy(() => import("@/pages/app/AdminVerificationsPage").then((m) => ({ default: m.AdminVerificationsPage })));
const OnboardingPage = lazy(() => import("@/pages/app/OnboardingPage").then((m) => ({ default: m.OnboardingPage })));
const DiscoverPage = lazy(() => import("@/pages/food/DiscoverPage").then((m) => ({ default: m.DiscoverPage })));
const DonationDetailPage = lazy(() => import("@/pages/food/DonationDetailPage").then((m) => ({ default: m.DonationDetailPage })));
const DonationEditorPage = lazy(() => import("@/pages/food/DonationEditorPage").then((m) => ({ default: m.DonationEditorPage })));
const NewEwasteRequestPage = lazy(() => import("@/pages/ewaste/NewEwasteRequestPage").then((m) => ({ default: m.NewEwasteRequestPage })));
const EwasteRequestDetailPage = lazy(() => import("@/pages/ewaste/EwasteRequestPages").then((m) => ({ default: m.EwasteRequestDetailPage })));
const MyEwasteRequestsPage = lazy(() => import("@/pages/ewaste/EwasteRequestPages").then((m) => ({ default: m.MyEwasteRequestsPage })));
const RecyclerRequestsPage = lazy(() => import("@/pages/ewaste/EwasteRequestPages").then((m) => ({ default: m.RecyclerRequestsPage })));

export function AppRoutes() {
  return (
    <Suspense fallback={<FullPageSpinner />}>
    <Routes>
      {/* Public website */}
      <Route element={<PublicLayout />}>
        <Route index element={<LandingPage />} />
        <Route path="food-rescue" element={<FoodRescuePage />} />
        <Route path="e-waste" element={<EwastePage />} />
        <Route path="login" element={<RedirectIfAuthenticated><LoginPage /></RedirectIfAuthenticated>} />
        <Route path="register" element={<RedirectIfAuthenticated><RegisterPage /></RedirectIfAuthenticated>} />
        <Route path="forgot-password" element={<ForgotPasswordPage />} />
        <Route path="reset-password" element={<ResetPasswordPage />} />
        <Route path="auth/callback" element={<AuthCallbackPage />} />
        <Route path="verify-email" element={<VerifyEmailPage />} />
        <Route path="set-password" element={<RequireAuth allowPending="password"><SetPasswordPage /></RequireAuth>} />
        <Route path="onboarding" element={<RequireAuth allowPending="onboarding"><OnboardingPage /></RequireAuth>} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>

      {/* Signed-in app */}
      <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="account" element={<AccountPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="food/donations" element={<RequireAuth role="food_donor"><MyDonationsPage /></RequireAuth>} />
        <Route path="food/donations/new" element={<RequireAuth role="food_donor"><DonationEditorPage /></RequireAuth>} />
        <Route path="food/donations/:id/edit" element={<RequireAuth role="food_donor"><DonationEditorPage /></RequireAuth>} />
        <Route path="food/donations/:id" element={<DonationDetailPage />} />
        <Route path="food/discover" element={<RequireAuth role="ngo"><DiscoverPage /></RequireAuth>} />
        <Route path="food/requests" element={<RequireAuth role="ngo"><NgoRequestsPage /></RequireAuth>} />
        <Route path="ewaste/requests" element={<RequireAuth role="citizen"><MyEwasteRequestsPage /></RequireAuth>} />
        <Route path="ewaste/requests/new" element={<RequireAuth role="citizen"><NewEwasteRequestPage /></RequireAuth>} />
        <Route path="ewaste/requests/:id" element={<EwasteRequestDetailPage />} />
        <Route path="ewaste/recycler" element={<RequireAuth role="recycler"><RecyclerRequestsPage /></RequireAuth>} />
        <Route path="pickups" element={<MyPickupsPage />} />
        <Route path="admin" element={<RequireAuth role="admin"><AdminPage /></RequireAuth>} />
        <Route path="admin/verifications" element={<RequireAuth role="admin"><AdminVerificationsPage /></RequireAuth>} />
        <Route path="status" element={<RequireAuth role="admin"><StatusPage /></RequireAuth>} />
        <Route path="admin/api-docs" element={<RequireAuth role="admin"><ApiDocsPage /></RequireAuth>} />
      </Route>
    </Routes>
    </Suspense>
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
