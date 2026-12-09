import React from 'react';
import { EmptyMessage } from './Pagination.jsx';

export function GraphPanel({ graph }) {
  const stats = graph?.stats || {};
  const edges = graph?.edges || [];
  const nodes = graph?.nodes || [];
  return <section id="graph-panel" className="tab-panel active">
    <div className="panel-heading"><div><span className="eyebrow">CITATION MAPPING</span><h2>Connections in this paper</h2><p className="panel-description">Links between passages, references, visuals, and sections.</p></div></div>
    <div className="graph-summary">{Object.entries(stats).map(([key, value]) => <span className="graph-stat" key={key}>{key.replaceAll('_', ' ')}<b>{value}</b></span>)}{Object.keys(stats).length === 0 && <span className="graph-stat">No graph statistics available</span>}</div>
    <div className="graph-columns">
      <div><h3>Edges <span>({edges.length})</span></h3><div className="graph-list">{edges.length ? edges.map((edge, index) => <div className="graph-item" key={index}><b>{edge.type}</b> &nbsp; {edge.source} → {edge.target}{edge.label ? ' · ' + edge.label : ''}{edge.ref_id ? ' · reference ' + edge.ref_id : ''}{edge.section ? ' · section ' + edge.section : ''}</div>) : <EmptyMessage>No citation or cross-reference edges found.</EmptyMessage>}</div></div>
      <div><h3>Nodes <span>({nodes.length})</span></h3><div className="graph-list">{nodes.length ? nodes.map((node, index) => <div className="graph-item" key={index}><b>{node.type}</b> &nbsp; {node.chunk_id}{node.label ? ' · ' + node.label : ''}{node.ref_id ? ' · reference ' + node.ref_id : ''}{node.page != null ? ' · page ' + node.page : ''}</div>) : <EmptyMessage>No graph nodes found.</EmptyMessage>}</div></div>
    </div>
  </section>;
}
