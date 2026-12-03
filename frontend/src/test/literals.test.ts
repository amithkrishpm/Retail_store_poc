import { describe, expect, it } from "vitest";
import { uiSourceFiles } from "./source-files";

/** UI code must stay generic: scenario facts come from the API, never from literals. */
const FORBIDDEN = [/\bASN-\d/, /\bTSK-[A-Z]/, /\bEMP-\d/, /\bDOCK-\d/, /\bRULE-\d/, /\bSIT-\d/, /\bPRP-\d/, /inbound_delay/, /\bMarcus\b/, /\bEmily\b/, /\bDavid\b/, /\bTyler\b/, /\bSarah\b/, /\bJames\b/];

describe("no scenario literals in UI code", () => {
  it("UI source contains no scenario IDs or names", () => {
    const hits = uiSourceFiles([".ts", ".tsx"]).flatMap((f) => FORBIDDEN.filter((re) => re.test(f.text)).map((re) => `${f.path} matches ${re}`));
    expect(hits).toEqual([]);
  });
});
