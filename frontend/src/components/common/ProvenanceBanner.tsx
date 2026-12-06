import React from "react";
import { ShieldCheck } from "lucide-react";
import type { ProvenanceNote } from "../../types/api";

export const ProvenanceBanner: React.FC<{ provenance: ProvenanceNote }> = ({ provenance }) => {
  return (
    <div
      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line/80 bg-elevated/35 px-3 py-1.5 font-mono text-[10px] text-muted"
      title={provenance.note}
    >
      <div className="flex items-center gap-2">
        <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-accent" />
        <span className="font-semibold text-accent">{provenance.source_domain}</span>
        <span>•</span>
        <span>
          {provenance.has_isolate_denominator
            ? "Weighted (Σr/Σn) + Wilson 95% CI"
            : "Country Median & IQR (No raw denominators)"}
        </span>
      </div>
      {provenance.latest_who_publication_date && (
        <span>WHO {provenance.latest_who_publication_date.slice(0, 10)}</span>
      )}
    </div>
  );
};
