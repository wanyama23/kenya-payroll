// static/js/actions.js
document.addEventListener('DOMContentLoaded', () => {
  const container = document.getElementById('actionCards');
  if (!container) return;

  container.addEventListener('click', (e) => {
    const card = e.target.closest('.action-card');
    if (!card) return;
    activateCard(card);
  });

  container.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const card = e.target.closest('.action-card');
    if (!card) return;
    e.preventDefault();
    activateCard(card);
  });

  function activateCard(card) {
    const action = card.dataset.action;
    if (!action) return;

    if (action === 'navigate') {
      const href = card.dataset.href || '#';
      if (href && href !== '#') window.location.href = href;
      return;
    }

    if (action === 'run-payroll') {
      if (!confirm('Run payroll now? This will process the selected period.')) return;
      card.setAttribute('aria-disabled', 'true');
      const spinner = document.createElement('span');
      spinner.className = 'spinner';
      card.querySelector('.fw-semibold').appendChild(spinner);

      fetch('/api/payroll/run', { method: 'POST', credentials: 'same-origin' })
        .then(res => { if (!res.ok) throw new Error('Failed'); return res.json().catch(()=>({})); })
        .then(() => window.location.reload())
        .catch(err => { console.error(err); alert('Failed to start payroll.'); })
        .finally(() => { card.removeAttribute('aria-disabled'); const s = card.querySelector('.spinner'); if (s) s.remove(); });
      return;
    }

    const map = { 'employees': '/employees', 'leave-requests': '/leave/requests', 'payslips': '/payslips' };
    if (map[action]) window.location.href = map[action];
  }
});
