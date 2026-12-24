// Sektör gezgini (G-380, 11.12): Piyasa bakışı → Sektör gezgini. Ülke → endeks/sektör → şirket.
// Veri sunucudan bir kez gelir (`/api/explorer`, sembol listesinden; ağ yok). Seçim `vela.gezgin`'de saklanır.
// Endeks seçilince sektörler o endeksin şirketleriyle sayılır; alt endeks (BIST 30) üst endeksin (BIST 100) altında
// içeride durur. Satıra tıklayınca şirketin, "Grafik" düğmesine basınca endeksin grafiği açılır.

import { fetchExplorer } from './api.js';
import { $, element, span } from './dom.js';
import { bindPageButton, showPage } from './pages.js';

const KEY = 'vela.gezgin';
let openSymbol = () => {};
let tree = null;
let loading = null;
const choice = { country: 'tr', index: '', sector: '', query: '' };

function save() {
  const { country, index, sector } = choice;
  try { localStorage.setItem(KEY, JSON.stringify({ country, index, sector })); } catch { /* saklama kapalı */ }
}

function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || '{}');
    for (const name of ['country', 'index', 'sector']) {
      if (typeof saved[name] === 'string') choice[name] = saved[name];
    }
  } catch { /* bozuk kayıt: varsayılan */ }
}

const currentCountry = () => tree.countries.find((item) => item.key === choice.country) ?? tree.countries[0];

/** Seçili endeksin (boşsa ülkenin bütün) şirketleri. */
function indexCompanies(country) {
  return choice.index ? country.companies.filter((c) => c.indices.includes(choice.index)) : country.companies;
}

/** Sektörler: şirket sayısına göre çoktan aza, eşitse ada göre. */
function sectorCounts(companies) {
  const counts = new Map();
  for (const company of companies) counts.set(company.sector, (counts.get(company.sector) ?? 0) + 1);
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'tr'));
}

function openChart(symbol) {
  showPage(null);
  openSymbol(symbol);
}

function chartButton(symbol) {
  const button = element('button', 'gezgin-grafik', 'Grafik');
  button.type = 'button';
  button.title = `${symbol} grafiğini aç`;
  button.dataset.sembol = symbol;
  button.addEventListener('click', (event) => {
    event.stopPropagation();
    openChart(symbol);
  });
  return button;
}

/** Listedeki seçilebilir satır: ad, sayı ve (varsa) grafik düğmesi. */
function item({ label, count, selected, onClick, symbol, className = '', data = {} }) {
  const row = element('div', `gezgin-satir ${className}`.trim());
  row.setAttribute('role', 'option');
  row.setAttribute('aria-selected', String(Boolean(selected)));
  row.tabIndex = 0;
  Object.assign(row.dataset, data);
  row.append(span('ad', label));
  if (count !== undefined) row.append(span('sayi', String(count)));
  if (symbol) row.append(chartButton(symbol));
  row.addEventListener('click', onClick);
  row.addEventListener('keydown', (event) => {
    if (event.target !== row) return; // içindeki "Grafik" düğmesi kendi tuşunu işler
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onClick();
    }
  });
  return row;
}

function renderCountries() {
  $('gezgin-ulkeler').replaceChildren(...tree.countries.map((country) => item({
    label: country.name, count: country.count, selected: country.key === choice.country,
    data: { ulke: country.key },
    onClick: () => {
      if (country.key === choice.country) return;
      Object.assign(choice, { country: country.key, index: '', sector: '', query: '' });
      $('gezgin-ara').value = ''; // başka ülkede eski arama boş liste göstermesin
      render();
    },
  })));
}

/** Endeksler: önce "Hepsi", sonra üst endeksler ve hemen altlarında alt endeksleri; en sonda sadece grafik olanlar. */
function renderIndices(country) {
  const members = country.indices.filter((index) => index.count > 0);
  const chartOnly = country.indices.filter((index) => index.count === 0);
  const ordered = [];
  const place = (index, depth) => {
    ordered.push([index, depth]);
    for (const child of members.filter((other) => other.parent === index.key)) place(child, depth + 1);
  };
  for (const top of members.filter((index) => !index.parent)) place(top, 0);
  const select = (key) => () => {
    choice.index = key;
    const sectors = new Set(indexCompanies(country).map((c) => c.sector));
    if (!sectors.has(choice.sector)) choice.sector = '';
    render();
  };
  $('gezgin-endeksler').replaceChildren(
    item({ label: 'Hepsi', count: country.count, selected: !choice.index, onClick: select(''), data: { endeks: '' } }),
    ...ordered.map(([index, depth]) => item({
      label: index.name, count: index.count, selected: index.key === choice.index, symbol: index.symbol,
      className: depth ? `alt alt-${Math.min(depth, 3)}` : '', data: { endeks: index.key }, onClick: select(index.key),
    })),
    ...chartOnly.map((index) => item({
      label: index.name, symbol: index.symbol, className: 'sadece-grafik', data: { endeks: index.key },
      onClick: () => openChart(index.symbol),
    })),
  );
}

function renderSectors(country) {
  const companies = indexCompanies(country);
  const select = (sector) => () => {
    choice.sector = sector;
    render();
  };
  $('gezgin-sektorler').replaceChildren(
    item({ label: 'Hepsi', count: companies.length, selected: !choice.sector, onClick: select(''), data: { sektor: '' } }),
    ...sectorCounts(companies).map(([sector, count]) => item({
      label: sector, count, selected: sector === choice.sector, symbol: country.sector_indices[sector],
      data: { sektor: sector }, onClick: select(sector),
    })),
  );
}

function renderCompanies(country) {
  const names = Object.fromEntries(country.indices.map((index) => [index.key, index.name]));
  const query = choice.query.trim().toLocaleLowerCase('tr');
  const rows = indexCompanies(country)
    .filter((c) => !choice.sector || c.sector === choice.sector)
    .filter((c) => !query || c.symbol.toLocaleLowerCase('tr').includes(query) || c.name.toLocaleLowerCase('tr').includes(query));
  const body = $('gezgin-tablosu').tBodies[0];
  if (!rows.length) {
    const cell = element('td', 'soluk-not', 'Bu seçimde şirket yok.');
    cell.colSpan = 4;
    const row = element('tr');
    row.append(cell);
    body.replaceChildren(row);
  } else {
    body.replaceChildren(...rows.map((company) => {
      const row = element('tr');
      row.dataset.sembol = company.symbol;
      row.title = `${company.symbol} grafiğini aç`;
      row.addEventListener('click', () => openChart(company.symbol));
      const name = element('td', 'ad', company.name);
      name.translate = false; // şirket adı çevrilmez
      row.append(element('td', '', company.symbol), name, element('td', '', company.sector),
                 element('td', 'soluk', company.indices.map((key) => names[key] ?? key).join(', ')));
      return row;
    }));
  }
  const parts = [country.name];
  if (choice.index) parts.push(names[choice.index] ?? choice.index);
  if (choice.sector) parts.push(choice.sector);
  parts.push(`${rows.length} şirket`);
  $('gezgin-ozet').textContent = parts.join(' · ');
}

function render() {
  if (!tree) return;
  const country = currentCountry();
  choice.country = country.key;
  if (choice.index && !country.indices.some((index) => index.key === choice.index && index.count > 0)) choice.index = '';
  if (choice.sector && !indexCompanies(country).some((c) => c.sector === choice.sector)) choice.sector = '';
  save();
  renderCountries();
  renderIndices(country);
  renderSectors(country);
  renderCompanies(country);
}

async function load() {
  if (tree) return;
  loading ??= fetchExplorer().then((data) => { tree = data; }).finally(() => { loading = null; });
  try {
    await loading;
  } catch (error) {
    $('gezgin-ozet').textContent = 'Gezgin yüklenemedi: ' + error.message;
    return;
  }
  render();
}

export function setupExplorerPage({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  restore();
  $('gezgin-geri').addEventListener('click', () => showPage(null));
  $('gezgin-ara').addEventListener('input', (event) => {
    choice.query = event.target.value;
    if (tree) renderCompanies(currentCountry());
  });
  bindPageButton('gezgin', load);
}
