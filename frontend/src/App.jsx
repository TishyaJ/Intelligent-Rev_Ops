import React, { useState, useEffect, useCallback } from 'react';
import './App.css';
import { api } from './api';
import { useAccounts } from './hooks/useAccounts';
import { useEvents } from './hooks/useEvents';
import AccountTable from './components/AccountTable';
import DraftPanel from './components/DraftPanel';
import PipelineView from './components/PipelineView';
import RoiModel from './components/RoiModel';
import SystemLogs from './components/SystemLogs';

export default function App() {
  const [clientLogs, setClientLogs] = useState([
    { time: '08:00:01', level: 'info', msg: 'System initialized. Connecting to FastAPI backend...' },
  ]);

  // Stable reference — never recreated, so it never causes children to re-render.
  const addLog = useCallback((level, msg) => {
    const d = new Date();
    const time = `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}:${d.getSeconds().toString().padStart(2, '0')}`;
    setClientLogs((prev) => [{ time, level, msg }, ...prev.slice(0, 49)]);
  }, []); // empty deps — setClientLogs is always stable

  const {
    accounts,
    filteredAccounts,
    selectedAccount,
    selectedAccountId,
    setSelectedAccountId,
    searchQuery,
    setSearchQuery,
    signalFilter,
    setSignalFilter,
  } = useAccounts(addLog);

  const { events: backendEvents, refreshEvents } = useEvents();

  const [currentView, setCurrentView] = useState('accounts');
  const [currentTab, setCurrentTab] = useState('detail');
  const [currentDraft, setCurrentDraft] = useState(null);
  const [draftId, setDraftId] = useState(null);
  const [isDrafting, setIsDrafting] = useState(false);
  const [hitlResult, setHitlResult] = useState(null);
  const [pipelineState, setPipelineState] = useState('paused');
  const [backendStatus, setBackendStatus] = useState('checking');

  // Check health on mount
  useEffect(() => {
    async function checkHealth() {
      try {
        const health = await api.getHealth();
        if (health.status === 'operational') {
          setBackendStatus('online');
          addLog('ok', `FastAPI backend v${health.version || '0.1.0'} online.`);
        }
      } catch {
        setBackendStatus('offline');
        addLog('warn', 'Backend offline. Running in frontend demonstration mode.');
      }
    }
    checkHealth();
  }, []);

  const handleGenerateDraft = async (account) => {
    if (!account) return;
    setSelectedAccountId(account.id);
    setCurrentTab('draft');
    setIsDrafting(true);
    setCurrentDraft(null);
    setDraftId(null);
    setHitlResult(null);
    setPipelineState('paused');

    addLog('info', `Routing recovery draft request for ${account.name} (${account.signal})`);
    try {
      const res = await api.generateDraft({
        account_id: account.id,
      });

      if (res.status === 'success' && res.draft) {
        setCurrentDraft(res.draft);
        setDraftId(res.draft_id);
        addLog('ok', `Draft #${res.draft_id} generated via ${res.draft.model_used} in ${res.draft.latency_ms}ms.`);
        refreshEvents();
      }
    } catch (err) {
      addLog('err', `Draft generation failed (${err.message}). Please retry after resolving the backend error.`);
      setHitlResult({ type: 'danger', msg: 'Draft generation failed. No local demo draft was created.' });
    } finally {
      setIsDrafting(false);
    }
  };

  const handleHitlAction = (result) => {
    setHitlResult(result);
    setPipelineState('done');
    refreshEvents();
  };

  return (
    <>
      <header>
        <div className="logo">
          <div className="logo-dot"></div>
          REVOPS · INTELLIGENT RECOVERY AGENT
        </div>
        <div className="header-right">
          <div className="status-badge">
            <div
              className="dot"
              style={{
                background: backendStatus === 'online' ? 'var(--accent)' : 'var(--warn)',
              }}
            />
            {backendStatus === 'online' ? 'FASTAPI + ML ONLINE · 2/2' : 'OFFLINE DEMO MODE'}
          </div>
        </div>
      </header>

      <div className="app">
        {/* Navigation Sidebar */}
        <nav className="sidebar">
          <div className="nav-section">
            <div className="nav-label">Operations</div>
            <div
              className={`nav-item ${currentView === 'accounts' ? 'active' : ''}`}
              onClick={() => setCurrentView('accounts')}
            >
              <span className="icon">⬡</span> Account Monitor
            </div>
            <div
              className={`nav-item ${currentView === 'pipeline' ? 'active' : ''}`}
              onClick={() => setCurrentView('pipeline')}
            >
              <span className="icon">◎</span> Agent Pipeline
            </div>
            <div
              className={`nav-item ${currentView === 'roi' ? 'active' : ''}`}
              onClick={() => setCurrentView('roi')}
            >
              <span className="icon">◈</span> ROI Model
            </div>
          </div>
          <div className="nav-section">
            <div className="nav-label">System</div>
            <div
              className={`nav-item ${currentView === 'logs' ? 'active' : ''}`}
              onClick={() => setCurrentView('logs')}
            >
              <span className="icon">≡</span> System Logs
            </div>
          </div>
        </nav>

        {/* Main Dashboard Body */}
        <main className="main">
          {currentView === 'accounts' && (
            <AccountTable
              accounts={filteredAccounts}
              selectedAccountId={selectedAccountId}
              onSelectAccount={(acc) => {
                setSelectedAccountId(acc.id);
                setCurrentTab('detail');
              }}
              onDraftClick={handleGenerateDraft}
              searchQuery={searchQuery}
              setSearchQuery={setSearchQuery}
              signalFilter={signalFilter}
              setSignalFilter={setSignalFilter}
            />
          )}

          {currentView === 'pipeline' && (
            <PipelineView
              selectedAccount={selectedAccount}
              pipelineState={pipelineState}
            />
          )}

          {currentView === 'roi' && (
            <RoiModel accounts={accounts} />
          )}

          {currentView === 'logs' && (
            <SystemLogs
              clientLogs={clientLogs}
              backendEvents={backendEvents}
            />
          )}
        </main>

        {/* Right Action & HITL Panel */}
        <aside className="right-panel">
          <div className="panel-tabs">
            <div
              className={`panel-tab ${currentTab === 'detail' ? 'active' : ''}`}
              onClick={() => setCurrentTab('detail')}
            >
              Account Detail
            </div>
            <div
              className={`panel-tab ${currentTab === 'draft' ? 'active' : ''}`}
              onClick={() => setCurrentTab('draft')}
            >
              HITL Review Gate
            </div>
          </div>

          <div className="panel-content">
            <DraftPanel
              selectedAccount={selectedAccount}
              currentDraft={currentDraft}
              draftId={draftId}
              isDrafting={isDrafting}
              hitlResult={hitlResult}
              onHitlAction={handleHitlAction}
              onGenerateDraft={handleGenerateDraft}
              onLog={addLog}
            />
          </div>
        </aside>
      </div>
    </>
  );
}
