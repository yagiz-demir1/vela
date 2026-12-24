// G-914, G-984: haber arşivi hesapla iner. Giriş yoksa boş liste yerine nedeni ve giriş düğmesi görünür.
import { $, element } from './dom.js';
import { openSettings } from './settings.js';

export const ARCHIVE_MISSING = {
  giris: 'Haber arşivi bu bilgisayarda yok: inmesi için giriş yap (Ayarlar → Hesap). Başlıklar ve Ekonomik takvim girişsiz de çalışır.',
  onay: 'Haber arşivi hesabın onaylanınca iner: Ayarlar → Hesap\'taki kodu programı sana veren kişiye gönder. Başlıklar ve Ekonomik takvim onaysız da çalışır.',
  site: 'Haber arşivi sunucuda henüz yok. Başlıklar ve Ekonomik takvim onsuz da çalışır.',
  inmedi: 'Haber arşivi henüz inmedi. "Arşivi güncelle"ye bas ya da biraz sonra yeniden aç.',
};
// Grafikte "Arşivi güncelle" düğmesi yok: kısa durum satırı nereye bakılacağını söyler.
export const MARKS_MISSING = {
  giris: 'Önemli olaylar gösterilemiyor: haber arşivi için giriş yap (Ayarlar → Hesap).',
  onay: 'Önemli olaylar gösterilemiyor: haber arşivi hesabın onaylanınca iner (Ayarlar → Hesap).',
  site: 'Önemli olaylar gösterilemiyor: haber arşivi sunucuda henüz yok.',
  inmedi: 'Önemli olaylar gösterilemiyor: haber arşivi henüz inmedi (Haberler → Haber arşivi).',
};

/** Ayarlar → Hesap'ı açar; pencere kapanınca `onClose` (giriş yapılmış olabilir, sayfa yeniden okunur). */
export function openSignIn(onClose) {
  openSettings('hesap');
  $('hesap-eposta').focus();
  $('ayarlar-penceresi').addEventListener('close', onClose, { once: true });
}

export function signInButton(onClose) {
  const button = element('button', 'dugme', 'Giriş yap');
  button.type = 'button';
  button.addEventListener('click', () => openSignIn(onClose));
  return button;
}
