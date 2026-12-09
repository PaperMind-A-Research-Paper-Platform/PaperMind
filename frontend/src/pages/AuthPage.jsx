import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import AppHeader from '../components/AppHeader.jsx';

export default function AuthPage({ api, onSession, showToast }) {
  const navigate = useNavigate();
  const [authMode, setAuthMode] = useState('login');
  const [authBusy, setAuthBusy] = useState(false);
  const [authMessage, setAuthMessage] = useState('');
  const [authError, setAuthError] = useState(false);

  const submitAuth = async (event) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setAuthBusy(true); setAuthError(false); setAuthMessage(authMode === 'signup' ? 'Creating your account…' : 'Signing in…');
    try {
      if (authMode === 'signup') await api('/signup', { method: 'POST', json: { full_name: data.get('full_name'), email: data.get('email'), password: data.get('password') } });
      const result = await api('/login', { method: 'POST', json: { email: data.get('email'), password: data.get('password') } });
      onSession(result);
      setAuthMessage(''); showToast(authMode === 'signup' ? 'Account created. You are signed in.' : 'Signed in.');
      navigate('/', { replace: true });
    } catch (error) { setAuthMessage(error.message); setAuthError(true); }
    finally { setAuthBusy(false); }
  };

  return <>
    <AppHeader />
    <main className="shell">
<section className="auth-layout">
        <div className="intro-panel"><div className="eyebrow"><span className="eyebrow-line" /> YOUR RESEARCH, IN CONTEXT</div>
          <h1>Make every paper<br /><em>easier to think with.</em></h1>
          <p>Upload a research paper, follow its processing, explore its structure, and ask questions grounded in the source.</p>
          <div className="pipeline-steps"><div><span>01</span><b>Extract</b><small>Pages, tables, figures</small></div><div><span>02</span><b>Connect</b><small>Sections and citations</small></div><div><span>03</span><b>Explore</b><small>Search and ask</small></div></div>
        </div>
        <div className="auth-card"><div className="auth-heading"><span className="eyebrow">GET STARTED</span><h2>{authMode === 'signup' ? 'Create your account' : 'Welcome back'}</h2><p>{authMode === 'signup' ? 'Set up a private workspace for your papers.' : 'Sign in to your PaperMind workspace.'}</p></div>
          <div className="auth-switch" role="tablist" aria-label="Account action">
            <button className={'auth-tab' + (authMode === 'login' ? ' active' : '')} type="button" onClick={() => { setAuthMode('login'); setAuthMessage(''); }}>Sign in</button>
            <button className={'auth-tab' + (authMode === 'signup' ? ' active' : '')} type="button" onClick={() => { setAuthMode('signup'); setAuthMessage(''); }}>Create account</button>
          </div>
          <form onSubmit={submitAuth}>
            {authMode === 'signup' && <label className="field">Full name<input name="full_name" autoComplete="name" minLength="2" required placeholder="Ada Lovelace" /></label>}
            <label className="field">Email address<input name="email" type="email" autoComplete="email" required placeholder="you@university.edu" /></label>
            <label className="field">Password<input name="password" type="password" autoComplete={authMode === 'signup' ? 'new-password' : 'current-password'} minLength="8" required placeholder="At least 8 characters" /></label>
            <button className="button button-primary button-full" type="submit" disabled={authBusy}>{authBusy ? 'Please wait…' : authMode === 'signup' ? 'Create account →' : 'Sign in →'}</button>
          </form>
          <p className={'message' + (authError ? '' : ' success')} role="status">{authMessage}</p>
          <div className="auth-footnote"><span className="lock-icon">⌑</span> Your documents are private to your account.</div>
        </div>
      </section>
    </main>
  </>;
}
