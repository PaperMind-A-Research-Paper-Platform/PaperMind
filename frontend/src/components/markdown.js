export function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[char]);
}

export function inlineMarkdown(value) {
  const code = [];
  let html = escapeHtml(value).replace(/\x60([^\x60\n]+)\x60/g, (_, text) => {
    const index = code.push('<code>' + text + '</code>') - 1;
    return '\u0000' + index + '\u0000';
  });
  html = html.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|mailto:[^\s)]+)\)/g,
    (_, label, url) => '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + label + '</a>');
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/__(.+?)__/g, '<strong>$1</strong>')
    .replace(/\*(.+?)\*/g, '<em>$1</em>')
    .replace(/_(.+?)_/g, '<em>$1</em>');
  return html.replace(/\u0000(\d+)\u0000/g, (_, index) => code[Number(index)]);
}

export function markdownToHtml(markdown) {
  const lines = String(markdown ?? '').replace(/\r\n?/g, '\n').split('\n');
  const html = [];
  let paragraph = [];
  let listTag = '';
  let inCode = false;
  let codeLanguage = '';
  let codeLines = [];
  const flushParagraph = () => {
    if (paragraph.length) html.push('<p>' + paragraph.map(inlineMarkdown).join('<br>') + '</p>');
    paragraph = [];
  };
  const closeList = () => {
    if (listTag) html.push('</' + listTag + '>');
    listTag = '';
  };
  const openList = (tag) => {
    if (listTag !== tag) {
      closeList(); listTag = tag; html.push('<' + tag + '>');
    }
  };

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    if (inCode) {
      if (/^\s*\x60\x60\x60/.test(line)) {
        html.push('<pre><code' + (codeLanguage ? ' class="language-' + escapeHtml(codeLanguage) + '"' : '') + '>' + escapeHtml(codeLines.join('\n')) + '</code></pre>');
        inCode = false; codeLines = [];
      } else codeLines.push(line);
      continue;
    }
    const fence = line.match(/^\s*\x60\x60\x60([\w+-]*)\s*$/);
    if (fence) { flushParagraph(); closeList(); inCode = true; codeLanguage = fence[1]; codeLines = []; continue; }
    const tableDivider = index + 1 < lines.length
      && /^\s*\|?.*\|.*\|?\s*$/.test(line)
      && /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[index + 1]);
    if (tableDivider) {
      flushParagraph(); closeList();
      const cells = (row) => row.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim());
      const headers = cells(line); index += 1; const rows = [];
      while (index + 1 < lines.length && /^\s*\|.*\|\s*$/.test(lines[index + 1])) rows.push(cells(lines[++index]));
      html.push('<div class="markdown-table-wrap"><table><thead><tr>' + headers.map((cell) => '<th>' + inlineMarkdown(cell) + '</th>').join('') + '</tr></thead><tbody>' + rows.map((row) => '<tr>' + headers.map((_, cellIndex) => '<td>' + inlineMarkdown(row[cellIndex] || '') + '</td>').join('') + '</tr>').join('') + '</tbody></table></div>');
      continue;
    }
    if (!line.trim()) { flushParagraph(); closeList(); continue; }
    const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$/);
    if (heading) { flushParagraph(); closeList(); const level = heading[1].length; html.push('<h' + level + '>' + inlineMarkdown(heading[2]) + '</h' + level + '>'); continue; }
    if (/^\s{0,3}(---+|___+|\*\*\*+)\s*$/.test(line)) { flushParagraph(); closeList(); html.push('<hr>'); continue; }
    const item = line.match(/^\s{0,3}([-+*]|\d+\.)\s+(.+)$/);
    if (item) { flushParagraph(); openList(/^\d+\./.test(item[1]) ? 'ol' : 'ul'); html.push('<li>' + inlineMarkdown(item[2]) + '</li>'); continue; }
    const quote = line.match(/^\s{0,3}>\s?(.*)$/);
    if (quote) { flushParagraph(); closeList(); html.push('<blockquote>' + inlineMarkdown(quote[1]) + '</blockquote>'); continue; }
    closeList(); paragraph.push(line.trim());
  }
  if (inCode) html.push('<pre><code>' + escapeHtml(codeLines.join('\n')) + '</code></pre>');
  flushParagraph(); closeList();
  return html.join('');
}
