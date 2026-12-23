"""Sanal portföy günlüğü komut satırı arayüzü (G-053)."""
import argparse
import sys

from vela.forward import journal


def main(argv: list[str] | None = None) -> int:
    """Sinyalleri kaydetmek için komut satırı arayüzü."""
    parser = argparse.ArgumentParser(description="Vela Sanal Portföy Günlüğü")
    parser.add_argument(
        "--asof", default="", help="Sinyal tarihi (YYYY-AA-GG); boşsa son günlerin eksik, kapanışı kesinleşmiş kayıtları"
    )
    parser.add_argument("--journal", default="veri/ileri/gunluk.csv", help="Günlük CSV dosyası yolu")

    args = parser.parse_args(argv)

    errors: list[tuple[str, str, str]] = []
    try:
        # journal.record_signals modül üzerinden çağrılır (testler bu adı değiştirebilsin).
        if args.asof:
            count = journal.record_signals(args.asof, args.journal, errors=errors)
        else:
            count = journal.record_pending(args.journal, errors=errors)
    except Exception as e:
        print(f"Hata oluştu: {e}", file=sys.stderr)
        return 1
    print(f"Kayıt tamamlandı. Eklenen sinyal sayısı: {count}")
    if errors:
        print(f"{len(errors)} girdi hata verdi ve atlandı:", file=sys.stderr)
        for ticker, strategy, message in errors[:50]:
            print(f"- {ticker} / {strategy}: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
