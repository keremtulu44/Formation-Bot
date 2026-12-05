"""Canlı yöneticideki hazır günlük mumları gölge servise bağlar; gönderim yapmaz."""
from __future__ import annotations

from datetime import datetime

import config
from weekend_analysis.service import run_shadow


def run_from_manager(manager, *, as_of: datetime, router=None, searcher=None, now=None):
    """Ağdan fiyat istemez, yalnız manager'ın mevcut anlık kopyalarını okur.

    Son 61 seans ve veri geçerliliği servis tarafından denetlenir; OHLCV kaynağının
    ve kurumsal işlem düzeltmesinin doğruluğu bu arayüzden kanıtlanamaz.
    """
    frames={}; missing=[]
    for symbol in config.ACTIVE_STOCKS:
        if config.sembol_turu(symbol) != 'hisse':
            continue
        try:
            frame=manager.to_gunluk_dataframe(symbol)
        except Exception:  # noqa: BLE001 - tek bozuk sembol tüm gölge taramayı durdurmasın
            missing.append(symbol); continue
        if frame is None or frame.empty:
            missing.append(symbol); continue
        frames[symbol]=frame.copy(deep=True)
    result=run_shadow(frames,as_of=as_of,exa_api_key=config.EXA_API_KEY,
                      searcher=searcher,router=router,kap_enabled=config.kap_baglam_enabled(),now=now)
    result['missing_symbols']=missing
    result['source_verification']='manager snapshot; sağlayıcı ve kurumsal işlem doğrulanmadı'
    return result
