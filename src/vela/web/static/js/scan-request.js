// Tarayıcı: sektör süzgeci (G-650) ve yazıyla tarif edilen taramayı bağlı yapay zekâya veren istek (G-1781). Formülü yapay
// zekâ yazar ve `scan` aracıyla denetler; kullanıcı kutuya yapıştırır ve "Tara"ya kendisi basar.

import { giveAiRequest } from './ai-request.js';
import { fetchScanSectors } from './api.js';
import { $, element, setBoxStatus } from './dom.js';
import { t } from './i18n.js';

let sectorsLoaded = false;

export async function loadScanSectors() {
  if (sectorsLoaded) return;
  const select = $('tarama-sektor');
  const data = await fetchScanSectors().catch(() => ({ sectors: [] }));
  for (const name of data.sectors) {
    const option = element('option', '', name);
    option.value = name;
    select.append(option);
  }
  sectorsLoaded = data.sectors.length > 0;
}

const requestText = (wish) => [
  t("Velmast'ın MCP araçlarıyla isteğimi Tarayıcı formülüne çevir."),
  `${t('İstek')}: ${wish}`,
  `${t('Seçili liste')}: ${$('tarama-evren').value}`,
  t('1. Rehberin "scan" konusunu oku.'),
  t('2. Formülü yaz ve scan aracıyla denetle (check_only: true).'),
  t('3. Formülü kod bloğunda ver; sektör ya da başka bir liste gerekiyorsa adını yaz. Seçtiğin eşikleri kısaca söyle.'),
].join('\n');

async function giveRequest() {
  const wish = $('tarama-yazi').value.trim();
  if (!wish) {
    setBoxStatus('tarama-durum', 'Önce taramayı yazıyla tarif et (ör. hacmi artan, RSI 30 altı bankalar).', 'hata');
    return;
  }
  if ($('tarama-durum').dataset.durum === 'hata') setBoxStatus('tarama-durum', '');
  await giveAiRequest($('tarama-yz-not'), requestText(wish),
    'İstek kopyalandı. Yapay zeka programına yapıştır; verdiği formülü yukarıdaki kutuya koyup "Tara"ya bas.');
}

export function setupScanRequest() {
  $('tarama-cevir').addEventListener('click', giveRequest);
  $('tarama-yazi').addEventListener('keydown', (event) => {
    if (event.key === 'Enter') giveRequest();
  });
}
