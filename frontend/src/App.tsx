import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigate, RouterProvider, createBrowserRouter } from "react-router-dom";
import { Toaster } from "./components/ui/toast";
import { TooltipProvider } from "./components/ui/misc";
import { MyTasksPage, NotificationsPage, TaskDetailPage } from "./features/associate/pages";
import { LoginPage } from "./features/auth/LoginPage";
import { DashboardPage } from "./features/dashboard/DashboardPage";
import { DemoConsolePage } from "./features/demo/DemoConsolePage";
import { NotFoundPage, PlaybooksPage } from "./features/misc/pages";
import { InboundPage, InventoryPage, StaffPage, TasksPage } from "./features/ops/pages";
import { ProposalReviewPage } from "./features/proposals/ProposalReviewPage";
import { BlockersQueue } from "./features/queues/pages";
import { SituationDetailPage } from "./features/situations/SituationDetailPage";
import { SituationListPage } from "./features/situations/SituationListPage";
import { AssociateShell } from "./layouts/AssociateShell";
import { LeadShell } from "./layouts/LeadShell";
import { ApiError } from "./lib/api/client";
import { qk, useSession } from "./lib/api/queries";
import { FullPageLoader, RequireRole, homeFor } from "./lib/auth";

const queryClient: QueryClient = new QueryClient({
  // A 401 from any call means the session is gone: flip to "signed out" so route guards send the user to /login.
  queryCache: new QueryCache({
    onError: (err, query) => {
      if (err instanceof ApiError && err.status === 401 && query.queryKey[0] !== qk.session[0]) queryClient.setQueryData(qk.session, null);
    },
  }),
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
  { path: "/demo", element: <Navigate to="/lead/console" replace /> },
  { path: "/presenter", element: <Navigate to="/lead/console" replace /> },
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
          { path: "approvals", element: <Navigate to="/lead/situations" replace /> },
          { path: "needs-info", element: <Navigate to="/lead/situations" replace /> },
          { path: "monitoring", element: <Navigate to="/lead/situations" replace /> },
          { path: "executed", element: <Navigate to="/lead/dashboard" replace /> },
          { path: "blockers", element: <BlockersQueue /> },
          { path: "replanning", element: <Navigate to="/lead/situations" replace /> },
          { path: "tasks", element: <TasksPage /> },
          { path: "staff", element: <StaffPage /> },
          { path: "inbound", element: <InboundPage /> },
          { path: "inventory", element: <InventoryPage /> },
          { path: "rules", element: <Navigate to="/lead/dashboard" replace /> },
          { path: "audit", element: <Navigate to="/lead/dashboard" replace /> },
          { path: "playbooks", element: <PlaybooksPage /> },
          { path: "insights", element: <Navigate to="/lead/dashboard" replace /> },
          { path: "demo", element: <Navigate to="/lead/console" replace /> },
          { path: "demo-console", element: <Navigate to="/lead/console" replace /> },
          { path: "presenter", element: <Navigate to="/lead/console" replace /> },
          { path: "console", element: <DemoConsolePage /> },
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
          { path: "report", element: <Navigate to="/associate/tasks" replace /> },
          { path: "info", element: <Navigate to="/associate/tasks" replace /> },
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
