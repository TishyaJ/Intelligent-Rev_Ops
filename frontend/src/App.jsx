import { useEffect, useState } from 'react';

import { api } from './api';
import AccountTable from './components/AccountTable';
import DraftPanel from './components/DraftPanel';
import KnowledgePanel from './components/KnowledgePanel';
import { useAccounts } from './hooks/useAccounts';

export default function App() {
  const {
    filteredAccounts,
    selectedAccount,
    selectedAccountId,
    setSelectedAccountId,
    searchQuery,
    setSearchQuery,
    signalFilter,
    setSignalFilter,
  } = useAccounts();
  const [currentTab, setCurrentTab] = useState('detail');
  const [currentDraft, setCurrentDraft] = useState(null);
  const [draftId, setDraftId] = useState(null);
  const [isDrafting, setIsDrafting] = useState(false);
  const [hitlResult, setHitlResult] = useState(null);
  const [agentRun, setAgentRun] = useState(null);
  const [backendStatus, setBackendStatus] = useState('checking');

  useEffect(() => {
    api.getHealth()
      .then(() => setBackendStatus('online'))
      .catch(() => setBackendStatus('offline'));
  }, []);

  const handleGenerateDraft = async (account) => {
    if (!account) return;
    setSelectedAccountId(account.id);
    setCurrentTab('draft');
    setIsDrafting(true);
    setCurrentDraft(null);
    setDraftId(null);
    setHitlResult(null);
    setAgentRun(null);

    try {
      const response = await api.generateDraft({ account_id: account.id });
      setCurrentDraft(response.draft);
      setDraftId(response.draft_id);
      const runResponse = await api.getAgentRun(response.agent_run_id);
      setAgentRun(runResponse.run);
    } catch (error) {
      setHitlResult({
        type: 'danger',
        msg: `Draft generation failed: ${error.message}`,
      });
    } finally {
      setIsDrafting(false);
    }
  };

  return (
    <>
      <header>
        <div className="logo">
          <div className="logo-dot" />
          REVOPS · RECOVERY WORKFLOW
        </div>
        <div className="header-right">
          <div className="status-badge">
            <div className="dot" />
            {backendStatus === 'online' ? 'API ONLINE' : 'API OFFLINE'}
          </div>
        </div>
      </header>

      <div className="app">
        <main className="main">
          <AccountTable
            accounts={filteredAccounts}
            selectedAccountId={selectedAccountId}
            onSelectAccount={(account) => {
              setSelectedAccountId(account.id);
              setCurrentTab('detail');
            }}
            onDraftClick={handleGenerateDraft}
            searchQuery={searchQuery}
            setSearchQuery={setSearchQuery}
            signalFilter={signalFilter}
            setSignalFilter={setSignalFilter}
          />
        </main>

        <aside className="right-panel">
          <div className="panel-tabs">
            <button
              className={`panel-tab ${currentTab === 'detail' ? 'active' : ''}`}
              onClick={() => setCurrentTab('detail')}
              type="button"
            >
              Account Detail
            </button>
            <button
              className={`panel-tab ${currentTab === 'draft' ? 'active' : ''}`}
              onClick={() => setCurrentTab('draft')}
              type="button"
            >
              Human Review
            </button>
            <button
              className={`panel-tab ${currentTab === 'knowledge' ? 'active' : ''}`}
              onClick={() => setCurrentTab('knowledge')}
              type="button"
            >
              Knowledge Base
            </button>
          </div>
          <div className="panel-content">
            {currentTab === 'knowledge' ? <KnowledgePanel /> : <DraftPanel
              selectedAccount={selectedAccount}
              currentDraft={currentDraft}
              draftId={draftId}
              isDrafting={isDrafting}
              hitlResult={hitlResult}
              agentRun={agentRun}
              onHitlAction={setHitlResult}
              onGenerateDraft={handleGenerateDraft}
              onDraftUpdated={setCurrentDraft}
            />}
          </div>
        </aside>
      </div>
    </>
  );
}
