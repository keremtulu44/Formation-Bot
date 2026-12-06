"""Opt-in gölge çalıştırma: Python -m weekend_analysis.cli --output <yeni-dosya>.

Mevcut DATA_DIR günlük önbelleği okunur; fiyat ağ isteği, Telegram, otomatik
kayıt veya Supabase yazımı yapılmaz. AI/ApiWrapper yapılandırılmışsa istek yapılır.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
from datetime import datetime
import json
import os
from pathlib import Path

import config
from data import StockDequeManager
from data.seed_cache import _atomic_json_write
from weekend_analysis.runtime import run_from_manager


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='Yeni dosya; önceki sonuç üzerine yazılmaz')
    args=parser.parse_args()
    # Açık dosya adı ve exclusive create; aynı sonuç hiçbir zaman ezilmez.
    args.output.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(args.output,os.O_CREAT | os.O_EXCL | os.O_WRONLY,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as stream:
        json.dump({'ok':False,'reason':'running_or_interrupted','delivered':False},stream)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        manager=StockDequeManager(data_dir=config.DATA_DIR, persistent_store=None)
        result=run_from_manager(manager,as_of=datetime.now(config.ISTANBUL_TZ))
    except Exception:  # noqa: BLE001 - sağlayıcı/çerçeve hatasını sır sızdırmadan göster
        result={'ok':False,'reason':'shadow_failed','delivered':False}
    _atomic_json_write(str(args.output),result,indent=2)
    with suppress(OSError):
        os.chmod(args.output,0o600)
    print('Gölge çıktı yazıldı; Telegram gönderilmedi.')
    return 0 if result['ok'] else 1


if __name__=='__main__':
    raise SystemExit(main())
