#!/opt/homebrew/bin/python3.11
"""Kokoro Reader — minimal floating TTS player for macOS."""

import glob
import math
import os
import queue as _queue
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog

import numpy as np
import sounddevice as sd
from kokoro_onnx import Kokoro

# ── paths ──────────────────────────────────────────────────────────────────────
MODEL_PATH   = str(Path.home() / ".kokoro/kokoro-v1.0.onnx")
VOICES_PATH  = str(Path.home() / ".kokoro/voices-v1.0.bin")
PID_FILE     = "/tmp/kokoro-reader.pid"
TRIGGER_GLOB = "/tmp/kokoro-play-text-*"   # written by Automator; may be empty

# ── voices ─────────────────────────────────────────────────────────────────────
VOICE_GROUPS = {
    "🇺🇸 US English": [
        ("Heart",    "af_heart"),  ("Nova",     "af_nova"),
        ("Alloy",    "af_alloy"),  ("Bella",    "af_bella"),
        ("Sarah",    "af_sarah"),  ("Sky",      "af_sky"),
        ("Jessica",  "af_jessica"),("Nicole",   "af_nicole"),
        ("River",    "af_river"),  ("Aoede",    "af_aoede"),
        ("Kore",     "af_kore"),   ("Adam",     "am_adam"),
        ("Echo",     "am_echo"),   ("Eric",     "am_eric"),
        ("Liam",     "am_liam"),   ("Michael",  "am_michael"),
        ("Onyx",     "am_onyx"),   ("Puck",     "am_puck"),
        ("Fenrir",   "am_fenrir"),
    ],
    "🇬🇧 UK English": [
        ("Alice",    "bf_alice"),  ("Emma",     "bf_emma"),
        ("Isabella", "bf_isabella"),("Lily",    "bf_lily"),
        ("Daniel",   "bm_daniel"), ("Fable",    "bm_fable"),
        ("George",   "bm_george"), ("Lewis",    "bm_lewis"),
    ],
    "🇩🇪 German":     [("Dora",   "ef_dora"),   ("Alex",   "em_alex")],
    "🇫🇷 French":     [("Siwis",  "ff_siwis")],
    "🇮🇳 Hindi":      [("Alpha",  "hf_alpha"),  ("Beta",   "hf_beta"),
                       ("Omega",  "hm_omega"),  ("Psi",    "hm_psi")],
    "🇮🇹 Italian":    [("Sara",   "if_sara"),   ("Nicola", "im_nicola")],
    "🇯🇵 Japanese":   [("Alpha",  "jf_alpha"),  ("Gongitsune","jf_gongitsune"),
                       ("Nezumi", "jf_nezumi"), ("Tebukuro","jf_tebukuro"),
                       ("Kumo",   "jm_kumo")],
    "🇧🇷 Portuguese": [("Dora",   "pf_dora"),   ("Alex",   "pm_alex")],
    "🇨🇳 Chinese":    [("Xiaobei","zf_xiaobei"),("Xiaoni", "zf_xiaoni"),
                       ("Xiaoxiao","zf_xiaoxiao"),("Xiaoyi","zf_xiaoyi"),
                       ("Yunjian","zm_yunjian"),("Yunxi",  "zm_yunxi"),
                       ("Yunxia", "zm_yunxia"), ("Yunyang","zm_yunyang")],
}

VOICE_LANG = {
    **{v: "en-us" for _, v in VOICE_GROUPS["🇺🇸 US English"]},
    **{v: "en-gb" for _, v in VOICE_GROUPS["🇬🇧 UK English"]},
    **{v: "de"    for _, v in VOICE_GROUPS["🇩🇪 German"]},
    **{v: "fr-fr" for _, v in VOICE_GROUPS["🇫🇷 French"]},
    **{v: "hi"    for _, v in VOICE_GROUPS["🇮🇳 Hindi"]},
    **{v: "it"    for _, v in VOICE_GROUPS["🇮🇹 Italian"]},
    **{v: "ja"    for _, v in VOICE_GROUPS["🇯🇵 Japanese"]},
    **{v: "pt-br" for _, v in VOICE_GROUPS["🇧🇷 Portuguese"]},
    **{v: "zh"    for _, v in VOICE_GROUPS["🇨🇳 Chinese"]},
}

VOICE_NAME = {v: name for group in VOICE_GROUPS.values() for name, v in group}

VOICE_AVATAR_COLOR = {
    "af": "#c084fc", "am": "#60a5fa", "bf": "#f472b6",
    "bm": "#34d399", "ef": "#fbbf24", "em": "#f87171",
    "ff": "#a78bfa", "hf": "#fb923c", "hm": "#4ade80",
    "if": "#38bdf8", "im": "#e879f9", "jf": "#facc15",
    "jm": "#f43f5e", "pf": "#a3e635", "pm": "#22d3ee",
    "zf": "#fb7185", "zm": "#818cf8",
}

# Speed options the pill cycles through; settings uses the same list
SPEEDS = [0.9, 1.0, 1.1, 1.25, 1.5]
DEFAULT_VOICE     = "bm_lewis"
DEFAULT_SPEED_IDX = 1   # 1.0×

# ── palette ────────────────────────────────────────────────────────────────────
BG_WIN  = "#0f0f0f"
BG_TOP  = "#161616"
BG_MID  = "#111318"
BG_BOT  = "#0d0d0d"
SEP     = "#1c1c1c"
BLUE    = "#5561ff"
BLUE_HV = "#6672ff"
FG      = "#ededed"
FG2     = "#888888"
ICON_ON  = BLUE
ICON_OFF = "#555555"

# ── dimensions ─────────────────────────────────────────────────────────────────
W           = 324
H_TOOLBAR   = 44
H_SEP       = 1
H_CONTENT   = 40
H_PROGRESS  = 10   # 4 px bar, 3 px padding each side
H_CONTROLS  = 80
H = H_TOOLBAR + H_SEP + H_CONTENT + H_SEP + H_PROGRESS + H_SEP + H_CONTROLS
# H = 44+1+40+1+10+1+80 = 177

FONT = "Helvetica Neue"   # resolved at startup; overwritten by main()


# ── font setup (Work Sans) ─────────────────────────────────────────────────────

def _install_work_sans() -> str:
    font_dir = Path.home() / "Library" / "Fonts"
    font_dir.mkdir(parents=True, exist_ok=True)
    needed = {
        "WorkSans-Regular.ttf": 400,
        "WorkSans-Medium.ttf":  500,
    }
    for filename, weight in needed.items():
        if (font_dir / filename).exists():
            continue
        try:
            css_url = f"https://fonts.googleapis.com/css?family=Work+Sans:{weight}"
            req = urllib.request.Request(css_url, headers={
                "User-Agent": "Mozilla/4.0 (compatible; MSIE 6.0)"
            })
            with urllib.request.urlopen(req, timeout=10) as r:
                css = r.read().decode()
            m = re.search(r"url\((https://fonts\.gstatic\.com/[^)]+\.ttf)\)", css)
            if m:
                urllib.request.urlretrieve(m.group(1), str(font_dir / filename))
        except Exception as exc:
            print(f"Work Sans download failed: {exc}", file=sys.stderr)
            return "Helvetica Neue"
    return "Work Sans"


def _resolve_font() -> str:
    root = tk.Tk()
    root.withdraw()
    available = tkfont.families(root)
    root.destroy()
    if "Work Sans" in available:
        return "Work Sans"
    return _install_work_sans()


# ── text helpers ───────────────────────────────────────────────────────────────

def split_sentences(text: str) -> list[str]:
    raw = re.split(r'(?<=[.!?…])\s+', text.strip())
    chunks, buf = [], ""
    for p in raw:
        cand = (buf + " " + p).strip() if buf else p
        if len(cand) > 260 and buf:
            chunks.append(buf)
            buf = p
        else:
            buf = cand
    if buf:
        chunks.append(buf)
    return [c for c in chunks if c.strip()] or [text.strip()]


def split_words(s: str) -> list[str]:
    return [w for w in s.split() if w]


def word_timings(words: list[str], duration: float) -> list[float]:
    if not words:
        return []
    ws = [max(len(w), 1) + 0.4 for w in words]
    t, out = 0.0, []
    for w in ws:
        out.append(t)
        t += duration * w / sum(ws)
    return out


def fmt_time(sec: float) -> str:
    m, s = divmod(int(max(sec, 0)), 60)
    return f"{m}:{s:02d}"


def truncate(text: str, max_chars: int = 50) -> str:
    return text if len(text) <= max_chars else text[:max_chars - 1] + "…"


# ── pid ────────────────────────────────────────────────────────────────────────

def kill_existing() -> None:
    if os.path.exists(PID_FILE):
        try:
            pid = int(Path(PID_FILE).read_text().strip())
            if pid != os.getpid():
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.3)
        except (ValueError, ProcessLookupError, PermissionError):
            pass
    Path(PID_FILE).write_text(str(os.getpid()))


def release_pid() -> None:
    try:
        os.unlink(PID_FILE)
    except FileNotFoundError:
        pass


# ── tooltip ────────────────────────────────────────────────────────────────────

class Tooltip:
    _DELAY = 500

    def __init__(self, widget: tk.Widget, text: str):
        self._w, self._text = widget, text
        self._job: str | None = None
        self._tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")

    def _enter(self, _=None):
        self._cancel()
        self._job = self._w.after(self._DELAY, self._show)

    def _leave(self, _=None):
        self._cancel()
        self._hide()

    def _cancel(self):
        if self._job:
            self._w.after_cancel(self._job)
            self._job = None

    def _show(self):
        if self._tip:
            return
        x = self._w.winfo_rootx() + self._w.winfo_width() // 2
        y = self._w.winfo_rooty() - 30
        self._tip = tw = tk.Toplevel()
        tw.overrideredirect(True)
        tw.attributes("-topmost", True)
        lbl = tk.Label(tw, text=self._text, bg="#1e1e28", fg=FG,
                       font=(FONT, 11), padx=8, pady=4)
        lbl.pack()
        tw.update_idletasks()
        w = tw.winfo_reqwidth() or len(self._text) * 7 + 16
        tw.geometry(f"+{x - w // 2}+{y}")

    def _hide(self):
        if self._tip:
            self._tip.destroy()
            self._tip = None


# ── audio engine ───────────────────────────────────────────────────────────────
#
# Producer/consumer design:
#   _synth_loop  →  Queue(maxsize=2)  →  _play_loop
#
# Each _launch() allocates a fresh stop Event and Queue so old threads exit
# cleanly without touching new state.

class AudioEngine:
    def __init__(self):
        self._kokoro:    Kokoro | None  = None
        self._voice:     str            = DEFAULT_VOICE
        self._speed:     float          = SPEEDS[DEFAULT_SPEED_IDX]
        self._sentences: list[str]      = []
        self._total:     int            = 0
        self._play_idx:  int            = 0
        self._loaded_ev  = threading.Event()
        self._stop_ev    = threading.Event()
        self._pause_ev   = threading.Event()
        self._synth_q: _queue.Queue     = _queue.Queue(maxsize=2)
        self._synth_thread: threading.Thread | None = None
        self._play_thread:  threading.Thread | None = None
        self.on_ready:    callable = lambda: None
        self.on_sentence: callable = lambda i, t: None
        self.on_word:     callable = lambda w, t: None
        self.on_finish:   callable = lambda: None
        threading.Thread(target=self._load_model, daemon=True,
                         name="model-loader").start()

    def _load_model(self):
        self._kokoro = Kokoro(MODEL_PATH, VOICES_PATH)
        self._loaded_ev.set()
        self.on_ready()

    @property
    def ready(self) -> bool:
        return self._loaded_ev.is_set()

    def set_speed(self, s: float): self._speed = s
    def set_voice(self, v: str):   self._voice = v

    def load(self, sentences: list[str]):
        self._sentences = sentences
        self._total     = len(sentences)
        self._play_idx  = 0
        self._teardown()
        self._launch(0)

    def pause(self):
        self._pause_ev.set()

    def resume(self):
        self._pause_ev.clear()

    def skip_to(self, idx: int):
        """Tear down and restart playback from sentence idx."""
        self._teardown()
        target = max(0, min(idx, max(self._total - 1, 0)))
        self._pause_ev.clear()
        self._launch(target)

    def stop(self):
        self._teardown()

    # ── internal ───────────────────────────────────────────────────────────

    def _teardown(self):
        self._stop_ev.set()
        try:
            sd.stop()
        except Exception:
            pass
        # Join player only — it exits quickly (5 ms poll on stop_ev).
        # Synthesiser may be mid-call; it will see stop_ev on its next check.
        if self._play_thread and self._play_thread.is_alive():
            self._play_thread.join(timeout=0.6)
        # Drain so a blocked synthesiser can exit.
        try:
            while True:
                self._synth_q.get_nowait()
        except _queue.Empty:
            pass

    def _launch(self, start_idx: int):
        stop        = threading.Event()
        self._stop_ev  = stop
        self._synth_q  = _queue.Queue(maxsize=2)
        pause          = self._pause_ev   # shared across launches

        self._synth_thread = threading.Thread(
            target=self._synth_loop, args=(start_idx, stop),
            daemon=True, name="synth")
        self._play_thread = threading.Thread(
            target=self._play_loop, args=(stop, pause),
            daemon=True, name="player")
        self._synth_thread.start()
        self._play_thread.start()

    # ── synthesiser (producer) ────────────────────────────────────────────

    def _synth_loop(self, start_idx: int, stop: threading.Event):
        if not self._loaded_ev.wait(timeout=60):
            return
        for idx in range(start_idx, len(self._sentences)):
            if stop.is_set():
                return
            sent  = self._sentences[idx]
            voice = self._voice
            speed = self._speed
            try:
                lang    = VOICE_LANG.get(voice, "en-us")
                samples, sr = self._kokoro.create(
                    sent, voice=voice, speed=speed, lang=lang)
            except Exception as exc:
                print(f"synth error [{idx}]: {exc}", file=sys.stderr)
                continue
            if stop.is_set():
                return
            words   = split_words(sent)
            timings = word_timings(words, len(samples) / sr)
            # 5 ms fade in/out only — no inter-chunk silence gap
            fade_n = int(0.005 * sr)
            if fade_n > 0 and len(samples) > 2 * fade_n:
                ramp    = np.linspace(0.0, 1.0, fade_n, dtype=np.float32)
                samples = samples.copy()
                samples[:fade_n]  *= ramp
                samples[-fade_n:] *= ramp[::-1]
            # Block until queue has room or we are stopped
            while not stop.is_set():
                try:
                    self._synth_q.put((idx, samples, sr, words, timings),
                                      timeout=0.1)
                    break
                except _queue.Full:
                    pass

    # ── player (consumer) ─────────────────────────────────────────────────

    def _play_loop(self, stop: threading.Event, pause: threading.Event):
        if not self._loaded_ev.wait(timeout=60):
            return
        replay = None
        synth  = self._synth_thread
        while not stop.is_set():
            if replay is not None:
                item   = replay
                replay = None
            else:
                try:
                    item = self._synth_q.get(timeout=0.05)
                except _queue.Empty:
                    if not synth.is_alive() and self._synth_q.empty():
                        self.on_finish()
                        return
                    continue

            idx, buf, sr, words, timings = item
            self._play_idx = idx

            # Honour pause that arrived between sentences
            while pause.is_set() and not stop.is_set():
                time.sleep(0.02)
            if stop.is_set():
                return

            self.on_sentence(idx, self._total)
            sd.play(buf, samplerate=sr)
            start_t, wi, interrupted = time.time(), 0, False

            while wi < len(words):
                if stop.is_set():
                    sd.stop()
                    return
                if pause.is_set():
                    pause_elapsed = time.time() - start_t
                    sd.stop()
                    # Trim the buffer to the approximate pause position so
                    # resume continues from where we stopped, not from the
                    # beginning of the sentence.
                    sample_pos = int(pause_elapsed * sr)
                    if 0 < sample_pos < len(buf) - 1000:
                        resume_buf = buf[sample_pos:].copy()
                        # 5 ms fade-in at the resume point to avoid a click
                        fade_n = min(int(0.005 * sr), len(resume_buf))
                        if fade_n > 0:
                            resume_buf[:fade_n] *= np.linspace(
                                0.0, 1.0, fade_n, dtype=np.float32)
                        resume_words   = words[wi:]
                        resume_timings = [max(0.0, t - pause_elapsed)
                                          for t in timings[wi:]]
                        replay = (idx, resume_buf, sr,
                                  resume_words, resume_timings)
                    else:
                        replay = item   # near start/end — replay full sentence
                    interrupted = True
                    break
                if time.time() - start_t >= timings[wi]:
                    self.on_word(wi, len(words))
                    wi += 1
                else:
                    time.sleep(0.005)

            if interrupted:
                while pause.is_set() and not stop.is_set():
                    time.sleep(0.02)
                if stop.is_set():
                    return
                continue

            sd.wait()


# ── lucide-style icon painters ─────────────────────────────────────────────────

def _icon_canvas(parent, bg: str, size: int = 20) -> tk.Canvas:
    return tk.Canvas(parent, width=size, height=size, bg=bg,
                     highlightthickness=0, cursor="hand2")


def paint_gear(cvs: tk.Canvas, color: str):
    """Settings gear: circle with 8 teeth."""
    cvs.delete("all")
    cx, cy = 10, 10
    bg = cvs.cget("bg")
    # Outer teeth
    for i in range(8):
        a0 = math.radians(i * 45 - 10)
        a1 = math.radians(i * 45 + 10)
        for a in (a0, a1):
            x1 = cx + 4.5 * math.cos(a)
            y1 = cy + 4.5 * math.sin(a)
            x2 = cx + 7.0 * math.cos(a)
            y2 = cy + 7.0 * math.sin(a)
            cvs.create_line(x1, y1, x2, y2, fill=color, width=1.5,
                            capstyle="round")
    # Outer ring
    cvs.create_oval(cx - 4.5, cy - 4.5, cx + 4.5, cy + 4.5,
                    outline=color, width=1.5, fill="")
    # Inner hole
    cvs.create_oval(cx - 1.8, cy - 1.8, cx + 1.8, cy + 1.8,
                    outline=color, width=1.5, fill=bg)


def paint_x(cvs: tk.Canvas, color: str):
    cvs.delete("all")
    cx, cy, r = 10, 10, 5
    cvs.create_line(cx - r, cy - r, cx + r, cy + r, fill=color, width=1.5,
                    capstyle="round")
    cvs.create_line(cx + r, cy - r, cx - r, cy + r, fill=color, width=1.5,
                    capstyle="round")


def paint_skip_back(cvs: tk.Canvas, color: str):
    """« — two left chevrons suggesting rewind."""
    cvs.delete("all")
    cx, cy = 10, 10
    # Vertical bar
    cvs.create_rectangle(cx - 8, cy - 6, cx - 5, cy + 6,
                         fill=color, outline="")
    # Left triangle
    cvs.create_polygon([cx + 6, cy - 6, cx - 4, cy, cx + 6, cy + 6],
                       fill=color, outline="")


def paint_skip_fwd(cvs: tk.Canvas, color: str):
    """» — two right chevrons suggesting fast-forward."""
    cvs.delete("all")
    cx, cy = 10, 10
    cvs.create_rectangle(cx + 5, cy - 6, cx + 8, cy + 6,
                         fill=color, outline="")
    cvs.create_polygon([cx - 6, cy - 6, cx + 4, cy, cx - 6, cy + 6],
                       fill=color, outline="")


def draw_pill_bg(cvs: tk.Canvas, x1: int, y1: int, x2: int, y2: int,
                 fill: str, border: str, r: int = 10):
    r = min(r, (y2 - y1) // 2, (x2 - x1) // 2)
    corners = [(x1 + r, y1 + r, 180), (x2 - r, y1 + r, 270),
               (x2 - r, y2 - r, 0),   (x1 + r, y2 - r, 90)]
    pts = []
    for cx, cy, start in corners:
        for deg in range(start, start + 91, 6):
            a = math.radians(deg)
            pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    cvs.create_polygon(*pts, fill=fill, outline=border, smooth=False)


# ── main application ───────────────────────────────────────────────────────────

class KokoroReaderApp:

    def __init__(self, font: str, initial_text: str = ""):
        self._font          = font
        self._sentences:    list[str] = []
        self._cum_words:    list[int] = [0]
        self._total_words:  int       = 0
        self._sent_idx:     int       = 0
        self._word_idx:     int       = 0
        self._is_playing:   bool      = False
        self._finished:     bool      = False
        self._speed_idx:    int       = DEFAULT_SPEED_IDX
        self._voice:        str       = DEFAULT_VOICE
        self._initial_text: str       = initial_text
        self._source:       str       = ""
        self._drag_x = self._drag_y  = 0

        self.engine = AudioEngine()
        self.engine.on_ready    = self._cb_ready
        self.engine.on_sentence = self._cb_sentence
        self.engine.on_word     = self._cb_word
        self.engine.on_finish   = self._cb_finish

        self._build_root()
        self._build_ui()
        self.root.mainloop()

    # ── window ─────────────────────────────────────────────────────────────

    def _build_root(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG_WIN)
        try:
            self.root.tk.call("::tk::unsupported::MacWindowStyle",
                              "style", self.root._w, "plain", "none")
        except Exception:
            pass
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        self.root.geometry(f"{W}x{H}+{(sw - W) // 2}+{sh - H - 60}")
        self.root.bind("<ButtonPress-1>",  self._drag_start)
        self.root.bind("<B1-Motion>",      self._drag_move)
        self.root.bind("<KeyPress-space>", lambda _: self._toggle_play())
        self.root.bind("<Left>",           lambda _: self._skip_back())
        self.root.bind("<Right>",          lambda _: self._skip_fwd())
        # Escape hides; Cmd+Q quits fully
        self.root.bind("<Escape>",         lambda _: self._hide_window())
        self.root.bind("<Command-q>",      lambda _: self._truly_quit())
        self.root.bind("<Meta-q>",         lambda _: self._truly_quit())
        self.root.after(100, self._poll_trigger)

    # ── ui assembly ────────────────────────────────────────────────────────

    def _build_ui(self):
        self._build_toolbar()
        tk.Frame(self.root, bg=SEP, height=H_SEP).pack(fill="x")
        self._build_content()
        tk.Frame(self.root, bg=SEP, height=H_SEP).pack(fill="x")
        self._build_progress()
        tk.Frame(self.root, bg=SEP, height=H_SEP).pack(fill="x")
        self._build_controls()

    # ── toolbar ────────────────────────────────────────────────────────────

    def _build_toolbar(self):
        bar = tk.Frame(self.root, bg=BG_TOP, height=H_TOOLBAR)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        def icon_btn(painter, tooltip_text, command, active_fn=None):
            col = tk.Frame(bar, bg=BG_TOP, cursor="hand2")
            col.pack(side="left", expand=True, fill="both")
            cvs = _icon_canvas(col, BG_TOP)
            cvs.place(relx=0.5, rely=0.5, anchor="center")

            def refresh():
                c = ICON_ON if (active_fn and active_fn()) else ICON_OFF
                painter(cvs, c)

            refresh()

            def click(_=None):
                command()
                refresh()

            def hover(_=None):
                painter(cvs, FG if not (active_fn and active_fn()) else BLUE_HV)

            def unhover(_=None):
                refresh()

            for w in (col, cvs):
                w.bind("<Button-1>", click)
                w.bind("<Enter>",    hover)
                w.bind("<Leave>",    unhover)
            Tooltip(cvs, tooltip_text)
            Tooltip(col, tooltip_text)
            return refresh

        icon_btn(paint_gear, "Settings", self._show_settings)
        icon_btn(paint_x,    "Close",    self._hide_window)

    # ── content (source title) ─────────────────────────────────────────────

    def _build_content(self):
        frame = tk.Frame(self.root, bg=BG_MID, height=H_CONTENT)
        frame.pack(fill="x")
        frame.pack_propagate(False)
        self._source_var = tk.StringVar(value="Select some text to get started")
        lbl = tk.Label(frame, textvariable=self._source_var,
                       bg=BG_MID, fg=FG2,
                       font=(self._font, 12),
                       anchor="w")
        lbl.place(relx=0, rely=0.5, anchor="w", x=16)

    # ── progress bar (4 px strip) ──────────────────────────────────────────

    def _build_progress(self):
        frame = tk.Frame(self.root, bg=BG_WIN, height=H_PROGRESS)
        frame.pack(fill="x")
        frame.pack_propagate(False)
        self._pbar = tk.Canvas(frame, bg=BG_WIN, highlightthickness=0)
        self._pbar.place(x=0, y=0, relwidth=1.0, height=H_PROGRESS)
        self._pbar.bind("<Configure>", lambda _: self._draw_bar(self._progress))
        self._progress = 0.0

    def _draw_bar(self, fraction: float):
        self._progress = fraction
        self._pbar.delete("all")
        w = self._pbar.winfo_width() or W
        # 4 px bar, centred vertically in H_PROGRESS
        y1 = (H_PROGRESS - 4) // 2
        y2 = y1 + 4
        self._pbar.create_rectangle(0, y1, w, y2, fill="#1e1e1e", outline="")
        fw = int(w * max(0.0, min(1.0, fraction)))
        if fw > 0:
            self._pbar.create_rectangle(0, y1, fw, y2, fill=BLUE, outline="")

    # ── controls ───────────────────────────────────────────────────────────
    # Layout: [elapsed] [avatar] [«] [▶/⏸] [»] [total] [speed]

    def _build_controls(self):
        bar = tk.Frame(self.root, bg=BG_BOT, height=H_CONTROLS)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        row = tk.Frame(bar, bg=BG_BOT)
        row.place(relx=0.5, rely=0.5, anchor="center")

        # Elapsed timestamp (left)
        self._elapsed_var = tk.StringVar(value="0:00")
        tk.Label(row, textvariable=self._elapsed_var,
                 bg=BG_BOT, fg=FG2, font=(self._font, 11),
                 width=5, anchor="e"
                 ).pack(side="left", padx=(0, 8))

        # Voice avatar circle
        self._av_cvs = tk.Canvas(row, width=52, height=52, bg=BG_BOT,
                                 highlightthickness=0, cursor="hand2")
        self._av_cvs.pack(side="left", padx=(0, 8))
        self._draw_avatar()
        self._av_cvs.bind("<Button-1>", lambda _: self._show_voice_menu())
        Tooltip(self._av_cvs, "Change voice")

        # Skip back (« 3 s)
        sb = _icon_canvas(row, BG_BOT, size=20)
        sb.pack(side="left", padx=(0, 8))
        paint_skip_back(sb, FG)
        sb.bind("<Button-1>",  lambda _: self._skip_back())
        sb.bind("<Enter>",     lambda _, c=sb: paint_skip_back(c, BLUE))
        sb.bind("<Leave>",     lambda _, c=sb: paint_skip_back(c, FG))
        Tooltip(sb, "Back 3 s")

        # Play / pause (44 px blue circle)
        self._play_cvs = tk.Canvas(row, width=44, height=44, bg=BG_BOT,
                                   highlightthickness=0, cursor="hand2")
        self._play_cvs.pack(side="left", padx=(0, 8))
        self._draw_play(paused=True)
        self._play_cvs.bind("<Button-1>", lambda _: self._toggle_play())
        self._play_cvs.bind("<Enter>",
                            lambda _: self._play_cvs.itemconfig("circle",
                                                                 fill=BLUE_HV))
        self._play_cvs.bind("<Leave>",
                            lambda _: self._play_cvs.itemconfig("circle",
                                                                 fill=BLUE))

        # Skip forward (» 3 s)
        sf = _icon_canvas(row, BG_BOT, size=20)
        sf.pack(side="left", padx=(0, 8))
        paint_skip_fwd(sf, FG)
        sf.bind("<Button-1>",  lambda _: self._skip_fwd())
        sf.bind("<Enter>",     lambda _, c=sf: paint_skip_fwd(c, BLUE))
        sf.bind("<Leave>",     lambda _, c=sf: paint_skip_fwd(c, FG))
        Tooltip(sf, "Forward 3 s")

        # Total / remaining timestamp (right)
        self._total_var = tk.StringVar(value="0:00")
        tk.Label(row, textvariable=self._total_var,
                 bg=BG_BOT, fg=FG2, font=(self._font, 11),
                 width=5, anchor="w"
                 ).pack(side="left", padx=(0, 8))

        # Speed pill
        self._speed_var = tk.StringVar(value=f"{SPEEDS[self._speed_idx]}×")
        self._pill_cvs = tk.Canvas(row, width=52, height=26, bg=BG_BOT,
                                   highlightthickness=0, cursor="hand2")
        self._pill_cvs.pack(side="left")
        self._draw_pill()
        self._pill_cvs.bind("<Button-1>", lambda _: self._cycle_speed())
        self._pill_cvs.bind("<Enter>",    lambda _: self._draw_pill(hover=True))
        self._pill_cvs.bind("<Leave>",    lambda _: self._draw_pill(hover=False))
        Tooltip(self._pill_cvs, "Change speed")

    # ── drawing helpers ────────────────────────────────────────────────────

    def _draw_avatar(self):
        self._av_cvs.delete("all")
        color = VOICE_AVATAR_COLOR.get(self._voice[:2], "#6366f1")
        self._av_cvs.create_oval(0,  0,  51, 51, fill="#333333", outline="")
        self._av_cvs.create_oval(1,  1,  50, 50, fill=color,     outline="")
        initial = VOICE_NAME.get(self._voice, "?")[0].upper()
        self._av_cvs.create_text(26, 26, text=initial, fill="#ffffff",
                                 font=(self._font, 16, "bold"))

    def _draw_play(self, paused: bool):
        self._play_cvs.delete("all")
        self._play_cvs.create_oval(1, 1, 43, 43, fill=BLUE, outline="",
                                   tags="circle")
        if paused:
            self._play_cvs.create_polygon(
                [16, 12, 32, 22, 16, 32], fill="#fff", outline="")
        else:
            self._play_cvs.create_rectangle(13, 12, 18, 32, fill="#fff", outline="")
            self._play_cvs.create_rectangle(26, 12, 31, 32, fill="#fff", outline="")

    def _draw_pill(self, hover: bool = False):
        self._pill_cvs.delete("all")
        fill   = "#222222" if hover else "#1a1a1a"
        border = "#3a3a3a" if hover else "#2a2a2a"
        draw_pill_bg(self._pill_cvs, 0, 0, 52, 26, fill, border, r=13)
        self._pill_cvs.create_text(
            26, 13, text=self._speed_var.get(),
            fill=FG, font=(self._font, 12, "bold"))

    # ── engine callbacks (called from background threads) ──────────────────

    def _cb_ready(self):
        self.root.after(0, self._on_ready)

    def _cb_sentence(self, idx: int, total: int):
        self.root.after(0, self._on_sentence, idx, total)

    def _cb_word(self, wi: int, total: int):
        self.root.after(0, self._on_word, wi, total)

    def _cb_finish(self):
        self.root.after(0, self._on_finish)

    # ── ui state updates (always on main thread) ───────────────────────────

    def _on_ready(self):
        # Cold-launch backstop: consume any trigger file written before/during
        # startup that the poll loop may not have acted on yet (the poll fires
        # at 100 ms but engine.load() started threads that had to wait for this
        # very _on_ready before synthesis could begin; re-calling _load_text
        # here is safe — _teardown() clears those orphaned threads first).
        candidates = sorted(glob.glob(TRIGGER_GLOB))
        if candidates:
            text = ""
            for f in candidates:
                try:
                    text = Path(f).read_text(encoding="utf-8",
                                             errors="replace").strip()
                    os.unlink(f)
                except OSError:
                    pass
            if text:
                self._load_text(text, source="Selection")
                return
            # Empty file: the shortcut fired with nothing selected.
            # If the poll loop already set self._sentences the player is
            # running; otherwise show the idle prompt.
            if not self._sentences:
                self._source_var.set("Select some text to get started")
            return

        # Warm-launch / command-line path (no trigger files present)
        if self._initial_text:
            self._load_text(self._initial_text, source="Command line")

    def _on_sentence(self, idx: int, total: int):
        self._sent_idx = idx
        self._word_idx = 0
        self._update_times(idx, 0)
        self._draw_bar(self._cum_words[idx] / max(self._total_words, 1))

    def _on_word(self, wi: int, total: int):
        self._word_idx = wi
        self._update_times(self._sent_idx, wi)
        words_done = self._cum_words[self._sent_idx] + wi
        self._draw_bar(words_done / max(self._total_words, 1))

    def _update_times(self, sent_idx: int, word_idx: int):
        wps       = SPEEDS[self._speed_idx] * 2.5
        total_dur = self._total_words / max(wps, 0.1)
        elapsed   = (self._cum_words[sent_idx] + word_idx) / max(wps, 0.1)
        self._elapsed_var.set(fmt_time(elapsed))
        self._total_var.set(fmt_time(total_dur))

    def _on_finish(self):
        self._is_playing = False
        self._finished   = True
        self._draw_play(paused=True)
        self._draw_bar(1.0)

    # ── trigger polling ────────────────────────────────────────────────────

    def _poll_trigger(self):
        candidates = sorted(glob.glob(TRIGGER_GLOB))
        if candidates:
            text = ""
            for f in candidates:
                try:
                    text = Path(f).read_text(encoding="utf-8",
                                             errors="replace").strip()
                    os.unlink(f)
                except OSError:
                    pass
            self._handle_trigger(text)
            self.root.deiconify()
            self.root.lift()
            self.root.attributes("-topmost", True)
        self.root.after(200, self._poll_trigger)

    def _handle_trigger(self, text: str):
        """
        Non-empty text  → load and play immediately (interrupts current playback).
        Empty + loaded  → resume if paused / do nothing if already playing.
        Empty + nothing → show prompt in content area.
        """
        if text:
            self._load_text(text, source="Selection")
        elif self._sentences:
            if not self._is_playing:
                if self._finished:
                    self._finished = False
                    self.engine.load(self._sentences)
                else:
                    self.engine.resume()
                self._is_playing = True
                self._draw_play(paused=False)
            # else: already playing — do nothing
        else:
            self._source_var.set("Select some text to get started")

    # ── transport ──────────────────────────────────────────────────────────

    def _toggle_play(self):
        if not self.engine.ready:
            return
        if not self._sentences:
            return
        if self._is_playing:
            self.engine.pause()
            self._is_playing = False
            self._draw_play(paused=True)
        else:
            if self._finished:
                self._finished = False
                self.engine.load(self._sentences)
            else:
                self.engine.resume()
            self._is_playing = True
            self._draw_play(paused=False)

    # ── time-based skip helpers ────────────────────────────────────────────

    def _estimated_elapsed_secs(self) -> float:
        """Estimated playback position in seconds (word-count proxy)."""
        wps = SPEEDS[self._speed_idx] * 2.5
        return (self._cum_words[self._sent_idx] + self._word_idx) / max(wps, 0.1)

    def _sentence_at_secs(self, target_secs: float) -> int:
        """Return the sentence index whose start is closest to target_secs."""
        wps = SPEEDS[self._speed_idx] * 2.5
        target_words = max(0.0, target_secs * wps)
        for i, cum in enumerate(self._cum_words[:-1]):
            if self._cum_words[i + 1] > target_words:
                return i
        return max(0, len(self._sentences) - 1)

    def _skip_back(self):
        if not self._sentences:
            return
        elapsed    = self._estimated_elapsed_secs()
        target_idx = self._sentence_at_secs(elapsed - 3.0)
        self.engine.skip_to(target_idx)
        self._finished   = False
        self._is_playing = True
        self._draw_play(paused=False)

    def _skip_fwd(self):
        if not self._sentences:
            return
        elapsed    = self._estimated_elapsed_secs()
        target_idx = self._sentence_at_secs(elapsed + 3.0)
        target_idx = min(target_idx, len(self._sentences) - 1)
        self.engine.skip_to(target_idx)
        self._finished   = False
        self._is_playing = True
        self._draw_play(paused=False)

    def _cycle_speed(self):
        self._speed_idx = (self._speed_idx + 1) % len(SPEEDS)
        self._apply_speed(self._speed_idx)

    def _apply_speed(self, idx: int):
        self._speed_idx = idx
        spd = SPEEDS[idx]
        self._speed_var.set(f"{spd}×")
        self.engine.set_speed(spd)
        self._draw_pill()
        # Refresh time display to reflect new speed estimate
        self._update_times(self._sent_idx, self._word_idx)

    # ── voice ──────────────────────────────────────────────────────────────

    def _show_voice_menu(self):
        m = tk.Menu(self.root, tearoff=False, bg="#1e1e28", fg=FG,
                    activebackground=BLUE, activeforeground="#fff",
                    font=(self._font, 12))
        for group, voices in VOICE_GROUPS.items():
            sub = tk.Menu(m, tearoff=False, bg="#1e1e28", fg=FG,
                          activebackground=BLUE, activeforeground="#fff",
                          font=(self._font, 12))
            for name, vid in voices:
                pfx = "✓  " if vid == self._voice else "    "
                sub.add_command(label=pfx + name,
                                command=lambda v=vid: self._set_voice(v))
            m.add_cascade(label=group, menu=sub)
        m.tk_popup(self._av_cvs.winfo_rootx(),
                   self._av_cvs.winfo_rooty() - 8)

    def _set_voice(self, vid: str):
        self._voice = vid
        self.engine.set_voice(vid)
        self._draw_avatar()

    # ── settings ───────────────────────────────────────────────────────────

    def _show_settings(self):
        m = tk.Menu(self.root, tearoff=False, bg="#1e1e28", fg=FG,
                    activebackground=BLUE, activeforeground="#fff",
                    font=(self._font, 12))

        # Voice picker sub-menu
        voice_sub = tk.Menu(m, tearoff=False, bg="#1e1e28", fg=FG,
                            activebackground=BLUE, activeforeground="#fff",
                            font=(self._font, 12))
        for group, voices in VOICE_GROUPS.items():
            grp = tk.Menu(voice_sub, tearoff=False, bg="#1e1e28", fg=FG,
                          activebackground=BLUE, activeforeground="#fff",
                          font=(self._font, 12))
            for name, vid in voices:
                pfx = "✓  " if vid == self._voice else "    "
                grp.add_command(label=pfx + name,
                                command=lambda v=vid: self._set_voice(v))
            voice_sub.add_cascade(label=group, menu=grp)
        m.add_cascade(label="  Voice", menu=voice_sub)

        # Speed sub-menu
        speed_sub = tk.Menu(m, tearoff=False, bg="#1e1e28", fg=FG,
                            activebackground=BLUE, activeforeground="#fff",
                            font=(self._font, 12))
        for i, spd in enumerate(SPEEDS):
            pfx = "✓  " if i == self._speed_idx else "    "
            speed_sub.add_command(
                label=f"{pfx}{spd}×",
                command=lambda idx=i: self._apply_speed(idx))
        m.add_cascade(label="  Default Speed", menu=speed_sub)

        m.add_separator()
        m.add_command(label="  Quit", command=self._truly_quit)

        m.tk_popup(self.root.winfo_rootx() + W - 20,
                   self.root.winfo_rooty() + H_TOOLBAR)

    # ── text loading ───────────────────────────────────────────────────────

    def _load_text(self, text: str, source: str = ""):
        if not text.strip():
            return
        self._finished  = False
        self._sentences = split_sentences(text)
        self._cum_words = [0]
        for s in self._sentences:
            self._cum_words.append(self._cum_words[-1] + len(split_words(s)))
        self._total_words = self._cum_words[-1]
        self._sent_idx    = 0
        self._word_idx    = 0

        self._source = source
        self._source_var.set(truncate(source or "Untitled", 48))
        self._draw_bar(0.0)

        wps = SPEEDS[self._speed_idx] * 2.5
        self._elapsed_var.set("0:00")
        self._total_var.set(fmt_time(self._total_words / max(wps, 0.1)))

        self.engine.set_voice(self._voice)
        self.engine.set_speed(SPEEDS[self._speed_idx])
        self.engine.load(self._sentences)

        self._is_playing = True
        self._draw_play(paused=False)

    def _open_file(self):
        path = filedialog.askopenfilename(
            title="Open file",
            filetypes=[("Text / Markdown", "*.txt *.md *.rst"),
                       ("All files", "*.*")],
        )
        if path:
            try:
                text = Path(path).read_text(encoding="utf-8", errors="replace")
                self._load_text(text, source=Path(path).name)
            except Exception as exc:
                print(f"file error: {exc}", file=sys.stderr)

    # ── drag ───────────────────────────────────────────────────────────────

    def _drag_start(self, e):
        self._drag_x, self._drag_y = e.x, e.y

    def _drag_move(self, e):
        x = self.root.winfo_x() + e.x - self._drag_x
        y = self.root.winfo_y() + e.y - self._drag_y
        self.root.geometry(f"+{x}+{y}")

    # ── window lifecycle ───────────────────────────────────────────────────

    def _hide_window(self):
        """Hide the window; keep the app and poll loop alive."""
        self.root.withdraw()

    def _truly_quit(self):
        """Stop audio, clean up, and exit the process."""
        self.engine.stop()
        release_pid()
        self.root.destroy()


# ── entry ──────────────────────────────────────────────────────────────────────

def main():
    kill_existing()
    font = _resolve_font()
    global FONT
    FONT = font   # available to Tooltip before KokoroReaderApp is built

    initial_text = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else ""
    try:
        KokoroReaderApp(font=font, initial_text=initial_text)
    finally:
        release_pid()


if __name__ == "__main__":
    main()
