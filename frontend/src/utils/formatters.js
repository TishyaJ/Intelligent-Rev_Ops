export function getRiskColor(risk) {
  if (risk >= 0.75) return 'var(--danger)';
  if (risk >= 0.50) return 'var(--warn)';
  return 'var(--accent)';
}
