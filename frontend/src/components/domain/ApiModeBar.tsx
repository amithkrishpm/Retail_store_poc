import { useEffect, useState } from "react";
import { USE_MOCK_API } from "@/lib/api/client";

/** Shown when the live API is missing LumiX chat routes (stale backend process). */
export function ApiModeBar() {
  const [stale, setStale] = useState(false);
  useEffect(() => {
    if (USE_MOCK_API) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/ready");
        const j = (await res.json()) as { api_features?: string[] };
        if (!cancelled && !j.api_features?.includes("assistant_chat")) setStale(true);
      } catch {
        if (!cancelled) setStale(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  if (USE_MOCK_API) {
    return (
      <div className="bg-amber/90 text-center text-[12px] font-semibold text-ink py-1" role="status">
        Frontend mock API (MSW) — set VITE_API_MOCK=false in frontend/.env.local and restart Vite for PostgreSQL + LumiX.
      </div>
    );
  }
  const apiPort = import.meta.env.VITE_DEV_API_PORT || "8000";
  if (stale) {
    return (
      <div className="bg-red text-center text-[12px] font-semibold text-white py-1.5 px-2" role="alert">
        API proxy is hitting old backend on :{apiPort}. Run backend on 8010 (
        <code className="font-mono">.\scripts\run_backend.ps1 -Port 8010</code>
        ), set <code className="font-mono">VITE_DEV_API_PORT=8010</code> in frontend/.env.local, restart Vite.
      </div>
    );
  }
  return (
    <div className="bg-success-tint text-center text-[12px] font-semibold text-success-ink py-1" role="status">
      Live API · PostgreSQL + LumiX (proxied to :{apiPort})
    </div>
  );
}