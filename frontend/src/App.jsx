import React, { useCallback, useRef, useState } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import AuthPage from './pages/AuthPage.jsx';
import WorkspacePage from './pages/WorkspacePage.jsx';

const API_BASE = '';

function AppRoutes() {
  const [token, setToken] = useState(() => localStorage.getItem('papermind.token') || '');
  const [email, setEmail] = useState(() => localStorage.getItem('papermind.email') || '');
  const [fullName, setFullName] = useState(() => localStorage.getItem('papermind.fullName') || '');
  const [toast, setToast] = useState(null);
  const [toastError, setToastError] = useState(false);
  const toastTimer = useRef(null);

  const clearSession = useCallback(() => {
    setToken(''); setEmail(''); setFullName('');
    localStorage.removeItem('papermind.token');
    localStorage.removeItem('papermind.email');
    localStorage.removeItem('papermind.fullName');
    localStorage.removeItem('papermind.documentId');
  }, []);

  const api = useCallback(async (path, options = {}) => {
    const headers = new Headers(options.headers || {});
    if (token) headers.set('Authorization', 'Bearer ' + token);
    if (options.json !== undefined) headers.set('Content-Type', 'application/json');
    const response = await fetch(API_BASE + path, {
      ...options, headers,
      body: options.json !== undefined ? JSON.stringify(options.json) : options.body,
    });
    if (response.status === 204) return null;
    const type = response.headers.get('content-type') || '';
    const body = type.includes('application/json') ? await response.json() : await response.text();
    if (!response.ok) {
      const error = new Error(typeof body === 'object' ? body.detail : body || ('Request failed (' + response.status + ')'));
      error.status = response.status;
      if (response.status === 401 && token) clearSession();
      throw error;
    }
    return body;
  }, [token, clearSession]);

  const showToast = useCallback((message, isError = false) => {
    setToast(message); setToastError(isError);
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), 3600);
  }, []);

  const saveSession = (result) => {
    setToken(result.access_token); setEmail(result.user.email); setFullName(result.user.full_name || '');
    localStorage.setItem('papermind.token', result.access_token);
    localStorage.setItem('papermind.email', result.user.email);
    if (result.user.full_name) localStorage.setItem('papermind.fullName', result.user.full_name);
  };

  const logout = async () => {
    try { if (token) await api('/logout', { method: 'POST' }); }
    catch (error) { showToast('Signed out locally: ' + error.message, true); }
    clearSession();
  };

  return <>
    <Routes>
      <Route path="/login" element={token
        ? <Navigate to="/" replace />
        : <AuthPage api={api} onSession={saveSession} showToast={showToast} />} />
      <Route path="/" element={token
        ? <WorkspacePage token={token} email={email} fullName={fullName} api={api} onLogout={logout} showToast={showToast} />
        : <Navigate to="/login" replace />} />
      <Route path="*" element={<Navigate to={token ? '/' : '/login'} replace />} />
    </Routes>
    {toast && <div className={'toast show' + (toastError ? ' error' : '')} role="status">{toast}</div>}
  </>;
}

export default function App() {
  return <BrowserRouter><AppRoutes /></BrowserRouter>;
}
