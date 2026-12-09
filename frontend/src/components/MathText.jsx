import React from 'react';
import katex from 'katex';
import { escapeHtml } from './markdown.js';

function renderMathContent(content, displayMath) {
  const text = String(content ?? '');
  const mathPattern = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|(?<!\\)\$[^$\n]+?(?<!\\)\$)/g;
  const renderFormula = (formula, displayMode) => {
    const normalized = formula
      .replace(/\\_\s*\{/g, '_{')
      .replace(/\\pmb(?=\s*\{)/g, '\\boldsymbol');
    try {
      const markup = katex.renderToString(normalized, {
        displayMode,
        throwOnError: false,
        strict: 'ignore',
        trust: false,
      });
      if (!markup.includes('katex-error')) return markup;
    } catch {
      // Fall through to a readable plain-text representation for unsupported commands.
    }
    const readable = normalized
      .replace(/\\(?:text|mathrm|mathbf|boldsymbol|mathit|mathcal|operatorname)\s*\{([^{}]*)\}/g, '$1')
      .replace(/\\(?:d?frac)\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, '($1)/($2)')
      .replace(/\\([A-Za-z]+)/g, '$1')
      .replace(/[{}]/g, '');
    return '<span class="math-readable-fallback">' + escapeHtml(readable) + '</span>';
  };

  if (displayMath && !mathPattern.test(text)) {
    mathPattern.lastIndex = 0;
    return renderFormula(text, true);
  }
  mathPattern.lastIndex = 0;
  let result = '';
  let lastIndex = 0;
  let match;
  while ((match = mathPattern.exec(text)) !== null) {
    result += escapeHtml(text.slice(lastIndex, match.index));
    const token = match[0];
    const displayMode = token.startsWith('$$') || token.startsWith('\\[');
    const formula = displayMode ? token.slice(2, -2) : token.startsWith('\\(') ? token.slice(2, -2) : token.slice(1, -1);
    result += renderFormula(formula, displayMode);
    lastIndex = match.index + token.length;
  }
  result += escapeHtml(text.slice(lastIndex));
  return result;
}

export function MathText({ content, className, displayMath = false }) {
  return <div className={className} dangerouslySetInnerHTML={{ __html: renderMathContent(content, displayMath) }} />;
}

export default MathText;
