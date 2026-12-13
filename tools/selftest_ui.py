# -*- coding: utf-8 -*-
"""DTXify self-test for the UI languages, About text and the saved language (no audio processing).

    python tools/selftest_ui.py            # headless checks only
    python tools/selftest_ui.py --gui      # also opens the window (needs a display, e.g. xvfb-run on Linux)
"""
import json, os, re, sys, tempfile
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))
import i18n

fails = []
def check(cond, msg):
    if not cond:
        fails.append(msg)

# 1. every key has all 4 languages, no empty text, same {placeholders}
ph = lambda s: sorted(set(re.findall(r"\{(\w+)\}", s)))
for key, e in i18n.STRINGS.items():
    for lang in i18n.LANG_CODES:
        check(bool(e.get(lang, "").strip()), f"missing {lang} for {key}")
    check(set(e) == set(i18n.LANG_CODES), f"unexpected languages in {key}: {sorted(e)}")
    base = ph(e["en"])
    for lang in i18n.LANG_CODES:
        check(ph(e.get(lang, "")) == base, f"placeholder mismatch {key}/{lang}")
    for lang in ("yue", "zh-Hant", "ja"):
        if key not in ("lbl_song",):
            check(e[lang] != e["en"], f"{key}/{lang} is untranslated")

# 2. every key the GUI uses exists
gui_src = (APP / "gui.py").read_text(encoding="utf-8")
used = set(re.findall(r'(?:self\.t|_reg\([^,]+,|_row\([^,]+,[^,]+,|_set_status\()\s*\(?\s*"(\w+)"', gui_src))
used |= set(re.findall(r'\bt\("(\w+)"', gui_src))
used |= {f"step_{i}" for i in range(1, 9)}
for k in sorted(used):
    check(k in i18n.STRINGS, f"GUI uses unknown key {k}")
print(f"keys: {len(i18n.STRINGS)}, used by GUI: {len(used)}")

# 3. no hard-coded English UI text left in gui.py (text= / messagebox with a literal)
for n, line in enumerate(gui_src.splitlines(), 1):
    if re.search(r'(text|title)\s*=\s*"[A-Za-z]', line) or re.search(r'message(box)?\.\w+\([^)]*,\s*"[A-Za-z]', line):
        fails.append(f"gui.py:{n} hard-coded text: {line.strip()}")

# 4. core messages are translated (real messages produced by autochart_core)
import autochart_core as core
tmp = Path(tempfile.mkdtemp())
msgs = []
for setup in ("missing", "exe_only", "plain"):
    p = tmp / setup
    if setup != "missing":
        p.mkdir()
    if setup == "exe_only":
        (p / "DTXManiaNX.exe").write_bytes(b"")
    try:
        core.detect_dtx(p)
    except core.DTXRootError as e:
        msgs.append(str(e))
nx = tmp / "nx"; nx.mkdir(); (nx / "songlist.db").write_bytes(b"x")
msgs += core.refresh_song_cache(nx)
src = (APP / "autochart_core.py").read_text(encoding="utf-8")
m = re.search(r'raise NoDrumsError\("(.*?)"\s*\n\s*"(.*?)"\)', src)
msgs.append((m.group(1) + m.group(2)).encode().decode("unicode_escape"))
msgs.append("The public drum kit is missing or incomplete (kits/public: bd.wav, cy.wav). Please re-extract the "
            + core.APP_NAME + " package.")
msgs.append(f"Could not find a free song folder name in {tmp}")
for msg in msgs:
    for lang in ("yue", "zh-Hant", "ja"):
        out = i18n.tr_core(lang, msg)
        check(out != msg, f"core message not translated ({lang}): {msg[:60]!r}")
    check(i18n.tr_core("en", msg) == msg, "English core message changed")
print(f"core messages checked: {len(msgs)}")

# 5. language persistence keeps the other settings
sf = tmp / "settings.json"
check(i18n.load_lang(sf) == "en", "default is not English")
sf.write_text(json.dumps({"dtx_root": "D:\\DTXManiaNX"}), encoding="utf-8")
for lang in i18n.LANG_CODES:
    i18n.save_lang(sf, lang)
    check(i18n.load_lang(sf) == lang, f"language {lang} not persisted")
check(json.loads(sf.read_text(encoding="utf-8")).get("dtx_root") == "D:\\DTXManiaNX", "dtx_root lost")
sf.write_text(json.dumps({"language": "xx"}), encoding="utf-8")
check(i18n.load_lang(sf) == "en", "invalid language not ignored")
sf.write_text("{broken", encoding="utf-8")
check(i18n.load_lang(sf) == "en", "broken settings not handled")

# 6. GUI (optional)
if "--gui" in sys.argv:
    core.SETTINGS_FILE = tmp / "gui_settings.json"
    core.SETTINGS_FILE.write_text(json.dumps({"dtx_root": str(tmp / "missing")}), encoding="utf-8")
    sys.argv.append("--smoke")
    import tkinter as tk, gui
    mk = lambda: gui.TkinterDnD.Tk() if gui.HAVE_DND else tk.Tk()
    root = mk(); app = gui.App(root); root.update()
    check(root.title() == "DTXify - automatic DTXmania charts", f"default title {root.title()!r}")
    labels = lambda: [app.menubar.entrycget(i, "label") for i in range(app.menubar.index("end") + 1)]
    check(labels() == ["Language", "Help"], f"menu bar {labels()}")
    for lang in i18n.LANG_CODES:
        app.set_language(lang); root.update()
        lab = labels()
        check(lab == [i18n.tr(lang, "menu_language"), i18n.tr(lang, "menu_help")], f"menu {lang}: {lab}")
        check(app.btn.cget("text") == i18n.tr(lang, "btn_generate"), f"button not updated for {lang}")
        about = app.about_text()
        check(i18n.DTXMANIA_CREDIT in about, f"credit missing ({lang})")
        check("Inspired by DTXMania \u00a9 2000 FROM / Kenji Yamazaki. Not affiliated with or endorsed by the DTXMania project." in about, "credit not verbatim")
        check("DTXify@outlook.com" in about and gui.VERSION in about, f"about fields ({lang})")
        check(len(about.splitlines()) <= 12, f"About too long ({lang})")
        w = app.show_about(); root.update()
        check(w.winfo_exists(), "about window"); w.destroy()
        check(json.loads(core.SETTINGS_FILE.read_text(encoding="utf-8"))["language"] == lang, "not saved")
        check(json.loads(core.SETTINGS_FILE.read_text(encoding="utf-8"))["dtx_root"] == str(tmp / "missing"), "dtx_root lost (gui)")
        print(f"--- About [{lang}] ---\n{about}\n")
    app.set_language("ja"); root.destroy()
    root2 = mk(); app2 = gui.App(root2); root2.update()
    check(app2.lang == "ja" and app2.btn.cget("text") == i18n.tr("ja", "btn_generate"), "language not restored on restart")
    check(app2.licenses_path().name in ("LICENSES", "THIRD_PARTY_LICENSES.txt", "NOTICE.txt"), "licences path")
    root2.destroy()
    print("GUI checks done")

print("FAIL:\n  " + "\n  ".join(fails) if fails else "ALL CHECKS PASSED")
sys.exit(1 if fails else 0)
