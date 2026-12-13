"""Research relocation contract: files preserved and opaque evidence unchanged."""
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_research_relocation_preserves_each_source_and_evidence_bytes():
    with (ROOT / 'docs/arastirma/YERLESIM.csv').open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 245
    assert len({r['eski_yol'] for r in rows}) == len(rows)
    assert len({r['yeni_yol'] for r in rows}) == len(rows)
    for row in rows:
        path = ROOT / row['yeni_yol']
        assert path.is_file(), row
        if row['eski_yol'] != row['yeni_yol']:
            assert not (ROOT / row['eski_yol']).is_file(), row
        if path.suffix not in {'.md', '.py'}:
            assert hashlib.sha256(path.read_bytes()).hexdigest() == row['ozgun_sha256'], row


def test_research_topics_have_no_loose_payloads():
    root = ROOT / 'docs/arastirma'
    assert {p.name for p in root.iterdir() if p.is_file()} == {'README.md', 'YERLESIM.csv'}
    expected = {'ortak', 'domain', 'stabil', 'formasyon', 'alarm',
                'capraz_piyasa', 'hafta_sonu', 'ai', 'hareket_risk'}
    assert {p.name for p in root.iterdir() if p.is_dir() and any(p.rglob('*'))} == expected
