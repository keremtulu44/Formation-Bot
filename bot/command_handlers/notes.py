"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations


def _komut_not(_context, arguman: str) -> str:
    """DM'e özel beklenti notu: `/not SEMBOL [süre] beklenti`."""
    if not getattr(_context.config, "NOT_AKTIF", True):
        return "ℹ️ Beklenti notu kapalı (NOT_AKTIF=0)."
    from bot.notes_service import not_olustur

    return not_olustur(arguman, now=_context.datetime.now(_context.ISTANBUL_TZ),
                       deque_manager=_context._pkg._deque_manager_ref)


def _komut_notlar(_context, _arguman: str) -> str:
    """DM'e özel: beklenti notları ve sonuçları."""
    from bot.notes_service import notlari_listele

    return notlari_listele()


def _komut_not_sonuc(_context, arguman: str) -> str:
    """DM'e özel: `/not_sonuc N oldu|olmadı`."""
    from bot.notes_service import not_sonuc_ayarla

    return not_sonuc_ayarla(arguman, now=_context.datetime.now(_context.ISTANBUL_TZ))


def _komut_not_sil(_context, arguman: str) -> str:
    """DM'e özel: `/not_sil N`."""
    from bot.notes_service import not_sil

    return not_sil(arguman)
