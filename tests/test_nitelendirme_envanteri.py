"""Metadata sınıflandırması kullanım veya silme hükmüne dönüşmemeli."""
import csv
import importlib
import io
import json
import subprocess
from pathlib import Path


def tool(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    return importlib.import_module('nitelendirme_envanteri')


def test_role_is_only_candidate(monkeypatch):
    mod = tool(monkeypatch)
    assert mod.role('bot/app.py') == ('uygulama_kodu_adayi', 'inceleme_gerekli')
    assert mod.role('docs/arastirma/kanit.json')[1] == 'inceleme_gerekli'
    assert mod.role('backfill_data/AKBNK.csv.gz')[0] == 'tarihsel_veri'


def test_complete_deterministic_metadata_without_runtime_import(tmp_path, monkeypatch):
    mod = tool(monkeypatch)
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    files = {
        'a.py': 'import b\nraise RuntimeError("NEVER IMPORT")\n',
        'b.py': '# source\n',
        'docs/readme.md': '[source](../b.py)\n',
        'docs/copy.md': '[source](../b.py)\n',
        'data.csv': 'x\n1\n',
    }
    for name, content in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding='utf-8')
    subprocess.run(['git', 'add', '.'], cwd=tmp_path, check=True)
    result = mod.build(tmp_path)
    assert result == mod.build(tmp_path)
    rows = {r['yol']: r for r in csv.DictReader(io.StringIO(result['DOSYALAR.csv']))}
    assert set(rows) == set(files)
    assert rows['b.py']['statik_import_edenler'] == 'a.py:1'
    assert 'docs/readme.md' in rows['b.py']['metinsel_yol_atiflari']
    assert all(r['runtime_kullanim'] == 'dogrulanmadi' for r in rows.values())
    assert ['docs/copy.md', 'docs/readme.md'] in json.loads(result['OZET.json'])['ayni_icerik_gruplari']


def test_rules_precedence_and_research_clusters(monkeypatch):
    mod = tool(monkeypatch)
    first = {'id': 'arastirma_kumeleri', 'patterns': ['docs/arastirma/*']}
    fallback = {'id': 'kok', 'patterns': ['*']}
    assert mod.qualify('docs/arastirma/sonuclar/deney/a.csv', [first, fallback])[0] == 'arastirma_kumeleri/sonuclar/deney'
    assert mod.qualify('docs/arastirma/ornek/a.json', [first, fallback])[0] == 'arastirma_kumeleri/ornek'
    assert mod.qualify('docs/arastirma/README.md', [first, fallback])[0].endswith('/referans_belgeler')
    assert mod.qualify('new.bin', [])[0] == 'eslesmeyen'


def test_missing_evidence_rejected(tmp_path, monkeypatch):
    import pytest
    mod = tool(monkeypatch)
    path = tmp_path / 'docs/mimari/NITELENDIRME_KURALLARI.json'
    path.parent.mkdir(parents=True)
    rule = {'id': 'a', 'patterns': ['*'], 'rol': 'x', 'amac': 'x',
            'kanit': ['missing.md'], 'koruma': 'x', 'inceleme': 'bekliyor'}
    path.write_text(json.dumps({'surum': 1, 'kurallar': [rule]}))
    with pytest.raises(ValueError, match='kanıtı eksik'):
        mod.load_rules(tmp_path)
