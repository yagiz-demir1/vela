"""Programın sayfa dışındaki yazılarının dili (G-1356: her şeyin varsayılanı İngilizce).

Açılış ekranı, güncelleme, kurulum ve kaldırma kutuları sayfa çevirisinden (`js/i18n.js`) geçmez. Metinler kodda
Türkçe kalır; `say` seçili dile çevirir. Dil, sayfanın ayar dosyasından okunur; kural `js/kalici.js` ile aynıdır:
seçilmiş dil; yoksa ayarı olan (eskiden beri kullanan) Türkçe, yeni kurulum İngilizce.
"""

import json
from pathlib import Path

LANGUAGES = ("tr", "en", "de")
_current = "en"

# Türkçe → (English, Deutsch); "{}" sırayla dolar.
TEXTS: dict[str, tuple[str, str]] = {
    "Açılıyor…": ("Opening…", "Wird geöffnet…"),
    "Güncelleme kontrol ediliyor…": ("Checking for updates…", "Suche nach Updates…"),
    "Yeni sürüm indiriliyor ({})…": ("Downloading the new version ({})…", "Neue Version wird geladen ({})…"),
    "Yeni sürüm indiriliyor: %{} ({}). Pencereyi kapatmayın…": (
        "Downloading the new version: {}% ({}). Do not close the window…",
        "Neue Version wird geladen: {} % ({}). Fenster nicht schließen…"),
    "Güncelleme yapılamadı ({}); bu sürümle açılıyor…": (
        "The update failed ({}); opening this version…", "Update fehlgeschlagen ({}); diese Version wird geöffnet…"),
    "İndirilen sürüm eksik; mevcut sürümle devam ediliyor.": (
        "The download is incomplete; continuing with the current version.",
        "Der Download ist unvollständig; es geht mit der aktuellen Version weiter."),
    "İndirilen sürümün özeti GitHub'dakiyle aynı değil; mevcut sürümle devam ediliyor.": (
        "The download's checksum does not match GitHub's; continuing with the current version.",
        "Die Prüfsumme des Downloads stimmt nicht mit GitHub überein; es geht mit der aktuellen Version weiter."),
    "Yeni sürüm açılıyor…": ("Opening the new version…", "Neue Version wird geöffnet…"),
    "Eski kurulumdan {} dosya taşındı.": (
        "Moved {} files from the old installation.", "{} Dateien aus der alten Installation übernommen."),
    "Başlatılıyor…": ("Starting…", "Wird gestartet…"),
    "sunucu 2 dakikada açılmadı": (
        "the server did not start within 2 minutes", "der Server ist nicht innerhalb von 2 Minuten gestartet"),
    "Velmast başlatılamadı: {}. Ayrıntı: {}": (
        "Velmast could not start: {}. Details: {}", "Velmast konnte nicht starten: {}. Details: {}"),
    "Bir hata oldu. Ayrıntı: {}": ("Something went wrong. Details: {}", "Ein Fehler ist aufgetreten. Details: {}"),
    "Bir hata oldu. Kapatmak için Enter'a basın…": (
        "Something went wrong. Press Enter to close…", "Ein Fehler ist aufgetreten. Zum Schließen Enter drücken…"),
    "Velmast'ın eski sürümü hâlâ açık. Onu kapatın; yeni sürüm kendiliğinden açılacak…": (
        "An older version of Velmast is still open. Close it; the new version will open by itself…",
        "Eine ältere Version von Velmast ist noch offen. Schließen Sie sie; die neue öffnet sich von selbst…"),
    "pencere bileşeni yüklenemedi ({})": (
        "the window component could not be loaded ({})", "die Fensterkomponente konnte nicht geladen werden ({})"),
    "Microsoft Edge WebView2 kurulu değil": (
        "Microsoft Edge WebView2 is not installed", "Microsoft Edge WebView2 ist nicht installiert"),
    "Velmast tarayıcınızda açıldı: {}\n\nKendi penceresinde açılamadı: {}. Kendi penceresi için WebView2'yi "
    "kurun:\n{}\n\nVelmast bu kutu açıkken çalışır. Kapatmak için Tamam'a basın.": (
        "Velmast opened in your browser: {}\n\nIt could not open in its own window: {}. For its own window install "
        "WebView2:\n{}\n\nVelmast runs while this box is open. Press OK to close it.",
        "Velmast wurde in Ihrem Browser geöffnet: {}\n\nEin eigenes Fenster war nicht möglich: {}. Installieren Sie "
        "dafür WebView2:\n{}\n\nVelmast läuft, solange dieses Feld offen ist. Zum Schließen OK drücken."),
    "Velmast zaten açık: {}": ("Velmast is already open: {}", "Velmast ist bereits offen: {}"),
    "Velmast çalışıyor": ("Velmast is running", "Velmast läuft"),
    "Adres: {}": ("Address: {}", "Adresse: {}"),
    "Veriler: {}": ("Data: {}", "Daten: {}"),
    "Kapatmak için bu pencereyi kapatın.": (
        "Close this window to stop it.", "Zum Beenden dieses Fenster schließen."),
    "{} kaldırma": ("Uninstall {}", "{} deinstallieren"),
    "Velmast bu bilgisayardan kaldırılacak. Açıksa penceresi kapanır, süren test yarıda kalır.\n\n"
    "Kayıtların da silinsin mi? (test sonuçları, ayarlar, listeler, inen veri, anahtarlar)\n\n"
    "Hayır: yalnız program kaldırılır; yeniden kurarsan kayıtların yerinde olur.\n"
    "Evet: kayıtlar da silinir ve geri gelmez.\n"
    "İptal: hiçbir şey değişmez.": (
        "Velmast will be removed from this computer. If it is open, its window closes and a running test stops.\n\n"
        "Delete your records too? (test results, settings, lists, downloaded data, keys)\n\n"
        "No: only the program is removed; your records are there if you install it again.\n"
        "Yes: the records are deleted too and cannot be recovered.\n"
        "Cancel: nothing changes.",
        "Velmast wird von diesem Computer entfernt. Ein offenes Fenster wird geschlossen, ein laufender Test bricht ab."
        "\n\nSollen auch Ihre Daten gelöscht werden? (Testergebnisse, Einstellungen, Listen, geladene Daten, Schlüssel)"
        "\n\nNein: nur das Programm wird entfernt; Ihre Daten sind bei einer Neuinstallation wieder da.\n"
        "Ja: auch die Daten werden unwiderruflich gelöscht.\n"
        "Abbrechen: nichts ändert sich."),
    "Kalıcı olarak silinecek (yedeklerin dışında):\n{}\n\nEmin misin?": (
        "This will be deleted permanently (backups excluded):\n{}\n\nAre you sure?",
        "Wird endgültig gelöscht (ohne Sicherungen):\n{}\n\nSind Sie sicher?"),
    "Velmast hâlâ açık. Penceresini kapatıp \"Yeniden Dene\"ye bas.": (
        "Velmast is still open. Close its window and press \"Retry\".",
        "Velmast ist noch offen. Schließen Sie das Fenster und klicken Sie auf \"Wiederholen\"."),
    "Kayıtların duruyor:\n{}": ("Your records are still here:\n{}", "Ihre Daten sind noch vorhanden:\n{}"),
    "Bazı kayıtlar silinemedi; klasörü elle sil:\n{}": (
        "Some records could not be deleted; delete the folder yourself:\n{}",
        "Einige Daten konnten nicht gelöscht werden; löschen Sie den Ordner selbst:\n{}"),
    "Kayıtlar da silindi.": ("The records were deleted too.", "Die Daten wurden ebenfalls gelöscht."),
    "Yedeklerin duruyor:\n{}": ("Your backups are still here:\n{}", "Ihre Sicherungen sind noch vorhanden:\n{}"),
    "Velmast kaldırılıyor; Tamam'a basınca program dosyası da silinir.\n\n{}": (
        "Velmast is being removed; the program file is deleted when you press OK.\n\n{}",
        "Velmast wird entfernt; die Programmdatei wird gelöscht, sobald Sie OK drücken.\n\n{}"),
}


def of(data: Path) -> str:
    """Veri klasöründeki ayarlara göre dil."""
    try:
        values = json.loads((Path(data) / "veri" / "arayuz_ayarlari.json").read_text(encoding="utf-8"))
        chosen = values.get("vela.dil")
        if chosen in LANGUAGES:
            return chosen
        return "tr" if any(key.startswith("vela.") for key in values) else "en"
    except (OSError, ValueError, AttributeError):
        return "en"


def use(language: str) -> None:
    global _current
    _current = language if language in LANGUAGES else "en"


def current() -> str:
    return _current


def say(turkish: str, *values) -> str:
    """Seçili dildeki metin; sözlükte olmayan (ör. işletim sisteminin hata mesajı) olduğu gibi kalır."""
    translated = TEXTS.get(turkish)
    template = turkish if _current == "tr" or translated is None else translated[0 if _current == "en" else 1]
    return template.format(*values) if values else template
