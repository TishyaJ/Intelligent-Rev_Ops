import React, { useState, useEffect } from 'react';
import { api } from '../api';
import { SignalBadge } from './AccountTable';

export default function DraftPanel({
  selectedAccount,
  currentDraft,
  draftId,
  isDrafting,
  hitlResult,
  agentRun,
  onHitlAction,
  onGenerateDraft,
  onDraftUpdated,
}) {
  const [isEditing, setIsEditing] = useState(false);
  const [editSubject, setEditSubject] = useState('');
  const [editBody, setEditBody] = useState('');
  const [feedback, setFeedback] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (currentDraft) {
      setEditSubject(currentDraft.subject || '');
      setEditBody(currentDraft.body || '');
      setIsEditing(false);
      setFeedback('');
    }
  }, [currentDraft]);

  const handleApprove = async () => {
    if (!draftId && !currentDraft) return;
    setSubmitting(true);
    try {
      if (draftId) {
        await api.approveDraft(draftId, feedback, 'Account Executive');
      }
      onHitlAction?.({
        type: 'success',
        msg: `Approved and recorded. Use the explicit delivery endpoint when ready to send.`,
      });
    } catch (err) {
      onHitlAction?.({
        type: 'danger',
        msg: `Approval failed: ${err.message}`,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleReject = async () => {
    if (!draftId && !currentDraft) return;
    setSubmitting(true);
    try {
      if (draftId) {
        await api.rejectDraft(draftId, feedback, 'Account Executive');
      }
      onHitlAction?.({
        type: 'danger',
        msg: 'Rejected and recorded in the audit trail.',
      });
    } catch (err) {
      onHitlAction?.({
        type: 'danger',
        msg: `Rejection failed: ${err.message}`,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSaveRevision = async () => {
    if (!draftId && !currentDraft) return;
    setSubmitting(true);
    try {
      if (draftId) {
        const res = await api.reviseDraft(draftId, {
          subject: editSubject,
          body: editBody,
          feedback,
          reviewer: 'Account Executive',
        });
        if (res.draft) {
          onDraftUpdated?.({
            ...currentDraft,
            subject: res.draft.subject,
            body: res.draft.body,
          });
        }
      }
      setIsEditing(false);
      onHitlAction?.({
        type: 'success',
        msg: `✓ Revision saved to database. Ready for dispatch approval.`,
      });
    } catch (err) {
      onHitlAction?.({
        type: 'danger',
        msg: `Revision failed: ${err.message}`,
      });
    } finally {
      setSubmitting(false);
    }
  };

  if (!selectedAccount) {
    return (
      <div style={{ padding: 24, textAlign: 'center', color: 'var(--muted)' }}>
        Select an account from the monitor table to view recovery strategies and drafts.
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Account Context Banner */}
      <div style={{ background: 'var(--surface2)', padding: 14, borderRadius: 8, border: '1px solid var(--border)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
          <div style={{ fontWeight: 700, fontSize: 16, color: 'var(--text)' }}>{selectedAccount.name}</div>
          <SignalBadge signal={selectedAccount.signal} />
        </div>
        <div style={{ display: 'flex', gap: 14, fontSize: 12, color: 'var(--muted)' }}>
          <span>CMRR: <strong>${(selectedAccount.cmrr || 0).toLocaleString()}</strong></span>
          <span>Risk: <strong style={{ color: 'var(--danger)' }}>{selectedAccount.risk?.toFixed(2)}</strong></span>
          <span>Tier: <strong>{selectedAccount.tier}</strong></span>
        </div>
      </div>

      {/* Trigger button if no draft yet */}
      {!currentDraft && !isDrafting && (
        <button
          className="btn btn-approve btn-full"
          onClick={() => onGenerateDraft?.(selectedAccount)}
          style={{ cursor: 'pointer', padding: 12 }}
        >
          🤖 Generate AI Recovery Draft
        </button>
      )}

      {/* Loading State */}
      {isDrafting && (
        <div className="draft-box" style={{ textAlign: 'center', padding: 32 }}>
          <div style={{ fontSize: 28, marginBottom: 12 }}>⚡</div>
          <div style={{ fontWeight: 600, color: 'var(--accent)' }}>Orchestrating AI Recovery Playbook...</div>
          <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 6 }}>
            Applying behavioral psychology framework & Groq Llama-3.1 generation
          </div>
        </div>
      )}

      {agentRun && !isDrafting && (
        <div className="draft-card" style={{ marginBottom: 12 }}>
          <div className="draft-card-header">
            <span className="tag orange">LANGGRAPH RUN #{agentRun.id}</span>
            <span className="tag green">{agentRun.status}</span>
          </div>
          <p style={{ fontSize: 12, color: 'var(--muted)', margin: '10px 0 6px' }}>
            Policy: {agentRun.proposals?.[0]?.policy_decision || 'loading'} · Email dispatch remains human-approved.
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
            {agentRun.steps?.map((step) => (
              <span className="tag" key={step.node_name}>{step.node_name}: {step.status}</span>
            ))}
          </div>
        </div>
      )}

      {currentDraft?.retrieval_sources?.length > 0 && (
        <div className="draft-card" style={{ marginBottom: 12 }}>
          <div className="draft-card-header">
            <span className="tag green">GROUNDED SOURCES</span>
          </div>
          {currentDraft.retrieval_sources.map((source) => (
            <p key={source.document_id} style={{ fontSize: 12, margin: '8px 0' }}>
              {source.source_url ? (
                <a href={source.source_url} target="_blank" rel="noreferrer">{source.title}</a>
              ) : source.title}
              <span style={{ color: 'var(--muted)' }}> · relevance {source.score}</span>
            </p>
          ))}
        </div>
      )}

      {/* Generated Draft Panel */}
      {currentDraft && !isDrafting && (
        <div className="draft-box">
          <div className="draft-header" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
            <div style={{ flex: 1 }}>
              <div style={{ fontSize: 11, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 0.5 }}>Subject</div>
              {isEditing ? (
                <input
                  type="text"
                  value={editSubject}
                  onChange={(e) => setEditSubject(e.target.value)}
                  style={{
                    width: '100%',
                    background: 'var(--surface)',
                    border: '1px solid var(--border)',
                    borderRadius: 4,
                    color: 'var(--text)',
                    padding: '6px 8px',
                    fontSize: 13,
                    marginTop: 4,
                  }}
                />
              ) : (
                <div className="draft-subject" style={{ fontWeight: 600, color: 'var(--text)' }}>
                  {currentDraft.subject}
                </div>
              )}
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 4 }}>
              <span className="tag orange">{currentDraft.framework || 'Behavioral Recovery'}</span>
              {currentDraft.latency_ms && (
                <span style={{ fontSize: 10, color: 'var(--muted)' }}>{currentDraft.latency_ms}ms · {currentDraft.model_used?.split('/').pop()}</span>
              )}
            </div>
          </div>

          <div style={{ marginTop: 12 }}>
            <div style={{ fontSize: 11, color: 'var(--muted)', textTransform: 'uppercase', letterSpacing: 0.5, marginBottom: 4 }}>
              Email Body (HITL Review)
            </div>
            {isEditing ? (
              <textarea
                value={editBody}
                onChange={(e) => setEditBody(e.target.value)}
                rows={8}
                style={{
                  width: '100%',
                  background: 'var(--surface)',
                  border: '1px solid var(--border)',
                  borderRadius: 4,
                  color: 'var(--text)',
                  padding: '8px',
                  fontSize: 13,
                  fontFamily: 'inherit',
                  lineHeight: 1.5,
                }}
              />
            ) : (
              <div
                className="draft-body"
                style={{
                  whiteSpace: 'pre-wrap',
                  background: 'var(--surface)',
                  padding: 12,
                  borderRadius: 6,
                  border: '1px solid var(--border)',
                  fontSize: 13,
                  lineHeight: 1.6,
                }}
              >
                {currentDraft.body}
              </div>
            )}
          </div>

          {/* Feedback & Reviewer Controls */}
          <div style={{ marginTop: 12 }}>
            <input
              type="text"
              placeholder="Reviewer feedback (optional — saved to audit history)"
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              style={{
                width: '100%',
                background: 'var(--surface)',
                border: '1px solid var(--border)',
                borderRadius: 4,
                color: 'var(--text)',
                padding: '6px 10px',
                fontSize: 12,
              }}
            />
          </div>

          {/* Action Buttons */}
          <div style={{ display: 'flex', gap: 8, marginTop: 14, flexWrap: 'wrap' }}>
            {isEditing ? (
              <>
                <button
                  className="btn btn-approve"
                  onClick={handleSaveRevision}
                  disabled={submitting}
                  style={{ flex: 1, cursor: 'pointer' }}
                >
                  ✓ Save Revision
                </button>
                <button
                  className="btn btn-reject"
                  onClick={() => setIsEditing(false)}
                  disabled={submitting}
                  style={{ cursor: 'pointer' }}
                >
                  Cancel
                </button>
              </>
            ) : (
              <>
                <button
                  className="btn btn-approve"
                  onClick={handleApprove}
                  disabled={submitting}
                  style={{ flex: 1, cursor: 'pointer' }}
                >
                  ✓ Approve & Send
                </button>
                <button
                  className="btn-sm"
                  onClick={() => setIsEditing(true)}
                  disabled={submitting}
                  style={{
                    background: 'var(--surface2)',
                    border: '1px solid var(--border)',
                    color: 'var(--text)',
                    padding: '8px 12px',
                    borderRadius: 6,
                    cursor: 'pointer',
                  }}
                >
                  ✏️ Edit
                </button>
                <button
                  className="btn btn-reject"
                  onClick={handleReject}
                  disabled={submitting}
                  style={{ flex: 1, cursor: 'pointer' }}
                >
                  ✗ Reject Draft
                </button>
              </>
            )}
          </div>

          {/* Decision Outcome Banner */}
          {hitlResult && (
            <div
              style={{
                color: hitlResult.type === 'danger' ? 'var(--danger)' : 'var(--accent)',
                background: 'var(--surface)',
                padding: 10,
                border: `1px solid ${hitlResult.type === 'danger' ? 'var(--danger)' : 'var(--accent)'}`,
                borderRadius: 6,
                marginTop: 12,
                fontSize: 12,
                fontWeight: 500,
              }}
            >
              {hitlResult.msg}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
