import React from 'react';
import { Link } from 'react-router-dom';

export default function AppHeader({ token = '', email = '', onLogout }) {
  return <header className="topbar">
    <Link className="brand" to="/" aria-label="PaperMind home">
      <span className="brand-mark">P</span><span>PaperMind<span className="brand-dot">.</span></span>
    </Link>
    <div className="topbar-right">
      <span className="connection"><i /> Private workspace</span>
      {token && <><span className="account-label">{email}</span><button className="button button-quiet" type="button" onClick={onLogout}>Log out</button></>}
    </div>
  </header>;
}
