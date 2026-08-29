import React from 'react';

export default function RoiModel({ accounts = [] }) {
  const atRiskMRR = accounts.reduce((s, a) => s + (a.cmrr || 0), 0);
  const highRisk = accounts.filter((a) => (a.risk || 0) >= 0.75);
  const highRiskMRR = highRisk.reduce((s, a) => s + (a.cmrr || 0), 0);
  const recoveredMRR = Math.round(highRiskMRR * 0.35);
  const annualRecovery = recoveredMRR * 12;
  const implCost = 30000;
  const agentOpsCost = 8400;
  const totalCost = implCost + agentOpsCost;
  const netROI = annualRecovery - totalCost;
  const roiPct = totalCost > 0 ? Math.round((netROI / totalCost) * 100) : 0;

  const signalGroups = [
    { label: 'Usage Drop', key: 'usage_drop', color: 'orange', cvrRate: '42%', avgRecovery: '$3,200', framework: 'Empathy Labeling' },
    { label: 'Champion Left', key: 'champion', color: 'blue', cvrRate: '28%', avgRecovery: '$5,800', framework: 'Continuity Bridge' },
    { label: 'Competitor Threat', key: 'competitor', color: 'red', cvrRate: '35%', avgRecovery: '$6,100', framework: 'Tactical Mirror' },
    { label: 'Payment / DSO', key: 'payment', color: 'purple', cvrRate: '61%', avgRecovery: '$1,900', framework: 'Calibrated Ask' },
  ];

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
        <div className="section-title">Quantified Business Impact Model</div>
        <span className="tag green">Live · Computed from {accounts.length} monitored accounts</span>
      </div>

      {/* Top KPI Metrics */}
      <div className="metrics-row" style={{ marginBottom: 24 }}>
        <div className="metric-card red">
          <div className="metric-label">AT-RISK ARR</div>
          <div className="metric-value red">${((atRiskMRR * 12) / 1000).toFixed(0)}K</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            {accounts.length} accounts monitored
          </div>
        </div>
        <div className="metric-card green">
          <div className="metric-label">PROJECTED RECOVERY</div>
          <div className="metric-value green">${(annualRecovery / 1000).toFixed(0)}K</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            35% win-back benchmark · annual
          </div>
        </div>
        <div className="metric-card orange">
          <div className="metric-label">TOTAL SYSTEM COST</div>
          <div className="metric-value orange">${(totalCost / 1000).toFixed(0)}K</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            Setup + 12-mo AWS/LLM ops
          </div>
        </div>
        <div className="metric-card blue">
          <div className="metric-label">NET ROI</div>
          <div className="metric-value blue">{roiPct}%</div>
          <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 4 }}>
            ${(netROI / 1000).toFixed(0)}K net gain · Year 1
          </div>
        </div>
      </div>

      {/* ROI Progress Visual */}
      <div className="table-wrap" style={{ padding: '16px 20px', marginBottom: 20 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
          <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text)' }}>YEAR 1 ROI PROGRESSION</div>
          <div style={{ fontSize: 12, color: 'var(--accent)', fontWeight: 700 }}>{roiPct}% return</div>
        </div>
        <div style={{ background: 'var(--surface2)', borderRadius: 8, height: 14, overflow: 'hidden' }}>
          <div
            style={{
              width: `${Math.min(Math.max(roiPct / 4, 10), 100)}%`,
              height: '100%',
              background: 'linear-gradient(90deg, var(--accent2), var(--accent))',
              borderRadius: 8,
              transition: 'width 1s ease',
            }}
          />
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 6, fontSize: 11, color: 'var(--muted)' }}>
          <span>Q1: Break-even</span>
          <span>Q2: +{Math.round(roiPct * 0.4)}%</span>
          <span>Q3: +{Math.round(roiPct * 0.7)}%</span>
          <span>Q4: +{roiPct}%</span>
        </div>
      </div>

      {/* Signal Breakdown Table */}
      <div className="table-wrap" style={{ marginBottom: 20 }}>
        <div className="table-header-row">
          <div className="section-title">Recovery Playbook · Per Signal</div>
        </div>
        <table>
          <thead>
            <tr>
              <th>Churn Signal</th>
              <th>Accounts</th>
              <th>At-Risk MRR</th>
              <th>CVR</th>
              <th>Avg. Recovery</th>
              <th>Framework</th>
            </tr>
          </thead>
          <tbody>
            {signalGroups.map((sg) => {
              const accs = accounts.filter((a) => a.signal === sg.key);
              const mrr = accs.reduce((s, a) => s + (a.cmrr || 0), 0);
              return (
                <tr key={sg.key}>
                  <td>
                    <span className={`tag ${sg.color}`}>{sg.label}</span>
                  </td>
                  <td>{accs.length}</td>
                  <td>${mrr.toLocaleString()}</td>
                  <td style={{ color: 'var(--accent)', fontWeight: 600 }}>{sg.cvrRate}</td>
                  <td style={{ fontWeight: 500 }}>{sg.avgRecovery}</td>
                  <td style={{ fontSize: 11, color: 'var(--muted)' }}>{sg.framework}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Cost Model */}
      <div className="table-wrap">
        <div className="table-header-row">
          <div className="section-title">Cost Model Breakdown</div>
        </div>
        <table>
          <thead>
            <tr>
              <th>Line Item</th>
              <th>Type</th>
              <th>Annual Cost</th>
              <th>Notes</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>System Implementation</td>
              <td><span className="tag orange">One-Time</span></td>
              <td>$30,000</td>
              <td style={{ fontSize: 11, color: 'var(--muted)' }}>FastAPI + LiteLLM + ML pipeline integration</td>
            </tr>
            <tr>
              <td>Groq Llama-3.1 LLM Invocations</td>
              <td><span className="tag blue">Recurring</span></td>
              <td>$2,400</td>
              <td style={{ fontSize: 11, color: 'var(--muted)' }}>~$200/mo · ~1,500 recovery drafts/mo</td>
            </tr>
            <tr>
              <td>Cloud Infrastructure (AWS)</td>
              <td><span className="tag blue">Recurring</span></td>
              <td>$3,600</td>
              <td style={{ fontSize: 11, color: 'var(--muted)' }}>AWS EC2 + RDS PostgreSQL</td>
            </tr>
            <tr>
              <td>AE Time Efficiency Savings</td>
              <td><span className="tag green">Reduction</span></td>
              <td style={{ color: 'var(--accent)' }}>-$35,000</td>
              <td style={{ fontSize: 11, color: 'var(--muted)' }}>~4 hrs/week × 52 weeks AE time saved</td>
            </tr>
            <tr style={{ fontWeight: 700 }}>
              <td>Net Year-1 Cost</td>
              <td>—</td>
              <td style={{ color: netROI > 0 ? 'var(--accent)' : 'var(--danger)' }}>
                ${(totalCost / 1000).toFixed(0)}K
              </td>
              <td style={{ color: 'var(--accent)', fontWeight: 600 }}>ROI: {roiPct}%</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
