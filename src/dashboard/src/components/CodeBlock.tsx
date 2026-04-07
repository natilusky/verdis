import { useEffect, useState } from "react";
import { codeToHtml } from "shiki";
import { createCssVariablesTheme } from "shiki/core";

interface Props {
  code: string;
  lang: string;
  startLine?: number;
}

const cssVarsTheme = createCssVariablesTheme({
  name: "css-variables",
  variablePrefix: "--shiki-",
  variableDefaults: {},
  fontStyle: true,
});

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
      theme: cssVarsTheme,
    })
      .then((result) => {
        if (!cancelled) setHtml(result);
      })
      .catch(() => {
        if (!cancelled) setHtml("");
      });
    return () => {
      cancelled = true;
    };
  }, [code, lang]);

  if (!html) {
    return (
      <pre className="overflow-x-auto rounded-lg border border-verdis-border bg-gray-50 p-4 text-sm dark:border-verdis-dark-border dark:bg-verdis-dark-surface dark:text-verdis-dark-text">
        <code>{code}</code>
      </pre>
    );
  }

  return (
    <div className="shiki-wrapper overflow-x-auto rounded-lg border border-verdis-border text-sm dark:border-verdis-dark-border [&_pre]:p-4">
      {startLine > 1 && (
        <div className="border-b border-verdis-border bg-gray-50 px-4 py-1 text-xs text-verdis-text-muted dark:border-verdis-dark-border dark:bg-verdis-dark-surface dark:text-verdis-dark-text-muted">
          Line {startLine}
        </div>
      )}
      {/* Safe: Shiki generates trusted HTML from plain-text code input, not user-supplied HTML */}
      <div dangerouslySetInnerHTML={{ __html: html }} />
    </div>
  );
}
