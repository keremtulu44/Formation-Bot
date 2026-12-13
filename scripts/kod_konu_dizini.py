"""Research/test gezinme dizini; dosya taşımaz, kullanım veya silme kararı vermez."""
import argparse
import csv
import io
from pathlib import Path

from dosya_haritasi import index

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'docs/mimari/KOD_KONU_DIZINI.csv'
TOPICS = (
    ('hafta_sonu', ('weekend', 'hafta_sonu')),
    ('stabil', ('stabil',)),
    ('domain', ('domain', 'fvg', 'ob_', 'zone', 'market_structure')),
    ('ai_kap', ('ai_', 'prompt', 'kap_', 'haber', 'sohbet')),
    ('grafik_sunum', ('grafik', 'chart', 'render', 'panel')),
    ('alarm_teslim', ('alarm', 'notifier', 'notification', 'outbox', 'delivery', 'tekrar')),
    ('veri_operasyon', ('data', 'fetch', 'replay', 'restore', 'runtime', 'store', 'scan')),
    ('formasyon', ('formasyon', 'formation', 'kirilim', 'pattern')),
    ('telegram_komut', ('telegram', 'command', 'komut', 'menu')),
)


def topic(path):
    name = Path(path).stem.lower()
    for label, tokens in TOPICS:
        if any(token in name for token in tokens):
            return label
    return 'ortak_diger'


def render(root=ROOT):
    graph = index(root)
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['dosya', 'rol', 'konu_onerisi', 'statik_runtime_importculari', 'sinir'])
    for path in sorted(graph):
        if not path.startswith(('research/', 'tests/')):
            continue
        readers = [p for p, edges in graph.items() if path in edges
                   and not p.startswith(('research/', 'tests/', 'scripts/', 'docs/'))]
        writer.writerow([path, 'arastirma' if path.startswith('research/') else 'test_destek',
                         topic(path), ';'.join(readers),
                         'dosya_adi_on_siniflandirma;dinamik_cagri_ve_dis_CLI_kapsam_disi'])
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    text = render()
    if args.check:
        if not TARGET.is_file() or TARGET.read_text() != text:
            raise SystemExit('Konu dizini eski: python scripts/kod_konu_dizini.py')
    else:
        TARGET.write_text(text)
    print(f'{len(text.splitlines()) - 1} research/test Python dosyası; yalnız gezinme dizini.')


if __name__ == '__main__':
    main()
