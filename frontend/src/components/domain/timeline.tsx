import { Flag, List, Rows3 } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import type { Tone, TimelineView } from "@/lib/api/types";
import { fmtTime } from "@/lib/format";
import { cn } from "@/lib/utils";

const LABEL_W = 188;
const LANE_H = 46;
const AXIS_H = 30;
const MIN = 60_000;

function ms(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const n = new Date(iso).getTime();
  return Number.isNaN(n) ? null : n;
}

const BAR: Record<Tone, string> = {
  risk: "fill-red",
  warn: "fill-amber",
  ok: "fill-success",
  info: "fill-info",
  neutral: "fill-maroon",
};

export function ShiftTimeline({
  view,
  nowMs,
  zoomHours,
  className,
  onBarClick,
  onLaneClick,
  onDeadlineClick,
  onChangedBarClick,
}: {
  view: TimelineView;
  nowMs: number | null;
  zoomHours: 1 | 2 | 4;
  className?: string;
  onBarClick?: (taskId: string) => void;
  onLaneClick?: (laneId: string) => void;
  onDeadlineClick?: () => void;
  onChangedBarClick?: () => void;
}) {
  const uid = useId().replace(/:/g, "");
  const hatchId = `tl-hatch-${uid}`;
  const breakId = `tl-break-${uid}`;
  const [asList, setAsList] = useState(false);
  const [width, setWidth] = useState(900);
  const boxRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => entry && setWidth(Math.max(560, Math.floor(entry.contentRect.width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, [asList]);
  const ws = ms(view.window_start);
  const we = ms(view.window_end);
  if (ws === null || we === null) {
    return <p className="rounded-button border border-stone bg-sand px-4 py-6 text-center text-[14px] text-ink-muted">Timeline data is not available right now.</p>;
  }
  const span = zoomHours * 60 * MIN;
  const anchor = nowMs ?? ws + (we - ws) / 2;
  let start = anchor - span * 0.3;
  start = Math.max(ws, Math.min(start, we - span));
  start = Math.floor(start / (15 * MIN)) * 15 * MIN;
  const end = start + span;
  const plotW = Math.max(200, width - LABEL_W - 12);
  const x = (t: number) => LABEL_W + ((t - start) / span) * plotW;
  const clampX = (t: number) => x(Math.max(start, Math.min(end, t)));
  const lanes = view.lanes.filter((l) => l.bars.length || l.protected.length);
  /** Overlapping bars in one lane (a double-booked person) are stacked into sub-rows. */
  const stack = useMemo(() => {
    const out = new Map<string, { row: number; rows: number }>();
    for (const l of view.lanes) {
      const bars = l.bars.filter((b) => !b.ghost).sort((a, b) => a.start.localeCompare(b.start));
      const rowEnds: number[] = [];
      const placed = bars.flatMap((b) => {
        const s0 = ms(b.start);
        const e0 = ms(b.end);
        if (s0 === null || e0 === null) return [];
        let row = rowEnds.findIndex((e) => e <= s0);
        if (row === -1) row = rowEnds.length;
        rowEnds[row] = e0;
        return [{ b, row }];
      });
      const rows = Math.min(2, Math.max(1, rowEnds.length));
      placed.forEach(({ b, row }) => out.set(`${l.lane_id}|${b.task_id}`, { row: Math.min(row, 1), rows }));
    }
    return out;
  }, [view.lanes]);
  const height = AXIS_H + lanes.length * LANE_H + 8;
  /** Wider labels need fewer ticks so times do not overlap on narrow dashboards. */
  const { ticks } = useMemo(() => {
    const stepsMin: number[] = zoomHours === 1 ? [10, 15, 30] : zoomHours === 2 ? [15, 30, 60] : [30, 60];
    const minPx = 76;
    const maxTicks = Math.max(3, Math.floor(plotW / minPx));
    let step = stepsMin[0] ?? 30;
    for (const candidate of stepsMin) {
      step = candidate;
      if (span / (candidate * MIN) <= maxTicks) break;
    }
    const out: number[] = [];
    const first = Math.ceil(start / (step * MIN)) * step * MIN;
    for (let t = first; t <= end; t += step * MIN) out.push(t);
    return { ticks: out };
  }, [start, end, span, plotW, zoomHours]);

  return (
    <div className={cn("relative", className)}>
      <div className="mb-2 flex justify-end">
        <button
          type="button"
          onClick={() => setAsList((v) => !v)}
          className="inline-flex min-h-9 items-center gap-1.5 rounded-button px-2 text-[13px] font-semibold text-maroon hover:bg-sand-deep"
        >
          {asList ? <Rows3 className="size-4" /> : <List className="size-4" />}
          {asList ? "View as timeline" : "View as list"}
        </button>
      </div>
      {asList ? (
        <ul className="divide-y divide-stone/70 rounded-button border border-stone bg-white">
          {lanes.map((l) => (
            <li key={l.lane_id} className="px-4 py-3">
              <button
                type="button"
                onClick={() => onLaneClick?.(l.lane_id)}
                className="text-left font-semibold text-ink hover:text-maroon hover:underline"
              >
                {l.label} <span className="font-normal text-ink-muted">· {l.sublabel}</span>
              </button>
              <ul className="mt-1 space-y-0.5 text-[14px] text-ink">
                {l.protected.map((p) => (
                  <li key={p.start} className="text-maroon">
                    Protected {fmtTime(p.start)}–{fmtTime(p.end)}: {p.label}
                  </li>
                ))}
                {l.bars
                  .filter((b) => !b.ghost)
                  .map((b) => (
                    <li key={b.task_id}>
                      <button type="button" onClick={() => onBarClick?.(b.task_id)} className="tabular text-left hover:text-maroon hover:underline">
                        {fmtTime(b.start)}–{fmtTime(b.end)} {b.label}
                        {b.changed && <span className="ml-1 font-semibold text-amber">(changed)</span>}
                      </button>
                    </li>
                  ))}
              </ul>
            </li>
          ))}
        </ul>
      ) : (
        <div className="scrollbar-thin overflow-x-auto" ref={boxRef}>
          <svg width={width} height={height} role="img" aria-label="Shift timeline. Use View as list for a text version." className="block">
            <defs>
              <pattern id={hatchId} width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <rect width="8" height="8" className="fill-maroon/[0.06]" />
                <line x1="0" y1="0" x2="0" y2="8" className="stroke-maroon/30" strokeWidth="3" />
              </pattern>
              <pattern id={breakId} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
                <line x1="0" y1="0" x2="0" y2="6" className="stroke-stone" strokeWidth="2" />
              </pattern>
            </defs>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={x(t)} x2={x(t)} y1={AXIS_H - 6} y2={height} className="stroke-stone/60" strokeDasharray="2 4" />
                <text x={x(t)} y={16} textAnchor="middle" className="fill-ink-muted text-[12px] font-semibold tabular">
                  {fmtTime(new Date(t).toISOString())}
                </text>
              </g>
            ))}
            {lanes.map((l, i) => {
              const y = AXIS_H + i * LANE_H;
              return (
                <g key={l.lane_id}>
                  <rect x={0} y={y} width={width} height={LANE_H} className={i % 2 ? "fill-white/40" : "fill-transparent"} />
                  {onLaneClick ? (
                    <text
                      x={12}
                      y={y + 20}
                      className="cursor-pointer fill-ink text-[13px] font-semibold"
                      onClick={() => onLaneClick(l.lane_id)}
                      onKeyDown={(e) => e.key === "Enter" && onLaneClick(l.lane_id)}
                    >
                      {l.label}
                    </text>
                  ) : (
                    <text x={12} y={y + 20} className="fill-ink text-[13px] font-semibold">
                      {l.label}
                    </text>
                  )}
                  <text x={12} y={y + 36} className="fill-ink-muted text-[11px]">
                    {(l.sublabel ?? "").length > 30 ? `${(l.sublabel ?? "").slice(0, 29)}…` : (l.sublabel ?? "")}
                  </text>
                  {l.breaks.map((b) => {
                    const b0 = ms(b.start);
                    const b1 = ms(b.end);
                    if (b0 === null || b1 === null || b1 < start || b0 > end) return null;
                    return (
                      <g key={b.start}>
                        <rect x={clampX(b0)} y={y + 8} width={Math.max(0, clampX(b1) - clampX(b0))} height={LANE_H - 16} rx={6} fill={`url(#${breakId})`} className="stroke-stone" />
                        <title>Break {fmtTime(b.start)}–{fmtTime(b.end)}</title>
                      </g>
                    );
                  })}
                  {l.protected.map((p) => {
                    const p0 = ms(p.start);
                    const p1 = ms(p.end);
                    if (p0 === null || p1 === null || p1 < start || p0 > end) return null;
                    return (
                      <g key={p.start}>
                        <rect x={clampX(p0)} y={y + 3} width={Math.max(0, clampX(p1) - clampX(p0))} height={LANE_H - 6} rx={8} fill={`url(#${hatchId})`} className="stroke-maroon/40" strokeDasharray="4 3" />
                        <title>{p.label}</title>
                      </g>
                    );
                  })}
                  {l.bars.map((b) => {
                    const b0 = ms(b.start);
                    const b1 = ms(b.end);
                    if (b0 === null || b1 === null || b1 < start || b0 > end) return null;
                    const bx = clampX(b0);
                    const bw = Math.max(4, clampX(b1) - bx - 2);
                    const { row, rows } = b.ghost ? { row: 0, rows: 1 } : (stack.get(`${l.lane_id}|${b.task_id}`) ?? { row: 0, rows: 1 });
                    const fullH = LANE_H - 22;
                    const bh = rows > 1 ? (fullH - 2) / rows : fullH;
                    const by = y + 11 + row * (bh + 2);
                    const clickable = !b.ghost && onBarClick;
                    const click = () => {
                      if (b.changed && onChangedBarClick) onChangedBarClick();
                      else if (clickable) onBarClick!(b.task_id);
                    };
                    return (
                      <g key={`${b.task_id}-${b.ghost}`} className="transition-opacity">
                        <rect
                          x={bx + 1}
                          y={by}
                          width={bw}
                          height={bh}
                          rx={6}
                          className={b.ghost ? "fill-transparent stroke-stone-deep" : cn(BAR[b.tone], b.changed && "stroke-ink", clickable || (b.changed && onChangedBarClick) ? "cursor-pointer" : "")}
                          strokeDasharray={b.ghost ? "4 3" : undefined}
                          strokeWidth={b.changed ? 1.5 : 1}
                          opacity={b.ghost ? 0.9 : 1}
                          role={clickable || (b.changed && onChangedBarClick) ? "button" : undefined}
                          tabIndex={clickable || (b.changed && onChangedBarClick) ? 0 : undefined}
                          onClick={clickable || (b.changed && onChangedBarClick) ? click : undefined}
                          onKeyDown={(e) => {
                            if (e.key === "Enter" && (clickable || (b.changed && onChangedBarClick))) click();
                          }}
                        />
                        {!b.ghost && bw > 46 && bh >= 12 && (
                          <text x={bx + 8} y={by + bh / 2 + 4} className={cn("pointer-events-none fill-white font-semibold", rows > 1 ? "text-[10px]" : "text-[11px]")}>
                            {b.label.length * 6 > bw - 12 ? `${b.label.slice(0, Math.max(3, Math.floor((bw - 16) / 6)))}…` : b.label}
                          </text>
                        )}
                        <title>
                          {b.ghost ? "Before: " : ""}
                          {b.label} · {fmtTime(b.start)}–{fmtTime(b.end)}
                        </title>
                      </g>
                    );
                  })}
                </g>
              );
            })}
            {view.deadlines.map((d) => {
              const t = ms(d.at);
              if (t === null || t < start || t > end) return null;
              return (
                <g key={d.at}>
                  <line x1={x(t)} x2={x(t)} y1={AXIS_H - 4} y2={height} className="stroke-maroon" strokeWidth={1.5} strokeDasharray="6 4" />
                  <rect
                    x={x(t) + 4}
                    y={AXIS_H - 2}
                    width={d.label.length * 6.4 + 34}
                    height={20}
                    rx={10}
                    className={cn("fill-maroon", onDeadlineClick && "cursor-pointer")}
                    role={onDeadlineClick ? "button" : undefined}
                    tabIndex={onDeadlineClick ? 0 : undefined}
                    onClick={onDeadlineClick}
                    onKeyDown={(e) => e.key === "Enter" && onDeadlineClick?.()}
                  />
                  <text x={x(t) + 12} y={AXIS_H + 12} className="pointer-events-none fill-white text-[11px] font-semibold">
                    {d.label} {fmtTime(d.at)}
                  </text>
                </g>
              );
            })}
            {nowMs !== null && nowMs >= start && nowMs <= end && (
              <g aria-hidden>
                <line x1={x(nowMs)} x2={x(nowMs)} y1={AXIS_H - 8} y2={height} className="stroke-red" strokeWidth={2} />
                <circle cx={x(nowMs)} cy={AXIS_H - 8} r={4} className="fill-red" />
              </g>
            )}
          </svg>
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-[12px] font-semibold text-ink-muted">
        <Legend className="bg-maroon" label="Planned" />
        <Legend className="bg-info" label="In progress" />
        <Legend className="bg-red" label="At risk" />
        <Legend className="bg-amber" label="Pending / changed" />
        <Legend className="bg-success" label="Complete" />
        <Legend className="hatch border border-dashed border-maroon/40" label="Protected" />
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-0.5 bg-red" /> Now (scenario clock)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <Flag className="size-3 text-maroon" /> Original deadline
        </span>
      </div>
    </div>
  );
}

function Legend({ className, label }: { className: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={cn("h-2.5 w-5 rounded-[4px]", className)} /> {label}
    </span>
  );
}
