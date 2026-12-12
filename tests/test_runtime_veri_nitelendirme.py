"""Denetim karakterizasyonu: mevcut davranışı belgeler, ideal sözleşme değildir.

Tamamen geçici dizin/sentetik veri; ağ ve gerçek runtime state kullanılmaz.
Bulgu düzeltildiğinde ilgili karakterizasyon testi de yeni sözleşmeye çevrilmeli.
"""
import importlib.util
import json
from pathlib import Path

import ileri_test
from state import formation_history, formation_identity


def test_audit_history_all_outcomes_can_still_be_pruned():
    """R-01: docstring'deki ASLA silinmez mutlak koruma değil, sıralama."""
    records = {str(i): {'stable_id': str(i), 'sonuc': {'getiri': 1},
                        'ilk_gorulme': f'{i:04d}'}
               for i in range(formation_history.MAX_KAYIT + 1)}
    ledger = {'kayitlar': records}
    assert formation_history._retention_temizle(ledger) == 1
    assert '0' not in ledger['kayitlar']
    assert len(ledger['kayitlar']) == formation_history.MAX_KAYIT


def test_audit_identity_success_does_not_prove_disk_write(tmp_path, monkeypatch):
    """R-02: save_anchor alt yazıcının OSError sonucunu taşımıyor."""
    def fail_replace(*args):
        raise OSError('synthetic disk failure')

    monkeypatch.setattr(formation_identity.os, 'replace', fail_replace)
    assert formation_identity.save_anchor(
        {'stock': 'AUDIT', 'timeframe': '1h', 'stable_id': 'audit-id'},
        data_dir=str(tmp_path)) is True
    assert formation_identity.load_anchor('AUDIT', '1h', str(tmp_path)) is None


def test_audit_forward_limit_preserves_unresolved(monkeypatch):
    monkeypatch.setattr(ileri_test, 'AZAMI_KAYIT', 2)
    unresolved = [{'olusturma': str(i)} for i in range(3)]
    assert len(ileri_test._kirp(unresolved)) == 3
    completed = {'olusturma': '0', 'sonuc': {'getiri': 1}}
    assert completed not in ileri_test._kirp([completed, *unresolved])


def test_audit_forward_local_success_with_failed_remote(tmp_path):
    class FailedRemote:
        writable = True

        def upsert(self, *args):
            return False

    assert ileri_test.defter_kaydet(
        {'kayitlar': []}, store=FailedRemote(), data_dir=str(tmp_path)) is True
    assert json.loads((tmp_path / ileri_test.DOSYA).read_text())['kayitlar'] == []


def test_audit_queue_timeout_is_fallback_not_deletion(tmp_path):
    # Dosyayı doğrudan yükle: ai_prompt paketinin geniş facade'ını başlatma.
    path = Path(__file__).resolve().parents[1] / 'ai_prompt/alarm_queue.py'
    spec = importlib.util.spec_from_file_location('audit_alarm_queue', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    store = mod.AlarmJobStore(tmp_path / 'audit.sqlite')
    try:
        assert store.submit('audit', 'dm:synthetic', {'event': 'audit'})
        assert store.expire_stale_pending(1, now=10**12) == 1
        row = store.get('audit')
        assert row['state'] == 'ready'
        assert row['error'] == 'queue_timeout'
    finally:
        store.close()
