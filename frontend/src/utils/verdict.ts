import type { Verdict } from "../types/api";

export const verdictMeta: Record<Verdict, { label: string; cls: string; sentence: string }> = {
  SUPPORTED: { label: "Supported", cls: "text-verdict-supported border-verdict-supported", sentence: "Evidence currently supports this claim." },
  REFUTED: { label: "Refuted", cls: "text-verdict-refuted border-verdict-refuted", sentence: "Available evidence contradicts this claim." },
  NOT_ENOUGH_EVIDENCE: { label: "Not enough evidence", cls: "text-verdict-insufficient border-verdict-insufficient", sentence: "Insufficient reliable evidence was found." },
  CONFLICTING_EVIDENCE: { label: "Conflicting evidence", cls: "text-verdict-conflicting border-verdict-conflicting", sentence: "Reliable sources disagree on this claim." },
  POTENTIALLY_MISLEADING: { label: "Potentially misleading", cls: "text-verdict-conflicting border-verdict-conflicting", sentence: "The claim may be technically accurate but lacks important context." },
};
