// G-914: haber arşivi veri anahtarı ister. Anahtar yoksa boş liste yerine nedeni ve anahtarın girildiği yer yazar.
import { $, element } from './dom.js';
import { openSettings } from './settings.js';

export const ARCHIVE_MISSING = {
  anahtar: 'Haber arşivi bu bilgisayarda yok: arşiv gizli veri deposundan iner ve veri anahtarı ister. Anahtarın yoksa Başlıklar ve Ekonomik takvim yine çalışır.',
  inmedi: 'Haber arşivi henüz inmedi. "Arşivi güncelle"ye bas ya da biraz sonra yeniden aç.',
};
// Grafikte "Arşivi güncelle" düğmesi yok: kısa durum satırı nereye bakılacağını söyler.
export const MARKS_MISSING = {
  anahtar: 'Önemli olaylar gösterilemiyor: haber arşivi veri anahtarı ister (Ayarlar → Veri).',
  inmedi: 'Önemli olaylar gösterilemiyor: haber arşivi henüz inmedi (Haberler → Haber arşivi).',
};

/** Ayarlar → Veri'yi açar; pencere kapanınca `onClose` (anahtar girilmiş olabilir, sayfa yeniden okunur). */
export function openDataKey(onClose) {
  openSettings('veri');
  $('ayarlar-veri-anahtari').focus();
  $('ayarlar-penceresi').addEventListener('close', onClose, { once: true });
}

export function dataKeyButton(onClose) {
  const button = element('button', 'dugme', 'Veri anahtarını gir');
  button.type = 'button';
  button.addEventListener('click', () => openDataKey(onClose));
  return button;
}
