# -*- coding: utf-8 -*-
"""GUI (tkinter).  All processing is local / offline."""
import contextlib, os, queue, subprocess, sys, threading, traceback
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk
import tkinter.font as tkfont

APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))
import autochart_core as core
import i18n
from branding import APP_NAME, APP_ID, AUTHOR, VERSION, CONTACT_EMAIL

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAVE_DND = True
except Exception:
    HAVE_DND = False

AUDIO_EXT = {".mp3", ".wav", ".flac", ".ogg", ".m4a"}
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"}


class QWriter:
    def __init__(self, q):
        self.q, self.buf = q, ""

    def write(self, s):
        self.buf += s
        parts = self.buf.replace("\r", "\n").split("\n")
        self.buf = parts.pop()
        for p in parts:
            if p.strip():
                self.q.put(("log", p))
        return len(s)

    def flush(self):
        pass


class App:
    def __init__(self, root):
        self.root = root
        self.lang = i18n.load_lang(core.SETTINGS_FILE)
        self.lang_var = tk.StringVar(value=self.lang)
        self._tw = []            # (widget, key) pairs whose text follows the language
        self._status = ("st_ready", None)
        try:   # window / taskbar icon (DTXify.ico next to the app)
            root.iconbitmap(default=str(APP_DIR / f"{APP_ID}.ico"))
        except Exception:
            pass
        root.geometry("780x700"); root.minsize(700, 620)
        self.q = queue.Queue(); self.running = False; self.last_result = None
        self.v = {k: tk.StringVar() for k in ("mp3", "title", "artist", "banner", "out")}
        self.diff_vars = {d: tk.BooleanVar(value=True) for d in ("basic", "advanced", "extreme", "master")}
        self.loud_match = tk.BooleanVar(value=True)
        self._menu(); self._build(); self._apply_lang()
        if HAVE_DND:
            root.drop_target_register(DND_FILES); root.dnd_bind("<<Drop>>", self.on_drop)
        self.dtx = core.get_saved_dtx()
        self._refresh_dtx_label()
        root.after(100, self._poll)
        if not self.dtx and "--smoke" not in sys.argv:
            root.after(300, lambda: self.pick_dtx(True))

    # -- language
    def t(self, key, **kw):
        kw.setdefault("app", APP_NAME)
        return i18n.tr(self.lang, key, **kw)

    def _reg(self, widget, key):
        self._tw.append((widget, key)); return widget

    def set_language(self, lang):
        if lang not in i18n.LANG_CODES:
            lang = i18n.DEFAULT_LANG
        self.lang = lang; self.lang_var.set(lang)
        try:
            i18n.save_lang(core.SETTINGS_FILE, lang)
        except OSError:
            pass   # read-only folder: the choice still applies to this session
        self._menu(); self._apply_lang()
        self._log(self.t("log_language"))

    def _apply_lang(self):
        self.root.title(self.t("window_title"))
        for w, key in self._tw:
            try:
                w.config(text=self.t(key))
            except tk.TclError:
                pass
        self._refresh_dtx_label()
        self._show_status()

    def _set_status(self, key, raw=None):
        self._status = (key, raw); self._show_status()

    def _show_status(self):
        key, raw = self._status
        if hasattr(self, "status"):
            self.status.config(text=self.t(key) if key else (raw or ""))

    def _menu(self):
        m = tk.Menu(self.root)
        lm = tk.Menu(m, tearoff=0)
        for code, name in i18n.LANGUAGES:
            lm.add_radiobutton(label=name, value=code, variable=self.lang_var,
                               command=lambda c=code: self.set_language(c))
        h = tk.Menu(m, tearoff=0)
        h.add_command(label=self.t("menu_about"), command=self.show_about)
        m.add_cascade(label=self.t("menu_language"), menu=lm)   # Language sits immediately left of Help
        m.add_cascade(label=self.t("menu_help"), menu=h)
        self.root.config(menu=m)
        self.menubar = m

    # -- Help > About
    def about_text(self):
        """Plain text of the About box in the current language (also used by the self-test).
        Only the short key points are translated; the DTXMania credit stays in English."""
        t = self.t
        return "\n".join([
            f"{APP_NAME}  -  " + t("about_version", v=VERSION),
            "",
            i18n.DTXMANIA_CREDIT,
            "",
            "- " + t("about_license"),
            "- " + t("about_disclaimer"),
            "- " + t("about_models"),
            "",
            t("about_contact", e=CONTACT_EMAIL),
        ])

    def licenses_path(self):
        for p in (APP_DIR / "LICENSES", APP_DIR / "LICENSES" / "THIRD_PARTY_LICENSES.txt", APP_DIR / "NOTICE.txt"):
            if p.exists():
                return p
        return APP_DIR

    def open_licenses(self):
        p = self.licenses_path()
        try:
            if os.name == "nt":
                os.startfile(str(p))
            else:
                subprocess.Popen(["xdg-open", str(p)])
        except Exception:
            messagebox.showerror(APP_NAME, self.t("err_open_licenses", p=str(p)))

    def show_about(self):
        win = tk.Toplevel(self.root)
        win.title(self.t("menu_about")); win.transient(self.root); win.resizable(True, True)
        frm = ttk.Frame(win, padding=12); frm.pack(fill="both", expand=True)
        base = tkfont.nametofont("TkDefaultFont")
        head = base.copy(); size = base.cget("size")
        head.configure(size=size + 3 if size > 0 else size - 4, weight="bold")
        small = base.copy(); small.configure(size=size - 1 if size > 0 else size + 1)
        txt = tk.Text(frm, wrap="word", width=64, height=15, relief="flat", borderwidth=0, font=base,
                      background=win.cget("background"))
        txt.insert("1.0", self.about_text())
        txt.tag_add("head", "1.0", "1.end"); txt.tag_config("head", font=head)
        last = int(txt.index("end-1c").split(".")[0])
        txt.tag_add("small", f"{last}.0", "end"); txt.tag_config("small", font=small, foreground="#555")
        txt.config(state="disabled")   # read-only but selectable (the e-mail address can be copied)
        txt._fonts = (head, small)     # keep references while the window is open
        txt.pack(fill="both", expand=True)
        bf = ttk.Frame(frm); bf.pack(fill="x", pady=(8, 0))
        ttk.Button(bf, text=self.t("btn_licenses"), command=self.open_licenses).pack(side="left")
        ttk.Button(bf, text=self.t("btn_close"), command=win.destroy).pack(side="right")
        win.bind("<Escape>", lambda e: win.destroy())
        self.about_win = win
        return win

    def _row(self, parent, r, key, var, browse=None, width=60):
        self._reg(ttk.Label(parent), key).grid(row=r, column=0, sticky="w", padx=6, pady=3)
        ttk.Entry(parent, textvariable=var, width=width).grid(row=r, column=1, sticky="we", padx=6, pady=3)
        if browse:
            self._reg(ttk.Button(parent, command=browse), "btn_browse").grid(row=r, column=2, padx=6)

    def _build(self):
        f = ttk.Frame(self.root, padding=10); f.pack(fill="both", expand=True)
        box = self._reg(ttk.LabelFrame(f), "sec_song"); box.pack(fill="x")
        box.columnconfigure(1, weight=1)
        self._row(box, 0, "lbl_song", self.v["mp3"], self.pick_mp3)
        self._row(box, 1, "lbl_cover", self.v["banner"], self.pick_banner)
        info = self._reg(ttk.LabelFrame(f), "sec_info"); info.pack(fill="x", pady=6)
        info.columnconfigure(1, weight=1)
        self._row(info, 0, "lbl_title", self.v["title"]); self._row(info, 1, "lbl_artist", self.v["artist"])
        self._reg(ttk.Label(info, foreground="#555"), "lbl_tested").grid(row=2, column=0, columnspan=3, sticky="w", padx=6)
        opt = self._reg(ttk.LabelFrame(f), "sec_output"); opt.pack(fill="x", pady=6); opt.columnconfigure(1, weight=1)
        self._reg(ttk.Label(opt), "lbl_dtx_folder").grid(row=0, column=0, sticky="w", padx=6, pady=3)
        self.dtx_lbl = ttk.Label(opt, text="", foreground="#1a5fb4")
        self.dtx_lbl.grid(row=0, column=1, sticky="w", padx=6, pady=3)
        self._reg(ttk.Button(opt, command=lambda: self.pick_dtx(False)), "btn_change_dtx").grid(row=0, column=2, padx=6)
        df = ttk.Frame(opt); df.grid(row=1, column=0, columnspan=3, sticky="w", padx=6, pady=2)
        self._reg(ttk.Label(df), "lbl_diffs").pack(side="left")
        for d, var in self.diff_vars.items():
            ttk.Checkbutton(df, text=d.upper(), variable=var).pack(side="left", padx=6)   # game terms stay in English
        mf = ttk.Frame(opt); mf.grid(row=2, column=0, columnspan=3, sticky="w", padx=6, pady=2)
        self._reg(ttk.Checkbutton(mf, variable=self.loud_match), "chk_loud").pack(side="left")
        self.cleanup_work = tk.BooleanVar(value=core.cleanup_work_enabled())   # settings.json, default on
        self._reg(ttk.Checkbutton(mf, variable=self.cleanup_work), "chk_cleanup").pack(side="left", padx=12)
        bf = ttk.Frame(f); bf.pack(fill="x", pady=6)
        self.btn = self._reg(ttk.Button(bf, command=self.start), "btn_generate"); self.btn.pack(side="left")
        self.open_btn = self._reg(ttk.Button(bf, command=self.open_out), "btn_open_folder"); self.open_btn.pack(side="left", padx=8)
        self.status = ttk.Label(bf, text=""); self.status.pack(side="left", padx=10)
        self.bar = ttk.Progressbar(f, maximum=8); self.bar.pack(fill="x")
        self.log = scrolledtext.ScrolledText(f, height=14, state="disabled", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, pady=6)
        self._log(self.t("log_ready") + ("" if HAVE_DND else self.t("log_no_dnd")))

    # -- DTXManiaNX folder
    def _refresh_dtx_label(self):
        if hasattr(self, "dtx_lbl"):
            self.dtx_lbl.config(text=(str(self.dtx[1]) if getattr(self, "dtx", None) else self.t("dtx_not_set")))

    def _ensure_dtx(self):
        if self.dtx:
            try:
                self.dtx = core.detect_dtx(self.dtx[0]); return True
            except core.DTXRootError:
                self.dtx = None
        return self.pick_dtx(True)

    def pick_dtx(self, first):
        if first:
            messagebox.showinfo(APP_NAME, self.t("pick_dtx_info"))
        while True:
            p = filedialog.askdirectory(title=self.t("pick_dtx_title"))
            if not p:
                return False
            try:
                self.dtx = core.save_dtx_root(p)
            except core.DTXRootError as e:
                messagebox.showerror(APP_NAME, i18n.tr_core(self.lang, str(e))); continue
            self._refresh_dtx_label()
            self._log(self.t("log_dtx_set", root=self.dtx[0], files=self.dtx[1]))
            return True

    # -- pickers
    def pick_mp3(self):
        p = filedialog.askopenfilename(filetypes=[(self.t("ft_audio"), "*.mp3 *.wav *.flac *.ogg *.m4a"), (self.t("ft_all"), "*.*")])
        if p: self.set_mp3(p)

    def pick_banner(self):
        p = filedialog.askopenfilename(filetypes=[(self.t("ft_image"), "*.jpg *.jpeg *.png *.bmp *.webp"), (self.t("ft_all"), "*.*")])
        if p: self.v["banner"].set(p)

    def set_mp3(self, p):
        self.v["mp3"].set(p)
        if not self.v["title"].get().strip():
            self.v["title"].set(Path(p).stem)

    def on_drop(self, ev):
        for p in self.root.tk.splitlist(ev.data):
            ext = Path(p).suffix.lower()
            if ext in AUDIO_EXT: self.set_mp3(p)
            elif ext in IMG_EXT: self.v["banner"].set(p)

    # -- run
    def _log(self, s):
        self.log.config(state="normal"); self.log.insert("end", s + "\n"); self.log.see("end"); self.log.config(state="disabled")

    def start(self):
        if self.running: return
        mp3 = self.v["mp3"].get().strip().strip('"')
        if not mp3 or not Path(mp3).exists():
            messagebox.showwarning(APP_NAME, self.t("warn_no_audio")); return
        diffs = [d for d, v in self.diff_vars.items() if v.get()]
        if not diffs:
            messagebox.showwarning(APP_NAME, self.t("warn_no_diff")); return
        if not self._ensure_dtx(): return
        kw = dict(audio=mp3, out_dir=None, title=self.v["title"].get(), artist=self.v["artist"].get(),
                  banner=self.v["banner"].get().strip().strip('"') or None, difficulties=",".join(diffs),
                  loudness_match=self.loud_match.get(), cleanup_work=self.cleanup_work.get())
        self.running = True; self.btn.config(state="disabled"); self.bar["value"] = 0; self._set_status("st_working")
        threading.Thread(target=self._work, args=(kw,), daemon=True).start()

    def _work(self, kw):
        q = self.q
        try:
            with contextlib.redirect_stdout(QWriter(q)), contextlib.redirect_stderr(QWriter(q)):
                r = core.run(log_fn=lambda m: q.put(("log", m)), progress_fn=lambda i, n, t: q.put(("prog", i, t)), **kw)
            q.put(("done", r))
        except (core.NoDrumsError, core.PublicKitError, core.DTXRootError) as e:
            q.put(("err_msg", str(e)))
        except Exception:
            tb = traceback.format_exc()
            try: (APP_DIR / f"{APP_ID}_error.log").write_text(tb, encoding="utf-8")
            except Exception: pass
            q.put(("err", tb))

    def _poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "log": self._log(m[1])
                elif m[0] == "prog":
                    self.bar["value"] = m[1]
                    step = int(m[1]) if isinstance(m[1], (int, float)) else 0
                    if m[2] == "Done":
                        self._set_status("st_done")
                    elif 1 <= step <= 8:
                        self._set_status(f"step_{step}")
                    else:
                        self._set_status(None, m[2])
                elif m[0] == "done":
                    self.running = False; self.btn.config(state="normal"); self.last_result = m[1]
                    self.bar["value"] = 8; self._set_status("st_done")
                    r = m[1]
                    extra = "".join("\n" + i18n.tr_core(self.lang, n) for n in r.get("cache_notes", []))
                    if r.get("nx_running"):
                        extra += "\n\n" + self.t("nx_running")
                    messagebox.showinfo(APP_NAME, self.t("done_msg", dir=r["song_dir"], extra=extra))
                elif m[0] == "err_msg":
                    self.running = False; self.btn.config(state="normal"); self._set_status("st_could_not_finish")
                    msg = i18n.tr_core(self.lang, m[1])
                    self._log(msg); messagebox.showerror(APP_NAME, msg)
                elif m[0] == "err":
                    self.running = False; self.btn.config(state="normal"); self._set_status("st_error")
                    self._log(m[1]); messagebox.showerror(APP_NAME, self.t("err_generic", log=f"{APP_ID}_error.log"))
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def open_out(self):
        p = (self.last_result or {}).get("song_dir") or (str(self.dtx[1]) if self.dtx else str(APP_DIR))
        if os.name == "nt": os.startfile(p)
        else: subprocess.Popen(["xdg-open", p])


def main():
    root = TkinterDnD.Tk() if HAVE_DND else tk.Tk()
    App(root)
    if "--smoke" in sys.argv:
        root.after(800, root.destroy)
    root.mainloop()


if __name__ == "__main__":
    main()
