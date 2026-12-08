import { BarChart3, BookMarked, Compass, FileText, Lock, Sparkles } from "lucide-react";
import { useState } from "react";
import { AnswerView } from "@/features/assistant/AnswerView";
import { Link } from "react-router-dom";
import { Logo } from "@/components/domain/brand";
import { SopSectionDialog } from "@/components/domain/evidence";
import { CardSkeleton, EmptyState, ErrorState, PageHeader } from "@/components/domain/states";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/card";
import { Chip } from "@/components/ui/chip";
import { useLumixChat, useSopDocuments } from "@/lib/api/queries";
import type { Citation } from "@/lib/api/types";

export function PlaybooksPage() {
  const q = useSopDocuments();
  const [open, setOpen] = useState<Citation | null>(null);
  return (
    <div className="space-y-5">
      <PageHeader
        crumbs={["Reference", "SOP library"]}
        title="SOP library"
        subtitle="Approved procedures LumiX and associates may cite. PDFs match the markdown source in the repo."
        actions={
          <Chip tone="dashed" icon={Lock}>
            Read-only in this demo
          </Chip>
        }
      />
      {q.isLoading ? (
        <div className="grid gap-4 md:grid-cols-2">
          <CardSkeleton lines={4} />
          <CardSkeleton lines={4} />
        </div>
      ) : q.error ? (
        <ErrorState error={q.error} onRetry={() => void q.refetch()} />
      ) : !q.data?.length ? (
        <EmptyState icon={BookMarked} title="No approved procedures" hint="Approved SOPs appear here once loaded." className="rounded-card border border-dashed border-stone bg-sand" />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {q.data.map((d) => (
            <Card key={d.version_id}>
              <CardHeader>
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <FileText className="size-4" aria-hidden /> {d.sop_title}
                  </CardTitle>
                  <p className="mt-0.5 text-[13px] text-ink-muted">
                    {d.process_area.replace(/_/g, " ")} · version {d.version_label}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <Chip tone="ok">Approved</Chip>
                  <a
                    href={`/api/v1/sops/${d.sop_id}/pdf`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[13px] font-semibold text-maroon hover:underline"
                  >
                    Open PDF
                  </a>
                </div>
              </CardHeader>
              <CardBody className="pt-0">
                <ul className="divide-y divide-stone/60 rounded-button border border-stone bg-white">
                  {d.sections.map((s) => (
                    <li key={s.section_id}>
                      <button
                        type="button"
                        onClick={() =>
                          setOpen({ section_id: s.section_id, version_id: d.version_id, sop_title: d.sop_title, version_label: d.version_label, section_anchor: s.section_anchor, section_title: s.section_title, excerpt: "" })
                        }
                        className="flex min-h-11 w-full items-center gap-3 px-3.5 py-2 text-left text-[14px] hover:bg-canvas"
                      >
                        <span className="w-10 shrink-0 font-bold text-maroon tabular">{s.section_anchor}</span>
                        <span className="text-ink">{s.section_title}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </CardBody>
            </Card>
          ))}
        </div>
      )}
      {open && <SopSectionDialog citation={open} open onOpenChange={(o) => !o && setOpen(null)} />}
    </div>
  );
}

export function InsightsPage() {
  const chat = useLumixChat();
  const askPattern = () => {
    chat.mutate({ message: "What keeps going wrong on Fridays? Which vendors are usually late?" });
  };
  return (
    <div className="space-y-5">
      <PageHeader crumbs={["Tools", "Insights"]} title="Insights" subtitle="Patterns from seeded store history — ask LumiX to explain them." />
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <BarChart3 className="size-4 text-maroon" aria-hidden /> Recurring patterns
          </CardTitle>
        </CardHeader>
        <CardBody className="space-y-4">
          <ul className="list-inside list-disc space-y-2 text-[14px] text-ink">
            <li>Late <strong>Regional Electronics Logistics</strong> trucks correlate with lower BOPIS on-time scores.</li>
            <li>Fitting-room call-outs appear in multiple past situations.</li>
            <li>Nov 19 conversion is unknown (door counter outage) — LumiX will say so honestly.</li>
          </ul>
          <Button variant="secondary" onClick={askPattern} disabled={chat.isPending}>
            <Sparkles className="text-orange" /> Ask LumiX to explain patterns
          </Button>
          {chat.data && <AnswerView answer={chat.data} />}
          <div className="flex flex-wrap items-center gap-3 border-t border-stone pt-4">
            <Chip tone="dashed">seed_demo history</Chip>
            <Button variant="secondary" asChild className="ml-auto">
              <Link to="/lead/audit">Audit trail</Link>
            </Button>
          </div>
        </CardBody>
      </Card>
    </div>
  );
}

export function NotFoundPage() {
  return (
    <div className="grid min-h-[60dvh] place-items-center px-4">
      <div className="max-w-md text-center">
        <Logo variant="mark" className="mx-auto h-12" />
        <Compass className="mx-auto mt-6 size-10 text-maroon" aria-hidden />
        <h1 className="mt-3 text-[28px] font-light text-ink">This page does not exist</h1>
        <p className="mt-1 text-[15px] text-ink-muted">
          The link may be old, or the page moved. Looking for <strong>presenter controls</strong>? Use the link below (sign in as the store lead first).
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          <Button asChild variant="secondary">
            <Link to="/login?quick=1&next=/lead/console">Presenter console</Link>
          </Button>
          <Button asChild>
            <Link to="/">Go to your home screen</Link>
          </Button>
        </div>
      </div>
    </div>
  );
}
