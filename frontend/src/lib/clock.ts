import { useEffect, useState } from "react";
import { useClockQuery } from "./api/queries";

/**
 * The logical scenario clock mirrored from GET /clock (never the wall clock for decisions).
 * While the server clock is running, the client interpolates from the moment it last fetched.
 */
export function useLogicalNow(): { nowMs: number | null; mode: string | null; loading: boolean } {
  const { data, dataUpdatedAt, isLoading } = useClockQuery();
  const [tick, setTick] = useState(0);
  const running = data?.mode === "running";

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setTick((t) => t + 1), 1000);
    return () => clearInterval(id);
  }, [running]);

  if (!data) return { nowMs: null, mode: null, loading: isLoading };
  const base = new Date(data.logical_now).getTime();
  // tick forces re-render; elapsed time is measured against when the API value arrived.
  void tick;
  const nowMs = running ? base + (performance.timeOrigin + performance.now() - dataUpdatedAt) : base;
  return { nowMs, mode: data.mode, loading: false };
}
