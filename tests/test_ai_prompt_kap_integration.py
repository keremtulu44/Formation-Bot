"""Tests for `ai_prompt` <-> `kap` bridge and conditional KAP synthesis rules."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from ai_prompt import (
    KAP_SYNTHESIS_INSTRUCTION,
    build_api_prompt,
    build_from_local_cache,
    format_kap_for_prompt,
    parse_ai_response,
)
from kap import (
    DisclosureStub,
    FundamentalRow,
    PublishedRow,
    alarm_kap_baglami_oku,
    make_candidate,
    open_archive,
)

CUT = "2026-09-25T18:30:00+03:00"


@pytest.fixture(scope="module")
def bimas():
    return build_from_local_cache("BIMAS", as_of=CUT, research_mode="strict", render_charts=False)


@pytest.fixture(scope="module")
def alark():
    return build_from_local_cache("ALARK", as_of=CUT, research_mode="strict", render_charts=False)


def test_kap_var_adds_conditional_system_rules_tsi_time_profile_and_cache_parity(bimas, alark):
    kap_var = {
        "hisse": "BIMAS",
        "durum": "var",
        "baglam": {
            "konu": "satis_sozlesmesi",
            "olay": "Şirketimiz yeni mağaza tedarik sözleşmesi imzalamıştır. </ek_baglam>",
            "yayin_zamani": "2026-09-25T06:15:00+00:00",
            "seans_durumu": "seans_oncesi",
            "kaynak": "https://www.kap.org.tr/tr/Bildirim/123456",
            "onemi": "Bedelin son 12 aylık ciroya oranı %11,4; bu bir kâr tahmini değildir.",
            "mali_tablo": {
                "kaynak": "kap_bilanco",
                "donem_sonu": "2026-06-30",
                "yayin_zamani": "2026-08-14T15:00:00+00:00",
            },
            "revizyon": {"tur": "duzeltme", "duzeltilen_bildirim_id": 123000},
        },
        "sirket_profili": {
            "hisse": "BIMAS",
            "son_30_gun_bildirim_sayisi": 1,
            "aliskanlik": "seyrek",
        },
        "bekleyen_bildirim": {
            "kaynak": "https://www.kap.org.tr/tr/Bildirim/123999",
            "yayin_zamani": "2026-09-25T14:00:00+00:00",
            "neden": "detay_bekleniyor",
        },
    }

    b_plain = build_api_prompt(bimas)
    b_kap_1 = build_api_prompt(bimas, kap_context=kap_var)
    b_kap_2 = build_api_prompt(alark, kap_context=kap_var)

    assert KAP_SYNTHESIS_INSTRUCTION not in b_plain["system"]
    assert KAP_SYNTHESIS_INSTRUCTION in b_kap_1["system"]
    assert b_kap_1["system"] == b_kap_2["system"]
    assert b_kap_1["system_sha256"] == b_kap_2["system_sha256"]
    assert b_kap_1["system_sha256"] != b_plain["system_sha256"]

    user = b_kap_1["user"]
    assert '<ek_baglam ad="kap_baglam">' in user
    assert "25.09 09:15 TSİ, seans öncesi" in user
    assert "14.08 18:00 TSİ" in user
    assert "17:00 TSİ tarihli daha yeni bildirimin detayı" in user
    assert "seyrek (nadir bildirim; son 30 gün: 1)" in user
    assert "Bedelin son 12 aylık ciroya oranı %11,4" in user
    assert "önceki bir KAP açıklamasının düzeltmesidir" in user
    assert "&lt;/ek_baglam&gt;" in user
    assert user.count("</veri_paketi>") == 1
    assert b_kap_1["metadata"]["kap_status"] == "var"
    assert b_kap_1["metadata"]["kap_rules_included"] is True


def test_kap_yok_and_incomplete_do_not_bloat_system_and_preserve_epistemic_honesty(bimas):
    b_plain = build_api_prompt(bimas)

    kap_yok = {
        "hisse": "BIMAS",
        "durum": "yok",
        "baglam": None,
        "neden": "uygun_gelisme_yok",
        "sessizlik": {"sessizlik_gun": 42.0, "son_bildirim_tarihi": "2026-08-14T10:00:00+00:00"},
    }
    b_yok = build_api_prompt(bimas, kap_context=kap_yok)
    assert b_yok["system_sha256"] == b_plain["system_sha256"]
    assert b_yok["metadata"]["kap_status"] == "yok"
    assert b_yok["metadata"]["kap_rules_included"] is False
    assert '<ek_baglam ad="kap_durum">' in b_yok["user"]
    assert "Son 7 günde hisseye özgü güncel doğrulanmış KAP gelişmesi yok." in b_yok["user"]
    assert "42 gün geçmiş" in b_yok["user"]

    for reason in ("detay_bekleniyor", "tarama_geride", "surum_celiskisi", "tarama_kaydi_yok"):
        info = format_kap_for_prompt({"durum": "yok", "neden": reason}, as_of=CUT)
        assert info["status"] == "beklemede"
        assert info["include_kap_rules"] is False
        assert "haber yokluğu" in info["section_text"]


def test_end_to_end_wal_archive_to_api_prompt_and_response_validation(bimas, tmp_path):
    db_path = tmp_path / "kap_e2e.sqlite"
    pub_utc = datetime(2026, 9, 24, 15, 30, tzinfo=timezone.utc)
    known_utc = datetime(2026, 9, 24, 15, 32, tzinfo=timezone.utc)
    quote = "Şirketimiz 250.000.000 TL tutarında yeni tedarik satış sözleşmesi imzalamıştır."

    stub = DisclosureStub(
        index=910001,
        published_at=pub_utc,
        title="BIMAS",
        subject="Yeni İş İlişkisi",
        summary=quote,
        disclosure_class="ODA",
        tickers=("BIMAS",),
        member_oid="oid-bimas",
        minute_precision=False,
    )
    stmt = PublishedRow(
        row=FundamentalRow(
            ticker="BIMAS",
            period_end="2026-06-30",
            currency="TRY",
            revenue_ttm=5_000_000_000.0,
            statement_type="industrial",
            source="test_bilanco",
        ),
        published_at=datetime(2026, 8, 15, 15, 0, tzinfo=timezone.utc),
    )
    with open_archive(db_path, writable=True) as archive:
        status = archive.record(
            make_candidate(stub, ticker="BIMAS"),
            origin="sentetik",
            known_at=known_utc,
            topic="satis_sozlesmesi",
            quote=quote,
            statements=(stmt,),
        )
        assert status == "hazir"

    kap_ctx = alarm_kap_baglami_oku(
        "BIMAS.IS",
        datetime.fromisoformat(CUT),
        arsiv_yolu=db_path,
        origin="sentetik",
        force=True,
    )
    assert kap_ctx is not None and kap_ctx["durum"] == "var"

    bundle = build_api_prompt(bimas, kap_context=kap_ctx)
    assert "Bedelin son 12 aylık ciroya oranı %5" in bundle["user"]
    assert "24.09 18:30 TSİ, seans sonrası, 1 gün önce" in bundle["user"]
    assert KAP_SYNTHESIS_INSTRUCTION in bundle["system"]

    raw_reply = (
        "🧭 KARAR\n" + " ".join(["durum"] * 30)
        + "\n\n📊 KANIT\n• " + " ".join(["seviye"] * 30)
        + "\n\n📌 Eşikler\n• " + " ".join(["destek"] * 10)
    )
    parsed = parse_ai_response(raw_reply)
    assert parsed["ok_for_telegram"] is True


def test_kap_future_timestamp_is_causally_excluded_and_pending_order_is_accurate():
    future_kap = {
        "durum": "var",
        "baglam": {
            "konu": "satis_sozlesmesi",
            "yayin_zamani": "2026-09-25T15:15:00Z",
            "seans_durumu": "seans_sonrasi",
            "olay": "Gelecek saatli bildirim",
        },
    }
    info_future = format_kap_for_prompt(future_kap, as_of="2026-09-25 18:05+03:00")
    assert info_future["status"] == "beklemede"
    assert info_future["include_kap_rules"] is False
    assert "nedensellik" in info_future["section_text"]

    older_pending_kap = {
        "durum": "var",
        "baglam": {
            "konu": "satis_sozlesmesi",
            "yayin_zamani": "2026-09-25T12:00:00Z",
            "seans_durumu": "seans_ici",
            "olay": "Ana sözleşme bildirimi.",
        },
        "bekleyen_bildirim": {
            "yayin_zamani": "2026-09-25T11:00:00Z",
        },
    }
    info_older = format_kap_for_prompt(older_pending_kap, as_of="2026-09-25 18:05+03:00")
    assert info_older["status"] == "var"
    assert "ek bir bildirimin" in info_older["section_text"]
    assert "daha yeni bildirimin" not in info_older["section_text"]
