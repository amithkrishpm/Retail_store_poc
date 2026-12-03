import * as DM from "@radix-ui/react-dropdown-menu";
import {
  AlertOctagon,
  BarChart3,
  BookMarked,
  Boxes,
  ChevronDown,
  ClipboardCheck,
  ClipboardList,
  Eye,
  FlaskConical,
  History,
  Inbox,
  LayoutDashboard,
  Lightbulb,
  ListChecks,
  LogOut,
  MessageCircleQuestion,
  RefreshCcw,
  Scale,
  ShieldCheck,
  Truck,
  Users,
} from "lucide-react";
import { useEffect } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { ConfidentialFooter, DemoBar, Logo } from "@/components/domain/brand";
import { FreshnessIndicator, NotificationBell, ReconnectingChip, ScenarioClockChip } from "@/components/domain/topbar";
import { Button } from "@/components/ui/button";
import { CountBadge } from "@/components/ui/chip";
import { Tooltip } from "@/components/ui/misc";
import { toast } from "@/components/ui/toast";
import { AssistantDrawer } from "@/features/assistant/AssistantDrawer";
import { useAssistant } from "@/features/assistant/store";
import { useClockQuery, useDashboard } from "@/lib/api/queries";
import { useLogout, useSessionValue } from "@/lib/auth";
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
  useEventStream(true);
  const { data: summary } = useDashboard();
  const { data: clock } = useClockQuery();
  const logout = useLogout();
  const pageAnchor = useAssistant((s) => s.pageAnchor);
  const openForPage = useAssistant((s) => s.openForPage);

  useEffect(
    () =>
      onStreamEvent((e) => {
        if (e.kind === "proposal_ready") toast({ tone: "info", title: "A proposal is ready", body: "Review it before anything changes." });
        if (e.kind === "blocker_raised" && e.payload.situation_id) toast({ tone: "warn", title: "Blocker reported", body: "An associate is blocked. See Blockers." });
      }),
    [],
  );

  const groups: { title: string; items: NavItem[] }[] = [
    { title: "Today", items: [{ to: "/lead/dashboard", label: "Dashboard", icon: LayoutDashboard }] },
    {
      title: "Decisions",
      items: [
        { to: "/lead/situations", label: "Situations", icon: AlertOctagon },
        { to: "/lead/approvals", label: "Approvals", icon: ClipboardCheck, badge: summary?.pending_decisions },
        { to: "/lead/needs-info", label: "Needs info", icon: MessageCircleQuestion, badge: summary?.needs_info },
        { to: "/lead/monitoring", label: "Monitoring", icon: Eye },
        { to: "/lead/executed", label: "Executed", icon: ListChecks },
      ],
    },
    {
      title: "Problems",
      items: [
        { to: "/lead/blockers", label: "Blockers", icon: ShieldCheck, badge: summary?.open_blockers },
        { to: "/lead/replanning", label: "Replanning", icon: RefreshCcw },
      ],
    },
    {
      title: "Store",
      items: [
        { to: "/lead/tasks", label: "Tasks", icon: ClipboardList },
        { to: "/lead/staff", label: "Staff", icon: Users },
        { to: "/lead/inbound", label: "Inbound", icon: Truck },
        { to: "/lead/inventory", label: "Inventory", icon: Boxes },
        { to: "/lead/rules", label: "Rules", icon: Scale },
        { to: "/lead/audit", label: "Audit", icon: History },
      ],
    },
    {
      title: "Tools",
      items: [
        { to: "/lead/playbooks", label: "Playbooks", icon: BookMarked },
        { to: "/lead/insights", label: "Insights", icon: BarChart3 },
        ...(session.is_demo_admin && clock?.demo_mode ? [{ to: "/lead/demo", label: "Demo", icon: FlaskConical }] : []),
      ],
    },
  ];

  return (
    <div className="flex min-h-dvh flex-col">
      {clock?.demo_mode && <DemoBar />}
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
          <nav aria-label="Main" className="scrollbar-thin flex-1 overflow-y-auto px-3 pb-4">
            {groups.map((g) => (
              <div key={g.title} className="mt-4 first:mt-1">
                <p className="mb-1 hidden px-3 text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted min-[1100px]:block">{g.title}</p>
                <ul className="space-y-0.5">
                  {g.items.map((it) => (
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
              </div>
            ))}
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
              <ScenarioClockChip />
              <div className="hidden sm:block">
                <FreshnessIndicator />
              </div>
              <NotificationBell linkBase="lead" />
              <Tooltip content={pageAnchor ? `Ask about this ${pageAnchor.kind}` : "Open a situation, task or proposal to ask LumiX"}>
                <span>
                  <Button variant="secondary" size="md" onClick={openForPage} disabled={!pageAnchor} className="hidden sm:inline-flex">
                    <Lightbulb className="text-orange" /> Ask LumiX
                  </Button>
                </span>
              </Tooltip>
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
          <ConfidentialFooter demo={clock?.demo_mode} />
        </div>
      </div>
      <AssistantDrawer side="right" />
    </div>
  );
}
