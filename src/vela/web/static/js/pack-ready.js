// Hazır veri paketi ilk kez iniyorsa bitmesini bekler (G-1273; ısı haritası ve endeks sayfası ortak kullanır).

import { fetchDataRefresh } from './api.js';

/**
 * Paket hazır olunca true döner; beklenmezse her hisse tek tek Yahoo'dan istenirdi. `wanted()` false olursa (başka
 * sayfaya geçildi) false. `onPack(paket)`: her okumada; `onWait(yazı)`: inerken gösterilecek metin.
 */
export async function packReady(wanted, { onPack = () => {}, onWait = () => {} } = {}) {
  while (wanted()) {
    const pack = await fetchDataRefresh().then((state) => state.paket).catch(() => null); // okunamadı: sayfa yine çizilir
    if (!wanted()) return false;
    onPack(pack);
    if (typeof pack?.ilk_inis !== 'number') return true;
    onWait(`Hazır veri ilk kez iniyor: ${Math.round(pack.ilk_inis / 1e6)} MB indi.`);
    await new Promise((resolve) => { setTimeout(resolve, 2000); });
  }
  return false;
}
