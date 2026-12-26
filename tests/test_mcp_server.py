"""Dış MCP kapısı: salt-okuma araçları, token kapısı ve HTTP proxy.

Ağ yalnız localhost'a çıkar (iç sunucu + health proxy aynı süreçte
geçici portlarda). Hiçbir test Telegram'a veya dış servise gitmez.
"""

from __future__ import annotations

import asyncio
import json
import socket
import time
import urllib.error
import urllib.request
from datetime import timedelta

import pandas as pd
import pytest

import config
from bot import mcp_server, mcp_tools as tools, mcp_actions as actions


def _serbest_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _kayit(stock="THYAO", tf="4h", **ek):
    kayit = {
        "stock": stock,
        "timeframe": tf,
        "state": "KIRILIM_TEYITLI",
        "quality": 82.0,
        "pattern_name": "Yükselen Üçgen",
        "bar_kapanis": "2026-12-06T13:00:00+03:00",
    }
    kayit.update(ek)
    return kayit


# ---------------------------------------------------------------------------
# Araç kataloğu ve salt-okuma sözleşmesi
# ---------------------------------------------------------------------------

def test_arac_listesi_dondurulmus_ve_yetki_siniri():
    adlar = {t.name for t in asyncio.run(mcp_server.get_mcp().list_tools())}
    okuma = {
        "bot_status", "scan_status", "get_universe", "list_formations",
        "get_formation", "get_card", "get_panel", "get_candles",
        "get_domain_outputs", "get_kap_context", "get_kap_recent",
        "build_ai_packet", "get_karne", "get_backtest", "get_breadth",
        "list_notes", "get_forward_summary",
        "list_domains", "list_domain_results", "get_domain",
        "get_order_blocks", "get_stabil", "get_market_structure",
        "get_fvg", "get_volume_participation", "get_symbol_detail",
        # Structured note + asenkron job sorguları da salt okumadır.
        "get_note", "get_action_status", "list_action_jobs",
    }
    islem = {
        "request_scan", "run_ai_analysis", "generate_chart",
        "create_note", "set_note_result", "delete_note",
    }
    assert adlar == okuma | islem
    # Eski salt-okuma sözleşmesi hâlâ geçerli: read araç adlarında yazma fiili yok.
    yazma_eki = ("send", "gonder", "sil", "olustur", "tetikle", "yaz",
                 "delete", "update", "create", "post")
    assert not any(ek in ad for ad in okuma for ek in yazma_eki)
    # Yeni yetkiler ayrı ve açık bir katalogda; gizli/dinamik yazma aracı yok.
    assert islem == {
        "request_scan", "run_ai_analysis", "generate_chart",
        "create_note", "set_note_result", "delete_note",
    }


def test_token_tanimli_degilse_kapi_kapali(monkeypatch):
    monkeypatch.setattr(config, "MCP_TOKEN", "")
    mcp_server.stop_mcp_server()
    try:
        assert tools.bot_status()["mcp"]["aktif"] is False
        assert mcp_server.start_mcp_server() is False
    finally:
        mcp_server.stop_mcp_server()


def test_sir_sizintisi_yok(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "FAKE_TELEGRAM_TOKEN_999")
    monkeypatch.setattr(config, "MCP_TOKEN", "FAKE_MCP_TOKEN_999")
    cikti = json.dumps(
        {**tools.bot_status(), **tools.get_universe()}, ensure_ascii=False)
    assert "FAKE_TELEGRAM_TOKEN_999" not in cikti
    assert "FAKE_MCP_TOKEN_999" not in cikti


def test_port_isgali_sahte_hazirlik_dongusu_olusturmaz(monkeypatch):
    """Başka bir dinleyici portu almışsa start=False ve aktif=False olmalı."""
    ic_port = _serbest_port()
    monkeypatch.setattr(config, "MCP_TOKEN", "test-token-123")
    monkeypatch.setattr(config, "MCP_IC_PORT", ic_port)
    monkeypatch.setattr(mcp_server, "_BASLANGIC_BEKLEME_SN", 0.4)
    mcp_server.stop_mcp_server()
    with socket.socket() as isgal:
        isgal.bind(("127.0.0.1", ic_port))
        isgal.listen()
        try:
            assert mcp_server.start_mcp_server() is False
            durum = mcp_server.mcp_durumu()
            assert durum["aktif"] is False
            assert durum["hedef"] == f"127.0.0.1:{ic_port}"
            assert durum["son_hata"]
        finally:
            mcp_server.stop_mcp_server()


def test_coken_ic_sunucu_taze_instance_ile_restart_edilir(monkeypatch):
    """FastMCP session manager tek kullanımlıktır; restart taze app ister."""
    ic_port = _serbest_port()
    monkeypatch.setattr(config, "MCP_TOKEN", "test-token-123")
    monkeypatch.setattr(config, "MCP_IC_PORT", ic_port)
    monkeypatch.setattr(mcp_server, "_BASLANGIC_BEKLEME_SN", 3)
    mcp_server.stop_mcp_server()
    try:
        assert mcp_server.start_mcp_server() is True
        eski_konu = mcp_server._KONUYU
        eski_app = mcp_server._MCP
        mcp_server._SUNUCU.should_exit = True
        bitis = time.monotonic() + 6
        while time.monotonic() < bitis:
            if (mcp_server._KONUYU is not None
                    and mcp_server._KONUYU is not eski_konu
                    and mcp_server.mcp_durumu()["aktif"]):
                break
            time.sleep(0.1)
        else:
            pytest.fail("İç MCP sunucusu denetçi tarafından yeniden başlatılmadı")
        assert mcp_server._MCP is not eski_app
    finally:
        mcp_server.stop_mcp_server()


# ---------------------------------------------------------------------------
# Formasyon araçları: kayıtlı / olmayan / hazır değil ayrımı
# ---------------------------------------------------------------------------

def test_list_formations_filtre_ve_bos(monkeypatch):
    monkeypatch.setattr(tools, "_canli_formasyonlar",
                        lambda: [_kayit(tf="1h"), _kayit(tf="4h", quality=40.0),
                                 _kayit(stock="GARAN", quality=90.0)])
    sonuc = tools.list_formations(symbol="thyao.is", timeframe="4S")
    assert sonuc["durum"] == "var" and sonuc["adet"] == 1
    assert sonuc["kayitlar"][0]["timeframe"] == "4h"
    assert tools.list_formations(min_quality=85)["adet"] == 1
    assert tools.list_formations(symbol="ZZZZ")["durum"] == "yok"
    assert tools.list_formations(timeframe="3h")["durum"] == "hata"


def test_list_formations_ozet_kalite_sirasi_ve_50(monkeypatch):
    # 50 hisse tek çağrıda; özet durum/kalite/sıkışma/simetri taşır.
    kayitlar = [
        _kayit(stock=f"H{i:02d}", quality=float(40 + i),
               contraction=0.30 + i * 0.01,
               slope_shape_score=float(50 + i),
               geometry_score=float(55 + i),
               touch_score=float(60 + i),
               upper_touches=2, lower_touches=3, age_bars=10,
               break_strength=float(70 + i),
               critical_price=100.0 + i,
               candle_close_price=101.0 + i)
        for i in range(50)
    ]
    monkeypatch.setattr(tools, "_canli_formasyonlar", lambda: kayitlar)
    sonuc = tools.list_formations(limit=50, ozet=True)
    assert sonuc["durum"] == "var" and sonuc["adet"] == 50
    assert sonuc["dönen"] == 50 and "kayitlar" not in sonuc
    assert len(sonuc["ozet"]) == 50
    # Kalite sırası: en yüksek önce.
    assert sonuc["ozet"][0]["sembol"] == "H49"
    assert sonuc["ozet"][0]["quality"] == 89.0
    assert sonuc["ozet"][-1]["sembol"] == "H00"
    ilk = sonuc["ozet"][0]
    assert ilk["state"] == "KIRILIM_TEYITLI"
    assert ilk["contraction"] == 0.30 + 49 * 0.01
    assert ilk["slope_shape_score"] == 99.0
    assert ilk["geometry_score"] == 104.0
    assert ilk["touch_score"] == 109.0
    assert ilk["upper_touches"] == 2 and ilk["lower_touches"] == 3
    # Eski kayıtta alt puan yoksa None (uydurma yok).
    monkeypatch.setattr(tools, "_canli_formasyonlar", lambda: [_kayit()])
    eski = tools.list_formations(ozet=True)["ozet"][0]
    assert eski["slope_shape_score"] is None
    assert eski["contraction"] is None
    # Kalite kaydı yoksa filtre/sıralama 0 kullanır ama özet uydurmaz.
    monkeypatch.setattr(tools, "_canli_formasyonlar",
                        lambda: [{"stock": "ESKI", "timeframe": "4h"}])
    assert tools.list_formations(ozet=True)["ozet"][0]["quality"] is None


def test_get_formation_mevcut_tf_ve_coklu_kayit(monkeypatch):
    monkeypatch.setattr(tools, "_canli_formasyonlar",
                        lambda: [_kayit(tf="1h"), _kayit(tf="4h")])
    eksik = tools.get_formation("THYAO", "2h")
    assert eksik["durum"] == "yok" and eksik["mevcut_tf"] == ["1h", "4h"]
    hepsi = tools.get_formation("THYAO")
    assert hepsi["durum"] == "var" and len(hepsi["kayitlar"]) == 2
    tek = tools.get_formation("THYAO", "4h")
    assert tek["durum"] == "var" and tek["kayit"]["timeframe"] == "4h"
    assert tools.get_formation("..")["durum"] == "hata"


class _SahteNotifier:
    def format_message(self, kayit):
        return f"KART {kayit.get('stock_name', kayit.get('stock'))} {kayit.get('timeframe')}"


def test_get_card_hazir_degil_ve_var(monkeypatch):
    monkeypatch.setattr(tools, "_canli_formasyonlar", lambda: [_kayit()])
    monkeypatch.setattr(tools, "_notifier", lambda: None)
    assert tools.get_card("THYAO", "4h")["durum"] == "hazir_degil"
    monkeypatch.setattr(tools, "_notifier", lambda: _SahteNotifier())
    sonuc = tools.get_card("THYAO", "4h")
    assert sonuc["durum"] == "var" and "KART THYAO 4h" in sonuc["kart"]
    assert tools.get_card("THYAO", "1h")["durum"] == "yok"


# ---------------------------------------------------------------------------
# Mumlar ve AI paketi
# ---------------------------------------------------------------------------

def _mum_cerceve(bar: int = 12) -> pd.DataFrame:
    idx = pd.date_range("2026-12-01 10:00", periods=bar, freq="h",
                        tz="Europe/Istanbul")
    fiyat = [100.0 + i for i in range(bar)]
    return pd.DataFrame(
        {"open": fiyat, "high": [f + 1 for f in fiyat],
         "low": [f - 1 for f in fiyat], "close": fiyat,
         "volume": [1000.0] * bar}, index=idx)


class _SahteDeque:
    def __init__(self, frame):
        self._frame = frame

    def to_dataframe(self, stock):
        return self._frame

    def to_gunluk_dataframe(self, stock):
        return None


def test_get_candles_var_yok_ve_hazir_degil(monkeypatch):
    frame = _mum_cerceve()
    monkeypatch.setattr(tools, "_deque_yoneticisi", lambda: None)
    assert tools.get_candles("THYAO", "1h")["durum"] == "hazir_degil"

    monkeypatch.setattr(tools, "_deque_yoneticisi", lambda: _SahteDeque(frame))
    sonuc = tools.get_candles("THYAO", "1s", limit=3)
    assert sonuc["durum"] == "var" and sonuc["donen_bar"] == 3
    assert sonuc["barlar"][-1]["close"] == 111.0
    kesim = tools.get_candles("THYAO", "1h", as_of="2026-12-01T12:30:00+03:00")
    assert kesim["durum"] == "var" and kesim["toplam_bar"] == 3

    bos = _SahteDeque(frame.iloc[0:0])
    monkeypatch.setattr(tools, "_deque_yoneticisi", lambda: bos)
    assert tools.get_candles("THYAO", "1h")["durum"] == "yok"


def test_build_ai_packet_yetersiz_ve_hisse_disi(monkeypatch):
    monkeypatch.setattr(tools, "_deque_yoneticisi",
                        lambda: _SahteDeque(_mum_cerceve(3)))
    sonuc = tools.build_ai_packet("THYAO", "4h")
    assert sonuc["durum"] == "yok" and "mum yok" in sonuc["aciklama"]
    assert tools.build_ai_packet("XU100", "4h")["durum"] == "hata"
    monkeypatch.setattr(tools, "_deque_yoneticisi", lambda: None)
    assert tools.build_ai_packet("THYAO")["durum"] == "hazir_degil"


# ---------------------------------------------------------------------------
# KAP: nedensellik ve arşiv yokken dürüst yok
# ---------------------------------------------------------------------------

def test_get_kap_context_arsiv_yok_ve_nedensellik(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from kap import DisclosureStub, make_candidate, open_archive

    db = tmp_path / "kap.sqlite"
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    monkeypatch.setattr(config, "KAP_ARSIV_YOLU", str(db))
    assert tools.get_kap_context("THYAO")["durum"] == "yok"

    pub = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)
    stub = DisclosureStub(
        index=940001, published_at=pub, title="THYAO", subject="Sözleşme",
        summary="Yeni uçuş anlaşması imzalanmıştır.", disclosure_class="ODA",
        tickers=("THYAO",), member_oid="oid-thyao", minute_precision=False)
    with open_archive(db, writable=True) as arsiv:
        assert arsiv.record(make_candidate(stub, ticker="THYAO"),
                            origin="kap_arsiv", known_at=pub + timedelta(minutes=5),
                            topic="sirket_aciklamasi",
                            quote="Yeni uçuş anlaşması imzalanmıştır.") == "hazir"

    erken = tools.get_kap_context("THYAO", as_of="2026-12-06T11:00:00+03:00")
    assert erken["durum"] == "yok"  # 11:00 TRT = 08:00 UTC, yayından önce
    sonra = tools.get_kap_context("THYAO", as_of="2026-12-06T15:00:00+03:00")
    assert sonra["durum"] == "var"
    assert "anlaşması" in json.dumps(sonra["sonuc"], ensure_ascii=False)


# ---------------------------------------------------------------------------
# HTTP: health proxy + token + gerçek JSON-RPC akışı (localhost)
# ---------------------------------------------------------------------------

def _post(url: str, payload: dict, token: str | None = None):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json",
                 "Accept": "application/json"})
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


_INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"}}}


@pytest.fixture
def http_uc(monkeypatch):
    from health_server import start_render_health_server

    ic_port = _serbest_port()
    monkeypatch.setattr(config, "MCP_TOKEN", "test-token-123")
    monkeypatch.setattr(config, "MCP_IC_PORT", ic_port)
    monkeypatch.setattr(config, "MCP_ACTIONS_ENABLED", False)
    mcp_server.stop_mcp_server()
    assert mcp_server.start_mcp_server()
    srv = start_render_health_server({
        "PORT": "0", "MCP_TOKEN": "test-token-123",
        "MCP_IC_PORT": str(ic_port), "HEALTH_RATE_LIMIT_PER_MIN": "1000",
    })
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        srv.shutdown()
        srv.server_close()
        mcp_server.stop_mcp_server()


def test_http_proxy_auth_ve_tools_call(http_uc):
    assert _post(f"{http_uc}/mcp", _INIT)[0] == 401
    assert _post(f"{http_uc}/mcp", _INIT, "yanlis")[0] == 401
    kod, govde = _post(f"{http_uc}/mcp", _INIT, "test-token-123")
    assert kod == 200 and govde["result"]["serverInfo"]["name"] == "formation-bot"

    kod, govde = _post(f"{http_uc}/mcp",
                       {"jsonrpc": "2.0", "id": 2, "method": "tools/list",
                        "params": {}}, "test-token-123")
    assert kod == 200
    adlar = {t["name"] for t in govde["result"]["tools"]}
    assert "list_formations" in adlar and "build_ai_packet" in adlar

    kod, govde = _post(f"{http_uc}/mcp",
                       {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                        "params": {"name": "get_universe", "arguments": {}}},
                       "test-token-123")
    assert kod == 200
    metin = govde["result"]["content"][0]["text"]
    assert "THYAO" in metin
    assert "request_scan" in adlar


def test_http_opt_in_action_job_flow(http_uc, monkeypatch):
    """Gerçek JSON-RPC proxy'si opt-in job kabulünü ve polling'i doğrular."""
    actions.reset_action_manager_for_tests()

    def _call(name, arguments):
        kod, govde = _post(
            f"{http_uc}/mcp",
            {"jsonrpc": "2.0", "id": 99, "method": "tools/call",
             "params": {"name": name, "arguments": arguments}},
            "test-token-123")
        assert kod == 200, govde
        return json.loads(govde["result"]["content"][0]["text"])

    try:
        kapali = _call("request_scan", {"symbols": ["THYAO"]})
        assert kapali["hata_tipi"] == "mcp_islemleri_kapali"

        monkeypatch.setattr(config, "MCP_ACTIONS_ENABLED", True)
        monkeypatch.setattr(config, "ACTIVE_STOCKS", ["THYAO"])
        monkeypatch.setattr(
            actions, "_scan_islemi",
            lambda _job_id, _params: {"durum": "var", "scan": {"status": "tamamlandi"}})
        accepted = _call("request_scan", {"symbols": ["THYAO"]})
        assert accepted["durum"] == "var" and accepted["job_id"]
        final = _call("get_action_status", {"job_id": accepted["job_id"]})
        # Daemon iş parçacığı hemen bitebilir; kısa polling ile kesinleştir.
        for _ in range(100):
            if final.get("islem_durumu") in {"tamamlandi", "hata"}:
                break
            time.sleep(0.01)
            final = _call("get_action_status", {"job_id": accepted["job_id"]})
        assert final["islem_durumu"] == "tamamlandi"
        assert final["sonuc"]["scan"]["status"] == "tamamlandi"
    finally:
        actions.reset_action_manager_for_tests()


def test_http_token_yokken_mcp_404():
    from health_server import start_render_health_server

    srv = start_render_health_server({
        "PORT": "0", "HEALTH_RATE_LIMIT_PER_MIN": "1000"})
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/mcp"
        kod, govde = _post(url, _INIT, "herhangi-bir-token")
        assert kod == 404
        assert "MCP_TOKEN" in govde.get("error", "")
    finally:
        srv.shutdown()
        srv.server_close()


def test_mcp_options_preflight_204(monkeypatch):
    from health_server import start_render_health_server

    srv = start_render_health_server({
        "PORT": "0", "MCP_TOKEN": "test-token-123", "MCP_IC_PORT": "1",
        "HEALTH_RATE_LIMIT_PER_MIN": "0",
    })
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{srv.server_address[1]}/mcp", method="OPTIONS")
        with urllib.request.urlopen(req, timeout=2) as response:
            assert response.status == 204
            assert response.read() == b""
    finally:
        srv.shutdown()
        srv.server_close()


def test_mcp_503_contains_target_and_redacted_last_error(monkeypatch):
    import health_server
    from health_server import start_render_health_server

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        ic_port = sock.getsockname()[1]
    monkeypatch.setattr(health_server, "MCP_PROXY_RETRY_SAYISI", 2)
    monkeypatch.setattr(health_server, "MCP_PROXY_RETRY_ARALIK_SN", 0)
    srv = start_render_health_server({
        "PORT": "0", "MCP_TOKEN": "test-token-123",
        "MCP_IC_PORT": str(ic_port), "HEALTH_RATE_LIMIT_PER_MIN": "0",
    })
    try:
        kod, govde = _post(
            f"http://127.0.0.1:{srv.server_address[1]}/mcp", _INIT,
            "test-token-123")
        assert kod == 503
        assert govde["hedef"] == f"127.0.0.1:{ic_port}"
        assert "ConnectionRefusedError" in govde["son_hata"]
        assert "test-token-123" not in json.dumps(govde)
    finally:
        srv.shutdown()
        srv.server_close()


def test_mcp_proxy_retries_only_cold_start_connection(monkeypatch):
    import health_server
    from health_server import start_render_health_server

    denemeler = []

    class SahteYanit:
        status = 200

        def read(self):
            return b'{"ok": true}'

        def getheaders(self):
            return [("Content-Type", "application/json")]

    GercekBaglanti = health_server.http.client.HTTPConnection

    class SahteBaglanti(GercekBaglanti):
        def __init__(self, host, port=None, *args, **kwargs):
            self._sahte = port is not None and int(port) == 1
            if self._sahte:
                denemeler.append((host, port, args, kwargs))
            else:
                # urllib'ın public health isteği gerçek bağlantı kullanmalı.
                super().__init__(host, port, *args, **kwargs)

        def request(self, *args, **kwargs):
            if not self._sahte:
                return super().request(*args, **kwargs)
            if len(denemeler) < 3:
                raise ConnectionRefusedError("cold start")
            return None

        def getresponse(self):
            if not self._sahte:
                return super().getresponse()
            return SahteYanit()

        def close(self):
            if not self._sahte:
                return super().close()
            return None

    http_client = health_server.http.client
    monkeypatch.setattr(http_client, "HTTPConnection", SahteBaglanti)
    monkeypatch.setattr(health_server, "MCP_PROXY_RETRY_SAYISI", 3)
    monkeypatch.setattr(health_server, "MCP_PROXY_RETRY_ARALIK_SN", 0)
    srv = start_render_health_server({
        "PORT": "0", "MCP_TOKEN": "test-token-123", "MCP_IC_PORT": "1",
        "HEALTH_RATE_LIMIT_PER_MIN": "0",
    })
    try:
        kod, govde = _post(
            f"http://127.0.0.1:{srv.server_address[1]}/mcp", _INIT,
            "test-token-123")
        assert kod == 200 and govde == {"ok": True}
        assert len(denemeler) == 3
    finally:
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# Domainler: katalog, liste, tekil domain ve toplu hisse ayrıntısı
# ---------------------------------------------------------------------------

from types import SimpleNamespace  # noqa: E402


def _domain_sonucu(domain="order_block", state="ACTIVE_OB", **ek):
    sonuc = SimpleNamespace(
        domain=domain,
        result=SimpleNamespace(state=state, direction=1,
                               reasons=("active_bull=1", "active_bear=0")),
        export={"bull": {"top": 310.0, "bottom": 305.0}},
        details={"records": [1, 2]},
        skipped=False, reason=None, error=None, data_quality="OK")
    for k, v in ek.items():
        setattr(sonuc, k, v)
    return sonuc


def test_list_domains_ve_list_domain_results(monkeypatch):
    katalog = tools.list_domains()
    assert katalog["adet"] == 5
    adlar = {d["ad"] for d in katalog["domainler"]}
    assert adlar == {"order_block", "stabil", "market_structure", "fvg",
                     "volume_participation"}

    defteri = {
        ("THYAO", "4h"): {
            "order_block": _domain_sonucu(),
            "stabil": _domain_sonucu(domain="stabil", state="READY"),
        },
        ("GARAN", "1h"): {"fvg": _domain_sonucu(domain="fvg", state="NO_FVG")},
    }
    monkeypatch.setattr(tools, "_tum_en_guncel_domainler", lambda: defteri)
    hepsi = tools.list_domain_results()
    assert hepsi["durum"] == "var" and hepsi["adet"] == 3
    tek = tools.list_domain_results(domain="order_block", symbol="thyao")
    assert tek["adet"] == 1 and tek["kayitlar"][0]["domain"] == "order_block"
    assert tools.list_domain_results(domain="boyle_yok")["durum"] == "hata"
    monkeypatch.setattr(tools, "_tum_en_guncel_domainler", lambda: {})
    assert tools.list_domain_results()["durum"] == "yok"


def test_get_domain_canli_ve_izole_yolu(monkeypatch):
    monkeypatch.setattr(
        tools, "_en_guncel_domain",
        lambda s, tf: {"order_block": _domain_sonucu()})
    tek = tools.get_order_blocks("THYAO", "4h")
    assert tek["durum"] == "var" and tek["kaynak"] == "canli_kayit"
    assert tek["sonuc"]["state"] == "ACTIVE_OB"

    # Canlı kayıt yoksa izole hesap devreye girer.
    monkeypatch.setattr(tools, "_en_guncel_domain", lambda s, tf: {})
    monkeypatch.setattr(
        tools, "_izole_domain_sonuclari",
        lambda s, tf: {"order_block": _domain_sonucu()})
    hesapli = tools.get_order_blocks("THYAO", "4h")
    assert hesapli["durum"] == "var" and hesapli["kaynak"] == "izole_hesap"

    # Hesap yoksa dürüst yok.
    monkeypatch.setattr(tools, "_izole_domain_sonuclari", lambda s, tf: {})
    assert tools.get_order_blocks("THYAO", "4h")["durum"] == "yok"
    assert tools.get_domain("THYAO", "4h", domain="bilinmeyen")["durum"] == "hata"


def test_get_stabil_detaylari_budandi(monkeypatch):
    davranislar = [SimpleNamespace(bar_index=i) for i in range(12)]
    stabil = _domain_sonucu(
        domain="stabil", state=None,
        details={"bar_behaviors": davranislar,
                 "latest_behavior": {"reclaim_kind": "intrabar_sweep_reclaim"},
                 "latest_support_relation": "destek üstünde",
                 "support_snapshot": {"level": 305.0},
                 "trend_context": {"daily": "ADVANCE"}})
    monkeypatch.setattr(tools, "_en_guncel_domain",
                        lambda s, tf: {"stabil": stabil})
    sonuc = tools.get_stabil("THYAO", "4h")
    assert sonuc["durum"] == "var"
    detaylar = sonuc["sonuc"]["details"]
    assert detaylar["bar_behaviors_adet"] == 12
    assert len(detaylar["bar_behaviors"]) == 5
    assert detaylar["latest_behavior"]["reclaim_kind"] == "intrabar_sweep_reclaim"


def test_get_domain_tumu_ve_get_symbol_detail(monkeypatch):
    monkeypatch.setattr(
        tools, "_en_guncel_domain",
        lambda s, tf: {"order_block": _domain_sonucu(),
                       "stabil": _domain_sonucu(domain="stabil", state=None)})
    tumu = tools.get_domain("THYAO", "4h", compute=False)
    assert tumu["durum"] == "var"
    assert set(tumu["domainler"]) == {"order_block", "stabil"}
    assert "market_structure" in tumu["eksik_domainler"]

    monkeypatch.setattr(tools, "_canli_formasyonlar", lambda: [_kayit(tf="4h")])
    monkeypatch.setattr(tools, "_notifier", lambda: _SahteNotifier())
    monkeypatch.setattr(tools, "_deque_yoneticisi", lambda: None)
    ayrinti = tools.get_symbol_detail("THYAO", "4h")
    assert ayrinti["durum"] == "var"
    bolum = ayrinti["bolumler"]["4h"]
    assert bolum["formasyon"]["durum"] == "var"
    assert bolum["order_block"]["state"] == "ACTIVE_OB"
    assert bolum["stabil"]["domain"] == "stabil"
    assert bolum["mumlar"]["durum"] == "hazir_degil"

    # Her şey yokken toplu ayrıntı da dürüstçe yok döner.
    monkeypatch.setattr(tools, "_canli_formasyonlar", lambda: [])
    monkeypatch.setattr(tools, "_en_guncel_domain", lambda s, tf: {})
    monkeypatch.setattr(tools, "_izole_domain_sonuclari", lambda s, tf: {})
    bos = tools.get_symbol_detail("THYAO", "4h")
    assert bos["durum"] == "yok"
