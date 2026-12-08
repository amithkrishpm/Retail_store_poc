import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CardSkeleton, EmptyState, ErrorState, PageHeader } from "@/components/domain/states";
import { DeadlineCountdown, SeverityBadge, SeverityBar, StatusChip } from "@/components/domain/status";
import { Input } from "@/components/ui/misc";
import { useSituations } from "@/lib/api/queries";
import type { Severity } from "@/lib/api/types";
import { fmtTime } from "@/lib/format";
import { SEVERITY_META, STATUS_GROUPS, STATUS_META } from "@/lib/status";
import { cn } from "@/lib/utils";

/** Situations that are finished: their deadline countdown and severity colour no longer matter. */
const CLOSED = new Set(["resolved", "dismissed", "rejected", "superseded", "failed"]);

export function SituationListPage() {
  const { data, isLoading, error, refetch } = useSituations();
  const nav = useNavigate();
  const [searchParams] = useSearchParams();
  const initialGroup = searchParams.get("group");
  const [group, setGroup] = useState<string | null>(initialGroup);
  const [sev, setSev] = useState<Severity | null>(null);
  const [type, setType] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const types = useMemo(() => Array.from(new Map((data ?? []).map((s) => [s.type, s.type_label])).entries()), [data]);
  const rows = (data ?? []).filter(
    (s) =>
      (!group || STATUS_META[s.status].group === group) &&
      (!sev || s.severity === sev) &&
      (!type || s.type === type) &&
      (!q || s.title.toLowerCase().includes(q.toLowerCase())),
  );

  const chip = (active: boolean) =>
    cn("h-9 rounded-chip border px-3 text-[13px] font-semibold transition-colors", active ? "border-maroon bg-maroon text-white" : "border-stone bg-white text-ink hover:border-stone-deep");

  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Decisions", "Situations"]} title="Situation Center" subtitle="Every problem in the store, ranked by impact." />
      <div className="sticky top-16 z-20 -mx-1 space-y-3 rounded-card border border-stone bg-canvas/95 p-3 backdrop-blur">
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={chip(!group)} onClick={() => setGroup(null)}>
            All
          </button>
          {STATUS_GROUPS.map((g) => (
            <button key={g} type="button" className={chip(group === g)} onClick={() => setGroup(group === g ? null : g)}>
              {g}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {(Object.keys(SEVERITY_META) as Severity[]).map((k) => (
            <button key={k} type="button" className={chip(sev === k)} onClick={() => setSev(sev === k ? null : k)}>
              {SEVERITY_META[k].label}
            </button>
          ))}
          <span className="mx-1 h-6 w-px bg-stone" aria-hidden />
          {types.map(([k, label]) => (
            <button key={k} type="button" className={chip(type === k)} onClick={() => setType(type === k ? null : k)}>
              {label}
            </button>
          ))}
          <div className="relative ml-auto w-full sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted" aria-hidden />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search situations" className="h-10 pl-9" aria-label="Search situations" />
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          <CardSkeleton lines={1} />
          <CardSkeleton lines={1} />
        </div>
      ) : error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : rows.length === 0 ? (
        <EmptyState title="Nothing needs attention" hint={data?.length ? "No situations match these filters." : "When something goes wrong in the store, it appears here."} className="rounded-card border border-dashed border-stone bg-sand" />
      ) : (
        <div className="overflow-hidden rounded-card border border-stone bg-white">
          <table className="w-full text-left">
            <thead className="bg-sand text-[12px] font-bold uppercase tracking-[0.04em] text-ink-muted">
              <tr>
                <th className="py-3 pl-5 pr-3">Situation</th>
                <th className="hidden px-3 lg:table-cell">Type</th>
                <th className="px-3">Status</th>
                <th className="px-3">Original deadline</th>
                <th className="hidden px-3 md:table-cell">Affected</th>
                <th className="hidden px-3 pr-5 lg:table-cell">Updated</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr
                  key={s.situation_id}
                  tabIndex={0}
                  onClick={() => nav(`/lead/situations/${s.situation_id}`)}
                  onKeyDown={(e) => e.key === "Enter" && nav(`/lead/situations/${s.situation_id}`)}
                  className="cursor-pointer border-t border-stone/60 hover:bg-canvas focus-visible:bg-canvas"
                >
                  <td className="py-3.5 pl-5 pr-3">
                    <div className="flex items-stretch gap-3">
                      <SeverityBar severity={s.severity} />
                      <div>
                        <p className="text-[15px] font-semibold text-ink">{s.title}</p>
                        <SeverityBadge severity={s.severity} className="mt-1.5 h-6 text-[12px]" />
                      </div>
                    </div>
                  </td>
                  <td className="hidden px-3 text-[14px] text-ink lg:table-cell">{s.type_label}</td>
                  <td className="px-3">
                    <StatusChip status={s.status} />
                  </td>
                  <td className="px-3">
                    {CLOSED.has(s.status) ? (
                      <span className="text-[14px] text-ink-muted">Done</span>
                    ) : s.original_deadline_at ? (
                      <DeadlineCountdown originalAt={s.original_deadline_at} size="sm" label="Due" />
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="hidden px-3 text-[14px] tabular md:table-cell">{s.affected_count}</td>
                  <td className="hidden px-3 pr-5 text-[14px] text-ink-muted tabular lg:table-cell">{fmtTime(s.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
