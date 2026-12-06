import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

const MOCK_HEALTH = {
  overall_status: "DEGRADED_LOCAL_FALLBACK",
  api_status: "HEALTHY",
  ai_connection_status: "GEMINI_NOT_CONFIGURED",
  execution_mode: "local",
  storage_mode: "local",
  checked_at_utc: "2026-12-03T19:00:00Z",
  live_services_count: 0,
  total_services_count: 5,
  services: {
    mongodb: {
      service: "mongodb",
      status: "LOCAL_FALLBACK",
      live_connected: false,
      fallback_active: true,
      latency_ms: 0.2,
      endpoint: "mongodb://localhost:27017",
      detail: "Using local JSON mirror.",
    },
    cassandra: {
      service: "cassandra",
      status: "LOCAL_FALLBACK",
      live_connected: false,
      fallback_active: true,
      latency_ms: 0.1,
      endpoint: "127.0.0.1:9042",
      detail: "Using local SQLite mirror.",
    },
    hdfs: {
      service: "hdfs",
      status: "LOCAL_FALLBACK",
      live_connected: false,
      fallback_active: true,
      latency_ms: 1.5,
      endpoint: "http://localhost:9870",
      detail: "Using local HDFS mirror.",
    },
    spark: {
      service: "spark",
      status: "LOCAL_FALLBACK",
      live_connected: false,
      fallback_active: true,
      latency_ms: 1.2,
      endpoint: "local[2]",
      detail: "Using local Parquet engine.",
    },
    gemini: {
      service: "gemini",
      status: "NOT_CONFIGURED",
      ai_connection_status: "GEMINI_NOT_CONFIGURED",
      live_connected: false,
      fallback_active: true,
      latency_ms: 0.2,
      endpoint: "google-genai/gemini-4-hydrogen",
      detail: "GEMINI_API_KEY not configured.",
    },
  },
};

const MOCK_OVERVIEW = {
  generated_at_utc: "2026-12-03T19:00:00Z",
  countries_monitored: 135,
  sdg3d2_indicators: [
    {
      source_domain: "WHO_GHO_INDICATOR",
      indicator_code: "AMR_INFECT_ECOLI",
      indicator_name: "Proportion of bloodstream infection due to E. coli 3GCR",
      pathogen: "Escherichia coli",
      antibiotic: "Third-generation cephalosporins",
      specimen_type: "Bloodstream",
      aggregation_method: "country_median_iqr_no_isolate_denominator",
      has_isolate_denominator: false,
      latest_year: 2023,
      reporting_countries_latest: 68,
      total_observations: 506,
      global_median_pct: 41.2,
      global_q1_pct: 16.5,
      global_q3_pct: 64.1,
      global_weighted_pct: null,
      total_tested_isolates_latest: null,
      latest_who_publication_date: "2025-10-22T14:28:29.95+02:00",
    },
  ],
  gasp_antibiotic_summaries: [
    {
      source_domain: "WHO_GHO_GASP_PAIRED",
      indicator_code: "WHO_GASP_ANTIBIOTIC_CIP",
      indicator_name: "WHO-GASP N. gonorrhoeae — Ciprofloxacin",
      pathogen: "Neisseria gonorrhoeae",
      antibiotic: "Ciprofloxacin",
      specimen_type: "Genital / Gonococcal (WHO-GASP)",
      aggregation_method: "denominator_weighted_pooled_rate",
      has_isolate_denominator: true,
      latest_year: 2022,
      reporting_countries_latest: 52,
      total_observations: 615,
      global_median_pct: null,
      global_q1_pct: null,
      global_q3_pct: null,
      global_weighted_pct: 58.4,
      total_tested_isolates_latest: 18420,
      latest_who_publication_date: "2026-01-05T15:34:33.693+01:00",
    },
  ],
  glass_lab_records_count: 0,
  glass_lab_notice: "0 WHO GLASS lab exports imported yet (no synthetic records fabricated).",
  alert_summary: { total_actionable: 193, CRITICAL: 22, HIGH: 29, ELEVATED: 142, OPEN: 193 },
  aware_catalog_breakdown: { Access: 87, Watch: 141, Reserve: 29 },
  bppl_priority_breakdown: { CRITICAL: 4, HIGH: 7, MEDIUM: 4 },
  top_critical_alerts: [
    {
      alert_id: "AMR-BEFC4CFF1E43",
      severity: "CRITICAL",
      amr_risk_index: 85.41,
      source_domain: "WHO_GHO_INDICATOR",
      country_code: "OMN",
      country_name: "Oman",
      who_region_code: "EMR",
      pathogen: "Staphylococcus aureus",
      antibiotic: "Methicillin / Oxacillin (MRSA)",
      latest_year: 2023,
      latest_resistance_pct: 100.0,
      trend_slope_pp_per_yr: 6.56,
      anomaly_z_score: 7.2,
      confidence_tier: "HIGH",
      triage_status: "OPEN",
    },
  ],
  methodology_reference: "docs/METHODOLOGY.md",
};

const MOCK_GEO = {
  provenance: {
    source_domain: "WHO_GHO_INDICATOR",
    aggregation_method: "country_median_iqr_no_isolate_denominator",
    has_isolate_denominator: false,
    note: "Homogeneous geographic view for AMR_INFECT_ECOLI.",
    latest_who_publication_date: "2025-10-22T14:28:29.95+02:00",
  },
  indicator_or_stratum: "AMR_INFECT_ECOLI",
  year_filter: null,
  countries_count: 1,
  countries: [
    {
      country_code: "OMN",
      country_name: "Oman",
      who_region_code: "EMR",
      who_region_name: "Eastern Mediterranean",
      year: 2023,
      resistance_pct: 61.5,
      amr_risk_index: 78.2,
      severity: "CRITICAL",
      has_isolate_denominator: false,
      n_tested: null,
      wilson_ci95_low_pct: null,
      wilson_ci95_high_pct: null,
      denominator_status: "NO_ISOLATE_DENOMINATOR",
      who_publication_date: "2025-10-22T14:28:29.95+02:00",
    },
  ],
  regional_summary: [],
};

describe("AMR-INTEL Phase 4 Frontend", () => {
  beforeEach(() => {
    window.localStorage.clear();
    document.documentElement.classList.add("dark");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const respond = (body: unknown) =>
          new Response(JSON.stringify(body), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        if (url.includes("/health")) return respond(MOCK_HEALTH);
        if (url.includes("/overview")) return respond(MOCK_OVERVIEW);
        if (url.includes("/surveillance/geo")) return respond(MOCK_GEO);
        if (url.includes("/surveillance/trends"))
          return respond({
            provenance: MOCK_GEO.provenance,
            filters_applied: {},
            total_points: 1,
            series: [],
            global_yearly_summary: [{ year: 2023, countries: 68, median_pct: 41.2, q1_pct: 16.5, q3_pct: 64.1 }],
          });
        return respond({});
      })
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("opens on the cinematic landing page first and transitions cleanly into Command Overview and back", async () => {
    const user = userEvent.setup();
    render(<App initialEntries={["/"]} />);

    expect(screen.getByText(/THE FUTURE OF/i)).toBeInTheDocument();
    expect(screen.getByText(/AMR SURVEILLANCE/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Detect Patterns\. Understand Resistance\. Enable Earlier Action\./i)
    ).toBeInTheDocument();
    expect(screen.getByText("DATA-DRIVEN")).toBeInTheDocument();
    expect(screen.getByText("AI-POWERED")).toBeInTheDocument();
    expect(screen.getByText("GLOBAL PERSPECTIVE")).toBeInTheDocument();

    const enterBtn = screen.getByRole("button", { name: /ENTER AMR-INTEL/i });
    await user.click(enterBtn);
    expect(screen.getByText(/INITIALIZING/i)).toBeInTheDocument();

    await waitFor(
      () => {
        expect(screen.getByText("Command Overview")).toBeInTheDocument();
      },
      { timeout: 2500 }
    );

    const backHomeBtn = screen.getByRole("button", { name: /Back to Home/i });
    await user.click(backHomeBtn);
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /ENTER AMR-INTEL/i })).toBeInTheDocument();
    });
  });

  it("renders Dark Clinical Command Center by default and toggles to Light Clinical Mode", async () => {
    const user = userEvent.setup();
    render(<App initialEntries={["/app/overview"]} />);

    expect(document.documentElement.classList.contains("dark")).toBe(true);
    const toggleBtn = screen.getByRole("button", { name: /Switch to Light Clinical Mode/i });
    await user.click(toggleBtn);
    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(screen.getByRole("button", { name: /Switch to Dark Clinical Command Center/i })).toBeInTheDocument();
  });

  it("displays honest LOCAL FALLBACK and NOT CONFIGURED statuses inside the Live Service Probes panel", async () => {
    const user = userEvent.setup();
    render(<App initialEntries={["/app/overview"]} />);
    await waitFor(() => {
      expect(screen.getByText("DEGRADED_LOCAL_FALLBACK")).toBeInTheDocument();
    });
    // Open Live Service Probes panel in top bar
    await user.click(screen.getByRole("button", { name: /Toggle Live Service Probes panel/i }));
    const panel = within(screen.getByRole("dialog", { name: "Live Service Probes" }));
    expect(panel.getByText("LIVE SERVICE PROBES")).toBeInTheDocument();
    expect(panel.getByText("MongoDB")).toBeInTheDocument();
    expect(panel.getByText("Cassandra")).toBeInTheDocument();
    expect(panel.getByText("HDFS")).toBeInTheDocument();
    expect(panel.getByText("Spark")).toBeInTheDocument();
    expect(panel.getByText("Gemini")).toBeInTheDocument();
    expect(panel.getAllByText("LOCAL FALLBACK").length).toBe(4);
    expect(panel.getAllByText("NOT CONFIGURED").length).toBe(1);
  });

  it("renders strictly separated WHO GHO SDG 3.d.2, WHO-GASP weighted summaries, and honest 0 GLASS lab notice", async () => {
    render(<App initialEntries={["/app/overview"]} />);
    await waitFor(() => {
      expect(screen.getByText("AMR_INFECT_ECOLI")).toBeInTheDocument();
    });
    expect(screen.getAllByText(/WHO GHO SDG 3\.d\.2/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Ciprofloxacin/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/0 imported • No synthetic rows/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Oman \(OMN\)/i).length).toBeGreaterThan(0);
  });

  it("opens the Gemini AMR Copilot drawer from the top command bar", async () => {
    const user = userEvent.setup();
    render(<App initialEntries={["/app/overview"]} />);
    const btn = screen.getByRole("button", { name: /^Copilot$/i });
    await user.click(btn);
    expect(screen.getByLabelText("Gemini AMR Copilot Drawer")).toBeInTheDocument();
    expect(screen.getByText(/Backend-Grounded • Zero Fabricated Metrics/i)).toBeInTheDocument();
  });

  it("attaches AbortController signal and surfaces clean error on API timeout", async () => {
    const { api } = await import("../services/api");
    let capturedSignal: AbortSignal | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        capturedSignal = init?.signal ?? undefined;
        throw new DOMException("The operation was aborted.", "AbortError");
      })
    );

    await expect(api.getHealth()).rejects.toThrow(/timed out/i);
    expect(capturedSignal).toBeInstanceOf(AbortSignal);
  });

  it("normalizes VITE_API_BASE_URL cleanly across relative, full HTTPS, and bare Render service hostnames", async () => {
    const { normalizeApiBase } = await import("../services/api");
    expect(normalizeApiBase(undefined)).toBe("/api/v1");
    expect(normalizeApiBase("")).toBe("/api/v1");
    expect(normalizeApiBase("https://amr-intel-api.onrender.com")).toBe(
      "https://amr-intel-api.onrender.com/api/v1"
    );
    expect(normalizeApiBase("https://amr-intel-api.onrender.com/api/v1/")).toBe(
      "https://amr-intel-api.onrender.com/api/v1"
    );
    expect(normalizeApiBase("amr-intel-api.onrender.com")).toBe(
      "https://amr-intel-api.onrender.com/api/v1"
    );
    expect(normalizeApiBase("amr-intel-api")).toBe(
      "https://amr-intel-api.onrender.com/api/v1"
    );
  });
});
