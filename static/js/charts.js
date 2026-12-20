/**
 * DataQuery AI — 100% Offline Interactive SVG Chart Engine
 * Supports Bar, Line, Scatter, and Donut/Pie charts with hover tooltips.
 * Zero npm, zero external CDN.
 */
(function () {
  const PALETTE = ['#0A84FF', '#30D158', '#F59E0B', '#8B5CF6', '#38BDF8', '#F97316', '#EC4899', '#14B8A6'];

  function esc(val) {
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function shortLabel(val, max = 14) {
    const s = val === null || val === undefined ? 'null' : String(val);
    return s.length > max ? s.slice(0, max - 1) + '…' : s;
  }

  function fmtNum(n) {
    if (!Number.isFinite(n)) return '0';
    if (Math.abs(n) >= 1000) return n.toLocaleString(undefined, { maximumFractionDigits: 1 });
    return Number(n.toFixed(2)).toString();
  }

  function getTooltip() {
    return document.getElementById('chart-tooltip');
  }

  function attachTooltips(container) {
    const tip = getTooltip();
    if (!tip) return;
    container.querySelectorAll('[data-tip]').forEach((el) => {
      el.addEventListener('mouseenter', () => {
        tip.textContent = el.getAttribute('data-tip');
        tip.classList.remove('hidden');
      });
      el.addEventListener('mousemove', (e) => {
        tip.style.left = `${e.clientX + 14}px`;
        tip.style.top = `${e.clientY + 12}px`;
      });
      el.addEventListener('mouseleave', () => {
        tip.classList.add('hidden');
      });
    });
  }

  function renderCartesian(type, labels, values, isDark) {
    const W = 760, H = 300;
    const padL = 62, padR = 24, padT = 22, padB = 56;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const gridCol = isDark ? 'rgba(255,255,255,0.09)' : 'rgba(15,23,42,0.10)';
    const textCol = isDark ? '#9BA8BC' : '#475569';

    let minV = Math.min(0, ...values);
    let maxV = Math.max(...values);
    if (minV === maxV) maxV = minV + 1;
    const range = maxV - minV;

    const yPos = (v) => padT + plotH - ((v - minV) / range) * plotH;
    const zeroY = yPos(0);

    // Y gridlines
    const ticks = 4;
    let grid = '';
    for (let i = 0; i <= ticks; i++) {
      const val = minV + (range * i) / ticks;
      const y = yPos(val);
      grid += `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="${gridCol}" stroke-width="1"/>`;
      grid += `<text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="${textCol}" font-size="10.5" font-family="ui-monospace,Consolas,monospace">${fmtNum(val)}</text>`;
    }

    const n = labels.length;
    const step = plotW / Math.max(n, 1);
    const labelEvery = Math.max(1, Math.ceil(n / 12));
    let shapes = '';
    let xLabels = '';

    if (type === 'bar') {
      const barW = Math.max(4, Math.min(48, step * 0.66));
      for (let i = 0; i < n; i++) {
        const cx = padL + step * i + step / 2;
        const y = yPos(values[i]);
        const h = Math.max(1.5, Math.abs(zeroY - y));
        const top = values[i] >= 0 ? y : zeroY;
        const col = PALETTE[0];
        shapes += `<rect x="${(cx - barW / 2).toFixed(1)}" y="${top.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${col}" opacity="0.92" data-tip="${esc(labels[i])}: ${esc(fmtNum(values[i]))}" style="cursor:pointer"/>`;
        if (i % labelEvery === 0) {
          xLabels += `<text x="${cx.toFixed(1)}" y="${H - padB + 18}" text-anchor="middle" fill="${textCol}" font-size="10.5">${esc(shortLabel(labels[i], 11))}</text>`;
        }
      }
    } else if (type === 'line') {
      const pts = labels.map((lbl, i) => {
        const cx = n === 1 ? padL + plotW / 2 : padL + (plotW * i) / (n - 1);
        const cy = yPos(values[i]);
        return { cx, cy, lbl, v: values[i], i };
      });
      const d = pts.map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${p.cx.toFixed(1)} ${p.cy.toFixed(1)}`).join(' ');
      shapes += `<path d="${d}" fill="none" stroke="#38BDF8" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>`;
      pts.forEach((p) => {
        shapes += `<circle cx="${p.cx.toFixed(1)}" cy="${p.cy.toFixed(1)}" r="4.5" fill="#0A84FF" stroke="${isDark ? '#0D1320' : '#FFFFFF'}" stroke-width="1.5" data-tip="${esc(p.lbl)}: ${esc(fmtNum(p.v))}" style="cursor:pointer"/>`;
        if (p.i % labelEvery === 0) {
          xLabels += `<text x="${p.cx.toFixed(1)}" y="${H - padB + 18}" text-anchor="middle" fill="${textCol}" font-size="10.5">${esc(shortLabel(p.lbl, 11))}</text>`;
        }
      });
    } else {
      // scatter
      labels.forEach((lbl, i) => {
        const cx = n === 1 ? padL + plotW / 2 : padL + (plotW * i) / (n - 1);
        const cy = yPos(values[i]);
        shapes += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="6" fill="#0A84FF" opacity="0.82" data-tip="${esc(lbl)}: ${esc(fmtNum(values[i]))}" style="cursor:pointer"/>`;
        if (i % labelEvery === 0) {
          xLabels += `<text x="${cx.toFixed(1)}" y="${H - padB + 18}" text-anchor="middle" fill="${textCol}" font-size="10.5">${esc(shortLabel(lbl, 11))}</text>`;
        }
      });
    }

    return `<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;max-height:320px">${grid}${shapes}${xLabels}</svg>`;
  }

  function renderDonut(labels, values, isDark) {
    // Group identical X labels by summing Y values cleanly (fixes duplicate legend slices!)
    const grouped = new Map();
    labels.forEach((lbl, i) => {
      const k = lbl === null || lbl === undefined ? 'null' : String(lbl);
      const v = Math.max(0, values[i] || 0);
      grouped.set(k, (grouped.get(k) || 0) + v);
    });
    const entries = Array.from(grouped.entries()).sort((a, b) => b[1] - a[1]).slice(0, 8);
    const total = entries.reduce((acc, [, v]) => acc + v, 0) || 1;

    const W = 760, H = 280;
    const cx = 250, cy = 140, R = 96, r = 52;
    const textCol = isDark ? '#CBD5E1' : '#334155';
    let angle = -Math.PI / 2;
    let paths = '';
    let legend = '';

    entries.forEach(([lbl, val], idx) => {
      const frac = val / total;
      const col = PALETTE[idx % PALETTE.length];
      if (frac >= 0.999) {
        paths += `<circle cx="${cx}" cy="${cy}" r="${(R + r) / 2}" fill="none" stroke="${col}" stroke-width="${R - r}" data-tip="${esc(lbl)}: ${esc(fmtNum(val))} (100%)"/>`;
      } else if (frac > 0.001) {
        const a1 = angle;
        const a2 = angle + frac * Math.PI * 2;
        const large = frac > 0.5 ? 1 : 0;
        const x1o = cx + R * Math.cos(a1), y1o = cy + R * Math.sin(a1);
        const x2o = cx + R * Math.cos(a2), y2o = cy + R * Math.sin(a2);
        const x1i = cx + r * Math.cos(a2), y1i = cy + r * Math.sin(a2);
        const x2i = cx + r * Math.cos(a1), y2i = cy + r * Math.sin(a1);
        const d = `M ${x1o.toFixed(2)} ${y1o.toFixed(2)} A ${R} ${R} 0 ${large} 1 ${x2o.toFixed(2)} ${y2o.toFixed(2)} L ${x1i.toFixed(2)} ${y1i.toFixed(2)} A ${r} ${r} 0 ${large} 0 ${x2i.toFixed(2)} ${y2i.toFixed(2)} Z`;
        paths += `<path d="${d}" fill="${col}" data-tip="${esc(lbl)}: ${esc(fmtNum(val))} (${(frac * 100).toFixed(1)}%)" style="cursor:pointer"/>`;
        angle = a2;
      }

      const ly = 54 + idx * 24;
      legend += `<rect x="400" y="${ly}" width="12" height="12" rx="3" fill="${col}"/>`;
      legend += `<text x="420" y="${ly + 10}" fill="${textCol}" font-size="12" font-family="ui-monospace,Consolas,monospace">${esc(shortLabel(lbl, 22))} — ${(frac * 100).toFixed(1)}%</text>`;
    });

    return `<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;max-height:300px">${paths}${legend}</svg>`;
  }

  window.DQCharts = {
    render(container, { type, rows, xCol, yCol, isDark }) {
      const slice = rows.slice(0, 100);
      const labels = slice.map((r) => r[xCol]);
      const values = slice.map((r) => {
        const n = Number(r[yCol]);
        return Number.isFinite(n) ? n : 0;
      });
      container.innerHTML =
        type === 'pie'
          ? renderDonut(labels, values, isDark)
          : renderCartesian(type, labels, values, isDark);
      attachTooltips(container);
    },
  };
})();
