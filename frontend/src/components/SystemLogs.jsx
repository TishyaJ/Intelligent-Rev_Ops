import React from 'react';

export default function SystemLogs({ clientLogs = [], backendEvents = [] }) {
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div className="section-title">System Audit & Execution Logs</div>
        <span className="tag blue">Live Event Stream · DB Persisted</span>
      </div>

      {/* Backend Database Events */}
      <div className="table-wrap" style={{ marginBottom: 20 }}>
        <div className="table-header-row">
          <div className="section-title" style={{ fontSize: 13 }}>
            FastAPI / DB Inbound Events (events table)
          </div>
        </div>
        {backendEvents.length === 0 ? (
          <div style={{ padding: 16, color: 'var(--muted)', fontSize: 12 }}>
            No inbound webhook events received in this session yet.
          </div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Event ID</th>
                <th>Type</th>
                <th>Signal</th>
                <th>Status</th>
                <th>NER Masked</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {backendEvents.map((evt) => (
                <tr key={evt.id}>
                  <td><code>#{evt.id}</code></td>
                  <td><strong>{evt.event_type}</strong></td>
                  <td><span className="tag orange">{evt.signal || 'processing'}</span></td>
                  <td>
                    <span className={`tag ${evt.status === 'completed' ? 'green' : 'blue'}`}>
                      {evt.status}
                    </span>
                  </td>
                  <td>{evt.entities_masked} entities ({evt.ner_backend || 'spaCy'})</td>
                  <td style={{ fontSize: 11, color: 'var(--muted)' }}>
                    {evt.received_at ? new Date(evt.received_at).toLocaleTimeString() : 'Recent'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Client Application Activity Logs */}
      <div className="table-wrap" style={{ padding: 16 }}>
        <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)', marginBottom: 12 }}>
          Client Session Trace
        </div>
        {clientLogs.map((l, i) => (
          <div key={i} className="log-entry">
            <span className="log-time">{l.time}</span>
            <span className={`log-level ${l.level}`}>{l.level.toUpperCase()}</span>
            <span className="log-msg">{l.msg}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
