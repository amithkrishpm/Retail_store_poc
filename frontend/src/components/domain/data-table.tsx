import { ArrowDown, ArrowUp, Search } from "lucide-react";
import { Fragment, useMemo, useState } from "react";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/domain/states";
import { Input } from "@/components/ui/misc";
import { cn } from "@/lib/utils";

export interface Column<T> {
  key: string;
  header: string;
  cell: (row: T) => React.ReactNode;
  sort?: (row: T) => string | number;
  className?: string;
  hideBelow?: "md" | "lg";
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  loading,
  error,
  onRetry,
  search,
  empty,
  onRowClick,
  expand,
  label,
  /** Applied before column sort so urgent rows (e.g. at-risk pickups) stay on top. */
  tieBreakSort,
  rowClassName,
}: {
  rows: T[] | undefined;
  columns: Column<T>[];
  rowKey: (row: T) => string;
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  search?: (row: T) => string;
  empty: { title: string; hint: string };
  onRowClick?: (row: T) => void;
  expand?: (row: T) => React.ReactNode;
  label: string;
  tieBreakSort?: (a: T, b: T) => number;
  rowClassName?: (row: T) => string | undefined;
}) {
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const shown = useMemo(() => {
    let r = rows ?? [];
    if (search && q) r = r.filter((x) => search(x).toLowerCase().includes(q.toLowerCase()));
    const col = sort && columns.find((c) => c.key === sort.key);
    r = [...r].sort((a, b) => {
      const tie = tieBreakSort?.(a, b) ?? 0;
      if (tie !== 0) return tie;
      if (col?.sort && sort) {
        const va = col.sort(a);
        const vb = col.sort(b);
        return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir;
      }
      return 0;
    });
    return r;
  }, [rows, q, sort, columns, search, tieBreakSort]);

  if (loading) return <CardSkeleton lines={6} />;
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  const hide = (c: Column<T>) => (c.hideBelow === "md" ? "hidden md:table-cell" : c.hideBelow === "lg" ? "hidden lg:table-cell" : "");
  const interactive = !!(onRowClick || expand);

  return (
    <div className="space-y-3">
      {search && (
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted" aria-hidden />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search" aria-label={`Search ${label}`} className="h-10 pl-9" />
        </div>
      )}
      {shown.length === 0 ? (
        <EmptyState title={empty.title} hint={q ? "No rows match your search." : empty.hint} className="rounded-card border border-dashed border-stone bg-sand" />
      ) : (
        <div className="overflow-x-auto rounded-card border border-stone bg-white">
          <table className="w-full text-left" aria-label={label}>
            <thead className="bg-sand text-[12px] font-bold uppercase tracking-[0.04em] text-ink-muted">
              <tr>
                {columns.map((c) => (
                  <th key={c.key} scope="col" className={cn("px-3 py-3 first:pl-5 last:pr-5", hide(c), c.className)} aria-sort={sort?.key === c.key ? (sort.dir === 1 ? "ascending" : "descending") : undefined}>
                    {c.sort ? (
                      <button type="button" onClick={() => setSort((s) => (s?.key === c.key ? { key: c.key, dir: s.dir === 1 ? -1 : 1 } : { key: c.key, dir: 1 }))} className="inline-flex items-center gap-1 uppercase hover:text-ink">
                        {c.header}
                        {sort?.key === c.key && (sort.dir === 1 ? <ArrowUp className="size-3" /> : <ArrowDown className="size-3" />)}
                      </button>
                    ) : (
                      c.header
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {shown.map((r) => {
                const k = rowKey(r);
                const isOpen = open === k;
                return (
                  <Fragment key={k}>
                    <tr
                      tabIndex={interactive ? 0 : undefined}
                      aria-expanded={expand ? isOpen : undefined}
                      onClick={() => (expand ? setOpen(isOpen ? null : k) : onRowClick?.(r))}
                      onKeyDown={(e) => e.key === "Enter" && (expand ? setOpen(isOpen ? null : k) : onRowClick?.(r))}
                      className={cn("border-t border-stone/60 text-[14px] text-ink", interactive && "cursor-pointer hover:bg-canvas focus-visible:bg-canvas", isOpen && "bg-canvas", rowClassName?.(r))}
                    >
                      {columns.map((c) => (
                        <td key={c.key} className={cn("px-3 py-3 align-middle first:pl-5 last:pr-5", hide(c), c.className)}>
                          {c.cell(r)}
                        </td>
                      ))}
                    </tr>
                    {expand && isOpen && (
                      <tr className="bg-canvas">
                        <td colSpan={columns.length} className="px-5 pb-4">
                          {expand(r)}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
