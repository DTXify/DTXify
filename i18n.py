# -*- coding: utf-8 -*-
"""User-interface strings of DTXify in 4 languages, and the saved language choice.

Languages: en (English, the default), yue (Hong Kong Cantonese, written colloquial),
zh-Hant (standard written Traditional Chinese), ja (Japanese).
The choice is stored as "language" in settings.json next to the app (same file as the DTXManiaNX folder).
Generated text such as the processing log from autochart_core stays in English.
"""
import json, re

DEFAULT_LANG = "en"
# menu order: (code, name shown in the Language menu, always in its own script)
LANGUAGES = (("yue", "廣東話"), ("zh-Hant", "繁體中文"), ("en", "English"), ("ja", "日本語"))
LANG_CODES = tuple(c for c, _ in LANGUAGES)

# This line is shown verbatim (in English) in every language.
DTXMANIA_CREDIT = ("Inspired by DTXMania \u00a9 2000 FROM / Kenji Yamazaki. "
                   "Not affiliated with or endorsed by the DTXMania project.")

STRINGS = {
    "window_title": {
     "en": "{app} - automatic DTXmania charts",
     "yue": "{app} - 自動整 DTXmania 鼓譜",
     "zh-Hant": "{app} - 自動產生 DTXmania 鼓譜",
     "ja": "{app} - DTXmania 譜面自動作成"
    },
    "menu_language": {
     "en": "Language",
     "yue": "語言 (Language)",
     "zh-Hant": "語言 (Language)",
     "ja": "言語 (Language)"
    },
    "menu_help": {
     "en": "Help",
     "yue": "幫助",
     "zh-Hant": "說明",
     "ja": "ヘルプ"
    },
    "menu_about": {
     "en": "About {app}",
     "yue": "關於 {app}",
     "zh-Hant": "關於 {app}",
     "ja": "{app} について"
    },
    "sec_song": {
     "en": "1. Choose a song (you can drag an mp3 into this window)",
     "yue": "1. 揀首歌（可以直接將 mp3 拖入呢個視窗）",
     "zh-Hant": "1. 選擇歌曲（可將 mp3 直接拖曳到此視窗）",
     "ja": "1. 曲を選ぶ（mp3 をこのウィンドウにドラッグできます）"
    },
    "lbl_song": {
     "en": "Song (mp3)",
     "yue": "歌曲 (mp3)",
     "zh-Hant": "歌曲 (mp3)",
     "ja": "曲 (mp3)"
    },
    "lbl_cover": {
     "en": "Cover image (optional)",
     "yue": "封面圖（可以唔揀）",
     "zh-Hant": "封面圖片（選填）",
     "ja": "カバー画像（任意）"
    },
    "btn_browse": {
     "en": "Browse...",
     "yue": "揀檔案…",
     "zh-Hant": "瀏覽…",
     "ja": "参照…"
    },
    "sec_info": {
     "en": "2. Title and artist (any language)",
     "yue": "2. 歌名同歌手（咩語言都得）",
     "zh-Hant": "2. 歌名與歌手（任何語言皆可）",
     "ja": "2. 曲名とアーティスト（どの言語でも可）"
    },
    "lbl_title": {
     "en": "Title",
     "yue": "歌名",
     "zh-Hant": "歌名",
     "ja": "曲名"
    },
    "lbl_artist": {
     "en": "Artist",
     "yue": "歌手",
     "zh-Hant": "歌手",
     "ja": "アーティスト"
    },
    "lbl_tested": {
     "en": "Tested: English / 中文 / 日本語",
     "yue": "試過：English / 中文 / 日本語",
     "zh-Hant": "已測試：English / 中文 / 日本語",
     "ja": "動作確認済み：English / 中文 / 日本語"
    },
    "sec_output": {
     "en": "3. Output",
     "yue": "3. 輸出",
     "zh-Hant": "3. 輸出",
     "ja": "3. 出力"
    },
    "lbl_dtx_folder": {
     "en": "DTXManiaNX folder",
     "yue": "DTXManiaNX 資料夾",
     "zh-Hant": "DTXManiaNX 資料夾",
     "ja": "DTXManiaNX フォルダー"
    },
    "btn_change_dtx": {
     "en": "Change DTXMania folder",
     "yue": "轉 DTXMania 資料夾",
     "zh-Hant": "變更 DTXMania 資料夾",
     "ja": "DTXMania フォルダーを変更"
    },
    "lbl_diffs": {
     "en": "Difficulties:",
     "yue": "難度：",
     "zh-Hant": "難度：",
     "ja": "難易度："
    },
    "chk_cleanup": {
     "en": "Delete temporary files of a song after it is generated",
     "yue": "生成完成後刪除該首歌嘅暫存檔",
     "zh-Hant": "生成完成後刪除該首歌的暫存檔",
     "ja": "生成が完了した曲の一時ファイルを削除する"
    },
    "chk_loud": {
     "en": "Match loudness to the original song",
     "yue": "音量跟返原曲",
     "zh-Hant": "音量與原曲一致",
     "ja": "音量を原曲に合わせる"
    },
    "btn_generate": {
     "en": "▶ Generate",
     "yue": "▶ 開始整",
     "zh-Hant": "▶ 產生",
     "ja": "▶ 作成"
    },
    "btn_open_folder": {
     "en": "Open song folder",
     "yue": "打開歌曲資料夾",
     "zh-Hant": "開啟歌曲資料夾",
     "ja": "曲フォルダーを開く"
    },
    "st_ready": {
     "en": "Ready",
     "yue": "準備好",
     "zh-Hant": "就緒",
     "ja": "準備完了"
    },
    "st_working": {
     "en": "Working...",
     "yue": "整緊…",
     "zh-Hant": "處理中…",
     "ja": "処理中…"
    },
    "st_done": {
     "en": "Done",
     "yue": "搞掂",
     "zh-Hant": "完成",
     "ja": "完了"
    },
    "st_could_not_finish": {
     "en": "Could not finish",
     "yue": "整唔到",
     "zh-Hant": "未能完成",
     "ja": "完了できませんでした"
    },
    "st_error": {
     "en": "Error",
     "yue": "出錯",
     "zh-Hant": "錯誤",
     "ja": "エラー"
    },
    "log_ready": {
     "en": "Ready. Choose an mp3 -> fill in title / artist -> press 'Generate'. The first run is slower.",
     "yue": "準備好。揀 mp3 → 填歌名／歌手 → 撳「開始整」。第一次會慢啲。",
     "zh-Hant": "就緒。選擇 mp3 → 填寫歌名／歌手 → 按「產生」。第一次執行會較慢。",
     "ja": "準備完了。mp3 を選ぶ → 曲名／アーティストを入力 → 「作成」を押してください。初回は時間がかかります。"
    },
    "log_no_dnd": {
     "en": " (Drag-and-drop is not available; use the Browse button.)",
     "yue": "（拖放用唔到，請撳「揀檔案…」。）",
     "zh-Hant": "（無法使用拖放，請按「瀏覽…」。）",
     "ja": "（ドラッグ＆ドロップは使えません。「参照…」を使ってください。）"
    },
    "log_language": {
     "en": "Language: English",
     "yue": "語言：廣東話",
     "zh-Hant": "語言：繁體中文",
     "ja": "言語：日本語"
    },
    "dtx_not_set": {
     "en": "(not set - click 'Change DTXMania folder')",
     "yue": "（未設定，撳「轉 DTXMania 資料夾」）",
     "zh-Hant": "（尚未設定，請按「變更 DTXMania 資料夾」）",
     "ja": "（未設定 －「DTXMania フォルダーを変更」を押してください）"
    },
    "pick_dtx_info": {
     "en": "Please choose your DTXManiaNX folder.\n\nIt is the folder that contains DTXManiaNX*.exe (or DTXManiaGR.exe) and the DTXFiles folder. You can also choose the DTXFiles folder itself.\n\nFinished songs are copied straight into DTXFiles.",
     "yue": "請揀你嘅 DTXManiaNX 資料夾。\n\n即係入面有 DTXManiaNX*.exe（或者 DTXManiaGR.exe）同 DTXFiles 資料夾嗰個。直接揀 DTXFiles 資料夾都得。\n\n整好嘅歌會直接抄入 DTXFiles。",
     "zh-Hant": "請選擇你的 DTXManiaNX 資料夾。\n\n即包含 DTXManiaNX*.exe（或 DTXManiaGR.exe）及 DTXFiles 資料夾的資料夾。亦可直接選擇 DTXFiles 資料夾。\n\n完成的歌曲會直接複製到 DTXFiles。",
     "ja": "DTXManiaNX のフォルダーを選んでください。\n\nDTXManiaNX*.exe（または DTXManiaGR.exe）と DTXFiles フォルダーが入っているフォルダーです。DTXFiles フォルダー自体を選んでもかまいません。\n\n完成した曲は DTXFiles に直接コピーされます。"
    },
    "pick_dtx_title": {
     "en": "Choose your DTXManiaNX folder (or its DTXFiles folder)",
     "yue": "揀 DTXManiaNX 資料夾（或者佢入面嘅 DTXFiles）",
     "zh-Hant": "選擇 DTXManiaNX 資料夾（或其中的 DTXFiles 資料夾）",
     "ja": "DTXManiaNX フォルダー（またはその中の DTXFiles フォルダー）を選択"
    },
    "log_dtx_set": {
     "en": "DTXManiaNX folder: {root}  ->  songs go into {files}",
     "yue": "DTXManiaNX 資料夾：{root}  →  歌會放入 {files}",
     "zh-Hant": "DTXManiaNX 資料夾：{root}  →  歌曲會放到 {files}",
     "ja": "DTXManiaNX フォルダー：{root}  →  曲の保存先 {files}"
    },
    "ft_audio": {
     "en": "Audio",
     "yue": "音訊",
     "zh-Hant": "音訊",
     "ja": "音声"
    },
    "ft_image": {
     "en": "Image",
     "yue": "圖片",
     "zh-Hant": "圖片",
     "ja": "画像"
    },
    "ft_all": {
     "en": "All files",
     "yue": "所有檔案",
     "zh-Hant": "所有檔案",
     "ja": "すべてのファイル"
    },
    "warn_no_audio": {
     "en": "Please choose an existing audio file first.",
     "yue": "請先揀一個存在嘅音訊檔。",
     "zh-Hant": "請先選擇一個存在的音訊檔案。",
     "ja": "まず、存在する音声ファイルを選んでください。"
    },
    "warn_no_diff": {
     "en": "Please select at least one difficulty.",
     "yue": "請至少揀一個難度。",
     "zh-Hant": "請至少選擇一個難度。",
     "ja": "難易度を 1 つ以上選んでください。"
    },
    "done_msg": {
     "en": "Done! The song is installed in DTXManiaNX.\n\nSong folder:\n{dir}\n{extra}\n\nStart DTXManiaNX to play it.",
     "yue": "搞掂！首歌已經裝入 DTXManiaNX。\n\n歌曲資料夾：\n{dir}\n{extra}\n\n開 DTXManiaNX 就玩得。",
     "zh-Hant": "完成！歌曲已安裝到 DTXManiaNX。\n\n歌曲資料夾：\n{dir}\n{extra}\n\n啟動 DTXManiaNX 即可遊玩。",
     "ja": "完了しました！曲は DTXManiaNX にインストールされました。\n\n曲フォルダー：\n{dir}\n{extra}\n\nDTXManiaNX を起動して遊んでください。"
    },
    "nx_running": {
     "en": "DTXManiaNX is running: please close and restart it so the new song appears.",
     "yue": "DTXManiaNX 開緊：請閂咗佢再開過，新歌先會出現。",
     "zh-Hant": "DTXManiaNX 正在執行：請關閉後重新啟動，新歌曲才會出現。",
     "ja": "DTXManiaNX が起動中です。新しい曲を表示するには、いったん終了して再起動してください。"
    },
    "err_generic": {
     "en": "An error occurred. See the log below ({log}).",
     "yue": "出咗錯。睇下面嘅記錄（{log}）。",
     "zh-Hant": "發生錯誤。請查看下方的記錄（{log}）。",
     "ja": "エラーが発生しました。下のログ（{log}）を確認してください。"
    },
    "step_1": {
     "en": "1/8 Separating drums and accompaniment (Demucs, slowest step; the first run takes a few minutes)...",
     "yue": "1/8 分離鼓聲同伴奏（Demucs，最慢嘅一步；第一次要幾分鐘）…",
     "zh-Hant": "1/8 分離鼓聲與伴奏（Demucs，最慢的步驟；首次需時數分鐘）…",
     "ja": "1/8 ドラムと伴奏を分離中（Demucs、最も時間のかかる工程。初回は数分かかります）…"
    },
    "step_2": {
     "en": "2/8 Normalising the drum-track loudness...",
     "yue": "2/8 統一鼓軌音量…",
     "zh-Hant": "2/8 標準化鼓聲音軌音量…",
     "ja": "2/8 ドラムトラックの音量を正規化中…"
    },
    "step_3": {
     "en": "3/8 Detecting drum hits (ADTOF)...",
     "yue": "3/8 偵測打鼓位（ADTOF）…",
     "zh-Hant": "3/8 偵測鼓擊（ADTOF）…",
     "ja": "3/8 ドラムの打音を検出中（ADTOF）…"
    },
    "step_4": {
     "en": "4/8 Detecting beats and BPM (beat_this)...",
     "yue": "4/8 搵拍子同 BPM（beat_this）…",
     "zh-Hant": "4/8 偵測拍子與 BPM（beat_this）…",
     "ja": "4/8 拍と BPM を検出中（beat_this）…"
    },
    "step_5": {
     "en": "5/8 Computing the tempo map and quantising notes...",
     "yue": "5/8 計速度表同對齊音符…",
     "zh-Hant": "5/8 計算速度表並量化音符…",
     "ja": "5/8 テンポマップを計算し、ノーツをクオンタイズ中…"
    },
    "step_6": {
     "en": "6/8 Writing the backing track bgm.ogg, preview pre.ogg and cover image...",
     "yue": "6/8 寫伴奏 bgm.ogg、試聽 pre.ogg 同封面圖…",
     "zh-Hant": "6/8 寫入伴奏 bgm.ogg、試聽 pre.ogg 及封面圖片…",
     "ja": "6/8 伴奏 bgm.ogg、プレビュー pre.ogg、カバー画像を書き出し中…"
    },
    "step_7": {
     "en": "7/8 Writing the .dtx files and SET.def...",
     "yue": "7/8 寫 .dtx 檔同 SET.def…",
     "zh-Hant": "7/8 寫入 .dtx 檔案及 SET.def…",
     "ja": "7/8 .dtx ファイルと SET.def を書き出し中…"
    },
    "step_8": {
     "en": "8/8 Copying the song into DTXManiaNX's DTXFiles folder...",
     "yue": "8/8 將首歌抄入 DTXManiaNX 嘅 DTXFiles 資料夾…",
     "zh-Hant": "8/8 將歌曲複製到 DTXManiaNX 的 DTXFiles 資料夾…",
     "ja": "8/8 曲を DTXManiaNX の DTXFiles フォルダーにコピー中…"
    },
    "err_dtx_missing": {
     "en": "The folder does not exist:\n{p}",
     "yue": "個資料夾唔存在：\n{p}",
     "zh-Hant": "資料夾不存在：\n{p}",
     "ja": "フォルダーが存在しません：\n{p}"
    },
    "err_dtx_no_files": {
     "en": "A DTXManiaNX program was found here, but there is no DTXFiles folder inside:\n{p}\nPlease choose the DTXManiaNX folder that contains the DTXFiles folder.",
     "yue": "呢度搵到 DTXManiaNX 程式，但入面冇 DTXFiles 資料夾：\n{p}\n請揀有 DTXFiles 資料夾嘅 DTXManiaNX 資料夾。",
     "zh-Hant": "此處有 DTXManiaNX 程式，但裡面沒有 DTXFiles 資料夾：\n{p}\n請選擇包含 DTXFiles 資料夾的 DTXManiaNX 資料夾。",
     "ja": "ここには DTXManiaNX のプログラムがありますが、DTXFiles フォルダーがありません：\n{p}\nDTXFiles フォルダーを含む DTXManiaNX フォルダーを選んでください。"
    },
    "err_dtx_not_nx": {
     "en": "This does not look like a DTXManiaNX folder:\n{p}\nPlease choose the DTXManiaNX folder (it contains DTXManiaNX*.exe / DTXManiaGR.exe and a DTXFiles folder), or choose the DTXFiles folder itself.",
     "yue": "呢個好似唔係 DTXManiaNX 資料夾：\n{p}\n請揀 DTXManiaNX 資料夾（入面有 DTXManiaNX*.exe／DTXManiaGR.exe 同 DTXFiles 資料夾），或者直接揀 DTXFiles 資料夾。",
     "zh-Hant": "這看來不是 DTXManiaNX 資料夾：\n{p}\n請選擇 DTXManiaNX 資料夾（內含 DTXManiaNX*.exe／DTXManiaGR.exe 及 DTXFiles 資料夾），或直接選擇 DTXFiles 資料夾。",
     "ja": "DTXManiaNX のフォルダーではないようです：\n{p}\nDTXManiaNX フォルダー（DTXManiaNX*.exe／DTXManiaGR.exe と DTXFiles フォルダーを含む）を選ぶか、DTXFiles フォルダー自体を選んでください。"
    },
    "err_no_free_name": {
     "en": "Could not find a free song folder name in {d}",
     "yue": "喺 {d} 搵唔到可以用嘅歌曲資料夾名。",
     "zh-Hant": "在 {d} 中找不到可用的歌曲資料夾名稱。",
     "ja": "{d} に使える曲フォルダー名が見つかりません。"
    },
    "err_kit_missing": {
     "en": "The public drum kit is missing or incomplete (kits/public: {files}). Please re-extract the {app} package.",
     "yue": "公開鼓組唔齊或者唔見咗（kits/public：{files}）。請重新解壓 {app}。",
     "zh-Hant": "公開鼓組遺失或不完整（kits/public：{files}）。請重新解壓 {app}。",
     "ja": "公開ドラムキットが見つからないか不完全です（kits/public：{files}）。{app} を展開し直してください。"
    },
    "err_no_drums": {
     "en": "No drum hits were detected in this song (no kick, snare, hi-hat, toms or cymbals), so no drum chart can be made.\nIt may be a vocal-only or instrument-only song, or the drums may be too quiet. Please try another song with clearly audible drums.",
     "yue": "呢首歌偵測唔到任何鼓聲（冇大鼓、小鼓、Hi-hat、通鼓或者鈸），所以整唔到鼓譜。\n可能係淨人聲或者淨樂器嘅歌，又或者鼓聲太細。請試吓另一首鼓聲清楚嘅歌。",
     "zh-Hant": "此歌曲未偵測到任何鼓擊（沒有大鼓、小鼓、Hi-hat、通鼓或鈸），因此無法製作鼓譜。\n可能是純人聲或純樂器歌曲，或鼓聲太小。請改用鼓聲清晰的歌曲。",
     "ja": "この曲ではドラムの打音が検出されませんでした（バスドラム、スネア、ハイハット、タム、シンバルなし）。そのためドラム譜面を作れません。\nボーカルのみ・楽器のみの曲か、ドラムが小さすぎる可能性があります。ドラムがはっきり聞こえる別の曲で試してください。"
    },
    "note_renamed": {
     "en": "Renamed {name} -> {bak} (DTXManiaNX will rebuild its song list on the next start)",
     "yue": "已將 {name} 改名做 {bak}（DTXManiaNX 下次開會重整歌單）",
     "zh-Hant": "已將 {name} 改名為 {bak}（DTXManiaNX 下次啟動時會重建歌曲清單）",
     "ja": "{name} を {bak} に名前変更しました（次回起動時に DTXManiaNX が曲リストを再構築します）"
    },
    "note_rename_failed": {
     "en": "Could not rename {name} ({err}). Close DTXManiaNX and rename/delete it manually so the new song appears.",
     "yue": "改唔到 {name} 個名（{err}）。請閂咗 DTXManiaNX，再自己改名或者刪咗佢，新歌先會出現。",
     "zh-Hant": "無法將 {name} 改名（{err}）。請關閉 DTXManiaNX，再手動改名或刪除該檔案，新歌曲才會出現。",
     "ja": "{name} の名前を変更できませんでした（{err}）。DTXManiaNX を終了し、手動で名前変更または削除すると新しい曲が表示されます。"
    },
    "about_version": {
     "en": "Version {v}",
     "yue": "版本 {v}",
     "zh-Hant": "版本 {v}",
     "ja": "バージョン {v}"
    },
    "about_contact": {
     "en": "Contact: {e}",
     "yue": "聯絡：{e}",
     "zh-Hant": "聯絡方式：{e}",
     "ja": "連絡先：{e}"
    },
    "about_license": {
     "en": "MIT License: covers only {app}'s own code.",
     "yue": "MIT 授權：只涵蓋 {app} 自己嘅程式碼。",
     "zh-Hant": "MIT 授權：僅涵蓋 {app} 本身的程式碼。",
     "ja": "MIT ライセンス：対象は {app} 独自のコードのみです。"
    },
    "about_disclaimer": {
     "en": "{app} does not include or distribute any music. You are responsible for having the necessary rights and permissions to process any audio you convert, and for how you use or share the generated charts. Charts generated by {app} are derived from the input audio; all underlying music copyrights remain with their respective rights holders.",
     "yue": "{app} 唔包含亦唔派發任何音樂。你要自行確保自己有所需嘅權利同許可，先處理任何轉換嘅音訊；點樣使用或者分享生成出嚟嘅譜，亦由你自己負責。{app} 生成嘅譜係由輸入音訊衍生出嚟，所有相關音樂版權仍然屬於各自嘅權利人。",
     "zh-Hant": "{app} 不包含也不發佈任何音樂。您須自行確保擁有處理任何所轉換音訊的必要權利及許可；如何使用或分享所生成的譜，亦由您自行負責。{app} 生成的譜衍生自輸入音訊，所有相關音樂版權仍屬各自的權利持有人所有。",
     "ja": "{app} は音楽を一切同梱・配布していません。変換する音声を処理するために必要な権利と許可を得ていること、および生成された譜面の使用・共有方法については、ユーザーご自身の責任となります。{app} が生成する譜面は入力音声から派生したものであり、元の音楽の著作権はすべてそれぞれの権利者に帰属します。"
    },
    "about_models": {
     "en": "The bundled AI models (ADTOF, Demucs) are for non-commercial use only.",
     "yue": "隨附嘅 AI 模型（ADTOF、Demucs）只限非商業用途。",
     "zh-Hant": "隨附的 AI 模型（ADTOF、Demucs）僅限非商業用途。",
     "ja": "同梱の AI モデル（ADTOF、Demucs）は非商用目的に限られます。"
    },
    "btn_licenses": {
     "en": "Licenses",
     "yue": "授權條款",
     "zh-Hant": "授權條款",
     "ja": "ライセンス"
    },
    "btn_close": {
     "en": "Close",
     "yue": "關閉",
     "zh-Hant": "關閉",
     "ja": "閉じる"
    },
    "err_open_licenses": {
     "en": "Could not open the licences folder:\n{p}",
     "yue": "打唔開授權條款資料夾：\n{p}",
     "zh-Hant": "無法開啟授權條款資料夾：\n{p}",
     "ja": "ライセンスフォルダーを開けませんでした：\n{p}"
    }
}

def tr(lang, key, **kw):
    """Translated string; falls back to English, then to the key itself."""
    entry = STRINGS.get(key)
    if entry is None:
        return key
    s = entry.get(lang) or entry.get(DEFAULT_LANG) or key
    try:
        return s.format(**kw) if kw else s
    except (KeyError, IndexError, ValueError):
        return s


def load_lang(settings_file):
    try:
        v = json.loads(settings_file.read_text(encoding="utf-8-sig")).get("language")
    except Exception:
        v = None
    return v if v in LANG_CODES else DEFAULT_LANG


def save_lang(settings_file, lang):
    """Store the language in settings.json, keeping every other setting (e.g. dtx_root)."""
    if lang not in LANG_CODES:
        lang = DEFAULT_LANG
    try:
        s = json.loads(settings_file.read_text(encoding="utf-8-sig"))
        if not isinstance(s, dict):
            s = {}
    except Exception:
        s = {}
    s["language"] = lang
    settings_file.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


# English messages raised / returned by autochart_core -> (regex, key)
_CORE_PATTERNS = [
    (r"The folder does not exist:\n(?P<p>.*)", "err_dtx_missing"),
    (r"A DTXManiaNX program was found here, but there is no DTXFiles folder inside:\n(?P<p>.*?)\nPlease choose .*", "err_dtx_no_files"),
    (r"This does not look like a DTXManiaNX folder:\n(?P<p>.*?)\nPlease choose .*", "err_dtx_not_nx"),
    (r"Could not find a free song folder name in (?P<d>.*)", "err_no_free_name"),
    (r"The public drum kit is missing or incomplete \(kits/public: (?P<files>.*)\)\. Please re-extract the (?P<app>.+) package\.", "err_kit_missing"),
    (r"No drum hits were detected in this song.*", "err_no_drums"),
    (r"Renamed (?P<name>\S+) -> (?P<bak>\S+) \(DTXManiaNX will rebuild its song list on the next start\)", "note_renamed"),
    (r"Could not rename (?P<name>\S+) \((?P<err>.*)\)\. Close DTXManiaNX and rename/delete it manually so the new song appears\.", "note_rename_failed"),
]
_CORE_RE = [(re.compile(p, re.S), k) for p, k in _CORE_PATTERNS]


def tr_core(lang, msg):
    """Translate a known user-facing English message from autochart_core; unknown text is returned unchanged."""
    if lang == DEFAULT_LANG or not msg:
        return msg
    for rx, key in _CORE_RE:
        m = rx.fullmatch(msg.strip())
        if m:
            return tr(lang, key, **m.groupdict())
    return msg
