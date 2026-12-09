import { useEffect } from "react";
import { useLocation } from "react-router-dom";

/**
 * Resets window scroll when the page (or the walkthrough step) changes.
 * Query params that only open a sheet or filter a list (open, pickup, risk, view) never trigger it.
 */
export function ScrollToTop() {
  const { pathname, search } = useLocation();
  const step = new URLSearchParams(search).get("step") ?? "";
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0 });
  }, [pathname, step]);
  return null;
}