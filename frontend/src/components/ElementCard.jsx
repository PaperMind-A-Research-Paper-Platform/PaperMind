import React from 'react';
import MathText from './MathText.jsx';
import ProtectedImage from './ProtectedImage.jsx';

export function ElementCard({ item, index, token, documentId }) {
  return <article className="record-card">
    <div className="record-header"><span className="type-pill">{item.type}</span>
      <span className="record-location">Page {item.page ?? '—'} · {item.section || 'Unsectioned'}</span>
      <span className="record-id">{item.element_id || 'element ' + (index + 1)}</span>
    </div>
    {item.content && <MathText className="record-content" content={item.content} displayMath={item.type === 'equation'} />}
    {item.caption && <div className="record-caption">{item.caption}</div>}
    {item.asset_path && <ProtectedImage token={token} documentId={documentId} assetPath={item.asset_path} alt={'Extracted ' + item.type} className="record-asset" />}
  </article>;
}
