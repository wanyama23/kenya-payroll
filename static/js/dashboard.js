// static/js/dashboard.js
document.addEventListener('DOMContentLoaded', () => {
  if (typeof Chart === 'undefined') {
    console.error('Chart.js not loaded.');
    return;
  }

  const deductionCanvas = document.getElementById('deductionChart');
  const trendCanvas = document.getElementById('payrollTrendChart');
  if (!deductionCanvas || !trendCanvas) return;

  if (window._deductionChart instanceof Chart) try { window._deductionChart.destroy(); } catch(e){}
  if (window._payrollTrendChart instanceof Chart) try { window._payrollTrendChart.destroy(); } catch(e){}

  const deductionChart = new Chart(deductionCanvas.getContext('2d'), {
    type: 'doughnut',
    data: { labels: ['No data'], datasets: [{ data: [1], backgroundColor: ['#e9ecef'] }] },
    options: { responsive: true, maintainAspectRatio: true, plugins: { legend: { position: 'bottom' }, tooltip: { callbacks: { label: ctx => `${ctx.label}: KES ${Number(ctx.raw).toLocaleString()}` } } } }
  });
  window._deductionChart = deductionChart;

  const payrollTrendChart = new Chart(trendCanvas.getContext('2d'), {
    type: 'line',
    data: { labels: [], datasets: [
      { label: 'Gross Pay', data: [], borderColor: '#2b8cff', backgroundColor: 'rgba(43,140,255,0.08)', fill: true, tension: 0.3 },
      { label: 'Net Pay', data: [], borderColor: '#28a745', backgroundColor: 'rgba(40,167,69,0.06)', fill: true, tension: 0.3 }
    ]},
    options: { responsive: true, maintainAspectRatio: true, scales: { y: { ticks: { callback: v => 'KES ' + Number(v).toLocaleString() } } }, plugins: { legend: { position: 'top' } }, interaction: { mode: 'index', intersect: false } }
  });
  window._payrollTrendChart = payrollTrendChart;

  function palette(n) {
    const base = ['#4e79a7','#f28e2b','#e15759','#76b7b2','#59a14f','#edc949','#af7aa1','#ff9da7'];
    return Array.from({length:n}, (_,i) => base[i % base.length]);
  }

  function applyData(json) {
    if (json.stats) {
      const set = (id, value) => { const el = document.getElementById(id); if (!el) return; el.textContent = (value === null || value === undefined) ? '—' : value; };
      set('statEmployees', json.stats.employees ?? '—');
      set('statPayroll', json.stats.payroll_total ? `KES ${Number(json.stats.payroll_total).toLocaleString()}` : 'KES —');
      set('statDeductions', json.stats.deductions_total ? `KES ${Number(json.stats.deductions_total).toLocaleString()}` : 'KES —');
      set('statLeave', json.stats.pending_leave ?? '—');
    }

    const db = json.deductionBreakdown;
    const emptyEl = document.getElementById('deductionEmpty');
    if (db && Array.isArray(db.labels) && Array.isArray(db.values) && db.labels.length === db.values.length && db.labels.length > 0) {
      deductionChart.data.labels = db.labels;
      deductionChart.data.datasets[0].data = db.values;
      deductionChart.data.datasets[0].backgroundColor = palette(db.labels.length);
      deductionChart.update();
      if (emptyEl) emptyEl.classList.add('visually-hidden');
    } else {
      deductionChart.data.labels = ['No data'];
      deductionChart.data.datasets[0].data = [1];
      deductionChart.data.datasets[0].backgroundColor = ['#f0f0f0'];
      deductionChart.update();
      if (emptyEl) emptyEl.classList.remove('visually-hidden');
      console.warn('Deduction data missing or malformed', db);
    }

    const t = json.trend;
    if (t && Array.isArray(t.months) && Array.isArray(t.gross) && Array.isArray(t.net)) {
      payrollTrendChart.data.labels = t.months;
      payrollTrendChart.data.datasets[0].data = t.gross;
      payrollTrendChart.data.datasets[1].data = t.net;
      payrollTrendChart.update();
    } else {
      console.warn('Trend data missing or malformed', t);
    }
  }

  function computeStatsFromTable() {
    try {
      const rows = Array.from(document.querySelectorAll('#payslipRows tr'));
      const unique = new Set();
      let gross = 0, net = 0;
      rows.forEach(r => {
        const code = r.querySelector('.small.text-muted')?.textContent?.trim();
        const grossText = r.querySelector('td:nth-child(3)')?.textContent?.replace(/[^0-9.-]+/g,"");
        const netText = r.querySelector('td:nth-child(4)')?.textContent?.replace(/[^0-9.-]+/g,"");
        if (code) unique.add(code);
        gross += parseFloat(grossText || 0);
        net += parseFloat(netText || 0);
      });
      return { stats: { employees: unique.size || 0, payroll_total: gross || null, deductions_total: (gross && net) ? (gross - net) : null, pending_leave: null } };
    } catch (e) { return { stats: {} }; }
  }

  applyData(computeStatsFromTable());

  (async function load() {
    try {
      const res = await fetch('/api/dashboard/data', { credentials: 'same-origin' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const json = await res.json();
      applyData(json);
    } catch (err) {
      console.warn('Failed to fetch dashboard data, keeping table-derived stats. Error:', err);
    }
  })();

  deductionCanvas.addEventListener('click', (evt) => {
    const points = deductionChart.getElementsAtEventForMode(evt, 'nearest', { intersect: true }, true);
    if (!points.length) return;
    const idx = points[0].index;
    const label = deductionChart.data.labels[idx];
    if (!label) return;
    const rows = Array.from(document.querySelectorAll('#payslipRows tr'));
    rows.forEach(r => r.classList.remove('table-primary'));
    rows.forEach(r => {
      const ded = (r.dataset.deductions || '').split(',').map(s => s.trim());
      if (ded.includes(label)) r.classList.add('table-primary');
    });
  });
});
