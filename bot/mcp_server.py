"""MCP sunucusu: okuma araçları, opt-in işlemler ve yaşam döngüsü.

Dış dünya `/mcp` yoluna yalnız `health_server.py` proxy'si ve `MCP_TOKEN`
kapısından erişir; bu modülün sunucusu yalnız localhost'ta dinler. Token
tanımlı değilse sunucu hiç başlamaz (varsayılan kapalı). İşlem araçları ayrıca
``MCP_ACTIONS_ENABLED=1`` ister. Ayrıntı ve kullanım kılavuzu:
docs/mimari/MCP_KULLANIMI.md
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import sys
import threading
import time
from typing import Any

import config
from bot import mcp_tools as tools
from bot import mcp_actions as actions

logger = logging.getLogger(__name__)

_MCP: Any = None
_SUNUCU: Any = None
_KONUYU: threading.Thread | None = None
_YONETICI: threading.Thread | None = None
_KILIT = threading.RLock()
_DURDUR = threading.Event()
_SON_HATA: str | None = None
_MCP_IC_HOST = "127.0.0.1"
_BASLANGIC_BEKLEME_SN = 5.0
_YONETICI_CONTROLLER_WAIT_SN = 1.0


def _kapanis_istendi() -> bool:
    from config import shutdown_requested

    return shutdown_requested()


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


def _islem_araclarini_kaydet(mcp: Any) -> None:
    """Yazma araçları kayıtlı ama kapalıysa fail-closed; yetki anlık okunur."""
    mcp.tool(description="Ana tarama döngüsüne tam evren veya açık hisse listesi "
                         "alır. symbols=null tam evren; sonuç job_id ile sorulur. "
                         "Yalnız MCP_ACTIONS_ENABLED=1 iken çalışır.")(actions.request_scan)
    mcp.tool(description="Gerçek çoklu zaman dilimli AI analizini arka planda "
                         "çalıştırır; metni MCP yanıtına alır, Telegram'a göndermez. "
                         "Yalnız MCP_ACTIONS_ENABLED=1 iken çalışır.")(actions.run_ai_analysis)
    mcp.tool(description="Tek TF grafik PNG'sini mevcut /grafik motoruyla üretir; "
                         "base64 olarak döner, Telegram'a göndermez. detail=false sade "
                         "görünümdür. Yalnız MCP_ACTIONS_ENABLED=1 iken çalışır.")(actions.generate_chart)
    mcp.tool(description="Beklenti notu oluşturur ve kaydı doğrular; horizon örnek: "
                         "'3 gün'. Yalnız MCP_ACTIONS_ENABLED=1 ve NOT_AKTIF=1 iken çalışır.")(actions.create_note)
    mcp.tool(description="Beklenti notunu oldu veya olmadı olarak işaretler.")(actions.set_note_result)
    mcp.tool(description="Beklenti notunu kalıcı defterden siler.")(actions.delete_note)
    mcp.tool(description="Tek beklenti notunun structured JSON kaydını döner.")(actions.get_note)
    mcp.tool(description="Asenkron MCP işleminin job_id ile güncel durumunu ve "
                         "sonucunu döner; salt okuma.")(actions.get_action_status)
    mcp.tool(description="Bellekteki MCP job geçmişini listeler; action filtresi ve "
                         "include_completed=false ile yalnız canlı işleri gösterir.")(actions.list_action_jobs)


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
                "Formation-Bot MCP kapısı. Veri araçları salt-okunur; işlem "
                "araçları yalnız MCP_ACTIONS_ENABLED=1 ile etkinleşir ve asenkron "
                "job_id/get_action_status ile takip edilir. Veri yoksa istisna "
                "yerine durum etiketi (yok/hazir_degil/hata) döner. Zaman "
                "dilimleri: 1h,2h,4h,1d (1s/2s/4s/1g yazımı da kabul edilir)."),
            host="127.0.0.1",
            port=int(config.MCP_IC_PORT),
            stateless_http=True,
            json_response=True,
            log_level="WARNING",
        )
        _araclari_kaydet(_MCP)
        _islem_araclarini_kaydet(_MCP)
        _kaynaklari_kaydet(_MCP)
    return _MCP


def _hata_metni(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"[:500]


def _sunucu_calistir(sunucu: Any) -> None:
    """Uvicorn hatasını denetçiye görünür kıl; normal kapanışta hata yazma."""
    global _SON_HATA
    try:
        asyncio.run(sunucu.serve())
    except BaseException as exc:  # noqa: BLE001 - uvicorn bind SystemExit da dahil
        with _KILIT:
            if _KONUYU is threading.current_thread() and not _DURDUR.is_set():
                _SON_HATA = _hata_metni(exc)
                logger.warning("MCP iç sunucusu hata verdi: %s", _SON_HATA)
    finally:
        with _KILIT:
            if (_KONUYU is threading.current_thread()
                    and not _DURDUR.is_set() and _SON_HATA is None):
                _SON_HATA = "Sunucu beklenmedik şekilde sona erdi"


def _sunucu_hazir(sunucu: Any, konu: threading.Thread | None) -> bool:
    """Yalnız thread canlılığı değil; uvicorn ve gerçek socket hazırlığını kontrol et."""
    if sunucu is None or konu is None or not konu.is_alive():
        return False
    # Uvicorn, bind ve uygulama startup'ı tamamlanmadan started=True yapmaz.
    # Bu kontrol, aynı portta başka bir dinleyici varken sahte başarıyı önler.
    if not getattr(sunucu, "started", False):
        return False
    try:
        with socket.create_connection(
                (_MCP_IC_HOST, int(config.MCP_IC_PORT)), timeout=0.2):
            return True
    except (OSError, TypeError, ValueError):
        return False


def _yeni_sunucu_ve_konu() -> tuple[Any, threading.Thread]:
    global _MCP
    if _kapanis_istendi():
        raise RuntimeError("kapanis_istendi")
    import uvicorn

    # StreamableHTTPSessionManager instance başına yalnız bir kez çalıştırılır.
    # Cached app'i tekrar kullanmak restart'ta startup RuntimeError üretir.
    _MCP = None
    uygulama = get_mcp().streamable_http_app()
    sunucu = uvicorn.Server(uvicorn.Config(
        uygulama, host=_MCP_IC_HOST, port=int(config.MCP_IC_PORT),
        log_level="warning", access_log=False))
    konu = threading.Thread(
        target=_sunucu_calistir, args=(sunucu,),
        name="mcp-ic-sunucu", daemon=True)
    return sunucu, konu


def _yonetici_dongu() -> None:
    """İç sunucunun tek sahibi; beklenmedik çıkışta aynı localhost portunu yeniler.

    MCP opsiyonel bir kapıdır; eksik bir runtime bağımlılığı botun ana döngüsünü
    düşürmemeli ama her saniye aynı traceback/uyarıyı da üretmemelidir. Başlatma
    hataları üstel geri çekilmeyle yeniden denenir, aynı hata yalnızca ilk kez
    warning seviyesinde yazılır. Bağımlılık build aşamasında doğrudan
    `requirements-deploy.txt` ile doğrulandığı için bu yol yalnızca savunmadır.
    """
    global _SUNUCU, _KONUYU, _SON_HATA
    retry_wait = _YONETICI_CONTROLLER_WAIT_SN
    son_baslatma_hatasi = None
    while not _DURDUR.is_set() and not _kapanis_istendi():
        bekleme = _YONETICI_CONTROLLER_WAIT_SN
        with _KILIT:
            if _DURDUR.is_set() or _kapanis_istendi():
                break
            if config.mcp_enabled() and (
                    _KONUYU is None or not _KONUYU.is_alive()):
                try:
                    sunucu, konu = _yeni_sunucu_ve_konu()
                    _SUNUCU = sunucu
                    _KONUYU = konu
                    _SON_HATA = None
                    son_baslatma_hatasi = None
                    retry_wait = _YONETICI_CONTROLLER_WAIT_SN
                    if _kapanis_istendi():
                        sunucu.should_exit = True
                        return
                    konu.start()
                except Exception as exc:  # noqa: BLE001 - retry botu düşürmesin
                    _SUNUCU = None
                    _KONUYU = None
                    _SON_HATA = _hata_metni(exc)
                    bekleme = retry_wait
                    retry_wait = min(max(retry_wait * 2, _YONETICI_CONTROLLER_WAIT_SN), 60.0)
                    if _SON_HATA != son_baslatma_hatasi:
                        ek = ""
                        if isinstance(exc, ModuleNotFoundError):
                            ek = (
                                " — canlı build için `bash scripts/"
                                "install_deploy_dependencies.sh` çalıştırılmalı"
                            )
                        logger.warning(
                            "MCP iç sunucusu başlatılamadı: %s%s", _SON_HATA, ek)
                        son_baslatma_hatasi = _SON_HATA
                    else:
                        logger.debug(
                            "MCP iç sunucusu yeniden başlatma bekliyor (%ss): %s",
                            int(bekleme), _SON_HATA,
                        )
        _DURDUR.wait(bekleme)


def mcp_durumu() -> dict:
    with _KILIT:
        sunucu, konu, son_hata = _SUNUCU, _KONUYU, _SON_HATA
    port = int(config.MCP_IC_PORT)
    return {
        "aktif": bool(config.mcp_enabled() and _sunucu_hazir(sunucu, konu)),
        "ic_port": port,
        "hedef": f"{_MCP_IC_HOST}:{port}",
        "token_tanimli": bool(config.MCP_TOKEN),
        "mod": "okuma_islem" if getattr(config, "MCP_ACTIONS_ENABLED", False) else "salt_okuma",
        "islemler_aktif": bool(getattr(config, "MCP_ACTIONS_ENABLED", False)),
        "islem_isleri": actions.action_active_count(),
        "son_hata": son_hata,
    }


def start_mcp_server() -> bool:
    """İç MCP sunucusunu denetçi altında başlatır ve gerçek hazırlığını bekler."""
    global _YONETICI
    if _kapanis_istendi():
        return False
    if not config.mcp_enabled():
        logger.info("MCP kapalı (MCP_TOKEN tanımlı değil); /mcp yolu kapalı.")
        return False
    with _KILIT:
        if _kapanis_istendi():
            return False
        if _DURDUR.is_set():
            # Önceki stop hâlâ denetçisini kapatıyorsa aynı Event'i erken açmayız.
            if _YONETICI is not None and _YONETICI.is_alive():
                return False
            _DURDUR.clear()
        if _YONETICI is None or not _YONETICI.is_alive():
            _YONETICI = threading.Thread(
                target=_yonetici_dongu, name="mcp-ic-yonetici", daemon=True)
            _YONETICI.start()
        if _sunucu_hazir(_SUNUCU, _KONUYU):
            return True

    # Denetçi sunucuyu asenkron başlattığı için readiness'i bekle. Timeout
    # durumunda bot devam eder; denetçi retry etmeye devam eder.
    bitis = time.monotonic() + _BASLANGIC_BEKLEME_SN
    while time.monotonic() < bitis:
        with _KILIT:
            if _DURDUR.is_set() or _kapanis_istendi():
                return False
            if _sunucu_hazir(_SUNUCU, _KONUYU):
                logger.info(
                    "MCP iç sunucusu %s:%s üzerinde başladı (%s, "
                    "dış erişim /mcp proxy + token ile).",
                    _MCP_IC_HOST, config.MCP_IC_PORT,
                    "okuma+işlem" if getattr(config, "MCP_ACTIONS_ENABLED", False) else "salt-okuma")
                return True
        time.sleep(0.1)
    return False


def stop_mcp_server() -> None:
    global _SUNUCU, _KONUYU, _YONETICI
    _DURDUR.set()
    actions.action_manager_shutdown()
    with _KILIT:
        sunucu, konu, yonetici = _SUNUCU, _KONUYU, _YONETICI
    if sunucu is not None:
        try:
            sunucu.should_exit = True
        except Exception:  # noqa: BLE001 - kapanışta sorun çıkarma
            logger.debug("MCP sunucusu kapatılamadı.")
    if konu is not None and konu is not threading.current_thread():
        konu.join(timeout=5)
    if yonetici is not None and yonetici is not threading.current_thread():
        yonetici.join(timeout=7)
    with _KILIT:
        if _YONETICI is yonetici:
            _YONETICI = None
        if _KONUYU is konu:
            _SUNUCU = None
            _KONUYU = None
