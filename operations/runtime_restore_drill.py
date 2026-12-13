"""Yalnız sentetik kayıtlarla altı varlık için ağsız restore denemesi.

Kullanım: python -m operations.runtime_restore_drill --report var/dogrulama/restore.json
Üretim DATA_DIR'i okunmaz. Gerçek Telegram/uzak store bağlanmaz.
"""
import argparse
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace

from operations.runtime_snapshot import create_snapshot, restore_snapshot


def run_drill():
    from ai_prompt.alarm_queue import AlarmJobStore
    import ileri_test
    from notification_delivery import DeliveryOutbox
    from state import formation_history as history, formation_identity as identity
    from state.notes import NotDefteri

    checks = {}
    with tempfile.TemporaryDirectory(prefix='formation-restore-drill-') as directory:
        root = Path(directory)
        source, backup, restored = root / 'source', root / 'backup', root / 'restored'
        source.mkdir()
        anchor = {'stock': 'AUDIT', 'timeframe': '1h', 'stable_id': 'synthetic'}
        checks['anchor_written'] = identity.save_anchor(anchor, str(source))
        ledger = history.bos_defter('AUDIT', '1h')
        ledger['kayitlar']['synthetic'] = {'stable_id': 'synthetic', 'sonuc': {'getiri': 1}}
        checks['history_written'] = history.kaydet(ledger, str(source))
        checks['forward_written'] = ileri_test.defter_kaydet(
            {'kayitlar': [{'anahtar': 'synthetic', 'sonuc': {'getiri': 1}}]}, data_dir=str(source))
        notes = NotDefteri(data_dir=str(source))
        note = notes.ekle(sembol='AUDIT', metin='Sentetik restore', giris_zamani='2026-12-12T00:00:00+03:00')
        owner = SimpleNamespace(initial_store_data={}, persistent_store=None, chat_id='synthetic', public_chat_id='')
        outbox = DeliveryOutbox(owner, source)
        alert = {'stock_name': 'AUDIT', 'timeframe': '1h', 'state': 'KIRILIM_TEYITLI', 'formation_id': 'synthetic'}
        checks['outbox_reserved'] = outbox.reserve(alert)
        queue = AlarmJobStore(source / 'ai.sqlite')
        try:
            checks['ai_submitted'] = queue.submit('synthetic', 'dm:synthetic', {'event': 'synthetic'})
            queue.expire_stale_pending(1, now=10**12)
            # Bağlantı açık ve WAL aktifken online SQLite snapshot alınır.
            names = ['formation_identity.json', 'formation_history/AUDIT_1h.json',
                     ileri_test.DOSYA, 'beklenti_notlari.json', 'notification_delivery.json', 'ai.sqlite']
            create_snapshot(source, backup, names)
            verified = restore_snapshot(backup, restored)
        finally:
            queue.close()
        checks['anchor_reader'] = identity.load_anchor('AUDIT', '1h', str(restored)) == anchor
        checks['history_reader'] = history.yukle('AUDIT', '1h', str(restored))['kayitlar']['synthetic']['sonuc'] == {'getiri': 1}
        checks['forward_reader'] = len(ileri_test.defter_yukle(data_dir=str(restored))['kayitlar']) == 1
        checks['notes_reader'] = NotDefteri(data_dir=str(restored)).getir(note['id']) == note
        checks['delivery_reader'] = DeliveryOutbox(owner, restored).status()['pending'] == 1
        restored_queue = AlarmJobStore(restored / 'ai.sqlite')
        try:
            job = restored_queue.get('synthetic')
            checks['ai_fallback_reader'] = job['state'] == 'ready' and job['error'] == 'queue_timeout'
        finally:
            restored_queue.close()
        # Bozuk kopya yayınlanmamalı; kaynak ve doğrulanmış restore değişmez.
        (backup / ileri_test.DOSYA).write_text('{}')
        try:
            restore_snapshot(backup, root / 'rejected')
        except ValueError:
            checks['tamper_rejected'] = not (root / 'rejected').exists()
        else:
            checks['tamper_rejected'] = False
        return {'synthetic_only': True, 'remote_verified': False,
                'restore_verified': all(checks.values()), 'files_verified': verified['files_verified'],
                'checks': checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    result = run_drill()
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text)
    print(text, end='')
    return 0 if result['restore_verified'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
