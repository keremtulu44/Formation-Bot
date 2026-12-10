"""End-to-end live integration tests for AI alarm replacement, ApiWrapper cooldown protection,
fallback to plain card, unified /ai DM command, /health summary, and Render/deploy_check parity.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pandas as pd

import config
import deploy_check
import main as main_mod
from ai_prompt import (
    AIClientRouter,
    ApiWrapperClient,
    GeminiFreeClient,
    ai_health_summary,
    enrich_alarm_with_ai,
    run_manual_ai_analysis,
)
from bot.domain_alarm_service import DomainAlarmCandidate, dispatch_domain_alarm_candidates
from bot.stabil_service import StabilAlarmCandidate, dispatch_stabil_scan_candidates
from notifier import TelegramNotifier
from telegram_commands import ArkaPlanYaniti


#: alarm_focus_v1 sözleşmesi: kısa, olay-bağlamı odaklı iki bölüm; KAP/MALİ yalnızca doğrulanmışsa eklenir.
OVERLONG_AI_REPLY = (
    "🧭 KARAR\n"
    + " ".join(["kırılım"] * 70)
    + "\n\n📊 KANIT\n• "
    + " ".join(["destek"] * 60)
    + "\n\n📌 Eşikler\n• Bozulma: 423,50 altı kapanış yarım cümle olarak duruyor."
)


VALID_AI_REPLY = (
    "🧭 KARAR\n"
    "423,50 direnci kırıldı ↑, kapanış 432,00 ile bandın üstünde; kırılım teyitli. "
    "1g yapı aynı yönü göstermiyor, kısa vadede yapı henüz dönmedi.\n\n"
    "📊 KANIT\n"
    "• Yapı: 1g yukarı; 1s ve 2s aşağı — kısa vadede çelişki var.\n"
    "• Hacim: 4s RVOL 0,31× — kırılım hacimle gelmedi, teyit zayıf.\n"
    "• Bölge: kapanış +OB 410,75–423,50 üstünde; bölge destek.\n"
    "• KAP: kayıt yok — son 7 günde bildirim yok.\n\n"
    "⚖️ İTİRAZ\n"
    "Kırılım hacimsiz geldi; 4 saat kapanış 423,50 altına dönerse tez bozulur.\n\n"
    "📌 Eşikler\n"
    "• Bozulma: 4s kapanış 423,50 altı — kırılım geçersiz, banda dönüş.\n"
    "• Devam: 4s kapanış 432,00 üzeri — sonraki direnç bölgesi."
)


VALID_ALARM_AI_REPLY = (
    "🧠 BAĞLAM\n"
    "Ana zaman dilimindeki kırılım yerel yapıdan destek alıyor; daha geniş yapı henüz aynı yöne dönmemiş. "
    "Bu nedenle hareketi geniş trend değişimi olarak değil, ana zaman dilimiyle sınırlı bir tetik olarak okumak gerekir.\n\n"
    "⚠️ İZLENECEK\n"
    "Daha uzun zaman diliminde teyit oluşmaması ve ana zaman dilimi hacminin zayıf kalması, kırılımın devam gücünü sınırlar."
)


def _load_bimas_1h_frame() -> pd.DataFrame:
    raw = json.loads(Path("bot_data/BIMAS.json").read_text(encoding="utf-8"))
    rows = raw["candles"] if isinstance(raw, dict) and "candles" in raw else raw
    df = pd.DataFrame(rows)
    ts_col = "timestamp" if "timestamp" in df.columns else "time"
    idx = pd.to_datetime(df[ts_col], utc=True).dt.tz_convert("Europe/Istanbul")
    out = pd.DataFrame(
        {
            "Open": df["open"].astype(float).values,
            "High": df["high"].astype(float).values,
            "Low": df["low"].astype(float).values,
            "Close": df["close"].astype(float).values,
            "Volume": df["volume"].astype(float).values,
        },
        index=idx,
    )
    return out.sort_index()


def _sample_alert_data() -> dict:
    return {
        "stock_name": "BIMAS",
        "timeframe": "4h",
        "pattern_name": "Simetrik Üçgen",
        "state": "KIRILIM_TEYITLI",
        "formation_id": "BIMAS|4h|Simetrik Üçgen|100",
        "confidence_score": 92.0,
        "critical_price_level": 415.0,
        "candle_close_price": 421.5,
        "close_price": 421.5,
        "break_price": 415.0,
        "break_dir": 1,
        "break_strength": 0.9,
        "upper_now": 415.0,
        "lower_now": 402.0,
        "upper_touches": 3,
        "lower_touches": 3,
        "age_bars": 28,
        "retest_seen": True,
        "mtf_destek": True,
        "mtf_uyum": "uyumlu",
        "mtf_kontrol_edildi": True,
        "mtf_yon_biliniyor": True,
        "bant_mesafe_atr": 0.4,
        "bar_metni": "25 Eyl 14:00–18:00",
        "timestamp": pd.Timestamp("2026-09-25 18:00+03:00"),
    }


def _mock_router_wrapper_ok(reply: str | None = None) -> AIClientRouter:
    reply = VALID_AI_REPLY if reply is None else reply
    sse = (
        'data: {"status": "wait", "elapsed": 15}\n'
        "data: " + json.dumps({"status": "done", "text": reply}) + "\n"
    )
    return AIClientRouter([
        ApiWrapperClient(
            "https://wrap.example.test",
            "secret-wrap-key",
            transport=httpx.MockTransport(lambda req: httpx.Response(200, text=sse)),
        ),
    ])


def _mock_router_fallback_to_gemini2() -> AIClientRouter:
    return AIClientRouter([
        ApiWrapperClient(
            "https://wrap.example.test",
            "secret-wrap-key",
            transport=httpx.MockTransport(lambda req: httpx.Response(200, text='data: {"status":"problem"}\n')),
        ),
        GeminiFreeClient(
            "g1-key",
            name="gemini_free_1",
            transport=httpx.MockTransport(lambda req: httpx.Response(429, text="quota")),
        ),
        GeminiFreeClient(
            "g2-key",
            name="gemini_free_2",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    200,
                    json={"candidates": [{"content": {"parts": [{"text": VALID_ALARM_AI_REPLY}]}}]},
                )
            ),
        ),
    ])


def _mock_router_all_fail() -> AIClientRouter:
    return AIClientRouter([
        ApiWrapperClient(
            "https://wrap.example.test",
            "secret-wrap-key",
            transport=httpx.MockTransport(lambda req: httpx.Response(200, text='data: {"status":"problem"}\n')),
        ),
        GeminiFreeClient(
            "g1-key",
            name="gemini_free_1",
            transport=httpx.MockTransport(lambda req: httpx.Response(429, text="quota")),
        ),
        GeminiFreeClient(
            "g2-key",
            name="gemini_free_2",
            transport=httpx.MockTransport(lambda req: httpx.Response(503, text="down")),
        ),
    ])


def _make_test_notifier(tmp_path, monkeypatch) -> TelegramNotifier:
    import notifier as notifier_mod

    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(notifier_mod, "DATA_DIR", str(tmp_path))
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456789:AAtestTokenForUnitTests000000000000")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1001")
    monkeypatch.setenv("TELEGRAM_GROUP_ID", "-100999")
    n = TelegramNotifier()
    n.public_min_aralik_sn = 0
    return n


def test_alarm_replaced_by_contextual_ai_card_on_dm_and_public(tmp_path, monkeypatch):
    df_1h = _load_bimas_1h_frame()
    alert = _sample_alert_data()
    router = _mock_router_fallback_to_gemini2()

    ok = enrich_alarm_with_ai(
        alert,
        df_1h=df_1h,
        as_of="2026-09-25 18:05+03:00",
        router=router,
    )
    assert ok is True
    assert alert["ai_yorum_saglayici"] == "gemini_free_2"
    # ApiWrapper problem döndürdüğü için router üzerinde soğuma (cooldown) aktifleşmiş olmalı!
    assert router.cooldown_status().get("api_wrapper", 0) > 0

    notifier = _make_test_notifier(tmp_path, monkeypatch)
    dm_text = notifier.format_message(alert)
    pub_text = notifier.format_public_tekil(alert)

    assert dm_text == pub_text
    assert dm_text.startswith("🤖 BIMAS · 4 saat · Simetrik Üçgen (Kırılım Teyitli ↑)")
    assert "🧠 BAĞLAM" in dm_text
    assert "⚠️ İZLENECEK" in dm_text
    assert "🧭 KARAR" not in dm_text
    # Alarm yorumu düz paragraf olarak kalır; madde listesine zorlanmaz.
    assert "\n• " not in dm_text
    assert "Mevcut durum" not in dm_text and "Replay notu" not in dm_text
    assert "AI_SONUC" not in dm_text

    notifier._delivery.now = lambda: datetime(2026, 9, 25, 18, 5, tzinfo=config.ISTANBUL_TZ)
    queued = notifier.public_kuyruk(dict(alert))
    assert queued is True
    assert notifier._public_kuyruk[-1]["ai_yorum_mesaji"] == alert["ai_yorum_mesaji"]


def test_alarm_falls_back_to_plain_card_when_all_ai_providers_fail_or_invalid_reply(tmp_path, monkeypatch):
    df_1h = _load_bimas_1h_frame()
    notifier = _make_test_notifier(tmp_path, monkeypatch)

    alert_fail = _sample_alert_data()
    ok_fail = enrich_alarm_with_ai(
        alert_fail,
        df_1h=df_1h,
        as_of="2026-09-25 18:05+03:00",
        router=_mock_router_all_fail(),
    )
    assert ok_fail is False
    assert "ai_yorum_mesaji" not in alert_fail
    dm_plain = notifier.format_message(alert_fail)
    pub_plain = notifier.format_public_tekil(alert_fail)
    assert "BIMAS" in dm_plain and "🤖 BIMAS" not in dm_plain
    assert "BIMAS" in pub_plain and "🤖 BIMAS" not in pub_plain

    bad_router = AIClientRouter([
        ApiWrapperClient(
            "https://wrap.example.test",
            "k",
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, text='data: {"status":"done","text":"bozuk yanit"}\n')
            ),
        ),
    ])
    alert_bad = _sample_alert_data()
    ok_bad = enrich_alarm_with_ai(
        alert_bad,
        df_1h=df_1h,
        as_of="2026-09-25 18:05+03:00",
        router=bad_router,
    )
    assert ok_bad is False
    assert "bozuk yanit" not in alert_bad.get("ai_yorum_mesaji", "")
    assert "🤖 BIMAS" not in notifier.format_message(alert_bad)


def test_stabil_and_domain_single_cards_use_ai_or_fallback_to_plain_card(tmp_path, monkeypatch):
    df_1h = _load_bimas_1h_frame()
    frames_map = {"BIMAS": (df_1h, None, pd.Timestamp("2026-09-25 18:05+03:00"))}
    sent_dm: list[str] = []
    sent_pub: list[str] = []

    class _DummyNotifier:
        enabled = True
        public_enabled = True

        def send_text(self, text):
            sent_dm.append(text)
            return True, "ok"

        def send_to_public(self, text):
            sent_pub.append(text)
            return True

    beh = SimpleNamespace(
        reclaim_kind="intrabar_sweep_reclaim",
        rank_score=9.5,
        support_level=390.0,
        close_price=421.5,
        dist_atr=0.8,
        touch_count=3,
        unchanged_days=12,
        reclaim_bars_ago=0,
        momentum_kind=None,
        vol_ratio=1.6,
    )
    st_cand = StabilAlarmCandidate(
        symbol="BIMAS",
        bar_open_ts="2026-09-25T14:00:00+03:00",
        bar_close_ts="2026-09-25T18:00:00+03:00",
        bar_label="25 Eyl 14:00–18:00",
        close_price=421.5,
        support_level=390.0,
        behavior=beh,
        card_lines=("Stabil destek üstünde",),
    )
    dispatch_stabil_scan_candidates(
        [st_cand],
        _DummyNotifier(),
        state_path=str(tmp_path / "stabil_state.json"),
        frames_by_symbol=frames_map,
        router=_mock_router_wrapper_ok(VALID_ALARM_AI_REPLY),
    )
    assert len(sent_dm) == 1 and sent_dm[0].startswith("🤖 BIMAS · 4 saat")
    assert "🧠 BAĞLAM" in sent_dm[0] and "⚠️ İZLENECEK" in sent_dm[0]
    assert len(sent_pub) == 1 and sent_pub[0] == sent_dm[0]

    sent_dm.clear()
    sent_pub.clear()
    monkeypatch.setattr(config, "YENI_DOMAIN_ALARM", True)
    dom_cand = DomainAlarmCandidate(
        symbol="BIMAS",
        timeframe="4h",
        bar_open="2026-09-25T14:00:00+03:00",
        bar_close="2026-09-25T18:00:00+03:00",
        bar_label="25 Eyl 14:00–18:00",
        bar_index=100,
        close_price=421.5,
        support_level=390.0,
        dist_atr=0.8,
        relation="destek üstünde",
        reasons=("BOS ↑",),
        volume_rvol=1.4,
        volume_tier=None,
        volume_source="OK",
        data_quality="OK",
        card_lines=("Stabil destek üstünde",),
        rank_score=7.5,
    )
    dispatch_domain_alarm_candidates(
        [dom_cand],
        _DummyNotifier(),
        state_path=str(tmp_path / "domain_state.json"),
        frames_by_symbol=frames_map,
        router=_mock_router_all_fail(),
    )
    assert len(sent_dm) == 1 and "BIMAS" in sent_dm[0] and "🤖 BIMAS" not in sent_dm[0]


def test_dm_ai_command_matches_alarm_format_and_rejects_public_group(monkeypatch):
    reply = run_manual_ai_analysis(
        "BIMAS",
        "4h",
        now=datetime(2026, 9, 25, 18, 5, tzinfo=config.ISTANBUL_TZ),
        router=_mock_router_wrapper_ok(),
    )
    assert reply.startswith("🤖 BIMAS · Ana odak: 4 saat · AI çoklu zaman dilimi analizi (ApiWrapper")
    assert "Kapanış:" in reply
    assert "🧭 KARAR" in reply
    assert "📌 Eşikler" in reply
    assert "🧪 Özet:" not in reply
    assert "[AI_SONUC" not in reply

    assert "ai" in main_mod.TELEGRAM_KOMUTLARI
    assert main_mod._komut_ai not in main_mod.PUBLIC_KOMUT_ISLEYICILERI

    monkeypatch.setattr(main_mod, "komut_sohbeti", lambda: "-1001234567890", raising=False)
    assert "özel sahip DM" in main_mod._komut_ai("BIMAS 4s")

    monkeypatch.setattr(main_mod, "komut_sohbeti", lambda: "123456", raising=False)
    monkeypatch.setenv("AI_WRAPPER_BASE_URL", "https://wrap.example.test")
    monkeypatch.setenv("AI_WRAPPER_API_KEY", "secret-wrapper")
    monkeypatch.setattr(main_mod, "_notifier_ref", SimpleNamespace(enabled=True, send_text=lambda m: (True, "ok")))
    resp = main_mod._komut_ai("BIMAS 4s")
    assert isinstance(resp, ArkaPlanYaniti)
    assert "BIMAS" in str(resp)
    with main_mod._ai_is_kilidi:
        main_mod._ai_aktif_is.clear()


def test_health_and_render_yaml_and_deploy_check_env_parity(monkeypatch, capsys):
    lines = Path("render.yaml").read_text(encoding="utf-8").splitlines()
    env_map: dict[str, dict[str, str]] = {}
    current_key: str | None = None
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("- key:"):
            current_key = stripped.split(":", 1)[1].strip()
            env_map[current_key] = {}
        elif current_key and ":" in stripped and not stripped.startswith("#"):
            k, v = stripped.split(":", 1)
            env_map[current_key][k.strip()] = v.strip().strip('"').strip("'")
        elif stripped and not stripped.startswith("#") and not raw.startswith("      "):
            current_key = None

    assert env_map["AI_WRAPPER_BASE_URL"]["value"] == "https://apiwrapper.onrender.com"
    for secret_key in (
        "AI_WRAPPER_API_KEY",
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
    ):
        assert secret_key in env_map
        assert env_map[secret_key].get("sync") == "false"
        assert "value" not in env_map[secret_key]
    assert "AI_SHADOW_LOG" not in env_map
    assert env_map["AI_WRAPPER_PROTOCOL"]["value"] == "ask"
    assert env_map["AI_WRAPPER_MODEL"]["value"] == "fleet"
    assert env_map["AI_WRAPPER_COOLDOWN_SN"]["value"] == "600"
    assert env_map["GEMINI_MODEL"]["value"] == "gemini-2.5-flash"
    for on_key in (
        "AI_YORUM_AKTIF",
        "AI_YORUM_DM",
        "AI_YORUM_PUBLIC",
        "KAP_BAGLAM_AKTIF",
        "KAP_WARMUP_ACILISTA",
    ):
        assert env_map[on_key]["value"] == "1"

    summary = ai_health_summary({
        "AI_WRAPPER_BASE_URL": "https://wrap.example.test",
        "AI_WRAPPER_API_KEY": "TOP_SECRET_WRAPPER",
        "GEMINI_API_KEY_1": "TOP_SECRET_GEM1",
        "GEMINI_API_KEY_2": "TOP_SECRET_GEM2",
    })
    assert summary["saglayicilar"] == ["api_wrapper", "gemini_free_1", "gemini_free_2"]
    assert summary["gemini_model"] == "gemini-2.5-flash"
    assert summary["wrapper_sogumada"] is False
    assert summary["hazir"] is True
    assert "TOP_SECRET" not in json.dumps(summary)

    env = {
        "TELEGRAM_BOT_TOKEN": "123:abc",
        "TELEGRAM_CHAT_ID": "12345",
        "TELEGRAM_GRAFIK": "yok",
        "AI_WRAPPER_BASE_URL": "https://wrap.example.test",
        "AI_WRAPPER_API_KEY": "TOP_SECRET_WRAPPER",
        "GEMINI_API_KEY_1": "TOP_SECRET_GEM1",
        "GEMINI_API_KEY_2": "TOP_SECRET_GEM2",
    }
    monkeypatch.setattr(deploy_check, "env_degeri", lambda name, _dosya: env.get(name, ""))
    deploy_check.kontrol_env({}, canli_mod=False)
    out = capsys.readouterr().out
    assert "AI alarm zinciri hazır: ApiWrapper -> Gemini#1 -> Gemini#2 -> düz kart" in out
    assert "TOP_SECRET" not in out


def test_audit_regressions_kap_universe_quotes_and_prose_wrapping(monkeypatch, tmp_path):
    from datetime import timezone

    from ai_prompt.service import _read_live_kap_context
    from kap.baglam import DisclosureStub, make_candidate, open_archive
    from kap.runtime import active_kap_universe
    from notifier.api import _ai_duzyazi_mesaji_mi, _metin_govdesi

    kap_db = tmp_path / "kap_arsiv.sqlite"
    past_pub = datetime(2026, 9, 25, 10, 0, tzinfo=timezone.utc)
    past_known = datetime(2026, 9, 25, 10, 2, tzinfo=timezone.utc)
    future_pub = datetime(2026, 9, 25, 16, 30, tzinfo=timezone.utc)
    future_known = datetime(2026, 9, 25, 16, 31, tzinfo=timezone.utc)
    with open_archive(kap_db, writable=True) as arsiv:
        for idx, pub, known, q in (
            (920001, past_pub, past_known, "Geçmiş KAP bildirimi doğrulandı."),
            (920002, future_pub, future_known, "GELECEK_SIZMAMALI_920002"),
        ):
            stub = DisclosureStub(
                index=idx,
                published_at=pub,
                title="BIMAS",
                subject="ÖDA",
                summary=q,
                disclosure_class="ODA",
                tickers=("BIMAS",),
                member_oid="oid-bimas",
                minute_precision=False,
            )
            assert arsiv.record(
                make_candidate(stub, ticker="BIMAS"),
                origin="kap_arsiv",
                known_at=known,
                topic="sirket_aciklamasi",
                quote=q,
            ) == "hazir"

    monkeypatch.setattr(config, "KAP_ARSIV_YOLU", str(kap_db))
    monkeypatch.setattr(config, "KAP_BAGLAM_AKTIF", True)
    ctx = _read_live_kap_context("BIMAS", datetime(2026, 9, 25, 18, 5, tzinfo=config.ISTANBUL_TZ))
    assert isinstance(ctx, dict) and ctx.get("durum") == "var"
    assert "Geçmiş KAP bildirimi doğrulandı." in str(ctx)
    assert "GELECEK_SIZMAMALI_920002" not in str(ctx)

    kap_u = active_kap_universe(["BIMAS", "XU100", "XAUUSD", "XAGUSD", "USDTRY", "BRENT", "THYAO.IS"])
    assert kap_u == ("BIMAS", "THYAO")

    router = AIClientRouter.from_env({
        "AI_WRAPPER_BASE_URL": '"https://wrap.example.test/"',
        "AI_WRAPPER_API_KEY": "'quoted-secret'",
        "AI_WRAPPER_PROTOCOL": "chat",
        "GEMINI_BASE_URL": '"http://127.0.0.1:9999/v1beta/"',
        "GEMINI_API_KEY_1": '"quoted-gem-1"',
    })
    assert [p.name for p in router.providers] == ["api_wrapper", "gemini_free_1"]
    assert router.providers[0].models_url == "https://wrap.example.test/v1/models"
    assert router.providers[0].chat_url == "https://wrap.example.test/v1/chat/completions"
    assert router.providers[1].endpoint_url.startswith("http://127.0.0.1:9999/v1beta/models/")

    ai_prose = (
        "🤖 BIMAS · 4 saat · Simetrik Üçgen (Kırılım Teyitli)\n\n"
        "🧭 KARAR\n"
        "Bu uzun doğal Türkçe paragraf Telegram ekranında telefonun kendi satır genişliğine göre akmalıdır."
    )
    assert _ai_duzyazi_mesaji_mi(ai_prose) is True
    assert _metin_govdesi(ai_prose) == ai_prose
    assert "\n   " not in _metin_govdesi(ai_prose)

    plain_card = "📊 BIMAS · 4s · Simetrik Üçgen — bu çok uzun bir tablo kartı satırıdır ve sarılmalıdır"
    assert _ai_duzyazi_mesaji_mi(plain_card) is False
    assert "\n" in _metin_govdesi(plain_card)


def test_alarm_triggering_audit_prevents_wasted_ai_calls_on_blocked_targets(tmp_path, monkeypatch):
    notifier = _make_test_notifier(tmp_path, monkeypatch)

    inval_data = _sample_alert_data()
    inval_data["state"] = "KIRILIM_GECERSIZLESTI"
    inval_data["formation_id"] = "F-BIMAS-01"
    assert notifier.public_kabul_eder_mi(inval_data) is False
    prep_calls = {"n": 0}
    assert notifier._public_kurtar(inval_data, lambda: prep_calls.__setitem__("n", prep_calls["n"] + 1)) is False
    assert prep_calls["n"] == 0

    teyit_key = "BIMAS|4h|KIRILIM_TEYITLI|F-BIMAS-01"
    notifier._public_alert_markers[teyit_key] = "2026-09-25T14:00:00+03:00"
    assert notifier.public_kabul_eder_mi(inval_data) is True
    assert notifier._public_kurtar(inval_data, lambda: prep_calls.__setitem__("n", prep_calls["n"] + 1)) is True
    assert prep_calls["n"] == 1

    inval_key = notifier._public_event_key(inval_data)
    notifier._public_alert_markers[inval_key] = "2026-09-25T18:00:00+03:00"
    assert notifier.public_kabul_eder_mi(inval_data) is False
    assert notifier._public_kurtar(inval_data, lambda: prep_calls.__setitem__("n", prep_calls["n"] + 1)) is False
    assert prep_calls["n"] == 1

    df_1h = _load_bimas_1h_frame()
    frames_map = {"BIMAS": (df_1h, None, pd.Timestamp("2026-09-25 18:05+03:00"))}
    ai_calls = {"n": 0}

    def _fail_if_called(request: httpx.Request) -> httpx.Response:
        ai_calls["n"] += 1
        return httpx.Response(500)

    router_spy = AIClientRouter([
        ApiWrapperClient("https://wrap.example.test", "secret", transport=httpx.MockTransport(_fail_if_called)),
    ])

    class _DisabledNotifier:
        enabled = False
        public_enabled = False

        def send_text(self, text):
            return False, "disabled"

        def send_to_public(self, text):
            return False

    beh = SimpleNamespace(
        reclaim_kind="intrabar_sweep_reclaim",
        rank_score=9.5,
        support_level=390.0,
        close_price=421.5,
        dist_atr=0.8,
        touch_count=3,
        unchanged_days=12,
        reclaim_bars_ago=0,
        momentum_kind=None,
        vol_ratio=1.6,
    )
    st_cand = StabilAlarmCandidate(
        symbol="BIMAS",
        bar_open_ts="2026-09-25T14:00:00+03:00",
        bar_close_ts="2026-09-25T18:00:00+03:00",
        bar_label="25 Eyl 14:00–18:00",
        close_price=421.5,
        support_level=390.0,
        behavior=beh,
        card_lines=("Stabil destek üstünde",),
    )
    dispatch_stabil_scan_candidates(
        [st_cand],
        _DisabledNotifier(),
        state_path=str(tmp_path / "stabil_disabled.json"),
        frames_by_symbol=frames_map,
        router=router_spy,
    )
    dom_cand = DomainAlarmCandidate(
        symbol="BIMAS",
        timeframe="4h",
        bar_open="2026-09-25T14:00:00+03:00",
        bar_close="2026-09-25T18:00:00+03:00",
        bar_label="25 Eyl 14:00–18:00",
        bar_index=100,
        close_price=421.5,
        support_level=390.0,
        dist_atr=0.8,
        relation="destek üstünde",
        reasons=("BOS ↑",),
        volume_rvol=1.4,
        volume_tier=None,
        volume_source="OK",
        data_quality="OK",
        card_lines=("Stabil destek üstünde",),
        rank_score=7.5,
    )
    monkeypatch.setattr(config, "YENI_DOMAIN_ALARM", True)
    dispatch_domain_alarm_candidates(
        [dom_cand],
        _DisabledNotifier(),
        state_path=str(tmp_path / "domain_disabled.json"),
        frames_by_symbol=frames_map,
        router=router_spy,
    )
    assert ai_calls["n"] == 0


def test_tree_wiring_trigger_fields_dm_locks_refresh_and_durum(monkeypatch):
    from ai_prompt.api_messages import build_api_prompt
    from ai_prompt.builder import build_from_frames
    from bot.commands import (
        TELEGRAM_KOMUTLARI,
        _ai_isi_calistir,
        _komut_ai,
        _komut_durum,
        _public_komut_adlari,
    )

    df_1h = _load_bimas_1h_frame()
    cut_ts = pd.Timestamp("2026-09-25T18:30:00+03:00")
    pkt = build_from_frames("BIMAS", df_1h, as_of=cut_ts, main_tf="4h", render_charts=False)
    bundle = build_api_prompt(
        pkt,
        trigger={
            "kind": "formasyon_alarm",
            "timeframe": "4h",
            "state": "KIRILIM_GECERSIZLESTI",
            "invalid_reason": "Üst bant altında kapanış",
            "counter_evidence": ["1g yapı aşağı yönlü", "425,00 −OB direnci"],
        },
    )
    # v3: tetikleyici alanları `<karar_verisi>` içinde, düz Türkçe etiketlerle.
    assert "Geçersizleşme nedeni: Üst bant altında kapanış" in bundle["user"]
    assert "Karşı kanıt: 1g yapı aşağı yönlü; 425,00 −OB direnci" in bundle["user"]

    # 1) /yorum kısayolu + PUBLIC_COMMAND_EXTRA DM kilidi
    assert TELEGRAM_KOMUTLARI["yorum"] is TELEGRAM_KOMUTLARI["ai"]
    monkeypatch.setattr(main_mod, "PUBLIC_COMMAND_EXTRA", ["ai", "yorum", "test", "tara"])
    pub_adlar = _public_komut_adlari()
    assert "tara" in pub_adlar
    assert "ai" not in pub_adlar
    assert "yorum" not in pub_adlar
    assert "test" not in pub_adlar

    # 2) @grup_kullanici_adi veya farklı sohbet kimliği ile gelen /ai çağrısı reddedilir
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "123456")
    monkeypatch.setattr(main_mod, "komut_sohbeti", lambda: "@bist_public_grup")
    assert "yalnızca özel sahip DM" in _komut_ai("BIMAS 4s")
    monkeypatch.setattr(main_mod, "komut_sohbeti", lambda: "999999")
    assert "yalnızca özel sahip DM" in _komut_ai("BIMAS 4s")

    # 3) _ai_isi_calistir bayat cache'te _grafik_tazele'yi çağırır
    yenilenen = []

    class _StaleManager:
        def to_dataframe(self, _sym):
            return df_1h

        def to_gunluk_dataframe(self, _sym):
            return None

        def append_dataframe(self, _sym, _df):
            return True

    sent = []

    class _StubNotifier:
        enabled = True

        def send_text(self, text):
            sent.append(text)
            return True, "ok"

    monkeypatch.setattr(
        main_mod,
        "_grafik_tazele",
        lambda hisse, tf, _yon, now=None: yenilenen.append((hisse, tf)) or {"ok": True},
    )
    monkeypatch.setattr(
        "ai_prompt.service.run_manual_ai_analysis",
        lambda hisse, tf, deque_manager=None, now=None: f"OK:{hisse}:{tf}",
    )
    _ai_isi_calistir({"hisse": "BIMAS", "tf": "4h"}, _StubNotifier(), _StaleManager())
    assert ("BIMAS", "1h") in yenilenen
    assert sent == ["OK:BIMAS:4h"]

    # 4) /durum çıktısında AI yorum ve /ai kısayolu görünür
    monkeypatch.setattr(config, "AI_YORUM_AKTIF", True)
    monkeypatch.setattr(config, "AI_YORUM_DM", True)
    monkeypatch.setattr(config, "GEMINI_API_KEY_1", "k1")
    durum_metni = _komut_durum("")
    assert "🤖 AI yorum: açık" in durum_metni
    assert "/ai [HISSE]" in durum_metni

    # 5) deploy_check.kontrol_render canlı /health JSON'undaki ai_istemci + kap_baglam alanlarını doğrular
    import requests

    sahte_health = {
        "status": "ok",
        "service": "formation-bot",
        "commit": "abc1234",
        "startup_complete": True,
        "heartbeat_stale": False,
        "scan_stale": False,
        "bildirim": {"enabled": True, "teslim_kuyrugu": {"pending": 0}},
        "komut": {"mod": "webhook", "dinleyici_canli": True},
        "ai_istemci": {
            "aktif": True,
            "hazir": True,
            "saglayicilar": ["api_wrapper", "gemini_1", "gemini_2"],
            "gemini_model": "gemini-2.5-flash",
            "wrapper_sogumada": True,
            "wrapper_kalan_soguma_sn": 420,
        },
        "kap_baglam": {"aktif": True, "calisiyor": True, "son_hata": None},
    }

    class _FakeResp:
        status_code = 200
        text = "{}"

        def json(self):
            return sahte_health

    monkeypatch.setattr(requests, "get", lambda *a, **k: _FakeResp())
    out_buf = []
    monkeypatch.setattr(
        deploy_check,
        "satir",
        lambda sev, baslik, detay="": out_buf.append((sev, baslik, detay)),
    )
    deploy_check.kontrol_render("https://formation-bot.onrender.com", "")
    basliklar = " | ".join(b for _, b, _ in out_buf)
    detaylar = " | ".join(d for _, _, d in out_buf)
    assert "Canlı AI yorum zinciri hazır (api_wrapper -> gemini_1 -> gemini_2)" in basliklar
    assert "ApiWrapper soğumada (420s)" in detaylar
    assert "Canlı KAP arka plan toplayıcısı çalışıyor" in basliklar




def test_ai_command_explains_default_and_rejects_extra_arguments(monkeypatch):
    monkeypatch.setattr(main_mod, "komut_sohbeti", lambda: "", raising=False)
    monkeypatch.setattr(main_mod, "_notifier_ref", SimpleNamespace(enabled=True))
    monkeypatch.setenv("AI_WRAPPER_API_KEY", "test-key")
    with main_mod._ai_is_kilidi:
        main_mod._ai_aktif_is.clear()
    try:
        result = main_mod._komut_ai("THYAO")
        assert isinstance(result, ArkaPlanYaniti)
        assert "4s (varsayılan)" in result
        assert main_mod._ai_aktif_is["tf"] == "4h"
    finally:
        with main_mod._ai_is_kilidi:
            main_mod._ai_aktif_is.clear()
    assert "Kullanım:" in main_mod._komut_ai("THYAO 1g fazladan")


def test_unstructured_alarm_reply_is_rejected_but_manual_reply_remains_supported(monkeypatch):
    from ai_prompt import service
    from ai_prompt.client import AIClientRouter, ApiWrapperClient, GeminiFreeClient

    reply = "Fiyat destek bölgesinde; hacim zayıf. Direnç üzerindeki kapanış takip edilmeli."
    seen = []
    def wrapper(req):
        seen.append("wrapper")
        return httpx.Response(200, text='data: ' + json.dumps({"status": "done", "text": reply}) + '\n\n')
    def gemini(req):
        seen.append("gemini")
        return httpx.Response(500)
    router = AIClientRouter([
        ApiWrapperClient("https://wrap.example.test", "key", transport=httpx.MockTransport(wrapper)),
        GeminiFreeClient("key", transport=httpx.MockTransport(gemini)),
    ])
    df = _load_bimas_1h_frame()
    alert = _sample_alert_data()
    assert enrich_alarm_with_ai(alert, df_1h=df, as_of="2026-09-25 18:05+03:00", router=router) is False
    assert reply not in alert.get("ai_yorum_mesaji", "")
    assert seen == ["wrapper", "gemini"]
    from ai_prompt import build_from_local_cache
    monkeypatch.setattr(service, "build_from_local_cache", lambda *args, **kwargs: build_from_local_cache(
        "BIMAS", as_of="2026-09-25 18:05+03:00", main_tf="4h", render_charts=False))
    result = service.run_manual_ai_analysis("BIMAS", router=router)
    assert reply in result
    assert seen == ["wrapper", "gemini", "wrapper"]


def test_explicit_wrapper_refusal_uses_gemini_and_preserves_answer():
    from ai_prompt.client import AIClientRouter, ApiWrapperClient, GeminiFreeClient
    wrapper = ApiWrapperClient("https://wrap.example.test", "key", transport=httpx.MockTransport(
        lambda req: httpx.Response(200, text='data: {"status":"done","text":"Bu soruya cevap veremiyorum."}\n\n')))
    gemini = GeminiFreeClient("key", transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Destek ve direnç izlenmeli."}]}}]})))
    result = AIClientRouter([wrapper, gemini]).ask_bundle({"user": "test"}, accept_unstructured=True)
    assert result["ok"] and result["result"].provider == "gemini_free_1"
    assert [a.outcome for a in result["result"].attempts] == ["refused", "done"]
