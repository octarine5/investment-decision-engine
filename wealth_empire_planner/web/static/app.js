// ===== Wealth Empire Planner - Frontend =====

const API = '';

// ===== Navigation =====
document.querySelectorAll('.nav-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
    // Auto-load tab data
    const tab = btn.dataset.tab;
    if (tab === 'dashboard') loadDashboard();
    else if (tab === 'market') syncMarket();
    else if (tab === 'portfolio') loadPortfolio();
    else if (tab === 'financials') loadFinancials();
    else if (tab === 'tax') loadTax();
    else if (tab === 'schedules') loadSchedules();
    else if (tab === 'actions') loadActions();
    else if (tab === 'notifications') loadNotifications();
  });
});

// ===== Helpers =====
function $(id) { return document.getElementById(id); }
function fmt(n) { return n != null ? '$' + Number(n).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}) : 'N/A'; }
function fmtInt(n) { return n != null ? '$' + Number(n).toLocaleString('en-US', {maximumFractionDigits: 0}) : 'N/A'; }
function pct(n) { return n != null ? (n >= 0 ? '+' : '') + Number(n).toFixed(2) + '%' : 'N/A'; }
function changeClass(n) { return n >= 0 ? 'positive' : 'negative'; }

async function api(path) {
  const res = await fetch(API + path);
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}
async function apiPost(path, data) {
  const res = await fetch(API + path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(data),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

function toast(msg, type = 'info') {
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast ' + type;
  setTimeout(() => t.classList.add('hidden'), 3000);
}

function metricRow(label, value) {
  return `<div class="metric-row"><span class="label">${label}</span><span>${value}</span></div>`;
}

// ===== Dashboard =====
async function loadDashboard() {
  try {
    const d = await api('/api/dashboard');
    const phaseLabel = d.current_phase.replace('_', ' ').toUpperCase();
    const riskColors = {moderate: 'yellow', high: 'red', ultra_high: 'purple'};
    const riskTag = riskColors[d.phase_risk_level] || 'blue';

    $('dashboard-cards').innerHTML = `
      <div class="card">
        <h3>Current Phase</h3>
        <div class="big-number">${phaseLabel}</div>
        <span class="tag tag-${riskTag}">${d.phase_risk_level}</span>
      </div>
      <div class="card">
        <h3>Wealth Target</h3>
        <div class="big-number">${fmtInt(d.wealth_target)}</div>
        <div class="label">${d.phase_description}</div>
      </div>
      <div class="card">
        <h3>Investable Income</h3>
        <div class="big-number">${fmtInt(d.investable_income)}</div>
        <div class="label">Savings Rate: ${d.savings_rate.toFixed(1)}%</div>
      </div>
      <div class="card">
        <h3>Stage</h3>
        <div class="big-number">${d.current_stage.toUpperCase()}</div>
        <div class="label">Analyses: ${d.analyses_run}</div>
      </div>
    `;

    // Portfolio summary
    const p = d.portfolio || {};
    if (p.holdings_count > 0) {
      $('portfolio-summary').innerHTML = `
        <div class="big-number">${fmt(p.total_value)}</div>
        <div class="change ${changeClass(p.total_gain)}">${fmt(p.total_gain)} (${pct(p.total_gain_pct)})</div>
        <div class="label">${p.holdings_count} holdings</div>
      `;
    } else {
      $('portfolio-summary').innerHTML = '<div class="muted">No holdings. Go to Portfolio tab to add.</div>';
    }

    // Income summary
    const inc = d.income_data || {};
    const nw = d.net_worth || {};
    $('income-summary').innerHTML = `
      ${metricRow('Monthly Income', fmtInt(inc.monthly_income))}
      ${metricRow('Monthly Expenses', fmtInt(inc.monthly_expenses))}
      ${metricRow('Passive Income', fmtInt(inc.passive_income))}
      ${metricRow('Net Worth', fmtInt(nw.net_worth))}
      ${metricRow('Total Assets', fmtInt(nw.total_assets))}
      ${metricRow('Total Liabilities', fmtInt(nw.total_liabilities))}
    `;
  } catch (e) {
    toast('Failed to load dashboard: ' + e.message, 'error');
  }
}

// ===== Market =====
async function syncMarket() {
  try {
    const d = await api('/api/market/sync');

    // Prices
    let rows = '';
    for (const [ticker, price] of Object.entries(d.prices || {}).sort()) {
      rows += `<tr><td><strong>${ticker}</strong></td><td style="text-align:right">${fmt(price)}</td></tr>`;
    }
    $('prices-table').querySelector('tbody').innerHTML = rows;

    // Indicators
    rows = '';
    for (const [name, info] of Object.entries(d.indicators || {})) {
      const cls = changeClass(info.change_pct);
      rows += `<tr><td>${name.replace('_', ' ')}</td><td style="text-align:right">${info.value.toFixed(2)}</td><td class="change ${cls}" style="text-align:right">${pct(info.change_pct)}</td></tr>`;
    }
    $('indicators-table').querySelector('tbody').innerHTML = rows;

    // Sectors
    rows = '';
    const sectors = Object.entries(d.sectors || {}).sort((a, b) => (b[1].change_pct_1mo || 0) - (a[1].change_pct_1mo || 0));
    for (const [name, info] of sectors) {
      rows += `<tr>
        <td>${name}</td>
        <td class="change ${changeClass(info.change_pct_1d)}">${pct(info.change_pct_1d)}</td>
        <td class="change ${changeClass(info.change_pct_1mo)}">${pct(info.change_pct_1mo)}</td>
        <td class="change ${changeClass(info.change_pct_ytd)}">${pct(info.change_pct_ytd)}</td>
      </tr>`;
    }
    $('sectors-table').querySelector('tbody').innerHTML = rows;

    // Mortgage
    const m = d.mortgage_rates || {};
    $('mortgage-info').innerHTML = `
      ${metricRow('30yr Fixed', m['30yr_fixed'] ? m['30yr_fixed'] + '%' : 'N/A')}
      ${metricRow('15yr Fixed', m['15yr_fixed'] ? m['15yr_fixed'] + '%' : 'N/A')}
      ${metricRow('Source', m.source || 'N/A')}
      ${m.note ? '<div class="muted" style="margin-top:.5rem">' + m.note + '</div>' : ''}
    `;

    toast('Market data synced', 'success');
  } catch (e) {
    toast('Failed to sync market: ' + e.message, 'error');
  }
}

async function loadMovingAverages() {
  const ticker = $('ma-ticker').value.trim().toUpperCase();
  if (!ticker) return;
  try {
    $('ma-result').innerHTML = '<span class="spinner"></span> Loading...';
    const d = await api(`/api/market/moving-averages/${ticker}`);
    const ma = d.moving_averages;
    $('ma-result').innerHTML = `
      ${metricRow('Current Price', fmt(ma.current_price))}
      ${metricRow('50-Day MA', fmt(ma.ma_50))}
      ${metricRow('200-Day MA', fmt(ma.ma_200))}
      ${metricRow('Above 50 MA', ma.above_ma_50 ? '<span class="tag tag-green">Yes</span>' : '<span class="tag tag-red">No</span>')}
      ${metricRow('Above 200 MA', ma.above_ma_200 ? '<span class="tag tag-green">Yes</span>' : '<span class="tag tag-red">No</span>')}
      ${ma.golden_cross ? '<div class="alert-item" style="background:var(--success-bg);border-color:var(--success);margin-top:.5rem">GOLDEN CROSS detected</div>' : ''}
      ${ma.death_cross ? '<div class="alert-item" style="margin-top:.5rem">DEATH CROSS detected</div>' : ''}
    `;
  } catch (e) {
    $('ma-result').innerHTML = '<span class="change negative">Error: ' + e.message + '</span>';
  }
}

// ===== Portfolio =====
async function loadPortfolio() {
  try {
    const d = await api('/api/portfolio');
    if (d.holdings_count === 0) {
      $('portfolio-totals').innerHTML = '<div class="muted">No holdings yet. Add your first one above.</div>';
      $('portfolio-table').querySelector('tbody').innerHTML = '';
      return;
    }
    $('portfolio-totals').innerHTML = `
      <div style="display:flex;gap:2rem;margin-bottom:1rem">
        <div><div class="label">Total Value</div><div class="big-number">${fmt(d.total_value)}</div></div>
        <div><div class="label">Total Gain</div><div class="big-number change ${changeClass(d.total_gain)}">${fmt(d.total_gain)} (${pct(d.total_gain_pct)})</div></div>
        <div><div class="label">Holdings</div><div class="big-number">${d.holdings_count}</div></div>
      </div>
    `;
    let rows = '';
    for (const [ticker, h] of Object.entries(d.holdings).sort()) {
      const cls = changeClass(h.gain);
      const alloc = d.allocations[ticker] || 0;
      rows += `<tr>
        <td><strong>${ticker}</strong></td>
        <td>${h.shares.toFixed(2)}</td>
        <td>${fmt(h.avg_cost)}</td>
        <td>${fmt(h.current_price)}</td>
        <td>${fmt(h.value)}</td>
        <td class="change ${cls}">${fmt(h.gain)} (${pct(h.gain_pct)})</td>
        <td>${alloc.toFixed(1)}%</td>
        <td><span class="tag tag-blue">${h.account_type}</span></td>
        <td><button class="btn" style="padding:.25rem .5rem;font-size:.75rem" onclick="removeHolding('${ticker}', ${h.shares})">Remove</button></td>
      </tr>`;
    }
    $('portfolio-table').querySelector('tbody').innerHTML = rows;
  } catch (e) {
    toast('Failed to load portfolio: ' + e.message, 'error');
  }
}

async function addHolding() {
  const ticker = $('add-ticker').value.trim();
  const shares = parseFloat($('add-shares').value);
  const cost = parseFloat($('add-cost').value);
  const account = $('add-account').value;
  if (!ticker || !shares || !cost) { toast('Fill all fields', 'error'); return; }
  try {
    await apiPost('/api/portfolio/add', {ticker, shares, cost, account_type: account});
    toast(`Added ${shares} shares of ${ticker.toUpperCase()}`, 'success');
    $('add-ticker').value = '';
    $('add-shares').value = '';
    $('add-cost').value = '';
    loadPortfolio();
  } catch (e) {
    toast('Failed: ' + e.message, 'error');
  }
}

async function removeHolding(ticker, shares) {
  if (!confirm(`Remove all ${shares} shares of ${ticker}?`)) return;
  try {
    await apiPost('/api/portfolio/remove', {ticker, shares});
    toast(`Removed ${ticker}`, 'success');
    loadPortfolio();
  } catch (e) {
    toast('Failed: ' + e.message, 'error');
  }
}

// ===== Analysis =====
let selectedPhase = 'lean';
let selectedStage = 'prep';

function selectPhase(btn) {
  document.querySelectorAll('.phase-btn').forEach(b => b.classList.remove('selected'));
  btn.classList.add('selected');
  selectedPhase = btn.dataset.phase;
}
function selectStage(btn) {
  document.querySelectorAll('.stage-btn').forEach(b => b.classList.remove('selected'));
  btn.classList.add('selected');
  selectedStage = btn.dataset.stage;
}

async function runAnalysis() {
  const btn = $('analyze-btn');
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Running Analysis...';
  $('analysis-results').innerHTML = '<div class="card"><span class="spinner"></span> Fetching live data and running agents...</div>';

  try {
    const d = await api(`/api/analyze/${selectedPhase}/${selectedStage}`);
    let html = '';

    if (d.warnings && d.warnings.length) {
      html += '<div class="card result-section"><h3>Warnings</h3>';
      d.warnings.forEach(w => html += `<div class="warning-item">${w}</div>`);
      html += '</div>';
    }

    if (d.alerts && d.alerts.length) {
      html += `<div class="card result-section"><h3>Alerts (${d.alerts.length})</h3>`;
      d.alerts.forEach(a => html += `<div class="alert-item">${escapeHtml(a)}</div>`);
      html += '</div>';
    }

    if (d.recommendations && d.recommendations.length) {
      html += `<div class="card result-section"><h3>Recommendations (${d.recommendations.length})</h3>`;
      d.recommendations.forEach(r => {
        if (r.startsWith('===')) {
          html += `<div style="font-weight:700;color:var(--warning);margin:1rem 0 .5rem;font-size:.95rem">${escapeHtml(r)}</div>`;
        } else {
          html += `<div class="rec-item">${escapeHtml(r)}</div>`;
        }
      });
      html += '</div>';
    }

    if (!d.alerts?.length && !d.recommendations?.length) {
      html = '<div class="card muted">No alerts or recommendations generated.</div>';
    }

    $('analysis-results').innerHTML = html;
    toast(`Analysis complete: ${d.alerts?.length || 0} alerts, ${d.recommendations?.length || 0} recs`, 'success');
  } catch (e) {
    $('analysis-results').innerHTML = `<div class="card"><span class="change negative">Error: ${e.message}</span></div>`;
    toast('Analysis failed: ' + e.message, 'error');
  } finally {
    btn.disabled = false;
    btn.innerHTML = 'Run Analysis';
  }
}

// ===== Tracking =====
async function trackAsset(type) {
  const container = $('track-' + type);
  container.innerHTML = '<span class="spinner"></span> Analyzing...';
  try {
    const d = await api(`/api/track/${type}`);
    let html = '';
    if (d.alerts && d.alerts.length) {
      d.alerts.forEach(a => html += `<div class="alert-item">${escapeHtml(a)}</div>`);
    }
    if (d.recommendations && d.recommendations.length) {
      d.recommendations.forEach(r => html += `<div class="rec-item">${escapeHtml(r)}</div>`);
    }
    if (!html) html = '<div class="muted">No specific alerts or recommendations.</div>';
    container.innerHTML = html;
  } catch (e) {
    container.innerHTML = `<span class="change negative">Error: ${e.message}</span>`;
  }
}

// ===== Financials =====
async function loadFinancials() {
  try {
    const d = await api('/api/financials');
    const fin = d.financials || {};
    const inc = fin.income || {};
    const nw = d.net_worth || {};

    $('fin-gross').value = inc.monthly_gross || '';
    $('fin-net').value = inc.monthly_net || '';
    $('fin-expenses').value = inc.monthly_expenses || '';
    $('fin-passive').value = inc.monthly_passive_income || '';
    const ti = fin.tax_info || {};
    $('fin-filing').value = ti.filing_status || 'married_filing_jointly';
    $('fin-state').value = ti.state || 'CA';

    $('net-worth-summary').innerHTML = `
      ${metricRow('Total Assets', fmtInt(nw.total_assets))}
      ${metricRow('Total Liabilities', fmtInt(nw.total_liabilities))}
      <div class="metric-row"><span class="label" style="font-weight:700">Net Worth</span><span class="big-number" style="font-size:1.3rem">${fmtInt(nw.net_worth)}</span></div>
    `;

    // Assets breakdown
    if (nw.assets) {
      let details = '<div style="margin-top:.75rem"><h3>Assets</h3>';
      for (const [k, v] of Object.entries(nw.assets)) {
        details += metricRow(k.replace(/_/g, ' '), fmtInt(v));
      }
      details += '</div>';
      if (nw.liabilities) {
        details += '<div style="margin-top:.75rem"><h3>Liabilities</h3>';
        for (const [k, v] of Object.entries(nw.liabilities)) {
          details += metricRow(k.replace(/_/g, ' '), fmtInt(v));
        }
        details += '</div>';
      }
      $('net-worth-summary').innerHTML += details;
    }

    // Snapshots
    const snaps = fin.snapshots || [];
    if (snaps.length) {
      let shtml = '<table><thead><tr><th>Date</th><th>Net Worth</th><th>Income</th><th>Savings</th></tr></thead><tbody>';
      snaps.slice(-12).reverse().forEach(s => {
        shtml += `<tr><td>${s.date}</td><td>${fmtInt(s.net_worth)}</td><td>${fmtInt(s.monthly_income)}</td><td>${fmtInt(s.savings)}</td></tr>`;
      });
      shtml += '</tbody></table>';
      $('snapshots-list').innerHTML = shtml;
    } else {
      $('snapshots-list').innerHTML = '<div class="muted">No snapshots yet. Click Take Snapshot to record.</div>';
    }
  } catch (e) {
    toast('Failed to load financials: ' + e.message, 'error');
  }
}

async function updateFinancials() {
  try {
    await apiPost('/api/financials/update', {
      monthly_gross: parseFloat($('fin-gross').value) || null,
      monthly_net: parseFloat($('fin-net').value) || null,
      monthly_expenses: parseFloat($('fin-expenses').value) || null,
      monthly_passive_income: parseFloat($('fin-passive').value) || null,
      filing_status: $('fin-filing').value,
      state: $('fin-state').value,
    });
    toast('Financials updated', 'success');
    loadFinancials();
  } catch (e) {
    toast('Failed: ' + e.message, 'error');
  }
}

async function takeSnapshot() {
  try {
    await apiPost('/api/financials/snapshot', {});
    toast('Snapshot recorded', 'success');
    loadFinancials();
  } catch (e) {
    toast('Failed: ' + e.message, 'error');
  }
}

// ===== Tax =====
async function loadTax() {
  try {
    const d = await api('/api/tax/info');

    // Contribution limits
    let html = '';
    const limitsOrder = [
      ['401k', '401(k)'], ['401k_catch_up_50_plus', '401(k) Catch-up 50+'],
      ['roth_ira', 'Roth IRA'], ['hsa_family', 'HSA Family'],
      ['hsa_individual', 'HSA Individual'], ['529_annual_gift_exclusion', '529 Gift'],
      ['mega_backdoor_roth_total', 'Mega Backdoor Roth'],
    ];
    for (const [key, label] of limitsOrder) {
      if (d.contribution_limits[key] != null) {
        html += metricRow(label, fmtInt(d.contribution_limits[key]));
      }
    }
    $('contrib-limits').innerHTML = html;

    // Capital gains rates
    const cg = d.capital_gains_rates;
    $('cg-rates').innerHTML = `
      ${metricRow('Long-Term Rate', (cg.long_term_rate * 100).toFixed(1) + '%')}
      ${metricRow('Short-Term Rate', (cg.short_term_rate * 100).toFixed(1) + '%')}
      ${metricRow('NIIT Applies', cg.niit_applies ? '<span class="tag tag-red">Yes</span>' : '<span class="tag tag-green">No</span>')}
      ${metricRow('NIIT Rate', (cg.niit_rate * 100).toFixed(1) + '%')}
      ${metricRow('Effective LT', (cg.effective_long_term * 100).toFixed(1) + '%')}
      ${metricRow('Effective ST', (cg.effective_short_term * 100).toFixed(1) + '%')}
    `;

    // Tax info
    $('tax-info').innerHTML = `
      ${metricRow('Filing Status', d.filing_status.replace(/_/g, ' '))}
      ${metricRow('State', d.state)}
      ${metricRow('State Rate', (d.state_rate * 100).toFixed(2) + '%')}
      ${metricRow('Loss Deduction Cap', fmtInt(d.loss_deduction_cap))}
      ${metricRow('Section 121 Exclusion', fmtInt(d.section_121_exclusion))}
    `;
  } catch (e) {
    toast('Failed to load tax data: ' + e.message, 'error');
  }
}

// ===== Schedules =====
async function loadSchedules() {
  try {
    const d = await api('/api/schedules');
    $('scheduler-status').textContent = d.scheduler_running ? 'Running' : 'Stopped';
    $('scheduler-status').className = 'tag ' + (d.scheduler_running ? 'tag-green' : 'tag-red');

    let rows = '';
    for (const j of d.jobs) {
      const lastRun = j.last_run ? new Date(j.last_run).toLocaleString() : 'Never';
      const nextRun = j.next_run ? new Date(j.next_run).toLocaleString() : '-';
      const statusTag = j.enabled ? '<span class="tag tag-green">Active</span>' : '<span class="tag tag-red">Disabled</span>';
      rows += `<tr>
        <td><strong>${escapeHtml(j.name)}</strong></td>
        <td>${j.job_type}</td>
        <td><span class="tag tag-blue">${j.frequency}</span></td>
        <td>${j.phase}</td>
        <td style="font-size:.8rem">${lastRun}</td>
        <td style="font-size:.8rem">${nextRun}</td>
        <td>${j.run_count}</td>
        <td>${statusTag}</td>
        <td style="white-space:nowrap">
          <button class="btn" style="padding:.2rem .5rem;font-size:.7rem" onclick="toggleSchedule('${j.id}')">${j.enabled ? 'Pause' : 'Resume'}</button>
          <button class="btn btn-primary" style="padding:.2rem .5rem;font-size:.7rem" onclick="runScheduleNow('${j.id}')">Run Now</button>
          <button class="btn" style="padding:.2rem .5rem;font-size:.7rem;color:var(--danger)" onclick="deleteSchedule('${j.id}')">Del</button>
        </td>
      </tr>`;
    }
    $('schedules-table').querySelector('tbody').innerHTML = rows || '<tr><td colspan="9" class="muted">No schedules. Create one above.</td></tr>';

    // History
    const h = await api('/api/schedules/history');
    let hhtml = '';
    for (const r of (h.history || []).slice(0, 20)) {
      const time = new Date(r.timestamp).toLocaleString();
      const statusCls = r.status === 'success' ? 'tag-green' : 'tag-red';
      hhtml += `<div style="display:flex;justify-content:space-between;padding:.4rem 0;border-bottom:1px solid var(--border);font-size:.8rem">
        <span><strong>${escapeHtml(r.job_name)}</strong> <span class="tag ${statusCls}">${r.status}</span></span>
        <span style="color:var(--text-muted)">${r.alerts_count} alerts, ${r.recommendations_count} recs, ${r.action_items_generated} actions | ${time}</span>
      </div>`;
    }
    $('schedule-history').innerHTML = hhtml || '<div class="muted">No run history yet.</div>';
  } catch (e) { toast('Failed to load schedules: ' + e.message, 'error'); }
}

async function createSchedule() {
  const name = $('sched-name').value.trim();
  if (!name) { toast('Name is required', 'error'); return; }
  try {
    await apiPost('/api/schedules', {
      name,
      job_type: $('sched-type').value,
      frequency: $('sched-freq').value,
      phase: $('sched-phase').value,
      stage: $('sched-stage').value,
      notify_on_alerts: $('sched-notify-alerts').checked,
      notify_on_recommendations: $('sched-notify-recs').checked,
      generate_action_items: $('sched-gen-actions').checked,
    });
    toast('Schedule created', 'success');
    $('sched-name').value = '';
    loadSchedules();
  } catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function toggleSchedule(id) {
  try { await apiPost(`/api/schedules/${id}/toggle`, {}); loadSchedules(); }
  catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function runScheduleNow(id) {
  try {
    toast('Running job...', 'info');
    const r = await apiPost(`/api/schedules/${id}/run`, {});
    toast(`Done: ${r.alerts_count} alerts, ${r.recommendations_count} recs, ${r.action_items_generated} actions`, 'success');
    loadSchedules();
    pollBadges();
  } catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function deleteSchedule(id) {
  if (!confirm('Delete this schedule?')) return;
  try { await fetch(`/api/schedules/${id}`, {method:'DELETE'}); toast('Deleted', 'success'); loadSchedules(); }
  catch (e) { toast('Failed: ' + e.message, 'error'); }
}

// ===== Actions =====
async function loadActions() {
  try {
    const status = $('action-filter-status')?.value || '';
    const cat = $('action-filter-cat')?.value || '';
    const qs = new URLSearchParams();
    if (status) qs.set('status', status);
    if (cat) qs.set('category', cat);

    const d = await api('/api/actions?' + qs.toString());
    const s = d.summary;

    // Summary cards
    $('action-summary-cards').innerHTML = `
      <div class="card"><h3>Pending</h3><div class="big-number">${s.pending}</div></div>
      <div class="card"><h3>In Progress</h3><div class="big-number">${s.in_progress}</div></div>
      <div class="card"><h3>Overdue</h3><div class="big-number" style="color:var(--danger)">${s.overdue}</div></div>
      <div class="card"><h3>Completed</h3><div class="big-number" style="color:var(--success)">${s.completed}</div></div>
    `;

    // Items list
    $('actions-list').innerHTML = d.items.length ? d.items.map(renderActionItem).join('') : '<div class="muted">No action items matching filters.</div>';

    // Next actions
    const nd = await api('/api/actions/next');
    let nextHtml = '';
    if (nd.overdue.length) {
      nextHtml += '<div style="margin-bottom:.75rem"><span class="tag tag-red">OVERDUE</span></div>';
      nextHtml += nd.overdue.map(i => renderActionItem(i, true)).join('');
    }
    nextHtml += nd.next_actions.map(renderActionItem).join('');
    $('next-actions').innerHTML = nextHtml || '<div class="muted">No pending actions.</div>';

    updateActionBadge(s.pending + s.in_progress);
  } catch (e) { toast('Failed to load actions: ' + e.message, 'error'); }
}

function renderActionItem(item, isOverdue) {
  const priColors = {critical:'critical',high:'high',medium:'medium',low:'low'};
  const statusOpts = ['pending','in_progress','completed','dismissed','deferred'];
  const catTag = `<span class="tag tag-blue">${item.category}</span>`;
  const priTag = `<span class="tag tag-${item.priority==='critical'?'red':item.priority==='high'?'yellow':'blue'}">${item.priority}</span>`;
  const due = item.due_date || '';
  const completedClass = item.status === 'completed' ? ' completed' : '';
  const overdueClass = isOverdue ? ' overdue' : '';
  return `<div class="action-item${completedClass}${overdueClass}">
    <div class="priority-dot ${priColors[item.priority] || 'medium'}"></div>
    <div class="action-body">
      <div class="action-title">${escapeHtml(item.title)}</div>
      <div class="action-meta">
        ${catTag} ${priTag}
        ${due ? '<span>Due: '+due+'</span>' : ''}
        <span>${item.source || ''}</span>
      </div>
    </div>
    <div class="action-controls">
      <select onchange="updateAction('${item.id}', this.value)" style="width:auto;padding:.2rem;font-size:.7rem">
        ${statusOpts.map(s => `<option value="${s}"${s===item.status?' selected':''}>${s.replace('_',' ')}</option>`).join('')}
      </select>
      <button class="btn" style="color:var(--danger)" onclick="deleteAction('${item.id}')">x</button>
    </div>
  </div>`;
}

async function updateAction(id, status) {
  try { await fetch(`/api/actions/${id}`, {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({status})}); loadActions(); }
  catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function deleteAction(id) {
  try { await fetch(`/api/actions/${id}`, {method:'DELETE'}); loadActions(); }
  catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function createAction() {
  const title = $('action-title').value.trim();
  if (!title) { toast('Title required', 'error'); return; }
  try {
    await apiPost('/api/actions', {
      title, category: $('action-cat').value,
      priority: $('action-pri').value,
      due_date: $('action-due').value || null,
    });
    toast('Action created', 'success');
    $('action-title').value = '';
    loadActions();
  } catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function generateActions() {
  try {
    toast('Running analysis and generating actions...', 'info');
    const d = await apiPost('/api/actions/generate', {});
    toast(`Generated ${d.generated} action items from ${d.alerts_count} alerts and ${d.recommendations_count} recs`, 'success');
    loadActions();
    pollBadges();
  } catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function clearCompletedActions() {
  try { const d = await apiPost('/api/actions/clear-completed', {}); toast(`Cleared ${d.cleared} items`, 'success'); loadActions(); }
  catch (e) { toast('Failed: ' + e.message, 'error'); }
}

function updateActionBadge(count) {
  const b = $('action-badge');
  if (count > 0) { b.textContent = count; b.classList.remove('hidden'); }
  else { b.classList.add('hidden'); }
}

// ===== Notifications =====
async function loadNotifications() {
  try {
    const unreadOnly = $('notif-unread-filter')?.checked || false;
    const d = await api(`/api/notifications?unread_only=${unreadOnly}`);
    $('unread-count').textContent = d.unread_count;
    updateNotifBadge(d.unread_count);

    let html = '';
    for (const n of d.notifications) {
      const time = new Date(n.created_at).toLocaleString();
      const unreadCls = n.read ? '' : ' unread';
      const icon = n.category === 'alert' ? '!' : n.category === 'recommendation' ? '>' : '*';
      html += `<div class="notif-item${unreadCls}" onclick="markRead('${n.id}')">
        <div class="notif-title">${escapeHtml(n.title)}</div>
        <div class="notif-body">${escapeHtml(n.body)}</div>
        <div class="notif-time">${time}
          ${!n.read ? ' <span class="tag tag-blue">NEW</span>' : ''}
          <button class="btn" style="padding:.1rem .4rem;font-size:.65rem;float:right" onclick="event.stopPropagation();dismissNotif('${n.id}')">Dismiss</button>
        </div>
      </div>`;
    }
    $('notifications-list').innerHTML = html || '<div class="muted">No notifications.</div>';

    // Load config
    const cfg = await api('/api/notifications/config');
    $('cfg-desktop').checked = cfg.desktop_enabled;
    $('cfg-inapp').checked = cfg.in_app_enabled;
    $('cfg-email').checked = cfg.email_enabled;
    $('cfg-smtp-host').value = cfg.email_smtp_host || '';
    $('cfg-smtp-port').value = cfg.email_smtp_port || 587;
    $('cfg-smtp-user').value = cfg.email_smtp_user || '';
    $('cfg-email-to').value = cfg.email_to || '';
    $('cfg-email-from').value = cfg.email_from || '';
    $('cfg-webhook').checked = cfg.webhook_enabled;
    $('cfg-webhook-url').value = cfg.webhook_url || '';
    $('cfg-quiet-start').value = cfg.quiet_hours_start;
    $('cfg-quiet-end').value = cfg.quiet_hours_end;
    $('cfg-min-priority').value = cfg.min_priority_for_push || 'normal';

    // Toggle sections
    $('email-settings').style.display = cfg.email_enabled ? 'block' : 'none';
    $('webhook-settings').style.display = cfg.webhook_enabled ? 'block' : 'none';
    $('cfg-email').onchange = () => { $('email-settings').style.display = $('cfg-email').checked ? 'block' : 'none'; };
    $('cfg-webhook').onchange = () => { $('webhook-settings').style.display = $('cfg-webhook').checked ? 'block' : 'none'; };
  } catch (e) { toast('Failed to load notifications: ' + e.message, 'error'); }
}

async function markRead(id) {
  try { await apiPost(`/api/notifications/${id}/read`, {}); loadNotifications(); }
  catch (e) { /* ignore */ }
}

async function markAllRead() {
  try { await apiPost('/api/notifications/read-all', {}); toast('All marked read', 'success'); loadNotifications(); }
  catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function dismissNotif(id) {
  try { await apiPost(`/api/notifications/${id}/dismiss`, {}); loadNotifications(); }
  catch (e) { /* ignore */ }
}

async function testNotification() {
  try { const d = await apiPost('/api/notifications/test', {}); toast(`Test sent to ${d.channels_notified} channels`, 'success'); loadNotifications(); }
  catch (e) { toast('Failed: ' + e.message, 'error'); }
}

async function saveNotifConfig() {
  try {
    await apiPost('/api/notifications/config', {
      desktop_enabled: $('cfg-desktop').checked,
      in_app_enabled: $('cfg-inapp').checked,
      email_enabled: $('cfg-email').checked,
      email_smtp_host: $('cfg-smtp-host').value,
      email_smtp_port: parseInt($('cfg-smtp-port').value) || 587,
      email_smtp_user: $('cfg-smtp-user').value,
      email_to: $('cfg-email-to').value,
      email_from: $('cfg-email-from').value,
      webhook_enabled: $('cfg-webhook').checked,
      webhook_url: $('cfg-webhook-url').value,
      quiet_hours_start: parseInt($('cfg-quiet-start').value),
      quiet_hours_end: parseInt($('cfg-quiet-end').value),
      min_priority_for_push: $('cfg-min-priority').value,
    });
    toast('Settings saved', 'success');
  } catch (e) { toast('Failed: ' + e.message, 'error'); }
}

function updateNotifBadge(count) {
  const b = $('notif-badge');
  if (count > 0) { b.textContent = count; b.classList.remove('hidden'); }
  else { b.classList.add('hidden'); }
}

// ===== Badge Polling =====
async function pollBadges() {
  try {
    const n = await api('/api/notifications?unread_only=true');
    updateNotifBadge(n.unread_count);
    const a = await api('/api/actions?status=pending');
    updateActionBadge(a.summary.pending + a.summary.in_progress);
  } catch (e) { /* silent */ }
}
// Poll badges every 60s
setInterval(pollBadges, 60000);

// ===== Utils =====
function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// ===== Init =====
loadDashboard();
pollBadges();
