const NX_CHART_I18N = {
  nl: { title: 'Jaaroverzicht laadkosten', cost: 'Kost (€)', energy: 'Energie (kWh)', no_data: 'Geen data beschikbaar.', choose_sensors: 'Kies minstens één year_cost sensor in de editor.', sensors_label: 'Year cost sensoren', add_sensor: 'Sensor toevoegen', remove: 'Verwijder', title_label: 'Titel (optioneel)' },
  en: { title: 'Year charging overview', cost: 'Cost (€)', energy: 'Energy (kWh)', no_data: 'No data available.', choose_sensors: 'Choose at least one year_cost sensor in the editor.', sensors_label: 'Year cost sensors', add_sensor: 'Add sensor', remove: 'Remove', title_label: 'Title (optional)' },
  de: { title: 'Jahresübersicht Laden', cost: 'Kosten (€)', energy: 'Energie (kWh)', no_data: 'Keine Daten verfügbar.', choose_sensors: 'Mindestens einen year_cost Sensor im Editor auswählen.', sensors_label: 'Year cost Sensoren', add_sensor: 'Sensor hinzufügen', remove: 'Entfernen', title_label: 'Titel (optional)' },
  fr: { title: 'Aperçu annuel de charge', cost: 'Coût (€)', energy: 'Énergie (kWh)', no_data: 'Aucune donnée disponible.', choose_sensors: 'Choisissez au moins un capteur year_cost dans l\'éditeur.', sensors_label: 'Capteurs year cost', add_sensor: 'Ajouter capteur', remove: 'Supprimer', title_label: 'Titre (optionnel)' },
};

function _nxt(hass, key) {
  const lang = (hass?.locale?.language || 'en').slice(0, 2).toLowerCase();
  return (NX_CHART_I18N[lang] || NX_CHART_I18N.en)[key] || NX_CHART_I18N.en[key] || key;
}

// Colors per device (cycles if more than defined)
const DEVICE_COLORS = [
  'var(--primary-color)',
  'var(--accent-color, #ff9800)',
  'var(--success-color, #4caf50)',
  'var(--warning-color, #e0956a)',
  'var(--info-color, #2196f3)',
];

const NX_CHART_STYLES = `
  ha-card { background: var(--card-background-color); color: var(--primary-text-color); border-radius: var(--ha-card-border-radius, 12px); overflow: hidden; }
  .card-header { padding: 14px 16px 0; font-size: 1em; font-weight: 700; display: flex; align-items: center; justify-content: space-between; }
  .chart-wrap { padding: 12px 16px 16px; }
  .nav-row { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
  .nav-btns { display: flex; align-items: center; gap: 4px; }
  .year-label { font-size: 0.9em; font-weight: 700; }
  .mode-btns { display: flex; gap: 4px; align-items: center; }
  .mode-btn { font-size: 0.7em; padding: 2px 8px; border-radius: 4px; border: 1px solid var(--divider-color); cursor: pointer; background: var(--card-background-color); color: var(--primary-text-color); }
  .mode-btn.active { background: var(--primary-color); color: #fff; border-color: var(--primary-color); }
  .total-label { font-size: 0.75em; font-weight: 700; }
  .bars { display: flex; gap: 2px; align-items: flex-end; padding: 0 2px; }
  .bar-col { display: flex; flex-direction: column; align-items: center; flex: 1; gap: 2px; }
  .bar-val { font-size: 0.6em; color: var(--secondary-text-color); min-height: 1em; }
  .bar-stack { width: 100%; height: 60px; display: flex; flex-direction: column; justify-content: flex-end; }
  .bar-seg { width: 100%; border-radius: 0; transition: height 0.3s; }
  .bar-seg:first-child { border-radius: 3px 3px 0 0; }
  .bar-month { font-size: 0.6em; color: var(--secondary-text-color); margin-top: 2px; }
  .legend { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; padding: 0 2px; }
  .legend-item { display: flex; align-items: center; gap: 4px; font-size: 0.72em; color: var(--secondary-text-color); }
  .legend-dot { width: 10px; height: 10px; border-radius: 50%; flex-shrink: 0; }
  .nav-btn { background: none; border: none; cursor: pointer; padding: 2px; color: var(--primary-text-color); }
  .nav-btn:disabled { opacity: 0.3; cursor: default; }
`;

class NexxtmoveYearChartCard extends HTMLElement {
  constructor() {
    super();
    this._yearChartIndex = 0;
    this._mode = 'cost';
  }

  set hass(hass) {
    const old = this._hass;
    this._hass = hass;
    if (!old || this._hasChanged(old, hass)) this._render();
  }

  setConfig(config) {
    this._config = config;
    this._render();
  }

  _hasChanged(old, hass) {
    const sensors = this._config?.sensors || [];
    return sensors.some(s => s && old.states[s] !== hass.states[s]);
  }

  // Collect all years across all sensors, sorted desc
  _allYears() {
    const sensors = this._config?.sensors || [];
    const yearSet = new Set();
    for (const s of sensors) {
      const yearly = this._hass?.states[s]?.attributes?.yearly || [];
      yearly.forEach(r => r.year && yearSet.add(r.year));
    }
    return [...yearSet].sort().reverse();
  }

  _render() {
    if (!this._hass || !this._config) return;
    const t = k => _nxt(this._hass, k);
    const sensors = this._config?.sensors?.filter(Boolean) || [];
    const title = this._config?.title || t('title');

    if (!sensors.length) {
      this.innerHTML = `<ha-card><style>${NX_CHART_STYLES}</style><div class="chart-wrap" style="color:var(--secondary-text-color);font-size:0.85em;">${t('choose_sensors')}</div></ha-card>`;
      return;
    }

    const allYears = this._allYears();
    if (!allYears.length) {
      this.innerHTML = `<ha-card><style>${NX_CHART_STYLES}</style><div class="chart-wrap" style="color:var(--secondary-text-color);font-size:0.85em;">${t('no_data')}</div></ha-card>`;
      return;
    }

    const idx = Math.min(Math.max(this._yearChartIndex, 0), allYears.length - 1);
    const year = allYears[idx];
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const mode = this._mode;

    // Build per-device monthly data for selected year
    const deviceData = sensors.map((s, i) => {
      const state = this._hass.states[s];
      const name = state?.attributes?.friendly_name?.replace(/ year cost$/i, '') || s;
      const monthlyByYear = state?.attributes?.monthly_by_year || {};
      const records = (monthlyByYear[year] || []).filter(r => r.month?.startsWith(year));
      const color = DEVICE_COLORS[i % DEVICE_COLORS.length];
      return { name, records, color };
    });

    // Per month, sum values per device
    const monthValues = months.map((_, mi) => {
      const m = `${year}-${String(mi + 1).padStart(2, '0')}`;
      return deviceData.map(d => {
        const rec = d.records.find(r => r.month === m);
        if (!rec) return 0;
        return mode === 'cost'
          ? (rec.home || 0) + (rec.work || 0) + (rec.payment || 0) + (rec.guest || 0) + (rec.mur || 0)
          : (rec.energy_kwh || 0);
      });
    });

    const maxVal = Math.max(...monthValues.map(vs => vs.reduce((a, b) => a + b, 0)), 0.01);
    const unit = mode === 'cost' ? '€' : 'kWh';
    const total = monthValues.reduce((s, vs) => s + vs.reduce((a, b) => a + b, 0), 0);

    const bars = monthValues.map((vs, mi) => {
      const total = vs.reduce((a, b) => a + b, 0);
      const stackH = Math.round((total / maxVal) * 60);
      const isCurrentMonth = year === new Date().getFullYear().toString() && mi === new Date().getMonth();
      const segs = deviceData.map((d, di) => {
        const h = total > 0 ? Math.round((vs[di] / maxVal) * 60) : 0;
        if (!h) return '';
        const opacity = isCurrentMonth ? '1' : '0.55';
        return `<div class="bar-seg" style="height:${h}px;background:${d.color};opacity:${opacity};"></div>`;
      }).join('');
      return `<div class="bar-col">
        <div class="bar-val">${total > 0 ? total.toFixed(0) : ''}</div>
        <div class="bar-stack">${segs}</div>
        <div class="bar-month">${months[mi]}</div>
      </div>`;
    }).join('');

    const legend = deviceData.map(d =>
      `<div class="legend-item"><div class="legend-dot" style="background:${d.color};"></div>${d.name}</div>`
    ).join('');

    this.innerHTML = `<ha-card>
      <style>${NX_CHART_STYLES}</style>
      <div class="card-header">${title}</div>
      <div class="chart-wrap">
        <div class="nav-row">
          <div class="nav-btns">
            <button id="year-prev" class="nav-btn" ${idx >= allYears.length - 1 ? 'disabled' : ''}><ha-icon icon="mdi:chevron-left" style="--mdc-icon-size:18px;"></ha-icon></button>
            <span class="year-label">${year}</span>
            <button id="year-next" class="nav-btn" ${idx <= 0 ? 'disabled' : ''}><ha-icon icon="mdi:chevron-right" style="--mdc-icon-size:18px;"></ha-icon></button>
          </div>
          <div class="mode-btns">
            <button id="mode-cost" class="mode-btn ${mode === 'cost' ? 'active' : ''}">€</button>
            <button id="mode-energy" class="mode-btn ${mode === 'energy' ? 'active' : ''}">kWh</button>
            <span class="total-label">${total.toFixed(mode === 'cost' ? 2 : 1)} ${unit}</span>
          </div>
        </div>
        <div class="bars">${bars}</div>
        ${deviceData.length > 1 ? `<div class="legend">${legend}</div>` : ''}
      </div>
    </ha-card>`;

    this.querySelector('#year-prev')?.addEventListener('click', e => {
      e.stopPropagation();
      this._yearChartIndex = Math.min(idx + 1, allYears.length - 1);
      this._render();
    });
    this.querySelector('#year-next')?.addEventListener('click', e => {
      e.stopPropagation();
      this._yearChartIndex = Math.max(idx - 1, 0);
      this._render();
    });
    this.querySelector('#mode-cost')?.addEventListener('click', e => { e.stopPropagation(); this._mode = 'cost'; this._render(); });
    this.querySelector('#mode-energy')?.addEventListener('click', e => { e.stopPropagation(); this._mode = 'energy'; this._render(); });
  }

  getCardSize() { return 4; }
  static getConfigElement() { return document.createElement('nexxtmove-year-chart-card-editor'); }
  static getStubConfig(hass) {
    const sensors = Object.keys(hass.states).filter(e => e.endsWith('_year_cost'));
    return { sensors };
  }
}

const NEXXTMOVE_YEAR_CHART_CARD_VERSION = 'v1.3.2';
customElements.define('nexxtmove-year-chart-card', NexxtmoveYearChartCard);
console.info(`%c NEXXTMOVE-YEAR-CHART-CARD %c ${NEXXTMOVE_YEAR_CHART_CARD_VERSION} `, 'color:#fff;background:#1976d2;font-weight:700;', 'color:#1976d2;background:#e3f2fd;font-weight:700;');
console.info('%c NEXXTMOVE-YEAR-CHART-CARD %c v1.3.2 ', 'color:#fff;background:#1976d2;font-weight:700;', 'color:#1976d2;background:#e3f2fd;font-weight:700;');

class NexxtmoveYearChartCardEditor extends HTMLElement {
  set hass(hass) { this._hass = hass; this._tryRender(); }
  setConfig(config) { this._config = { ...config, sensors: [...(config.sensors || [])] }; this._tryRender(); }
  _tryRender() { if (!this._hass || !this._config) return; this._render(); }
  _fire() { this.dispatchEvent(new CustomEvent('config-changed', { detail: { config: this._config }, bubbles: true, composed: true })); }

  _availableSensors() {
    return Object.keys(this._hass.states).filter(e => e.endsWith('_year_cost')).sort();
  }

  _render() {
    const t = k => _nxt(this._hass, k);
    const sensors = this._config.sensors || [];
    const available = this._availableSensors();

    this.innerHTML = `
      <style>
        .editor { padding: 16px; display: flex; flex-direction: column; gap: 12px; }
        label { font-size: 0.85em; color: var(--secondary-text-color); margin-bottom: 2px; display: block; }
        select, input { width: 100%; padding: 8px 10px; border-radius: 6px; border: 1px solid var(--divider-color); background: var(--card-background-color); color: var(--primary-text-color); font-size: 0.95em; box-sizing: border-box; }
        .sensor-row { display: flex; gap: 6px; align-items: center; }
        .sensor-row select { flex: 1; }
        .rm-btn { background: none; border: 1px solid var(--divider-color); border-radius: 6px; padding: 6px 10px; cursor: pointer; color: var(--error-color, #e05c6a); font-size: 0.85em; white-space: nowrap; }
        .add-btn { background: var(--primary-color); color: #fff; border: none; border-radius: 6px; padding: 8px 14px; cursor: pointer; font-size: 0.85em; }
      </style>
      <div class="editor">
        <div>
          <label>${t('title_label')}</label>
          <input id="title" type="text" value="${this._config.title || ''}" placeholder="${t('title')}" />
        </div>
        <div>
          <label>${t('sensors_label')}</label>
          ${sensors.map((s, i) => `
            <div class="sensor-row" style="margin-bottom:6px;">
              <select data-idx="${i}">
                ${available.map(a => `<option value="${a}" ${a === s ? 'selected' : ''}>${a}</option>`).join('')}
              </select>
              <button class="rm-btn" data-rm="${i}">${t('remove')}</button>
            </div>`).join('')}
          <button class="add-btn" id="add-sensor">+ ${t('add_sensor')}</button>
        </div>
      </div>`;

    this.querySelector('#title').addEventListener('input', e => { this._config = { ...this._config, title: e.target.value }; this._fire(); });
    this.querySelectorAll('select[data-idx]').forEach(sel => {
      sel.addEventListener('change', e => {
        const i = parseInt(e.target.dataset.idx);
        this._config.sensors[i] = e.target.value;
        this._fire();
      });
    });
    this.querySelectorAll('.rm-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const i = parseInt(btn.dataset.rm);
        this._config.sensors.splice(i, 1);
        this._fire();
        this._render();
      });
    });
    this.querySelector('#add-sensor').addEventListener('click', () => {
      const next = available.find(a => !this._config.sensors.includes(a)) || available[0] || '';
      this._config.sensors.push(next);
      this._fire();
      this._render();
    });
  }
}

customElements.define('nexxtmove-year-chart-card-editor', NexxtmoveYearChartCardEditor);

window.customCards = window.customCards || [];
if (!window.customCards.find(c => c.type === 'nexxtmove-year-chart-card')) {
  window.customCards.push({ type: 'nexxtmove-year-chart-card', name: 'Nexxtmove Year Chart', description: 'Combined yearly charging cost/energy chart across multiple devices.' });
}
