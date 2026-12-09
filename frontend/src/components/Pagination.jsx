import React from 'react';

export function Pagination({ offset, total, limit, onChange }) {
  const page = Math.floor(offset / limit) + 1;
  const pages = Math.max(1, Math.ceil(total / limit));
  return <div className="pagination">
    <button type="button" disabled={page <= 1} onClick={() => onChange(Math.max(0, offset - limit))}>←</button>
    <span>{page} / {pages}</span>
    <button type="button" disabled={page >= pages} onClick={() => onChange(offset + limit)}>→</button>
  </div>;
}

export function EmptyMessage({ children }) { return <div className="graph-empty">{children}</div>; }
