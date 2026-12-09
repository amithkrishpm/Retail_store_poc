import * as DM from "@radix-ui/react-dropdown-menu";
import { Bell, ChevronDown, ClipboardList, LogOut } from "lucide-react";
import { useEffect } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { ApiModeBar } from "@/components/domain/ApiModeBar";
import { ScrollToTop } from "@/components/domain/walkthrough/ScrollToTop";
import { Logo } from "@/components/domain/brand";
import { OfflineBanner } from "@/components/domain/states";
import { ReconnectingChip, StoreTimeChip } from "@/components/domain/topbar";
import { CountBadge } from "@/components/ui/chip";
import { toast } from "@/components/ui/toast";
import { useNotifications } from "@/lib/api/queries";
import { useLogout, useSessionValue } from "@/lib/auth";
import { initials } from "@/lib/format";
import { onStreamEvent, useEventStream } from "@/lib/stream";
import { cn } from "@/lib/utils";
import { useOnline } from "@/lib/useOnline";

export function AssociateShell() {
  const session = useSessionValue();
  useEventStream(true);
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

  const items = [
    { to: "/associate/tasks", label: "My tasks", icon: ClipboardList },
    { to: "/associate/notifications", label: "Alerts", icon: Bell, badge: unread },
  ];

  return (
    <div className="flex min-h-dvh flex-col">
      <ScrollToTop />
      <ApiModeBar />
      <div className="flex flex-1">
        <aside className="sticky top-0 hidden h-dvh w-[72px] shrink-0 flex-col border-r border-stone bg-sand md:flex min-[1100px]:w-[248px]">
          <div className="flex h-16 items-center px-4 min-[1100px]:px-5">
            <Logo variant="mark" className="h-8 min-[1100px]:hidden" />
            <div className="hidden items-center gap-2.5 min-[1100px]:flex">
              <Logo variant="mark" className="h-8" />
              <div className="leading-tight">
                <p className="text-[15px] font-bold text-maroon">Store Operations</p>
                <p className="text-[12px] font-semibold text-ink-muted">{session.store_name}</p>
              </div>
            </div>
          </div>
          <nav aria-label="Associate" className="flex-1 px-3 pb-4">
            <ul className="mt-2 space-y-0.5">
              {items.map((it) => (
                <li key={it.to}>
                  <NavLink
                    to={it.to}
                    className={({ isActive }) =>
                      cn(
                        "relative flex h-11 items-center gap-3 rounded-button px-3 text-[15px] font-semibold transition-colors",
                        isActive ? "bg-white text-maroon shadow-card before:absolute before:inset-y-2 before:left-0 before:w-1 before:rounded-chip before:bg-red" : "text-ink hover:bg-sand-deep",
                      )
                    }
                  >
                    <it.icon className="size-[18px] shrink-0" aria-hidden />
                    <span className="hidden flex-1 min-[1100px]:block">{it.label}</span>
                    {!!it.badge && <CountBadge count={it.badge} className="max-[1099px]:absolute max-[1099px]:right-1 max-[1099px]:top-1" />}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-stone bg-white/95 px-4 backdrop-blur md:px-6">
            <Logo variant="mark" className="h-7 md:hidden" />
            <p className="truncate text-[13px] font-semibold text-ink-muted">
              {session.display_name} · <span className="text-maroon">{session.role_label}</span>
            </p>
            <div className="ml-auto flex items-center gap-2">
              <ReconnectingChip />
              <StoreTimeChip compact />
              <DM.Root>
                <DM.Trigger asChild>
                  <button type="button" className="flex h-11 items-center gap-1 rounded-button px-1.5 hover:bg-sand-deep" aria-label="User menu">
                    <span className="grid size-9 place-items-center rounded-full bg-gradient-red-maroon text-[13px] font-bold text-white">{initials(session.display_name)}</span>
                    <ChevronDown className="size-4 text-ink-muted" />
                  </button>
                </DM.Trigger>
                <DM.Portal>
                  <DM.Content align="end" sideOffset={8} className="z-50 min-w-56 rounded-card border border-stone bg-white p-1.5 shadow-raised">
                    <DM.Item onSelect={() => void logout()} className="flex h-10 cursor-pointer items-center gap-2 rounded-button px-3 text-[14px] font-semibold text-ink outline-none data-[highlighted]:bg-sand">
                      <LogOut className="size-4" /> Sign out
                    </DM.Item>
                  </DM.Content>
                </DM.Portal>
              </DM.Root>
            </div>
          </header>
          {!online && <OfflineBanner />}
          <main className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 md:px-6 lg:px-8">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}