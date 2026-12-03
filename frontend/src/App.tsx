import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigate, RouterProvider, createBrowserRouter } from "react-router-dom";
import { Toaster } from "./components/ui/toast";
import { TooltipProvider } from "./components/ui/misc";
import { MyTasksPage, NotificationsPage, ProvideInfoPage, ReportIssuePage, TaskDetailPage } from "./features/associate/pages";
import { LoginPage } from "./features/auth/LoginPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { DemoConsolePage } from "./features/demo/DemoConsolePage";
import { GalleryPage } from "./features/gallery/GalleryPage";
import { InsightsPage, NotFoundPage, PlaybooksPage } from "./features/misc/pages";
import { AuditPage, InboundPage, InventoryPage, RulesPage, StaffPage, TasksPage } from "./features/ops/pages";
import { ProposalReviewPage } from "./features/proposals/ProposalReviewPage";
import { ApprovalsQueue, BlockersQueue, ExecutedQueue, MonitoringQueue, NeedsInfoQueue, ReplanningQueue } from "./features/queues/pages";
import { SituationDetailPage } from "./features/situations/SituationDetailPage";
import { SituationListPage } from "./features/situations/SituationListPage";
import { AssociateShell } from "./layouts/AssociateShell";
import { LeadShell } from "./layouts/LeadShell";
import { ApiError } from "./lib/api/client";
import { useSession } from "./lib/api/queries";
import { FullPageLoader, RequireRole, homeFor } from "./lib/auth";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 5_000,
      refetchOnWindowFocus: true,
      retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2,
    },
  },
});

function RootRedirect() {
  const { data, isLoading } = useSession();
  if (isLoading) return <FullPageLoader />;
  return <Navigate to={data ? homeFor(data.role) : "/login"} replace />;
}

const router = createBrowserRouter([
  { path: "/", element: <RootRedirect /> },
  { path: "/login", element: <LoginPage /> },
  { path: "/gallery", element: <GalleryPage /> },
  {
    element: <RequireRole role="lead" />,
    children: [
      {
        path: "/lead",
        element: <LeadShell />,
        children: [
          { index: true, element: <Navigate to="dashboard" replace /> },
          { path: "dashboard", element: <DashboardPage /> },
          { path: "situations", element: <SituationListPage /> },
          { path: "situations/:id", element: <SituationDetailPage /> },
          { path: "proposals/:id", element: <ProposalReviewPage /> },
          { path: "approvals", element: <ApprovalsQueue /> },
          { path: "needs-info", element: <NeedsInfoQueue /> },
          { path: "monitoring", element: <MonitoringQueue /> },
          { path: "executed", element: <ExecutedQueue /> },
          { path: "blockers", element: <BlockersQueue /> },
          { path: "replanning", element: <ReplanningQueue /> },
          { path: "tasks", element: <TasksPage /> },
          { path: "staff", element: <StaffPage /> },
          { path: "inbound", element: <InboundPage /> },
          { path: "inventory", element: <InventoryPage /> },
          { path: "rules", element: <RulesPage /> },
          { path: "audit", element: <AuditPage /> },
          { path: "playbooks", element: <PlaybooksPage /> },
          { path: "insights", element: <InsightsPage /> },
          { path: "demo", element: <DemoConsolePage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
  {
    element: <RequireRole role="associate" />,
    children: [
      {
        path: "/associate",
        element: <AssociateShell />,
        children: [
          { index: true, element: <Navigate to="tasks" replace /> },
          { path: "tasks", element: <MyTasksPage /> },
          { path: "tasks/:id", element: <TaskDetailPage /> },
          { path: "report", element: <ReportIssuePage /> },
          { path: "info", element: <ProvideInfoPage /> },
          { path: "notifications", element: <NotificationsPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
  { path: "*", element: <NotFoundPage /> },
]);

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <RouterProvider router={router} />
        <Toaster />
      </TooltipProvider>
    </QueryClientProvider>
  );
}
