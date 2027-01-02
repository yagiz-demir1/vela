"""Testler için yardımcı fonksiyonlar."""

from pathlib import Path
import pandas as pd


def temporary_paths(root: Path) -> dict[str, str]:
    """Programın dosya yazdığı ya da okuduğu her ayar (ortam değişkeni) için `root` altında geçici bir yol.

    `tests/conftest.py` her testte bunları kendi geçici klasörüne çevirir; tarayıcı testlerinin sunucusu bütün
    testler boyunca açık kaldığı için aynı liste orada oturum boyunca da ayarlanır (`tests/tarayici/conftest.py`).
    Programa yeni bir dosya ayarı eklenince buraya da eklenir (`tests/test_test_isolation.py` denetler).
    """
    root = Path(root)
    return {
        # Deneme veritabanı (G-039). VELA_DB eski addır; `test_holdout_cutoff.py` hâlâ onu okur.
        "VELA_DB": str(root / "test_sonuclar.sqlite"),
        # Uygulamanın okuduğu ad (G-094): 08.12'ye kadar ayarlanmıyordu, testler depodaki results/'a yazıyordu.
        "VELA_SONUC_DB": str(root / "test_sonuclar.sqlite"),
        # Mum deposu (G-063): `store_root` vermeyen test depodaki .cache/depo'ya yazmasın.
        "VELA_DEPO_DIR": str(root / "depo"),
        # G-052: testler varsayılan olarak boş bir faiz klasörü görür; böylece eski sonuçlar değişmez.
        "VELA_FAIZ_DIR": str(root / "empty_rates"),
        # G-052: testler için temiz bir fiyat önbelleği klasörü kullanılır; stale veri engellenir.
        "VELA_CACHE_DIR": str(root / "test_cache"),
        # G-096: grafikteki çizimler depodaki veri/cizimler.json'a değil geçici dosyaya yazılır.
        "VELA_CIZIM_DOSYASI": str(root / "cizimler.json"),
        # G-098: testler depodaki anahtarlar.env'i görmez.
        "VELA_ANAHTAR_DOSYASI": str(root / "anahtarlar.env"),
        # G-103: kaydedilen stratejiler depodaki veri/stratejiler'e değil geçici klasöre yazılır.
        "VELA_STRATEJI_DIR": str(root / "stratejiler"),
        # G-105: izleme listeleri depodaki veri/izleme_listeleri.json'a değil geçici dosyaya yazılır.
        "VELA_IZLEME_DOSYASI": str(root / "izleme_listeleri.json"),
        "VELA_SEPET_DOSYASI": str(root / "sepetler.json"),  # G-2310: Uzun Vade sepetleri
        "VELA_ALIM_DOSYASI": str(root / "alimlar.json"),  # G-2321: Takip'e yazılan alımlar
        "VELA_BLOK_NOT_DOSYASI": str(root / "blok_notlari.json"),  # G-1618: bağlı yapay zekânın Nedensellik notları
        "VELA_TAHMIN_DOSYASI": str(root / "tahminler.jsonl"),  # G-2149: Nedensellik'in tahmin kaydı
        # G-118: makro seriler depodaki veri/makro'dan değil geçici klasörden okunur (testler gerçek veriye bağlı olmasın).
        "VELA_MAKRO_DIR": str(root / "makro"),
        # G-427: jeopolitik risk endeksi depodaki veri/jeopolitik'ten değil geçici (boş) klasörden okunur.
        "VELA_JEOPOLITIK_DIR": str(root / "jeopolitik"),
        "VELA_BILDIRIM_DIR": str(root / "bildirimler"),
        # G-133: alarmlar depodaki veri/alarmlar.json'a değil geçici dosyaya yazılır.
        "VELA_ALARM_DOSYASI": str(root / "alarmlar.json"),
        "VELA_GOSTERGE_DIR": str(root / "gostergeler"),  # 06.12: kendi göstergeleri
        "VELA_ILERI_DOSYASI": str(root / "ileri" / "gunluk.csv"),  # 06.12: ileri test günlüğü
        "VELA_KAGIT_DIR": str(root / "kagit"),  # 07.12: kağıt işlem kaydı
        "VELA_NEDENSELLIK_DIR": str(root / "nedensellik"),  # 08.12: nedensellik deneme kaydı (G-142)
        "VELA_TAKVIM_DOSYASI": str(root / "takvim" / "takvim.csv"),  # 07.12: ekonomik takvim
        "VELA_BILANCO_GUNLERI": str(root / "bilanco_gunleri.csv"),  # G-1885: KAP bilanço günleri
        "VELA_GUNLUK_SERILER": str(root / "takvim" / "gunluk_seriler.csv"),  # G-2231
        "VELA_BILANCO_GUNLERI_GUNCEL": str(root / "takvim" / "bilanco_gunleri.csv"),
        "VELA_HATA_DOSYASI": str(root / "hatalar.jsonl"),  # 11.12: hata kaydı (G-185)
        "VELA_YEDEK_DIR": str(root / "yedekler"),  # 11.12: Ayarlar → Yedekleme (G-186)
        "VELA_REHBER_DOSYASI": str(root / "rehber.json"),  # G-275: ilk açılış rehberi görüldü bilgisi
        "VELA_ARAYUZ_AYAR_DOSYASI": str(root / "arayuz_ayarlari.json"),  # G-276: vela.* arayüz ayarları
        "VELA_SILINENLER_DOSYASI": str(root / "silinenler.json"),  # G-940: kullanıcının sildiği kayıtlar
        "VELA_OTURUM_DOSYASI": str(root / "oturum.json"),  # G-942: hesap oturumu
        "VELA_YAPAY_ZEKA_DOSYASI": str(root / "yapay_zeka_baglantisi.json"),  # G-1550: yapay zekâ bağlantısının anahtarı
        "VELA_YAPAY_ZEKA_EV": str(root / "ev"),  # G-1780: bağlantı kaydı gerçek Claude/Codex/Cursor ayarına yazılmaz
        "VELA_ESITLEME_DOSYASI": str(root / "esitleme.json"),  # G-940: son eşitlenen kayıtların özeti
    }


def parse_test_part(text: str) -> tuple[int, int] | None:
    """`VELA_TEST_PARCASI` ayarı ("2/3": üç parçanın ikincisi). Boşsa None (bütün testler)."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        part, total = (int(value) for value in text.split("/"))
    except ValueError:
        raise ValueError(f"VELA_TEST_PARCASI 'parça/toplam' biçiminde olmalı (ör. 1/3): {text!r}") from None
    if not 1 <= part <= total:
        raise ValueError(f"VELA_TEST_PARCASI geçersiz: {text!r} (parça 1 ile toplam arasında olmalı)")
    return part, total


def part_of_tests(names: list, part: int, total: int) -> list:
    """Toplanan testlerden `part`. parçaya düşenler (sırayla dağıtılır: 1., 4., 7.… test 1. parçaya).

    Sırayla dağıtım bir dosyanın (çoğu zaman benzer süreli) testlerini parçalara yayar; parçalar eşit büyüklükte olur.
    """
    return [name for index, name in enumerate(names) if index % total == part - 1]


def load_fixture(name: str) -> pd.DataFrame:
    """Verilen ada sahip CSV fikstürünü okur ve tarih indeksli DataFrame döndürür."""
    fixtures_dir = Path(__file__).parent / "fixtures"
    file_path = fixtures_dir / f"{name}.csv"
    df = pd.read_csv(file_path, parse_dates=["date"], index_col="date")
    return df
