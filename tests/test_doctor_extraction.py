"""Doctor çıkarımı: gövde, geç bağlama, tek sayaç ve güvenli CLI sözleşmesi."""
import ast
from ast_compat import stable_ast_dump
import hashlib
import importlib
import json
from pathlib import Path
import sys

import pytest

import deploy_check as doctor
from operations.doctor.report import DoctorReport, OK, WARN, FAIL

BASELINE = json.loads((Path(__file__).parent / 'fixtures/doctor_ast_baseline.json').read_text())


class UndoContext(ast.NodeTransformer):
    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == 'context':
            return ast.Name(id=node.attr, ctx=node.ctx)
        return self.generic_visit(node)


@pytest.mark.parametrize('name', list(BASELINE))
def test_original_bodies_and_cli_signatures_preserved(name):
    if name == 'main':
        module = doctor
    else:
        module = importlib.import_module('operations.doctor.' + (
            'local' if name in ('kontrol_repo', 'kontrol_bagimlilik_guvenligi') else 'graphics'))
    tree = ast.parse(Path(module.__file__).read_text())
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    if name != 'main':
        node.args.args.pop(0)
        node = UndoContext().visit(node)
    assert hashlib.sha256(stable_ast_dump(node, include_attributes=False).encode()).hexdigest() == BASELINE[name]['ast_sha256']
    facade = ast.parse(Path(doctor.__file__).read_text())
    wrapper = next(n for n in facade.body if isinstance(n, ast.FunctionDef) and n.name == name)
    assert stable_ast_dump(wrapper.args, include_attributes=False) == BASELINE[name]['args']


def test_reports_have_independent_counts_and_original_output(capsys):
    first, second = DoctorReport(), DoctorReport()
    first.satir(OK, 'Kontrol', 'Detay')
    first.bolum('Başlık')
    assert capsys.readouterr().out == ('✅ [OK  ] Kontrol\n           Detay\n\n' + '=' * 72 + '\nBaşlık\n' + '=' * 72 + '\n')
    assert first.counts == {OK: 1, WARN: 0, FAIL: 0}
    assert second.counts == {OK: 0, WARN: 0, FAIL: 0}


def test_facade_counter_reassignment_is_shared(monkeypatch):
    counts = {OK: 0, WARN: 0, FAIL: 0}
    monkeypatch.setattr(doctor, '_sayac', counts)
    # Rapor bağını da fixture temizlesin; testler arasında sayaç sızdırma.
    monkeypatch.setattr(doctor, '_rapor', DoctorReport())
    doctor.satir(OK, 'doğrudan')
    doctor._direnc_dumanini_raporla({})
    assert doctor._rapor.counts is counts
    assert counts == {OK: 1, WARN: 1, FAIL: 0}


def test_moved_repo_check_reads_current_root_and_callbacks(monkeypatch, tmp_path):
    calls, sections = [], []
    monkeypatch.setattr(doctor, 'REPO_ROOT', tmp_path)
    monkeypatch.setattr(doctor, 'satir', lambda *args: calls.append(args))
    monkeypatch.setattr(doctor, 'bolum', sections.append)
    doctor.kontrol_repo()
    assert sections == ['1) REPO TARAFI']
    assert any(row[0] == FAIL and row[1] == '.python-version yok' for row in calls)
    assert any('05_stabil.txt bulunamadı' in row[1] for row in calls)


def test_graphics_helper_keeps_late_bound_masking_and_callback(monkeypatch):
    calls = []
    monkeypatch.setattr(doctor, '_kisa', lambda *args: 'MASKED')
    monkeypatch.setattr(doctor, 'satir', lambda *args: calls.append(args))
    doctor._direnc_dumanini_raporla({'cizgiler': {'stabil_direnc': {'hazir': False, 'neden': 'sır'}}})
    assert 'MASKED' in calls[0][2] and 'sır' not in calls[0][2]


def test_graphics_no_send_does_not_call_transport(monkeypatch, tmp_path):
    import grafik_uret
    import transport.telegram as telegram_transport

    calls = []
    monkeypatch.setattr(grafik_uret, 'kare_uret', lambda *a, **k: {
        'yol': str(tmp_path / 'kare.png'), 'meta': {'png_kb': 10}})
    monkeypatch.setattr(telegram_transport, 'foto_gonder', lambda *a, **k: pytest.fail('opt-in yok'))
    monkeypatch.setattr(doctor, '_direnc_dumanini_raporla', lambda *args: calls.append(args))
    monkeypatch.setattr(doctor, 'satir', lambda *args: calls.append(args))
    doctor._kontrol_grafik_uretim('fake-token', 'fake-chat', False, 'AKBNK', '4h', '', str(tmp_path))
    assert any(len(row) > 1 and row[1] == 'Fotoğraf gönderilmedi' for row in calls)


def test_cli_skip_network_guards_every_network_entry(monkeypatch, tmp_path):
    monkeypatch.setattr(doctor, '_sayac', {OK: 0, WARN: 0, FAIL: 0})
    monkeypatch.setattr(doctor, '_rapor', DoctorReport())
    monkeypatch.setattr(sys, 'argv', ['deploy_check.py', '--skip-network', '--env-file', str(tmp_path / 'absent')])
    for name in ['kontrol_supabase', 'kontrol_telegram', 'kontrol_komut_menusu',
                 'kontrol_telegram_yol', 'kontrol_public_hedef', 'kontrol_render']:
        monkeypatch.setattr(doctor, name, lambda *a, **k: pytest.fail('ağ girişi çağrıldı'))
    monkeypatch.setattr(doctor, 'kontrol_repo', lambda: None)
    monkeypatch.setattr(doctor, 'kontrol_bagimlilik_guvenligi', lambda: None)
    monkeypatch.setattr(doctor, 'kontrol_env', lambda *a, **k: {})
    assert doctor.main() == 0


def test_component_imports_do_not_reenter_cli():
    for name in ['report', 'context', 'local', 'graphics']:
        module = importlib.import_module('operations.doctor.' + name)
        tree = ast.parse(Path(module.__file__).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert 'deploy_check' not in (node.module or '')
            elif isinstance(node, ast.Import):
                assert all('deploy_check' not in alias.name for alias in node.names)
