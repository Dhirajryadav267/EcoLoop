import { lazy } from "react";

// Heavier pages (maps, charts, long forms) load on demand. Each module is
// imported once; prefetchPages() warms them in the background after sign-in
// so moving between pages is instant.
const load0 = () => import("@/pages/app/AccountPage");
const load1 = () => import("@/pages/app/AdminPage");
const load2 = () => import("@/pages/app/AdminVerificationsPage");
const load3 = () => import("@/pages/app/OnboardingPage");
const load4 = () => import("@/pages/food/DiscoverPage");
const load5 = () => import("@/pages/food/DonationDetailPage");
const load6 = () => import("@/pages/food/DonationEditorPage");
const load7 = () => import("@/pages/ewaste/NewEwasteRequestPage");
const load8 = () => import("@/pages/ewaste/EwasteRequestPages");
const load9 = () => import("@/pages/app/HistoryPage");
const load10 = () => import("@/pages/app/ReviewsPage");

export const AccountPage = lazy(() => load0().then((m) => ({ default: m.AccountPage })));
export const AdminPage = lazy(() => load1().then((m) => ({ default: m.AdminPage })));
export const AdminVerificationsPage = lazy(() => load2().then((m) => ({ default: m.AdminVerificationsPage })));
export const OnboardingPage = lazy(() => load3().then((m) => ({ default: m.OnboardingPage })));
export const DiscoverPage = lazy(() => load4().then((m) => ({ default: m.DiscoverPage })));
export const DonationDetailPage = lazy(() => load5().then((m) => ({ default: m.DonationDetailPage })));
export const DonationEditorPage = lazy(() => load6().then((m) => ({ default: m.DonationEditorPage })));
export const NewEwasteRequestPage = lazy(() => load7().then((m) => ({ default: m.NewEwasteRequestPage })));
export const EwasteRequestDetailPage = lazy(() => load8().then((m) => ({ default: m.EwasteRequestDetailPage })));
export const MyEwasteRequestsPage = lazy(() => load8().then((m) => ({ default: m.MyEwasteRequestsPage })));
export const HistoryPage = lazy(() => load9().then((m) => ({ default: m.HistoryPage })));
export const ReviewsPage = lazy(() => load10().then((m) => ({ default: m.ReviewsPage })));
export const RecyclerRequestsPage = lazy(() => load8().then((m) => ({ default: m.RecyclerRequestsPage })));

let started = false;
export function prefetchPages(): void {
  if (started) return;
  started = true;
  const run = () => {
    for (const load of [load0, load1, load2, load3, load4, load5, load6, load7, load8, load9, load10]) void load().catch(() => undefined);
  };
  if (typeof window !== "undefined" && "requestIdleCallback" in window) window.requestIdleCallback(run, { timeout: 3000 });
  else setTimeout(run, 1500);
}
