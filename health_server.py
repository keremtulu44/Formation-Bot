"""Small public liveness endpoint for Render Web Services.

Render provides PORT at runtime. The bot remains a normal long-running loop;
this HTTP server runs on a daemon thread so external monitors can check /health.

There is also a guarded /test route: it sends one real Telegram message so the
outbound path can be verified from a phone browser without a shell. It stays
disabled unless TELEGRAM_TEST_KEY is set, and the key must match.

Since the Telegram **webhook** mode was added, the same tiny server also carries
`POST /webhook`: Telegram pushes updates here, the JSON body is verified against
the `X-Telegram-Bot-Api-Secret-Token` header (set once via `setWebhook`'s
`secret_token`) and handed to `webhook_handler`. This removes the need for the
long-polling `getUpdates` loop, which a free Render instance cannot keep open
across sleep/restart cycles.

A7 (batch 6): the secret no longer travels in the URL path —
`POST /webhook/<secret>` is accepted only for backward compatibility while an
older registration is still active; the bot re-registers with the secret-free
path at startup. Public routes are additionally rate limited per client IP so a
stray caller cannot spam Telegram sends or webhook parsing. On `/webhook` the
secret is verified FIRST and the rate limit applies only to unauthenticated
callers: behind a proxy every external request shares one source IP, so
counting verified Telegram updates would let stray traffic (or a busy group)
starve real updates with 429s.

The route stays CLOSED (404, exactly like /test) unless TELEGRAM_WEBHOOK_SECRET
is set, so an unconfigured deployment exposes nothing to the outside.

Denetim B-4 + 2026-11-18 bildirim denetimi: `/health` her koşulda 200 döner
(Render health check davranışı değişmez) ama artık botun canlılığını, veri
sağlayıcılarını ve `health_provider` üzerinden DM/public bildirim kuyruklarını da
raporlar. `bildirim.durum` / `bildirim.nedenler` dış izleme için JSON alanlarıdır;
sorgusuz Render çağrısının HTTP kodunu değiştirmez. Monitör `?strict=1` ile
çağırırsa yalnızca heartbeat bayatken uç 503 döner.
`/ready` başlangıç tamamlanmadıkça veya kapanışta 503 döner; yalnız başlangıç
aşamasını gösterir, Telegram, veri veya Supabase sağlığını garanti etmez.
Bu modül main'i import etmez; veriyi yalnızca enjekte edilen callable'dan alır.
"""

import hmac
import http.client
import ipaddress
import json
import logging
import os
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from urllib.parse import parse_qs, urlparse

from secrets_redaction import redact_sensitive_text

logger = logging.getLogger(__name__)

TEST_MESSAGE = (
    "✅ Formation-Bot test mesaji.\n"
    "Telegram baglantisi calisiyor; alarmlar bu kanaldan gelecek."
)

# Sırsız webhook yolu: doğrulama `X-Telegram-Bot-Api-Secret-Token` başlığıyla yapılır.
WEBHOOK_YOL = "/webhook"
# MCP yolu: iç sunucuya (127.0.0.1) vekalet edilir; dış kapı Bearer token ister.
# Token yoksa yol hiç açılmaz (404). İşlem araçları iç sunucuda ayrıca
# MCP_ACTIONS_ENABLED=1 opt-in'ine tabidir. Bkz. docs/mimari/MCP_KULLANIMI.md
MCP_YOL = "/mcp"
MCP_PROXY_ZAMAN_ASIMI_SN = 120
# Cold-start connection-refused için kısa retry; JSON-RPC/HTTP hata retryı yok.
MCP_PROXY_RETRY_SAYISI = 6
MCP_PROXY_RETRY_ARALIK_SN = 0.2
# Eski (sır yol içinde) biçim: yalnız geriye dönük uyumluluk için kabul edilir;
# bot açılışta setWebhook ile sırsız yolu yeniden kaydeder.
WEBHOOK_YOL_ONEK = "/webhook/"

# Basit IP başına istek limiti (dakikada). 0 = kapalı.
VARSAYILAN_DAKIKA_LIMIT = 60

# Telegram güncellemeleri birkaç KB'dir. Content-Length ile gövde okuduğumuz için
# bozuk/kötü niyetli bir istek belleği şişirmesin diye üst sınır koyuyoruz.
WEBHOOK_MAKS_GOVDE_BAYT = 1_000_000
# Sahte istemci adresleri veya çok sayıda gerçek istemci belleği sınırsız büyütmesin.
MAKS_LIMIT_ISTEMCI = 4096


class _HealthHandler(BaseHTTPRequestHandler):
    # Timeout'lar: yavaş istemci (slowloris) tek handler'ı kitlemesin.
    timeout = 10

    def version_string(self):
        # Server başlığından sürüm gizle (bilgi sızıntısı).
        return "Formation-Bot"

    def end_headers(self):
        # Tüm yanıtlar (404/429 ve HEAD dahil) aynı güvenlik başlıklarını alır.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        super().end_headers()

    def _send_json(self, code, payload, headers=None):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                # Sağlık kontrolü istemcisi yanıtı beklemeden ayrılabilir.
                pass

    @staticmethod
    def _sir_eslesiyor(provided, expected):
        # compare_digest(str, str) ASCII dışı girdide TypeError fırlatır. Ağdan
        # gelen herhangi bir başlık/sorgu değeri güvenle reddedilebilmelidir.
        return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))

    def _test_enabled(self):
        expected = (getattr(self.server, "test_key", "") or "").strip()
        return bool(expected)

    def _istemci_ip(self) -> str:
        """Forwarded başlığı yalnız açıkça güvenilen proxy zincirinde kullanılır."""
        try:
            peer = ipaddress.ip_address(self.client_address[0])
        except (TypeError, ValueError, IndexError):
            return "?"
        networks = getattr(self.server, "trusted_proxy_networks", ())
        fwd = self.headers.get("X-Forwarded-For") or ""
        parts = fwd.split(",") if fwd and len(fwd) <= 4096 else []
        if len(parts) > 16:
            return str(peer)
        current = peer
        # En yakın hop'tan başlayıp ilk GÜVENİLMEYEN adreste dur. İstemcinin
        # başa eklediği sahte X-Forwarded-For değerleri bu sınırı aşamaz.
        for part in reversed(parts):
            if not any(current in network for network in networks):
                break
            try:
                current = ipaddress.ip_address(part.strip())
            except ValueError:
                return str(peer)
        return str(current)

    def _limit_asildi(self) -> bool:
        """IP başına kayan dakika penceresi; kayıtlar ve temizleme maliyeti sınırlı."""
        limit = int(getattr(self.server, "rate_limit_per_min", 0) or 0)
        if limit <= 0:
            return False
        simdi = time.monotonic()
        ip = self._istemci_ip()
        with self.server.rate_kilidi:
            kayitlar = self.server.rate_kayitlari
            if simdi >= getattr(self.server, "rate_son_temizlik", 0.0) + 60.0:
                for eski_ip, gecmis in list(kayitlar.items()):
                    if not gecmis or simdi - gecmis[-1] >= 60.0:
                        del kayitlar[eski_ip]
                self.server.rate_son_temizlik = simdi
            gecmis = [t for t in kayitlar.get(ip, []) if simdi - t < 60.0]
            if len(gecmis) >= limit or (ip not in kayitlar and len(kayitlar) >= MAKS_LIMIT_ISTEMCI):
                asildi = True
            else:
                gecmis.append(simdi)
                kayitlar[ip] = gecmis
                asildi = False
        if asildi:
            logger.warning("HTTP istek limiti aşıldı (IP=%s, limit=%s/dk)", ip, limit)
            self._send_json(429, {"ok": False, "error": "cok fazla istek"},
                            headers={"Retry-After": "60"})
        return asildi

    def _test_anahtari(self) -> str:
        """Başlıktan anahtar: X-Test-Key veya Authorization: Bearer <anahtar>."""
        baslik = (self.headers.get("X-Test-Key") or "").strip()
        if baslik:
            return baslik
        yetki = (self.headers.get("Authorization") or "").strip()
        if yetki.lower().startswith("bearer "):
            return yetki[7:].strip()
        return ""

    def _handle_test(self):
        # Endpoint kurulu degilse hic bilgi verme: herkesin bilgisi olmaz.
        if not self._test_enabled():
            self._send_json(404, {
                "ok": False,
                "error": "test endpoint kapali (TELEGRAM_TEST_KEY tanimli degil)",
            })
            return
        if self._limit_asildi():
            return

        # A7: anahtar artık başlıktan okunur (URL/erişim loglarına düşmesin).
        provided = self._test_anahtari()
        if not provided and getattr(self.server, "test_key_query", False):
            # Geriye dönük: telefon yer imleri için ?k= hâlâ kabul edilir ama
            # sır URL'de kalır; başlığa geçilmesi logla hatırlatılır.
            provided = parse_qs(urlparse(self.path).query).get("k", [""])[0]
            if provided:
                logger.warning(
                    "/test anahtarı URL sorgusunda geldi (?k=). Sır erişim loglarına düşer; "
                    "X-Test-Key başlığına geçin (TELEGRAM_TEST_KEY_QUERY=0 ile kapatılır)."
                )
        if not provided or not self._sir_eslesiyor(provided, self.server.test_key):
            self._send_json(403, {"ok": False, "error": "yanlis anahtar"})
            return

        sender = getattr(self.server, "test_sender", None)
        if sender is None:
            self._send_json(503, {
                "ok": False,
                "error": "bot henuz baslamadi, birkac saniye sonra tekrar dene",
            })
            return

        # HEAD bir durum sorgusudur; yan etki üretip Telegram mesajı göndermemeli.
        if self.command == "HEAD":
            self._send_json(200, {"ok": True})
            return
        try:
            ok, detail = sender(TEST_MESSAGE)
        except Exception as exc:  # noqa: BLE001 - /test sunucuyu düşürmesin
            logger.warning("/test Telegram denemesi başarısız: %s", redact_sensitive_text(
                exc, getattr(self.server, "test_key", ""), self._webhook_secret()))
            self._send_json(502, {"ok": False, "error": "test gonderilemedi"})
            return
        safe_detail = redact_sensitive_text(
            detail, getattr(self.server, "test_key", ""),
            getattr(self.server, "webhook_secret", ""),
        )
        logger.info("/test Telegram denemesi: ok=%s (%s)", ok, safe_detail)
        self._send_json(200 if ok else 502, {"ok": ok, "detail": safe_detail})

    def _send_health(self):
        # Sorgu dizesini AT: uptime monitörleri ve keep-alive iş akışı
        # `/health?ka=<zaman>` gibi önbellek kırıcı parametre ekler. Önceden
        # self.path ("/health?ka=...") tam eşleşmediği için 404 dönüyordu ve
        # ping "servis ölü" sanılıyordu. Sondaki tek slash da tolere edilir.
        yol = urlparse(self.path).path
        if len(yol) > 1:
            yol = yol.rstrip("/") or "/"
        if self.command == "OPTIONS" and (
                yol == MCP_YOL or yol.startswith(MCP_YOL + "/")):
            # Preflight yalnız protokolü sorgular; JSON-RPC/araç çağırmaz.
            # Token yoksa eski kapalı-yol sözleşmesi (404) korunur.
            if not self._mcp_token():
                self._send_json(404, {
                    "ok": False, "error": "mcp kapali (MCP_TOKEN tanimli degil)"})
            else:
                self.send_response(204)
                self.send_header("Allow", "GET, POST, DELETE, OPTIONS")
                self.send_header("Content-Length", "0")
                self.end_headers()
            return
        if yol in ("/", "/health", "/ready"):
            self._send_ok(ready=(yol == "/ready"))
            return
        if yol == "/test":
            self._handle_test()
            return
        if yol == MCP_YOL or yol.startswith(MCP_YOL + "/"):
            self._handle_mcp()
            return
        # Sırsız yol (yeni) + sır yol içinde (eski kayıt; geriye dönük).
        if yol == WEBHOOK_YOL or yol.startswith(WEBHOOK_YOL_ONEK):
            self._handle_webhook(yol)
            return
        self.send_error(404)

    # --- MCP proxy (okuma + opt-in işlem araçları) -------------------------
    def _mcp_token(self):
        return (getattr(self.server, "mcp_token", "") or "").strip()

    def _mcp_ic_port(self):
        try:
            return max(1, int(getattr(self.server, "mcp_ic_port", 18765) or 18765))
        except (TypeError, ValueError):
            return 18765

    def _handle_mcp(self):
        """`/mcp` isteğini iç MCP sunucusuna taşır (Bearer token zorunlu).

        Kimlik doğrulama burada yapılır; iç sunucu localhost'ta dinlediği
        için ikinci bir kapı gerekmez. Token tanımlı değilse yol 404 ile
        tamamen kapalıdır (varlığı belli edilmez).
        """
        from config import shutdown_requested

        if shutdown_requested():
            self._send_json(503, {"ok": False, "error": "kapanis_istendi"})
            return
        expected = self._mcp_token()
        if not expected:
            self._send_json(404, {
                "ok": False, "error": "mcp kapali (MCP_TOKEN tanimli degil)"})
            return
        baslik = (self.headers.get("Authorization") or "").strip()
        token = baslik[7:].strip() if baslik.lower().startswith("bearer ") else ""
        if not token or not self._sir_eslesiyor(token, expected):
            self._kimliksiz_reddet(401, "gecersiz mcp token")
            return
        if self.command not in ("GET", "POST", "DELETE"):
            self._send_json(405, {"ok": False, "error": "metod desteklenmiyor"})
            return
        govde = b""
        if self.command == "POST":
            govde = self._govde_oku()
            if govde is None:
                return
        iletilecek = {}
        for anahtar in ("Content-Type", "Accept", "Mcp-Session-Id",
                        "MCP-Protocol-Version"):
            deger = self.headers.get(anahtar)
            if deger:
                iletilecek[anahtar] = deger
        if govde and "Content-Type" not in iletilecek:
            iletilecek["Content-Type"] = "application/json"
        if "Accept" not in iletilecek:
            iletilecek["Accept"] = "application/json, text/event-stream"
        hedef = f"127.0.0.1:{self._mcp_ic_port()}"
        son_hata = None
        sonuc = None
        for deneme in range(MCP_PROXY_RETRY_SAYISI):
            if shutdown_requested():
                self._send_json(503, {"ok": False, "error": "kapanis_istendi"})
                return
            baglanti = None
            try:
                baglanti = http.client.HTTPConnection(
                    "127.0.0.1", self._mcp_ic_port(),
                    timeout=MCP_PROXY_ZAMAN_ASIMI_SN)
                baglanti.request(self.command, self.path,
                                 body=govde or None, headers=iletilecek)
                yanit = baglanti.getresponse()
                sonuc = (yanit.status, yanit.getheaders(), yanit.read())
                break
            except Exception as exc:  # noqa: BLE001 - proxy hatası sağlığı düşürmez
                son_hata = exc
                # Yalnız bağlantı reddi/sıfırlanması cold-start hatasıdır;
                # JSON-RPC, 4xx/5xx veya slow-response hatalarını retry etme.
                yeniden_denenebilir = isinstance(
                    exc, (ConnectionRefusedError, ConnectionResetError))
                if not yeniden_denenebilir or deneme + 1 >= MCP_PROXY_RETRY_SAYISI:
                    break
                time.sleep(MCP_PROXY_RETRY_ARALIK_SN)
            finally:
                if baglanti is not None:
                    baglanti.close()
        if sonuc is None:
            guvenli_hata = redact_sensitive_text(
                f"{type(son_hata).__name__}: {son_hata}", expected,
                getattr(self.server, "test_key", ""),
                getattr(self.server, "webhook_secret", ""),
            )[:500]
            logger.warning("MCP proxy hatasi (%s): %s", hedef, guvenli_hata)
            self._send_json(503, {
                "ok": False, "error": "mcp ic sunucusuna ulasilamadi",
                "hedef": hedef, "son_hata": guvenli_hata})
            return
        durum, basliklar, veri = sonuc
        self.send_response(durum)
        for anahtar, deger in basliklar:
            if anahtar.lower() in ("transfer-encoding", "connection",
                                   "content-length"):
                continue
            self.send_header(anahtar, deger)
        self.send_header("Content-Length", str(len(veri)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(veri)

    # --- Telegram webhook -------------------------------------------------
    def _webhook_secret(self):
        return (getattr(self.server, "webhook_secret", "") or "").strip()

    def _webhook_handler(self):
        return getattr(self.server, "webhook_handler", None)

    def _govde_oku(self):
        """Content-Length sınırlı gövde okuma. Hata halinde None (yanıt gönderilir)."""
        # HTTP framing belirsizse isteği kabul etme (proxy/handler ayrışması).
        if self.headers.get("Transfer-Encoding"):
            self._send_json(400, {"ok": False, "error": "transfer encoding desteklenmiyor"})
            return None
        get_all = getattr(self.headers, "get_all", None)
        lengths = get_all("Content-Length", []) if callable(get_all) else [self.headers.get("Content-Length")]
        if len(lengths) != 1:
            self._send_json(400, {"ok": False, "error": "gecersiz content length"})
            return None
        raw = str(lengths[0] or "").strip()
        try:
            uzunluk = int(raw) if raw.isascii() and raw.isdigit() else 0
        except ValueError:
            uzunluk = 0
        if uzunluk <= 0:
            self._send_json(400, {"ok": False, "error": "govde bos"})
            return None
        if uzunluk > WEBHOOK_MAKS_GOVDE_BAYT:
            self._send_json(413, {"ok": False, "error": "govde cok buyuk"})
            return None
        try:
            govde = self.rfile.read(uzunluk)
            if len(govde) != uzunluk:
                self._send_json(400, {"ok": False, "error": "govde eksik"})
                return None
            return govde
        except (OSError, TimeoutError) as exc:
            logger.warning(
                "Webhook govdesi okunamadi: %s",
                redact_sensitive_text(
                    exc, self._webhook_secret(), getattr(self.server, "test_key", "")
                ),
            )
            self._send_json(400, {"ok": False, "error": "govde okunamadi"})
            return None

    def _kimliksiz_reddet(self, kod: int, mesaj: str) -> None:
        """Kimliği doğrulanamayan isteği hız sınırına tabi tutup reddeder.

        Sınır aşılırsa `_limit_asildi` 429'u kendisi gönderir; 403 yazılmaz.
        """
        if self._limit_asildi():
            return
        self._send_json(kod, {"ok": False, "error": mesaj})

    def _handle_webhook(self, yol: str):
        """Telegram güncellemesini işleyiciye verir (`POST /webhook`).

        Sıra: (1) uç kurulu mu, (2) kimlik doğrulama — sırsız yolda
        `X-Telegram-Bot-Api-Secret-Token` başlığı ZORUNLU, eski `<secret>`
        yolunda yol parçası + (varsa) başlık, (3) JSON çözümle, (4) işleyiciyi
        çağır. Yanıt 200 olmazsa Telegram güncellemeyi tekrar gönderir; bu
        yüzden işleyici hatasında 500 döneriz (update kaybolmaz).
        """
        expected = self._webhook_secret()
        # Uç kurulu değilse varlığını bile belli etme (aynı /test kuralı).
        if not expected:
            self._send_json(404, {
                "ok": False,
                "error": "webhook kapali (TELEGRAM_WEBHOOK_SECRET tanimli degil)",
            })
            return

        # KİMLİK ÖNCE, hız sınırı YALNIZ kimliksiz isteklere: Render gibi bir vekil
        # arkasında bütün dış istekler aynı kaynak IP'den görünür ve hız sınırı
        # tek kovada sayılır. Eski sıra (önce sınır) yoğun bir grupta Telegram'ın
        # kendi güncellemelerini 429 ile aç bırakabiliyordu; sahte trafik de gerçek
        # güncellemeleri tıkayabiliyordu. Doğrulanmış istek zaten pahalı işi
        # (gövde okuma, JSON, işleyici) hak etmiştir; sınırın amacı kimliksiz
        # çağrıların Telegram gönderimi/ayrıştırma tetiklemesini engellemekti.
        # Karşılaştırmalar sabit zamanlı: sır uzunluğu/prefix'i zamanlamadan sızmasın.
        yol_sirri = yol[len(WEBHOOK_YOL_ONEK):] if yol.startswith(WEBHOOK_YOL_ONEK) else ""
        if yol_sirri:
            logger.warning(
                "Webhook isteği ESKİ sırlı yoldan geldi (/webhook/<secret>). "
                "Sır adres/erişim loglarında görünür; bot açılışta sırsız yolu kaydeder."
            )
            if not self._sir_eslesiyor(yol_sirri, expected):
                self._kimliksiz_reddet(403, "yanlis webhook adresi")
                return

        baslik = (self.headers.get("X-Telegram-Bot-Api-Secret-Token") or "").strip()
        if baslik:
            if not self._sir_eslesiyor(baslik, expected):
                self._kimliksiz_reddet(403, "yanlis secret token basligi")
                return
        elif not yol_sirri:
            # Sırsız yolda başlık yoksa istek kimliksizdir: reddet.
            self._kimliksiz_reddet(403, "secret token basligi gerekli")
            return

        # GET: telefondan tarayıcıyla durum kontrolü. Güncelleme işlemez, sır sızdırmaz.
        if self.command in ("GET", "HEAD"):
            self._send_json(200, {
                "ok": True,
                "webhook": "hazir",
                "bot_hazir": self._webhook_handler() is not None,
                "time": datetime.now(timezone.utc).isoformat(),
            })
            return

        govde = self._govde_oku()
        if govde is None:
            return
        try:
            guncelleme = json.loads(govde.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            logger.warning(
                "Webhook JSON cozumlenemedi: %s",
                redact_sensitive_text(
                    exc, self._webhook_secret(), getattr(self.server, "test_key", "")
                ),
            )
            self._send_json(400, {"ok": False, "error": "JSON cozumlenemedi"})
            return
        if not isinstance(guncelleme, dict):
            self._send_json(400, {"ok": False, "error": "guncelleme bir nesne olmali"})
            return

        isleyici = self._webhook_handler()
        from config import shutdown_requested

        if shutdown_requested():
            self._send_json(503, {"ok": False, "error": "kapanis_istendi"})
            return
        if isleyici is None:
            # Bot henüz komutları kurmadı (açılış sırasındaki ilk veri yüklemesi).
            # 503 -> Telegram tekrar dener, komut kaybolmaz.
            self._send_json(503, {
                "ok": False,
                "error": "bot henuz baslamadi, birkac saniye sonra tekrar dene",
            })
            return

        try:
            kod = isleyici(guncelleme)
        except Exception as exc:  # noqa: BLE001 - tek güncelleme sunucuyu düşürmesin
            logger.error(
                "Webhook isleyicisi hata verdi: %s",
                redact_sensitive_text(
                    exc, self._webhook_secret(), getattr(self.server, "test_key", "")
                ),
            )
            self._send_json(500, {"ok": False, "error": "isleyici hatasi"})
            return

        if not isinstance(kod, int):
            kod = 200
        self._send_json(kod, {
            "ok": kod < 400,
            "update_id": guncelleme.get("update_id"),
        })

    def _canlilik_ozeti(self):
        """health_provider'dan (varsa) canlılık alanlarını al; hata olsa bile uç düşmesin.

        Denetim B-4: bu modül main'i import etmez; özet dışarıdan enjekte edilir.
        Sağlayıcı patlarsa /health yine 200 döner, yalnız 'canlilik_hatasi' alanı eklenir.
        """
        saglayici = getattr(self.server, "health_provider", None)
        if not callable(saglayici):
            return None
        try:
            ozet = saglayici()
        except Exception as exc:  # noqa: BLE001 - /health asla 500 dönmemeli
            logger.warning("Canlılık özeti alınamadı: %s", type(exc).__name__)
            return {"heartbeat_stale": None, "canlilik_hatasi": type(exc).__name__}
        return ozet if isinstance(ozet, dict) else None

    def _strict_istendi(self) -> bool:
        """`?strict=1` ile çağıran monitör, bayat heartbeat'te 503 ister."""
        sorgu = parse_qs(urlparse(self.path).query)
        deger = (sorgu.get("strict", ["0"])[0] or "").strip().lower()
        return deger not in ("", "0", "false", "no")

    def _send_ok(self, ready=False):
        # Render bu değişkenleri deploy sırasında enjekte eder: hangi commit'in
        # canlı olduğunu /health'ten görebilmek, "deploy düştü mü?" sorusunu
        # log/dashboard gezmeden cevaplar (deploy_check.py bunu karşılaştırır).
        payload = {
            "status": "ok",
            "service": "formation-bot",
            "time": datetime.now(timezone.utc).isoformat(),
        }
        commit = (os.environ.get("RENDER_GIT_COMMIT") or "").strip()
        if commit:
            payload["commit"] = commit[:7]
        branch = (os.environ.get("RENDER_GIT_BRANCH") or "").strip()
        if branch:
            payload["branch"] = branch
        # --- CANLILIK (denetim B-4) ---
        # Render'ın health check'i sorgusuz `/health` çağırır -> her zaman 200.
        # Gerçek canlılık ayrı alanlarda raporlanır; monitör ?strict=1 ile
        # bayat heartbeat'i 503'e çevirebilir.
        canli = self._canlilik_ozeti()
        if canli:
            payload.update(canli)
        kod = 200
        if ready and payload.get("startup_complete") is not True:
            kod = 503
            payload["status"] = "hazir_degil"
        elif self._strict_istendi() and payload.get("heartbeat_stale") is True:
            kod = 503
            payload["status"] = "bayat"
        self._send_json(kod, payload)

    def do_GET(self):
        self._send_health()

    def do_HEAD(self):
        self._send_health()

    def do_POST(self):
        # Webhook dışındaki POST'lar da aynı yönlendirmeden geçer: /health -> 200 JSON,
        # /test -> 404/403, /webhook/<secret> -> güncelleme. Bilinmeyen yol 404.
        self._send_health()

    def do_OPTIONS(self):
        self._send_health()

    def log_message(self, format, *args):
        # Avoid one info log for each monitor request, and never store route keys.
        try:
            message = format % args if args else format
        except Exception:
            message = f"{format} {args}"
        safe_message = redact_sensitive_text(
            message,
            getattr(self.server, "test_key", ""),
            getattr(self.server, "webhook_secret", ""),
            getattr(self.server, "mcp_token", ""),
        )
        logger.debug("Health HTTP: %s", safe_message)


def start_render_health_server(environ=None, test_sender=None,
                               webhook_handler=None, webhook_secret=None,
                               health_provider=None):
    """Start on Render's injected PORT; in local/systemd mode do nothing.

    test_sender(text) -> (ok, detail) enables the guarded /test route that sends
    one real Telegram message. It stays 404 unless TELEGRAM_TEST_KEY is set.

    webhook_handler(update) -> int (HTTP kodu, None=200) enables the guarded
    /webhook/<secret> route. It stays 404 unless TELEGRAM_WEBHOOK_SECRET is set;
    the secret comes from `webhook_secret` (tercih edilir) ya da aynı adlı env
    değişkeninden.

    health_provider() -> dict enables the liveness fields on /health (heartbeat
    yaşı, tarama sürüyor mu, seans açık mı). Verilmezse /health eski hâliyle
    yalnız status/service/time/commit/branch döner. `/health?strict=1` çağrısı,
    heartbeat bayatken 503 döner (Render'ın kendi health check'i sorgusuz
    çağırdığı için bu davranış yalnız monitörleri etkiler).
    """
    environ = os.environ if environ is None else environ
    raw_port = str(environ.get("PORT") or "").strip()
    if not raw_port:
        logger.info("PORT env yok; Render health endpoint başlatılmadı")
        return None

    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f"Geçersiz PORT ortam değişkeni: {raw_port!r}") from exc
    if not (0 <= port <= 65535):
        raise ValueError(f"PORT 0..65535 aralığında olmalı: {port}")
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthHandler)
    server.daemon_threads = True
    # Handler sınıfına değil sunucuya tak: instance attribute binding sorunu olmaz.
    server.test_sender = test_sender
    server.test_key = (environ.get("TELEGRAM_TEST_KEY") or "").strip()
    server.webhook_handler = webhook_handler
    # Denetim B-4: /health canlılık alanları (main, _saglik_ozeti'ni enjekte eder).
    server.health_provider = health_provider
    if webhook_secret is None:
        webhook_secret = environ.get("TELEGRAM_WEBHOOK_SECRET")
    server.webhook_secret = (webhook_secret or "").strip()
    # MCP kapısı: token env'den; yoksa /mcp yolu kapalı kalır. İşlemler ayrıca opt-in.
    server.mcp_token = (environ.get("MCP_TOKEN") or "").strip().strip('"').strip("'")
    try:
        server.mcp_ic_port = max(1, int((environ.get("MCP_IC_PORT") or "18765").strip()))
    except ValueError:
        server.mcp_ic_port = 18765
    # A7: public uçlarda IP başına istek limiti + sorgu anahtarı politikası.
    try:
        server.rate_limit_per_min = max(0, int((environ.get("HEALTH_RATE_LIMIT_PER_MIN")
                                                or VARSAYILAN_DAKIKA_LIMIT)))
    except (TypeError, ValueError):
        server.rate_limit_per_min = VARSAYILAN_DAKIKA_LIMIT
    server.rate_kayitlari = {}
    server.rate_kilidi = Lock()
    server.rate_son_temizlik = 0.0
    server.trusted_proxy_networks = []
    for raw_network in str(environ.get("HEALTH_TRUSTED_PROXY_CIDRS") or "").split(","):
        if not raw_network.strip():
            continue
        try:
            server.trusted_proxy_networks.append(ipaddress.ip_network(raw_network.strip(), strict=False))
        except ValueError:
            logger.warning("Geçersiz HEALTH_TRUSTED_PROXY_CIDRS girdisi yok sayıldı")
    server.test_key_query = (
        str(environ.get("TELEGRAM_TEST_KEY_QUERY", "0") or "0").strip().lower()
        not in ("0", "false", "no", "off", "kapali", "kapalı")
    )
    thread = Thread(
        target=server.serve_forever,
        kwargs={"poll_interval": 0.5},
        name="render-health-server",
        daemon=True,
    )
    thread.start()
    logger.info(f"Render health endpoint 0.0.0.0:{port} üzerinde başladı (/health)")
    if callable(health_provider):
        logger.info("GET /health canlılık alanlarını döndürür "
                    "(heartbeat yaşı; ?strict=1 -> bayatsa 503)")
    if server.test_key:
        logger.info("Telegram /test ucu etkin (TELEGRAM_TEST_KEY tanimli, anahtar X-Test-Key basliginda)")
        if server.test_key_query:
            logger.warning("TELEGRAM_TEST_KEY_QUERY=1: ?k= sorgu anahtari hâlâ kabul ediliyor (sır URL'de)")
    else:
        logger.info("Telegram /test ucu kapali (TELEGRAM_TEST_KEY tanimli degil)")
    if server.rate_limit_per_min:
        logger.info(f"HTTP rate limit: IP başına {server.rate_limit_per_min} istek/dk")
    if server.webhook_secret:
        # Sırrın kendisi ASLA loglanmaz; yalnızca ucun açık olduğu söylenir.
        logger.info("Telegram webhook ucu etkin (POST /webhook, secret X-Telegram-Bot-Api-Secret-Token basliginda)")
        if webhook_handler is None:
            logger.warning("Webhook ucu acik ama isleyici yok; guncellemeler 503 alacak")
    else:
        logger.info("Telegram webhook ucu kapali (TELEGRAM_WEBHOOK_SECRET tanimli degil)")
    return server
