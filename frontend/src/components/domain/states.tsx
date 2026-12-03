import { CloudOff, Inbox, Lock, RefreshCw, TriangleAlert, WifiOff } from "lucide-react";
import { Link } from "react-router-dom";
import { errorMessage, requestId } from "@/lib/messages";
import { STALE_ICON } from "@/lib/status";
import { cn } from "@/lib/utils";
import { Button } from "../ui/button";
import { Skeleton } from "../ui/misc";

export function EmptyState({ title, hint, action, className, icon: Icon = Inbox }: { title: string; hint: string; action?: React.ReactNode; className?: string; icon?: typeof Inbox }) {
  return (
    <div className={cn("flex flex-col items-center justify-center px-6 py-12 text-center", className)}>
      <div className="relative mb-4 grid size-16 place-items-center rounded-full bg-sand-deep">
        <Icon className="size-7 text-maroon" aria-hidden />
        <span className="absolute -right-1 -top-1 size-4 rounded-full bg-gradient-orange-red" aria-hidden />
      </div>
      <h3 className="text-[18px] font-semibold text-ink">{title}</h3>
      <p className="mt-1 max-w-sm text-[15px] text-ink-muted">{hint}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const rid = requestId(error);
  return (
    <div role="alert" className={cn("flex flex-col items-center justify-center px-6 py-12 text-center", className)}>
      <div className="mb-4 grid size-14 place-items-center rounded-full bg-red-tint">
        <TriangleAlert className="size-6 text-red" aria-hidden />
      </div>
      <h3 className="text-[18px] font-semibold text-ink">We couldn’t load this</h3>
      <p className="mt-1 max-w-sm text-[15px] text-ink-muted">{errorMessage(error)}</p>
      {onRetry && (
        <Button variant="secondary" className="mt-5" onClick={onRetry}>
          <RefreshCw /> Retry
        </Button>
      )}
      {rid && <p className="mt-3 text-[13px] text-ink-muted tabular">Request ID {rid}</p>}
    </div>
  );
}

export function ForbiddenState({ who = "a Shift Lead or Store Manager", back = "/" }: { who?: string; back?: string }) {
  return (
    <EmptyState
      icon={Lock}
      title="You don’t have access to this"
      hint={`Only ${who} can open this page.`}
      action={
        <Button asChild variant="secondary">
          <Link to={back}>Go back</Link>
        </Button>
      }
    />
  );
}

export function StaleBanner({ feeds }: { feeds: string[] }) {
  if (!feeds.length) return null;
  const Icon = STALE_ICON;
  return (
    <div role="status" className="flex items-center gap-3 rounded-button border border-amber/30 bg-amber-tint px-4 py-3 text-[15px] text-amber">
      <Icon className="size-5 shrink-0" aria-hidden />
      <span>
        <strong className="font-bold">{feeds.join(", ")} data is stale.</strong> Actions that need fresh evidence are paused until it updates.
      </span>
    </div>
  );
}

export function DegradedChip() {
  return (
    <span className="inline-flex h-7 items-center gap-1.5 rounded-chip border border-dashed border-stone-deep bg-white px-2.5 text-[13px] font-semibold text-ink-muted">
      <CloudOff className="size-3.5" aria-hidden /> AI explanation unavailable
    </span>
  );
}

export function OfflineBanner() {
  return (
    <div role="status" className="flex items-center gap-2 bg-ink px-4 py-2 text-[14px] font-semibold text-white">
      <WifiOff className="size-4" aria-hidden /> You’re offline. Showing your last saved tasks.
    </div>
  );
}

export function CardSkeleton({ lines = 3, className }: { lines?: number; className?: string }) {
  return (
    <div className={cn("rounded-card border border-stone bg-sand p-5", className)}>
      <Skeleton className="h-5 w-2/5" />
      <div className="mt-4 space-y-2.5">
        {Array.from({ length: lines }).map((_, i) => (
          <Skeleton key={i} className={cn("h-3.5", i === lines - 1 ? "w-3/5" : "w-full")} />
        ))}
      </div>
    </div>
  );
}

export function PageHeader({ crumbs, title, subtitle, actions }: { crumbs: string[]; title: string; subtitle?: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <nav aria-label="Breadcrumb" className="text-[13px] font-semibold text-maroon">
          {crumbs.join(" / ")}
        </nav>
        <h1 className="mt-1 text-[32px] font-light leading-10 tracking-[-0.01em] text-ink">{title}</h1>
        {subtitle && <div className="mt-1 text-[15px] text-ink-muted">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
