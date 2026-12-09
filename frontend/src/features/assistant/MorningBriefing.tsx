import { ChevronRight, ClipboardCheck, DollarSign, MessageCircle, RefreshCw, Sparkles, Truck, Users } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { AnswerView } from "@/features/assistant/AnswerView";
import { useAssistant } from "@/features/assistant/store";
import { Skeleton } from "@/components/ui/misc";
import { useLumixBriefing } from "@/lib/api/queries";
import type { BriefingTile, Tone } from "@/lib/api/types";
import { situationDiagnosisPath } from "@/lib/links";
import { cn } from "@/lib/utils";

const TILE_ICON: Record<string, LucideIcon> = { pickups: ClipboardCheck, inbound: Truck, team: Users, sales: DollarSign };

const TONE_BAR: Record<Tone, string> = { risk: "bg-red", warn: "bg-amber", ok: "bg-success", info: "bg-info", neutral: "bg-stone-deep" };
const TONE_VALUE: Record<Tone, string> = { risk: "text-red", warn: "text-amber", ok: "text-ink", info: "text-ink", neutral: "text-ink" };

function tileTarget(tile: BriefingTile, openSituationId: string | null): { to: string; lumix?: string } {
  if (tile.link?.startsWith("lumix:")) return { to: "#", lumix: "How are sales against target today?" };
  if (tile.link) return { to: tile.link };
  const fallback: Record<string, string> = { pickups: "/lead/inventory", inbound: "/lead/inbound", team: "/lead/staff" };
  if (tile.start_here && openSituationId) return { to: situationDiagnosisPath(openSituationId) };
  return { to: fallback[tile.key] ?? "/lead/dashboard" };
}

function Tile({ tile, openSituationId }: { tile: BriefingTile; openSituationId: string | null }) {
  const Icon = TILE_ICON[tile.key] ?? Sparkles;
  const openDock = useAssistant((s) => s.openDock);
  const { to, lumix } = tileTarget(tile, openSituationId);
  const status = tile.status_label ?? (tile.tone === "risk" || tile.tone === "warn" ? "Needs you" : "On plan");
  const body = (
    <>
      <span className={cn("absolute inset-x-0 top-0 h-[3px] rounded-t-card", TONE_BAR[tile.tone])} aria-hidden />
      <span className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.08em] text-ink-muted">
          <Icon className="size-3.5 text-maroon" aria-hidden /> {tile.label}
        </span>
        <span className="text-[10px] font-bold uppercase tracking-wide text-ink-muted">{status}</span>
      </span>
      <span className={cn("mt-1.5 block text-[19px] font-bold leading-6 tabular", TONE_VALUE[tile.tone])}>{tile.value}</span>
      <span className="mt-0.5 line-clamp-2 block text-[12.5px] leading-[18px] text-ink-muted">{tile.detail}</span>
      {tile.start_here && (
        <span className="mt-2 inline-flex rounded-chip bg-gradient-red-maroon px-2 py-0.5 text-[11px] font-bold uppercase tracking-[0.06em] text-white">Start here</span>
      )}
      <ChevronRight className="absolute bottom-3 right-3 size-4 text-ink-muted" aria-hidden />
    </>
  );
  const cls = cn(
    "relative block rounded-card border bg-white px-4 pb-3 pt-3.5 transition-[box-shadow,transform]",
    tile.start_here ? "border-red shadow-raised ring-1 ring-red/20" : "border-stone hover:-translate-y-0.5 hover:shadow-raised",
  );
  if (lumix) {
    return (
      <button type="button" className={cn(cls, "w-full text-left")} onClick={() => openDock({ question: lumix })}>
        {body}
      </button>
    );
  }
  return (
    <Link to={to} className={cls}>
      {body}
    </Link>
  );
}

/** Dashboard briefing: one headline, four tiles. The full numbered rundown is one question away in the chat. */
export function MorningBriefingCard() {
  const { data, isLoading, isFetching, error, refetch } = useLumixBriefing();
  const openDock = useAssistant((s) => s.openDock);
  const b = data?.briefing;
  const openId = b?.open_situation_id ?? null;
  return (
    <section aria-label="LumiX briefing" className="overflow-hidden rounded-card border border-maroon/15 bg-gradient-to-br from-white via-white to-orange/[0.07] shadow-card">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-5 pt-4">
        <span className="grid size-7 place-items-center rounded-full bg-gradient-red-maroon text-white">
          <Sparkles className="size-4" aria-hidden />
        </span>
        <h2 className="text-[15px] font-semibold text-maroon">LumiX briefing</h2>
        <span className="text-[12.5px] text-ink-muted">{b ? `as of ${b.as_of}` : "from live store data"}</span>
        <div className="ml-auto flex items-center gap-1">
          <button
            type="button"
            onClick={() => void refetch()}
            disabled={isFetching}
            aria-label="Refresh briefing"
            className="grid size-8 place-items-center rounded-full text-ink-muted hover:bg-sand-deep hover:text-maroon disabled:opacity-60"
          >
            <RefreshCw className={cn("size-4", isFetching && "animate-spin")} aria-hidden />
          </button>
          <button
            type="button"
            onClick={() => openDock({ question: "Give me a full briefing" })}
            className="inline-flex h-8 items-center gap-1.5 rounded-chip px-2.5 text-[13px] font-semibold text-maroon hover:bg-sand-deep"
          >
            <MessageCircle className="size-4" aria-hidden /> Full rundown
          </button>
        </div>
      </div>

      <div className="px-5 pb-5 pt-2">
        {isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-6 w-2/3" />
            <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-[92px] w-full rounded-card" />
              ))}
            </div>
          </div>
        ) : error ? (
          <button type="button" className="text-[14px] font-semibold text-maroon underline" onClick={() => void refetch()}>
            Could not load the briefing. Retry
          </button>
        ) : b ? (
          <>
            {openId ? (
              <Link to={situationDiagnosisPath(openId)} className="max-w-[80ch] text-[16px] font-medium leading-6 text-ink hover:text-maroon hover:underline">
                {b.headline}
              </Link>
            ) : (
              <p className="max-w-[80ch] text-[16px] font-medium leading-6 text-ink">{b.headline}</p>
            )}
            {b.tiles.length > 0 && (
              <div className="mt-3.5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                {b.tiles.map((t) => (
                  <Tile key={t.key} tile={t} openSituationId={openId} />
                ))}
              </div>
            )}
            <p className={cn("mt-3 flex items-center gap-1.5 text-[12.5px]", b.fresh.ok ? "text-ink-muted" : "font-semibold text-amber")}>
              <span className={cn("size-1.5 rounded-full", b.fresh.ok ? "bg-success" : "bg-amber")} aria-hidden />
              {b.fresh.ok ? "All source feeds are fresh" : `Older than its limit: ${b.fresh.stale.join(", ")}`}
            </p>
          </>
        ) : data ? (
          <AnswerView answer={data} />
        ) : null}
      </div>
    </section>
  );
}