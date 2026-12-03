import { ArrowRight, CalendarClock, CheckCircle2, CircleDashed, Cpu, Gavel, Lock, MinusCircle, ScrollText, TriangleAlert, XCircle } from "lucide-react";
import type { DiffRow as Diff, ImpactRow, Method, MethodTrace as Trace, Tone } from "@/lib/api/types";
import { fmtTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Chip } from "../ui/chip";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger, Select } from "../ui/misc";
import { CitationCard } from "./evidence";

export const CHANGE_LABELS: Record<Diff["change"], string> = {
  moved_up: "Moved up",
  reassigned: "Reassigned",
  deferred: "Deferred",
  created: "Created",
  cancelled: "Cancelled",
};

const METHOD_META: Record<Method, { label: string; icon: typeof Gavel }> = {
  rules: { label: "Rules", icon: Gavel },
  optimisation: { label: "Optimisation", icon: Cpu },
  sop: { label: "SOP", icon: ScrollText },
};

export function MethodChips({ methods }: { methods: Method[] }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {methods.map((m) => {
        const meta = METHOD_META[m];
        return (
          <Chip key={m} tone="neutral" icon={meta.icon}>
            {meta.label}
          </Chip>
        );
      })}
    </div>
  );
}

function TimeShift({ before, after }: { before: string | null; after: string | null }) {
  if (before === after) return <span className="tabular text-ink">{fmtTime(after)}</span>;
  return (
    <span className="inline-flex items-center gap-1.5 tabular">
      <span className="text-ink-muted line-through decoration-stone-deep">{fmtTime(before)}</span>
      <ArrowRight className="size-3.5 text-ink-muted" aria-hidden />
      <span className="font-semibold text-ink">{fmtTime(after)}</span>
    </span>
  );
}

export function DiffRow({
  row,
  editing,
  people,
  value,
  onChange,
  issue,
}: {
  row: Diff;
  editing?: boolean;
  people?: { employee_id: string; display_name: string }[];
  value?: string;
  onChange?: (employeeId: string) => void;
  issue?: { severity: "hard" | "soft"; message: string } | null;
}) {
  const personChanged = row.person_before?.employee_id !== row.person_after?.employee_id;
  return (
    <div className={cn("rounded-button border bg-white p-3.5 transition-colors", issue?.severity === "hard" ? "border-red" : issue ? "border-amber" : "border-stone")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 flex-1 text-[15px] font-semibold text-ink">{row.task_title}</p>
        <span className="inline-flex items-center gap-1 rounded-chip bg-sand px-2 py-0.5 text-[12px] font-semibold text-ink-muted tabular" title="Original deadline never changes">
          <Lock className="size-3" aria-hidden /> Due {fmtTime(row.original_due_at)}
        </span>
      </div>
      <div className="mt-2 grid gap-x-6 gap-y-1.5 text-[14px] sm:grid-cols-[auto_1fr]">
        <span className="text-ink-muted">Person</span>
        {editing && row.editable && people && onChange ? (
          <Select value={value ?? row.person_after?.employee_id ?? ""} onChange={(e) => onChange(e.target.value)} aria-label={`Person for ${row.task_title}`} className="h-10 max-w-[260px]">
            {people.map((p) => (
              <option key={p.employee_id} value={p.employee_id}>
                {p.display_name}
              </option>
            ))}
          </Select>
        ) : personChanged ? (
          <span className="inline-flex items-center gap-1.5">
            <span className="text-ink-muted line-through decoration-stone-deep">{row.person_before?.display_name ?? "—"}</span>
            <ArrowRight className="size-3.5 text-ink-muted" aria-hidden />
            <span className="font-semibold text-ink">{row.person_after?.display_name ?? "—"}</span>
          </span>
        ) : (
          <span className="text-ink">{row.person_after?.display_name ?? "—"}</span>
        )}
        <span className="text-ink-muted">Time</span>
        <span className="inline-flex items-center gap-2">
          <TimeShift before={row.start_before} after={row.start_after} />
          <span className="text-ink-muted">–</span>
          <TimeShift before={row.end_before} after={row.end_after} />
        </span>
      </div>
      <p className="mt-2 text-[13px] text-ink-muted">{row.reason}</p>
      {issue && (
        <p className={cn("mt-2 flex items-start gap-1.5 rounded-[8px] px-2.5 py-1.5 text-[13px] font-semibold", issue.severity === "hard" ? "bg-red-tint text-red" : "bg-amber-tint text-amber")}>
          {issue.severity === "hard" ? <XCircle className="mt-px size-4 shrink-0" /> : <TriangleAlert className="mt-px size-4 shrink-0" />}
          {issue.message}
        </p>
      )}
    </div>
  );
}

const TONE_DOT: Record<Tone, string> = {
  risk: "bg-red",
  warn: "bg-amber",
  ok: "bg-success",
  info: "bg-info",
  neutral: "bg-stone-deep",
};

export function ImpactPanel({ rows }: { rows: ImpactRow[] }) {
  return (
    <Accordion type="multiple" defaultValue={["at_risk", "customer_commitments", "exposure"]}>
      {rows.map((r) => (
        <AccordionItem key={r.key} value={r.key}>
          <AccordionTrigger>
            <span className={cn("size-2 shrink-0 rounded-full", TONE_DOT[r.tone])} aria-hidden />
            <span className="flex-1">{r.label}</span>
          </AccordionTrigger>
          <AccordionContent>
            {r.gap ? (
              <p className="rounded-[8px] bg-amber-tint px-2.5 py-1.5 font-semibold text-amber">Gap: {r.gap}</p>
            ) : (
              <div className="flex flex-wrap items-center gap-2 text-[14px]">
                {r.before !== null && (
                  <>
                    <span className="rounded-[8px] bg-white px-2 py-1 text-ink-muted tabular">{r.before}</span>
                    <ArrowRight className="size-3.5" aria-hidden />
                  </>
                )}
                <span className="rounded-[8px] bg-white px-2 py-1 font-semibold text-ink tabular">{r.after ?? "—"}</span>
              </div>
            )}
            <p className="mt-1.5 text-[13px]">{r.detail}</p>
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}

export function MethodTracePanel({ trace }: { trace: Trace }) {
  return (
    <div className="space-y-4">
      <ul className="space-y-2">
        {trace.methods_run.map((m) => {
          const meta = METHOD_META[m.method];
          return (
            <li key={m.method} className="flex items-start gap-2.5 text-[14px]">
              <meta.icon className="mt-0.5 size-4 shrink-0 text-maroon" aria-hidden />
              <span>
                <span className="font-semibold text-ink">{meta.label}</span> <span className="text-ink-muted">· {m.detail}</span>
              </span>
            </li>
          );
        })}
      </ul>
      <div>
        <p className="mb-1.5 text-[12px] font-semibold uppercase tracking-[0.04em] text-ink-muted">Rules evaluated</p>
        <ul className="space-y-1.5">
          {trace.rules.map((r) => (
            <li key={r.rule_id} className="flex items-start gap-2 text-[14px]">
              {r.fired ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-red" aria-label="Fired" /> : <MinusCircle className="mt-0.5 size-4 shrink-0 text-stone-deep" aria-label="Not triggered" />}
              <span>
                <span className="font-semibold text-ink tabular">{r.rule_id}</span> <span className="text-ink">{r.rule_name}</span>
                {r.hard && <span className="ml-1 text-[12px] font-semibold text-maroon">hard</span>}
                <span className="block text-[13px] text-ink-muted">{r.outcome}</span>
              </span>
            </li>
          ))}
        </ul>
      </div>
      <div className="flex items-center gap-2 rounded-button bg-white px-3 py-2 text-[13px] text-ink-muted">
        <CircleDashed className="size-4 text-info" aria-hidden />
        Solver <span className="font-semibold text-ink">{trace.solver.status}</span> · {trace.solver.solve_ms} ms
      </div>
      <p className="text-[13px] text-ink-muted">
        <CalendarClock className="mr-1 inline size-3.5" aria-hidden />
        {trace.solver.objective}
      </p>
      {trace.sop_citations.length > 0 && (
        <div className="space-y-2">
          <p className="text-[12px] font-semibold uppercase tracking-[0.04em] text-ink-muted">SOP citations</p>
          {trace.sop_citations.map((c) => (
            <CitationCard key={c.section_id} citation={c} />
          ))}
        </div>
      )}
    </div>
  );
}
