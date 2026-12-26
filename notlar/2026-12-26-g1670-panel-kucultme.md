# G-1670, G-1671 · Strateji panelini küçültme ve tekrar eden grup adı

- G-1670: paneldeki ▾ düğmesi yalnız sekme çubuğunu bırakır, grafik büyür. Seçim `vela.altPanelKucuk` ile saklanır
  (`js/panel-collapse.js`).
- G-1671: alt sekme satırlarındaki soluk grup adı (üst menüyü tekrarlıyordu) kalktı; ad `aria-label` olarak duruyor.

## Karar: panelde bir şey gösteren her işlem paneli açar
Sekme, Test et, Kaydet, Karşılaştırma ve başka sayfadan editöre kod gönderme `expandPanel` çağırır. Panele içerik
yazan yeni bir yol eklenirse o da çağırmalı.
