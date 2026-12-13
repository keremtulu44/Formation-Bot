#!/usr/bin/env python3
"""21 runtime varlığının üretici/okuyucu sembollerini AST üzerinden doğrula.

Statik tüketici izi, canlıda okunduğu veya backup'ın çalıştığı kanıtı değildir.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# id, kayıt, üretici, okuyucu, gözle görülen çıktı, sentetik restore kanıtı
ASSETS = [
    ('V01', 'karne_defteri.json', 'karne.py::KarneDefteri.kaydet', 'karne.py::KarneDefteri.yukle', 'karne/haftalık özet', False),
    ('V02', 'ileri_test.json', 'ileri_test.py::defter_kaydet_durumu', 'ileri_test.py::defter_yukle', 'ileri test özeti/kontrol grubu', True),
    ('V03', 'formation_history/*.json', 'state/formation_history.py::kaydet', 'state/formation_history.py::yukle', 'kimlik eşleme/sonuç bağlantısı', True),
    ('V04', 'formation_identity.json', 'state/formation_identity.py::save_anchor', 'state/formation_identity.py::load_anchor', 'yeniden başlatmada stable_id', True),
    ('V05', 'ai_alarm_kuyrugu.sqlite', 'ai_prompt/alarm_queue.py::AlarmJobStore.submit', 'ai_prompt/alarm_queue.py::AlarmJobStore.ready_jobs', 'AI veya düz kart teslim handoff', True),
    ('V06', 'notification_delivery.json', 'notification_delivery.py::DeliveryOutbox.save', 'notification_delivery.py::DeliveryOutbox.flush', 'metin/albüm teslimi ve dedup', True),
    ('V07', 'telegram_public_aux.json', 'public_aux_outbox.py::PublicAuxOutbox.submit', 'public_aux_outbox.py::PublicAuxOutbox.flush', 'public yardımcı kart teslimi', False),
    ('V08', 'telegram_dm_aux.json', 'private_aux_outbox.py::PrivateAuxOutbox', 'public_aux_outbox.py::PublicAuxOutbox.flush', 'DM yardımcı kart teslimi (miras)', False),
    ('V09', 'beklenti_notlari.json', 'state/notes.py::NotDefteri.kaydet', 'state/notes.py::NotDefteri.getir', 'not komutları/hatırlatma', True),
    ('V10', 'son_tarama.json', 'state/persistence.py::son_tarama_kaydet', 'state/persistence.py::son_tarama_yukle', 'panel/canlı/durum', False),
    ('V11', 'telegram_digest_pending.json', 'state/persistence.py::digest_tamponu_kaydet', 'state/persistence.py::digest_tamponu_yukle', 'teslim edilmemiş özet', False),
    ('V12', 'gonderim_durumu.json', 'state/persistence.py::gonderim_durumu_kaydet', 'state/persistence.py::gonderim_durumu_yukle', 'günlük iş tekrarı kapısı', False),
    ('V13', 'stabil_alarm_state.json + yeni_domain_alarm_state.json', 'bot/stabil_service.py::_save_alarm_state', 'bot/stabil_service.py::_load_alarm_state', 'Stabil/domain ayrı alarm mühürleri; domain kaynağı sicilde', False),
    ('V14', 'kap_arsiv.sqlite', 'kap/archive_context.py::AlarmArchive', 'kap/archive_context.py::AlarmArchive.alarm_baglami', 'AI/alarma KAP bağlamı', False),
    ('V15', 'market_commentary/daily|weekly', 'market_commentary/store.py::MarketCommentaryRepository.save_daily', 'market_commentary/store.py::MarketCommentaryRepository.load_daily', 'günlük/haftalık piyasa yorumu', False),
    ('V16', 'weekend_decisions', 'weekend_analysis/followup.py::save_decision', 'weekend_analysis/followup.py::load_decision', 'hafta sonu karar takibi', False),
    ('V17', 'scan_evidence.json', 'bot/scan_evidence.py::save_evidence', 'bot/scan_evidence.py::command_report', '/akis teşhis çıktısı', False),
    ('V18', 'telegram_public_target_review.json', 'public_target_review.py::PublicTargetReview.archive', 'public_target_review.py::PublicTargetReview.status', 'hedef karantina/inceleme durumu', False),
    ('V19', 'telegram_soguma|kap|son_alerts.json', 'notifier/api.py::TelegramNotifier._son_alert_kaydet', 'notifier/api.py::TelegramNotifier._son_alert_yukle', 'cooldown/kota/tek-sefer mühürleri (ayrı roller)', False),
    ('V20', 'telegram_acil_kuyruk.json', 'notifier/api.py::TelegramNotifier._kuyruk_kaydet', 'notifier/api.py::TelegramNotifier.kuyrugu_bosalt', 'ertelenen acil teslim', False),
    ('V21', 'OHLCV seed/cache JSON/pickle', 'data/seed_cache.py::StockDequeManager.save_all', 'data/seed_cache.py::StockDequeManager.to_dataframe', 'tarama/grafik/prompt veri girdisi', False),
]


def reference(spec):
    file, symbol = spec.split('::')
    path = ROOT / file
    tree = ast.parse(path.read_text())
    nodes = tree.body
    node = None
    for part in symbol.split('.'):
        node = next(n for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == part)
        nodes = node.body
    return {'path': file, 'symbol': symbol, 'line': node.lineno,
            'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def report():
    return {'scope': '21 sicil grubu; referanslar temsilidir, tam çağrı grafiği değildir',
            'live_observed': False, 'remote_backup_verified': False,
            'unused_classification': 'Kaynakta okuyucu bulunması gerçek kullanım sıklığını kanıtlamaz; silme önerilmez',
            'assets': [{'id': i, 'record': name, 'producer': reference(writer),
                        'consumer': reference(reader), 'output': output,
                        'restore_evidence': 'synthetic_local_readers' if restored else 'not_drilled'}
                       for i, name, writer, reader, output, restored in ASSETS]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'docs/mimari/VERI_TUKETIM_KANITI.json')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    text = json.dumps(report(), ensure_ascii=False, indent=2) + '\n'
    if args.check:
        if not args.output.exists() or args.output.read_text() != text:
            raise SystemExit('Runtime tüketim kanıtı eski; yeniden üretin')
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text)
    print('21 üretici/okuyucu referans grubu doğrulandı; canlı kullanım iddiası yok.')


if __name__ == '__main__':
    main()
