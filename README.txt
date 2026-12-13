DTXify for DTXmania   (version 1.0.0)
=========================
Inspired by DTXMania © 2000 FROM / Kenji Yamazaki. Not affiliated with or endorsed by the DTXMania project.
Contact: DTXify@outlook.com
Drop in one mp3 and get DTXmania charts automatically (BASIC / ADVANCED / EXTREME / MASTER).
All processing happens on your own computer. It is a portable build: nothing to install, and it
works fully offline (Python, all libraries and all models are bundled).

[SYSTEM REQUIREMENTS]
- Windows 10/11 64-bit; 8 GB RAM or more recommended; about 4 GB of free disk space
- No Python needed (a private copy of Python is included in the "python" folder)

[GETTING STARTED]
1. Extract the zip to a fixed location, e.g. D:\DTXify (keep the path short, avoid special
   characters, and do not put it in Program Files).
   Tip: if Windows blocks the zip, right-click the zip file -> Properties -> tick "Unblock",
   then extract it. Do not run it from inside the zip.
2. Double-click DTXify.exe (the icon launcher). That is all; there is no installer.
   If Windows or your antivirus blocks the .exe, use DTXify.bat instead (it does the same).
   DTXify-debug.bat opens a console window that shows error messages.
   The first start is a little slow (Windows scans the files; the numeric libraries compile
   their caches).
3. To play the charts you need DTXManiaNX, the free DTXMania player. Official download page
   (get the newest release):
   https://github.com/limyz/DTXmaniaNX/releases

[HOW TO USE]
0. First start only: the app asks you to choose your DTXManiaNX folder. Choose the folder that
   contains DTXManiaNX*.exe (or DTXManiaGR.exe) and the DTXFiles folder; you can also choose
   the DTXFiles folder itself. The app remembers it (settings.json next to the app). To change
   it later, press "Change DTXMania folder".
1. Drag an mp3 into the window (or press "Browse..."). A cover image can also be dragged in
   (optional).
2. Fill in the title and artist (any language; tested: English / 中文 / 日本語).
   - Charts are written as UTF-8 (with BOM), which DTXManiaNX reads natively, so titles and
     artists are kept exactly as typed. SET.def is UTF-16 LE with BOM. DTXify supports
     DTXManiaNX only.
3. Tick the difficulties you want and press "Generate".
   Interface language: menu "Language" (left of "Help"): 廣東話 / 繁體中文 / English / 日本語. The default is
   English and your choice is remembered (settings.json). Help > About shows the short licence notes; its
   "Licenses" button opens the LICENSES folder (full texts in English).
4. The log area at the bottom shows the progress. A 3-4 minute song usually takes about
   2-6 minutes (depending on the CPU); the first run is a little slower.
5. When it is finished, the song folder is already inside your DTXManiaNX DTXFiles folder; there
   is no zip and nothing to move by hand. If a song folder with the same name already exists, the
   new one gets " (2)", " (3)", ... appended; existing songs are never overwritten or deleted.
   The app also renames DTXManiaNX's song-list cache (songlist.db and songs.db, in the DTXManiaNX
   folder) to *.bak so that DTXManiaNX rebuilds its song list on the next start. If DTXManiaNX is
   running, close it and start it again.
   Command line: python autochart_core.py song.mp3 --dtx-root "<DTXManiaNX folder>"
   (-o <folder> still writes to a folder of your choice, the old way, and makes a zip.)

[OUTPUT CONTENTS]
SET.def (UTF-16 LE), bscfull.dtx, advfull.dtx, extfull.dtx, mstrfull.dtx (UTF-8 with BOM),
bgm.ogg (drumless backing track, used by all difficulties), pre.ogg (about 18 seconds preview,
taken from the loudest / climax section), banner.jpg/png (if a cover image was chosen), and the
public drum kit sound files:
hh.wav (X, closed hi-hat), hho.wav (S, open hi-hat), bd.wav (Space, bass drum),
tt.wav (V/F, high tom), lt.wav (B/G, mid tom), ft.wav (N/H, low tom), cy.wav (M/J, cymbal),
sd_pub.wav (C/D, snare).
Every .dtx has #PREVIEW and #PREIMAGE, and the author (#COMMENT) field is always DTXify.

[DRUM SOUNDS]
- This edition always uses the bundled public drum kit (kits/public). There is no kit selection.
  C/D uses kits/public/sd_pub.wav (a CC0 TR-808 snare plus a low body and a metallic wire tail
  synthesised by DTXify). All drum sounds are ready-made .wav files; nothing is
  synthesised at run time.
- If the public kit files are missing, DTXify stops with an error message instead of using
  other drum sounds. Re-extract the package to restore them.

[HOW THE DIFFICULTIES ARE THINNED]
MASTER = the full automatic chart; EXTREME is thinned according to ratios measured on the
official Zankyo Sanka Full chart; ADVANCED / BASIC keep the backbone and pulse on fixed beat
positions (see below). DLEVEL is calculated from the note density per bar.
- Drum sounds per difficulty: ALL difficulties, MASTER included, use the drumless backing track
  bgm.ogg, so only the notes in that difficulty's chart are heard; removed drum hits are never
  mixed back into the backing track, so easier difficulties have fewer drum sounds.
  "Match loudness to the original song": on by default.
- Difficulty design: BASIC = kick on 1+3, snare on 2+4, hi-hat on 1+3, crash on the first beat
  of each bar, no toms; ADVANCED = quarter-note kick / snare / hi-hat / cymbal + tom fills;
  EXTREME = keeps most notes; MASTER = everything. Every difficulty keeps the kick/snare
  backbone plus the hi-hat pulse.
- At the same instant (within 30 ms) at most 2 hands + 2 feet (hands = hi-hat / open hi-hat /
  snare / the three toms / cymbal, feet = bass drum; there is no left foot pedal at present).
  When there are more, notes are removed in this priority order: snare > cymbal > toms >
  open hi-hat > closed hi-hat. This applies to all difficulties (including MASTER), and removed
  notes are never mixed into the backing track. The numbers are recorded in chart_meta.json
  under "limiter".
- Songs without drums do not crash the program: sections without drums are still charted; if the
  whole song has no drums, a message is shown.

[KNOWN LIMITATIONS]
- The charts already separate closed/open hi-hat (X/S) and the three toms (V/F, B/G, N/H);
  detection can still make mistakes, so toms and cymbals may need fixing in an editor.
- Fixed 16th-note quantisation; triplets and shuffle are pulled to the nearest grid position.
- For songs with tempo changes / no click track, the BPM and alignment may need manual adjustment.
- The first generation takes longer; regenerating the same song later uses the cache
  (_work folder) and is fast.
- After adding charts, refresh DTXManiaNX's song list so it re-reads the (cached) titles.

[TROUBLESHOOTING]
- The window does not open: double-click DTXify-debug.bat to see the error message; errors are
  also written to DTXify_error.log.
- Antivirus / SmartScreen blocks the .bat: choose "Run anyway", or add this folder to the allow
  list.
- Missing-DLL / "VCRUNTIME140" errors: install the Microsoft Visual C++ 2015-2022 x64
  redistributable (free) and start again.
- If the folder is on a read-only location, move it somewhere writable (it writes a small
  numeric cache and an error log next to the program).

[LICENCE NOTE]
- DTXify's own code is under the MIT License (LICENSE.txt). The MIT License covers only DTXify's own code, not
  the model weights or the other bundled components, which keep their own licences.
- This package is for NON-COMMERCIAL use only: the ADTOF model weights are CC BY-NC-SA 4.0 (non-commercial +
  share-alike) and the Demucs model weights are, according to their author, provided for scientific
  (research) purposes only.
- Music copyright. DTXify does not include or distribute any music.
  Users are responsible for ensuring they have the necessary rights and permissions to process any audio they
  convert. Users are also responsible for how they use or share the generated charts.
  Charts generated by DTXify are derived from the input audio. All underlying music copyrights remain with
  their respective rights holders.
  For copyright complaints, please contact DTXify@outlook.com.
- All bundled components (Python, libraries, FFmpeg, models) and their licences are listed in LICENSES\ ;
  see also NOTICE.txt and LICENSE.txt.
- Inspired by DTXMania © 2000 FROM / Kenji Yamazaki. Not affiliated with or endorsed by the DTXMania project.
