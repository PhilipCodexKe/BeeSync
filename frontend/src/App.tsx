import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { AdminLayout } from "@/layouts/AdminLayout";
import { LoginPage } from "@/features/auth/LoginPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { UsersPage } from "@/features/iam/UsersPage";
import { SessionsPage } from "@/features/iam/SessionsPage";
import { AuditLogsPage } from "@/features/iam/AuditLogsPage";
import { SecurityPage } from "@/features/settings/SecurityPage";
import { RoutersPage } from "@/features/network/RoutersPage";
import { SelfInstallPage } from "@/features/network/SelfInstallPage";
import { IpPoolsPage } from "@/features/network/IpPoolsPage";
import { BandwidthPage } from "@/features/network/BandwidthPage";
import { RouterBackupsPage } from "@/features/network/RouterBackupsPage";
import { PlansPage } from "@/features/billing/PlansPage";
import { FupPage } from "@/features/billing/FupPage";
import { CustomersPage } from "@/features/billing/CustomersPage";
import { ActivationsPage } from "@/features/billing/ActivationsPage";
import { BlockListPage } from "@/features/billing/BlockListPage";
import { DataUsagePage } from "@/features/billing/DataUsagePage";
import { TransactionsPage } from "@/features/payments/TransactionsPage";
import { StkTracerPage } from "@/features/payments/StkTracerPage";
import { InvoicesPage } from "@/features/payments/InvoicesPage";
import { GatewaySettingsPage } from "@/features/payments/GatewaySettingsPage";
import { HotspotPortalPage } from "@/features/comms/HotspotPortalPage";
import { NotificationsPage } from "@/features/comms/NotificationsPage";
import { VouchersPage } from "@/features/growth/VouchersPage";
import { BindingsPage } from "@/features/growth/BindingsPage";
import { CompensatePage } from "@/features/growth/CompensatePage";
import { LoyaltyPage } from "@/features/growth/LoyaltyPage";
import { DiagnosticsPage } from "@/features/growth/DiagnosticsPage";
import { RecycleBinPage } from "@/features/iam/RecycleBinPage";
import { PosTerminalPage } from "@/features/erp/PosTerminalPage";
import { InventoryPage } from "@/features/erp/InventoryPage";
import { TicketsPage } from "@/features/erp/TicketsPage";
import { AiAssistantPage } from "@/features/erp/AiAssistantPage";
import { ComingSoonPage } from "@/features/common/ComingSoonPage";

const CustomersMapPage = lazy(() => import("@/features/billing/CustomersMapPage"));
const FiberMapPage = lazy(() => import("@/features/erp/FiberMapPage"));
const RouterTopologyPage = lazy(() => import("@/features/network/RouterTopologyPage"));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
    },
  },
});

function ProtectedRoutes() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-400">
        Loading BeeSync workspace...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return <AdminLayout />;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <AuthProvider>
          <BrowserRouter>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route element={<ProtectedRoutes />}>
                <Route path="/" element={<DashboardPage />} />
                <Route path="/iam/users" element={<UsersPage />} />
                <Route path="/iam/sessions" element={<SessionsPage />} />
                <Route path="/iam/audit-logs" element={<AuditLogsPage />} />
                <Route path="/settings/security" element={<SecurityPage />} />

                {/* Step 2 — Network Core (LIVE) */}
                <Route path="/network/routers" element={<RoutersPage />} />
                <Route
                  path="/network/topology"
                  element={
                    <Suspense fallback={<div className="p-8 text-xs text-slate-400">Loading Router Topology Tree...</div>}>
                      <RouterTopologyPage />
                    </Suspense>
                  }
                />
                <Route path="/network/self-install" element={<SelfInstallPage />} />
                <Route path="/network/pools" element={<IpPoolsPage />} />
                <Route path="/network/backups" element={<RouterBackupsPage />} />
                <Route path="/plans/bandwidth" element={<BandwidthPage />} />

                {/* Step 3 — ISP Billing MVP (LIVE) */}
                <Route path="/plans/hotspot" element={<PlansPage key="hotspot" defaultType="hotspot" />} />
                <Route path="/plans/pppoe" element={<PlansPage key="pppoe" defaultType="pppoe" />} />
                <Route path="/plans/static" element={<PlansPage key="static" defaultType="static" />} />
                <Route path="/plans/fup" element={<FupPage />} />
                <Route path="/customers" element={<CustomersPage key="list" />} />
                <Route path="/customers/add" element={<CustomersPage key="add" openAddOnMount />} />
                <Route
                  path="/customers/map"
                  element={
                    <Suspense fallback={<div className="p-8 text-xs text-slate-400">Loading User&apos;s Location Map...</div>}>
                      <CustomersMapPage />
                    </Suspense>
                  }
                />
                <Route path="/activation/recharge" element={<ActivationsPage key="recharge" defaultView="all" />} />
                <Route path="/activation/prepaid" element={<ActivationsPage key="prepaid" defaultView="all" />} />
                <Route path="/activation/online" element={<ActivationsPage key="online" defaultView="online" />} />
                <Route path="/activation/expired" element={<ActivationsPage key="expired" defaultView="expired" />} />
                <Route path="/activation/grace" element={<ActivationsPage key="grace" defaultView="grace" />} />
                <Route path="/activation/blocked" element={<BlockListPage />} />
                <Route path="/data-usage" element={<DataUsagePage />} />

                {/* Step 4 — Payments, Captive Portal & Messaging (LIVE) */}
                <Route path="/transactions/daily" element={<TransactionsPage />} />
                <Route path="/transactions/period" element={<TransactionsPage />} />
                <Route path="/transactions/stk" element={<StkTracerPage />} />
                <Route path="/invoices" element={<InvoicesPage />} />
                <Route path="/settings/gateway" element={<GatewaySettingsPage />} />
                <Route path="/portals/hotspot" element={<HotspotPortalPage />} />
                <Route path="/notifications" element={<NotificationsPage />} />

                {/* Step 5 — Growth, Retention & 1-Click Diagnostics (LIVE) */}
                <Route path="/vouchers" element={<VouchersPage key="all" defaultTab="vouchers" />} />
                <Route path="/vouchers/add" element={<VouchersPage key="add" defaultTab="vouchers" />} />
                <Route path="/vouchers/agents" element={<VouchersPage key="agents" defaultTab="agents" />} />
                <Route path="/bindings" element={<BindingsPage />} />
                <Route path="/activation/compensate" element={<CompensatePage />} />
                <Route path="/loyalty" element={<LoyaltyPage />} />
                <Route path="/diagnostics" element={<DiagnosticsPage />} />
                <Route path="/recycle-bin" element={<RecycleBinPage />} />

                {/* Step 6 — Back-Office ERP, POS, Leads, Tickets, Fiber GIS & BYOK AI (LIVE) */}
                <Route path="/inventory/pos" element={<PosTerminalPage />} />
                <Route path="/inventory/items" element={<InventoryPage key="items" defaultTab="items" />} />
                <Route path="/inventory/expenses" element={<InventoryPage key="expenses" defaultTab="expenses" />} />
                <Route path="/tickets" element={<TicketsPage />} />
                <Route
                  path="/network/fibermap"
                  element={
                    <Suspense fallback={<div className="p-8 text-xs text-slate-400">Loading Fiber Plant GIS Map...</div>}>
                      <FiberMapPage />
                    </Suspense>
                  }
                />
                <Route path="/ai-assistant" element={<AiAssistantPage />} />

                <Route path="*" element={<ComingSoonPage title="Extension Module Ready" step="Optional Add-On" />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </AuthProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
export default App;
