import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, ChevronUp, Loader2, Send, Sparkles, User, X } from "lucide-react";
import { api } from "../../services/api";
import type { AiConnectionStatus } from "../../types/api";
import { MarkdownRenderer } from "../common/MarkdownRenderer";
import { AiConnectionStatusBadge, AiResponseStatusStrip } from "../common/StatusBadge";

interface CopilotMessage {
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

const SUGGESTED_PROMPTS = [
  "Summarize verified MRSA anomalies in Oman.",
  "Compare WHO-GASP Ciprofloxacin vs Ceftriaxone weighted rates.",
  "Which WHO regions show the highest 3GCR E. coli burden?",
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
    <span className="ml-1 font-mono text-[10px] text-muted">Analyzing verified data</span>
  </div>
);

export const GeminiCopilotDrawer: React.FC<{
  open: boolean;
  onClose: () => void;
  aiConnectionStatus?: AiConnectionStatus;
}> = ({ open, onClose, aiConnectionStatus = "GEMINI_NOT_CONFIGURED" }) => {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<CopilotMessage[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

  const sendQuestion = async (q: string) => {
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
              const lastIdx = prev.length - 1;
              const last = prev[lastIdx];
              if (last.role !== "assistant") return prev;
              const copy = prev.slice();
              copy[lastIdx] = {
                ...last,
                aiMode: meta.ai_mode ? String(meta.ai_mode) : undefined,
                aiConnectionStatus: (meta.ai_connection_status as AiConnectionStatus) || aiConnectionStatus,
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
              const lastIdx = prev.length - 1;
              const last = prev[lastIdx];
              if (last.role !== "assistant") return prev;
              const copy = prev.slice();
              copy[lastIdx] = { ...last, text: last.text + chunk };
              return copy;
            });
          },
          onDone: (payload) => {
            setMessages((prev) => {
              if (!prev.length) return prev;
              const lastIdx = prev.length - 1;
              const last = prev[lastIdx];
              if (last.role !== "assistant") return prev;
              const copy = prev.slice();
              copy[lastIdx] = {
                ...last,
                evidence: (payload.grounded_evidence as Record<string, unknown>) || undefined,
              };
              return copy;
            });
          },
        }
      );
    } catch (err) {
      setMessages((prev) => {
        if (!prev.length) return prev;
        const lastIdx = prev.length - 1;
        const copy = prev.slice();
        copy[lastIdx] = {
          ...copy[lastIdx],
          text: `Error querying AMR Copilot: ${err instanceof Error ? err.message : "Unknown error"}`,
        };
        return copy;
      });
    } finally {
      setStreaming(false);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-xs">
          <motion.aside
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", damping: 28, stiffness: 280 }}
            className="flex h-full w-full max-w-lg flex-col border-l border-line bg-surface/95 shadow-2xl backdrop-blur-xl"
            aria-label="Gemini AMR Copilot Drawer"
          >
            <div className="flex items-center justify-between border-b border-line px-5 py-4">
              <div className="flex items-center gap-2.5">
                <div className="rounded-xl bg-gradient-to-br from-cyan-400/20 to-emerald-400/20 p-2 text-accent ring-1 ring-accent/30">
                  <Sparkles className="h-4 w-4" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h2 className="font-display text-sm font-bold text-ink">AMR Copilot</h2>
                    <AiConnectionStatusBadge status={aiConnectionStatus} compact />
                  </div>
                  <p className="font-mono text-[10px] text-muted">
                    Backend-Grounded • Zero Fabricated Metrics
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="Close Copilot drawer"
                className="rounded-lg border border-line bg-elevated p-1.5 text-muted hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 space-y-4 overflow-y-auto p-5">
              {messages.length === 0 && (
                <div className="space-y-2.5 pt-4">
                  {SUGGESTED_PROMPTS.map((prompt) => (
                    <motion.button
                      key={prompt}
                      type="button"
                      whileHover={{ x: 3 }}
                      whileTap={{ scale: 0.99 }}
                      onClick={() => sendQuestion(prompt)}
                      className="w-full rounded-xl border border-line bg-elevated/50 px-3.5 py-2.5 text-left text-xs text-ink transition hover:border-accent/50 hover:bg-elevated"
                    >
                      {prompt}
                    </motion.button>
                  ))}
                </div>
              )}

              {messages.map((m, idx) => (
                <motion.div
                  key={idx}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.2 }}
                  className={`flex gap-2.5 ${m.role === "user" ? "flex-row-reverse" : ""}`}
                >
                  <div
                    className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border ${
                      m.role === "user"
                        ? "border-accent/35 bg-accent/15 text-accent"
                        : "border-line bg-elevated text-bio"
                    }`}
                  >
                    {m.role === "user" ? (
                      <User className="h-3.5 w-3.5" />
                    ) : (
                      <Sparkles className="h-3.5 w-3.5" />
                    )}
                  </div>

                  <div
                    className={`min-w-0 max-w-[85%] rounded-2xl p-3.5 text-xs ${
                      m.role === "user"
                        ? "border border-accent/35 bg-gradient-to-br from-cyan-500/15 to-emerald-500/10 text-ink"
                        : "border border-line bg-elevated/60 text-ink"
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
                      <p className="leading-relaxed">{m.text}</p>
                    )}

                    {m.evidence && (
                      <div className="mt-3 border-t border-line pt-2">
                        <button
                          type="button"
                          onClick={() => setExpandedIdx(expandedIdx === idx ? null : idx)}
                          className="inline-flex items-center gap-1 font-mono text-[10px] text-accent hover:underline"
                        >
                          {expandedIdx === idx ? (
                            <ChevronUp className="h-3 w-3" />
                          ) : (
                            <ChevronDown className="h-3 w-3" />
                          )}
                          Verified Evidence
                        </button>
                        {expandedIdx === idx && (
                          <pre className="mt-2 max-h-48 overflow-auto rounded-lg bg-canvas p-2 font-mono text-[10px] text-muted border border-line">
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
                sendQuestion(question);
              }}
              className="border-t border-line p-4"
            >
              <div className="flex items-center gap-2 rounded-xl border border-line bg-elevated/60 p-1.5 focus-within:border-accent/60 focus-within:shadow-glow transition">
                <input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask about countries, resistance trends, or alerts..."
                  className="flex-1 bg-transparent px-2.5 py-1.5 text-xs text-ink placeholder:text-muted focus:outline-none"
                />
                <motion.button
                  type="submit"
                  whileHover={{ scale: 1.04 }}
                  whileTap={{ scale: 0.94 }}
                  disabled={streaming || !question.trim()}
                  aria-label="Send question to AMR Copilot"
                  className="inline-flex items-center justify-center rounded-lg bg-gradient-to-r from-cyan-400 to-emerald-400 p-2 text-slate-950 transition disabled:opacity-40"
                >
                  {streaming ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                </motion.button>
              </div>
            </form>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
};
