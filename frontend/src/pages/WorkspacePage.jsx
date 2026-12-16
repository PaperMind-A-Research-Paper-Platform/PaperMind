import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  PAGE_SIZE,
  ChatMessage,
  ConversationSidebar,
  ElementCard,
  EmptyMessage,
  GraphPanel,
  MathText,
  Pagination,
  PaperCitationNetwork,
} from '../components/index.js';
import AppHeader from '../components/AppHeader.jsx';

export default function WorkspacePage({ token, email, fullName, api, onLogout, showToast }) {
  const [documentId, setDocumentId] = useState(() => localStorage.getItem('papermind.documentId') || '');
  const [document, setDocument] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [questionBusy, setQuestionBusy] = useState(false);
  const [question, setQuestion] = useState('');
  const [searchMode, setSearchMode] = useState('hybrid');
  const [sourceCount, setSourceCount] = useState(5);
  const [includeReferences, setIncludeReferences] = useState(false);
  const [activeTab, setActiveTab] = useState('ask-panel');
  const [elements, setElements] = useState([]);
  const [chunks, setChunks] = useState([]);
  const [graph, setGraph] = useState(null);
  const [network, setNetwork] = useState(null);
  const [networkOpen, setNetworkOpen] = useState(false);
  const [networkRefresh, setNetworkRefresh] = useState(0);
  const [elementOffset, setElementOffset] = useState(0);
  const [chunkOffset, setChunkOffset] = useState(0);
  const [elementTotal, setElementTotal] = useState(0);
  const [chunkTotal, setChunkTotal] = useState(0);
  const chatRef = useRef(null);
  const documentPanelRef = useRef(null);
  const historyLoadedRef = useRef('');

  const loadConversations = useCallback(async () => {
    if (!token) return;
    try {
      const result = await api('/conversations?limit=100');
      setConversations(result.conversations || []);
    } catch (error) {
      setConversations([]); showToast('Could not load chats: ' + error.message, true);
    }
  }, [api, showToast, token]);

  useEffect(() => {
    if (token) loadConversations();
  }, [token, loadConversations]);

  const openDocument = useCallback((id) => {
    if (!id) return;
    if (id === documentId) {
      documentPanelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    setDocumentId(id); localStorage.setItem('papermind.documentId', id);
    setDocument(null); setMessages([]); historyLoadedRef.current = ''; setActiveTab('ask-panel');
    setElements([]); setChunks([]); setGraph(null); setNetwork(null); setNetworkOpen(false);
    setElementOffset(0); setChunkOffset(0);
  }, [documentId]);

  const closeDocument = useCallback(() => {
    setDocumentId(''); setDocument(null); setMessages([]); setNetwork(null); setNetworkOpen(false);
    historyLoadedRef.current = ''; localStorage.removeItem('papermind.documentId');
  }, []);

  useEffect(() => {
    if (!token || !documentId) return undefined;
    let active = true;
    let timer;
    const poll = async () => {
      try {
        const current = await api('/documents/' + encodeURIComponent(documentId));
        if (!active) return;
        setDocument(current);
        if (current.status !== 'ready' && current.status !== 'failed') timer = setTimeout(poll, 3500);
        else if (current.status === 'ready') showToast('Your paper is ready to explore.');
      } catch (error) {
        if (active) setDocument((previous) => previous ? { ...previous, error: error.message } : { document_id: documentId, status: 'failed', error: error.message });
      }
    };
    poll();
    return () => { active = false; clearTimeout(timer); };
  }, [api, documentId, showToast, token]);

  useEffect(() => {
    if (document?.status !== 'ready' || !documentId) return;
    loadConversations();
    if (historyLoadedRef.current === documentId) return;
    let active = true;
    let completed = false;
    historyLoadedRef.current = documentId;
    api('/documents/' + encodeURIComponent(documentId) + '/questions?limit=50').then((result) => {
      if (!active) return;
      completed = true;
      const history = [];
      for (const turn of result.history || []) {
        history.push({ role: 'user', content: turn.question });
        history.push({ role: 'assistant', answer: turn.answer, answer_mode: turn.answer_mode, sources: turn.sources || [] });
      }
      setMessages(history);
    }).catch((error) => {
      if (active) { historyLoadedRef.current = ''; showToast('Could not load chat history: ' + error.message, true); }
    });
    return () => {
      active = false;
      if (!completed && historyLoadedRef.current === documentId) historyLoadedRef.current = '';
    };
  }, [api, document?.status, documentId, loadConversations, showToast]);

  useEffect(() => {
    if (document?.status !== 'ready' || !documentId) return;
    let active = true;
    api('/documents/' + encodeURIComponent(documentId) + '/elements?offset=' + elementOffset + '&limit=' + PAGE_SIZE).then((result) => {
      if (active) { setElements(result.elements || []); setElementTotal(result.total || 0); }
    }).catch((error) => { if (active) showToast('Could not load elements: ' + error.message, true); });
    return () => { active = false; };
  }, [api, document?.status, documentId, elementOffset, showToast]);

  useEffect(() => {
    if (document?.status !== 'ready' || !documentId) return;
    let active = true;
    api('/documents/' + encodeURIComponent(documentId) + '/chunks?offset=' + chunkOffset + '&limit=' + PAGE_SIZE).then((result) => {
      if (active) { setChunks(result.chunks || []); setChunkTotal(result.total || 0); }
    }).catch((error) => { if (active) showToast('Could not load chunks: ' + error.message, true); });
    return () => { active = false; };
  }, [api, chunkOffset, document?.status, documentId, showToast]);

  useEffect(() => {
    if (document?.status !== 'ready' || !documentId || activeTab !== 'graph-panel') return;
    let active = true;
    api('/documents/' + encodeURIComponent(documentId) + '/citation-graph').then((result) => { if (active) setGraph(result); })
      .catch((error) => { if (active) setGraph({ error: error.message, nodes: [], edges: [], stats: {} }); });
    return () => { active = false; };
  }, [activeTab, api, document?.status, documentId]);

  useEffect(() => {
    if (!networkOpen || document?.status !== 'ready' || !documentId) return;
    let active = true;
    api('/documents/' + encodeURIComponent(documentId) + '/citation-network').then((result) => { if (active) setNetwork(result); })
      .catch((error) => { if (active) setNetwork({ error: error.message, nodes: [], edges: [] }); });
    return () => { active = false; };
  }, [api, document?.status, documentId, networkOpen, networkRefresh]);

  useEffect(() => {
    if (chatRef.current) chatRef.current.scrollTop = chatRef.current.scrollHeight;
  }, [messages]);

  useEffect(() => {
    if (!documentId) return undefined;
    const timer = setTimeout(() => documentPanelRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 40);
    return () => clearTimeout(timer);
  }, [documentId]);

  const submitUpload = async (event) => {
    event.preventDefault();
    const uploadForm = event.currentTarget;
    const form = new FormData(uploadForm);
    if (!form.get('structured_content')?.size) form.delete('structured_content');
    setUploadBusy(true);
    try {
      const result = await api('/documents', { method: 'POST', body: form });
      openDocument(result.document_id);
      setDocument({ document_id: result.document_id, status: 'processing', filename: form.get('file')?.name });
      await loadConversations();
      uploadForm.reset();
      showToast('Upload complete. Processing has started.');
    } catch (error) { showToast(error.message, true); }
    finally { setUploadBusy(false); }
  };

  const submitQuestion = async (event) => {
    event.preventDefault();
    const text = question.trim();
    if (!text || !documentId || questionBusy) return;
    const pendingId = 'pending-' + Date.now();
    setMessages((current) => [...current, { role: 'user', content: text }, { role: 'assistant', pending: true, id: pendingId }]);
    setQuestion(''); setQuestionBusy(true);
    try {
      const result = await api('/documents/' + encodeURIComponent(documentId) + '/questions', { method: 'POST', json: { question: text, k: Number(sourceCount), mode: searchMode, include_references: includeReferences } });
      setMessages((current) => current.map((item) => item.id === pendingId ? { role: 'assistant', answer: result.answer, answer_mode: result.answer_mode, sources: result.sources || [] } : item));
      loadConversations();
    } catch (error) {
      setMessages((current) => current.map((item) => item.id === pendingId ? { role: 'assistant', answer: error.message, answer_mode: 'request failed', sources: [], error: true } : item));
    } finally { setQuestionBusy(false); }
  };

  const rebuildNetwork = async () => {
    if (!documentId) return;
    setNetwork({ loading: true, nodes: [], edges: [] });
    try {
      const result = await api('/documents/' + encodeURIComponent(documentId) + '/citation-network/rebuild', { method: 'POST' });
      if (result.status === 'disabled') { setNetwork(result); return; }
      showToast('Rebuilt citations for this paper.');
      const latest = await api('/documents/' + encodeURIComponent(documentId) + '/citation-network');
      setNetwork(latest);
    } catch (error) { setNetwork({ error: error.message, nodes: [], edges: [] }); }
  };

  const summary = useMemo(() => [
    ['PAGES', document?.page_count], ['ELEMENTS', document?.element_count], ['CHUNKS', document?.chunk_count],
    ['CITATION LINKS', document?.citation_edge_count ?? Object.values(document?.citation_graph_stats || {}).reduce((a, b) => a + b, 0)],
  ], [document]);

  return <>
    <AppHeader token={token} email={email} fullName={fullName} conversations={conversations} onLogout={onLogout} />
    <main className="shell">
<section id="workspace-view" className="workspace">
        <div className="workspace-main">
          <div className="workspace-heading"><div><div className="eyebrow"><span className="eyebrow-line" /> RESEARCH WORKSPACE</div><h1>Paper library</h1><p>Bring a paper in. PaperMind will map its contents and make it searchable.</p></div>
            <button className="button button-primary" type="button" onClick={() => { document.getElementById('upload-card')?.scrollIntoView({ behavior: 'smooth', block: 'center' }); document.querySelector('input[name="file"]')?.focus({ preventScroll: true }); }}>＋ Add a paper</button>
          </div>
          <section id="upload-card" className="upload-card">
            <div className="upload-copy"><span className="upload-icon">↑</span><div><h2>Upload a research paper</h2><p>PDF required. Add MinerU structured JSON if you already have it.</p></div></div>
            <form className="upload-form" onSubmit={submitUpload}>
              <label className="field file-field">Research paper (PDF)<input name="file" type="file" accept="application/pdf,.pdf" required /></label>
              <label className="field file-field">MinerU JSON <span className="optional">optional</span><input name="structured_content" type="file" accept="application/json,.json" /></label>
              <button className="button button-dark" type="submit" disabled={uploadBusy}>{uploadBusy ? 'Uploading…' : 'Upload and process →'}</button>
            </form>
            <div className="upload-note"><span>ⓘ</span> Without JSON, the server needs <code>MINERU_COMMAND</code> configured. Extraction can take several minutes.</div>
          </section>

          {documentId && <section className="document-panel" ref={documentPanelRef}>
            <div className="document-head"><div className="document-identity"><span className="paper-icon">▤</span><div>
              <div className="document-title">{document?.title || document?.filename || 'Processing document'}</div><div className="document-filename">{document?.filename || ('Document ' + documentId.slice(0, 8))} · {documentId}</div>
            </div></div>
              <div className="document-head-actions"><span className={'status-pill ' + (document?.status || 'processing')}><i /><span>{document?.status || 'Loading'}</span></span>
                {document?.status === 'ready' && <button className="button button-quiet" type="button" onClick={() => setNetworkOpen((open) => !open)}>Paper citations</button>}
                <button className="icon-button" type="button" aria-label="Close document" onClick={closeDocument}>×</button>
              </div>
            </div>
            {(!document || (document.status !== 'ready' && document.status !== 'failed')) && <div className="processing-state"><div className="progress-track"><div className="progress-bar" /></div><span>{document?.status === 'uploaded' ? 'Queued for processing…' : 'Extracting and indexing your paper…'}</span></div>}
            {document?.error && document.status === 'failed' && <div className="error-banner">{document.error}</div>}
            {document?.error && document.status !== 'failed' && <div className="network-status">{document.error}</div>}

            {document?.status === 'ready' && <>
              <div className="summary-cards">{summary.map(([label, value]) => <div className="summary-card" key={label}><span>{label}</span><b>{value ?? '—'}</b></div>)}</div>
              <nav className="tabs" aria-label="Document views">
                {[['ask-panel', 'Ask paper'], ['elements-panel', 'Elements', elementTotal], ['chunks-panel', 'Chunks', chunkTotal], ['graph-panel', 'Citation graph', graph?.edges?.length ?? document.citation_edge_count]].map(([id, label, count]) => <button className={'tab' + (activeTab === id ? ' active' : '')} data-panel={id} type="button" key={id} onClick={() => setActiveTab(id)}>{label}{count != null && <span className="tab-count">{count}</span>}</button>)}
              </nav>
              {activeTab === 'ask-panel' && <section className="tab-panel active">
                <div className="ask-layout"><div className="ask-main">
                  <div className="panel-heading"><div><span className="eyebrow">PAPER Q&amp;A</span><h2>Ask this paper</h2><p className="panel-description">Follow up as you explore. Answers and source passages stay in this thread.</p></div><span className="grounded-label">✳ GROUNDED IN THIS PAPER</span></div>
                  <div className="chat-thread" ref={chatRef}>{messages.length === 0 ? <div className="chat-welcome"><span>✳</span><div><strong>Start exploring this paper</strong><p>Ask about its methods, findings, or a figure. I’ll bring back relevant passages and available image assets.</p></div></div> : messages.map((message, index) => <ChatMessage key={message.id || index} message={message} token={token} documentId={documentId} />)}</div>
                  <form className="question-form" onSubmit={submitQuestion}>
                    <textarea name="question" rows="2" maxLength="4000" required value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} placeholder="Ask a follow-up or ask about a figure…" />
                    <div className="question-controls"><div className="control-group">
                      <label>Search mode<select value={searchMode} onChange={(event) => setSearchMode(event.target.value)}><option value="hybrid">Hybrid</option><option value="dense">Semantic</option><option value="bm25">Keyword</option></select></label>
                      <label>Sources<select value={sourceCount} onChange={(event) => setSourceCount(Number(event.target.value))}><option value="3">3</option><option value="5">5</option><option value="8">8</option><option value="10">10</option></select></label>
                      <label className="check-control"><input type="checkbox" checked={includeReferences} onChange={(event) => setIncludeReferences(event.target.checked)} /> Include references</label>
                      <span className="enter-hint">Enter to send · Shift+Enter for new line</span>
                    </div><button className="button button-primary" type="submit" disabled={questionBusy}>{questionBusy ? 'Searching…' : 'Send ↗'}</button></div>
                  </form>
                </div><aside className="ask-aside"><span className="aside-icon">⌁</span><h3>Answers with receipts</h3><p>PaperMind searches the paper’s passages and shows where each answer came from.</p><div className="aside-rule" /><span className="aside-caption">TIP</span><p className="tip-copy">Ask one clear question at a time for focused answers.</p></aside></div>
              </section>}
              {activeTab === 'elements-panel' && <section className="tab-panel active"><div className="panel-heading"><div><span className="eyebrow">NORMALIZED CONTENT</span><h2>Document elements</h2><p className="panel-description">Structured blocks extracted from each page, in reading order.</p></div><Pagination offset={elementOffset} total={elementTotal} limit={PAGE_SIZE} onChange={setElementOffset} /></div>
                <div className="record-list">{elements.length ? elements.map((item, index) => <ElementCard key={item.element_id || index} item={item} index={index} token={token} documentId={documentId} />) : <EmptyMessage>No normalized elements were returned.</EmptyMessage>}</div>
              </section>}
              {activeTab === 'chunks-panel' && <section className="tab-panel active"><div className="panel-heading"><div><span className="eyebrow">RETRIEVAL UNITS</span><h2>Searchable chunks</h2><p className="panel-description">Content units used by the retrieval system.</p></div><Pagination offset={chunkOffset} total={chunkTotal} limit={PAGE_SIZE} onChange={setChunkOffset} /></div>
                <div className="record-list">{chunks.length ? chunks.map((chunk) => <article className="record-card" key={chunk.chunk_id}><div className="record-header"><span className="type-pill">{chunk.type}</span><span className="record-location">Page {chunk.metadata?.page ?? '—'} · {chunk.metadata?.section || 'Unsectioned'}</span><span className="record-id">{chunk.chunk_id}</span></div><MathText className="record-content" content={chunk.content} displayMath={chunk.type === 'equation'} />{chunk.metadata?.caption && <div className="record-caption">{chunk.metadata.caption}</div>}</article>) : <EmptyMessage>No chunks were returned.</EmptyMessage>}</div>
              </section>}
              {activeTab === 'graph-panel' && <GraphPanel graph={graph} />}
            </>}

            {networkOpen && document?.status === 'ready' && <section className="network-card">
              <div className="panel-heading"><div><span className="eyebrow">THIS PAPER’S REFERENCES</span><h2>Citation network</h2><p className="panel-description">Showing citations from the paper open in this chat.</p></div><div className="network-actions">
                <button className="button button-quiet" type="button" onClick={rebuildNetwork} disabled={network?.loading}>Rebuild this paper</button>
                <button className="icon-button" type="button" aria-label="Refresh this paper’s network" title="Refresh network" onClick={() => { setNetwork(null); setNetworkRefresh((value) => value + 1); }}>↻</button>
                <button className="icon-button" type="button" aria-label="Close network" onClick={() => setNetworkOpen(false)}>×</button>
              </div></div>
              {network?.error ? <div className="network-status">Could not load this paper’s citation network: {network.error}</div> : network?.loading ? <div className="network-status">Rebuilding citations for this paper…</div> : <PaperCitationNetwork data={network || { nodes: [], edges: [] }} documentId={documentId} onSelectDocument={openDocument} />}
            </section>}
          </section>}

          {!documentId && <section className="empty-library"><div className="empty-art"><span className="art-page art-back" /><span className="art-page art-front"><i /><i /><i /><i /></span><span className="art-spark">✳</span></div><h2>Your research desk is ready</h2><p>Upload your first paper to see its extracted structure and start asking questions.</p></section>}
          <footer className="workspace-footer"><span>PaperMind · Research, connected.</span><span>Pipeline powered by MinerU + retrieval augmented generation</span></footer>
        </div>
        <ConversationSidebar conversations={conversations} documentId={documentId} onSelect={openDocument} onRefresh={loadConversations} />
      </section>
    </main>
  </>;
}
