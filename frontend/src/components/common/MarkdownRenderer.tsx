import React from "react";

function renderInline(text: string): React.ReactNode[] {
  // Parse **bold**, *italic*, and `code` safely into React elements
  const tokenRegex = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  const parts = text.split(tokenRegex);
  return parts.map((part, idx) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={idx} className="font-semibold text-ink">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={idx}
          className="rounded bg-elevated px-1.5 py-0.5 font-mono text-[11px] text-accent border border-line/70"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <em key={idx} className="italic text-ink/90">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export const MarkdownRenderer: React.FC<{ content: string; className?: string }> = ({
  content,
  className = "",
}) => {
  const lines = content.split(/\r?\n/);

  return (
    <div className={`space-y-1.5 text-xs leading-relaxed text-ink/90 ${className}`}>
      {lines.map((rawLine, idx) => {
        const line = rawLine.trim();
        if (!line) return <div key={idx} className="h-1" />;

        if (line.startsWith("#### ")) {
          return (
            <h4 key={idx} className="pt-2 font-display text-xs font-bold uppercase tracking-wider text-accent">
              {renderInline(line.slice(5))}
            </h4>
          );
        }
        if (line.startsWith("### ")) {
          return (
            <h3 key={idx} className="pt-1 font-display text-sm font-bold text-ink">
              {renderInline(line.slice(4))}
            </h3>
          );
        }
        if (line.startsWith("## ")) {
          return (
            <h2 key={idx} className="pt-2 font-display text-sm font-bold text-accent">
              {renderInline(line.slice(3))}
            </h2>
          );
        }
        if (line.startsWith("# ")) {
          return (
            <h1 key={idx} className="pt-1 font-display text-base font-bold text-ink">
              {renderInline(line.slice(2))}
            </h1>
          );
        }
        if (line.startsWith("- ") || line.startsWith("* ")) {
          return (
            <div key={idx} className="flex items-start gap-2 pl-1">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
              <div className="min-w-0 flex-1 break-words">{renderInline(line.slice(2))}</div>
            </div>
          );
        }

        return (
          <p key={idx} className="break-words">
            {renderInline(line)}
          </p>
        );
      })}
    </div>
  );
};
