import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  ChevronDown,
  ChevronUp,
  FileText,
  Loader2,
  Send,
  Sparkles,
  User,
} from "lucide-react";
import { api } from "../services/api";
import type { AiConnectionStatus, GroundedAiResponse } from "../types/api";
import { GlassCard } from "../components/common/GlassCard";
import { MarkdownRenderer } from "../components/common/MarkdownRenderer";
import { AiConnectionStatusBadge, AiResponseStatusStrip } from "../components/common/StatusBadge";
import { PageTransition } from "../components/layout/PageTransition";

interface ChatTurn {
  role: "user" | "assistant";
  text: string;
  aiMode?: string;
  aiConnectionStatus?: AiConnectionStatus;
  geminiInvoked?: boolean;
  modelUsed?: string;
  cacheHit?: boolean;
  notice?: string | null;
  evidence?: Record<string, unknown>;
}

const STARTERS = [
  "Summarize verified MRSA anomalies in Oman.",
  "Compare WHO-GASP Ciprofloxacin vs Ceftriaxone weighted rates.",
  "Which WHO regions show the highest E. coli 3GCR median?",
];

const TypingIndicator: React.FC = () => (
  <div className="inline-flex items-center gap-1.5 py-1" aria-label="Streaming response">
    {[0, 0.2, 0.4].map((delay) => (
      <span
        key={delay}
        className="typing-dot h-1.5 w-1.5 rounded-full bg-accent"
        style={{ animationDelay: `${delay}s` }}
      />
    ))}
    <span className="ml-1.5 font-mono text-[10px] text-muted">Querying verified WHO telemetry</span>
  </div>
);

export const AiStudioPage: React.FC<{
  aiConnectionStatus?: AiConnectionStatus;
}> = ({ aiConnectionStatus = "GEMINI_NOT_CONFIGURED" }) => {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [expandedEvidence, setExpandedEvidence] = useState<number | null>(null);
  const [actionBusy, setActionBusy] = useState<"briefing" | "report" | null>(null);
  const [cached, setCached] = useState<GroundedAiResponse[]>([]);

  const loadCached = async () => {
    try {
      const res = await api.listCachedBriefings(6);
      setCached(res.items);
    } catch {
      // non-fatal
    }
  };

  useEffect(() => {
    loadCached();
  }, []);

  const askCopilot = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed || streaming) return;
    setQuestion("");
    setStreaming(true);

    setMessages((prev) => [
      ...prev,
      { role: "user", text: trimmed },
      { role: "assistant", text: "" },
    ]);

    try {
      await api.streamCopilot(
        { question: trimmed },
        {
          onMetadata: (meta) => {
            setMessages((prev) => {
              if (!prev.length) return prev;
              const idx = prev.length - 1;
              const copy = prev.slice();
              copy[idx] = {
                ...copy[idx],
                aiMode: meta.ai_mode ? String(meta.ai_mode) : undefined,
                aiConnectionStatus:
                  (meta.ai_connection_status as AiConnectionStatus) || aiConnectionStatus,
                geminiInvoked: Boolean(meta.gemini_invoked),
                modelUsed: meta.model_used ? String(meta.model_used) : undefined,
                cacheHit: Boolean(meta.cache_hit),
                notice: meta.notice ? String(meta.notice) : null,
              };
              return copy;
            });
          },
          onChunk: (chunk) => {
            setMessages((prev) => {
              if (!prev.length) return prev;
              const idx = prev.length - 1;
              const copy = prev.slice();
              copy[idx] = { ...copy[idx], text: copy[idx].text + chunk };
              return copy;
            });
          },
          onDone: (payload) => {
            setMessages((prev) => {
              if (!prev.length) return prev;
              const idx = prev.length - 1;
              const copy = prev.slice();
              copy[idx] = {
                ...copy[idx],
                evidence: (payload.grounded_evidence as Record<string, unknown>) || undefined,
              };
              return copy;
            });
            loadCached();
          },
        }
      );
    } finally {
      setStreaming(false);
    }
  };

  const runQuickBriefing = async () => {
    if (actionBusy || streaming) return;
    setActionBusy("briefing");
    setMessages((prev) => [
      ...prev,
      { role: "user", text: "Generate Surveillance Briefing (SDG 3.d.2 MRSA)" },
      { role: "assistant", text: "" },
    ]);
    try {
      await api.streamBriefing(
        { source_domain: "WHO_GHO_INDICATOR", indicator_code: "AMR_INFECT_MRSA" },
        {
          onMetadata: (meta) => {
            setMessages((prev) => {
              const idx = prev.length - 1;
              const copy = prev.slice();
              copy[idx] = {
                ...copy[idx],
                aiMode: meta.ai_mode ? String(meta.ai_mode) : undefined,
                aiConnectionStatus:
                  (meta.ai_connection_status as AiConnectionStatus) || aiConnectionStatus,
                geminiInvoked: Boolean(meta.gemini_invoked),
                modelUsed: meta.model_used ? String(meta.model_used) : undefined,
                cacheHit: Boolean(meta.cache_hit),
                notice: meta.notice ? String(meta.notice) : null,
              };
              return copy;
            });
          },
          onChunk: (chunk) => {
            setMessages((prev) => {
              const idx = prev.length - 1;
              const copy = prev.slice();
              copy[idx] = { ...copy[idx], text: copy[idx].text + chunk };
              return copy;
            });
          },
          onDone: (payload) => {
            setMessages((prev) => {
              const idx = prev.length - 1;
              const copy = prev.slice();
              copy[idx] = {
                ...copy[idx],
                evidence: (payload.grounded_evidence as Record<string, unknown>) || undefined,
              };
              return copy;
            });
            loadCached();
          },
        }
      );
    } finally {
      setActionBusy(null);
    }
  };

  const runExecutiveReport = async () => {
    if (actionBusy || streaming) return;
    setActionBusy("report");
    try {
      const res = await api.createExecutiveReport({ audience: "EXECUTIVE_SUMMARY" });
      setMessages((prev) => [
        ...prev,
        { role: "user", text: "Generate Global Executive Surveillance Report" },
        {
          role: "assistant",
          text: res.content_markdown,
          aiMode: res.ai_mode,
          aiConnectionStatus: res.ai_connection_status,
          geminiInvoked: res.gemini_invoked,
          modelUsed: res.model_used,
          cacheHit: res.cache_hit,
          notice: res.notice,
          evidence: res.grounded_evidence,
        },
      ]);
      loadCached();
    } finally {
      setActionBusy(null);
    }
  };

  return (
    <PageTransition>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Primary Full-Focus Copilot Conversation */}
        <GlassCard className="flex min-h-[72vh] flex-col lg:col-span-8" accentTop="cyan">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3.5">
            <div className="flex items-center gap-2.5">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-accent/15 text-accent">
                <Sparkles className="h-4 w-4" />
              </div>
              <div>
                <h2 className="font-display text-sm font-semibold text-ink">
                  AMR Epidemiological Copilot
                </h2>
                <p className="font-mono text-[10px] text-muted">
                  Backend-grounded • Zero fabricated metrics
                </p>
              </div>
            </div>
            <AiConnectionStatusBadge status={aiConnectionStatus} compact />
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {messages.length === 0 && (
              <div className="flex h-full flex-col items-center justify-center py-10 text-center">
                <motion.div
                  initial={{ scale: 0.92, opacity: 0 }}
                  animate={{ scale: 1, opacity: 1 }}
                  transition={{ duration: 0.35 }}
                  className="mb-3 rounded-2xl border border-accent/30 bg-accent/10 p-3.5 text-accent shadow-lg shadow-cyan-500/10"
                >
                  <Sparkles className="h-6 w-6" />
                </motion.div>
                <h3 className="font-display text-base font-semibold text-ink">
                  Ask AMR-INTEL
                </h3>
                <div className="mt-5 flex max-w-xl flex-wrap justify-center gap-2">
                  {STARTERS.map((s) => (
                    <motion.button
                      key={s}
                      type="button"
                      whileHover={{ y: -2 }}
                      whileTap={{ scale: 0.98 }}
                      onClick={() => askCopilot(s)}
                      className="rounded-xl border border-line bg-elevated/55 px-3.5 py-2 text-xs text-ink transition hover:border-accent/50 hover:bg-elevated"
                    >
                      {s}
                    </motion.button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.24 }}
                className={`flex items-start gap-2.5 ${
                  m.role === "user" ? "flex-row-reverse" : "flex-row"
                }`}
              >
                <div
                  className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border ${
                    m.role === "user"
                      ? "border-accent/40 bg-accent/15 text-accent"
                      : "border-line bg-elevated text-accent"
                  }`}
                >
                  {m.role === "user" ? (
                    <User className="h-3.5 w-3.5" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
                </div>

                <div
                  className={`max-w-[86%] rounded-2xl p-4 ${
                    m.role === "user"
                      ? "border border-accent/35 bg-accent/10 text-xs text-ink"
                      : "flex-1 border border-line bg-elevated/45"
                  }`}
                >
                  {m.role === "assistant" && (m.aiConnectionStatus || m.aiMode) && (
                    <AiResponseStatusStrip
                      aiMode={m.aiMode}
                      aiConnectionStatus={m.aiConnectionStatus}
                      geminiInvoked={m.geminiInvoked}
                      cacheHit={m.cacheHit}
                      modelUsed={m.modelUsed}
                      notice={m.notice}
                    />
                  )}

                  {m.role === "assistant" ? (
                    m.text ? (
                      <MarkdownRenderer content={m.text} />
                    ) : (
                      <TypingIndicator />
                    )
                  ) : (
                    <p>{m.text}</p>
                  )}

                  {m.evidence && (
                    <div className="mt-3 border-t border-line/70 pt-2">
                      <button
                        type="button"
                        onClick={() => setExpandedEvidence(expandedEvidence === i ? null : i)}
                        className="inline-flex items-center gap-1 font-mono text-[10px] text-accent hover:underline"
                      >
                        {expandedEvidence === i ? (
                          <ChevronUp className="h-3 w-3" />
                        ) : (
                          <ChevronDown className="h-3 w-3" />
                        )}
                        Verified Evidence
                      </button>
                      {expandedEvidence === i && (
                        <pre className="mt-2 max-h-48 overflow-auto rounded-lg border border-line bg-canvas p-2.5 font-mono text-[10px] text-muted">
                          {JSON.stringify(m.evidence, null, 2)}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              </motion.div>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              askCopilot(question);
            }}
            className="border-t border-line p-4"
          >
            <div className="flex items-center gap-2 rounded-xl border border-line bg-elevated/55 p-1.5 transition focus-within:border-accent focus-within:ring-2 focus-within:ring-accent/20">
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about countries, resistance trends, or early warnings..."
                className="flex-1 bg-transparent px-3 py-1.5 text-xs text-ink placeholder:text-muted focus:outline-none"
              />
              <button
                type="submit"
                disabled={streaming || !question.trim()}
                aria-label="Send message"
                className="inline-flex items-center justify-center rounded-lg bg-accent p-2 text-slate-950 transition hover:opacity-90 disabled:opacity-40"
              >
                {streaming ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Send className="h-4 w-4" />
                )}
              </button>
            </div>
          </form>
        </GlassCard>

        {/* Compact Quick-Action & Cache Rail */}
        <div className="space-y-4 lg:col-span-4">
          <GlassCard className="p-4 space-y-2.5" accentTop="emerald" delay={0.05}>
            <h3 className="font-mono text-[10px] font-semibold uppercase tracking-wider text-muted">
              One-Click Briefings
            </h3>
            <motion.button
              type="button"
              whileHover={{ y: -1 }}
              whileTap={{ scale: 0.99 }}
              onClick={runQuickBriefing}
              disabled={actionBusy !== null || streaming}
              className="flex w-full items-center justify-between rounded-xl border border-accent/35 bg-accent/10 px-3.5 py-2.5 text-xs font-semibold text-accent transition hover:bg-accent/20 disabled:opacity-50"
            >
              <span className="inline-flex items-center gap-2">
                <Sparkles className="h-3.5 w-3.5" />
                Stream MRSA Briefing
              </span>
              {actionBusy === "briefing" && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            </motion.button>

            <motion.button
              type="button"
              whileHover={{ y: -1 }}
              whileTap={{ scale: 0.99 }}
              onClick={runExecutiveReport}
              disabled={actionBusy !== null || streaming}
              className="flex w-full items-center justify-between rounded-xl border border-bio/35 bg-bio/10 px-3.5 py-2.5 text-xs font-semibold text-bio transition hover:bg-bio/20 disabled:opacity-50"
            >
              <span className="inline-flex items-center gap-2">
                <FileText className="h-3.5 w-3.5" />
                Executive Report
              </span>
              {actionBusy === "report" && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
            </motion.button>
          </GlassCard>

          <GlassCard className="p-4 space-y-2.5" delay={0.1}>
            <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-muted">
              <span>Cached Briefings</span>
              <span>{cached.length}</span>
            </div>
            <div className="space-y-2">
              {cached.map((item) => (
                <button
                  key={item.cache_key}
                  type="button"
                  onClick={() =>
                    setMessages((prev) => [
                      ...prev,
                      {
                        role: "assistant",
                        text: item.content_markdown,
                        aiMode: item.ai_mode,
                        aiConnectionStatus: item.ai_connection_status,
                        geminiInvoked: item.gemini_invoked,
                        modelUsed: item.model_used,
                        cacheHit: true,
                        notice: item.notice,
                        evidence: item.grounded_evidence,
                      },
                    ])
                  }
                  className="w-full rounded-xl border border-line/70 bg-elevated/35 p-3 text-left transition hover:border-accent/40 hover:bg-elevated/60"
                >
                  <div className="flex items-center justify-between font-mono text-[10px]">
                    <span className="font-semibold text-accent">{item.feature}</span>
                    <span className="text-muted">{item.generated_at_utc.slice(11, 16)}Z</span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] text-muted">
                    {item.content_markdown.replace(/[#*`]/g, "")}
                  </p>
                </button>
              ))}
            </div>
          </GlassCard>
        </div>
      </div>
    </PageTransition>
  );
};
