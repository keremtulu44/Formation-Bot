"""Ayrılmış gövdeler; durum ve geç bağlı bağımlılıklar çağıranın context'indedir."""
from __future__ import annotations

from telegram_commands import TelegramReply, TelegramStreamReply


def _komut_ai(_context, arguman: str):
    """Yalnız özel sahip DM'inde çalışan canlı AI teknik yorum komutu (`/ai HISSE [TF]`)."""
    from ai_prompt.service import is_ai_configured
    from telegram_commands import sohbet_anahtari

    komut_sohbeti_fn = getattr(_context._pkg, "komut_sohbeti", None)
    hedef_sohbet = str(komut_sohbeti_fn() if callable(komut_sohbeti_fn) else "").strip()
    if hedef_sohbet:
        dm_ham = getattr(_context._pkg._notifier_ref, "chat_id", "") or _context.os.getenv("TELEGRAM_CHAT_ID", "")
        dm_anahtar = sohbet_anahtari(dm_ham)
        hedef_anahtar = sohbet_anahtari(hedef_sohbet)
        grup_mu = False
        try:
            grup_mu = int(hedef_sohbet) < 0
        except (TypeError, ValueError):
            grup_mu = hedef_sohbet.startswith("@")
        if grup_mu or (dm_anahtar and hedef_anahtar != dm_anahtar):
            return "🔒 /ai komutu yalnızca özel sahip DM'inde çalışır."

    parcalar = [p.strip() for p in str(arguman or "").split() if p.strip()]
    if not parcalar or len(parcalar) > 2:
        return ("Kullanım: /ai HISSE [1s|2s|4s|1g]\n"
                "Örnek: /ai THYAO 1g\n"
                "Zaman dilimi yazılmazsa ana odak 4 saattir; diğer zaman dilimleri de bağlam olarak incelenir.")

    hisse = parcalar[0].upper()
    if hisse.endswith(".IS"):
        hisse = hisse[:-3]
    if not _context.re.fullmatch(r"[A-Z0-9]{1,12}", hisse):
        return f"Geçersiz sembol: {parcalar[0]}\nÖrnek: /ai BIMAS 4s"
    if _context.config.sembol_turu(hisse) != "hisse":
        return f"ℹ️ {hisse} BIST hissesi değil; /ai yalnızca BIST hisselerinde çalışır."

    tf = "4h"
    if len(parcalar) >= 2:
        secim = parcalar[1].lower()
        if secim in _context._pkg._GRAFIK_TF:
            tf = _context._pkg._GRAFIK_TF[secim]
        else:
            return f"Zaman dilimi tanınmadı: {parcalar[1]}\nGeçerli: 1s · 2s · 4s · 1g"

    notifier = _context._pkg._notifier_ref
    if notifier is None or not getattr(notifier, "enabled", False):
        return "Telegram DM gönderimi kapalı: /ai çalıştırılamıyor."
    if not is_ai_configured():
        return (
            "⚠️ Hiçbir AI sağlayıcısı yapılandırılmamış.\n"
            "Render Environment (veya .env) içine AI_WRAPPER_API_KEY "
            "ve/veya GEMINI_API_KEY_1 / GEMINI_API_KEY_2 ekleyin. ApiWrapper URL'si sabittir."
        )

    with _context._pkg._ai_is_kilidi:
        if _context._pkg._ai_aktif_is:
            return (
                f"⏳ {_context._pkg._ai_aktif_is.get('hisse', '?')} için AI analizi zaten hazırlanıyor; "
                "bitince yeniden deneyin."
            )
        istek = {"hisse": hisse, "tf": tf}
        _context._pkg._ai_aktif_is.update(istek)

    def baslat():
        try:
            _context.threading.Thread(
                target=_context._pkg._ai_isi_calistir,
                args=(istek, notifier, _context._pkg._deque_manager_ref),
                name="ai-komut-istegi",
                daemon=True,
            ).start()
        except Exception:
            with _context._pkg._ai_is_kilidi:
                _context._pkg._ai_aktif_is.clear()
            raise

    varsayilan_notu = " (varsayılan)" if len(parcalar) == 1 else ""
    return _context.ArkaPlanYaniti(
        f"⏳ {hisse} için AI analizi hazırlanıyor. Ana odak: {_context._tf_kisa(tf)}{varsayilan_notu}.\n"
        "Diğer zaman dilimleri de mevcut veriye göre bağlam olarak incelenir. "
        "Sonuç hazır olunca DM'e gelecek.",
        baslat,
    )


def _ai_isi_calistir(_context, istek, notifier, yonetici):
    from ai_prompt.service import run_manual_ai_analysis

    try:
        simdi = _context._pkg.datetime.now(_context.ISTANBUL_TZ)
        if yonetici is not None and hasattr(yonetici, "append_dataframe"):
            try:
                hisse = istek["hisse"]
                df_1h = yonetici.to_dataframe(hisse)
                durum_1h = _context._grafik_cache_tazelik_durumu(df_1h, "1h", simdi)
                if not durum_1h.get("taze"):
                    _context._pkg._grafik_tazele(hisse, "1h", yonetici, now=simdi)
                to_1d = getattr(yonetici, "to_gunluk_dataframe", None)
                df_1d = to_1d(hisse) if callable(to_1d) else None
                durum_1d = _context._grafik_cache_tazelik_durumu(df_1d, "1d", simdi)
                if not durum_1d.get("taze"):
                    _context._pkg._grafik_tazele(hisse, "1d", yonetici, now=simdi)
                simdi = _context._pkg.datetime.now(_context.ISTANBUL_TZ)
            except Exception as taze_hata:  # noqa: BLE001 - yenileme hatası önbellek analizini engellemez
                _context._pkg.logger.debug("/ai sınırlı veri tazeleme atlandı (%s): %s",
                                  istek.get("hisse"), type(taze_hata).__name__)
        metin = run_manual_ai_analysis(
            istek["hisse"],
            istek["tf"],
            deque_manager=yonetici,
            now=simdi,
        )
        notifier.send_text(metin)
    except Exception as hata:  # noqa: BLE001 - arka plan işi botu düşürmez
        _context._pkg.logger.warning("/ai iş hatası (%s): %s", istek.get("hisse"), type(hata).__name__)
        try:
            notifier.send_text(
                f"❌ {istek.get('hisse', '?')} AI analizi tamamlanamadı: {type(hata).__name__}"
            )
        except Exception as bildirim_hatasi:  # noqa: BLE001 - en iyi çaba; asıl hata yukarıda loglandı
            _context._pkg.logger.debug("/ai hata bildirimi gönderilemedi: %s", type(bildirim_hatasi).__name__)
    finally:
        with _context._pkg._ai_is_kilidi:
            _context._pkg._ai_aktif_is.clear()


def _ai_sohbet_chat_id(_context) -> str:
    notifier = _context._pkg._notifier_ref
    return str(
        getattr(notifier, "chat_id", "")
        or getattr(_context.config, "TELEGRAM_CHAT_ID", "")
        or _context.os.getenv("TELEGRAM_CHAT_ID", "")
    ).strip()


def _make__SohbetKomutu(_context):
    class _SohbetKomutu:
        """Sahip DM'ine özel model seçimi + açıkken düz metinle devam eden sohbet."""

        @staticmethod
        def _service():
            from ai_prompt import (
                ai_chat_is_active,
                ai_chat_model_revision,
                clear_ai_chat_history,
                get_ai_chat_models,
                run_ai_chat_turn,
                select_ai_chat_model,
                select_ai_chat_model_index,
                selected_ai_chat_model,
                start_ai_chat,
                stop_ai_chat,
            )
            return {
                "active": ai_chat_is_active,
                "revision": ai_chat_model_revision,
                "clear": clear_ai_chat_history,
                "models": get_ai_chat_models,
                "run": run_ai_chat_turn,
                "select": select_ai_chat_model,
                "select_index": select_ai_chat_model_index,
                "selected": selected_ai_chat_model,
                "start": start_ai_chat,
                "stop": stop_ai_chat,
            }

        def _keyboard(self, models) -> dict:
            service = self._service()
            selected = service["selected"]() or ""
            revision = service["revision"]()
            rows = []
            for start in range(0, len(models), 2):
                row = []
                for index in range(start, min(start + 2, len(models))):
                    option = models[index]
                    label = option.label if option.label == option.id else f"{option.label} · {option.id}"
                    row.append({
                        "text": ("✅ " if option.id == selected else "") + label[:60],
                        "callback_data": f"ai:model:{revision}:{index}",
                    })
                rows.append(row)
            rows.extend([
                [
                    {"text": "🔄 Yenile", "callback_data": "ai:refresh"},
                    {"text": "🧹 Geçmişi sil", "callback_data": "ai:clear"},
                ],
                [{"text": "⏹ Sohbeti kapat", "callback_data": "ai:close"}],
            ])
            return {"inline_keyboard": rows}

        def _ui_reply(self, models, note: str = "") -> TelegramReply:
            service = self._service()
            selected = service["selected"]() or "seçilmedi"
            state = "açık" if service["active"](_context._ai_sohbet_chat_id()) else "kapalı"
            available = ", ".join(option.id for option in models)
            lines = [f"💬 Telegram AI sohbeti {state}.", f"Seçili model: {selected}"]
            if available:
                lines.append(f"/models: {available}")
            if note:
                lines.append(note)
            lines.extend([
                "Mesajlarını doğrudan yaz; yanıt hazır olduğunda aynı mesajda gösterilir.",
                "Web modelinde canlı aramanın kullanıldığı her zaman doğrulanamaz; önemli bilgileri kaynaklarından kontrol et.",
                "Vision seçimi tek başına görsel göndermez; bu sohbet şu anda metinle çalışır.",
                "/sohbet model <id> ile listeden seç; /sohbet kapat ile durdur.",
            ])
            return _context.TelegramReply("\n".join(lines), self._keyboard(models))

        def _load_models(self, *, force: bool = False):
            return self._service()["models"](force_refresh=force)

        def _stream_reply(self, prompt: str) -> TelegramStreamReply | TelegramReply:
            service = self._service()
            chat_id = _context._ai_sohbet_chat_id()
            model = service["selected"]()
            if not model:
                try:
                    self._load_models(force=False)
                except Exception:
                    return _context.TelegramReply("Model listesi alınamadı. /sohbet ile yeniden deneyin.")
                model = service["selected"]()
            if not model:
                return _context.TelegramReply("Seçili model yok. /sohbet model <id> ile model seçin.")

            def stream(on_delta):
                result = service["run"](chat_id, prompt, on_delta=on_delta)
                if result.ok and result.text:
                    notes = []
                    provider = getattr(result, "provider", None)
                    actual_model = getattr(result, "model", None)
                    if provider and provider != "api_wrapper":
                        notes.append("Seçili servis yanıt vermedi; yanıt yedek sağlayıcıdan geldi.")
                    elif actual_model and actual_model != model:
                        notes.append(f"{model} kullanılamadı; yanıt {actual_model} yedeğinden geldi.")
                    if model == "web":
                        notes.append("Canlı web araması doğrulanamıyor; güncel bilgileri kaynaklarından kontrol et.")
                    return result.text + ("\n\n⚠️ " + " ".join(notes) if notes else "")
                if result.text:
                    return result.text + "\n\n⚠️ Yanıt akışı kesildi; yeniden deneyin."
                attempts = getattr(result, "attempts", ())
                statuses = {getattr(a, "http_status", None) for a in attempts if getattr(a, "provider", "") == "api_wrapper"}
                if 429 in statuses:
                    return "❌ ApiWrapper kota veya hız sınırına ulaştı; yedeklerden de yanıt alınamadı."
                if statuses & {401, 403}:
                    return "❌ ApiWrapper anahtarını veya yetkisini kontrol edin; yedeklerden de yanıt alınamadı."
                return "❌ Şu anda AI yanıtı alınamadı. Biraz sonra yeniden deneyin."

            return _context.TelegramStreamReply(prefix=f"🤖 Sohbet · {model}", stream=stream)

        def __call__(self, arguman: str):
            service = self._service()
            chat_id = _context._ai_sohbet_chat_id()
            parts = [part for part in str(arguman or "").split() if part]
            action = parts[0].lower() if parts else ""

            if action in {"kapat", "kapa", "off"}:
                service["stop"](chat_id)
                return _context.TelegramReply("💬 Sohbet kapatıldı. Yeniden başlatmak için /sohbet yazın.")
            if action in {"temizle", "sıfırla", "reset"}:
                service["clear"](chat_id)
                try:
                    models = self._load_models(force=False)
                    return self._ui_reply(models, "🧹 Konuşma geçmişi silindi.")
                except Exception:
                    return _context.TelegramReply("🧹 Geçmiş silindi. Model listesi şu an yenilenemedi.")
            if action == "model":
                if len(parts) < 2:
                    try:
                        models = service["start"](chat_id)
                        return self._ui_reply(models, "Bir modele dokunarak seçin.")
                    except Exception:
                        return _context.TelegramReply("Model listesi alınamadı; biraz sonra /sohbet model ile yeniden deneyin.")
                try:
                    selected = service["select"](parts[1], require_catalog=False)
                    models = service["start"](chat_id)
                    return self._ui_reply(models, f"✅ Model seçildi: {selected}")
                except Exception as exc:
                    return _context.TelegramReply(f"Model seçilemedi ({type(exc).__name__}). Geçerli kimliği /models listesinden seçin.")

            try:
                models = service["start"](chat_id)
            except Exception:
                return _context.TelegramReply("AI model servisine ulaşılamadı. Biraz sonra /sohbet ile yeniden deneyin.")
            if not parts:
                return self._ui_reply(models, "Sohbet hazır.")
            return self._stream_reply(str(arguman).strip())

        def text_handler(self, text: str):
            service = self._service()
            if not service["active"](_context._ai_sohbet_chat_id()):
                return None
            return self._stream_reply(str(text or "").strip()) if str(text or "").strip() else None

        def callback(self, data: str) -> TelegramReply | None:
            service = self._service()
            chat_id = _context._ai_sohbet_chat_id()
            if data == "ai:refresh":
                try:
                    models = service["start"](chat_id)
                    return self._ui_reply(models, "Model listesi yenilendi.")
                except Exception:
                    return _context.TelegramReply("Model listesi yenilenemedi; daha sonra tekrar deneyin.")
            if data == "ai:clear":
                service["clear"](chat_id)
                try:
                    return self._ui_reply(self._load_models(force=False), "🧹 Konuşma geçmişi silindi.")
                except Exception:
                    return _context.TelegramReply("🧹 Geçmiş silindi; model listesi alınamadı.")
            if data == "ai:close":
                service["stop"](chat_id)
                return _context.TelegramReply(
                    "💬 Sohbet kapatıldı. Yeniden başlatmak için /sohbet yazın.",
                    {"inline_keyboard": []},
                )
            if data.startswith("ai:model:"):
                pieces = data.split(":")
                if len(pieces) != 4 or not pieces[2].isdigit() or not pieces[3].isdigit():
                    return None
                try:
                    selected = service["select_index"](int(pieces[3]), int(pieces[2]))
                    return self._ui_reply(self._load_models(force=False), f"✅ Model seçildi: {selected}")
                except Exception as exc:
                    try:
                        models = self._load_models(force=False)
                    except Exception:
                        models = ()
                    message = f"{exc}"
                    return _context.TelegramReply(message, self._keyboard(models) if models else {"inline_keyboard": []})
            return None

    return _SohbetKomutu
