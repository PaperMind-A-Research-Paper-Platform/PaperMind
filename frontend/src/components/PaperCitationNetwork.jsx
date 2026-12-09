import React from 'react';

export function PaperCitationNetwork({ data, documentId, onSelectDocument }) {
  const nodes = data?.nodes || [];
  const edges = data?.edges || [];
  const selected = nodes.find((node) => node.document_id === documentId);
  const otherPapers = nodes.filter((node) => node.kind === 'paper' && node.document_id !== documentId);
  const unresolved = nodes.filter((node) => node.kind === 'reference');
  const visibleNodes = [selected, ...otherPapers.slice(0, 25), ...unresolved.slice(0, 25)].filter(Boolean);
  const columns = [
    visibleNodes.filter((node) => node.document_id === documentId),
    visibleNodes.filter((node) => node.kind === 'paper' && node.document_id !== documentId),
    visibleNodes.filter((node) => node.kind === 'reference'),
  ];
  const xPositions = [140, 460, 780];
  const positions = new Map();
  columns.forEach((column, columnIndex) => column.forEach((node, index) => positions.set(node.id, { x: xPositions[columnIndex], y: 48 + index * 58 })));
  const maxRows = Math.max(1, ...columns.map((column) => column.length));
  const height = Math.max(300, Math.min(1900, 96 + maxRows * 58));
  const visibleIds = new Set(visibleNodes.map((node) => node.id));
  if (data?.status === 'disabled') return <div className="network-status">Neo4j is not configured. Set its connection values in `.env` and restart the backend.</div>;
  return <>
    <div className="network-status">{nodes.length ? 'This view shows references from this paper only. References without a DOI or arXiv ID appear as unresolved.' : 'No citation data yet for this paper. Use “Rebuild this paper” to extract its references.'}</div>
    <div className="graph-summary">
      <div className="graph-stat">SELECTED PAPER<b>{selected ? 1 : 0}</b></div>
      <div className="graph-stat">OTHER UPLOADED PAPERS CITED<b>{otherPapers.filter((node) => node.uploaded).length}</b></div>
      <div className="graph-stat">IDENTIFIED WORKS CITED<b>{otherPapers.filter((node) => !node.uploaded).length}</b></div>
      <div className="graph-stat">UNRESOLVED REFERENCES<b>{unresolved.length}</b></div>
      <div className="graph-stat">CITATIONS<b>{edges.length}</b></div>
    </div>
    {nodes.length > 0 && <div className="network-graph-wrap">
      <svg viewBox={'0 0 920 ' + height} height={height} role="img" aria-label="Selected paper citation graph">
        <defs><marker id="citation-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L8,3 z" fill="#a7b8a4" /></marker></defs>
        {[['Selected paper', 140], ['Papers it cites', 460], ['Unresolved references', 780]].map(([label, x]) => <text key={label} x={x} y="20" textAnchor="middle" className="network-column-label">{label}</text>)}
        {edges.filter((edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target)).map((edge, index) => {
          const from = positions.get(edge.source); const to = positions.get(edge.target);
          if (!from || !to) return null;
          const bend = Math.max(40, Math.abs(to.x - from.x) * 0.42);
          return <path key={edge.source + edge.target + index} d={'M ' + (from.x + 48) + ' ' + from.y + ' C ' + (from.x + bend) + ' ' + from.y + ', ' + (to.x - bend) + ' ' + to.y + ', ' + (to.x - 48) + ' ' + to.y} className="network-edge" markerEnd="url(#citation-arrow)"><title>{edge.reference_text || 'Cites'}</title></path>;
        })}
        {visibleNodes.map((node) => {
          const point = positions.get(node.id);
          const canOpen = node.document_id && node.uploaded && node.document_id !== documentId;
          const nodeClass = 'network-node ' + (node.kind === 'reference' ? 'unresolved' : node.uploaded ? 'uploaded' : 'cited');
          return <g key={node.id} className={nodeClass} role={canOpen ? 'button' : undefined} tabIndex={canOpen ? 0 : undefined} onClick={canOpen ? () => onSelectDocument(node.document_id) : undefined} onKeyDown={canOpen ? (event) => { if (event.key === 'Enter' || event.key === ' ') onSelectDocument(node.document_id); } : undefined}>
            <circle cx={point.x} cy={point.y} r="8" /><text x={point.x + 15} y={point.y + 4}>{(node.title || 'Untitled').slice(0, 34)}</text><title>{node.title || 'Untitled'}</title>
          </g>;
        })}
      </svg>
    </div>}
    {nodes.length > visibleNodes.length && <p className="network-limit">Showing {visibleNodes.length} of {nodes.length} nodes in the graph. All citations are included in the counts.</p>}
    {otherPapers.filter((node) => node.uploaded && node.document_id).map((node) => <button className="network-paper-link" type="button" key={node.document_id} onClick={() => onSelectDocument(node.document_id)}>Open cited paper · {node.title || 'Untitled paper'}</button>)}
  </>;
}
