import React from 'react';
import { markdownToHtml } from './markdown.js';
import MathText from './MathText.jsx';
import ProtectedImage from './ProtectedImage.jsx';

export function ChatMessage({ message, token, documentId }) {
  if (message.role === 'user') return <article className="chat-turn user-turn">
    <div className="chat-avatar user-avatar">Y</div><div className="chat-message-body">
      <div className="chat-meta">You</div><div className="chat-bubble user-bubble">{message.content}</div>
    </div>
  </article>;
  if (message.pending) return <article className="chat-turn assistant-turn">
    <div className="chat-avatar assistant-avatar">✳</div><div className="chat-message-body">
      <div className="chat-meta">PaperMind</div><div className="chat-bubble assistant-bubble typing-bubble"><i /><i /><i /></div>
    </div>
  </article>;
  const sources = message.sources || [];
  return <article className="chat-turn assistant-turn">
    <div className="chat-avatar assistant-avatar">✳</div><div className="chat-message-body">
      <div className="chat-meta">PaperMind <span>{message.answer_mode || 'answer'}</span></div>
      <div className={'chat-bubble assistant-bubble markdown-body' + (message.error ? ' chat-error' : '')}>
        {message.error ? message.answer : <div dangerouslySetInnerHTML={{ __html: markdownToHtml(message.answer) }} />}
      </div>
      {sources.length > 0 && <div className="chat-sources">
        <div className="chat-sources-title">SOURCES · {sources.length}</div>
        {sources.map((source, index) => <div className="chat-source-card" key={source.chunk_id + '-' + index}>
          <div className="chat-source-top"><span className="source-rank">{source.rank}</span><div>
            <div className="source-meta">{source.chunk_id} · page {source.page ?? '—'} · {source.section || source.type || 'passage'}</div>
            {(source.label || source.caption) && <div className="chat-source-caption">{source.label || ''}{source.label && source.caption ? ' · ' : ''}{source.caption || ''}</div>}
          </div></div>
          <MathText className="source-content" content={source.content} displayMath={source.type === 'equation'} />
          {source.asset_path && <ProtectedImage token={token} documentId={documentId} assetPath={source.asset_path} alt={source.caption || source.label || 'Relevant figure from the paper'} className="chat-source-image" />}
        </div>)}
      </div>}
    </div>
  </article>;
}
