"""İçerik doğrulayıcısının yanlış güvence ve yanlış alarm korumaları."""
import importlib
import json
from pathlib import Path
import gzip


def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    return importlib.import_module('dosya_dogrulama')


def test_missing_link_and_fence_exclusion(tmp_path, monkeypatch):
    mod = tool(monkeypatch)
    (tmp_path / 'ok.md').write_text('ok')
    count, missing = mod.local_links(tmp_path, 'doc.md', '[ok](ok.md) [bad](missing.md)\n```\n[example](ignored.md)\n```\n')
    assert count == 2
    assert missing == ['missing.md']


def test_python_parse_does_not_execute(tmp_path, monkeypatch):
    mod = tool(monkeypatch)
    (tmp_path / 'a.py').write_text('raise RuntimeError("do not execute")')
    assert mod.audit(tmp_path, 'a.py')['sonuc'] == 'gecti'
    (tmp_path / 'a.py').write_text('def broken(')
    assert mod.audit(tmp_path, 'a.py')['sonuc'] == 'hata'


def test_bad_gzip_and_duplicate_json_keys(tmp_path, monkeypatch):
    mod = tool(monkeypatch)
    (tmp_path / 'a.csv.gz').write_bytes(b'not gzip')
    assert mod.audit(tmp_path, 'a.csv.gz')['sonuc'] == 'hata'
    (tmp_path / 'a.json').write_text('{"a": 1, "a": 2, "b": NaN}')
    row = mod.audit(tmp_path, 'a.json')
    assert row['sonuc'] == 'uyari'
    assert 'json_tekrar_anahtar' in row['uyarilar']
    assert 'json_NaN_Infinity' in row['uyarilar']


def test_bar_geometry_and_multievent_not_a_single_series(monkeypatch):
    mod = tool(monkeypatch)
    bar = {'open': 10, 'high': 9, 'low': 8, 'close': 10, 'bar_time': '2026-01-01T00:00:00+03:00'}
    series = mod.Bars()
    events = mod.Bars(temporal_series=False)
    for checker in (series, events):
        checker.feed(bar)
        checker.feed(bar)
        assert checker.issues['ohlc_geometri'] == 2
    assert series.issues['tekrar_zaman'] == 1
    assert events.issues['tekrar_zaman'] == 0


def test_csv_width_and_compressed_stream(tmp_path, monkeypatch):
    mod = tool(monkeypatch)
    with gzip.open(tmp_path / 'x.csv.gz', 'wt') as stream:
        stream.write('a,b\n1,2\n3\n')
    result = mod.audit(tmp_path, 'x.csv.gz')
    assert result['sonuc'] == 'uyari'
    assert json.loads(result['olcumler'])['kolon_sayisi_uyusmayan'] == 1


def test_self_output_is_not_false_pass(tmp_path, monkeypatch):
    mod = tool(monkeypatch)
    p = tmp_path / mod.OUT / 'DOGRULAMA.csv'
    p.parent.mkdir(parents=True)
    p.write_text('generated')
    row = mod.audit(tmp_path, p.relative_to(tmp_path).as_posix())
    assert row['sonuc'] == 'uretilmis_envanter'
    assert row['sha256'] == ''
    assert row['semantik_onay'] == 'verilmedi'
