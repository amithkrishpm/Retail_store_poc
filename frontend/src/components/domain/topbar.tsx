import { Bell, CheckCircle2, Clock3, Radio, TriangleAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { useFreshness, useMarkNotificationRead, useNotifications } from "@/lib/api/queries";
import { useLogicalNow } from "@/lib/clock";
import { fmtMinutesAgo, fmtTime } from "@/lib/format";
import { useConnection } from "@/lib/stream";
import { cn } from "@/lib/utils";
import { CountBadge } from "../ui/chip";
import { Popover, PopoverContent, PopoverTrigger } from "../ui/misc";

const MODE_LABEL: Record<string, string> = { running: "Live", paused: "Paused", replay: "Replay" };

export function ScenarioClockChip({ compact }: { compact?: boolean }) {
  const { nowMs, mode } = useLogicalNow();
  const time = nowMs !== null ? fmtTime(new Date(nowMs).toISOString()) : "--:--";
  return (
    <div
      className={cn("inline-flex h-10 items-center gap-2 rounded-chip border border-stone bg-white pl-3 pr-1.5", compact && "h-9 pl-2.5")}
      aria-label={`Scenario clock ${time} Eastern`}
      title="Scenario clock (logical time from the server)"
    >
      <Clock3 className="size-4 text-maroon" aria-hidden />
      {!compact && <span className="text-[13px] font-semibold text-ink-muted">Scenario</span>}
      <span className="text-[15px] font-bold text-ink tabular">{time}</span>
      <span className="text-[12px] font-semibold text-ink-muted">ET</span>
      {mode && !compact && (
        <span className={cn("rounded-chip px-2 py-0.5 text-[11px] font-bold uppercase tracking-[0.04em]", mode === "running" ? "bg-success-tint text-success-ink" : "bg-sand-deep text-ink-muted")}>
          {MODE_LABEL[mode] ?? mode}
        </span>
      )}
    </div>
  );
}

export function FreshnessIndicator() {
  const { data } = useFreshness();
  const { nowMs } = useLogicalNow();
  if (!data) return <div className="h-10 w-36 animate-pulse rounded-chip bg-sand-deep" />;
  const stale = data.feeds.filter((f) => f.is_stale);
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className={cn(
            "inline-flex h-10 items-center gap-2 rounded-chip border px-3 text-[13px] font-semibold",
            stale.length ? "border-amber/40 bg-amber-tint text-amber" : "border-stone bg-white text-ink",
          )}
        >
          {stale.length ? <TriangleAlert className="size-4" aria-hidden /> : <span className="size-2.5 rounded-full bg-success" aria-hidden />}
          {stale.length ? `${stale.length} feed${stale.length > 1 ? "s" : ""} stale` : "All feeds fresh"}
        </button>
      </PopoverTrigger>
      <PopoverContent>
        <p className="text-[15px] font-semibold text-maroon">Source freshness</p>
        <ul className="mt-3 space-y-2">
          {data.feeds.map((f) => (
            <li key={f.source_system} className="flex items-center justify-between gap-3 text-[14px]">
              <span className="inline-flex items-center gap-2">
                {f.is_stale ? <TriangleAlert className="size-4 text-amber" aria-label="Stale" /> : <CheckCircle2 className="size-4 text-success" aria-label="Fresh" />}
                <span className="font-semibold text-ink">{f.label}</span>
              </span>
              <span className={cn("tabular", f.is_stale ? "font-semibold text-amber" : "text-ink-muted")}>
                {nowMs !== null ? fmtMinutesAgo(f.last_observed_at, nowMs) : fmtTime(f.last_observed_at)}
              </span>
            </li>
          ))}
        </ul>
        <p className="mt-3 text-[12px] text-ink-muted">Synthetic feeds: Order system, Receiving system, Task board, Roster, Inventory.</p>
      </PopoverContent>
    </Popover>
  );
}

export function NotificationBell({ linkBase }: { linkBase: "lead" | "associate" }) {
  const { data = [] } = useNotifications();
  const markRead = useMarkNotificationRead();
  const unread = data.filter((n) => !n.read).length;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" className="relative grid size-11 place-items-center rounded-button text-ink hover:bg-sand-deep" aria-label={`Notifications, ${unread} unread`}>
          <Bell className="size-5" />
          <CountBadge count={unread} className="absolute -right-0.5 -top-0.5" />
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-[360px] p-0">
        <div className="flex items-center justify-between border-b border-stone/70 px-4 py-3">
          <p className="text-[15px] font-semibold text-maroon">Notifications</p>
          {linkBase === "associate" && (
            <Link to="/associate/notifications" className="text-[13px] font-semibold text-info">
              See all
            </Link>
          )}
        </div>
        <ul className="scrollbar-thin max-h-[360px] overflow-y-auto">
          {data.length === 0 && <li className="px-4 py-6 text-center text-[14px] text-ink-muted">Nothing new.</li>}
          {data.slice(0, 12).map((n) => (
            <li key={n.notification_id}>
              <Link
                to={n.situation_id && linkBase === "lead" ? `/lead/situations/${n.situation_id}` : n.task_id && linkBase === "associate" ? `/associate/tasks/${n.task_id}` : "#"}
                onClick={() => !n.read && markRead.mutate(n.notification_id)}
                className="flex gap-3 border-b border-stone/40 px-4 py-3 hover:bg-sand"
              >
                <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", n.read ? "bg-transparent" : "bg-red")} aria-label={n.read ? undefined : "Unread"} />
                <span className="min-w-0">
                  <span className="block text-[14px] font-semibold text-ink">{n.title}</span>
                  <span className="block text-[13px] text-ink-muted">{n.body}</span>
                  <span className="mt-0.5 block text-[12px] text-ink-muted tabular">{fmtTime(n.created_at)}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </PopoverContent>
    </Popover>
  );
}

export function ReconnectingChip() {
  const status = useConnection((s) => s.status);
  if (status !== "reconnecting") return null;
  return (
    <span className="inline-flex h-8 items-center gap-1.5 rounded-chip border border-amber/30 bg-amber-tint px-2.5 text-[12px] font-semibold text-amber" role="status">
      <Radio className="size-3.5 animate-pulse" aria-hidden /> Reconnecting
    </span>
  );
}
