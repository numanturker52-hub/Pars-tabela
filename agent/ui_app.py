#!/usr/bin/env python3
"""PC Agent — modern masaüstü arayüzü."""

from __future__ import annotations

import sys
import threading
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import customtkinter as ctk

from agent.brain import ollama_available, ollama_models
from agent.config import hands_free_active, load_config, save_user_flags
from agent.handsfree import (
    extract_command,
    parse_confirm_speech,
    parse_dictation_cmd,
    parse_handsfree_cmd,
    parse_pause_cmd,
    parse_ui_window_cmd,
    wake_words,
)
from agent.ollama_lifecycle import end_managed
from agent.orchestrator import AgentOrchestrator
from agent.safety import set_confirm_hook
from agent.startup import disable_startup, enable_startup, ensure_ui_startup, startup_status
from agent.ui_confirm import ConfirmBridge, try_typed_confirm
from agent.ui_helpers import (
    format_task_card,
    format_tool_progress,
    system_panel_snapshot,
)
from agent.voice import (
    is_speaking,
    listen,
    offline_stt_ready,
    speak,
    speak_sync,
    stt_available,
    tts_available,
)
from agent.win_tray import TrayHost, format_hotkey

# ── Tema ──────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

COLORS = {
    "bg": "#0c0c0f",
    "sidebar": "#131318",
    "surface": "#1a1a22",
    "surface2": "#22222c",
    "accent": "#5b6cff",
    "accent_hover": "#7280ff",
    "text": "#ececf1",
    "muted": "#8b8b9a",
    "user_bubble": "#3d4fcc",
    "agent_bubble": "#1e1e28",
    "ok": "#34d399",
    "warn": "#fbbf24",
    "err": "#f87171",
}


class PCAgentApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PC Agent")
        self.geometry("1080x720")
        self.minsize(860, 560)
        self.configure(fg_color=COLORS["bg"])

        self.cfg = load_config()
        enable_sched = bool(self.cfg.get("scheduler_in_ui", True))
        self.agent = AgentOrchestrator(self.cfg, enable_scheduler=enable_sched)
        self.agent.on_tool = self._on_tool_progress
        self._busy = False
        self._listening = False
        self._voice_reply = bool(self.cfg.get("voice_reply", False))
        self._hands_free = hands_free_active(self.cfg, stt_ok=stt_available(self.cfg))
        self._hf_hold = False
        self._hf_paused = False
        self._hf_primed = False
        self._hf_greeted = False
        self._dictating = False
        self._hf_thread: threading.Thread | None = None
        self._tray: TrayHost | None = None
        self._force_quit = False
        self._confirm = ConfirmBridge()
        self._system_panel = None

        set_confirm_hook(self._thread_safe_confirm)
        self._build_ui()
        self._refresh_status()
        self._schedule_task_poll()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_tray()
        if self._hands_free and stt_available(self.cfg):
            self.after(800, lambda: self._set_hands_free(True, persist=False))

    # ── Onay (GUI thread) ─────────────────────────────────────

    def _thread_safe_confirm(self, description: str) -> bool:
        """Ses, yazi (evet/hayir) veya dialog — hangisi once gelirse."""
        self._confirm.begin()
        self.after(0, lambda: self._arm_confirm_ui(description))
        if self._hands_free and stt_available(self.cfg):
            threading.Thread(
                target=self._voice_confirm_listen,
                args=(description,),
                daemon=True,
            ).start()
        result = self._confirm.wait()
        self.after(0, self._disarm_confirm_ui)
        return result

    def _arm_confirm_ui(self, description: str) -> None:
        self._add_message(
            "agent",
            f"Onay gerekli: {description}\n"
            "Yazın: evet / hayır  —  veya sesle söyleyin  —  veya pencereden seçin.",
        )
        self.btn_send.configure(state="normal", text="Onayla")
        self.lbl_status.configure(text="Onay bekleniyor — evet / hayır")
        self._show_confirm_dialog(description)

    def _disarm_confirm_ui(self) -> None:
        dlg = getattr(self, "_confirm_dlg", None)
        if dlg is not None:
            try:
                dlg.protocol("WM_DELETE_WINDOW", lambda: None)
                dlg.destroy()
            except Exception:
                pass
            self._confirm_dlg = None
        if self._busy:
            self.btn_send.configure(state="disabled", text="...")
        else:
            self.btn_send.configure(state="normal", text="Gönder")

    def _voice_confirm_listen(self, description: str) -> None:
        speak_sync(f"Onay gerekli. {description}. Evet veya hayır deyin, ya da yazın.")
        lang = self.cfg.get("voice_lang", "tr-TR")
        for _ in range(2):
            if not self._confirm.is_pending():
                return
            res = listen(timeout=10, phrase_limit=4, language=lang, cfg=self.cfg)
            if not self._confirm.is_pending():
                return
            ans = parse_confirm_speech((res or {}).get("text") or "")
            if ans is True:
                if self._confirm.complete(True):
                    speak_sync("Tamam.")
                return
            if ans is False:
                if self._confirm.complete(False):
                    speak_sync("İptal.")
                return
            speak_sync("Evet veya hayır deyin, ya da yazın.")
        if self._confirm.is_pending():
            self.after(
                0,
                lambda: self._add_message(
                    "agent",
                    "Ses alınamadı. Onay için yazın: evet veya hayır",
                ),
            )

    def _show_confirm_dialog(self, description: str) -> None:
        dlg = ctk.CTkToplevel(self)
        self._confirm_dlg = dlg
        dlg.title("Onay Gerekli")
        dlg.geometry("460x280")
        dlg.configure(fg_color=COLORS["surface"])
        dlg.transient(self)

        ctk.CTkLabel(
            dlg,
            text="Bu işlem onay gerektiriyor",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["text"],
        ).pack(pady=(20, 8))

        ctk.CTkLabel(
            dlg,
            text=description,
            wraplength=400,
            font=ctk.CTkFont(size=13),
            text_color=COLORS["muted"],
        ).pack(padx=20, pady=8)

        typed = ctk.CTkEntry(
            dlg,
            placeholder_text="evet veya hayır yazın",
            width=280,
            height=32,
        )
        typed.pack(pady=(4, 0))

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(pady=16)

        def finish(value: bool) -> None:
            self._confirm.complete(value)
            dlg.protocol("WM_DELETE_WINDOW", lambda: None)
            try:
                dlg.destroy()
            except Exception:
                pass
            if getattr(self, "_confirm_dlg", None) is dlg:
                self._confirm_dlg = None

        def yes():
            finish(True)

        def no():
            finish(False)

        def on_typed(_event=None):
            ans = parse_confirm_speech(typed.get().strip())
            if ans is True:
                yes()
            elif ans is False:
                no()
            return "break"

        typed.bind("<Return>", on_typed)
        dlg.protocol("WM_DELETE_WINDOW", no)

        ctk.CTkButton(
            btn_row,
            text="Evet, devam",
            width=120,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            command=yes,
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            btn_row,
            text="İptal",
            width=100,
            fg_color=COLORS["surface2"],
            hover_color="#333",
            command=no,
        ).pack(side="left", padx=8)

        dlg.focus_force()
        typed.focus_set()

    # ── UI yapisi ─────────────────────────────────────────────

    def _build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._build_header()
        self._build_sidebar()
        self._build_chat()
        self._build_input_bar()

    def _build_header(self):
        hdr = ctk.CTkFrame(self, fg_color=COLORS["sidebar"], height=56, corner_radius=0)
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew")
        hdr.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            hdr,
            text="PC Agent",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, padx=20, pady=12, sticky="w")

        ctk.CTkLabel(
            hdr,
            text="Yerel yapay zeka asistanı — talimatlarınızı uygular",
            font=ctk.CTkFont(size=12),
            text_color=COLORS["muted"],
        ).grid(row=0, column=1, padx=8, pady=12, sticky="w")

        status_frame = ctk.CTkFrame(hdr, fg_color="transparent")
        status_frame.grid(row=0, column=2, padx=16, pady=8, sticky="e")

        self.lbl_ollama = ctk.CTkLabel(status_frame, text="● Ollama", font=ctk.CTkFont(size=12))
        self.lbl_ollama.pack(side="left", padx=10)

        self.lbl_model = ctk.CTkLabel(
            status_frame, text="", font=ctk.CTkFont(size=11), text_color=COLORS["muted"]
        )
        self.lbl_model.pack(side="left", padx=4)

    def _build_sidebar(self):
        side = ctk.CTkFrame(self, fg_color=COLORS["sidebar"], width=260, corner_radius=0)
        side.grid(row=1, column=0, sticky="nsew")
        side.grid_propagate(False)

        ctk.CTkLabel(
            side,
            text="Zamanlanmış Görevler",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=16, pady=(16, 8))

        ctk.CTkButton(
            side,
            text="Yenile",
            width=80,
            height=28,
            font=ctk.CTkFont(size=12),
            fg_color=COLORS["surface2"],
            hover_color=COLORS["surface"],
            command=self._load_tasks,
        ).pack(anchor="w", padx=16, pady=(0, 8))

        self.task_list = ctk.CTkScrollableFrame(side, fg_color=COLORS["surface"], corner_radius=8)
        self.task_list.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        ctk.CTkLabel(
            side,
            text="Hızlı talimatlar",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=16, pady=(8, 6))

        quick_cmds = [
            ("İndirilenleri listele", "indirilenleri listele"),
            ("Son indirileni aç", "son indirdigimi ac"),
            ("Masaüstünü aç", "masaustunu ac"),
            ("Pencereleri küçült", "pencereleri kucult"),
            ("Pil durumu", "pil durumu"),
            ("Wi-Fi durumu", "wifi durumu"),
            ("Sesi kapat", "sesi kapat"),
            ("Son ekran görüntüsü", "son ekran goruntusunu ac"),
            ("Son belgeyi aç", "son belgeyi ac"),
            ("Uykuya al", "uyku"),
            ("Ekranı kapat", "ekrani kapat"),
            ("Panodaki resmi kaydet", "panodaki resmi kaydet"),
            ("Resimleri listele", "resimleri listele"),
            ("Temp aç", "temp ac"),
            ("Görev yöneticisi", "gorev yoneticisi"),
            ("Eller serbest", "eller serbest"),
            ("Disk durumu", "disk durumu"),
            ("Son videoyu aç", "son videoyu ac"),
            ("Ekranı anlat", "ekrani anlat"),
            ("Pencereleri listele", "pencereleri listele"),
            ("Sistem bilgisi", "sistem bilgisi"),
            ("Ollama durumu", "ollama calisiyor mu"),
            ("Görevleri göster", "gorevler"),
            ("İzleyiciler", "izleyiciler"),
            ("İndeks durumu", "indeks durumu"),
            ("Başlangıç durumu", "baslangic durumu"),
            ("Pano geçmişi", "pano gecmisi"),
            ("Ne öğrendin?", "ne ogrendin"),
            ("İnternet araştır", "internette ara Python 3.12 yenilikleri"),
            ("Kod modu", "kod modu"),
        ]
        for label, cmd in quick_cmds:
            ctk.CTkButton(
                side,
                text=label,
                anchor="w",
                height=32,
                font=ctk.CTkFont(size=12),
                fg_color="transparent",
                hover_color=COLORS["surface2"],
                text_color=COLORS["muted"],
                command=lambda c=cmd: self._insert_and_send(c),
            ).pack(fill="x", padx=12, pady=2)

        ctk.CTkLabel(
            side,
            text="Kod modu",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=16, pady=(8, 4))

        proj = self.agent.coding.project_dir()
        self.lbl_code_project = ctk.CTkLabel(
            side,
            text=f"Proje: {proj}",
            font=ctk.CTkFont(size=10),
            text_color=COLORS["muted"],
            wraplength=220,
            justify="left",
        )
        self.lbl_code_project.pack(anchor="w", padx=16, pady=(0, 6))

        ctk.CTkLabel(
            side,
            text="Ayarlar",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=16, pady=(12, 6))

        self.sw_auto_write = ctk.CTkSwitch(
            side,
            text="Yazmada otomatik onay",
            font=ctk.CTkFont(size=11),
            command=self._sync_settings,
        )
        self.sw_auto_write.pack(anchor="w", padx=16, pady=2)
        if self.cfg.get("auto_confirm_write"):
            self.sw_auto_write.select()

        self.sw_auto_exec = ctk.CTkSwitch(
            side, text="Shell otomatik onay", font=ctk.CTkFont(size=11), command=self._sync_settings
        )
        self.sw_auto_exec.pack(anchor="w", padx=16, pady=2)
        if self.cfg.get("auto_confirm_exec"):
            self.sw_auto_exec.select()

        self.sw_auto_gui = ctk.CTkSwitch(
            side,
            text="GUI (fare/klavye) otomatik onay",
            font=ctk.CTkFont(size=11),
        )
        self.sw_auto_gui.pack(anchor="w", padx=16, pady=2)
        if self.cfg.get("auto_confirm_gui"):
            self.sw_auto_gui.select()
        self.sw_auto_gui.configure(command=self._sync_settings)

        self.sw_notify = ctk.CTkSwitch(
            side,
            text="Masaüstü bildirimleri",
            font=ctk.CTkFont(size=11),
        )
        self.sw_notify.pack(anchor="w", padx=16, pady=2)
        if self.cfg.get("notifications", True):
            self.sw_notify.select()
        self.sw_notify.configure(command=self._sync_settings)

        self.sw_startup = ctk.CTkSwitch(
            side,
            text="Windows ile başlat",
            font=ctk.CTkFont(size=11),
        )
        self.sw_startup.pack(anchor="w", padx=16, pady=2)
        if startup_status().get("enabled"):
            self.sw_startup.select()
        self.sw_startup.configure(command=self._toggle_startup)

        ctk.CTkButton(
            side,
            text="Sistem Paneli",
            height=30,
            font=ctk.CTkFont(size=12),
            fg_color=COLORS["surface2"],
            hover_color=COLORS["surface"],
            command=self._open_system_panel,
        ).pack(fill="x", padx=12, pady=(8, 4))

        self.sw_voice = ctk.CTkSwitch(
            side,
            text="Sesli yanıt (TTS)",
            font=ctk.CTkFont(size=11),
            command=self._toggle_voice_reply,
        )
        self.sw_voice.pack(anchor="w", padx=16, pady=2)
        if self._voice_reply:
            self.sw_voice.select()

        self.sw_hands_free = ctk.CTkSwitch(
            side,
            text="Eller serbest (sürekli dinle)",
            font=ctk.CTkFont(size=11),
            command=self._toggle_hands_free,
        )
        self.sw_hands_free.pack(anchor="w", padx=16, pady=2)
        if self._hands_free:
            self.sw_hands_free.select()

        mic_ok = stt_available(self.cfg)
        tts_ok = tts_available()
        stt_mode = (
            "Vosk (yerel)"
            if offline_stt_ready(self.cfg)
            else (
                "Google (internet)"
                if self.cfg.get("stt_engine", "auto") != "vosk"
                else "Vosk modeli yok"
            )
        )
        ctk.CTkLabel(
            side,
            text=f"Mikrofon: {'OK' if mic_ok else 'pyaudio gerekli'}\n"
            f"STT: {stt_mode}\n"
            f"TTS: {'OK' if tts_ok else 'pyttsx3 gerekli'}\n"
            f"Tepsi: {format_hotkey(str(self.cfg.get('hotkey') or 'ctrl+alt+a'))}",
            font=ctk.CTkFont(size=10),
            text_color=COLORS["muted"],
            justify="left",
        ).pack(anchor="w", padx=16, pady=(4, 8))

    def _build_chat(self):
        chat_wrap = ctk.CTkFrame(self, fg_color=COLORS["bg"], corner_radius=0)
        chat_wrap.grid(row=1, column=1, sticky="nsew", padx=(0, 0), pady=0)
        chat_wrap.grid_rowconfigure(0, weight=1)
        chat_wrap.grid_columnconfigure(0, weight=1)

        self.chat = ctk.CTkScrollableFrame(chat_wrap, fg_color=COLORS["bg"], corner_radius=0)
        self.chat.grid(row=0, column=0, sticky="nsew", padx=12, pady=12)
        self.chat.grid_columnconfigure(0, weight=1)

        self._add_message(
            "agent",
            "Merhaba! Ben PC Agent.\n\n"
            "Yazı veya mikrofon ile talimat verin. Eller serbest: bir kez Mic'e "
            "basıp 'eller serbest' deyin; sonra 'ajan' deyip komut verin. "
            "Onay da sesle (evet / hayır).\n\n"
            f"Tepsi: kapatınca gizlenir. Kısayol: "
            f"{format_hotkey(str(self.cfg.get('hotkey') or 'ctrl+alt+a'))}.\n\n"
            "Örnek: ajan pencereleri küçült",
        )
        self._restore_recent_chat()

    def _restore_recent_chat(self):
        try:
            hist = [
                h
                for h in self.agent.db.recent_history(12)
                if h.get("source") == "manual" and (h.get("instruction") or "").strip()
            ]
        except Exception:
            return
        for h in hist:
            instr = str(h.get("instruction") or "").strip()
            if instr.lower() in {"help", "yardim", "?"}:
                continue
            self._add_message("user", instr[:400])
            self._add_message("agent", str(h.get("result") or "")[:1200])

    def _build_input_bar(self):
        bar = ctk.CTkFrame(self, fg_color=COLORS["sidebar"], height=90, corner_radius=0)
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        bar.grid_columnconfigure(0, weight=1)

        input_row = ctk.CTkFrame(bar, fg_color="transparent")
        input_row.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        input_row.grid_columnconfigure(1, weight=1)

        self.btn_mic = ctk.CTkButton(
            input_row,
            text="Mic",
            width=52,
            height=52,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=COLORS["surface2"],
            hover_color=COLORS["accent"],
            command=self._listen_voice,
        )
        self.btn_mic.grid(row=0, column=0, padx=(0, 8))

        self.input_box = ctk.CTkTextbox(
            input_row,
            height=52,
            font=ctk.CTkFont(size=14),
            fg_color=COLORS["surface"],
            border_color=COLORS["surface2"],
            border_width=1,
            wrap="word",
        )
        self.input_box.grid(row=0, column=1, sticky="ew", padx=(0, 10))
        self.input_box.bind("<Return>", self._on_enter)
        self.input_box.bind("<Shift-Return>", lambda e: None)

        self.btn_send = ctk.CTkButton(
            input_row,
            text="Gönder",
            width=100,
            height=52,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            command=self._send,
        )
        self.btn_send.grid(row=0, column=2)

        self.lbl_status = ctk.CTkLabel(
            bar,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=COLORS["muted"],
        )
        self.lbl_status.grid(row=1, column=0, sticky="w", padx=20, pady=(0, 8))

    # ── Mesajlar ──────────────────────────────────────────────

    def _add_message(self, role: str, text: str):
        row = ctk.CTkFrame(self.chat, fg_color="transparent")
        row.grid_columnconfigure(0, weight=1)
        row.pack(fill="x", pady=6)

        is_user = role == "user"
        bubble_color = COLORS["user_bubble"] if is_user else COLORS["agent_bubble"]
        anchor = "e" if is_user else "w"
        padx = (80, 8) if is_user else (8, 80)

        outer = ctk.CTkFrame(row, fg_color="transparent")
        outer.pack(anchor=anchor, fill="x", padx=padx[0 if not is_user else 0])

        meta = "Siz" if is_user else "Agent"
        ts = datetime.now().strftime("%H:%M")
        ctk.CTkLabel(
            outer,
            text=f"{meta}  {ts}",
            font=ctk.CTkFont(size=10),
            text_color=COLORS["muted"],
        ).pack(anchor="w" if not is_user else "e")

        bubble = ctk.CTkFrame(outer, fg_color=bubble_color, corner_radius=12)
        bubble.pack(anchor=anchor, pady=(2, 0))

        ctk.CTkLabel(
            bubble,
            text=text,
            wraplength=520,
            justify="left",
            font=ctk.CTkFont(size=13),
            text_color=COLORS["text"],
        ).pack(padx=14, pady=10, anchor="w")

        self.after(50, lambda: self.chat._parent_canvas.yview_moveto(1.0))

    def _add_typing(self):
        self._typing_frame = ctk.CTkFrame(self.chat, fg_color="transparent")
        self._typing_frame.pack(fill="x", pady=4, padx=(8, 80))
        self._typing_lbl = ctk.CTkLabel(
            self._typing_frame,
            text="İş yapılıyor...",
            font=ctk.CTkFont(size=12, slant="italic"),
            text_color=COLORS["muted"],
        )
        self._typing_lbl.pack(anchor="w")
        self.after(50, lambda: self.chat._parent_canvas.yview_moveto(1.0))

    def _remove_typing(self):
        if hasattr(self, "_typing_frame") and self._typing_frame.winfo_exists():
            self._typing_frame.destroy()

    # ── Gonder / islem ────────────────────────────────────────

    def _on_enter(self, event):
        if not event.state & 0x1:  # Shift basılı değilse gönder
            self._send()
            return "break"

    def _insert_and_send(self, cmd: str):
        self.input_box.delete("1.0", "end")
        self.input_box.insert("1.0", cmd)
        self._send()

    def _listen_voice(self):
        if self._hands_free:
            self._set_hands_free(False)
            return
        if self._busy or self._listening:
            return
        self._listening = True
        self.btn_mic.configure(fg_color=COLORS["err"], text="...")
        self.lbl_status.configure(text="Dinliyorum... Konuşun")

        def worker():
            lang = self.cfg.get("voice_lang", "tr-TR")
            res = listen(language=lang, cfg=self.cfg)
            self.after(0, lambda: self._on_voice_heard(res))

        threading.Thread(target=worker, daemon=True).start()

    def _on_voice_heard(self, res: dict):
        self._listening = False
        self.btn_mic.configure(fg_color=COLORS["surface2"], text="Mic")
        if not res.get("ok"):
            self.lbl_status.configure(text=res.get("error", "Ses hatası"))
            self._add_message("agent", f"Ses algılanamadı: {res.get('error')}")
            return
        text = res.get("text", "").strip()
        if text:
            self.input_box.delete("1.0", "end")
            self.input_box.insert("1.0", text)
            self._add_message("user", f"[ses] {text}")
            self._run_instruction(text)
        else:
            self.lbl_status.configure(text="Hazır")

    def _send(self):
        text = self.input_box.get("1.0", "end").strip()
        if not text:
            return
        if self._confirm.is_pending():
            ans = try_typed_confirm(self._confirm, text)
            self.input_box.delete("1.0", "end")
            self._add_message("user", text)
            if ans is True:
                self._add_message("agent", "Onaylandı, devam ediliyor.")
            elif ans is False:
                self._add_message("agent", "İptal edildi.")
            else:
                self._add_message("agent", "Onay için evet veya hayır yazın.")
            return
        if self._busy:
            return
        self._busy = True
        self.input_box.delete("1.0", "end")
        self._add_message("user", text)
        self._run_instruction(text)

    def _on_tool_progress(self, name: str, args: dict) -> None:
        line = format_tool_progress(name, args)
        self.after(0, lambda msg=line: self._set_work_status(msg))

    def _set_work_status(self, line: str) -> None:
        self.lbl_status.configure(text=line)
        lbl = getattr(self, "_typing_lbl", None)
        if lbl is not None and lbl.winfo_exists():
            lbl.configure(text=line)

    def _run_instruction(self, instruction: str):
        mode = parse_handsfree_cmd(instruction)
        if mode:
            on = mode == "start"
            self._set_hands_free(on)
            msg = (
                "Eller serbest açık. Ajan deyip komut verin. Durdurmak için: dinlemeyi durdur."
                if on
                else "Dinleme durdu."
            )
            self._on_result(msg)
            return
        ui = parse_ui_window_cmd(instruction)
        if ui == "hide":
            self._hide_ui()
            hk = format_hotkey(str(self.cfg.get("hotkey") or "ctrl+alt+a"))
            self._on_result(f"Tepsiye alindi. Geri: {hk} veya 'beni goster'.")
            return
        if ui == "show":
            self._show_ui()
            self._on_result("Arayüz açık.")
            return
        dcmd = parse_dictation_cmd(instruction)
        if dcmd == "start":
            self._dictating = True
            self._on_result("Dikte açık. Bitirmek için: dikteyi bitir.")
            return
        if dcmd == "stop":
            self._dictating = False
            self._on_result("Dikte bitti.")
            return
        pcmd = parse_pause_cmd(instruction)
        if pcmd == "pause":
            self._hf_paused = True
            if tts_available() and not self._voice_reply:
                speak("Bekliyorum")
            self._on_result("Bekliyorum. Devam için: devam et")
            return
        if pcmd == "resume":
            self._hf_paused = False
            if tts_available() and not self._voice_reply:
                speak("Dinliyorum")
            self._on_result("Dinliyorum.")
            return
        self.btn_send.configure(state="disabled", text="...")
        self.lbl_status.configure(text="İş yapılıyor...")
        self._add_typing()

        def worker():
            try:
                result = self.agent.run(instruction)
            except Exception as e:
                result = f"Hata: {e}"
            self.after(0, lambda: self._on_result(result))

        threading.Thread(target=worker, daemon=True).start()

    def _on_result(self, result: str):
        self._remove_typing()
        self._add_message("agent", result)
        self._busy = False
        self._hf_hold = False
        self.btn_send.configure(state="normal", text="Gönder")
        if self._hands_free:
            if getattr(self, "_hf_paused", False):
                self.lbl_status.configure(text="Bekliyor — devam et")
            else:
                self.lbl_status.configure(text="Eller serbest — ajan + komut")
        else:
            self.lbl_status.configure(text="Hazır")
        self._load_tasks()
        self._refresh_system_panel()
        self._refresh_status()
        self._refresh_code_project()
        if self._voice_reply and tts_available():
            speak(result)

    # ── Görevler / durum ──────────────────────────────────────

    def _load_tasks(self):
        for w in self.task_list.winfo_children():
            w.destroy()

        tasks = self.agent.db.list_tasks()
        if not tasks:
            ctk.CTkLabel(
                self.task_list,
                text="Henüz görev yok.\n\nÖrnek:\nplanla her gun 08:00 listele Downloads",
                font=ctk.CTkFont(size=11),
                text_color=COLORS["muted"],
                justify="left",
            ).pack(padx=8, pady=8, anchor="w")
            return

        for t in tasks[:12]:
            card = ctk.CTkFrame(self.task_list, fg_color=COLORS["surface2"], corner_radius=8)
            card.pack(fill="x", pady=4, padx=4)

            view = format_task_card(t)
            tid = int(view["id"])
            enabled = bool(view["enabled"])
            color = COLORS["ok"] if enabled else COLORS["muted"]
            ctk.CTkLabel(
                card,
                text=f"#{tid}  {view['status']}",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=color,
            ).pack(anchor="w", padx=8, pady=(6, 0))

            ctk.CTkLabel(
                card,
                text=str(view["instruction"]),
                font=ctk.CTkFont(size=11),
                text_color=COLORS["text"],
                wraplength=210,
            ).pack(anchor="w", padx=8, pady=2)

            ctk.CTkLabel(
                card,
                text=str(view["schedule_line"]),
                font=ctk.CTkFont(size=10),
                text_color=COLORS["muted"],
                justify="left",
            ).pack(anchor="w", padx=8, pady=(0, 4))

            btn_row = ctk.CTkFrame(card, fg_color="transparent")
            btn_row.pack(fill="x", padx=6, pady=(0, 6))

            ctk.CTkButton(
                btn_row,
                text=str(view["toggle"]),
                width=88,
                height=24,
                font=ctk.CTkFont(size=11),
                fg_color=COLORS["surface"],
                hover_color="#333",
                command=lambda i=tid, e=not enabled: self._toggle_task(i, e),
            ).pack(side="left", padx=(0, 4))

            ctk.CTkButton(
                btn_row,
                text="Sil",
                width=52,
                height=24,
                font=ctk.CTkFont(size=11),
                fg_color="#5c2a2a",
                hover_color="#7a3535",
                command=lambda i=tid: self._delete_task_ui(i),
            ).pack(side="left")

    def _toggle_task(self, task_id: int, enabled: bool) -> None:
        self.agent.db.set_task_enabled(task_id, enabled)
        self.agent.scheduler.sync_windows_wake(task_id)
        self._load_tasks()

    def _delete_task_ui(self, task_id: int) -> None:
        if not self._ask_yes_no(f"Görev #{task_id} silinsin mi?"):
            return
        self.agent.db.delete_task(task_id)
        self.agent.scheduler.sync_windows_wake(task_id, deleted=True)
        self._load_tasks()

    def _ask_yes_no(self, message: str) -> bool:
        result = {"ok": False}
        dlg = ctk.CTkToplevel(self)
        dlg.title("Onay")
        dlg.geometry("360x160")
        dlg.configure(fg_color=COLORS["surface"])
        dlg.transient(self)
        dlg.grab_set()

        ctk.CTkLabel(
            dlg,
            text=message,
            wraplength=300,
            font=ctk.CTkFont(size=13),
            text_color=COLORS["text"],
        ).pack(padx=20, pady=(24, 12))

        row = ctk.CTkFrame(dlg, fg_color="transparent")
        row.pack(pady=8)

        def yes():
            result["ok"] = True
            dlg.destroy()

        def no():
            dlg.destroy()

        dlg.protocol("WM_DELETE_WINDOW", no)
        ctk.CTkButton(
            row,
            text="Evet",
            width=90,
            fg_color=COLORS["accent"],
            hover_color=COLORS["accent_hover"],
            command=yes,
        ).pack(side="left", padx=6)
        ctk.CTkButton(
            row,
            text="İptal",
            width=90,
            fg_color=COLORS["surface2"],
            hover_color="#333",
            command=no,
        ).pack(side="left", padx=6)
        dlg.wait_window()
        return bool(result["ok"])

    def _schedule_task_poll(self) -> None:
        """Zamanlayıcı çalışıyorsa görev listesini periyodik yenile."""
        try:
            self._load_tasks()
            self._refresh_system_panel()
        except Exception:
            pass
        self.after(15000, self._schedule_task_poll)

    def _refresh_code_project(self):
        if hasattr(self, "lbl_code_project"):
            self.lbl_code_project.configure(
                text=f"Proje: {self.agent.coding.project_dir()}",
            )

    def _refresh_status(self):
        if ollama_available(self.cfg["ollama_url"]):
            models = ollama_models(self.cfg["ollama_url"])
            if models:
                self.lbl_ollama.configure(text="● Ollama", text_color=COLORS["ok"])
                self.lbl_model.configure(text=models[0])
            else:
                self.lbl_ollama.configure(text="● Ollama", text_color=COLORS["warn"])
                self.lbl_model.configure(text="model yok")
        else:
            self.lbl_ollama.configure(text="● Ollama", text_color=COLORS["err"])
            self.lbl_model.configure(text="kapalı")

    def _sync_settings(self):
        self.cfg["auto_confirm_write"] = bool(self.sw_auto_write.get())
        self.cfg["auto_confirm_exec"] = bool(self.sw_auto_exec.get())
        if hasattr(self, "sw_auto_gui"):
            self.cfg["auto_confirm_gui"] = bool(self.sw_auto_gui.get())
        if hasattr(self, "sw_notify"):
            self.cfg["notifications"] = bool(self.sw_notify.get())
        self.agent.cfg = self.cfg
        save_user_flags(self.cfg)

    def _toggle_startup(self):
        if bool(self.sw_startup.get()):
            enable_startup("ui")
        else:
            disable_startup()

    def _toggle_voice_reply(self):
        self._voice_reply = bool(self.sw_voice.get())
        self.cfg["voice_reply"] = self._voice_reply
        save_user_flags(self.cfg)

    def _toggle_hands_free(self):
        self._set_hands_free(bool(self.sw_hands_free.get()))

    def _set_hands_free(self, on: bool, persist: bool = True) -> None:
        want = bool(on) and stt_available(self.cfg)
        self._hands_free = want
        self.cfg["hands_free"] = want
        if want:
            self._voice_reply = True
            self.cfg["voice_reply"] = True
            if hasattr(self, "sw_voice") and not bool(self.sw_voice.get()):
                self.sw_voice.select()
        if persist:
            save_user_flags(self.cfg)
        if hasattr(self, "sw_hands_free"):
            self.sw_hands_free.configure(command=self._noop)
            if want:
                self.sw_hands_free.select()
            else:
                self.sw_hands_free.deselect()
            self.sw_hands_free.configure(command=self._toggle_hands_free)
        if hasattr(self, "btn_mic"):
            if want:
                self.btn_mic.configure(fg_color=COLORS["err"], text="ON")
                self.lbl_status.configure(text="Eller serbest — ajan + komut")
            else:
                self.btn_mic.configure(fg_color=COLORS["surface2"], text="Mic")
                self.lbl_status.configure(text="Hazır")
        if want:
            t = self._hf_thread
            if t is None or not t.is_alive():
                self._hf_thread = threading.Thread(target=self._hands_free_loop, daemon=True)
                self._hf_thread.start()
            if tts_available() and not self._hf_greeted:
                self._hf_greeted = True
                speak("Eller serbest açık. Ajan deyip komut verin.")
            ensured = ensure_ui_startup()
            if ensured.get("ok") and hasattr(self, "sw_startup"):
                self.sw_startup.configure(command=self._noop)
                self.sw_startup.select()
                self.sw_startup.configure(command=self._toggle_startup)
        else:
            self._hf_primed = False
            self._hf_hold = False
            self._hf_paused = False
            self._hf_greeted = False
            self._dictating = False

    def _noop(self) -> None:
        return None

    def _hands_free_loop(self) -> None:
        import time

        while self._hands_free:
            if self._hf_hold or self._busy or is_speaking():
                time.sleep(0.2)
                continue
            lang = self.cfg.get("voice_lang", "tr-TR")
            res = listen(timeout=4, phrase_limit=12, language=lang, cfg=self.cfg)
            if not self._hands_free:
                break
            if not res.get("ok"):
                continue
            text = (res.get("text") or "").strip()
            if not text:
                continue
            mode = parse_handsfree_cmd(text)
            if mode == "stop":
                self.after(0, lambda: self._hf_stop_from_voice())
                break
            if mode == "start":
                continue
            pcmd = parse_pause_cmd(text)
            if getattr(self, "_hf_paused", False):
                if pcmd == "resume":
                    self._hf_paused = False
                    self.after(0, lambda: self._hf_resume_from_voice())
                continue
            if pcmd == "pause":
                self._hf_paused = True
                self.after(0, lambda: self._hf_pause_from_voice())
                continue
            dcmd = parse_dictation_cmd(text)
            if dcmd == "stop":
                self._dictating = False
                self.after(0, lambda: self._on_result("Dikte bitti."))
                continue
            if dcmd == "start":
                self._dictating = True
                self.after(0, lambda: self._on_result("Dikte açık. Bitirmek için: dikteyi bitir."))
                continue
            if self._dictating:
                self._hf_hold = True
                uttered = extract_command(text, wake_words(self.cfg), primed=True) or text
                self.after(0, lambda c=uttered: self._hf_dictate(c))
                while self._hf_hold and self._hands_free:
                    time.sleep(0.15)
                time.sleep(0.2)
                continue
            cmd = extract_command(text, wake_words(self.cfg), primed=self._hf_primed)
            self._hf_primed = False
            if cmd is None:
                continue
            if cmd == "":
                self._hf_primed = True
                self.after(0, lambda: self._hf_ack())
                continue
            self._hf_hold = True
            self.after(0, lambda c=cmd: self._hf_dispatch(c))
            while self._hf_hold and self._hands_free:
                time.sleep(0.15)
            time.sleep(0.35)

    def _hf_ack(self) -> None:
        self.lbl_status.configure(text="Dinliyorum — komutu söyleyin")
        if tts_available():
            speak("Dinliyorum")

    def _hf_dictate(self, text: str) -> None:
        from agent.tools.desktop import type_text

        ui = parse_ui_window_cmd(text)
        if ui:
            self._hf_hold = False
            self._run_instruction(text)
            return
        type_text((text or "").strip() + " ")
        self.lbl_status.configure(text=f"Dikte: {(text or '')[:48]}")
        self._hf_hold = False

    def _hf_stop_from_voice(self) -> None:
        self._set_hands_free(False)
        self._on_result("Dinleme durdu.")

    def _hf_pause_from_voice(self) -> None:
        if tts_available() and not self._voice_reply:
            speak("Bekliyorum")
        self._on_result("Bekliyorum. Devam için: devam et")

    def _hf_resume_from_voice(self) -> None:
        if tts_available() and not self._voice_reply:
            speak("Dinliyorum")
        self._on_result("Dinliyorum.")

    def _hf_dispatch(self, cmd: str) -> None:
        self.input_box.delete("1.0", "end")
        self.input_box.insert("1.0", cmd)
        self._add_message("user", f"[ses] {cmd}")
        self._busy = True
        self._run_instruction(cmd)

    def _start_tray(self) -> None:
        if not bool(self.cfg.get("tray", True)):
            return
        host = TrayHost(
            hotkey=str(self.cfg.get("hotkey") or "ctrl+alt+a"),
            tooltip="PC Agent",
            marshal=lambda fn: self.after(0, fn),
            on_toggle=self._toggle_from_tray,
            on_show=self._show_ui,
            on_hide=self._hide_ui,
            on_quit=self._quit_app,
        )
        if host.start():
            self._tray = host
        else:
            host.stop()

    def _ui_withdrawn(self) -> bool:
        try:
            return str(self.state()) == "withdrawn"
        except Exception:
            return False

    def _hide_ui(self) -> None:
        if self._tray is not None and self._tray.running:
            self.withdraw()
            return
        self.iconify()

    def _show_ui(self) -> None:
        self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except Exception:
            pass

    def _toggle_from_tray(self) -> None:
        if self._ui_withdrawn():
            self._show_ui()
        else:
            self._hide_ui()

    def _quit_app(self) -> None:
        self._force_quit = True
        self._on_close()

    def _on_close(self):
        if not self._force_quit and self._tray is not None and self._tray.running:
            self._hide_ui()
            return
        self._hands_free = False
        self._hf_hold = False
        self._hf_paused = False
        if self._tray is not None:
            self._tray.stop()
            self._tray = None
        self._close_system_panel()
        if self.agent.scheduler._thread and self.agent.scheduler._thread.is_alive():
            self.agent.scheduler.stop()
        if getattr(self.agent, "watcher", None) is not None:
            self.agent.watcher.stop()
        set_confirm_hook(None)
        end_managed()
        self.destroy()

    def _system_snapshot(self) -> dict:
        return system_panel_snapshot(
            self.agent.db.list_watches(),
            self.agent.audit.tail(30),
            self.agent.indexer.status(),
        )

    def _open_system_panel(self) -> None:
        if self._system_panel is not None and self._system_panel.winfo_exists():
            self._system_panel.lift()
            self._refresh_system_panel()
            return

        win = ctk.CTkToplevel(self)
        win.title("Sistem Paneli")
        win.geometry("720x520")
        win.configure(fg_color=COLORS["bg"])
        win.transient(self)
        self._system_panel = win
        win.protocol("WM_DELETE_WINDOW", self._close_system_panel)

        header = ctk.CTkFrame(win, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(12, 6))
        self.lbl_index_status = ctk.CTkLabel(
            header,
            text="İndeks: —",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
        )
        self.lbl_index_status.pack(side="left")
        ctk.CTkButton(
            header,
            text="Yenile",
            width=80,
            height=28,
            fg_color=COLORS["surface2"],
            hover_color=COLORS["surface"],
            command=self._refresh_system_panel,
        ).pack(side="right")

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        body.grid_columnconfigure(0, weight=1)
        body.grid_columnconfigure(1, weight=1)
        body.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            body,
            text="Klasör izleyicileri",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        ctk.CTkLabel(
            body,
            text="Son araçlar (denetim)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=COLORS["text"],
        ).grid(row=0, column=1, sticky="w", padx=(8, 0), pady=(0, 6))

        self.watch_list = ctk.CTkScrollableFrame(body, fg_color=COLORS["surface"], corner_radius=8)
        self.watch_list.grid(row=1, column=0, sticky="nsew", padx=(0, 6))
        self.audit_list = ctk.CTkScrollableFrame(body, fg_color=COLORS["surface"], corner_radius=8)
        self.audit_list.grid(row=1, column=1, sticky="nsew", padx=(6, 0))

        self._refresh_system_panel()

    def _close_system_panel(self) -> None:
        if self._system_panel is not None and self._system_panel.winfo_exists():
            self._system_panel.destroy()
        self._system_panel = None

    def _refresh_system_panel(self) -> None:
        if self._system_panel is None or not self._system_panel.winfo_exists():
            return
        snap = self._system_snapshot()
        if hasattr(self, "lbl_index_status"):
            self.lbl_index_status.configure(text=str(snap["index_line"]))
        self._fill_watch_list(snap)
        self._fill_audit_list(snap)

    def _fill_watch_list(self, snap: dict) -> None:
        if not hasattr(self, "watch_list"):
            return
        for w in self.watch_list.winfo_children():
            w.destroy()
        cards = snap.get("watch_cards") or []
        if not cards:
            ctk.CTkLabel(
                self.watch_list,
                text=str(snap.get("empty_watches") or ""),
                font=ctk.CTkFont(size=11),
                text_color=COLORS["muted"],
                justify="left",
            ).pack(anchor="w", padx=8, pady=8)
            return
        for view in cards:
            card = ctk.CTkFrame(self.watch_list, fg_color=COLORS["surface2"], corner_radius=8)
            card.pack(fill="x", pady=4, padx=4)
            wid = int(view["id"])
            enabled = bool(view["enabled"])
            color = COLORS["ok"] if enabled else COLORS["muted"]
            ctk.CTkLabel(
                card,
                text=f"#{wid}  {view['status']}",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=color,
            ).pack(anchor="w", padx=8, pady=(6, 0))
            ctk.CTkLabel(
                card,
                text=str(view["path"]),
                font=ctk.CTkFont(size=11),
                text_color=COLORS["text"],
            ).pack(anchor="w", padx=8, pady=2)
            ctk.CTkLabel(
                card,
                text=f"{view['instruction']}\n{view['detail']}",
                font=ctk.CTkFont(size=10),
                text_color=COLORS["muted"],
                justify="left",
            ).pack(anchor="w", padx=8, pady=(0, 4))
            btn_row = ctk.CTkFrame(card, fg_color="transparent")
            btn_row.pack(fill="x", padx=6, pady=(0, 6))
            ctk.CTkButton(
                btn_row,
                text=str(view["toggle"]),
                width=88,
                height=24,
                font=ctk.CTkFont(size=11),
                fg_color=COLORS["surface"],
                hover_color="#333",
                command=lambda i=wid, e=not enabled: self._toggle_watch(i, e),
            ).pack(side="left", padx=(0, 4))
            ctk.CTkButton(
                btn_row,
                text="Sil",
                width=52,
                height=24,
                font=ctk.CTkFont(size=11),
                fg_color="#5c2a2a",
                hover_color="#7a3535",
                command=lambda i=wid: self._delete_watch_ui(i),
            ).pack(side="left")

    def _fill_audit_list(self, snap: dict) -> None:
        if not hasattr(self, "audit_list"):
            return
        for w in self.audit_list.winfo_children():
            w.destroy()
        lines = snap.get("audit_lines") or []
        if not lines:
            ctk.CTkLabel(
                self.audit_list,
                text=str(snap.get("empty_audit") or ""),
                font=ctk.CTkFont(size=11),
                text_color=COLORS["muted"],
            ).pack(anchor="w", padx=8, pady=8)
            return
        for line in lines:
            ctk.CTkLabel(
                self.audit_list,
                text=str(line),
                font=ctk.CTkFont(size=11),
                text_color=COLORS["text"],
                anchor="w",
            ).pack(fill="x", padx=8, pady=2)

    def _toggle_watch(self, watch_id: int, enabled: bool) -> None:
        self.agent.db.set_watch_enabled(watch_id, enabled)
        self.agent.watcher.reload()
        self._refresh_system_panel()

    def _delete_watch_ui(self, watch_id: int) -> None:
        if not self._ask_yes_no(f"İzleyici #{watch_id} silinsin mi?"):
            return
        self.agent.db.delete_watch(watch_id)
        self.agent.watcher.reload()
        self._refresh_system_panel()


def main():
    app = PCAgentApp()
    app.mainloop()


if __name__ == "__main__":
    main()
