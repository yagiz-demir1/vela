// Olaylar → olay türü tablosu, "MCP ile incele" (G-1609): açık türü ve piyasayı bağlı yapay zekâ programına soran metni kopyalar.
// Sayılar Velmast'ındır (`world_events` aracı); program örneklerin kaynaklarını okuyup açıklar.

import { $, element } from './dom.js';
import { t } from './i18n.js';

export const requestText = (type, typeName, symbol) => [
  t("Velmast'ın MCP araçlarıyla bir olay türünü incele."),
  `${t('Olay türü')}: ${typeName}`,
  t('1. world_events aracını şu ayarlarla çağır:') + ` type: "${type}", symbol: "${symbol}"`,
  t('2. Olaydan 1 gün, 1 hafta ve 1 ay sonrasını, örnek sayısını ve şans olasılığını kısaca yaz.'),
  t('3. En uç üç örneği id ile aç, kaynaklarını oku ve o günlerde başka ne olduğunu kaynak göstererek yaz.'),
  t('4. Olay hareketin nedeni oydu deme, "sonrasında" de. Kaynağı olmayan açıklamayı tahmin diye belirt.'),
].join('\n');

/** Döner: piyasa satırının sonuna konacak düğme ve altına konacak sonuç yazısı. Aynı soru yeniden çizilirken ekrandaki yazı
 *  kalır: arkada yenilenen fiyat "kopyalandı"yı ya da bağlama düğmesini silmesin. */
export function requestButton(type, typeName, symbol) {
  const button = element('button', 'yalniz-masaustu', 'MCP ile incele');
  button.type = 'button';
  button.id = 'olaylar-incele';
  button.title = 'Bağladığın yapay zeka programına yapıştıracağın soruyu kopyalar.';
  const question = `${type} ${symbol}`;
  const shown = $('olaylar-incele-not');
  const note = shown?.dataset.soru === question ? shown : element('p', 'olaylar-soluk');
  if (note !== shown) {
    note.id = 'olaylar-incele-not';
    note.dataset.soru = question;
    note.setAttribute('role', 'status');
    note.hidden = true;
  }
  button.addEventListener('click', async () => {
    const { giveAiRequest } = await import('./ai-request.js'); // baştan yüklenirse Ayarlar da yüklenir, sayfasız testler çalışmaz
    giveAiRequest(note, requestText(type, typeName, symbol), 'Soru kopyalandı. Yapay zeka programına yapıştır.');
  });
  return [button, note];
}
