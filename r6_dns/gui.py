"""R6 DNS Finder — Persian GUI (v2 layout)."""

import json
import threading
import tkinter as tk
from tkinter import BOTH, BOTTOM, E, END, LEFT, NW, RIGHT, TOP, W, X, Y, BooleanVar, DoubleVar, StringVar, Tk
from tkinter import filedialog, messagebox, ttk

from r6_dns.backup import backup_exists, backup_summary
from r6_dns.config import (
    APP_TITLE_FA,
    CORE_UBISOFT_DOMAINS,
    DEFAULT_JSON_URL,
    DEFAULT_PRESET,
    PRESET_LABELS,
)
from r6_dns.discovery import collect_all_candidates
from r6_dns.dns_apply import (
    apply_best_dns,
    detect_active_interface,
    flush_dns_cache,
    restore_dns_from_backup,
)
from r6_dns.models import ServerResult
from r6_dns.tester import run_parallel_tests
from r6_dns.utils import is_admin, is_windows, request_admin_elevation

LABEL_TO_PRESET = {label: key for key, label in PRESET_LABELS.items()}
PRESET_TO_LABEL = PRESET_LABELS

C = {
    "bg": "#0b0f14",
    "surface": "#151b26",
    "surface2": "#1e2736",
    "input": "#252f3f",
    "border": "#3d4f6a",
    "accent": "#ff4655",
    "accent_hover": "#ff6b76",
    "accent2": "#3b82f6",
    "text": "#f1f5f9",
    "muted": "#cbd5e1",
    "ok": "#4ade80",
    "warn": "#fbbf24",
    "row_best": "#1a3a2a",
    "guide_active": "#2a3548",
}


class CanvasProgressBar(tk.Frame):
    HEIGHT = 20

    def __init__(self, parent, bar_bg=None, **kw):
        super().__init__(parent, bg=C["border"], **kw)
        self._pct = 0.0
        self._indeterminate = False
        self._anim_job = None
        self._anim_step = 0
        self.canvas = tk.Canvas(
            self,
            height=self.HEIGHT,
            bg=bar_bg or C["surface2"],
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill=X, expand=True, padx=1, pady=1)
        self._fill = self.canvas.create_rectangle(0, 0, 0, self.HEIGHT, fill=C["accent"], outline="")
        self.canvas.bind("<Configure>", lambda _e: self._draw())

    def set_value(self, pct: float, indeterminate: bool = False):
        self._indeterminate = indeterminate
        if indeterminate:
            self._pct = 0.0
            self._start_anim()
        else:
            self._stop_anim()
            self._pct = max(0.0, min(100.0, pct))
            self._draw()

    def _draw(self):
        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), self.HEIGHT)
        fill_w = w * self._pct / 100.0
        self.canvas.coords(self._fill, 0, 0, fill_w, h)

    def _start_anim(self):
        self._stop_anim()
        self._anim_step = 0
        self._anim_tick()

    def _anim_tick(self):
        if not self._indeterminate:
            return
        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), self.HEIGHT)
        seg = max(int(w * 0.28), 36)
        start = (self._anim_step % (w + seg)) - seg
        self.canvas.coords(self._fill, start, 0, start + seg, h)
        self._anim_step += max(int(w / 18), 6)
        self._anim_job = self.after(45, self._anim_tick)

    def _stop_anim(self):
        if self._anim_job:
            self.after_cancel(self._anim_job)
            self._anim_job = None


class R6DnsFinderApp(Tk):
    def __init__(self):
        super().__init__()
        self.title(APP_TITLE_FA)
        self.geometry("1140x740")
        self.minsize(980, 660)
        self.configure(bg=C["bg"])

        self.records: list[dict] = []
        self.results: list[ServerResult] = []
        self.current_task = False
        self.pending_test_after_load = False

        self.url_var = StringVar(value=DEFAULT_JSON_URL)
        self.repeats_var = StringVar(value="1")
        self.resolve_timeout_var = StringVar(value="5")
        self.domains_var = StringVar(value=", ".join(CORE_UBISOFT_DOMAINS))
        self.preset_label_var = StringVar(value=PRESET_TO_LABEL.get(DEFAULT_PRESET, DEFAULT_PRESET))
        self.auto_test_var = BooleanVar(value=True)
        self.auto_apply_var = BooleanVar(value=False)
        self.status_var = StringVar(value="آماده — «شروع تست» را بزنید")
        self.interface_var = StringVar(value="—")
        self.admin_var = StringVar(value="—")
        self.backup_var = StringVar(value="—")
        self.best_name_var = StringVar(value="—")
        self.best_ip_var = StringVar(value="—")
        self.best_score_var = StringVar(value="—")
        self.best_dns_var = StringVar(value="—")
        self.sources_var = StringVar(value="—")
        self.progress_var = DoubleVar(value=0.0)
        self._current_guide_step = 0
        self._guide_rows: list[tk.Frame] = []

        self._action_buttons: list[tk.Widget] = []
        self._setup_styles()
        self._build_ui()
        self.after(100, self._load_interface)

    def _setup_styles(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(".", background=C["bg"], foreground=C["text"], font=("Segoe UI", 10))
        style.configure("TFrame", background=C["bg"])
        style.configure("Surface.TFrame", background=C["surface"])
        style.configure("Surface2.TFrame", background=C["surface2"])
        style.configure("TLabel", background=C["bg"], foreground=C["text"])
        style.configure("Surface.TLabel", background=C["surface"], foreground=C["text"])
        style.configure("Surface2.TLabel", background=C["surface2"], foreground=C["text"])
        style.configure("Muted.TLabel", background=C["surface"], foreground=C["muted"], font=("Segoe UI", 9))
        style.configure("Hero.TLabel", background=C["surface2"], foreground=C["text"], font=("Segoe UI", 18, "bold"))
        style.configure("HeroSub.TLabel", background=C["surface2"], foreground=C["muted"], font=("Segoe UI", 9))
        style.configure("StatVal.TLabel", background=C["surface2"], foreground=C["ok"], font=("Segoe UI", 13, "bold"))
        style.configure("StatKey.TLabel", background=C["surface2"], foreground=C["muted"], font=("Segoe UI", 9))
        style.configure("TNotebook", background=C["bg"], borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            padding=(16, 9),
            font=("Segoe UI", 10, "bold"),
            background=C["surface"],
            foreground=C["muted"],
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", C["surface2"]), ("active", C["input"])],
            foreground=[("selected", C["text"]), ("active", C["text"])],
        )
        style.configure(
            "TCombobox",
            fieldbackground=C["input"],
            background=C["input"],
            foreground=C["text"],
            arrowcolor=C["text"],
            bordercolor=C["border"],
            lightcolor=C["input"],
            darkcolor=C["input"],
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", C["input"]), ("disabled", C["surface"])],
            foreground=[("readonly", C["text"]), ("disabled", C["muted"])],
            selectbackground=[("readonly", C["accent2"])],
            selectforeground=[("readonly", C["text"])],
        )
        style.configure(
            "Dark.TEntry",
            fieldbackground=C["input"],
            foreground=C["text"],
            insertcolor=C["text"],
            bordercolor=C["border"],
            lightcolor=C["input"],
            darkcolor=C["input"],
        )
        style.configure(
            "TCheckbutton",
            background=C["surface"],
            foreground=C["text"],
            focuscolor=C["surface"],
        )
        style.map("TCheckbutton", background=[("active", C["surface"])], foreground=[("active", C["text"])])
        style.configure("TButton", background=C["surface2"], foreground=C["text"], borderwidth=1)
        style.map("TButton", background=[("active", C["border"])], foreground=[("active", C["text"])])
        style.configure(
            "Treeview",
            background=C["surface2"],
            fieldbackground=C["surface2"],
            foreground=C["text"],
            rowheight=30,
            borderwidth=0,
        )
        style.configure("Treeview.Heading", background=C["surface"], foreground=C["text"], font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", C["accent2"])])
        style.configure("Bar.Horizontal.TProgressbar", troughcolor=C["surface2"], background=C["accent"], thickness=14, bordercolor=C["border"])
        style.map("Bar.Horizontal.TProgressbar", background=[("active", C["accent"]), ("!disabled", C["accent"])])
        style.configure(
            "Vertical.TScrollbar",
            background=C["surface2"],
            troughcolor=C["surface"],
            arrowcolor=C["text"],
            bordercolor=C["border"],
        )

    def _label(self, parent, text="", textvariable=None, muted=False, bold=False, wrap=0, **kw):
        font_size = kw.pop("font_size", 10)
        weight = "bold" if bold else "normal"
        fg = C["muted"] if muted else C["text"]
        bg = kw.pop("bg", parent.cget("bg") if hasattr(parent, "cget") else C["surface"])
        opts = dict(bg=bg, fg=fg, font=("Segoe UI", font_size, weight), anchor=E, justify=RIGHT)
        if wrap:
            opts["wraplength"] = wrap
        if textvariable is not None:
            opts["textvariable"] = textvariable
        else:
            opts["text"] = text
        return tk.Label(parent, **opts, **kw)

    def _on_sidebar_wheel(self, event):
        if hasattr(self, "_sidebar_canvas"):
            self._sidebar_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _info_row(self, parent, title: str, var, wrap: int = 268):
        row = tk.Frame(parent, bg=C["surface2"])
        row.pack(fill=X, pady=(0, 10))
        self._label(row, title, muted=True, font_size=8, bg=C["surface2"]).pack(fill=X, anchor=E)
        lbl = self._label(row, textvariable=var, font_size=10, bg=C["surface2"], wrap=wrap)
        lbl.pack(fill=X, anchor=E)
        return lbl

    def _set_progress(self, pct: float, indeterminate: bool = False):
        pct_text = "..." if indeterminate else f"{max(0.0, min(100.0, pct)):.0f}٪"
        for bar in getattr(self, "_progress_bars", []):
            bar.set_value(pct, indeterminate=indeterminate)
        if hasattr(self, "progress_pct_label"):
            self.progress_pct_label.configure(text=pct_text)
        if hasattr(self, "sidebar_pct_label"):
            self.sidebar_pct_label.configure(text=pct_text)
        self.progress_var.set(0.0 if indeterminate else max(0.0, min(100.0, pct)))
        self.update_idletasks()

    def _entry(self, parent, var, width=50):
        return tk.Entry(
            parent,
            textvariable=var,
            bg=C["input"],
            fg=C["text"],
            insertbackground=C["text"],
            relief=tk.FLAT,
            font=("Segoe UI", 10),
            width=width,
            highlightthickness=1,
            highlightbackground=C["border"],
            highlightcolor=C["accent2"],
        )

    def _set_guide_step(self, step: int):
        self._current_guide_step = step
        for i, border in enumerate(self._guide_rows):
            active = i == step
            border.configure(bg=C["accent"] if active else C["surface"])
            inner = border.winfo_children()[0] if border.winfo_children() else None
            if not inner:
                continue
            inner_bg = C["guide_active"] if active else C["surface"]
            inner.configure(bg=inner_bg)
            for child in inner.winfo_children():
                if isinstance(child, tk.Label):
                    is_num = str(child.cget("width")) == "2"
                    child.configure(
                        bg=C["accent"] if active and is_num else (C["border"] if is_num else inner_bg),
                        fg=C["text"],
                    )
                elif isinstance(child, tk.Frame):
                    child.configure(bg=inner_bg)
                    for sub in child.winfo_children():
                        if isinstance(sub, tk.Label):
                            sub.configure(bg=inner_bg, fg=C["text"] if active else C["muted"])

    def _run_guide_step(self, step: int):
        self._set_guide_step(step)
        if step == 0:
            self.start_test()
        elif step == 1:
            if hasattr(self, "notebook"):
                self.notebook.select(0)
            if not self.results:
                messagebox.showinfo(APP_TITLE_FA, "اول «شروع تست» را بزنید.")
            else:
                self.set_status("نتایج در تب «نتایج» نمایش داده شد.")
        elif step == 2:
            self.apply_best()
        elif step == 3:
            messagebox.showinfo(
                APP_TITLE_FA,
                "حالا یوبیسافت کانکت را باز کنید و رینبو سیکس را اجرا کنید.\n\n"
                "اگر مشکل داشتید: «بازگردانی دی‌ان‌اس قبلی» را بزنید.",
            )
            self._set_guide_step(3)

    def _guide_row(self, parent, step_index: int, title: str, hint: str):
        border = tk.Frame(parent, bg=C["surface"], cursor="hand2")
        border.pack(fill=X, pady=3)
        inner = tk.Frame(border, bg=C["surface"], padx=8, pady=6)
        inner.pack(fill=X, padx=2, pady=2)
        num = tk.Label(
            inner,
            text=str(step_index + 1),
            bg=C["border"],
            fg=C["text"],
            width=2,
            font=("Segoe UI", 9, "bold"),
        )
        num.pack(side=RIGHT, padx=(8, 0))
        text_frame = tk.Frame(inner, bg=C["surface"])
        text_frame.pack(side=RIGHT, fill=X, expand=True)
        tk.Label(text_frame, text=title, bg=C["surface"], fg=C["text"], font=("Segoe UI", 9, "bold"), anchor=E, justify=RIGHT).pack(fill=X, anchor=E)
        tk.Label(text_frame, text=hint, bg=C["surface"], fg=C["muted"], font=("Segoe UI", 8), anchor=E, justify=RIGHT).pack(fill=X, anchor=E)

        def bind_click(_e=None, s=step_index):
            self._run_guide_step(s)

        for w in (border, inner, num, text_frame):
            w.bind("<Button-1>", bind_click)
        for w in text_frame.winfo_children():
            w.bind("<Button-1>", bind_click)
        num.bind("<Enter>", lambda _e, b=border: b.configure(bg=C["accent2"]))
        num.bind("<Leave>", lambda _e, b=border, s=step_index: b.configure(bg=C["accent"] if s == self._current_guide_step else C["surface"]))
        self._guide_rows.append(border)
        return border

    def _btn(self, parent, text, cmd, primary=False, **kw):
        if primary:
            b = tk.Button(
                parent,
                text=text,
                command=cmd,
                bg=C["accent"],
                fg="white",
                activebackground=C["accent_hover"],
                activeforeground="white",
                relief=tk.FLAT,
                font=("Segoe UI", 11, "bold"),
                cursor="hand2",
                padx=14,
                pady=11,
                **kw,
            )
        else:
            b = tk.Button(
                parent,
                text=text,
                command=cmd,
                bg=C["surface2"],
                fg=C["text"],
                activebackground=C["border"],
                activeforeground=C["text"],
                relief=tk.FLAT,
                font=("Segoe UI", 10),
                cursor="hand2",
                padx=12,
                pady=8,
                **kw,
            )
        self._action_buttons.append(b)
        return b

    def _set_busy(self, busy: bool):
        state = tk.DISABLED if busy else tk.NORMAL
        for w in self._action_buttons:
            try:
                w.configure(state=state)
            except Exception:
                pass

    def _build_ui(self):
        # Top accent strip
        tk.Frame(self, bg=C["accent"], height=3).pack(fill=X)

        header = tk.Frame(self, bg=C["bg"])
        header.pack(fill=X, padx=20, pady=(14, 6))
        self._label(header, APP_TITLE_FA, bold=True, font_size=20, bg=C["bg"]).pack(fill=X, anchor=E)
        self._label(
            header,
            "پیدا کردن و اعمال بهترین دی‌ان‌اس برای رینبو سیکس / یوبیسافت",
            muted=True,
            font_size=10,
            bg=C["bg"],
        ).pack(fill=X, anchor=E, pady=(2, 0))

        body = tk.Frame(self, bg=C["bg"], padx=16, pady=8)
        body.pack(fill=BOTH, expand=True)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        # --- Sidebar ---
        sidebar = tk.Frame(body, bg=C["surface"], width=300)
        sidebar.grid(row=0, column=0, sticky="ns", padx=(0, 12))
        sidebar.grid_propagate(False)

        self.info_panel = tk.Frame(sidebar, bg=C["surface2"], padx=12, pady=12)
        self.info_panel.pack(side=BOTTOM, fill=X)

        scroll_wrap = tk.Frame(sidebar, bg=C["surface"])
        scroll_wrap.pack(side=TOP, fill=BOTH, expand=True)
        self._sidebar_canvas = tk.Canvas(scroll_wrap, bg=C["surface"], highlightthickness=0, bd=0)
        sidebar_scroll = ttk.Scrollbar(scroll_wrap, orient="vertical", command=self._sidebar_canvas.yview)
        self._sidebar_canvas.configure(yscrollcommand=sidebar_scroll.set)
        self._sidebar_canvas.pack(side=LEFT, fill=BOTH, expand=True)
        sidebar_scroll.pack(side=RIGHT, fill=Y)

        sidebar_main = tk.Frame(self._sidebar_canvas, bg=C["surface"], padx=14, pady=12)
        self._sidebar_window = self._sidebar_canvas.create_window((0, 0), window=sidebar_main, anchor="nw")

        def _sync_sidebar_scroll(_e=None):
            self._sidebar_canvas.configure(scrollregion=self._sidebar_canvas.bbox("all"))
            self._sidebar_canvas.itemconfig(self._sidebar_window, width=self._sidebar_canvas.winfo_width())

        sidebar_main.bind("<Configure>", _sync_sidebar_scroll)
        self._sidebar_canvas.bind("<Configure>", lambda e: self._sidebar_canvas.itemconfig(self._sidebar_window, width=e.width))
        self._sidebar_canvas.bind("<Enter>", lambda _e: self._sidebar_canvas.bind_all("<MouseWheel>", self._on_sidebar_wheel))
        self._sidebar_canvas.bind("<Leave>", lambda _e: self._sidebar_canvas.unbind_all("<MouseWheel>"))

        self._label(sidebar_main, "راهنما (کلیک کنید)", bold=True, font_size=11, bg=C["surface"]).pack(fill=X, anchor=E)
        guide_box = tk.Frame(sidebar_main, bg=C["surface"])
        guide_box.pack(fill=X, pady=(6, 10))
        self._guide_row(guide_box, 0, "شروع تست", "دی‌ان‌اس‌ها را برای یوبیسافت امتیازدهی می‌کند")
        self._guide_row(guide_box, 1, "مشاهده نتیجه", "جدول رتبه‌بندی را باز می‌کند")
        self._guide_row(guide_box, 2, "اعمال دی‌ان‌اس", "بهترین دی‌ان‌اس را روی وای‌فای ست می‌کند")
        self._guide_row(guide_box, 3, "باز کردن بازی", "راهنمای یوبیسافت کانکت")
        self._set_guide_step(0)

        self._btn(sidebar_main, "▶  شروع تست", self.start_test, primary=True).pack(fill=X, pady=(0, 6))

        prog_box = tk.Frame(sidebar_main, bg=C["surface"])
        prog_box.pack(fill=X, pady=(0, 8))
        self.progress_sidebar = CanvasProgressBar(prog_box)
        self.progress_sidebar.pack(fill=X)
        self.sidebar_pct_label = self._label(prog_box, "۰٪", muted=True, font_size=9, bg=C["surface"])
        self.sidebar_pct_label.pack(fill=X, anchor=E, pady=(2, 0))

        self._btn(sidebar_main, "اعمال بهترین دی‌ان‌اس", self.apply_best).pack(fill=X, pady=3)
        self._btn(sidebar_main, "بازگردانی دی‌ان‌اس قبلی", self.restore_dns).pack(fill=X, pady=3)
        self._btn(sidebar_main, "پاک کردن حافظه دی‌ان‌اس", self.do_flush_dns).pack(fill=X, pady=3)

        tk.Frame(sidebar_main, bg=C["border"], height=1).pack(fill=X, pady=10)

        self._label(sidebar_main, "نوع لیست دی‌ان‌اس", bold=True, font_size=10, bg=C["surface"]).pack(fill=X, anchor=E)
        preset_frame = tk.Frame(sidebar_main, bg=C["surface"])
        preset_frame.pack(fill=X, pady=(4, 6))
        self._preset_buttons: list[tk.Frame] = []
        for key, label in PRESET_TO_LABEL.items():
            row = tk.Frame(preset_frame, bg=C["surface"], cursor="hand2")
            row.pack(fill=X, pady=2)
            rb = tk.Radiobutton(
                row,
                text="",
                variable=self.preset_label_var,
                value=label,
                bg=C["surface"],
                fg=C["text"],
                selectcolor=C["input"],
                activebackground=C["surface"],
                activeforeground=C["text"],
                highlightthickness=0,
                command=self.load_records,
            )
            rb.pack(side=RIGHT, padx=(0, 4))
            lbl = tk.Label(
                row,
                text=label,
                bg=C["surface"],
                fg=C["text"],
                font=("Segoe UI", 9),
                anchor=E,
                justify=RIGHT,
                wraplength=248,
            )
            lbl.pack(side=RIGHT, fill=X, expand=True)

            def pick(_e=None, val=label):
                self.preset_label_var.set(val)
                self.load_records()

            for w in (row, lbl):
                w.bind("<Button-1>", pick)
            self._preset_buttons.append(row)

        chk_frame = tk.Frame(sidebar_main, bg=C["surface"])
        chk_frame.pack(fill=X)
        for text, var in (
            ("تست خودکار بعد از بارگذاری", self.auto_test_var),
            ("اعمال خودکار بهترین", self.auto_apply_var),
        ):
            tk.Checkbutton(
                chk_frame,
                text=text,
                variable=var,
                bg=C["surface"],
                fg=C["text"],
                selectcolor=C["input"],
                activebackground=C["surface"],
                activeforeground=C["text"],
                highlightthickness=0,
                font=("Segoe UI", 9),
                anchor=E,
                justify=RIGHT,
            ).pack(fill=X, anchor=E, pady=2)

        self._info_row(self.info_panel, "کارت شبکه", self.interface_var, wrap=268)
        self.admin_label = self._info_row(self.info_panel, "دسترسی مدیر", self.admin_var, wrap=268)
        self.backup_label = self._info_row(self.info_panel, "پشتیبان دی‌ان‌اس", self.backup_var, wrap=268)
        if not is_admin():
            self._btn(self.info_panel, "اجرای مجدد با دسترسی مدیر", self._retry_admin).pack(fill=X, pady=(2, 0))

        # --- Main ---
        main = tk.Frame(body, bg=C["bg"])
        main.grid(row=0, column=1, sticky="nsew")
        main.rowconfigure(1, weight=1)
        main.columnconfigure(0, weight=1)

        # Hero best result
        hero = tk.Frame(main, bg=C["surface2"], padx=20, pady=16)
        hero.pack(fill=X, pady=(0, 10))
        hero.columnconfigure((1, 3, 5), weight=1)

        tk.Label(hero, text="بهترین دی‌ان‌اس", bg=C["surface2"], fg=C["muted"], font=("Segoe UI", 10)).grid(row=0, column=0, columnspan=6, sticky=E)

        blocks = (
            ("نام", self.best_name_var),
            ("آدرس", self.best_ip_var),
            ("تأخیر (م.ث)", self.best_dns_var),
            ("امتیاز", self.best_score_var),
        )
        for i, (key, var) in enumerate(blocks):
            col = i * 2
            f = tk.Frame(hero, bg=C["surface2"])
            f.grid(row=1, column=col, sticky=E, padx=(0, 24), pady=(10, 0))
            tk.Label(f, text=key, bg=C["surface2"], fg=C["muted"], font=("Segoe UI", 9)).pack(anchor=E)
            tk.Label(f, textvariable=var, bg=C["surface2"], fg=C["ok"], font=("Segoe UI", 14, "bold")).pack(anchor=E)

        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill=BOTH, expand=True)

        results_tab = ttk.Frame(self.notebook, padding=10, style="Surface.TFrame")
        settings_tab = ttk.Frame(self.notebook, padding=14, style="Surface.TFrame")
        self.notebook.add(results_tab, text="  نتایج  ")
        self.notebook.add(settings_tab, text="  تنظیمات  ")

        results_tab.rowconfigure(1, weight=1)
        results_tab.columnconfigure(0, weight=1)

        toolbar = ttk.Frame(results_tab)
        toolbar.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(toolbar, text="رتبه‌بندی دی‌ان‌اس‌ها برای یوبیسافت", style="Surface2.TLabel").pack(side=RIGHT)
        ttk.Button(toolbar, text="بارگذاری مجدد", command=self.load_records).pack(side=LEFT, padx=(0, 6))
        ttk.Button(toolbar, text="ذخیره نتایج", command=self.save_results).pack(side=LEFT)

        table_wrap = ttk.Frame(results_tab)
        table_wrap.grid(row=1, column=0, sticky="nsew")
        table_wrap.rowconfigure(0, weight=1)
        table_wrap.columnconfigure(0, weight=1)

        cols = ("rank", "name", "ip", "dns_avg", "tcp_avg", "score", "tags")
        self.tree = ttk.Treeview(table_wrap, columns=cols, show="headings", selectmode="browse")
        heads = {"rank": "#", "name": "نام", "ip": "آدرس", "dns_avg": "تأخیر", "tcp_avg": "اتصال", "score": "امتیاز", "tags": "نوع"}
        widths = {"rank": 36, "name": 150, "ip": 125, "dns_avg": 72, "tcp_avg": 72, "score": 64, "tags": 160}
        for c in cols:
            self.tree.heading(c, text=heads[c])
            self.tree.column(c, width=widths[c], anchor=W, stretch=(c in ("name", "tags")))

        vsb = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        self.tree.tag_configure("best", background=C["row_best"])

        # Settings — only repeats and timeout (domains/url stay internal)
        sf = tk.Frame(settings_tab, bg=C["surface2"])
        sf.pack(fill=BOTH, expand=True)
        fields = (
            ("تکرار", self.repeats_var, 8),
            ("زمان انتظار (ثانیه)", self.resolve_timeout_var, 8),
        )
        for r, (label, var, w) in enumerate(fields):
            self._label(sf, label + ":", muted=True, font_size=10, bg=C["surface2"]).grid(
                row=r, column=0, sticky=E, pady=10, padx=(0, 12)
            )
            self._entry(sf, var, width=w).grid(row=r, column=1, sticky=E, pady=10)

        # Footer
        tk.Frame(self, bg=C["border"], height=1).pack(fill=X)
        footer = tk.Frame(self, bg=C["bg"], padx=20, pady=10)
        footer.pack(fill=X)
        footer.columnconfigure(0, weight=1)
        self.progress_footer = CanvasProgressBar(footer)
        self.progress_footer.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self._label(footer, textvariable=self.status_var, muted=True, font_size=9, bg=C["bg"]).grid(row=1, column=0, sticky=E)
        self.progress_pct_label = self._label(footer, "۰٪", muted=True, font_size=10, bg=C["bg"])
        self.progress_pct_label.grid(row=1, column=1, sticky=E, padx=(12, 0))
        self._progress_bars = [self.progress_sidebar, self.progress_footer]

        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _current_preset(self) -> str:
        return LABEL_TO_PRESET.get(self.preset_label_var.get().strip(), DEFAULT_PRESET)

    def _refresh_admin_backup(self):
        if is_admin():
            self.admin_var.set("فعال ✓")
            self.admin_label.configure(fg=C["ok"])
        else:
            self.admin_var.set("غیرفعال — برای اعمال دی‌ان‌اس لازم است")
            self.admin_label.configure(fg=C["warn"])
        self.backup_var.set(backup_summary())

    def _retry_admin(self):
        if is_admin():
            messagebox.showinfo(APP_TITLE_FA, "دسترسی مدیر از قبل فعال است.")
            self._refresh_admin_backup()
            return
        if not request_admin_elevation():
            messagebox.showwarning(
                APP_TITLE_FA,
                "اجرای با دسترسی مدیر انجام نشد.\nبرنامه را با راست‌کلیک → «اجرا به‌عنوان مدیر» باز کنید.",
            )

    def _load_interface(self):
        self.interface_var.set(detect_active_interface() or "شناسایی نشد")
        self._refresh_admin_backup()
        if not self.records:
            self.load_records()

    def _set_best_display(self, name: str, ip: str, score: str, dns_ms: str = "—"):
        self.best_name_var.set(name)
        self.best_ip_var.set(ip)
        self.best_score_var.set(score)
        self.best_dns_var.set(dns_ms)

    def set_status(self, text: str):
        self.status_var.set(text)
        self.update_idletasks()

    def load_records(self, auto_test: bool = False):
        if self.current_task:
            return
        if auto_test:
            self.pending_test_after_load = True
        self.current_task = True
        self._set_busy(True)
        self.set_status("در حال بارگذاری لیست دی‌ان‌اس ...")
        self._set_best_display("—", "—", "—", "—")
        self.tree.delete(*self.tree.get_children())
        self._set_progress(0, indeterminate=True)

        def worker():
            try:
                records, summary = collect_all_candidates(
                    url=self.url_var.get().strip(),
                    preset=self._current_preset(),
                )
                self.records = records
                self.after(0, lambda n=len(records): self.set_status(f"{n} دی‌ان‌اس آماده تست."))
                self.after(0, lambda: self._set_progress(5))
                if self.pending_test_after_load or self.auto_test_var.get():
                    self.pending_test_after_load = False
                    self.after(0, self.start_test)
            except Exception as e:
                self.pending_test_after_load = False
                self.after(0, lambda err=str(e): messagebox.showerror(APP_TITLE_FA, f"خطا:\n{err}"))
            finally:
                self.current_task = False
                self.after(0, lambda: self._set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def _get_domains(self) -> list[str]:
        raw = self.domains_var.get().strip()
        return [d.strip() for d in raw.split(",") if d.strip()] or list(CORE_UBISOFT_DOMAINS)

    def _parse_int(self, text: str, default: int) -> int:
        try:
            v = int(str(text).strip())
            return v if v > 0 else default
        except Exception:
            return default

    def start_test(self):
        if self.current_task:
            return
        if not self.records:
            self.load_records(auto_test=True)
            return
        candidates = self.records
        if not candidates:
            messagebox.showinfo(APP_TITLE_FA, "دی‌ان‌اسی برای این نوع لیست نیست.")
            return

        self.current_task = True
        self._set_busy(True)
        self.tree.delete(*self.tree.get_children())
        self._set_best_display("—", "—", "—", "—")
        self._set_progress(0)
        self.set_status(f"تست {len(candidates)} دی‌ان‌اس ...")
        self._set_guide_step(0)

        def progress(done, total, name, _ip, phase=2):
            total = max(total, 1)
            pct = (done / total) * 50
            if phase == 2:
                pct = 50 + pct
            phase_name = "فیلتر" if phase == 1 else "تست کامل"
            msg = f"{phase_name} {done}/{total}: {name}"
            self.after(0, lambda p=pct, m=msg: (self._set_progress(p), self.set_status(m)))

        def worker():
            try:
                results = run_parallel_tests(
                    candidates,
                    domains=self._get_domains(),
                    repeats=self._parse_int(self.repeats_var.get(), 1),
                    resolve_timeout=self._parse_int(self.resolve_timeout_var.get(), 5),
                    progress_callback=progress,
                )
                self.results = results
                self.after(0, self._populate_results)
                self.after(0, lambda: self._set_progress(100))
                if results:
                    b = results[0]
                    dns = f"{b.dns_avg_ms:.0f}" if b.dns_avg_ms is not None else "—"
                    score = f"{b.score:.1f}" if b.score is not None else b.notes
                    self.after(0, lambda bn=b.name, bi=b.ip, sc=score, dn=dns: self._set_best_display(bn, bi, sc, dn))
                    self.after(0, lambda bn=b.name, bi=b.ip: self.set_status(f"تمام — بهترین: {bn} ({bi})"))
                    self.after(0, lambda: self._set_guide_step(1))
                    if self.auto_apply_var.get() and b.score is not None:
                        self.after(0, self.apply_best)
                else:
                    self.after(0, lambda: self.set_status("دی‌ان‌اس مناسبی پیدا نشد."))
            except Exception as e:
                self.after(0, lambda err=str(e): messagebox.showerror(APP_TITLE_FA, err))
            finally:
                self.current_task = False
                self.after(0, lambda: self._set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def _populate_results(self):
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(self.results, 1):
            tags_row = ("best",) if idx == 1 else ()
            self.tree.insert(
                "",
                END,
                tags=tags_row,
                values=(
                    idx,
                    ("★ " if idx == 1 else "") + r.name,
                    r.ip,
                    "-" if r.dns_avg_ms is None else f"{r.dns_avg_ms:.0f}",
                    "-" if r.tcp_avg_ms is None else f"{r.tcp_avg_ms:.0f}",
                    "-" if r.score is None else f"{r.score:.1f}",
                    r.tag_text,
                ),
            )

    def apply_best(self):
        if self.current_task or not self.results:
            if not self.results:
                messagebox.showinfo(APP_TITLE_FA, "اول تست کنید.")
            return
        if not is_admin():
            messagebox.showerror(
                APP_TITLE_FA,
                "برای اعمال دی‌ان‌اس باید برنامه با دسترسی مدیر اجرا شود.\n"
                "از دکمه «اجرای مجدد با دسترسی مدیر» استفاده کنید.",
            )
            return
        best = self.results[0]
        if best.score is None and not messagebox.askyesno(APP_TITLE_FA, "امتیاز کامل نیست. اعمال شود؟"):
            return
        iface = detect_active_interface() or ""
        if not iface:
            messagebox.showerror(APP_TITLE_FA, "کارت شبکه پیدا نشد.")
            return
        sec = self.results[1].ip if len(self.results) > 1 and self.results[1].score else None
        if not self.auto_apply_var.get() and not messagebox.askyesno(
            APP_TITLE_FA, f"اعمال {best.ip}\nفرعی: {sec or '-'}\nکارت: {iface}"
        ):
            return

        self.current_task = True
        self._set_busy(True)
        self._set_guide_step(2)
        self.set_status("اعمال دی‌ان‌اس ...")

        def worker():
            try:
                apply_best_dns(best.ip, sec, iface, True, best.name, best.score)
                self.after(0, self._refresh_admin_backup)
                self.after(0, lambda ip=best.ip: messagebox.showinfo(APP_TITLE_FA, f"دی‌ان‌اس اعمال شد:\n{ip}"))
                self.after(0, lambda: self.set_status("دی‌ان‌اس اعمال شد."))
                self.after(0, lambda: self._set_guide_step(3))
            except Exception as e:
                self.after(0, lambda err=str(e): messagebox.showerror(APP_TITLE_FA, err))
            finally:
                self.current_task = False
                self.after(0, lambda: self._set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def restore_dns(self):
        if self.current_task or not is_admin():
            return
        if not backup_exists():
            messagebox.showinfo(APP_TITLE_FA, "پشتیبان نیست.")
            return
        if not messagebox.askyesno(APP_TITLE_FA, "دی‌ان‌اس قبلی بازگردانده شود؟"):
            return
        self.current_task = True
        self._set_busy(True)

        def worker():
            try:
                restore_dns_from_backup()
                self.after(0, self._refresh_admin_backup)
                self.after(0, lambda: messagebox.showinfo(APP_TITLE_FA, "بازگردانی انجام شد."))
            except Exception as e:
                self.after(0, lambda err=str(e): messagebox.showerror(APP_TITLE_FA, err))
            finally:
                self.current_task = False
                self.after(0, lambda: self._set_busy(False))

        threading.Thread(target=worker, daemon=True).start()

    def do_flush_dns(self):
        flush_dns_cache()
        messagebox.showinfo(APP_TITLE_FA, "حافظه دی‌ان‌اس پاک شد.")

    def save_results(self):
        if not self.results:
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("فایل نتایج", "*.json")])
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump([r.to_dict(rank=i + 1) for i, r in enumerate(self.results)], f, ensure_ascii=False, indent=2)
            messagebox.showinfo(APP_TITLE_FA, "ذخیره شد.")

    def on_close(self):
        if self.current_task and not messagebox.askyesno(APP_TITLE_FA, "کار در حال اجراست. خارج شوید؟"):
            return
        self.destroy()
