import { useEffect, useState } from "react";
import { codeToHtml } from "shiki";

interface Props {
  code: string;
  lang: string;
  startLine?: number;
}

/**
 * Renders syntax-highlighted code using Shiki.
 *
 * Security note: dangerouslySetInnerHTML is safe here because Shiki's
 * codeToHtml() generates trusted HTML from plain-text code input — it does
 * not pass through or render user-supplied HTML.
 */
export function CodeBlock({ code, lang, startLine = 1 }: Props) {
  const [html, setHtml] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    codeToHtml(code, {
      lang: lang || "text",
      theme: "github-light",
    })
      .then((result) => {
        if (!cancelled) setHtml(result);
      })
      .catch(() => {
        // Fallback for unsupported languages
        if (!cancelled) setHtml("");
      });
    return () => {
      cancelled = true;
    };
  }, [code, lang]);

  if (!html) {
    return (
      <pre className="overflow-x-auto rounded-lg border border-verdis-border bg-gray-50 p-4 text-sm">
        <code>{code}</code>
      </pre>
    );
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-verdis-border text-sm [&_pre]:p-4">
      {startLine > 1 && (
        <div className="border-b border-verdis-border bg-gray-50 px-4 py-1 text-xs text-gray-400">
          Line {startLine}
        </div>
      )}
      {/* Safe: Shiki generates HTML from plain-text code, not user HTML */}
      <div dangerouslySetInnerHTML={{ __html: html }} />
    </div>
  );
}
