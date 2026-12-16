import React from 'react';
import { Link } from 'react-router-dom';

function getInitials(name) {
  const words = (name || '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return '?';
  return words.length > 1
    ? (words[0][0] + words[words.length - 1][0]).toUpperCase()
    : words[0].slice(0, 2).toUpperCase();
}

export default function AppHeader({ token = '', email = '', fullName = '', conversations = [], onLogout }) {
  const displayName = fullName || email.split('@')[0] || 'Your account';
  const readyCount = conversations.filter((item) => item.status === 'ready').length;
  const processingCount = conversations.filter((item) => ['uploaded', 'processing'].includes(item.status)).length;

  return <header className="topbar">
    <Link className="brand" to="/" aria-label="PaperMind home">
      <span className="brand-mark">P</span><span>PaperMind<span className="brand-dot">.</span></span>
    </Link>
    <div className="topbar-right">
      <span className="connection"><i /> Private workspace</span>
      {token && <details className="account-menu">
        <summary className="account-trigger" aria-label="Open account menu">
          <span className="account-avatar" aria-hidden="true">{getInitials(displayName)}</span>
          <span className="account-trigger-copy">
            <span className="account-trigger-name">{displayName}</span>
            <span className="account-trigger-email">{email}</span>
          </span>
          <span className="account-caret" aria-hidden="true">⌄</span>
        </summary>
        <div className="account-popover">
          <div className="account-popover-heading">Your account</div>
          <div className="account-popover-name">{displayName}</div>
          <div className="account-popover-email">{email}</div>
          <div className="account-stats" aria-label="Paper library summary">
            <div className="account-stat"><span className="account-stat-value">{conversations.length}</span><span className="account-stat-label">Papers</span></div>
            <div className="account-stat"><span className="account-stat-value">{readyCount}</span><span className="account-stat-label">Ready</span></div>
            <div className="account-stat"><span className="account-stat-value">{processingCount}</span><span className="account-stat-label">Processing</span></div>
          </div>
          <button className="button button-quiet account-logout" type="button" onClick={onLogout}>Log out</button>
        </div>
      </details>}
    </div>
  </header>;
}
