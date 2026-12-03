import { Bell, ClipboardList, LogOut, Megaphone } from "lucide-react";
import { useEffect } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { DemoBar, Logo } from "@/components/domain/brand";
import { OfflineBanner } from "@/components/domain/states";
import { ReconnectingChip, ScenarioClockChip } from "@/components/domain/topbar";
import { CountBadge } from "@/components/ui/chip";
import { toast } from "@/components/ui/toast";
import { AssistantDrawer } from "@/features/assistant/AssistantDrawer";
import { useClockQuery, useNotifications } from "@/lib/api/queries";
import { useLogout, useSessionValue } from "@/lib/auth";
import { initials } from "@/lib/format";
import { onStreamEvent, useEventStream } from "@/lib/stream";
import { cn } from "@/lib/utils";
import { useOnline } from "@/lib/useOnline";

export function AssociateShell() {
  const session = useSessionValue();
  useEventStream(true);
  const { data: clock } = useClockQuery();
  const { data: notes } = useNotifications();
  const logout = useLogout();
  const online = useOnline();
  const unread = (notes ?? []).filter((n) => !n.read).length;

  useEffect(
    () =>
      onStreamEvent((e) => {
        if (e.kind === "plan_published") toast({ tone: "info", title: "Your plan changed", body: "Open My tasks to see what moved." });
      }),
    [],
  );

  const tabs = [
    { to: "/associate/tasks", label: "Tasks", icon: ClipboardList, badge: 0 },
    { to: "/associate/report", label: "Report", icon: Megaphone, badge: 0 },
    { to: "/associate/notifications", label: "Alerts", icon: Bell, badge: unread },
  ];

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[520px] flex-col border-stone bg-canvas min-[521px]:border-x">
      {clock?.demo_mode && <DemoBar />}
      <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-stone bg-white/95 px-3 backdrop-blur">
        <Logo variant="mark" className="h-7" />
        <div className="min-w-0 leading-tight">
          <p className="truncate text-[14px] font-bold text-maroon">{session.display_name}</p>
          <p className="truncate text-[11px] font-semibold text-ink-muted">{session.store_name}</p>
        </div>
        <div className="ml-auto flex items-center gap-1.5">
          <ReconnectingChip />
          <ScenarioClockChip compact />
          <span className="grid size-8 place-items-center rounded-full bg-gradient-red-maroon text-[12px] font-bold text-white" aria-hidden>
            {initials(session.display_name)}
          </span>
          <button type="button" onClick={() => void logout()} className="grid size-12 place-items-center rounded-button text-ink-muted hover:bg-sand-deep" aria-label="Sign out">
            <LogOut className="size-5" />
          </button>
        </div>
      </header>
      {!online && <OfflineBanner />}
      <main className="flex-1 px-4 pb-28 pt-4">
        <Outlet />
      </main>
      <nav aria-label="Associate" className="fixed inset-x-0 bottom-0 z-30 mx-auto flex h-16 max-w-[520px] border-t border-stone bg-white pb-[env(safe-area-inset-bottom)]">
        {tabs.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            className={({ isActive }) =>
              cn("relative flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[12px] font-bold", isActive ? "text-red" : "text-ink-muted")
            }
          >
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute inset-x-6 top-0 h-[3px] rounded-b-chip bg-red" aria-hidden />}
                <span className="relative">
                  <t.icon className="size-6" aria-hidden />
                  {t.badge > 0 && <CountBadge count={t.badge} className="absolute -right-3 -top-1.5" />}
                </span>
                {t.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <AssistantDrawer side="bottom" />
    </div>
  );
}
