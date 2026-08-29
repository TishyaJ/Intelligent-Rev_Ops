import React from 'react';
import { getRiskColor } from '../utils/formatters';

export function SignalBadge({ signal }) {
  const map = {
    usage_drop: <span className="tag orange">📉 Usage Drop</span>,
    champion: <span className="tag blue">👤 Champion Left</span>,
    competitor: <span className="tag red">⚔️ Competitor</span>,
    payment: <span className="tag purple">💳 Payment Overdue</span>,
    normal: <span className="tag green">✓ Healthy</span>,
  };
  return map[signal] || <span className="tag default">{signal}</span>;
}

export default function AccountTable({
  accounts,
  selectedAccountId,
  onSelectAccount,
  onDraftClick,
  searchQuery,
  setSearchQuery,
  signalFilter,
  setSignalFilter,
}) {
  const atRiskAccounts = accounts.filter((a) => a.risk >= 0.5);
  const totalCMRR = accounts.reduce((acc, a) => acc + (a.cmrr || 0), 0);
  const atRiskCMRR = atRiskAccounts.reduce((acc, a) => acc + (a.cmrr || 0), 0);
  const avgRisk = accounts.length > 0
    ? (accounts.reduce((acc, a) => acc + a.risk, 0) / accounts.length) * 100
    : 0;

  return (
    <div>
      {/* KPI Metrics Strip */}
      <div className="metrics-row">
        <div className="metric-card red">
          <div className="metric-label">AT-RISK CMRR</div>
          <div className="metric-value red">${Math.round(atRiskCMRR).toLocaleString()}</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            {atRiskAccounts.length} of {accounts.length} accounts flagged
          </div>
        </div>

        <div className="metric-card orange">
          <div className="metric-label">PORTFOLIO CHURN PROB</div>
          <div className="metric-value orange">{avgRisk.toFixed(1)}%</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            Random Forest ML scoring
          </div>
        </div>

        <div className="metric-card green">
          <div className="metric-label">MONITORED ARR</div>
          <div className="metric-value green">${Math.round((totalCMRR * 12) / 1000).toLocaleString()}K</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            Active telemetry sweep
          </div>
        </div>

        <div className="metric-card blue">
          <div className="metric-label">AGENT RECOVERY CVR</div>
          <div className="metric-value blue">38.2%</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            Human-validated plays
          </div>
        </div>
      </div>

      {/* Table Container */}
      <div className="table-wrap" style={{ marginTop: 20 }}>
        <div className="table-header-row" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
          <div className="section-title">Telemetry Accounts Monitor ({accounts.length})</div>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
            <input
              type="text"
              placeholder="Search accounts..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{
                background: 'var(--surface2)',
                border: '1px solid var(--border)',
                borderRadius: 6,
                padding: '6px 12px',
                color: 'var(--text)',
                fontSize: 13,
                outline: 'none',
              }}
            />
            <select
              value={signalFilter}
              onChange={(e) => setSignalFilter(e.target.value)}
              style={{
                background: 'var(--surface2)',
                border: '1px solid var(--border)',
                borderRadius: 6,
                padding: '6px 12px',
                color: 'var(--text)',
                fontSize: 13,
                outline: 'none',
              }}
            >
              <option value="all">All Signals</option>
              <option value="usage_drop">Usage Drop</option>
              <option value="champion">Champion Inactive</option>
              <option value="competitor">Competitor</option>
              <option value="payment">Payment Overdue</option>
            </select>
          </div>
        </div>

        <table>
          <thead>
            <tr>
              <th>Account</th>
              <th>CMRR</th>
              <th>Risk Score</th>
              <th>Signal</th>
              <th>Activity</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {accounts.map((a) => {
              const isSelected = selectedAccountId === a.id;
              return (
                <tr
                  key={a.id}
                  onClick={() => onSelectAccount(a)}
                  className={isSelected ? 'selected' : ''}
                  style={{ cursor: 'pointer' }}
                >
                  <td>
                    <div style={{ fontWeight: 600, color: 'var(--text)' }}>{a.name}</div>
                    <div style={{ fontSize: 11, color: 'var(--muted)' }}>{a.tier}</div>
                  </td>
                  <td style={{ fontWeight: 500 }}>${(a.cmrr || 0).toLocaleString()}</td>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <div className="risk-bar" style={{ width: 80 }}>
                        <div
                          className="risk-fill"
                          style={{
                            width: `${Math.min(a.risk * 100, 100)}%`,
                            background: getRiskColor(a.risk),
                          }}
                        />
                      </div>
                      <span style={{ fontWeight: 600, color: getRiskColor(a.risk), minWidth: 32 }}>
                        {a.risk.toFixed(2)}
                      </span>
                    </div>
                  </td>
                  <td>
                    <SignalBadge signal={a.signal} />
                  </td>
                  <td style={{ fontSize: 12, color: 'var(--muted)' }}>
                    {a.days ? `${a.days}d inactive` : 'Active today'}
                  </td>
                  <td>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        onDraftClick(a);
                      }}
                      className="btn-sm primary"
                      style={{ cursor: 'pointer' }}
                    >
                      ▶ Generate Draft
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
