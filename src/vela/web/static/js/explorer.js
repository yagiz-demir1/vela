// Sektör gezgini (G-380, 11.12; görünüm G-1910): Piyasa bakışı → Sektör gezgini. Ülke → endeks → sektör → şirket.
// Veri sunucudan bir kez gelir (`/api/explorer`, sembol listesinden; ağ yok). Seçim `vela.gezgin`'de saklanır.
// Endeks süzgeçtir: basınca sektörler o endeksin şirketleriyle sayılır, yeniden basınca hepsi döner. Alt endeks (BIST 30)
// üst endeksinin (BIST 100) hemen ardındadır. Sektörde her şirket bir noktadır; rengi, içinde olduğu en dar endekstir.
// Sektöre basınca şirketleri altında kayarak açılır; arama ve "Şirketler" bütün şirketleri düz listede gösterir.

import { fetchExplorer } from './api.js';
import { $, element, span, svgNode } from './dom.js';
import { flag } from './flags.js';
import { displayCode } from './lists.js';
import { bindPageButton, showPage } from './pages.js';
import { calm } from './report-window.js';
import { slide } from './row-summary.js';

const KEY = 'vela.gezgin';
const FLAGS = { uk: 'gb' }; // bayrak dosyasının adı ülke anahtarından farklıysa
const COLOURS = ['--suren', '--enflasyon', '--secim', '--yukari', '--uyari-yazi'];
let openSymbol = () => {};
let tree = null;
let loading = null;
let country = null; // seçili ülke
let shown = []; // seçili ülkenin üyeli endeksleri, ekrandaki sırayla
let narrow = []; // aynı endeksler, dardan genişe
const choice = { country: 'tr', index: '', sector: '', view: 'sektor', query: '' };

function save() {
  const { country: key, index, sector, view } = choice;
  try { localStorage.setItem(KEY, JSON.stringify({ country: key, index, sector, view })); } catch { /* saklama kapalı */ }
}

function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || '{}');
    for (const name of ['country', 'index', 'sector', 'view']) {
      if (typeof saved[name] === 'string') choice[name] = saved[name];
    }
  } catch { /* bozuk kayıt: varsayılan */ }
}

/** Ülkeyi seçer: endeksler üst endeks ve hemen ardında alt endeksleri sırasıyla. */
function useCountry(key) {
  country = tree.countries.find((item) => item.key === key) ?? tree.countries[0];
  choice.country = country.key;
  const members = country.indices.filter((index) => index.count > 0);
  shown = [];
  const place = (index) => {
    shown.push(index);
    members.filter((other) => other.parent === index.key).forEach(place);
  };
  members.filter((index) => !index.parent).forEach(place);
  narrow = [...shown].sort((a, b) => a.count - b.count || Number(Boolean(b.parent)) - Number(Boolean(a.parent)));
  if (!shown.some((index) => index.key === choice.index)) choice.index = '';
}

/** Seçili endeksin (boşsa ülkenin bütün) şirketleri. */
const indexCompanies = () => (choice.index
  ? country.companies.filter((c) => c.indices.includes(choice.index)) : country.companies);

/** Sektörler ve şirketleri: şirket sayısına göre çoktan aza, eşitse ada göre. */
function sectorCompanies() {
  const sectors = new Map();
  for (const company of indexCompanies()) {
    if (!sectors.has(company.sector)) sectors.set(company.sector, []);
    sectors.get(company.sector).push(company);
  }
  return [...sectors].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0], 'tr'));
}

function openChart(symbol) {
  showPage(null);
  openSymbol(symbol);
}

function button(className, onClick, data = {}) {
  const node = element('button', className);
  node.type = 'button';
  Object.assign(node.dataset, data);
  node.addEventListener('click', onClick);
  return node;
}

/** Endeksin renkli noktası; endeks yoksa içi boş. */
function dot(index, className = '') {
  const node = element('i', `${className}${index ? '' : ' bos'}`.trim());
  if (index) node.style.setProperty('--renk', `var(${COLOURS[shown.indexOf(index) % COLOURS.length]})`);
  return node;
}

function chartIcon() {
  const svg = svgNode('svg', { viewBox: '0 0 16 16', 'aria-hidden': 'true' });
  svg.append(svgNode('path', { d: 'M2 2v12h12M4.5 10.5l3-3.5 2.5 2L14 4.5' }));
  return svg;
}

function chartButton(symbol, name, className = 'gezgin-grafik') {
  const node = button(className, () => openChart(symbol), { sembol: symbol });
  node.title = `${name} grafiğini aç`;
  node.append(chartIcon());
  return node;
}

function renderCountries() {
  $('gezgin-ulkeler').replaceChildren(...tree.countries.map((item) => {
    const node = button('', () => {
      if (item.key === country.key) return;
      Object.assign(choice, { index: '', sector: '', query: '' });
      $('gezgin-ara').value = ''; // başka ülkede eski arama boş liste göstermesin
      useCountry(item.key);
      render();
      $('gezgin-ulkeler').querySelector('[aria-pressed="true"]').focus();
    }, { ulke: item.key });
    node.setAttribute('aria-pressed', String(item === country));
    const name = span('gezgin-ulke');
    name.append(flag(FLAGS[item.key] ?? item.key), span('', item.name));
    const count = span('gezgin-sayi');
    count.append(element('strong', '', String(item.count)), element('small', '', 'şirket'));
    node.append(name, count);
    return node;
  }));
}

/** Üyeli endeksler süzgeçtir; üye listesi olmayanlar (Dow Jones…) çizginin ardında, sadece grafik açar. */
function renderIndices() {
  const filters = shown.map((index) => {
    const box = span(`gezgin-endeks${index.parent ? ' alt' : ''}`);
    const node = button('secenek', () => {
      choice.index = choice.index === index.key ? '' : index.key;
      render();
      $('gezgin-endeksler').querySelector(`[data-endeks="${CSS.escape(index.key)}"]`).focus();
    }, { endeks: index.key });
    node.setAttribute('aria-pressed', String(index.key === choice.index));
    node.append(dot(index, 'tur-noktasi'), span('', index.name), span('sayi', String(index.count)));
    box.append(node);
    if (index.symbol) box.append(chartButton(index.symbol, index.name));
    return box;
  });
  const charts = country.indices.filter((index) => index.count === 0).map((index) => {
    const node = chartButton(index.symbol, index.name, 'secenek gezgin-yalniz-grafik');
    node.append(span('', index.name.replace(/ \(.*\)$/, ''))); // ayraç içi açıklama ipucunda
    return node;
  });
  $('gezgin-endeksler').replaceChildren(...filters, ...(charts.length ? [span('dikey-cizgi'), ...charts] : []));
}

function companyRow(company, withSector = false) {
  const node = button('gezgin-sirket', () => openChart(company.symbol), { sembol: company.symbol });
  const code = element('b', '', displayCode(company.symbol));
  const name = span('', company.name);
  for (const part of [code, name]) part.translate = false; // kod ve şirket adı çevrilmez
  name.title = company.name;
  const own = narrow.filter((index) => company.indices.includes(index.key));
  const marks = span('gezgin-uyelik');
  marks.title = own.map((index) => index.name).join(', ');
  marks.append(...(own.length ? own : [null]).map((index) => dot(index, 'tur-noktasi')));
  node.append(code, name, ...(withSector ? [span('soluk', company.sector)] : []), marks);
  return node;
}

/** Sektörün altında açılan şirketler. */
function openCompanies(row, companies) {
  const box = element('div', 'gezgin-sirketleri');
  box.append(...companies.map((company) => companyRow(company)));
  row.classList.add('acik');
  row.firstChild.setAttribute('aria-expanded', 'true');
  row.after(box);
  return box;
}

function closeCompanies() {
  const row = $('gezgin-sektorler').querySelector('.gezgin-sektor.acik');
  if (!row) return;
  const box = row.nextSibling;
  row.classList.remove('acik');
  row.firstChild.setAttribute('aria-expanded', 'false');
  if (calm()) { box.remove(); return; }
  box.inert = true;
  slide(box, true).then(() => box.remove());
}

function renderSectors(sectors) {
  $('gezgin-sektorler').replaceChildren();
  for (const [sector, companies] of sectors) {
    const row = element('div', 'gezgin-sektor');
    const node = button('', () => {
      const closing = choice.sector === sector;
      closeCompanies();
      choice.sector = closing ? '' : sector;
      save();
      if (closing) return;
      const box = openCompanies(row, companies);
      if (!calm()) slide(box, false);
    }, { sektor: sector });
    node.setAttribute('aria-expanded', 'false');
    const name = span('ad', sector);
    name.title = sector;
    const strip = span('gezgin-serit');
    const rank = (company) => { // en dar endeksin sırası; hiçbirinde değilse en sonda
      const place = narrow.findIndex((index) => company.indices.includes(index.key));
      return place < 0 ? narrow.length : place;
    };
    strip.append(...companies.map(rank).sort((a, b) => a - b).map((place) => dot(narrow[place])));
    node.append(name, span('sayi', String(companies.length)), strip);
    row.append(node);
    if (country.sector_indices[sector]) row.append(chartButton(country.sector_indices[sector], sector));
    $('gezgin-sektorler').append(row);
    if (sector === choice.sector) openCompanies(row, companies);
  }
}

/** Sektörler ya da düz şirket listesi. Arama yazılıysa her iki görünümde de düz liste. */
function renderBody() {
  const query = choice.query.trim().toLocaleLowerCase('tr');
  const flat = Boolean(query) || choice.view === 'sirket';
  const companies = indexCompanies().filter((c) => !query || c.symbol.toLocaleLowerCase('tr').includes(query)
    || c.name.toLocaleLowerCase('tr').includes(query));
  const sectors = sectorCompanies();
  if (!sectors.some(([sector]) => sector === choice.sector)) choice.sector = '';
  for (const [id, count, on] of [['gezgin-sektor-gorunumu', sectors.length, !flat],
                                 ['gezgin-sirket-gorunumu', companies.length, flat]]) {
    $(id).querySelector('.sayi').textContent = String(count);
    $(id).setAttribute('aria-pressed', String(on));
  }
  $('gezgin-sektorler').hidden = flat;
  $('gezgin-sirketler').hidden = !flat;
  if (!flat) renderSectors(sectors);
  else {
    $('gezgin-sirketler').replaceChildren(...(companies.length ? companies.map((company) => companyRow(company, true))
      : [element('p', 'soluk-not', 'Bu seçimde şirket yok.')]));
  }
  save();
}

function render() {
  renderCountries();
  renderIndices();
  renderBody();
}

function showView(view) {
  Object.assign(choice, { view, query: '' });
  $('gezgin-ara').value = '';
  if (tree) renderBody();
}

async function load() {
  if (tree) return;
  loading ??= fetchExplorer().then((data) => { tree = data; }).finally(() => { loading = null; });
  try {
    await loading;
  } catch (error) {
    $('gezgin-durum').textContent = 'Gezgin yüklenemedi: ' + error.message;
    return;
  }
  $('gezgin-durum').textContent = '';
  useCountry(choice.country);
  render();
}

export function setupExplorerPage({ onOpenSymbol } = {}) {
  openSymbol = onOpenSymbol ?? (() => {});
  restore();
  $('gezgin-ara').addEventListener('input', (event) => {
    choice.query = event.target.value;
    if (tree) renderBody();
  });
  $('gezgin-sektor-gorunumu').addEventListener('click', () => showView('sektor'));
  $('gezgin-sirket-gorunumu').addEventListener('click', () => showView('sirket'));
  bindPageButton('gezgin', load);
}
