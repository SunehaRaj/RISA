/* CampusFest Bengaluru Growth Center — Frontend Controller */
const SESSION_ID = "sess-" + Math.random().toString(36).slice(2, 10);
let appState = null;
let currentSimBudgets = {};

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fmtNum(n) {
  return Number(n || 0).toLocaleString("en-IN");
}

function fmtInr(n) {
  return "INR " + Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 });
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => { el.hidden = true; }, 3200);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

function healthBadgeClass(sig) {
  if (["SCALE", "ON TRACK", "ORGANIC", "SCALE RETARGETING"].includes(sig)) return "badge-success";
  if (["HEALTHY", "MONITOR"].includes(sig)) return "badge-info";
  if (["BLEED", "STOP", "STOP COLD / CUT", "CRITICAL", "PAUSED"].includes(sig)) return "badge-danger";
  return "badge-warn";
}

function renderMarkdownLite(md) {
  const lines = esc(md).split("\n");
  let html = "";
  let inList = false;
  for (const raw of lines) {
    const line = raw.trim();
    if (!line) {
      if (inList) { html += "</ul>"; inList = false; }
      continue;
    }
    const formatted = line
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .replace(/`(.+?)`/g, "<code>$1</code>");
    if (line.startsWith("### ")) {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<h3>${formatted.slice(4)}</h3>`;
    } else if (/^[-*]\s+/.test(line) || /^\d+\.\s+/.test(line)) {
      if (!inList) { html += "<ul>"; inList = true; }
      const item = formatted.replace(/^([-*]|\d+\.)\s+/, "");
      html += `<li>${item}</li>`;
    } else {
      if (inList) { html += "</ul>"; inList = false; }
      html += `<p style="margin:4px 0;">${formatted}</p>`;
    }
  }
  if (inList) html += "</ul>";
  return html;
}

/* ---------- RENDERING: OVERVIEW ---------- */
function renderKPIs(ov) {
  const f = ov.funnel;
  const tg = ov.target_gaps;
  const fin = ov.financials;
  const att = ov.attendance_split;
  const c = ov.constraints;

  const cards = [
    {
      label: "Unique Verified Visitors",
      val: fmtNum(f.unique_verified_visitors),
      metaL: `Goal: ${fmtNum(c.visitors_goal)} (${tg.visitors_vs_goal >= 0 ? "+" : ""}${tg.visitors_vs_goal})`,
      metaR: `${tg.visitors_attainment_pct}%`,
      pct: Math.min(100, tg.visitors_attainment_pct),
      cls: tg.visitors_attainment_pct >= 98 ? "" : "warn",
    },
    {
      label: "External Registrations",
      val: fmtNum(f.registered_external),
      metaL: `Goal: ${fmtNum(c.registration_goal)} (${tg.registered_vs_goal >= 0 ? "+" : ""}${tg.registered_vs_goal})`,
      metaR: `${f.confirmed_external} conf · ${f.waitlisted_external} wait`,
      pct: Math.min(100, tg.registered_attainment_pct),
      cls: tg.registered_attainment_pct >= 95 ? "" : "warn",
    },
    {
      label: "Identified External People",
      val: fmtNum(f.identified_external),
      metaL: `Goal: ${fmtNum(c.identified_goal)} (${f.walk_in_identified} walk-in)`,
      metaR: `${tg.identified_attainment_pct}%`,
      pct: Math.min(100, tg.identified_attainment_pct),
      cls: "",
    },
    {
      label: "Net Marketing Spend",
      val: fmtInr(fin.actual_net_spend_inr),
      metaL: `Budget: ${fmtInr(fin.approved_budget_inr)}`,
      metaR: `Unspent: ${fmtInr(fin.unspent_budget_inr)}`,
      pct: Math.min(100, (fin.actual_net_spend_inr / Math.max(1, fin.approved_budget_inr)) * 100),
      cls: fin.actual_net_spend_inr > fin.approved_budget_inr ? "danger" : "",
    },
    {
      label: "Blended Cost / Visitor",
      val: `INR ${fin.blended_cpv_inr}`,
      metaL: `Day 1: ${fmtNum(att.day1_visitors)} · Day 2: ${fmtNum(att.day2_visitors)}`,
      metaR: `Both: ${fmtNum(att.both_days_visitors)}`,
      pct: Math.min(100, (90 / Math.max(1, fin.blended_cpv_inr)) * 100),
      cls: fin.blended_cpv_inr > 125 ? "warn" : "",
    },
    {
      label: "Next-Cycle Projected Visitors",
      val: fmtNum(f.projected_visitors_next_cycle),
      metaL: `Peak Load: ${att.peak_day_utilization_pct}% of ${fmtNum(att.daily_venue_capacity)}/d`,
      metaR: `Cap: ${fmtNum(att.max_sustainable_unique_visitors)}`,
      pct: Math.min(100, (f.projected_visitors_next_cycle / Math.max(1, att.max_sustainable_unique_visitors)) * 100),
      cls: "",
    },
  ];

  const grid = document.getElementById("kpiGrid");
  grid.innerHTML = cards
    .map(
      (k) => `
      <div class="kpi-card">
        <div class="kpi-label">${esc(k.label)}</div>
        <div class="kpi-val">${esc(k.val)}</div>
        <div class="kpi-meta"><span>${esc(k.metaL)}</span><strong>${esc(k.metaR)}</strong></div>
        <div class="kpi-bar"><div class="kpi-bar-fill ${k.cls}" style="width:${k.pct.toFixed(1)}%"></div></div>
      </div>`
    )
    .join("");
}

function renderFunnelChart(ov) {
  const f = ov.funnel;
  const stages = [
    { label: "Impressions (Anon)", val: f.impressions, note: "Daily ad impressions", color: "#94a3b8" },
    { label: "Clicks (Anon)", val: f.clicks, note: `CTR ${f.ctr_pct}%`, color: "#64748b" },
    { label: "Landing Sessions", val: f.landing_page_sessions, note: `${f.clicks ? ((f.landing_page_sessions / f.clicks) * 100).toFixed(1) : 0}% of clicks`, color: "#0284c7" },
    { label: "Identified External", val: f.identified_external, note: `${f.campaign_identified} camp + ${f.walk_in_identified} walk-in`, color: "#0d9488" },
    { label: "Registered External", val: f.registered_external, note: `${f.campaign_identified ? ((f.registered_external / f.campaign_identified) * 100).toFixed(1) : 0}% of camp leads`, color: "#0f766e" },
    { label: "Confirmed Regs", val: f.confirmed_external, note: `${f.cancelled_external} canc · ${f.waitlisted_external} wait`, color: "#15803d" },
    { label: "Verified Visitors", val: f.unique_verified_visitors, note: `${ov.target_gaps.visitors_attainment_pct}% of goal`, color: "#047857" },
  ];

  // Log-scaled width so 1M impressions and 2k visitors remain visually readable
  const maxLog = Math.log10(Math.max(10, stages[0].val));
  const rowH = 34;
  const svgH = stages.length * rowH + 16;
  const bars = stages
    .map((s, i) => {
      const y = i * rowH + 8;
      const w = Math.max(30, (Math.log10(Math.max(2, s.val)) / maxLog) * 195);
      return `
        <text x="4" y="${y + 18}" font-size="11.5" font-weight="600" fill="#1e293b">${esc(s.label)}</text>
        <rect x="148" y="${y + 4}" width="${w.toFixed(1)}" height="21" rx="4" fill="${s.color}" opacity="0.9"></rect>
        <text x="${(148 + w + 8).toFixed(1)}" y="${y + 18}" font-size="11.5" font-weight="700" fill="#0f172a">${fmtNum(s.val)}</text>
        <text x="556" y="${y + 18}" font-size="10.5" fill="#64748b" text-anchor="end">${esc(s.note)}</text>
      `;
    })
    .join("");

  document.getElementById("funnelChart").innerHTML = `<svg viewBox="0 0 560 ${svgH}" role="img" aria-label="Acquisition Funnel">${bars}</svg>`;
}

function renderWeeklyChart(ts, ov) {
  const weeks = ts.weekly || [];
  if (!weeks.length) {
    document.getElementById("weeklyChart").innerHTML = "<p class='card-sub'>No weekly data for selected cutoff.</p>";
    return;
  }
  const W = 540, H = 250, padL = 46, padR = 46, padT = 20, padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const maxReg = Math.max(ov.constraints.registration_goal || 3200, ...weeks.map((w) => w.cum_registrations), 100);
  const maxSpend = Math.max(...weeks.map((w) => w.spend_inr), 1000);

  const barW = Math.max(8, (plotW / weeks.length) * 0.56);
  const xAt = (i) => padL + (i + 0.5) * (plotW / weeks.length);
  const yReg = (v) => padT + plotH - (v / maxReg) * plotH;
  const ySp = (v) => padT + plotH - (Math.max(0, v) / maxSpend) * (plotH * 0.65);

  const bars = weeks
    .map((w, i) => {
      const x = xAt(i) - barW / 2;
      const y = ySp(w.spend_inr);
      const h = padT + plotH - y;
      return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${Math.max(1, h).toFixed(1)}" rx="2" fill="#cbd5e1"><title>${w.week_ending}: Spend ${fmtInr(w.spend_inr)}</title></rect>`;
    })
    .join("");

  const ptsReg = weeks.map((w, i) => `${xAt(i).toFixed(1)},${yReg(w.cum_registrations).toFixed(1)}`).join(" ");
  const ptsId = weeks.map((w, i) => `${xAt(i).toFixed(1)},${yReg(w.cum_identified).toFixed(1)}`).join(" ");
  const goalY = yReg(ov.constraints.registration_goal);

  const xLabels = weeks
    .map((w, i) => (i % 3 === 0 || i === weeks.length - 1 ? `<text x="${xAt(i).toFixed(1)}" y="${H - 10}" font-size="9.5" fill="#64748b" text-anchor="middle">${w.week_ending.slice(5)}</text>` : ""))
    .join("");

  document.getElementById("weeklyChart").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Weekly Spend and Cumulative Registrations">
      <line x1="${padL}" y1="${goalY.toFixed(1)}" x2="${W - padR}" y2="${goalY.toFixed(1)}" stroke="#be123c" stroke-dasharray="4 3" stroke-width="1.2"/>
      <text x="${W - padR}" y="${(goalY - 4).toFixed(1)}" font-size="9.5" fill="#be123c" text-anchor="end">Reg Goal (${fmtNum(ov.constraints.registration_goal)})</text>
      ${bars}
      <polyline fill="none" stroke="#0ea5e9" stroke-width="2" points="${ptsId}"/>
      <polyline fill="none" stroke="#0f766e" stroke-width="2.5" points="${ptsReg}"/>
      ${weeks.map((w, i) => `<circle cx="${xAt(i).toFixed(1)}" cy="${yReg(w.cum_registrations).toFixed(1)}" r="3" fill="#0f766e"><title>${w.week_ending}: Cum Reg ${w.cum_registrations}, Cum Id ${w.cum_identified}</title></circle>`).join("")}
      <text x="${padL - 5}" y="${padT + 8}" font-size="9.5" fill="#475569" text-anchor="end">${fmtNum(maxReg)}</text>
      <text x="${padL - 5}" y="${padT + plotH}" font-size="9.5" fill="#475569" text-anchor="end">0</text>
      ${xLabels}
      <text x="${padL}" y="12" font-size="10" fill="#0ea5e9" font-weight="700">&#9632; Cum Identified</text>
      <text x="${padL + 95}" y="12" font-size="10" fill="#0f766e" font-weight="700">&#9632; Cum Registered</text>
      <text x="${padL + 195}" y="12" font-size="10" fill="#64748b" font-weight="700">&#9632; Weekly Spend</text>
    </svg>`;
}

function renderOverviewTable(campaigns) {
  const tbody = document.querySelector("#overviewCampaignTable tbody");
  tbody.innerHTML = campaigns
    .map(
      (c) => `
      <tr>
        <td><strong>${esc(c.campaign_id)}</strong> ${esc(c.campaign_name)}</td>
        <td>${esc(c.owner_name)}</td>
        <td><span class="badge badge-neutral">${esc(c.status)}</span></td>
        <td class="num">${fmtInr(c.actual_spend_inr)}</td>
        <td class="num">${fmtInr(c.allocated_budget_inr)}</td>
        <td class="num">${fmtNum(c.identified)}</td>
        <td class="num">${fmtNum(c.registered)}</td>
        <td class="num">${fmtNum(c.confirmed)}</td>
        <td class="num"><strong>${fmtNum(c.visitors)}</strong></td>
        <td class="num">${c.conf_to_vis_pct}%</td>
        <td class="num">${c.cpv_inr > 0 ? "INR " + c.cpv_inr : "INR 0"}</td>
        <td class="num">${fmtNum(c.projected_visitors)}</td>
        <td><span class="badge ${healthBadgeClass(c.health_signal)}">${esc(c.health_signal)}</span></td>
      </tr>`
    )
    .join("");
}

function renderHygiene(ov) {
  const h = ov.hygiene_audit;
  const items = [
    { t: "Import-Retry Deduplication", d: "Removed 2 daily_marketing, 4 reg_history, and 20 check-in duplicate IDs." },
    { t: `Non-External Excluded (${h.non_external_total})`, d: `Internal: ${h.non_external_excluded.internal || 0}, Staff: ${h.non_external_excluded.staff || 0}, Test: ${h.non_external_excluded.test || 0}.` },
    { t: `Gate Check-In Exclusions`, d: `${h.denied_checkins_count} denied (Apr 12 10:05 C01) & ${h.pending_unverified_checkins_count} pending/unverified (Apr 13 16:20 C01).` },
    { t: `Vendor Credits (${h.vendor_credit_rows} rows)`, d: `Net spend includes ${fmtInr(h.vendor_credit_total_inr)} vendor credits (incl. Apr 16 & Apr 18 postings).` },
  ];
  document.getElementById("hygieneStrip").innerHTML = items
    .map((x) => `<div class="hygiene-item"><strong>${esc(x.t)}</strong><span>${esc(x.d)}</span></div>`)
    .join("");
}

/* ---------- RENDERING: DIAGNOSE & ML ---------- */
function renderQuadrant(campaigns) {
  const paid = campaigns.filter((c) => c.campaign_id !== "WALK_IN" && c.visitors > 0);
  const W = 540, H = 280, padL = 48, padR = 24, padT = 20, padB = 36;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const maxCPV = Math.max(380, ...paid.map((c) => c.cpv_inr + 30));
  const minShow = 45, maxShow = 100;

  const xAt = (cpv) => padL + (cpv / maxCPV) * plotW;
  const yAt = (show) => padT + plotH - ((Math.max(minShow, Math.min(maxShow, show)) - minShow) / (maxShow - minShow)) * plotH;

  const midX = xAt(140);
  const midY = yAt(75);
  const colorMap = { SCALE: "#15803d", HEALTHY: "#0f766e", WATCH: "#d97706", BLEED: "#be123c", PAUSED: "#64748b" };

  const labelOffsets = {
    C05: { dx: -8, dy: 14, anchor: "end" },
    C06: { dx: -10, dy: -6, anchor: "end" },
    C04: { dx: 0, dy: -14, anchor: "middle" },
    C07: { dx: 10, dy: -8, anchor: "start" },
    C01: { dx: 12, dy: 12, anchor: "start" },
  };
  const bubbles = paid
    .map((c) => {
      const cx = xAt(c.cpv_inr);
      const cy = yAt(c.conf_to_vis_pct);
      const r = Math.max(8, Math.min(28, Math.sqrt(Math.max(1000, c.actual_spend_inr) / 140)));
      const col = colorMap[c.health_signal] || "#0284c7";
      const off = labelOffsets[c.campaign_id] || { dx: 0, dy: -(r + 4), anchor: "middle" };
      const lx = cx + off.dx;
      const ly = off.dy < 0 ? Math.min(cy - r - 3, cy + off.dy) : Math.max(cy + r + 11, cy + off.dy);
      return `
        <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="${r.toFixed(1)}" fill="${col}" fill-opacity="0.72" stroke="#fff" stroke-width="1.5">
          <title>${c.campaign_id} ${c.campaign_name}: CPV INR ${c.cpv_inr}, Show-up ${c.conf_to_vis_pct}%, Spend ${fmtInr(c.actual_spend_inr)}, Visitors ${c.visitors}</title>
        </circle>
        <text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" font-size="10" font-weight="700" fill="#0f172a" text-anchor="${off.anchor}">${esc(c.campaign_id)} (₹${Math.round(c.cpv_inr)})</text>
      `;
    })
    .join("");

  document.getElementById("quadrantChart").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Channel Efficiency Quadrant">
      <rect x="${padL}" y="${padT}" width="${(midX - padL).toFixed(1)}" height="${(midY - padT).toFixed(1)}" fill="#dcfce7" opacity="0.45"/>
      <rect x="${midX.toFixed(1)}" y="${midY.toFixed(1)}" width="${(W - padR - midX).toFixed(1)}" height="${(padT + plotH - midY).toFixed(1)}" fill="#ffe4e6" opacity="0.45"/>
      <line x1="${midX.toFixed(1)}" y1="${padT}" x2="${midX.toFixed(1)}" y2="${padT + plotH}" stroke="#94a3b8" stroke-dasharray="4 3"/>
      <line x1="${padL}" y1="${midY.toFixed(1)}" x2="${W - padR}" y2="${midY.toFixed(1)}" stroke="#94a3b8" stroke-dasharray="4 3"/>
      <text x="${padL + 6}" y="${padT + 14}" font-size="10" font-weight="700" fill="#15803d">SCALE WINNERS (Low CPV, High Show-up)</text>
      <text x="${W - padR - 6}" y="${padT + plotH - 8}" font-size="10" font-weight="700" fill="#be123c" text-anchor="end">ROI BLEED (High CPV, Low Show-up)</text>
      ${bubbles}
      <text x="${W / 2}" y="${H - 8}" font-size="11" fill="#475569" text-anchor="middle">Cost Per Verified Visitor (INR) &rarr;</text>
      <text x="14" y="${H / 2}" font-size="11" fill="#475569" text-anchor="middle" transform="rotate(-90 14 ${H / 2})">Confirmed &rarr; Visitor %</text>
    </svg>`;
}

function renderBottlenecks(diag) {
  document.getElementById("bottlenecksList").innerHTML = diag.bottlenecks
    .map(
      (b) => `
      <div class="bn-item ${esc(b.severity)}">
        <div class="bn-head">
          <span class="bn-title">${esc(b.title)}</span>
          <span class="badge ${b.severity === "CRITICAL" ? "badge-danger" : b.severity === "HIGH" ? "badge-warn" : "badge-info"}">${esc(b.severity)}</span>
        </div>
        <div class="bn-metric">${esc(b.metric)}</div>
        <div class="bn-detail">${esc(b.detail)}</div>
        <div class="bn-foot">
          <small><strong>Fix:</strong> ${esc(b.recommended_action)}</small>
          <button type="button" class="btn btn-xs btn-secondary ask-bn-btn" data-q="${esc("Diagnose " + b.title + " and create a task for it")}">Ask Copilot &rarr;</button>
        </div>
      </div>`
    )
    .join("");
}

function renderMLAndDecay(diag) {
  const ml = diag.ml_propensity;
  if (!ml || !ml.available) {
    document.getElementById("mlAucBadge").textContent = "Insufficient snapshot data";
    document.getElementById("mlDriversChart").innerHTML = "<p class='card-sub'>Select a later snapshot date with >=50 confirmed registrants to view ML propensity scoring.</p>";
    document.getElementById("mlRiskTiers").innerHTML = "";
  } else {
    document.getElementById("mlAucBadge").textContent = `Show-Up AUC ${ml.showup_cv5_auc} · Reg AUC ${ml.reg_cv5_auc}`;
    document.getElementById("mlMetricsSub").textContent = `Chronological Test AUC: ${ml.showup_chron_test_auc ?? "--"} | Brier: ${ml.showup_brier} | 5-Fold OOF AUC: ${ml.showup_cv5_auc}`;
    const maxAbs = Math.max(0.2, ...ml.top_showup_drivers.map((d) => Math.abs(d.coef)));
    document.getElementById("mlDriversChart").innerHTML = ml.top_showup_drivers
      .map((d) => {
        const w = Math.min(100, (Math.abs(d.coef) / maxAbs) * 100);
        return `
          <div class="bar-row">
            <span title="${esc(d.feature)}">${esc(d.feature.replace("first_campaign_id_", "Channel "))}</span>
            <div class="bar-track"><div class="bar-fill ${d.coef < 0 ? "neg" : ""}" style="width:${w.toFixed(1)}%"></div></div>
            <span style="text-align:right;font-weight:700;">OR ${d.odds_ratio}x</span>
          </div>`;
      })
      .join("");

    document.getElementById("mlRiskTiers").innerHTML = ml.risk_tiers
      .map(
        (t) => `
        <div class="mini-card">
          <div>${esc(t.risk_tier)}</div>
          <strong>${fmtNum(t.confirmed_count)} confirmed</strong>
          <span>Actual Show: ${t.actual_showup_pct}%</span>
        </div>`
      )
      .join("");
  }

  const decayHtml = (diag.lead_time_decay || [])
    .map(
      (b) => `
      <div class="bar-row">
        <span>${esc(b.bucket)} (n=${b.confirmed_count})</span>
        <div class="bar-track"><div class="bar-fill" style="width:${b.showup_rate_pct}%"></div></div>
        <span style="text-align:right;font-weight:700;">${b.showup_rate_pct}%</span>
      </div>`
    )
    .join("");

  const nurtHtml = (diag.nurture_segments || [])
    .map(
      (n) => `
      <div class="bar-row">
        <span>${esc(n.segment)} (n=${n.count})</span>
        <div class="bar-track"><div class="bar-fill ${n.segment.includes("Opted") ? "neg" : ""}" style="width:${n.reg_rate_pct}%"></div></div>
        <span style="text-align:right;font-weight:700;">${n.reg_rate_pct}% reg</span>
      </div>`
    )
    .join("");

  document.getElementById("decayAndNurtureBox").innerHTML = `
    <h4 style="margin:0 0 8px;font-size:12.5px;color:#475569;">Confirmed Show-Up Rate by Registration Lead Time</h4>
    ${decayHtml || "<p class='card-sub'>No confirmed cohorts in snapshot yet.</p>"}
    <h4 style="margin:14px 0 8px;font-size:12.5px;color:#475569;">Nurture Email Funnel (1,400 Non-Immediate Leads)</h4>
    ${nurtHtml}
  `;

  const incHtml = `
    <div>
      <h4 style="margin:0 0 8px;font-size:13px;">Check-In Scanner Incidents</h4>
      ${(diag.checkin_incidents || []).length
        ? diag.checkin_incidents
            .map(
              (inc) => `<div class="hygiene-item" style="margin-bottom:8px;">
                <strong>${esc(inc.campaign_id)} · ${esc(inc.result)} / ${esc(inc.verification)} (${inc.cnt} rows)</strong>
                <span>Occurred at ${esc(inc.ts_min)} IST</span>
              </div>`
            )
            .join("")
        : "<p class='card-sub'>All check-in incidents resolved!</p>"}
    </div>
    <div>
      <h4 style="margin:0 0 8px;font-size:13px;">Cross-Dataset Sponsor Activations (Observational Only)</h4>
      ${(diag.sponsor_activations || [])
        .map(
          (sa) => `<div class="hygiene-item" style="margin-bottom:8px;">
            <strong>${esc(sa.brand_name)} &harr; ${esc(sa.attendee_campaign_id)} ${esc(sa.attendee_campaign_name)}</strong>
            <span>Linked ${esc(sa.linked_at.slice(0, 10))}. <em>${esc(sa.activation_note)}</em></span>
          </div>`
        )
        .join("")}
    </div>`;
  document.getElementById("incidentsAndSponsors").innerHTML = incHtml;
}

/* ---------- RENDERING: DECIDE & SIMULATOR ---------- */
function renderStrategies(strategies) {
  document.getElementById("strategiesGrid").innerHTML = strategies
    .map(
      (s) => `
      <div class="strat-card">
        <div class="strat-top">
          <span class="badge badge-info">#${s.rank_order} · ICE ${s.ice_score}</span>
          <span class="badge ${healthBadgeClass(s.live_signal)}">${esc(s.live_signal)}</span>
        </div>
        <div class="strat-title">${esc(s.title)}</div>
        <div class="strat-meta">
          <span><strong>Bet:</strong> ${esc(s.bet_label)}</span>
          <span><strong>Budget:</strong> ${fmtInr(s.budget_inr)}</span>
          <span><strong>Est Lift:</strong> +${s.expected_incremental_visitors} vis</span>
        </div>
        <p style="margin:0;font-size:12px;color:#334155;">${esc(s.concept)}</p>
        <div class="strat-thresh">
          <div><strong>Live KPI:</strong> ${esc(s.live_metric)}</div>
          <div><strong>Scale:</strong> ${esc(s.scale_threshold)}</div>
          <div><strong>Change:</strong> ${esc(s.change_threshold)}</div>
          <div><strong>Stop:</strong> ${esc(s.stop_threshold)}</div>
        </div>
      </div>`
    )
    .join("");
}

function initSimControls(campaigns, ov) {
  const paid = campaigns.filter((c) => c.campaign_id !== "WALK_IN");
  if (!Object.keys(currentSimBudgets).length) {
    for (const c of paid) currentSimBudgets[c.campaign_id] = c.allocated_budget_inr;
  }
  const rowsHtml = paid
    .map(
      (c) => `
      <div class="sim-slider-row">
        <label for="sim_${esc(c.campaign_id)}">${esc(c.campaign_id)} ${esc(c.campaign_name)}</label>
        <input type="range" id="sim_${esc(c.campaign_id)}" class="sim-budget-range" data-cid="${esc(c.campaign_id)}"
               min="0" max="150000" step="2000" value="${currentSimBudgets[c.campaign_id] ?? c.allocated_budget_inr}" />
        <span class="sim-val" id="simVal_${esc(c.campaign_id)}">${fmtInr(currentSimBudgets[c.campaign_id] ?? c.allocated_budget_inr)}</span>
      </div>`
    )
    .join("");

  document.getElementById("simSliders").innerHTML = `
    ${rowsHtml}
    <div class="sim-slider-row">
      <label for="simWaitlist">Waitlist Auto-Backfill %</label>
      <input type="range" id="simWaitlist" min="0" max="100" step="5" value="65" />
      <span class="sim-val" id="simWaitlistVal">65%</span>
    </div>
    <div class="sim-slider-row">
      <label for="simGate">Pending Gate Scan Rescue %</label>
      <input type="range" id="simGate" min="0" max="100" step="10" value="100" />
      <span class="sim-val" id="simGateVal">100%</span>
    </div>
    <div class="sim-slider-row">
      <label for="simEarly">Early-Bird Show-up Lift (pp)</label>
      <input type="range" id="simEarly" min="0" max="15" step="1" value="6" />
      <span class="sim-val" id="simEarlyVal">+6 pp</span>
    </div>
    <div class="sim-slider-row">
      <label for="simCap">Daily Venue Capacity</label>
      <input type="range" id="simCap" min="1500" max="4000" step="100" value="${ov.constraints.daily_venue_capacity || 2500}" />
      <span class="sim-val" id="simCapVal">${fmtNum(ov.constraints.daily_venue_capacity || 2500)}/day</span>
    </div>
  `;

  document.querySelectorAll(".sim-budget-range").forEach((inp) => {
    inp.addEventListener("input", () => {
      currentSimBudgets[inp.dataset.cid] = Number(inp.value);
      document.getElementById("simVal_" + inp.dataset.cid).textContent = fmtInr(inp.value);
      runSimulation();
    });
  });
  ["simWaitlist", "simGate", "simEarly", "simCap"].forEach((id) => {
    document.getElementById(id).addEventListener("input", (e) => {
      const v = e.target.value;
      if (id === "simWaitlist") document.getElementById("simWaitlistVal").textContent = v + "%";
      if (id === "simGate") document.getElementById("simGateVal").textContent = v + "%";
      if (id === "simEarly") document.getElementById("simEarlyVal").textContent = "+" + v + " pp";
      if (id === "simCap") document.getElementById("simCapVal").textContent = fmtNum(v) + "/day";
      runSimulation();
    });
  });
  runSimulation();
}

async function runSimulation() {
  try {
    const payload = {
      budgets: currentSimBudgets,
      waitlist_recovery_pct: Number(document.getElementById("simWaitlist").value),
      gate_rescue_pct: Number(document.getElementById("simGate").value),
      early_bird_lift_pp: Number(document.getElementById("simEarly").value),
      daily_venue_capacity: Number(document.getElementById("simCap").value),
    };
    const sim = await api("/api/simulate", { method: "POST", body: JSON.stringify(payload) });
    document.getElementById("simOutput").innerHTML = `
      <div class="sim-summary-box">
        <div class="kpi-label">Simulated Unique External Visitors</div>
        <div class="sim-big">${fmtNum(sim.capped_projected_visitors)} <small style="font-size:14px;color:${sim.delta_vs_historical >= 0 ? "#15803d" : "#be123c"}">(${sim.delta_vs_historical >= 0 ? "+" : ""}${sim.delta_vs_historical} vs current)</small></div>
        <div style="margin:8px 0;font-size:12px;">
          <span class="badge ${sim.within_budget ? "badge-success" : "badge-danger"}">Total Budget: ${fmtInr(sim.total_simulated_budget_inr)} / ${fmtInr(sim.approved_budget_inr)}</span>
          <span class="badge ${sim.capacity_constrained ? "badge-warn" : "badge-info"}">Peak Day: ${fmtNum(sim.projected_peak_day_visitors)} / ${fmtNum(sim.daily_venue_capacity)} cap</span>
        </div>
        <ul style="margin:8px 0;padding-left:18px;font-size:12px;color:#334155;">
          <li>Campaign Channels (&alpha;=0.85 elasticity): <strong>${fmtNum(sim.channel_visitors)}</strong></li>
          <li>On-Site Walk-ins Base: <strong>${fmtNum(sim.walk_in_visitors)}</strong></li>
          <li>Waitlist Auto-Backfill Gain: <strong>+${fmtNum(sim.waitlist_recovery_visitors)}</strong></li>
          <li>Pending Gate Scan Rescue: <strong>+${fmtNum(sim.gate_rescue_visitors)}</strong></li>
          <li>Early-Bird Retention Lift: <strong>+${fmtNum(sim.early_bird_retention_visitors)}</strong></li>
          <li>Projected Blended CPV: <strong>INR ${sim.projected_blended_cpv_inr}</strong></li>
        </ul>
        ${sim.capacity_constrained ? `<p style="margin:6px 0 0;color:#b45309;font-size:11.5px;font-weight:700;">Venue Cap Active: Uncapped demand (${fmtNum(sim.uncapped_projected_visitors)}) exceeds 2-day sustainable cap (${fmtNum(sim.max_unique_capacity)}).</p>` : ""}
      </div>`;
  } catch (err) {
    console.error(err);
  }
}

/* ---------- RENDERING: EXECUTION MANAGEMENT ---------- */
function renderManageCampaigns(campaigns) {
  const paid = campaigns.filter((c) => c.campaign_id !== "WALK_IN");
  const tbody = document.querySelector("#manageCampaignsTable tbody");
  tbody.innerHTML = paid
    .map(
      (c) => `
      <tr data-cid="${esc(c.campaign_id)}">
        <td><strong>${esc(c.campaign_id)}</strong></td>
        <td>${esc(c.campaign_name)}</td>
        <td>
          <select class="mc-owner">
            ${["Meera Iyer", "Arjun Verma", "Nisha Rao", "Dev Malhotra", "M. Suneha Raj"]
              .map((o) => `<option value="${esc(o)}" ${o === c.owner_name ? "selected" : ""}>${esc(o)}</option>`)
              .join("")}
          </select>
        </td>
        <td>
          <select class="mc-status">
            ${["scale", "active", "change", "test", "paused"]
              .map((st) => `<option value="${st}" ${st === c.status ? "selected" : ""}>${st}</option>`)
              .join("")}
          </select>
        </td>
        <td class="num"><input type="number" class="mc-budget" value="${c.allocated_budget_inr}" min="0" step="1000" /></td>
        <td class="num"><input type="number" class="mc-target" value="${c.target_visitors}" min="0" step="10" /></td>
        <td class="num">${fmtInr(c.actual_spend_inr)}</td>
        <td class="num">${fmtNum(c.visitors)}</td>
        <td class="num"><strong>${fmtNum(c.projected_visitors)}</strong></td>
        <td><button type="button" class="btn btn-xs btn-primary save-camp-btn">Save</button></td>
      </tr>`
    )
    .join("");

  // Populate daily marketing campaign select
  const ldCamp = document.getElementById("ldCamp");
  ldCamp.innerHTML = paid.map((c) => `<option value="${esc(c.campaign_id)}">${esc(c.campaign_id)} ${esc(c.campaign_name)}</option>`).join("");
}

function renderTasksAndAudit(tasks, auditLog) {
  const stFilter = document.getElementById("taskFilterStatus").value;
  const ownFilter = document.getElementById("taskFilterOwner").value;
  const filtered = tasks.filter(
    (t) => (stFilter === "all" || t.status === stFilter) && (ownFilter === "all" || t.owner_name === ownFilter)
  );

  document.getElementById("tasksList").innerHTML = filtered.length
    ? filtered
        .map(
          (t) => `
          <div class="task-item" data-tid="${t.task_id}">
            <div class="task-head">
              <span class="task-title">#${t.task_id} ${esc(t.title)}</span>
              <span class="badge ${t.priority === "P0" ? "badge-danger" : t.priority === "P1" ? "badge-warn" : "badge-neutral"}">${esc(t.priority)} · ${esc(t.campaign_id)}</span>
            </div>
            ${t.description ? `<div style="font-size:11.5px;color:#475569;">${esc(t.description)}</div>` : ""}
            <div class="task-foot">
              <span>Owner: <strong>${esc(t.owner_name)}</strong> · Due: ${esc(t.deadline)} · +${t.expected_impact_visitors} vis · <em>${esc(t.source)}</em></span>
              <div class="btn-group">
                <select class="task-status-sel" aria-label="Task status">
                  ${["todo", "in_progress", "blocked", "done"].map((s) => `<option value="${s}" ${s === t.status ? "selected" : ""}>${s}</option>`).join("")}
                </select>
                <button type="button" class="btn btn-xs btn-secondary del-task-btn">Delete</button>
              </div>
            </div>
          </div>`
        )
        .join("")
    : "<p class='card-sub'>No tasks match current filters.</p>";

  document.getElementById("auditLogList").innerHTML = auditLog
    .map(
      (a) => `
      <div class="audit-item">
        <div><strong>[${esc(a.action_type)}]</strong> ${esc(a.summary)}</div>
        <div class="audit-time">${esc(a.created_at)} · by ${esc(a.actor)}</div>
      </div>`
    )
    .join("");
}

/* ---------- COPILOT CHAT ---------- */
function appendChatMessage(role, data) {
  const container = document.getElementById("chatMessages");
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  if (role === "user") {
    div.textContent = data;
  } else {
    let html = renderMarkdownLite(data.reply);
    if (data.insufficient_evidence) {
      html = `<span class="badge badge-warn" style="margin-bottom:6px;">Insufficient Evidence / Schema Boundary</span>` + html;
    }
    if (data.citations && data.citations.length) {
      html += `<div class="msg-citations">${data.citations.map((c) => `<span class="cite-pill">${esc(c)}</span>`).join("")}</div>`;
    }
    if (data.proposed_actions && data.proposed_actions.length) {
      html += data.proposed_actions
        .map(
          (act) => `
          <div class="action-card" data-atype="${esc(act.action_type)}" data-params='${esc(JSON.stringify(act.params))}'>
            <div class="action-card-title">Proposed Action: ${esc(act.title)}</div>
            <div class="action-card-desc">${esc(act.description)}</div>
            <div class="action-card-impact">Impact: ${esc(act.expected_impact)}</div>
            <div class="btn-group">
              <button type="button" class="btn btn-xs btn-primary confirm-action-btn">Confirm &amp; Execute</button>
              <button type="button" class="btn btn-xs btn-secondary dismiss-action-btn">Dismiss</button>
            </div>
          </div>`
        )
        .join("");
    }
    div.innerHTML = html;
  }
  container.appendChild(div);
  container.scrollTop = container.scrollHeight;
}

async function sendChat(text) {
  if (!text.trim()) return;
  appendChatMessage("user", text);
  const btn = document.getElementById("chatSendBtn");
  btn.disabled = true;
  btn.textContent = "...";
  try {
    const res = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message: text, session_id: SESSION_ID }),
    });
    appendChatMessage("bot", res);
  } catch (err) {
    appendChatMessage("bot", { reply: `Error: ${err.message}`, citations: [] });
  } finally {
    btn.disabled = false;
    btn.textContent = "Ask";
  }
}

/* ---------- STATE REFRESH & EVENTS ---------- */
async function refreshState() {
  const asOf = document.getElementById("asOfSelect").value;
  appState = await api(`/api/state?as_of_date=${encodeURIComponent(asOf)}`);
  document.getElementById("planLabelBadge").textContent = appState.overview.constraints.target_label;
  document.getElementById("copilotModeBadge").textContent = appState.copilot_mode;

  renderKPIs(appState.overview);
  renderFunnelChart(appState.overview);
  renderWeeklyChart(appState.timeseries, appState.overview);
  renderOverviewTable(appState.campaigns);
  renderHygiene(appState.overview);

  renderQuadrant(appState.campaigns);
  renderBottlenecks(appState.diagnostics);
  renderMLAndDecay(appState.diagnostics);

  renderStrategies(appState.strategies);
  initSimControls(appState.campaigns, appState.overview);

  renderManageCampaigns(appState.campaigns);
  renderTasksAndAudit(appState.tasks, appState.audit_log);
}

document.addEventListener("DOMContentLoaded", () => {
  // Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => { b.classList.remove("active"); b.setAttribute("aria-selected", "false"); });
      document.querySelectorAll(".tab-panel").forEach((p) => { p.classList.remove("active"); p.hidden = true; });
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      const panel = document.getElementById("tab-" + btn.dataset.tab);
      panel.classList.add("active");
      panel.hidden = false;
    });
  });

  // Jump links
  document.addEventListener("click", async (e) => {
    const jump = e.target.closest("[data-jump]");
    if (jump) {
      const targetBtn = document.querySelector(`.tab-btn[data-tab="${jump.dataset.jump}"]`);
      if (targetBtn) targetBtn.click();
    }
    const closeId = e.target.closest("[data-close]")?.dataset.close;
    if (closeId) document.getElementById(closeId).close();

    const askBn = e.target.closest(".ask-bn-btn");
    if (askBn) sendChat(askBn.dataset.q);

    // Save campaign inline edit
    const saveBtn = e.target.closest(".save-camp-btn");
    if (saveBtn) {
      const tr = saveBtn.closest("tr");
      const cid = tr.dataset.cid;
      try {
        await api(`/api/campaigns/${cid}`, {
          method: "PUT",
          body: JSON.stringify({
            owner_name: tr.querySelector(".mc-owner").value,
            status: tr.querySelector(".mc-status").value,
            allocated_budget_inr: Number(tr.querySelector(".mc-budget").value),
            target_visitors: Number(tr.querySelector(".mc-target").value),
          }),
        });
        currentSimBudgets = {};
        await refreshState();
        showToast(`Saved ${cid} changes persistently.`);
      } catch (err) {
        showToast("Error: " + err.message);
      }
    }

    // Delete task
    const delBtn = e.target.closest(".del-task-btn");
    if (delBtn) {
      const tid = delBtn.closest(".task-item").dataset.tid;
      await api(`/api/tasks/${tid}`, { method: "DELETE" });
      await refreshState();
      showToast(`Deleted task #${tid}.`);
    }

    // Copilot action confirmation
    const confirmAct = e.target.closest(".confirm-action-btn");
    if (confirmAct) {
      const card = confirmAct.closest(".action-card");
      const atype = card.dataset.atype;
      const params = JSON.parse(card.dataset.params);
      confirmAct.disabled = true;
      try {
        const res = await api("/api/actions/execute", {
          method: "POST",
          body: JSON.stringify({ action_type: atype, params }),
        });
        card.innerHTML = `<div class="action-card-title">Executed: ${esc(res.message)}</div>`;
        currentSimBudgets = {};
        await refreshState();
        showToast(res.message);
      } catch (err) {
        showToast("Action failed: " + err.message);
        confirmAct.disabled = false;
      }
    }
    const dismissAct = e.target.closest(".dismiss-action-btn");
    if (dismissAct) {
      dismissAct.closest(".action-card").remove();
    }
  });

  // Task status inline change
  document.getElementById("tasksList").addEventListener("change", async (e) => {
    if (e.target.classList.contains("task-status-sel")) {
      const tid = e.target.closest(".task-item").dataset.tid;
      await api(`/api/tasks/${tid}`, {
        method: "PUT",
        body: JSON.stringify({ status: e.target.value }),
      });
      await refreshState();
      showToast(`Task #${tid} marked ${e.target.value}.`);
    }
  });

  ["taskFilterStatus", "taskFilterOwner"].forEach((id) => {
    document.getElementById(id).addEventListener("change", () => {
      if (appState) renderTasksAndAudit(appState.tasks, appState.audit_log);
    });
  });

  document.getElementById("asOfSelect").addEventListener("change", refreshState);

  // Modals
  document.getElementById("openConstraintsBtn").addEventListener("click", () => {
    const c = appState.overview.constraints;
    document.getElementById("cIdGoal").value = c.identified_goal;
    document.getElementById("cRegGoal").value = c.registration_goal;
    document.getElementById("cVisGoal").value = c.visitors_goal;
    document.getElementById("cBudget").value = c.budget_inr;
    document.getElementById("cVenueCap").value = c.daily_venue_capacity;
    document.getElementById("cLabel").value = c.target_label;
    document.getElementById("constraintsDialog").showModal();
  });

  document.getElementById("constraintsForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/constraints", {
      method: "PUT",
      body: JSON.stringify({
        identified_goal: Number(document.getElementById("cIdGoal").value),
        registration_goal: Number(document.getElementById("cRegGoal").value),
        visitors_goal: Number(document.getElementById("cVisGoal").value),
        budget_inr: Number(document.getElementById("cBudget").value),
        daily_venue_capacity: Number(document.getElementById("cVenueCap").value),
        target_label: document.getElementById("cLabel").value,
      }),
    });
    document.getElementById("constraintsDialog").close();
    await refreshState();
    showToast("Live targets & venue constraints saved.");
  });

  document.getElementById("openGeminiBtn").addEventListener("click", () => {
    document.getElementById("geminiDialog").showModal();
  });
  document.getElementById("geminiForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await api("/api/config/gemini", {
      method: "POST",
      body: JSON.stringify({ api_key: document.getElementById("geminiApiKeyInput").value }),
    });
    document.getElementById("geminiDialog").close();
    document.getElementById("copilotModeBadge").textContent = res.copilot_mode;
    showToast("Copilot mode: " + res.copilot_mode);
  });

  document.getElementById("openNewTaskBtn").addEventListener("click", () => document.getElementById("newTaskDialog").showModal());
  document.getElementById("newTaskForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/tasks", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("tTitle").value,
        description: document.getElementById("tDesc").value,
        campaign_id: document.getElementById("tCamp").value,
        strategy_id: document.getElementById("tStrat").value,
        owner_name: document.getElementById("tOwner").value,
        priority: document.getElementById("tPriority").value,
        deadline: document.getElementById("tDeadline").value,
        expected_impact_visitors: Number(document.getElementById("tImpact").value),
      }),
    });
    document.getElementById("newTaskDialog").close();
    document.getElementById("newTaskForm").reset();
    await refreshState();
    showToast("Task added.");
  });

  document.getElementById("openNewCampaignBtn").addEventListener("click", () => document.getElementById("newCampaignDialog").showModal());
  document.getElementById("newCampaignForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const res = await api("/api/campaigns", {
      method: "POST",
      body: JSON.stringify({
        campaign_name: document.getElementById("ncName").value,
        channel: document.getElementById("ncChannel").value,
        owner_name: document.getElementById("ncOwner").value,
        allocated_budget_inr: Number(document.getElementById("ncBudget").value),
        target_visitors: Number(document.getElementById("ncTarget").value),
      }),
    });
    document.getElementById("newCampaignDialog").close();
    document.getElementById("newCampaignForm").reset();
    currentSimBudgets = {};
    await refreshState();
    showToast(`Created campaign ${res.campaign_id}.`);
  });

  document.getElementById("openLogDailyBtn").addEventListener("click", () => document.getElementById("logDailyDialog").showModal());
  document.getElementById("logDailyForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/daily-marketing", {
      method: "POST",
      body: JSON.stringify({
        campaign_id: document.getElementById("ldCamp").value,
        activity_date: document.getElementById("ldDate").value,
        marketing_spend_inr: Number(document.getElementById("ldSpend").value),
        impressions: Number(document.getElementById("ldImp").value),
        clicks: Number(document.getElementById("ldClicks").value),
        landing_page_sessions: Number(document.getElementById("ldSess").value),
        registration_starts: Number(document.getElementById("ldStarts").value),
      }),
    });
    document.getElementById("logDailyDialog").close();
    await refreshState();
    showToast("Daily marketing record logged & analytics updated.");
  });

  // Simulator preset & apply
  document.getElementById("presetStretchBtn").addEventListener("click", () => {
    currentSimBudgets = {
      C01: 50000,
      C02: 25000,
      C03: 24000,
      C04: 80000,
      C05: 55000,
      C06: 40000,
      C07: 26000,
    };
    initSimControls(appState.campaigns, appState.overview);
    showToast("Loaded Bengaluru Stretch Mix (INR 3,00,000 cap).");
  });

  document.getElementById("applySimBudgetsBtn").addEventListener("click", async () => {
    for (const [cid, b] of Object.entries(currentSimBudgets)) {
      await api(`/api/campaigns/${cid}`, {
        method: "PUT",
        body: JSON.stringify({ allocated_budget_inr: b }),
      });
    }
    await refreshState();
    showToast("Simulated channel budgets applied persistently!");
  });

  document.getElementById("promoteWaitlistBtn").addEventListener("click", async () => {
    const cnt = Number(document.getElementById("promoteCountInput").value);
    const res = await api("/api/actions/execute", {
      method: "POST",
      body: JSON.stringify({ action_type: "promote_waitlist", params: { count: cnt } }),
    });
    await refreshState();
    showToast(res.message);
  });

  document.getElementById("verifyPendingBtn").addEventListener("click", async () => {
    const res = await api("/api/actions/execute", {
      method: "POST",
      body: JSON.stringify({ action_type: "verify_pending_checkins", params: { campaign_id: "C01" } }),
    });
    await refreshState();
    showToast(res.message);
  });

  document.getElementById("resetDbBtn").addEventListener("click", async () => {
    await api("/api/reset", { method: "POST" });
    currentSimBudgets = {};
    await refreshState();
    showToast("Reset complete: original Attendee Dataset.xlsx restored.");
  });

  // Chat events
  document.querySelectorAll("#promptChips .chip").forEach((ch) => {
    ch.addEventListener("click", () => sendChat(ch.dataset.q));
  });

  document.getElementById("chatForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const inp = document.getElementById("chatInput");
    const val = inp.value.trim();
    if (!val) return;
    inp.value = "";
    sendChat(val);
  });

  document.getElementById("chatInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      document.getElementById("chatForm").requestSubmit();
    }
  });

  document.getElementById("clearChatBtn").addEventListener("click", () => {
    document.getElementById("chatMessages").innerHTML = "";
    appendChatMessage("bot", {
      reply: "### CampusFest AI Growth Analyst Ready\nAsk me about channel unit economics, funnel bottlenecks, point-in-time snapshots (`as of 2025-03-15`), ML propensity drivers, counterfactual budget shifts, or ask me to create tasks/promote waitlists.",
      citations: ["Live SQLite Engine"],
    });
  });

  // Boot
  refreshState().then(() => {
    appendChatMessage("bot", {
      reply: "### CampusFest Bengaluru Copilot Ready\nLoaded `3,625` external people, `2,800` registrations, `2,050` verified visitors, and `INR 2,74,000` net spend. Try a quick prompt above or ask any analytical/what-if question!",
      citations: ["Attendee Dataset.xlsx (Deduplicated)"],
    });
  });
});
