import React from 'react';

export default function PipelineView({ selectedAccount, pipelineState }) {
  return (
    <div>
      <div className="section-title" style={{ marginBottom: 16 }}>
        Agentic Flow Architecture · Live Orchestration
      </div>

      {/* Visual Pipeline Bar */}
      <div className="pipeline-viz" style={{ marginBottom: 20 }}>
        <div className="pipe-node">
          <div className="pipe-circle done">⬢</div>
          <div className="pipe-label">
            INBOUND<br />WEBHOOK
          </div>
        </div>
        <div className="pipe-arrow done"></div>

        <div className="pipe-node">
          <div className="pipe-circle done">🔒</div>
          <div className="pipe-label">
            LOCAL NER<br />ANONYMIZE
          </div>
        </div>
        <div className="pipe-arrow done"></div>

        <div className="pipe-node">
          <div className="pipe-circle done">◬</div>
          <div className="pipe-label">
            ML SCORING<br />+ NLI INTENT
          </div>
        </div>
        <div className="pipe-arrow done"></div>

        <div className="pipe-node">
          <div className="pipe-circle done">◭</div>
          <div className="pipe-label">
            STRATEGIST<br />GROQ DRAFT
          </div>
        </div>
        <div className={`pipe-arrow ${pipelineState === 'done' ? 'done' : ''}`}></div>

        <div className="pipe-node">
          <div className={`pipe-circle ${pipelineState === 'paused' ? 'active' : 'done'}`}>
            ⏸
          </div>
          <div className="pipe-label">
            HITL GATE<br />HUMAN AE
          </div>
        </div>
        <div className={`pipe-arrow ${pipelineState === 'done' ? 'done' : ''}`}></div>

        <div className="pipe-node">
          <div className={`pipe-circle ${pipelineState === 'done' ? 'done' : 'idle'}`}>
            ◈
          </div>
          <div className="pipe-label">
            DISPATCH /<br />RLHF LOG
          </div>
        </div>
      </div>

      {/* Step by Step Engineering Explanations */}
      <div className="table-wrap">
        <div className="table-header-row">
          <div className="section-title">Pipeline Stage Trace & Architecture</div>
        </div>
        <div style={{ padding: 16, display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="flow-step">
            <div className="flow-icon done">⬢</div>
            <div className="flow-body">
              <div className="flow-title">1. Inbound Signal Ingestion</div>
              <div className="flow-desc">
                FastAPI receiver (<code>POST /webhooks/event</code> or <code>/webhooks/hubspot</code>) verifies HMAC signatures and logs telemetry for {selectedAccount?.name || 'monitored accounts'}.
              </div>
              <div className="flow-code">FastAPI Async · PostgreSQL / SQLite persistence</div>
            </div>
          </div>

          <div className="flow-step">
            <div className="flow-icon done">🔒</div>
            <div className="flow-body">
              <div className="flow-title">2. Local PII Anonymization (Zero Cloud Leakage)</div>
              <div className="flow-desc">
                SpaCy / regex masks names, emails, phones, and corporate identifiers locally before any payload leaves the server boundary.
              </div>
              <div className="flow-code">models/ner_extractor.py · [PERSON], [ORG], [EMAIL] tags</div>
            </div>
          </div>

          <div className="flow-step">
            <div className="flow-icon done">◬</div>
            <div className="flow-body">
              <div className="flow-title">3. Intelligence Analyst & Risk Scoring</div>
              <div className="flow-desc">
                Random Forest classifier computes vectorized churn probabilities alongside HuggingFace/Keyword zero-shot intent classification.
              </div>
              <div className="flow-code">agents/analyst_agent.py · ChurnScoringPipeline.predict_batch()</div>
            </div>
          </div>

          <div className="flow-step">
            <div className="flow-icon done">◭</div>
            <div className="flow-body">
              <div className="flow-title">4. Sales Strategist Agent · Psychology Framework</div>
              <div className="flow-desc">
                Selects Chris Voss behavioral framework (Empathy Labeling, Continuity Bridge, Tactical Mirror) and generates draft via LiteLLM & Groq Llama-3.1.
              </div>
              <div className="flow-code">agents/prompts/*.md · api/services/llm_service.py</div>
            </div>
          </div>

          <div className="flow-step">
            <div className="flow-icon" style={{ background: pipelineState === 'paused' ? 'var(--warn)' : 'var(--accent)' }}>
              ⏸
            </div>
            <div className="flow-body">
              <div
                className="flow-title"
                style={{ color: pipelineState === 'paused' ? 'var(--warn)' : 'var(--text)' }}
              >
                5. Human-in-the-Loop (HITL) Gate
              </div>
              <div className="flow-desc">
                {pipelineState === 'paused'
                  ? 'Execution safely paused. Draft awaiting AE review, edit, or approval before any email can be sent.'
                  : 'HITL Gate cleared. Decision recorded to hitl_decisions table.'}
              </div>
              <div className="flow-code">api/frontend_handler.py · POST /api/drafts/{'{id}'}/approve | reject | revise</div>
            </div>
          </div>

          <div className="flow-step">
            <div className="flow-icon" style={{ background: pipelineState === 'done' ? 'var(--accent)' : 'var(--surface2)' }}>
              ◈
            </div>
            <div className="flow-body">
              <div
                className="flow-title"
                style={{ color: pipelineState === 'done' ? 'var(--accent)' : 'var(--muted)' }}
              >
                6. Execution & Continuous Learning (RLHF)
              </div>
              <div className="flow-desc">
                Approved drafts queued for CRM dispatch. Rejection reasons and human revisions are logged as structured feedback for prompt versioning and future model fine-tuning.
              </div>
              <div className="flow-code">HitlDecision ORM · Feedback telemetry</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
