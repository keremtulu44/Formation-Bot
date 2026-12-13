"""App, notifier, veri koruma ve restore güvenlik sözleşmeleri; canlı gönderim yok."""
from concurrent.futures import ThreadPoolExecutor
import json
import logging
import threading
from types import SimpleNamespace

import pytest

import ileri_test
from bot.runtime_lifecycle import RuntimeGate
from operations.runtime_snapshot import create_snapshot, restore_snapshot
from operations.runtime_restore_drill import run_drill
from state import formation_identity, formation_history


def test_gate_rejects_concurrent_main_and_clears_readiness():
    context = SimpleNamespace(_startup_ready=True)
    entered, release = threading.Event(), threading.Event()
    gate = RuntimeGate()

    @gate.owns(lambda: context)
    def body():
        entered.set()
        assert release.wait(5)

    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(body)
        try:
            assert entered.wait(5)
            with pytest.raises(RuntimeError, match='zaten'):
                body()
            assert context._startup_ready is True
        finally:
            release.set()
        first.result(5)
    assert context._startup_ready is False


def test_failed_start_stops_registered_resources_and_requires_restart(monkeypatch):
    import bot.ai_alarm_bridge as bridge

    calls = []
    monkeypatch.setattr(bridge, 'durdur', lambda: calls.append('ai'))
    listener = SimpleNamespace(stop=lambda: calls.append('listener'))
    # False dönen stop referansı unutulmaz.
    kap = SimpleNamespace(stop=lambda: False)
    context = SimpleNamespace(_startup_ready=True, _telegram_listener_ref=listener,
                              _kap_runner_ref=kap, logger=logging.getLogger('test'))
    gate = RuntimeGate()

    @gate.owns(lambda: context)
    def body():
        raise ValueError('synthetic startup')

    with pytest.raises(ValueError):
        body()
    assert calls == ['listener', 'ai']
    assert context._telegram_listener_ref is None
    assert context._kap_runner_ref is kap
    assert context._startup_ready is False
    with pytest.raises(RuntimeError, match='restart'):
        body()


def test_notifier_serializes_gate_prepare_submit(monkeypatch):
    import notifier.api as api

    for key in ('TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID', 'TELEGRAM_GROUP_ID', 'TELEGRAM_CHANNEL_ID'):
        monkeypatch.setenv(key, '')
    monkeypatch.setattr(api, 'TELEGRAM_DM_DEGISIM_KAPISI', False)
    n = api.TelegramNotifier()
    prepared, release, second_started = threading.Event(), threading.Event(), threading.Event()
    sent, preparations = [], []
    monkeypatch.setattr(n, 'can_send', lambda *a, **kw: not sent)
    monkeypatch.setattr(n, '_gonder', lambda data: sent.append(data['formation_id']) or True)
    monkeypatch.setattr(n, '_dm_imza_kaydet', lambda data: None)

    def prepare(data):
        preparations.append(data['formation_id'])
        prepared.set()
        assert release.wait(5)

    event = {'stock_name': 'AUDIT', 'timeframe': '1h', 'formation_id': 'one', 'state': 'KIRILIM_TEYITLI'}

    def second():
        second_started.set()
        return n.send_with_prepare(dict(event), before_send=prepare, kuyrukla=False)

    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(n.send_with_prepare, dict(event), prepare, False)
        try:
            assert prepared.wait(5)
            other = pool.submit(second)
            assert second_started.wait(5)
        finally:
            release.set()
        assert first.result(5) is True
        assert other.result(5) is False
    assert sent == preparations == ['one']


def test_anchor_failure_keeps_previous_disk_value(tmp_path, monkeypatch):
    old = {'stock': 'AUDIT', 'timeframe': '1h', 'stable_id': 'old'}
    assert formation_identity.save_anchor(old, str(tmp_path))
    monkeypatch.setattr(formation_identity.os, 'replace', lambda *a: (_ for _ in ()).throw(OSError('synthetic')))
    assert not formation_identity.save_anchor({**old, 'stable_id': 'new'}, str(tmp_path))
    assert formation_identity.load_anchor('AUDIT', '1h', str(tmp_path)) == old


def test_history_protects_even_empty_outcome(monkeypatch):
    monkeypatch.setattr(formation_history, 'MAX_KAYIT', 1)
    ledger = {'kayitlar': {'a': {'stable_id': 'a', 'sonuc': {}},
                           'b': {'stable_id': 'b', 'sonuc': {'getiri': 1}},
                           'c': {'stable_id': 'c', 'durum': 'terminal'}}}
    assert formation_history._retention_temizle(ledger) == 1
    assert set(ledger['kayitlar']) == {'a', 'b'}


@pytest.mark.parametrize('remote', [True, False, None, 'raise'])
def test_forward_separates_local_and_remote_receipts(tmp_path, remote):
    class Store:
        writable = True

        def upsert(self, *args):
            if remote == 'raise':
                raise OSError('synthetic remote')
            return remote

    result = ileri_test.defter_kaydet_durumu({'kayitlar': []}, store=Store(), data_dir=str(tmp_path))
    assert result == {'local_saved': True, 'remote_saved': remote is True, 'restore_verified': False}
    assert json.loads((tmp_path / ileri_test.DOSYA).read_text())['kayitlar'] == []


def test_forward_no_writer_is_not_remote_success(tmp_path):
    result = ileri_test.defter_kaydet_durumu({'kayitlar': []}, data_dir=str(tmp_path))
    assert result['remote_saved'] is None and result['local_saved']


def test_snapshot_drill_uses_actual_readers_and_live_wal():
    result = run_drill()
    assert result['restore_verified'] and result['synthetic_only']
    assert result['files_verified'] == 6 and not result['remote_verified']
    assert all(result['checks'].values())


@pytest.mark.parametrize('name', ['../bad.json', '/bad.json', '.env.json', 'a/../../bad.sqlite'])
def test_snapshot_rejects_unsafe_paths(tmp_path, name):
    with pytest.raises((ValueError, FileNotFoundError)):
        create_snapshot(tmp_path, tmp_path / 'backup', [name])
    assert not (tmp_path / 'backup').exists()


def test_snapshot_does_not_overwrite_or_publish_partial_restore(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'one.json').write_text('{}')
    backup = tmp_path / 'backup'
    create_snapshot(source, backup, ['one.json'])
    with pytest.raises(FileExistsError):
        restore_snapshot(backup, source)
    (backup / 'one.json').unlink()
    with pytest.raises(FileNotFoundError):
        restore_snapshot(backup, tmp_path / 'restored')
    assert not (tmp_path / 'restored').exists()


def test_kap_stop_before_start_is_idempotent(tmp_path):
    from kap.runtime import KapBackgroundRunner

    runner = KapBackgroundRunner(tmp_path / 'kap.sqlite', universe=())
    assert runner.stop() is True
    assert runner.stop() is True


def test_kap_stop_timeout_keeps_worker_reference(tmp_path):
    from kap.runtime import KapBackgroundRunner

    runner = KapBackgroundRunner(tmp_path / 'kap.sqlite', universe=())
    fake = SimpleNamespace(is_alive=lambda: True, join=lambda **kw: None)
    runner._thread = fake
    assert runner.stop(timeout=0) is False
    assert runner._thread is fake
