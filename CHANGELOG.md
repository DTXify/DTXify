# Changelog

All notable changes to DTXify are listed here.

## [1.0.2] - 2026-12-24

### Fixed
- **Backing track (bgm.ogg) made quiet songs too quiet.** Before writing bgm.ogg, DTXify matched the loudness of a simulated mix (accompaniment + public drum sounds) to the original song, but applied the resulting gain only to the accompaniment. Because the public drum sounds are loud, songs with a quiet original (for example anime songs at about -19 to -22 LUFS) had their accompaniment, and the vocals in it, turned down by about 8 to 11 dB, so the vocals were hard to hear.

### Changed
- The accompaniment gain is never negative any more: the accompaniment is never turned down.
- If the accompaniment is quieter than **-14 LUFS**, it is raised towards -14 LUFS. The boost is capped so that the true peak stays at or below **-1 dBTP**, and is never more than +12 dB. A look-ahead limiter is used only if the ceiling would still be exceeded.
- If, after that boost, the public drum sounds are louder relative to the accompaniment than the original drums were relative to the original accompaniment (allowing 6 dB for the punchy public kit), the drum sounds are lowered through the `#VOLUMExx` values in the .dtx files. The relative levels between drum sounds are kept, and the kit wav files are unchanged. The accompaniment is not changed again.
- The song preview **pre.ogg** now uses the same gain as bgm.ogg.
- Songs whose accompaniment is already at or above -14 LUFS keep their level (previously they could be turned down slightly).
- chart_meta.json records the new values (`lufs_bgm_before`, `boost_db`, `limited_by`, `drum_trim_db`, `drum_volumes`, `pre_gain_db`).
- Version shown in Help > About, README.txt and NOTICE.txt is now 1.0.2.

### Added
- **Temporary files are cleaned up after a song is generated.** When a song has finished successfully and its output files are written (and installed into DTXFiles or zipped), DTXify deletes that song's own subfolder inside `_work`. Only that subfolder is deleted: the resolved path must be inside the resolved `_work` folder, and `_work` itself, `_work/staging`, other songs' folders, folders outside `_work` and `settings.json` are never touched. If generation fails or stops with an error, the folder is kept so the problem can be checked, and its cached analysis is reused on the next try. If the folder cannot be deleted (for example a locked file), one log line is written and generation still finishes normally.
- New setting `cleanup_work_after_success` in settings.json (default **on**; a missing key means on), with a checkbox "Delete temporary files of a song after it is generated" in the main window.

Songs created with earlier versions are not changed; chart the song again to get the loudness fix.

## [1.0.1] - 2026-12-13

### Changed
- Updated the music copyright wording in README.md, README.txt, NOTICE.txt and the About box (i18n.py, all four languages).
- README.md: added a note about disk space used by the `_work` folder (commit 7c3afa3).
- README.md: added the Ko-fi support link and later the Ko-fi button (commits 7c3afa3 and 8ec01ea); added `.github/FUNDING.yml` with the Ko-fi account.

## [1.0.0] - 2026-12-13

- First public release.
