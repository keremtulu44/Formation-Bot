"""KAP-01/02: yalnız yerleşim değişti; parser gövdeleri ve eski nesne adları korunur."""
import ast
from ast_compat import stable_ast_dump
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import importlib
import json
from pathlib import Path

import pytest

from kap import baglam

ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads((ROOT / 'tests/fixtures/kap_parser_ast_baseline.json').read_text())


@pytest.mark.parametrize('name', ['text', 'dates', 'money', 'history', 'evidence'])
def test_original_parser_ast_and_all_aliases_preserved(name):
    module = importlib.import_module('kap.parsing.' + name)
    tree = ast.parse(Path(module.__file__).read_text())
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    assert hashlib.sha256(stable_ast_dump(tree, include_attributes=False).encode()).hexdigest() == BASELINE[name]['ast_sha256']
    for symbol in BASELINE[name]['names']:
        assert getattr(baglam, symbol) is getattr(module, symbol), symbol
    # Yaprak modül facade, arşiv, runtime veya collector'a geri bağlanmamalı.
    imports = [n.module or '' for n in ast.walk(ast.parse(Path(module.__file__).read_text()))
               if isinstance(n, ast.ImportFrom)]
    assert not any('baglam' in m or 'runtime' in m for m in imports)


def test_turkish_text_and_offsets():
    text = importlib.import_module('kap.parsing.text')
    assert text.tr_lower('IİŞĞÜÖÇ') == 'ıişğüöç'
    assert text.name_norm('MATRİKS FİNANSAL TEKNOLOJİLER A.Ş.') == 'matriks finansal teknolojiler'
    assert text.split_clauses('ABC A.Ş. yeni iş aldı. Üretim başladı.') == ['ABC A.Ş. yeni iş aldı.', 'Üretim başladı.']
    assert text.symbols_in_title('Bildirim / A1CAP, THYAO') == ('A1CAP', 'THYAO')


def test_relative_date_and_exception_identity():
    dates = importlib.import_module('kap.parsing.dates')
    assert dates.parse_kap_datetime('Dün 14:30', now=datetime(2026, 12, 12, 12, tzinfo=timezone.utc)) == datetime(2026, 12, 11, 11, 30, tzinfo=timezone.utc)
    with pytest.raises(baglam.UnparsableDate):
        dates.parse_kap_datetime('geçersiz')


def test_money_currency_warning_and_source_span():
    money = importlib.import_module('kap.parsing.money')
    source = 'Sözleşme 1.234.567,89 TL olarak açıklandı.'
    amount = money.find_amounts(source)[0]
    assert isinstance(amount, baglam.Money)
    assert amount.amount == Decimal('1234567.89')
    assert amount.currency == 'TRY'
    assert source[amount.start:amount.end] == amount.raw
    assert money.find_amounts('-50 milyon TL') == []
    assert money.find_amounts('15 milyar')[0].currency == 'UNKNOWN'


def test_history_table_fields_and_strict_rejection():
    from kap.parsing import history

    cells = ['', '', '12.12.2026 14:30', 'THYAO', 'TÜRK HAVA YOLLARI A.Ş. Sözleşme',
             'öda', 'Sözleşme', 'Açıklama', 'THYAO PGSUS (+2)', '', '2026', '2']
    html = '<table><tr><input id="123456" type="checkbox">' + ''.join(
        f'<td>{cell}</td>' for cell in cells) + '</tr></table>'
    (row,) = history.parse_history(html)
    assert isinstance(row, baglam.HistoryRow)
    assert row.index == 123456
    assert row.published_at == datetime(2026, 12, 12, 14, 30)  # mevcut naive tarih sözleşmesi
    assert row.company_title == 'TÜRK HAVA YOLLARI A.Ş.'
    assert row.tickers == ('THYAO',)
    assert row.related == ('THYAO', 'PGSUS')
    assert row.related_total == 4 and row.related_truncated
    assert row.attachment_count == 2
    with pytest.raises(baglam.KapTableError):
        history.parse_history('<table><tr><td>bozuk satır</td></tr></table>')


def test_body_cleanup_and_existing_public_exports():
    import kap
    import kap_baglam
    from kap.parsing import history

    html = ('<div>Türkçe &amp; açıklama</div><div class="content-en">English</div>'
            '<p>oda_ExplanationTextBlock|</p><p>[CONSOLIDATION_METHOD]</p>')
    assert history.body_text(html) == 'Türkçe & açıklama'
    assert kap.body_text is kap_baglam.body_text is baglam.body_text is history.body_text
    assert kap.parse_history is kap_baglam.parse_history is history.parse_history


def test_evidence_amount_negation_and_ambiguity():
    from kap.parsing import evidence

    source = 'Şirketimiz 50 milyon TL bedelli satış sözleşmesi imzaladı.'
    amount = evidence.event_amount(source, contract=True)
    assert isinstance(amount, baglam.EventAmount)
    assert evidence.issuer_signature(source) == 'sale'
    assert amount.as_try() == (Decimal('50000000.00'), ())
    assert amount.clause[amount.money.start:amount.money.end] == amount.money.raw
    ambiguous = evidence.event_amount(source + ' Ayrıca 70 milyon TL sipariş aldı.', contract=True)
    assert ambiguous.issue == 'ambiguous_amount' and ambiguous.money is None
    assert evidence.stoppage_confirmed('Üretime ara verilmiştir.')
    assert not evidence.stoppage_confirmed('Üretime ara verilmemiştir.')
    assert evidence.polarity_inverted('Yaptırım bulunmamaktadır.', 'Ceza verildi.')
