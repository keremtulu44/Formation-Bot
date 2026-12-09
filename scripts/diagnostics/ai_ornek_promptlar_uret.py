#!/usr/bin/env python3
"""Gerçek BIST verisinden <= 4500 karakter sınırı doğrulanmış 10 örnek AI API promptu üretir."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_prompt import API_STANDARD_BUDGET, build_api_prompt, build_from_local_cache, utf16_len  # noqa: E402

AS_OF = "2026-09-25 18:05+03:00"
OUT_MD = REPO_ROOT / "docs" / "ornekler" / "ON_ORNEK_AI_PROMPT_4000.md"


def _kap_yok(days: int = 18) -> dict[str, Any]:
    return {
        "durum": "yok",
        "neden": "uygun_gelisme_yok",
        "sessizlik": {"sessizlik_gun": days},
    }


SCENARIOS: list[dict[str, Any]] = [
    {
        "no": 1,
        "title": "BIMAS · 4s Formasyon Retest Beklentisi (KAP Yok)",
        "symbol": "BIMAS",
        "main_tf": "4h",
        "trigger": {
            "kind": "FORMASYON_KIRILIM",
            "channel": "telegram_main",
            "timeframe": "4h",
            "state": "RETEST_BEKLENIYOR",
            "pattern_name": "Simetrik Üçgen",
            "direction": "yukarı",
            "break_price": 424.50,
            "upper_now": 423.50,
            "lower_now": 412.00,
            "bar_open": "2026-09-25T13:30:00+03:00",
            "bar_close": "2026-09-25T17:30:00+03:00",
            "summary": "4s Simetrik Üçgen yukarı kırılımı sonrası üst bant ve +OB üzerinde retest izleniyor.",
        },
        "kap": _kap_yok(22),
    },
    {
        "no": 2,
        "title": "TAVHL · 4s Bölge Savunması + Yüksek Tutarlı KAP Sözleşme, Mali Tablo ve Revizyon",
        "symbol": "TAVHL",
        "main_tf": "4h",
        "trigger": {
            "kind": "DOMAIN_SINYAL",
            "channel": "telegram_domain",
            "timeframe": "4h",
            "state": "TALEP_BOLGESI_TUTUNMA",
            "direction": "yukarı",
            "level": 265.00,
            "bar_open": "2026-09-25T13:30:00+03:00",
            "bar_close": "2026-09-25T17:30:00+03:00",
            "summary": "4s +OB (265,00–277,00) bandı içinde kapanış korundu; üstte 277,50–279,50 −FVG yakın direnç.",
            "reasons": ["+OB bandı içinde kapanış", "4s satış baskısı zayıflıyor"],
        },
        "kap": {
            "durum": "var",
            "baglam": {
                "konu": "satis_sozlesmesi",
                "yayin_zamani": "2026-09-25T05:15:00Z",
                "seans_durumu": "seans_oncesi",
                "olay": (
                    "TAVHL yurt dışı havalimanı işletme ve yeni ticari alan sözleşmesi imzalandığını "
                    "duyurdu (toplam bedel 185 mn EUR); hak edişler 2026–2028 dönemine yayılacak."
                ),
                "onemi": "Sözleşme tutarı / son 12 ay konsolide satış geliri oranı %18,4; kâr tahmini değildir.",
                "mali_tablo": {
                    "donem_sonu": "2026-06-30",
                    "yayin_zamani": "2026-08-14T16:30:00Z",
                    "kaynak": "KAP konsolide finansal rapor",
                },
                "revizyon": {"onceki_id": 123456},
            },
            "sirket_profili": {"aliskanlik": "seyrek", "son_30_gun_bildirim_sayisi": 1},
            "bekleyen_bildirim": {"yayin_zamani": "2026-09-25T14:40:00Z"},
        },
    },
    {
        "no": 3,
        "title": "TOASO · 4s Alçalan Üçgen Ters Yönde (Yukarı) Teyitli Kırılım (Kitabi Önyargı Testi)",
        "symbol": "TOASO",
        "main_tf": "4h",
        "trigger": {
            "kind": "FORMASYON_KIRILIM",
            "channel": "telegram_main",
            "timeframe": "4h",
            "state": "KIRILIM_TEYITLI",
            "pattern_name": "Alçalan Üçgen",
            "direction": "yukarı",
            "break_price": 286.50,
            "upper_now": 285.75,
            "lower_now": 276.00,
            "bar_open": "2026-09-25T13:30:00+03:00",
            "bar_close": "2026-09-25T17:30:00+03:00",
            "summary": "4s Alçalan Üçgen kitabi beklentinin aksine yukarı kırıldı ve üst bant üzerinde kapandı.",
        },
        "kap": _kap_yok(14),
    },
    {
        "no": 4,
        "title": "THYAO · 4s Stabil Silkeleme Dönüşü (`STABIL_4H_RECLAIM`) + KAP Şirket Açıklaması",
        "symbol": "THYAO",
        "main_tf": "4h",
        "trigger": {
            "kind": "STABIL_4H_RECLAIM",
            "channel": "telegram_stabil",
            "timeframe": "4h",
            "state": "GUCLU_GERI_ALIM",
            "direction": "yukarı",
            "support_level": 282.50,
            "reclaim_kind": "intrabar_sweep_reclaim",
            "bar_open": "2026-09-25T13:30:00+03:00",
            "bar_close": "2026-09-25T17:30:00+03:00",
            "summary": "282,50 talep hattı gün içi ihlal edildikten sonra 4s kapanış 290,50 ile yeniden üstte alındı.",
        },
        "kap": {
            "durum": "var",
            "baglam": {
                "konu": "sirket_aciklamasi",
                "yayin_zamani": "2026-09-24T16:10:00Z",
                "seans_durumu": "seans_sonrasi",
                "olay": "Kış tarifesi geniş gövde kargo ve yolcu frekans planlamasına ilişkin filo güncellemesi.",
            },
            "sirket_profili": {"aliskanlik": "normal", "son_30_gun_bildirim_sayisi": 4},
        },
    },
    {
        "no": 5,
        "title": "ASELS · 4s Sıkışma (+OB ile −FVG Çakışması) + KAP İhracat Sözleşmesi",
        "symbol": "ASELS",
        "main_tf": "4h",
        "trigger": {
            "kind": "DOMAIN_SINYAL",
            "channel": "telegram_domain",
            "timeframe": "4h",
            "state": "BOLGE_SIKISMASI",
            "pattern_name": "Alçalan Kama",
            "direction": "nötr",
            "level": 371.75,
            "bar_open": "2026-09-25T13:30:00+03:00",
            "bar_close": "2026-09-25T17:30:00+03:00",
            "summary": "Fiyat 364,00–374,00 +OB ile 371,25–380,00 −FVG kesişiminde; Alçalan Kama olgunlaşıyor.",
            "reasons": ["+OB ve −FVG kesişimi", "Alçalan Kama olgunlaşıyor"],
        },
        "kap": {
            "durum": "var",
            "baglam": {
                "konu": "satis_sozlesmesi",
                "yayin_zamani": "2026-09-25T07:30:00Z",
                "seans_durumu": "seans_ici",
                "olay": "Yurt dışı bir müşteri ile savunma elektroniği ihracat sözleşmesi imzalandı (64,2 mn USD).",
                "onemi": "Sözleşme tutarı / son 12 ay satış geliri oranı %3,8; teslimatlar 2027 sonuna kadardır.",
            },
            "sirket_profili": {"aliskanlik": "sik", "son_30_gun_bildirim_sayisi": 9},
        },
    },
    {
        "no": 6,
        "title": "EREGL · 1g Üst-Zaman-Dilimi Direnç Testi + KAP Planlı Bakım Duruşu",
        "symbol": "EREGL",
        "main_tf": "1d",
        "trigger": {
            "kind": "DOMAIN_SINYAL",
            "channel": "telegram_domain",
            "timeframe": "1d",
            "state": "ARZ_BOLGESI_YAKIN",
            "direction": "aşağı",
            "level": 38.86,
            "support_level": 34.44,
            "bar_open": "2026-09-24T00:00:00+03:00",
            "bar_close": "2026-09-24T18:30:00+03:00",
            "summary": "1g grafikte 38,86–40,00 −OB arz bandı altında kapanış; altta 34,44 Stabil ana destek.",
        },
        "kap": {
            "durum": "var",
            "baglam": {
                "konu": "uretim_durusu",
                "yayin_zamani": "2026-09-23T15:45:00Z",
                "seans_durumu": "seans_sonrasi",
                "olay": "Yüksek fırınlardan birinde 14 günlük planlı refrakter bakım duruşu başlatılacaktır; yıllık sevkiyat hedefi korunmuştur.",
            },
            "sirket_profili": {"aliskanlik": "seyrek", "son_30_gun_bildirim_sayisi": 1},
        },
    },
    {
        "no": 7,
        "title": "GARAN · 1s Kısa Vadeli Kırılım Adayı (`KIRILIM_ADAYI` ≠ Teyitli Kırılım Testi)",
        "symbol": "GARAN",
        "main_tf": "1h",
        "trigger": {
            "kind": "FORMASYON_KIRILIM",
            "channel": "telegram_main",
            "timeframe": "1h",
            "state": "KIRILIM_ADAYI",
            "pattern_name": "Yükselen Üçgen",
            "direction": "aşağı",
            "break_price": 129.80,
            "upper_now": 131.60,
            "lower_now": 129.90,
            "bar_open": "2026-09-25T17:30:00+03:00",
            "bar_close": "2026-09-25T18:00:00+03:00",
            "summary": "1s Yükselen Üçgen alt bandı 129,80 ile test ediliyor; henüz teyitli kırılım değil, altta 127,00–129,60 +OB var.",
        },
        "kap": _kap_yok(11),
    },
    {
        "no": 8,
        "title": "KCHOL · 2s Tamamlanan Formasyon Sonrası Tepki + KAP `detay_bekleniyor`",
        "symbol": "KCHOL",
        "main_tf": "2h",
        "trigger": {
            "kind": "FORMASYON_KIRILIM",
            "channel": "telegram_main",
            "timeframe": "2h",
            "state": "FORMASYON_TAMAMLANDI",
            "pattern_name": "Yükselen Kama",
            "direction": "aşağı",
            "break_price": 216.20,
            "bar_open": "2026-09-25T15:30:00+03:00",
            "bar_close": "2026-09-25T17:30:00+03:00",
            "summary": "2s Yükselen Kama aşağı kırılım hedefini tamamladı; 211,10–215,00 +OB bandı üzerinde dengelenme.",
        },
        "kap": {
            "durum": "yok",
            "neden": "detay_bekleniyor",
        },
    },
    {
        "no": 9,
        "title": "FROTO · DM `/ai FROTO 4s` Manuel Genel Analiz (Tetikleyicisiz · KAP Yok)",
        "symbol": "FROTO",
        "main_tf": "4h",
        "trigger": None,
        "kap": _kap_yok(31),
    },
    {
        "no": 10,
        "title": "PGSUS · DM `/ai PGSUS 4s` Manuel Genel Analiz (Tetikleyicisiz · Sık KAP Bildirimcisi)",
        "symbol": "PGSUS",
        "main_tf": "4h",
        "trigger": None,
        "kap": {
            "durum": "var",
            "baglam": {
                "konu": "sirket_aciklamasi",
                "yayin_zamani": "2026-09-24T15:20:00Z",
                "seans_durumu": "seans_sonrasi",
                "olay": "Ağustos ayı trafik sonuçlarına göre toplam yolcu sayısı yıllık %9 artış, doluluk oranı %88,4 olarak gerçekleşti.",
            },
            "sirket_profili": {"aliskanlik": "sik", "son_30_gun_bildirim_sayisi": 8},
        },
    },
]


def generate_samples() -> list[dict[str, Any]]:
    built: list[dict[str, Any]] = []
    for sc in SCENARIOS:
        pkt = build_from_local_cache(
            sc["symbol"],
            as_of=AS_OF,
            main_tf=sc["main_tf"],
            research_mode="strict",
            render_charts=False,
        )
        bundle = build_api_prompt(
            pkt,
            trigger=sc["trigger"],
            kap_context=sc["kap"],
            budget=API_STANDARD_BUDGET,
        )
        char_len = len(bundle["user"])
        u16_len = utf16_len(bundle["user"])
        # v3: `<karar_verisi>` bloğu (~300–740 birim) eklendiği için örnek
        # tavanı 4500'e çıktı; standart profil `user_hard_max` = 4800.
        if char_len > 4500 or u16_len > 4500:
            raise AssertionError(
                f"Örnek #{sc['no']} ({sc['symbol']}) 4500 karakter sınırını aştı: "
                f"chars={char_len}, utf16={u16_len}"
            )
        built.append({**sc, "bundle": bundle, "chars": char_len, "utf16": u16_len})
    return built


def write_markdown(samples: list[dict[str, Any]], out_path: Path = OUT_MD) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sys_plain = next(s["bundle"]["system"] for s in samples if not s["bundle"]["metadata"]["kap_rules_included"])
    sys_kap = next(s["bundle"]["system"] for s in samples if s["bundle"]["metadata"]["kap_rules_included"])

    md: list[str] = [
        "# Formation-Bot — 10 Örnek AI API Promptu (`<veri_paketi>` ≤ 4500 Karakter)",
        "",
        "Bu belgedeki 10 örnek, `bot_data/` içindeki **gerçek BIST mum verileri** kullanılarak "
        "`build_api_prompt(..., budget='standard')` ile üretilmiştir. Standart bütçe profilinde "
        "`user_hard_max = 4800` kuralı aktiftir; hiçbir `<veri_paketi>` **4.500 karakteri (ve 4.500 UTF-16 birimini) geçemez**.",
        "",
        "## Özet Tablo",
        "",
        "| # | Sembol | Ana TF | Senaryo Türü | KAP | `<veri_paketi>` Karakter | UTF-16 | Kademe | ~Token |",
        "|---:|:---|:---:|:---|:---:|---:|---:|---:|---:|",
    ]
    for s in samples:
        b = s["bundle"]
        kind = s["trigger"]["kind"] if s["trigger"] else "MANUEL (`/ai`)"
        kap_st = b["metadata"]["kap_status"]
        est_tok = b["budget"]["user"]["est_tokens"]
        stage = b["budget"]["compaction_stage"]
        md.append(
            f"| {s['no']} | **{s['symbol']}** | `{s['main_tf']}` | {kind} | `{kap_st}` | "
            f"**{s['chars']}** / 4500 | {s['utf16']} | {stage} | ~{est_tok} |"
        )

    md.extend([
        "",
        "---",
        "",
        "## Paylaşımlı `system` Mesajları (Önbelleklenebilir Sabit Talimat)",
        "",
        "### A) `system` — KAP Haberi Yokken / Beklemedeyken (`chars=" + str(len(sys_plain)) + "`)",
        "",
        "```text",
        sys_plain,
        "```",
        "",
        "### B) `system` — Doğrulanmış KAP Haberi Varken (`chars=" + str(len(sys_kap)) + "`)",
        "",
        "```text",
        sys_kap,
        "```",
        "",
        "---",
        "",
        "## 10 Örnek `<veri_paketi>` (`user` Mesajları)",
        "",
    ])

    for s in samples:
        b = s["bundle"]
        sys_label = "B (`kap_var`)" if b["metadata"]["kap_rules_included"] else "A (`standart`)"
        md.extend([
            f"### Örnek {s['no']} — {s['title']}",
            "",
            f"- **Kullanılan `system` varyantı:** {sys_label}",
            f"- **`<veri_paketi>` uzunluğu:** `{s['chars']}` karakter (`{s['utf16']}` UTF-16 birimi, tavan `4500`, sıkıştırma kademesi `{b['budget']['compaction_stage']}`)",
            "",
            "```xml",
            b["user"].rstrip("\n"),
            "```",
            "",
        ])

    out_path.write_text("\n".join(md) + "\n", encoding="utf-8")


def main() -> int:
    samples = generate_samples()
    write_markdown(samples)
    print(f"OK: {len(samples)} örnek üretildi -> {OUT_MD}")
    for s in samples:
        print(
            f"  #{s['no']:02d} {s['symbol']:<6} ({s['main_tf']}) -> "
            f"chars={s['chars']:4d}/4500, utf16={s['utf16']:4d}/4500, "
            f"stage={s['bundle']['budget']['compaction_stage']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
