import React from 'react';

export function ConversationSidebar({ conversations, documentId, onSelect, onRefresh }) {
  return <aside className="history-sidebar" aria-label="Your chats">
    <div className="history-sidebar-head"><div><span className="eyebrow">YOUR WORKSPACE</span><h2>Chats</h2></div>
      <button className="icon-button" type="button" aria-label="Refresh chats" title="Refresh chats" onClick={onRefresh}>↻</button>
    </div>
    <p className="history-sidebar-copy">Each paper has its own saved conversation.</p>
    <div className="conversation-list">
      {conversations.length === 0 ? <div className="sidebar-empty">Your uploaded-paper chats will appear here.</div> : conversations.map((item) => {
        const title = item.last_question || item.title || item.filename || 'Untitled paper';
        const subtitle = item.last_question ? (item.title || item.filename || '') : (item.filename || '');
        const status = item.status || 'uploaded';
        return <button className={'conversation-item' + (item.document_id === documentId ? ' active' : '')} type="button" key={item.document_id} data-document-id={item.document_id} title={title} onClick={() => onSelect(item.document_id)}>
          <span className="conversation-item-icon">▤</span><span className="conversation-item-text">
            <span className="conversation-item-title">{title}</span><span className="conversation-item-subtitle">{subtitle}</span>
            <span className={'conversation-item-status ' + status}><i />{status}</span>
          </span>
        </button>;
      })}
    </div>
  </aside>;
}
