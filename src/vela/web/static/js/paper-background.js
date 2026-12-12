// Kağıt işlem kaydı arka planda (G-540, Yağız 12.12): "İleri test" sekmesi arayüzden kalktı ama kayıtlar saklanıyor.
// Açık takip varsa açılışta ve saatte bir kesinleşmiş yeni günler yazılır (`/api/paper/check`, paper_api.py);
// ekranda bir şey gösterilmez. Takip dosyası `veri/kagit/` altında kalır.

import { fetchPaper, checkPaper } from './api.js';

const CHECK_EVERY_MS = 60 * 60 * 1000; // saatte bir; bir gün piyasa kapanınca bir kez yazılır

async function recordIfTracking() {
  try {
    const data = await fetchPaper();
    if (data.trackings.some((item) => item.active)) await checkPaper();
  } catch { /* kayıt bir sonraki denemede yazılır */ }
}

export function startPaperRecording() {
  recordIfTracking();
  setInterval(recordIfTracking, CHECK_EVERY_MS);
}
