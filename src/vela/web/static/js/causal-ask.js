// Nedensellik → Soru (G-424, Yağız 12.12): tek kutu. Soru sunucuda çözülür (kip + hedef + olay türleri) ve motorla
// ölçülür; bu dosya cevabı sade cümle ve tabloya çevirir. Ekrandaki her sayı sunucunun ölçümüdür.

import { askCausal, fetchCausalColumns } from './api.js';
import { $, element } from './dom.js';
import { locale, t } from './i18n.js';

const NEWS_KEY = 'vela.nedensellik.haber'; // "Güncel haberleri de ara": varsayılan kapalı, seçim saklanır
const SOURCE_KEY = 'vela.nedensellik.haberKaynagi'; // G-477: "rss" (varsayılan) ya da "google"
const MODE = { olay: 'Olay etkisi', hisse: 'Hisse görünümü', durum: 'Güncel durum' };
const VERDICT = {
  yukari: ['Yükselme sıklığı artıyor', 'tamam'], asagi: ['Yükselme sıklığı azalıyor', 'uyari'],
  'fark yok': ['Belirgin fark yok', 'bilgi'], yetersiz: ['Ölçülemedi', 'bilgi'],
};
// G-471: olaydan sonra "büyük hareket" sıklığı (yönden bağımsız ikinci ölçü).
const SIZE = {
  buyuk: ['Büyük hareket olağandan sık', 'uyari'], kucuk: ['Büyük hareket olağandan seyrek', 'bilgi'],
  'fark yok': ['Büyüklükte belirgin fark yok', 'bilgi'], yetersiz: ['Büyüklük ölçülemedi', 'bilgi'],
};
const SEARCH = {
  'kapalı': 'Haber araması kapalı: sadece ölçülen olaylar kullanıldı. Haberleri de taramak için "Güncel haberleri de ara" kutusunu işaretle.',
  'önbellek': 'Son 24 saatte bu hedef için arama yapılmıştı; o sonuç kullanıldı (yeni arama sayılmadı).',
  'kaynaksız': 'Arama kaynak döndürmedi; haberden çıkarılan satır gösterilmiyor.',
};
let tools = null; // causal.js'in yardımcıları: run, badge, table, dataSpan, pct, num, strong, openChain
let last = null; // son gönderilen soru: "Yeniden ara" aynı soruyu haberleri yeniden arayarak gönderir (G-470)

/** Sunucunun UTC zamanı → kullanıcının yerel saatiyle kısa tarih ve saat (seçili dilin biçiminde). */
export const localTime = (stamp) => new Date(stamp).toLocaleString(locale(), { dateStyle: 'short', timeStyle: 'short' });

const days = (count) => t(`${count} gün`);
const verdictBadge = (verdict) => tools.badge(...(VERDICT[verdict] ?? VERDICT.yetersiz));
const sizeBadge = (verdict) => tools.badge(...(SIZE[verdict] ?? SIZE.yetersiz));
const sized = (item) => ['buyuk', 'kucuk'].includes(item?.size?.verdict); // büyüklükte belirgin fark var mı
const directed = (item) => ['yukari', 'asagi'].includes(item?.verdict); // yönde belirgin fark var mı
// G-472: "sonraki günler" bölümü (pencere olaydan sonraki günün kapanışında başlar) belirgin mi
const later = (item) => directed(item?.after) || sized(item?.after);

function details(title, ...nodes) {
  const box = element('details', 'nd-tek-ayrinti');
  box.append(element('summary', '', title), ...nodes);
  return box;
}

function header(result) {
  const head = element('div', 'nd-tek-baslik');
  const name = element('strong', '', result.label);
  name.translate = false;
  head.append(name, tools.badge(MODE[result.mode], 'bilgi'),
    element('span', 'soluk-not', result.understood.by === 'yz' ? 'Soruyu yapay zeka sınıfladı; sayılar motorun ölçümü.' : 'Soru kural tabanlı çözüldü; sayılar motorun ölçümü.'),
    element('span', 'soluk-not', `Veri: ${result.as_of}`));
  const nodes = [head];
  if (result.understood.note) nodes.push(element('p', 'nd-uyari', result.understood.note));
  if (result.tracked?.total) nodes.push(element('p', 'soluk-not', `${result.tracked.total} belirgin sonuç ileri testte izleniyor (${result.tracked.new} yeni): kayıttan sonraki olaylarla sınanır, durum Gelişmiş → Kayıt bölümünde.`));
  if (result.understood.dropped) nodes.push(element('p', 'soluk-not', `${result.understood.dropped} olay türü ölçülmedi (listede yok ya da en çok üç olay ölçülür).`));
  return nodes;
}

// --- olay ---------------------------------------------------------------------------------------------------------------

function windowTable(windows) {
  return tools.table(['Pencere', 'Örnek sayısı', 'Yükselme sıklığı', 'Olağan günler', 'Medyan getiri', 'Olağan medyan', 'Düzeltilmiş p', 'Hüküm'],
    windows.map((w) => [days(w.days), String(w.n), tools.pct(w.p_up), tools.pct(w.base_rate), tools.pct(w.median_event, 2),
      tools.pct(w.median_base, 2), tools.num(w.p_adjusted ?? w.q_value), verdictBadge(w.verdict)]));
}

function sizeWindowTable(windows) {
  return tools.table(['Pencere', 'Örnek sayısı', 'Büyük hareket sıklığı', 'Olağan günler', 'Medyan mutlak hareket', 'Olağan medyan', 'Düzeltilmiş p', 'Hüküm'],
    windows.map((w) => [days(w.days), String(w.n), tools.pct(w.rate), tools.pct(w.base_rate), tools.pct(w.median_event, 2),
      tools.pct(w.median_base, 2), tools.num(w.p_adjusted ?? w.q_value), sizeBadge(w.verdict)]));
}

// G-472: olay günü ve ertesi gün (ilk tepki) bittikten sonraki günlerin ölçümü; ölçülmediyse bölüm yok.
function afterNodes(after) {
  if (!after?.windows?.length && !after?.magnitude?.length) return [];
  const head = element('div', 'nd-tek-baslik');
  head.append(element('span', 'kucuk-baslik', 'Sonraki günler'));
  const nodes = [head];
  if (directed(after)) {
    head.append(verdictBadge(after.verdict));
    nodes.push(element('p', 'nd-tek-cumle', `İlk tepkiden sonraki ${after.best.days} işlem gününde hedef ${after.best.n} örneğin ${tools.pct(after.best.p_up)} kadarında yükseldi; olağan günlerde bu oran ${tools.pct(after.best.base_rate)}.`));
  }
  if (sized(after)) {
    const size = after.size.best;
    head.append(sizeBadge(after.size.verdict));
    nodes.push(element('p', 'nd-tek-cumle', `İlk tepkiden sonraki ${size.days} işlem gününde hedef ${size.n} örneğin ${tools.pct(size.rate)} kadarında büyük hareket etti; olağan günlerde bu oran ${tools.pct(size.base_rate)}.`));
  }
  if (nodes.length === 1) nodes.push(element('p', 'soluk-not', 'İlk tepkiden sonraki günlerde yönde ya da hareket büyüklüğünde belirgin fark yok.'));
  const box = details('Sonraki günlerin ölçümü (pencere pencere)', windowTable(after.windows), sizeWindowTable(after.magnitude));
  box.classList.add('nd-tek-sonra');
  nodes.push(box);
  return nodes;
}

function effectSentence(effect) {
  if (effect.history === 'yok') return 'Bu olay türü için geçmiş veri yok; ölçülemedi.';
  if (effect.history === 'az') return `Geçmişte sadece ${effect.events} örnek var; 30'dan az örnekle ölçüm yapılmaz.`;
  const best = effect.best;
  if (!best) return 'Hedefin bu olay günlerinde yeterli verisi yok; ölçülemedi.';
  return `Olaydan ${best.days} işlem günü sonra hedef ${best.n} örneğin ${tools.pct(best.p_up)} kadarında olay öncesinin üstündeydi; olağan günlerde bu oran ${tools.pct(best.base_rate)}.`;
}

function effectCard(effect) {
  const card = element('div', 'nd-kart');
  const head = element('div', 'nd-tek-baslik');
  head.append(element('strong', '', effect.title), verdictBadge(effect.verdict));
  const size = effect.size?.best; // G-471: yön yanında hareketin büyüklüğü
  if (size) head.append(sizeBadge(effect.size.verdict));
  card.append(head, element('p', 'nd-tek-cumle', effectSentence(effect)));
  if (effect.lasts > 1) card.append(element('p', 'soluk-not', `Fark ${effect.lasts} işlem günü sonra da görülüyor (pencere olay gününü içerir).`));
  if (size) card.append(element('p', 'nd-tek-cumle', `Olaydan ${size.days} işlem günü sonra hedef ${size.n} örneğin ${tools.pct(size.rate)} kadarında büyük hareket etti (yönüne bakılmadan); olağan günlerde bu oran ${tools.pct(size.base_rate)}.`));
  if (effect.size?.lasts > 1) card.append(element('p', 'soluk-not', `Büyük hareket farkı ${effect.size.lasts} işlem günü sonra da görülüyor (pencere olay gününü içerir).`));
  if (effect.windows.length) card.append(windowTable(effect.windows));
  if (effect.magnitude?.length) card.append(details('Büyük hareket ölçümü (pencere pencere)', sizeWindowTable(effect.magnitude)));
  card.append(...afterNodes(effect.after));
  if (effect.note) card.append(element('p', 'soluk-not', effect.note)); // G-427: geçmiş vekil ölçüden geliyor
  return card;
}

function eventAnswer(result) {
  return [...result.effects.map(effectCard),
    element('p', 'soluk-not', 'Pencereler olaydan önceki kapanıştan başlar, yani olay gününün hareketini içerir. Üç pencere birlikte düzeltilir. Bu bir tepki ölçümüdür, alım satım kuralı değildir.'),
    ...[result.size_note, result.after_note].filter(Boolean).map((note) => element('p', 'soluk-not', note))];
}

// --- hisse --------------------------------------------------------------------------------------------------------------

// G-427: listede geçmişi vekil ölçüden (jeopolitik risk endeksi) gelen tür varsa açıklaması.
const proxyNotes = (view) => (view.proxy_notes ?? []).map((note) => element('p', 'soluk-not', note));

function directTable(entries) {
  return tools.table(['Olay', 'Geçmişteki etki', 'Yükselme sıklığı', 'Olağan günler', 'Örnek sayısı', 'Pencere', 'Kalıcılık'],
    entries.map((entry) => [entry.title, verdictBadge(entry.verdict), tools.pct(entry.best.p_up), tools.pct(entry.best.base_rate),
      String(entry.best.n), days(entry.best.days), entry.lasts ? days(entry.lasts) : '–']));
}

function sizeTable(entries) {
  const node = tools.table(['Olay', 'Büyüklük etkisi', 'Büyük hareket sıklığı', 'Olağan günler', 'Örnek sayısı', 'Pencere', 'Kalıcılık'],
    entries.map((entry) => [entry.title, sizeBadge(entry.size.verdict), tools.pct(entry.size.best.rate), tools.pct(entry.size.best.base_rate),
      String(entry.size.best.n), days(entry.size.best.days), entry.size.lasts ? days(entry.size.lasts) : '–']));
  node.classList.add('nd-tek-buyukluk');
  return node;
}

// G-472: sonraki günlerde belirgin fark yaratan türler; yön ve büyüklük ayrı satır.
function afterTable(entries) {
  const rows = [];
  for (const entry of entries) {
    const after = entry.after;
    if (directed(after)) {
      rows.push([entry.title, 'Yön', verdictBadge(after.verdict), tools.pct(after.best.p_up), tools.pct(after.best.base_rate),
        String(after.best.n), days(after.best.days), after.lasts ? days(after.lasts) : '–']);
    }
    if (sized(after)) {
      rows.push([entry.title, 'Büyüklük', sizeBadge(after.size.verdict), tools.pct(after.size.best.rate), tools.pct(after.size.best.base_rate),
        String(after.size.best.n), days(after.size.best.days), after.size.lasts ? days(after.size.lasts) : '–']);
    }
  }
  const node = tools.table(['Olay', 'Ölçü', 'Sonraki günlerdeki etki', 'Sıklık', 'Olağan günler', 'Örnek sayısı', 'Pencere', 'Kalıcılık'], rows);
  node.classList.add('nd-tek-sonra');
  return node;
}

function nameList(items, withCount = false) {
  const list = element('p', 'soluk-not', items.map((item) => (withCount ? `${t(item.title)} (${item.events})` : t(item.title))).join(' · '));
  list.translate = false; // parçalar tek tek çevrildi
  return list;
}

function causeButton(cause, target) {
  const button = element('button', 'dugme nd-zincir-ara', `Zincir ara: ${cause.title}`);
  button.type = 'button';
  button.title = 'Gelişmiş → Zincir bölümünü bu neden ve hedefle doldurur; "En iyi zinciri bul" ile ara adımlı zincir aranır.';
  button.addEventListener('click', () => tools.openChain(cause, target));
  return button;
}

function stockAnswer(result) {
  const view = result.view;
  const significant = view.direct.filter((entry) => entry.verdict !== 'fark yok');
  const moving = view.direct.filter(sized); // G-471: yönü değil hareketin büyüklüğünü değiştirenler
  const following = view.direct.filter(later); // G-472: olay bilindikten sonraki günlerde fark yaratanlar
  const flat = view.direct.filter((entry) => entry.verdict === 'fark yok' && !sized(entry) && !later(entry));
  const nodes = [element('p', '', `${view.tests} ölçüm birlikte düzeltildi; ${significant.length} olay türünde yönde, ${moving.length} olay türünde hareket büyüklüğünde belirgin fark var.`)];
  if (significant.length) nodes.push(element('span', 'kucuk-baslik', 'Yönü etkileyen olaylar'), directTable(significant));
  if (moving.length) nodes.push(element('span', 'kucuk-baslik', 'Hareketin büyüklüğünü etkileyen olaylar'), sizeTable(moving), element('p', 'soluk-not', view.size_note));
  if (view.tests_after !== undefined) {
    nodes.push(element('span', 'kucuk-baslik', 'Olaydan sonraki günlerde fark yaratan olaylar'),
      element('p', '', `Sonraki günler için ${view.tests_after} ölçüm ayrıca birlikte düzeltildi; ${following.length} olay türünde belirgin fark var.`));
    if (following.length) nodes.push(afterTable(following), element('p', 'soluk-not', view.after_note));
  }
  if (flat.length) nodes.push(details(`Belirgin fark bulunmayan olay türleri (${flat.length})`, nameList(flat)));
  if (view.insufficient.length) nodes.push(details(`Ölçülemeyen olay türleri: 30'dan az örnek (${view.insufficient.length})`, nameList(view.insufficient, true)));
  nodes.push(element('span', 'kucuk-baslik', 'Zincirler'));
  if (view.chains.length) {
    nodes.push(tools.table(['Zincir', 'Kaynak', 'Hüküm'], view.chains.map((chain) => [tools.dataSpan(chain.label ?? chain.path.join(' → ')), chain.source ?? '–', chain.verdict ?? '–'])));
  } else {
    nodes.push(element('p', 'soluk-not', 'Deneme kaydında bu hedefte biten zincir yok.'));
  }
  if (view.suggested_causes.length) {
    const row = element('div', 'nd-satir');
    row.append(...view.suggested_causes.map((cause) => causeButton(cause, result.target)));
    nodes.push(row);
  }
  nodes.push(element('p', 'soluk-not', view.note), ...proxyNotes(view));
  return nodes;
}

// --- durum --------------------------------------------------------------------------------------------------------------

// G-470: haberlerin ne zaman arandığı her cevapta yazar; kayıttan dönen cevapta "Yeniden ara" yeni arama yapar.
// G-477: RSS başlık taraması; arama sınırına sayılmaz, okunamayan kaynaklar adıyla yazılır.
function scanLine(situation) {
  const fresh = situation.search.status === 'ok';
  const line = element('p', 'soluk-not nd-tek-arama', fresh
    ? `Haber başlıkları tarandı: ${situation.scanned} başlık, ${situation.inferred.length} tanesi önemli bulundu.`
    : 'Başlıklar son 3 saat içinde taranmıştı; o sonuç kullanıldı.');
  if (situation.read?.tried) { // G-478: önemli başlıkların sayfası okunur
    line.append(' ', `Önemli başlıkların sayfası okundu: ${situation.read.tried} sayfadan ${situation.read.ok} tanesi okunabildi.`);
  }
  const failed = Object.keys(situation.failed ?? {});
  if (failed.length) {
    const names = element('span', 'nd-tek-okunamayan');
    names.append('Okunamayan kaynaklar:', ' ', tools.dataSpan(`${failed.join(', ')}.`));
    names.title = failed.map((name) => `${name}: ${situation.failed[name]}`).join('\n');
    line.append(' ', names);
  }
  if (situation.searched_at) line.append(' ', 'Tarama zamanı:', ' ', tools.dataSpan(localTime(situation.searched_at)));
  if (!fresh && last) {
    const button = element('button', 'dugme', 'Yeniden tara');
    button.type = 'button';
    button.id = 'nd-tek-yeniden';
    button.title = 'Başlıkları şimdi yeniden okur ve tarar; arama sınırına sayılmaz.';
    button.addEventListener('click', () => send({ ...last, refresh: true }));
    line.append(' ', button);
  }
  return line;
}

function searchLine(situation) {
  const search = situation.search ?? {};
  if (search.status === 'hata') return element('p', 'nd-uyari', `Haber araması yapılamadı: ${search.message}`);
  if (situation.provider === 'rss') return scanLine(situation);
  if (search.status === 'sınır doldu') return element('p', 'nd-uyari', search.message);
  const budget = situation.budget ?? {};
  const line = element('p', 'soluk-not nd-tek-arama', search.status === 'ok'
    ? `Haber araması yapıldı: ${situation.sources.length} kaynak. Bu ay ${budget.used ?? 0} / ${budget.limit ?? 0} arama kullanıldı.`
    : SEARCH[search.status] ?? '');
  if (situation.searched_at) line.append(' ', 'Arama zamanı:', ' ', tools.dataSpan(localTime(situation.searched_at)));
  if (search.status !== 'ok' && situation.searched_at && last) {
    const button = element('button', 'dugme', 'Yeniden ara');
    button.type = 'button';
    button.id = 'nd-tek-yeniden';
    button.title = 'Haberleri şimdi yeniden arar ve kaydı yeniler; aylık arama sınırına sayılır.';
    button.addEventListener('click', () => send({ ...last, refresh: true }));
    line.append(' ', button);
  }
  return line;
}

// G-478: haber satırının dayanağı. Sayfa okunabildiyse özet ve tür sayfa metninden, yoksa sadece başlıktan.
const BASIS_WHY = {
  okunamadi: 'Sayfa okunamadı (engel, ücret duvarı ya da zaman aşımı); özet ve tür sadece başlıktan.',
  metin_yok: 'Sayfada okunabilir metin bulunamadı (ücret duvarı olabilir); özet ve tür sadece başlıktan.',
  site_disi: 'Bağlantı haber kaynağının kendi sitesinde değil, açılmadı; özet ve tür sadece başlıktan.',
  sira_disi: 'Sadece ilk 5 önemli başlığın sayfası okunur; özet ve tür sadece başlıktan.',
  teyit_yok: 'Sayfa okundu ama model geçerli bir cevap vermedi; özet ve tür sadece başlıktan.',
};

function basisMark(row) {
  if (!row.basis) return null;
  const read = row.basis === 'sayfa';
  const mark = element('span', `soluk-not nd-tek-dayanak${read ? ' okundu' : ''}`, read ? 'sayfa okundu' : 'sadece başlık');
  mark.dataset.dayanak = row.basis;
  mark.title = read ? 'Özet ve olay türü haberin sayfa metninden kesinleştirildi; metin saklanmaz.' : (BASIS_WHY[row.basis_why] ?? '');
  if (!read && row.basis_error) mark.dataset.hata = row.basis_error;
  return mark;
}

function originCell(row) {
  if (!row.inferred) return tools.badge('Ölçüldü', 'tamam');
  const cell = element('span');
  cell.append(tools.badge('YZ çıkarımı', 'uyari'));
  const address = [row.url, row.source].find((value) => value && /^https?:\/\//.test(value)); // G-477: başlığın bağlantısı
  if (row.source && row.source !== address) cell.append(' ', tools.dataSpan(row.source));
  if (address) {
    const link = element('a', '', 'kaynak');
    link.href = address;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    cell.append(' ', link);
  }
  const mark = basisMark(row);
  if (mark) cell.append(' ', mark);
  return cell;
}

function currentTable(rows) {
  const node = tools.table(['Tarih', 'Olay', 'Nereden', 'Geçmişteki etki', 'Yükselme sıklığı', 'Olağan günler', 'Örnek sayısı', 'Büyük hareket', 'Sonraki günler'], rows.map((row) => {
    const name = element('span', '', row.title);
    if (row.summary) { // haberin tek cümlelik özeti (modelin metni: veridir, çevrilmez)
      const summary = tools.dataSpan(row.summary);
      summary.className = 'soluk-not nd-tek-ozet';
      name.append(summary);
    }
    const best = row.effect?.best;
    let effect = verdictBadge(row.effect?.verdict ?? 'yetersiz');
    if (row.status === 'örnek az') effect = element('span', 'soluk-not', `Örnek az (${row.events})`);
    if (row.status === 'geçmiş yok') effect = element('span', 'soluk-not', 'Geçmiş veri yok');
    const size = sized(row.effect) ? `${tools.pct(row.effect.size.best.rate)} (olağan ${tools.pct(row.effect.size.best.base_rate)})` : '–';
    const after = row.effect?.after; // G-472: ilk tepkiden sonraki günlerde belirgin olan hükümler
    let following = '–';
    if (later(row.effect)) {
      following = element('span');
      if (directed(after)) following.append(verdictBadge(after.verdict));
      if (sized(after)) following.append(sizeBadge(after.size.verdict));
    }
    return [row.date, name, originCell(row), effect, best ? tools.pct(best.p_up) : '–', best ? tools.pct(best.base_rate) : '–', best ? String(best.n) : '–', size, following];
  }));
  node.classList.add('nd-tek-guncel');
  return node;
}

function similarCard(similar) {
  const card = element('div', 'nd-kart');
  const head = element('div', 'nd-tek-baslik');
  head.append(element('strong', '', 'Bugüne benzeyen geçmiş günler'),
    tools.badge(similar.reliable ? 'Yöntem geçmişte işe yaramış' : 'Güvenilir değil: yöntem geçmişte işe yaramamış', similar.reliable ? 'tamam' : 'uyari'));
  card.append(head);
  for (const w of similar.windows) {
    card.append(element('p', 'nd-tek-cumle', `Bugüne en çok benzeyen ${w.n} günden ${w.days} işlem günü sonra hedef örneklerin ${tools.pct(w.p_up)} kadarında yükselmişti; olağan oran ${tools.pct(w.base_rate)}.`));
  }
  const check = similar.check;
  if (check?.enough) {
    card.append(element('p', 'soluk-not', `Yöntemin geçmiş sınaması (${check.n} sınama, ${check.days} gün): yön isabeti ${tools.pct(check.hit_rate)}; her seferinde çoğunluk yönünü söylemek ${tools.pct(check.naive_rate)}.`));
  } else {
    card.append(element('p', 'soluk-not', 'Yöntemi sınamak için geçmiş yetersiz.'));
  }
  card.append(element('p', 'soluk-not', 'Benzerlik: hedefin son eğilimi ve oynaklığı, VIX, dolar endeksi, faiz ve enflasyon yönü.'));
  return card;
}

function situationAnswer(result) {
  const shown = result.current.filter((row) => row.inferred || (row.effect && row.effect.verdict !== 'fark yok') || sized(row.effect) || later(row.effect));
  const rest = result.current.filter((row) => !shown.includes(row));
  const nodes = [searchLine(result.situation), element('span', 'kucuk-baslik', 'Güncel olaylar ve hedefteki geçmiş etkileri')];
  if (shown.length) nodes.push(currentTable(shown));
  else nodes.push(element('p', '', 'Son iki haftanın olaylarından hiçbiri bu hedefte geçmişte belirgin fark yaratmamış.'));
  if (rest.length) nodes.push(details(`Belirgin etkisi görülmeyen ya da ölçülemeyen güncel olaylar (${rest.length})`, currentTable(rest)));
  if (result.situation.provider === 'rss' && result.situation.inferred.length) nodes.push(element('p', 'soluk-not', result.situation.note));
  if (result.similar) nodes.push(similarCard(result.similar));
  nodes.push(element('p', 'soluk-not', result.view.note), ...proxyNotes(result.view));
  if (result.current.some((row) => sized(row.effect))) nodes.push(element('p', 'soluk-not', result.view.size_note));
  if (result.current.some((row) => later(row.effect))) nodes.push(element('p', 'soluk-not', result.view.after_note));
  return nodes;
}

// --- zincir (G-474) -----------------------------------------------------------------------------------------------------

// Adımın türü: kimin sözü olduğu. Ölçüm etiketi ayrıdır (adımın olay türü → tahmin edilen seri).
const STEP_KIND = { oncul: ['Öncül (doğrulanmadı)', 'bilgi'], haber: ['Haber', 'tamam'], cikarim: ['YZ çıkarımı', 'uyari'] };
const STEP_MEASURE = {
  destekliyor: ['Ölçüldü: tahmini destekliyor', 'tamam'], ters: ['Ölçüldü: tersini gösteriyor', 'uyari'],
  'fark yok': ['Ölçüldü: belirgin fark yok', 'bilgi'], 'örnek az': ['Ölçülemedi: örnek az', 'bilgi'],
  'geçmiş yok': ['Ölçülemedi: geçmiş kaydı yok', 'bilgi'], kendisi: ['Tahmin edilen serinin kendi hareketi', 'bilgi'],
};

function chainStep(step) {
  const row = element('li', 'nd-zincir-adim');
  row.dataset.tur = step.kind;
  row.append(tools.badge(...STEP_KIND[step.kind]), ' ', tools.dataSpan(step.text));
  if (step.news) {
    const source = element('span', 'soluk-not nd-tek-ozet');
    source.append('Kaynak:', ' ', tools.dataSpan(`${step.news.source || '–'} · ${step.news.date}`));
    row.append(source);
  }
  const measure = step.measure;
  if (!measure) return row;
  row.dataset.olcum = measure.status;
  const line = element('span', 'soluk-not nd-tek-ozet');
  line.append(tools.badge(...STEP_MEASURE[measure.status]), ' ', element('span', '', step.event.title));
  if (measure.p_up !== null) {
    line.append(': ', element('span', '', `Olaydan ${measure.days} işlem günü sonra hedef ${measure.n} örneğin ${tools.pct(measure.p_up)} kadarında olay öncesinin üstündeydi; olağan günlerde bu oran ${tools.pct(measure.base_rate)}.`));
  }
  if (measure.after?.status === 'destekliyor') line.append(' ', element('span', '', 'İlk tepkiden sonraki günlerde de aynı yönde belirgin.'));
  row.append(line);
  return row;
}

function chainCard(chain, index) {
  const card = element('div', 'nd-kart nd-zincir-kart');
  const head = element('div', 'nd-tek-baslik');
  // G-475: sırası 1 olan zincir modelin en olası bulduğudur; ileri test karnesine sadece o girer
  head.append(element('strong', '', `Zincir ${index + 1}`), tools.badge(chain.rank === 1 ? 'Ana tahmin' : 'Alternatif', chain.rank === 1 ? 'bilgi' : 'bos'), tools.dataSpan(chain.mechanism));
  const steps = element('ol', 'nd-zincir-adimlar');
  steps.append(...chain.steps.map(chainStep));
  const prediction = chain.prediction;
  const up = prediction.direction === 'yukari';
  const claim = element('p', 'nd-tek-cumle nd-zincir-tahmin');
  const name = tools.dataSpan(prediction.label);
  claim.append(element('strong', '', 'Tahmin:'), ' ', name, ' ',
    element('span', '', up ? `${prediction.days} işlem günü sonra bugünkünden yüksek olur.` : `${prediction.days} işlem günü sonra bugünkünden düşük olur.`));
  // Taban oran tahmin edilen yönün oranıdır (sunucu hesaplar); serinin geçmişi süreden kısaysa yoktur.
  const base = element('p', 'soluk-not', prediction.base_rate === null ? 'Taban oran hesaplanamadı: serinin geçmişi bu süre için kısa.' : up
    ? `Taban oran: hiçbir şey bilmeden bu seri ${prediction.days} işlem günü sonra günlerin ${tools.pct(prediction.base_rate)} kadarında daha yüksekti (${prediction.n} gün).`
    : `Taban oran: hiçbir şey bilmeden bu seri ${prediction.days} işlem günü sonra günlerin ${tools.pct(prediction.base_rate)} kadarında daha düşüktü (${prediction.n} gün).`);
  const counts = chain.counts;
  card.append(head, steps, claim, base, element('p', 'soluk-not',
    `${counts.steps} adımın ${counts.inferred} tanesi YZ çıkarımı; ${counts.measured} adım ölçüldü, ${counts.supporting} tanesi tahmini destekliyor. Zincirin bütünü için olasılık hesaplanmaz.`));
  return card;
}

function chainAnswer(result) {
  const head = element('div', 'nd-tek-baslik');
  if (result.label) {
    const name = element('strong', '', result.label);
    name.translate = false;
    head.append(name);
  }
  head.append(tools.badge('Haberden zincir', 'bilgi'),
    element('span', 'soluk-not', 'Zincirleri yapay zeka kurdu; etiketler ve sayılar motorun ölçümü.'), element('span', 'soluk-not', `Veri: ${result.as_of}`));
  const nodes = [head];
  const search = result.situation?.search;
  if (search?.status === 'hedef yok') nodes.push(element('p', 'nd-uyari', search.message));
  else if (result.situation) nodes.push(searchLine(result.situation));
  if (result.news.length) {
    const list = element('ol', 'soluk-not nd-zincir-haberler');
    list.append(...result.news.map((item) => element('li', '', tools.dataSpan(`[${item.date}] ${item.summary} (${item.source || '–'})`))));
    nodes.push(details(`Zincire verilen haberler (${result.news.length})`, list));
  }
  nodes.push(...result.chains.map(chainCard));
  if (result.rejected.length) nodes.push(element('p', 'soluk-not', `${result.rejected.length} zincir biçim denetiminden geçmedi ve gösterilmedi.`));
  if (result.tracked?.total) {
    const note = element('p', 'soluk-not nd-zincir-izleme', `${result.tracked.total} tahmin ileri teste yazıldı (${result.tracked.new} yeni): süresi dolunca gerçekleşenle karşılaştırılır, durum Gelişmiş → Kayıt bölümünde. Karneye sadece ana tahmin girer.`);
    nodes.push(note);
  }
  nodes.push(element('p', 'soluk-not', result.note));
  // Vekil ölçü notları: biri diğerinin başıysa (yatışma notu sıçrama notunu içerir) sadece uzunu gösterilir
  const notes = [...new Set(result.chains.flatMap((chain) => chain.steps.map((step) => step.note)).filter(Boolean))];
  nodes.push(...notes.filter((note) => !notes.some((other) => other !== note && other.startsWith(note))).map((note) => element('p', 'soluk-not', note)));
  return nodes;
}

// --- kutu ---------------------------------------------------------------------------------------------------------------

function render(result) {
  if (result.mode === 'zincir') { $('nd-tek-sonuc').replaceChildren(...chainAnswer(result)); return; }
  const body = { olay: eventAnswer, hisse: stockAnswer, durum: situationAnswer }[result.mode](result);
  $('nd-tek-sonuc').replaceChildren(...header(result), ...body);
}

async function send(body) {
  const button = $(body.chain ? 'nd-tek-zincir' : 'nd-tek-sor');
  if ($('nd-tek-sor').disabled || $('nd-tek-zincir').disabled) return; // iş sürerken ya da veri hazır değilken yeni istek gitmez
  last = { ...body, refresh: false };
  const message = body.chain ? 'Gemini zincir kuruyor, motor adımları ölçüyor…'
    : body.news ? 'Soru çözülüyor, haberler aranıyor ve ölçülüyor…' : 'Soru çözülüyor ve ölçülüyor…';
  await tools.run(button, message, async () => {
    render(await askCausal(body));
    return 'Bitti.';
  });
}

function ask(chain = false) {
  if ($('nd-tek-sor').disabled) return undefined;
  const question = $('nd-tek-metin').value.trim();
  if (question.length < 3) { tools.setStatus(chain ? 'Bir gelişme yaz.' : 'Bir soru yaz.', 'hata'); return undefined; }
  return send({ question, target: $('nd-tek-hedef').value || null, news: $('nd-tek-haber').checked, news_source: $('nd-tek-kaynak').value, strong: tools.strong(), chain });
}

/** Hedef listesi: fiyat serileri (hisseler dahil); ilk seçenek "sorudan anla". */
export async function loadAskTargets() {
  const select = $('nd-tek-hedef');
  const chosen = select.value;
  let groups = [];
  try {
    groups = (await fetchCausalColumns(true)).groups;
  } catch { /* liste okunamazsa hedef sorudan anlaşılır */ }
  const none = element('option', '', 'hedef: sorudan anla');
  none.value = '';
  select.replaceChildren(none, ...groups.filter((group) => group.columns.every((item) => item.column.startsWith('close:'))).map((group) => {
    const optgroup = element('optgroup');
    optgroup.label = group.title;
    optgroup.append(...group.columns.map((item) => {
      const option = element('option', '', item.label && item.label !== item.column ? item.label : item.column);
      option.value = item.column;
      return option;
    }));
    return optgroup;
  }));
  select.value = [...select.options].some((o) => o.value === chosen) ? chosen : '';
}

export function setupAsk(helpers) {
  tools = helpers;
  $('nd-tek-sor').addEventListener('click', () => ask());
  $('nd-tek-zincir').addEventListener('click', () => ask(true)); // G-474: aynı kutu, soru öncül sayılır
  $('nd-tek-metin').addEventListener('keydown', (event) => { if (event.key === 'Enter') ask(); });
  for (const button of document.querySelectorAll('#nedensellik .nd-ornek')) {
    button.addEventListener('click', () => { $('nd-tek-metin').value = button.dataset.soru; $('nd-tek-metin').focus(); });
  }
  try { $('nd-tek-haber').checked = localStorage.getItem(NEWS_KEY) === '1'; } catch { /* saklama kapalı */ }
  $('nd-tek-haber').addEventListener('change', () => {
    try { localStorage.setItem(NEWS_KEY, $('nd-tek-haber').checked ? '1' : '0'); } catch { /* saklama kapalı */ }
  });
  try { if (localStorage.getItem(SOURCE_KEY) === 'google') $('nd-tek-kaynak').value = 'google'; } catch { /* saklama kapalı */ }
  $('nd-tek-kaynak').addEventListener('change', () => {
    try { localStorage.setItem(SOURCE_KEY, $('nd-tek-kaynak').value); } catch { /* saklama kapalı */ }
  });
}
