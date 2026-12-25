"""Salt-okuma MCP sunucusu: kayıt, iç HTTP sunucusu ve yaşam döngüsü.

Dış dünya `/mcp` yoluna yalnız `health_server.py` proxy'si ve `MCP_TOKEN`
kapısından erişir; bu modülün sunucusu yalnız localhost'ta dinler. Token
tanımlı değilse sunucu hiç başlamaz (varsayılan kapalı). Ayrıntı ve
kullanım kılavuzu: docs/mimari/MCP_KULLANIMI.md
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import threading
from typing import Any

import config
from bot import mcp_tools as tools

logger = logging.getLogger(__name__)

_MCP: Any = None
_SUNUCU: Any = None
_KONUYU: threading.Thread | None = None


def _araclari_kaydet(mcp: Any) -> None:
    mcp.tool(description="Botun /health canlılık özeti + MCP kapısı durumu.")(
        tools.bot_status)
    mcp.tool(description="Son taramanın canlı durumu (tarama sürüyor mu, "
                         "snapshot zamanı, sayaçlar).")(
        tools.scan_status)
    mcp.tool(description="Taranan hisse evreni (ACTIVE_STOCKS).")(
        tools.get_universe)
    mcp.tool(description="Kayıtlı canlı formasyonları listeler (kalite "
                         "sırası). Filtreler: symbol, timeframe (1h/2h/4h/1d), "
                         "state, min_quality, limit (1..500, varsayılan 50). "
                         "ozet=True ise kompakt özet döner (durum, kalite, "
                         "sıkışma, simetri/geometri alt puanları, temaslar). "
                         "Kayıt yoksa durum='yok' döner.")(
        tools.list_formations)
    mcp.tool(description="Tek hissenin kayıtlı formasyon ayrıntısı. "
                         "timeframe verilmezse sembolün tüm TF kayıtları döner; "
                         "kayıt yoksa mevcut TF listesiyle birlikte "
                         "durum='yok' döner.")(
        tools.get_formation)
    mcp.tool(description="Kayıtlı formasyonun sade B kartı metni "
                         "(DM ile aynı motor). include_kap_hint açıksa tek "
                         "satır KAP ipucu da eklenir.")(
        tools.get_card)
    mcp.tool(description="/panel metni. argument: TF ('4h') veya hisse "
                         "filtresidir.")(tools.get_panel)
    mcp.tool(description="Hissenin mumları (OHLCV, en yeniler sonda, "
                         "limit 1..500). as_of ile geçmiş kesim alınabilir. "
                         "Önbellek boşsa durum='yok' döner.")(
        tools.get_candles)
    mcp.tool(description="Kayıtlı kart yükündeki domain bölümleri "
                         "(MS/OB/FVG/hacim). Kayıtta yoksa durum='yok'.")(
        tools.get_domain_outputs)
    mcp.tool(description="Olay zamanı nedenselliğiyle doğrulanmış KAP "
                         "bağlamı. as_of verilmezse şimdi; arşiv yoksa "
                         "durum='yok' (haber yokluğu uydurulmaz).")(
        tools.get_kap_context)
    mcp.tool(description="/kap metin özeti: argümansız son 48 saat, "
                         "sembol ile tek hisse.")(tools.get_kap_recent)
    mcp.tool(description="/ai v3 veri paketinin JSON hâli (LLM çağrısı "
                         "yapmaz; paketi bulut ajan kendi yorumlar). Yetersiz "
                         "mumda dürüst hata döner.")(tools.build_ai_packet)
    mcp.tool(description="/karne doğruluk karnesi metni (days = son N gün).")(
        tools.get_karne)
    mcp.tool(description="/backtest raporu metni (kayıtlı veriden).")(
        tools.get_backtest)
    mcp.tool(description="/genislik piyasa genişliği metni.")(tools.get_breadth)
    mcp.tool(description="Beklenti notları listesi metni (/notlar).")(
        tools.list_notes)
    mcp.tool(description="İleri-test defterinden özet kayıtlar "
                         "(son N kayıt, isteğe bağlı sembol filtresi).")(
        tools.get_forward_summary)
    mcp.tool(description="Dışarıdan istenebilen domainlerin kataloğu "
                         "(order_block, stabil, market_structure, fvg, "
                         "volume_participation).")(tools.list_domains)
    mcp.tool(description="Canlı domain kayıtlarının listesi: hangi "
                         "hisse/TF/domain hazır, state/direction özeti. "
                         "domain/symbol/timeframe ile süzülebilir.")(
        tools.list_domain_results)
    mcp.tool(description="Tek hissenin domain sonucu. domain verilmezse "
                         "TÜM domainler döner; compute=False yalnız canlı "
                         "kayıtlara bakar, True eksikleri izole hesaplar "
                         "(birkaç saniye sürebilir).")(tools.get_domain)
    mcp.tool(description="Tek hissenin Order Block bölgeleri "
                         "(aktif kalanlar + en yakın bull/bear export).")(
        tools.get_order_blocks)
    mcp.tool(description="Tek hissenin Stabil sonucu (günlük destek "
                         "lifecycle, rol hazır oluşu, son bar davranışı, "
                         "trend bağlamı).")(tools.get_stabil)
    mcp.tool(description="Tek hissenin Market Structure sonucu.")(
        tools.get_market_structure)
    mcp.tool(description="Tek hissenin FVG sonucu (1h'de atlanmış, "
                         "2h'de varsayılan kapalı dönebilir).")(tools.get_fvg)
    mcp.tool(description="Tek hissenin hacim katılımı (RVOL) sonucu.")(
        tools.get_volume_participation)
    mcp.tool(description="Bir hissenin HER ŞEYİ: formasyon + kart + mum "
                         "özeti/barları + TÜM domainler (OB, Stabil, MS, "
                         "FVG, hacim) + KAP. timeframe verilirse eksik "
                         "domainler hesaplanır.")(tools.get_symbol_detail)


def _kaynaklari_kaydet(mcp: Any) -> None:
    @mcp.resource("bot://status", description="Bot sağlık ve tarama özeti (JSON).")
    def _bot_durumu() -> str:
        return json.dumps(tools.bot_status(), ensure_ascii=False)

    @mcp.resource("formation://{symbol}/{timeframe}",
                  description="Tek formasyonun kaydı (JSON).")
    def _formasyon(symbol: str, timeframe: str) -> str:
        return json.dumps(tools.get_formation(symbol, timeframe),
                          ensure_ascii=False)

    @mcp.resource("kap://{symbol}",
                  description="Tek hissenin güncel KAP bağlamı (JSON).")
    def _kap(symbol: str) -> str:
        return json.dumps(tools.get_kap_context(symbol), ensure_ascii=False)

    @mcp.resource("panel://current",
                  description="Güncel /panel metni.")
    def _panel() -> str:
        sonuc = tools.get_panel("")
        return str(sonuc.get("panel") or sonuc.get("aciklama") or "")


def get_mcp():
    """FastMCP örneklemesini (tembel) kurar ve araçları bir kez kaydeder."""
    global _MCP
    if _MCP is None:
        from mcp.server.fastmcp import FastMCP

        _MCP = FastMCP(
            "formation-bot",
            instructions=(
                "Formation-Bot'un salt-okuma MCP kapısı. Bütün araçlar "
                "yalnız okur; veri yoksa istisna yerine durum etiketi "
                "(yok/hazir_degil/hata) döner. Zaman dilimleri: 1h,2h,4h,1d "
                "(1s/2s/4s/1g yazımı da kabul edilir)."),
            host="127.0.0.1",
            port=int(config.MCP_IC_PORT),
            stateless_http=True,
            json_response=True,
            log_level="WARNING",
        )
        _araclari_kaydet(_MCP)
        _kaynaklari_kaydet(_MCP)
    return _MCP


def mcp_durumu() -> dict:
    return {
        "aktif": _SUNUCU is not None and _KONUYU is not None
                 and _KONUYU.is_alive(),
        "ic_port": int(config.MCP_IC_PORT),
        "token_tanimli": bool(config.MCP_TOKEN),
    }


def start_mcp_server() -> bool:
    """İç MCP sunucusunu localhost'ta başlatır. Token yoksa başlamaz."""
    global _SUNUCU, _KONUYU
    if not config.mcp_enabled():
        logger.info("MCP kapalı (MCP_TOKEN tanımlı değil); /mcp yolu kapalı.")
        return False
    if _SUNUCU is not None and _KONUYU is not None and _KONUYU.is_alive():
        return True
    try:
        import uvicorn

        uygulama = get_mcp().streamable_http_app()
        sunucu = uvicorn.Server(uvicorn.Config(
            uygulama, host="127.0.0.1", port=int(config.MCP_IC_PORT),
            log_level="warning", access_log=False))
        konu = threading.Thread(
            target=lambda: asyncio.run(sunucu.serve()),
            name="mcp-ic-sunucu", daemon=True)
        konu.start()
    except Exception as exc:  # noqa: BLE001 - MCP arızası botu durdurmaz
        logger.warning("MCP sunucusu başlatılamadı: %s", type(exc).__name__)
        _SUNUCU = None
        _KONUYU = None
        return False
    _SUNUCU = sunucu
    _KONUYU = konu
    # Hazır olana kadar kısa bekleme (proxy ilk istekte 503 vermesin).
    for _ in range(50):
        if not konu.is_alive():
            logger.warning("MCP sunucu konusu erken sonlandı (port %s).",
                           config.MCP_IC_PORT)
            _SUNUCU = None
            _KONUYU = None
            return False
        try:
            with socket.create_connection(
                    ("127.0.0.1", int(config.MCP_IC_PORT)), timeout=0.2):
                break
        except OSError:
            konu.join(timeout=0.1)
    logger.info(
        "MCP iç sunucusu 127.0.0.1:%s üzerinde başladı (salt-okuma, "
        "dış erişim /mcp proxy + token ile).", config.MCP_IC_PORT)
    return True


def stop_mcp_server() -> None:
    global _SUNUCU, _KONUYU
    sunucu, konu = _SUNUCU, _KONUYU
    _SUNUCU = None
    _KONUYU = None
    if sunucu is not None:
        try:
            sunucu.should_exit = True
        except Exception:  # noqa: BLE001 - kapanışta sorun çıkarma
            logger.debug("MCP sunucusu kapatılamadı.")
    if konu is not None:
        konu.join(timeout=5)
