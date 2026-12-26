"""Yerel repo ve bağımlılık denetimleri; kök ve rapor context üzerinden verilir."""
from __future__ import annotations

from .context import LocalContext

import re
import sys


def kontrol_repo(context: LocalContext) -> None:
    context.bolum("1) REPO TARAFI")

    pyver = context.REPO_ROOT / ".python-version"
    if pyver.exists():
        icerik = pyver.read_text(encoding="utf-8").strip()
        if icerik.startswith("3.12"):
            context.satir(context.OK, f".python-version = {icerik}", "Render bu dosyayı okur (varsayılan 3.14'te pandas derlenemez).")
        else:
            context.satir(context.WARN, f".python-version = {icerik}", "3.12 önerilir: pandas 2.2.2 / numpy 1.26.4 için cp312 tekerleği var.")
    else:
        context.satir(context.FAIL, ".python-version yok",
              "Render varsayılanı Python 3.14 olur ve 'pip install' pandas'ı kaynaktan derlemeye çalışıp patlar.")

    req = context.REPO_ROOT / "requirements-deploy.txt"
    kurucu = context.REPO_ROOT / "scripts" / "install_deploy_dependencies.sh"
    build_komutu = "bash scripts/install_deploy_dependencies.sh"
    if not req.exists() or not kurucu.exists():
        context.satir(context.FAIL, "Canlı bağımlılık dosyası veya kurucusu yok", f"Build Command: {build_komutu}")
    else:
        # Yorumlarda geçen isimler gerçekten kurulacak bağımlılık sayılmamalı.
        gereksinimler = [s.split("#", 1)[0].strip() for s in req.read_text(encoding="utf-8").splitlines()]
        for paket in ("pandas", "numpy", "yfinance"):
            if any(re.match(rf"^{paket}(?:\[|[<>=!~;@\s]|$)", s, re.IGNORECASE) for s in gereksinimler):
                context.satir(context.OK, f"canlı requirements içinde {paket} var")
            else:
                context.satir(context.FAIL, f"canlı requirements içinde {paket} bulunamadı",
                      "Zorunlu doğrudan bağımlılık canlı kurulum dosyasına eklenmeli.")
        if any(re.match(r"^borsapy(?:\[|[<>=!~;@\s]|$)", s, re.IGNORECASE) for s in gereksinimler):
            context.satir(context.WARN, "canlı requirements borsapy içeriyor",
                  "borsapy ağır Rust/C zinciri getirir; repo kodu import etmiyor -> çıkarın.")
        context.satir(context.OK, f"Önerilen Build Command: {build_komutu}",
              "Start: python main.py. requirements.txt tarihsel replay içindir; mevcut Dashboard ayarını doğrulayın.")

    wf = context.REPO_ROOT / ".github" / "workflows" / "keepalive.yml"
    if wf.exists():
        icerik = wf.read_text(encoding="utf-8")
        cron_ok = '"*/5 * * * *"' in icerik or "*/5 * * * *" in icerik
        context.satir(context.OK, "keep-alive iş akışı var (.github/workflows/keepalive.yml)",
              ("cron */5" if cron_ok else "cron beklenenden farklı")
              + "; gerçek ping sıklığı garanti değildir. scripts/keepalive_audit.py ile gözlemleyin.")
    else:
        context.satir(context.WARN, "keep-alive iş akışı yok",
              "Render Free 15 dk hareketsizlikte uyuyabilir; bağımsız izleme/uyandırma gerekir.")

    ci = context.REPO_ROOT / ".github" / "workflows" / "ci.yml"
    if ci.exists():
        context.satir(context.OK, "CI iş akışı var (.github/workflows/ci.yml)",
              "Python 3.12 + kurulum + /health duman testi koşar; deploy kapısı için Render Dashboard ayarını doğrulayın.")

    data_dir = context.REPO_ROOT / "bot_data"
    if data_dir.is_dir():
        hisseler = sorted({p.stem for p in data_dir.glob("*.json") if not p.stem.endswith("_gunluk")})
        if hisseler:
            context.satir(context.OK, f"yerel önbellek: {len(hisseler)} sembol (bot_data/)",
                  "Seed ilk açılışı hızlandırabilir. Yeni OHLCV ve genel durum geçici diskte tutulur; "
                  "dar not/teslim/piyasa yorumu yedekleri ayrı ayarlanır.")
        else:
            context.satir(context.WARN, "bot_data boş", "İlk açılışta tüm evren (hisse + endeks + makro) Yahoo'dan çekilir; "
                   "birkaç dakika sürer.")
    else:
        context.satir(context.WARN, "bot_data/ yok", "İlk açılışta tüm evren Yahoo'dan indirilir.")

    stabil_kaynak = context.REPO_ROOT / "domain_engines" / "05_stabil.txt"
    if stabil_kaynak.exists():
        import hashlib
        stabil_sha = hashlib.sha256(stabil_kaynak.read_bytes()).hexdigest()
        beklenen_sha = "649896d2ba5860e7c1637e8e7aaae79f8b4574d6de331de7eb53e93f163e6a5e"
        if stabil_sha == beklenen_sha:
            context.satir(context.OK, "Stabil sertifikalı kaynak doğrulandı (domain_engines/05_stabil.txt)")
        else:
            context.satir(context.FAIL, "domain_engines/05_stabil.txt SHA256 uyuşmuyor",
                  f"beklenen {beklenen_sha[:12]}…, bulunan {stabil_sha[:12]}…")
    else:
        context.satir(context.FAIL, "domain_engines/05_stabil.txt bulunamadı",
              "Stabil destek motoru sertifikalı kaynak dosyası olmadan çalışmamalıdır.")


def kontrol_python_ortami(context: LocalContext) -> None:
    """`.python-version` ile çalışan interpreter'ın major.minor uyumunu raporla.

    Bu kontrol Render'ın canlı sürümünü kanıtlamaz; yalnız bu süreçte hangi
    Python'un kullanıldığını söyler. Render build logu ayrıca doğrulanmalıdır.
    """
    pyver = context.REPO_ROOT / ".python-version"
    if not pyver.exists():
        return
    hedef = pyver.read_text(encoding="utf-8").strip()
    eslesme = re.match(r"^(\d+)\.(\d+)(?:\.|$)", hedef)
    if not eslesme:
        return
    hedef_surum = ".".join(eslesme.groups())
    calisan = f"{sys.version_info.major}.{sys.version_info.minor}"
    if calisan == hedef_surum:
        context.satir(
            context.OK,
            f"Çalışan Python = {calisan} (.python-version ile uyumlu)",
            "Bu yalnız mevcut interpreter'ın sürümüdür; Render build logu ayrıca doğrulanmalıdır.",
        )
        return
    context.satir(
        context.WARN,
        f"Çalışan Python = {calisan}; .python-version = {hedef}",
        "Yerel/CI interpreter'ı hedef major.minor sürümünden farklı. "
        "Render/CI build logunu ve setup-python çıktısını doğrulayın; "
        ".python-version tek başına canlı sürüm kanıtı değildir.",
    )


def kontrol_bagimlilik_guvenligi(context: LocalContext) -> None:
    """Bilinen duyurular için bu Python ortamındaki asgari sürümleri denetle.

    Bu, genel bir zafiyet taraması veya uzaktaki Render sürümünü ölçen kontrol
    değildir. Kurulum araçlarının eksikliği bile bot çalışmasını durdurmaz, bu
    nedenle tüm bulgular uyarı olarak raporlanır.
    """
    print("\nPaket sürümleri yalnız bu Python ortamı içindir; Render build logunu (veya varsa Shell'i) kontrol edin.")
    try:
        from packaging.version import InvalidVersion, Version
    except ImportError:
        context.satir(context.WARN, "Paket sürümleri karşılaştırılamadı", "packaging kurulu değil; canlı kurucuyu çalıştırın.")
        return

    asgari = {
        "requests": "2.33.0",
        "python-dotenv": "1.2.2",
        "pytest": "9.0.3",
        "pip": "26.2",
        "setuptools": "84.1.0",
        "soupsieve": "4.0.0",
    }
    for paket, minimum in asgari.items():
        try:
            kurulu = context.metadata.version(paket)
        except context.metadata.PackageNotFoundError:
            context.satir(context.WARN, f"{paket} bu ortamda kurulu değil", "Dağıtım kurulumunu ve ortamı doğrulayın.")
            continue
        try:
            eski = Version(kurulu) < Version(minimum)
        except InvalidVersion:
            context.satir(context.WARN, f"{paket} sürümü karşılaştırılamadı", "Paket sürümünü ve kurulumu elle doğrulayın.")
            continue
        if eski:
            ipucu = f"En az {minimum}; canlı kurulum: bash scripts/install_deploy_dependencies.sh"
            if paket == "soupsieve":
                ipucu += "; Soup Sieve 4.x için Python 3.11.5+ gerekir, deploy hedefi 3.12'dir"
            context.satir(context.WARN, f"{paket} {kurulu}: bilinen duyurular için eski sürüm", ipucu)
        else:
            context.satir(context.OK, f"{paket} {kurulu}: bilinen asgari sürüm karşılanıyor",
                  "Bu kontrol tüm güvenlik açıklarını taramaz.")
