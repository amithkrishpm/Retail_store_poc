import { useQueryClient } from "@tanstack/react-query";
import { Navigate, Outlet, useLocation } from "react-router-dom";
import { api, clearTabAuthenticated, markTabAuthenticated, setMockSessionToken } from "./api/client";
import { useSession } from "./api/queries";
import type { AppRole, Session } from "./api/types";

export function homeFor(role: AppRole) {
  return role === "lead" ? "/lead/dashboard" : "/associate/tasks";
}

/** Safe redirect target after login (?next= or location state). */
export function postLoginPath(role: AppRole, next: string | null | undefined): string {
  if (!next || !next.startsWith("/") || next.startsWith("//")) return homeFor(role);
  if (role === "lead" && !next.startsWith("/lead")) return homeFor(role);
  if (role === "associate" && !next.startsWith("/associate")) return homeFor(role);
  return next;
}

export const PRESENTER_CONSOLE_PATH = "/lead/console";

export async function login(email: string, password: string): Promise<Session> {
  const res = await api<{ token?: string; session?: Session } & Partial<Session>>("/auth/login", {
    method: "POST",
    body: { email, password },
  });
  if (res.token) setMockSessionToken(res.token);
  markTabAuthenticated();
  return (res.session ?? res) as Session;
}

export function useLogout() {
  const qc = useQueryClient();
  return async () => {
    try {
      await api<void>("/auth/logout", { method: "POST" });
    } finally {
      setMockSessionToken(null);
      clearTabAuthenticated();
      qc.clear();
      window.location.assign("/login");
    }
  };
}

export function useSessionValue(): Session {
  const { data } = useSession();
  if (!data) throw new Error("useSessionValue used outside an authenticated route");
  return data;
}

/** Route guard: unauthenticated -> /login; wrong role -> that role's home. */
export function RequireRole({ role }: { role: AppRole }) {
  const { data, isLoading } = useSession();
  const loc = useLocation();
  if (isLoading) return <FullPageLoader />;
  if (!data) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (data.role !== role) return <Navigate to={homeFor(data.role)} replace />;
  return <Outlet />;
}

export function FullPageLoader() {
  return (
    <div className="grid min-h-dvh place-items-center bg-canvas" role="status" aria-label="Loading">
      <div className="flex flex-col items-center gap-4">
        <img src="/brand/g10x-mark.svg" alt="" className="size-12 animate-pulse" />
        <div className="h-1 w-32 overflow-hidden rounded-chip bg-sand-deep">
          <div className="h-full w-1/3 animate-[pulse_1.2s_ease-in-out_infinite] rounded-chip bg-gradient-orange-red" />
        </div>
      </div>
    </div>
  );
}
