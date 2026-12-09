import * as DM from "@radix-ui/react-dropdown-menu";
import {
  AlertOctagon,
  BookMarked,
  Boxes,
  ChevronDown,
  ClipboardList,
  Inbox,
  LayoutDashboard,
  LogOut,
  ShieldCheck,
  Truck,
  Users,
} from "lucide-react";
import { useEffect } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { ApiModeBar } from "@/components/domain/ApiModeBar";
import { ScrollToTop } from "@/components/domain/walkthrough/ScrollToTop";
import { Logo } from "@/components/domain/brand";
import { FreshnessIndicator, ReconnectingChip, StoreTimeChip } from "@/components/domain/topbar";
import { CountBadge } from "@/components/ui/chip";
import { Tooltip } from "@/components/ui/misc";
import { toast } from "@/components/ui/toast";
import { ChatDock } from "@/features/assistant/ChatDock";
import { useAssistant } from "@/features/assistant/store";
import { useDashboard } from "@/lib/api/queries";
import { PRESENTER_CONSOLE_PATH, useLogout, useSessionValue } from "@/lib/auth";
import { initials } from "@/lib/format";
import { onStreamEvent, useEventStream } from "@/lib/stream";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Inbox;
  badge?: number;
}

export function LeadShell() {
  const session = useSessionValue();
  const navigate = useNavigate();
  useEventStream(true);
  const { data: summary } = useDashboard();
  const logout = useLogout();
  const dockOpen = useAssistant((s) => s.dockOpen);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!session.is_demo_admin) return;
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "d") {
        e.preventDefault();
        void navigate(PRESENTER_CONSOLE_PATH);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navigate, session.is_demo_admin]);

  useEffect(
    () =>
      onStreamEvent((e) => {
        if (e.kind === "proposal_ready") toast({ tone: "info", title: "A plan is ready", body: "Review it on Situations." });
        if (e.kind === "blocker_raised" && e.payload.situation_id) toast({ tone: "warn", title: "Blocker reported", body: "An associate is blocked. See Blockers." });
      }),
    [],
  );

  const items: NavItem[] = [
    { to: "/lead/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { to: "/lead/situations", label: "Situations", icon: AlertOctagon, badge: summary?.pending_decisions },
    { to: "/lead/blockers", label: "Blockers", icon: ShieldCheck, badge: summary?.open_blockers },
    { to: "/lead/tasks", label: "Tasks", icon: ClipboardList },
    { to: "/lead/staff", label: "Staff", icon: Users },
    { to: "/lead/inbound", label: "Inbound", icon: Truck },
    { to: "/lead/inventory", label: "Pickups", icon: Boxes },
    { to: "/lead/playbooks", label: "SOP library", icon: BookMarked },
  ];

  return (
    <div className="flex min-h-dvh flex-col">
      <ScrollToTop />
      <ApiModeBar />
      {/* On wide screens an open chat pushes the page aside so the plan stays readable next to it. */}
      <div className={cn("flex flex-1 transition-[padding] duration-200", dockOpen && "2xl:pr-[420px]")}>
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
          <nav aria-label="Main" className="scrollbar-thin flex-1 overflow-y-auto px-3 pb-4">
            <ul className="mt-2 space-y-0.5">
              {items.map((it) => (
                <li key={it.to}>
                  <Tooltip content={<span className="min-[1100px]:hidden">{it.label}</span>} side="right">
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
                  </Tooltip>
                </li>
              ))}
            </ul>
          </nav>
          <div className="border-t border-stone px-3 py-3">
            <Logo variant="full" className="mx-auto hidden h-12 min-[1100px]:block" />
            <div className="mt-3 flex items-center gap-2.5 rounded-button bg-white p-2">
              <span className="grid size-9 shrink-0 place-items-center rounded-full bg-gradient-red-maroon text-[13px] font-bold text-white">{initials(session.display_name)}</span>
              <div className="hidden min-w-0 leading-tight min-[1100px]:block">
                <p className="truncate text-[14px] font-semibold text-ink">{session.display_name}</p>
                <p className="text-[11px] font-bold uppercase tracking-[0.04em] text-maroon">{session.role_label}</p>
              </div>
            </div>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-stone bg-white/95 px-4 backdrop-blur md:px-6">
            <div className="flex min-w-0 items-center gap-2 md:hidden">
              <Logo variant="mark" className="h-7" />
            </div>
            <p className="hidden truncate text-[13px] font-semibold text-ink-muted lg:block">
              {session.store_name} · <span className="text-maroon">{session.role_label}</span>
            </p>
            <div className="ml-auto flex items-center gap-2">
              <ReconnectingChip />
              <StoreTimeChip />
              <div className="hidden sm:block">
                <FreshnessIndicator />
              </div>
              <DM.Root>
                <DM.Trigger asChild>
                  <button type="button" className="flex h-11 items-center gap-1 rounded-button px-1.5 hover:bg-sand-deep" aria-label="User menu">
                    <span className="grid size-9 place-items-center rounded-full bg-gradient-red-maroon text-[13px] font-bold text-white">{initials(session.display_name)}</span>
                    <ChevronDown className="size-4 text-ink-muted" />
                  </button>
                </DM.Trigger>
                <DM.Portal>
                  <DM.Content align="end" sideOffset={8} className="z-50 min-w-56 rounded-card border border-stone bg-white p-1.5 shadow-raised">
                    <div className="px-3 py-2">
                      <p className="text-[14px] font-semibold text-ink">{session.display_name}</p>
                      <p className="text-[12px] font-bold uppercase tracking-[0.04em] text-maroon">{session.role_label}</p>
                    </div>
                    <DM.Separator className="my-1 h-px bg-stone/70" />
                    <DM.Item onSelect={() => void logout()} className="flex h-10 cursor-pointer items-center gap-2 rounded-button px-3 text-[14px] font-semibold text-ink outline-none data-[highlighted]:bg-sand">
                      <LogOut className="size-4" /> Sign out
                    </DM.Item>
                  </DM.Content>
                </DM.Portal>
              </DM.Root>
            </div>
          </header>
          <main className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 md:px-6 lg:px-8">
            <Outlet />
          </main>
        </div>
      </div>
      <ChatDock />
    </div>
  );
}