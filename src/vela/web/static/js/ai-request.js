// G-1781: Velmast yapay zekâ çağırmaz. "Yapay zekayla" ve Tarayıcı'nın yazıyla tarifi, kullanıcının bağladığı programa (MCP)
// yapıştırılacak isteği hazırlar; işi o program Velmast'ın araçlarıyla yapar.

import { fetchAiLink } from './api.js';
import { element } from './dom.js';
import { openSettings } from './settings.js';

/** İsteği panoya koyar ve sonucu `box`ta söyler; bağlantı kapalıysa bağlama düğmesini gösterir. Döner: istek verildi mi. */
export async function giveAiRequest(box, text, done) {
  const show = (message, ...more) => {
    box.replaceChildren(element('span', '', message), ...more);
    box.hidden = false;
  };
  let link;
  try {
    link = await fetchAiLink();
  } catch (error) {
    show(error.message);
    return false;
  }
  if (!link.acik) {
    const button = element('button', 'dugme', 'Yapay zekânı bağla');
    button.type = 'button';
    button.addEventListener('click', () => openSettings('yapay'));
    show('Önce yapay zeka programını bir kez bağla.', ' ', button);
    return false;
  }
  try {
    await navigator.clipboard.writeText(text);
    show(done);
  } catch { // pano izni yok: metin elle kopyalanır
    const shown = element('pre', 'hata-kaydi', text);
    shown.translate = false;
    shown.tabIndex = 0;
    show('Panoya yazılamadı; metni seçip Ctrl+C ile kopyala, yapay zeka programına yapıştır.', shown);
  }
  return true;
}
