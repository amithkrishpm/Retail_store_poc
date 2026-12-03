import { useQuery } from "@tanstack/react-query";
import { BookOpenCheck, Database, ExternalLink } from "lucide-react";
import { useState } from "react";
import { fetchSopSection } from "@/lib/api/queries";
import type { Citation, EvidenceRef } from "@/lib/api/types";
import { fmtTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../ui/dialog";
import { Skeleton, Tooltip } from "../ui/misc";

export function EvidenceChip({ evidence }: { evidence: EvidenceRef }) {
  return (
    <Tooltip content={`${evidence.source_label} · observed ${fmtTime(evidence.observed_at)}`}>
      <span
        tabIndex={0}
        className="inline-flex h-7 items-center gap-1.5 rounded-chip border border-stone bg-white px-2.5 text-[13px] font-semibold text-ink"
      >
        <Database className="size-3.5 text-info" aria-hidden />
        {evidence.source_label}
        <span className="font-medium text-ink-muted tabular">{fmtTime(evidence.observed_at)}</span>
      </span>
    </Tooltip>
  );
}

export function SopSectionDialog({ citation, open, onOpenChange }: { citation: Citation; open: boolean; onOpenChange: (o: boolean) => void }) {
  const q = useQuery({
    queryKey: ["sop", citation.version_id, citation.section_id],
    queryFn: () => fetchSopSection(citation.version_id, citation.section_id),
    enabled: open,
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="md">
        <DialogHeader>
          <p className="text-[13px] font-semibold text-maroon">
            {citation.sop_title} · {citation.version_label}
          </p>
          <DialogTitle className="mt-1">
            {citation.section_anchor} · {citation.section_title}
          </DialogTitle>
          <DialogDescription>Approved standard operating procedure</DialogDescription>
        </DialogHeader>
        <DialogBody>
          {q.isLoading ? (
            <div className="space-y-2">
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-4/5" />
            </div>
          ) : (
            <p className="rounded-button border-l-4 border-red bg-sand px-4 py-3 text-[16px] leading-7 text-ink">{q.data?.body_text ?? citation.excerpt}</p>
          )}
        </DialogBody>
      </DialogContent>
    </Dialog>
  );
}

export function CitationCard({ citation, large, className }: { citation: Citation; large?: boolean; className?: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <div className={cn("rounded-button border border-stone bg-white p-3.5", className)}>
        <div className="flex items-start gap-2.5">
          <BookOpenCheck className="mt-0.5 size-4 shrink-0 text-maroon" aria-hidden />
          <div className="min-w-0 flex-1">
            <p className={cn("font-semibold text-ink", large ? "text-[16px]" : "text-[14px]")}>{citation.sop_title}</p>
            <p className="text-[13px] font-semibold text-maroon">
              {citation.version_label} · {citation.section_anchor} {citation.section_title}
            </p>
            <p className={cn("mt-1.5 line-clamp-2 text-ink-muted", large ? "text-[16px]" : "text-[14px]")}>{citation.excerpt}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="mt-2 inline-flex min-h-11 items-center gap-1.5 rounded-button px-1 text-[14px] font-semibold text-info hover:underline"
        >
          Open source <ExternalLink className="size-3.5" aria-hidden />
        </button>
      </div>
      <SopSectionDialog citation={citation} open={open} onOpenChange={setOpen} />
    </>
  );
}
