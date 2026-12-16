# Clipper Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mengubah video YouTube/lokal (hingga 2 jam) menjadi 3–5 clip vertikal ber-subtitle siap TikTok, dikelola lima agent, dijalankan di banyak mesin dari satu zip.

**Architecture:** Paket Python `clipper` berisi tahap deterministik (fetch, sinyal, skor, transkrip, subtitle, render, review) yang dipanggil lewat CLI `python -m clipper <perintah>`. Lima agent Claude Code (`.claude/agents/*.md`: manager, momen, tampilan, reviewer, upload) memegang penilaian dan koordinasi. Semua tahap membaca/menulis artefak JSON di `work/<run_id>/`.

**Tech Stack:** Python 3.12, pytest, PyYAML, faster-whisper, OpenCV (Haar face), ffmpeg/ffprobe, yt-dlp, LightGBM (tahap lanjut), PowerShell untuk install/zip.

**Spec:** `docs/superpowers/specs/2026-12-16-clipper-agent-design.md`

## Global Constraints
- Di dalam video hanya subtitle; hook/judul/caption/hashtag hanya di `post.txt`.
- Bobot awal: Chat 0.30, Komentar 0.15, Replay 0.15, Audio 0.10, Konten 0.30. Sinyal yang tidak ada → bobot dibagi ulang.
- Jendela sinyal 10 detik; clip mulai 20–45 detik sebelum puncak; durasi clip 20–60 detik; N default 5.
- Subtitle: 2–4 kata per tampilan, maksimal 2 baris, zona aman (tidak menempel bawah/kanan).
- α blend model: mulai 1, turun bertahap, minimum 0,3.
- Manager: retry maksimal 2; putaran Reviewer→perbaikan maksimal 2; hanya parameter operasional yang diubah otomatis.
- Tidak ada publish otomatis; Upload berhenti sebelum tombol Post.
- `.env`, `machine.yaml`, video, hasil render tidak pernah masuk repo/zip.
- RAM target 7,6 GB; tanpa GPU; Windows + PowerShell; path bisa mengandung spasi dan `:`.
- Setiap task selesai → `git commit` lalu `git push` (permintaan pengguna). Akhiri pesan commit dengan `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus
- Video tanpa chat/komentar/heatmap (podcast biasa): hasil tetap keluar, bobot dibagi ulang, tidak crash. → Task 5
- Video 2 jam dengan ratusan ribu pesan chat: sinyal dihitung streaming, tidak memuat/menyalin berlebihan, cepat. → Task 4
- Transkrip kosong, musik, atau diam panjang: mengembalikan lebih sedikit dari N clip (bahkan nol) tanpa error. → Task 5
- Koreksi Claude/pengguna mengubah jumlah kata: timing tetap menaik, tidak ada kata hilang atau tumpang tindih. → Task 7
- Path Windows berspasi dan berkolon (`D:\...`) pada filter subtitle ffmpeg. → Task 9

## File Structure
```
clipper/__init__.py  types.py  config.py  run.py  fetch.py  signals.py  scoring.py  ranker.py
clipper/transcribe.py  subtitles.py  crop.py  render.py  reviewer.py  post.py  upload.py  manager.py  bench.py  __main__.py
config/scoring.yaml  style.yaml  glossary.txt  machine.example.yaml
.claude/agents/manager.md momen.md tampilan.md reviewer.md upload.md
scripts/install.ps1  update.ps1  build-zip.ps1
tests/ (satu berkas per modul) + tests/fixtures/
requirements.txt  pyproject.toml
```

---

## Urutan Eksekusi (berlaku; nomor task tidak berubah)
Tujuan: clip jadi secepat mungkin, dan kecepatan serta kualitas subtitle terbukti lebih awal.

1. **Irisan pertama, clip dari file lokal dengan waktu mulai/akhir manual:** Task 1 → 7 → 8 → 9. Setelah Task 9: render satu clip nyata, ukur waktu per tahap di komputer ini, dan tunjukkan subtitle ke pengguna sebelum lanjut.
2. **Pemilihan momen otomatis:** Task 2 → 3 → 4 → 5.
3. **Alur utuh:** Task 6 → 10 → 12 (`run-local` end-to-end).
4. **Pengelola, antrian, dan distribusi:** Task 11 → 16 → 13 → 14.
5. **Penyempurna:** Task 15.

Tiap task tetap diakhiri commit dan push. Task 7/8/9 saling bebas setelah Task 1, jadi cocok dikerjakan paralel bila pengguna memilih subagent-driven.

### Task 1: Kerangka proyek, tipe, dan konfigurasi

**Files:** Create `pyproject.toml`, `requirements.txt`, `clipper/__init__.py`, `clipper/types.py`, `clipper/config.py`, `config/scoring.yaml`, `config/style.yaml`, `config/glossary.txt`, `config/machine.example.yaml`, `tests/test_config.py`

**Interfaces:**
- Produces (`types.py`, dataclass frozen): `Word(text:str,start:float,end:float)`, `Segment(text:str,start:float,end:float)`, `ChatMsg(t:float,author:str,text:str)`, `Comment(text:str,likes:int)`, `Candidate(start:float,end:float,score:float,signals:dict[str,float],reason:str)`.
- Produces (`config.py`): `Scoring(weights:dict[str,float], window_s:int, lookback_min:int, lookback_max:int, clip_min:int, clip_max:int, top_n:int)`, `Style(font:str,size:int,primary:str,highlight:str,outline:int,bottom_margin_pct:float,right_margin_pct:float)`, `Machine(whisper_model:str,encoder:str,parallel:int,clips:int,budgets:dict[str,float])`; `load_scoring(path)->Scoring`, `load_style(path)->Style`, `load_machine(path)->Machine`, `load_glossary(path)->dict[str,str]` (baris `salah=benar`).

- [ ] **Step 1: Write failing tests** in `tests/test_config.py`: `test_scoring_weights_sum_to_one` (`abs(sum(load_scoring("config/scoring.yaml").weights.values())-1)<1e-9`, nilai 0.30/0.15/0.15/0.10/0.30), `test_machine_example_loads` (`encoder in {"h264_qsv","libx264"}`), `test_glossary_parses_pairs`.
- [ ] **Step 2:** `pytest tests/test_config.py -v` → FAIL (modul belum ada).
- [ ] **Step 3:** Implement tipe, loader YAML (PyYAML), dan keempat berkas config dengan nilai dari Global Constraints. Style default: font tebal, outline 4, `bottom_margin_pct: 0.22`, `right_margin_pct: 0.15`. `machine.example.yaml`: `whisper_model: small, encoder: libx264, parallel: 1, clips: 5`, budgets per tahap dalam detik (fetch 60, score 120, download 120, transcribe 300, render 180).
- [ ] **Step 4:** `pytest tests/test_config.py -v` → PASS.
- [ ] **Step 5:** `git add -A && git commit -m "feat: kerangka proyek dan konfigurasi" && git push`

### Task 2: Direktori run dan pengukur tahap

**Files:** Create `clipper/run.py`, `tests/test_run.py`

**Interfaces:** Consumes `Machine`. Produces `Run.create(root:Path, source:str)->Run` (membuat `work/<id>/`, menulis `run.json` berisi `source`), `Run.dir:Path`, `Run.stage(name:str)` (context manager; mencatat durasi dan status `ok|error` ke `run.json`), `Run.timings()->dict[str,float]`.

- [ ] **Step 1:** Tes `test_stage_records_duration`, `test_stage_records_error_and_reraises`, `test_run_json_survives_reload`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** commit `feat: run dir dan timing` + push.

### Task 3: Fetch dan parser sumber data

**Files:** Create `clipper/fetch.py`, `tests/test_fetch.py`, `tests/fixtures/{chat.jsonl,info.json,sample.vtt}`

**Interfaces:** Produces:
`parse_live_chat(path:Path)->Iterator[ChatMsg]` (generator, baris `replayChatItemAction`, `videoOffsetTimeMsec`→detik),
`parse_comments(info:dict)->list[Comment]`, `extract_timestamps(text:str)->list[float]` ("12:34"→754.0, "1:02:03"→3723.0),
`parse_heatmap(info:dict)->list[tuple[float,float,float]]` (start,end,value; `[]` jika tidak ada),
`parse_vtt(path:Path)->list[Segment]` (buang tag, gabung baris duplikat bergulir),
`fetch_metadata(url:str,out:Path)->Path` dan `download_section(url:str,start:float,end:float,out:Path)->Path` (membungkus `yt-dlp`; tanpa tes unit, diuji manual).

- [ ] **Step 1:** Tes dengan fixture: `test_extract_timestamps_variants` (termasuk teks tanpa timestamp → `[]`), `test_parse_live_chat_offsets`, `test_parse_vtt_dedupes_rolling_lines`, `test_parse_heatmap_missing_returns_empty`.
- [ ] **Step 2–4:** FAIL → implement → PASS. Chat dibaca per baris (generator) agar hemat memori.
- [ ] **Step 5:** commit `feat: fetch dan parser sumber` + push.

### Task 4: Sinyal per jendela

**Files:** Create `clipper/signals.py`, `tests/test_signals.py`

**Interfaces:** Consumes tipe Task 1/3. Produces `rank_normalize(values:list[float])->list[float]` (0–1, seri sama→semua 0), `chat_signal(msgs:Iterable[ChatMsg],duration:float,window_s:int)->list[float]|None` (z-score lonjakan robust median/MAD, bobot rasio chatter unik dan kata reaksi dari daftar di `config/scoring.yaml: reaction_words`; `None` bila tak ada pesan), `comment_signal(comments:list[Comment],duration,window_s)->list[float]|None`, `replay_signal(heatmap,duration,window_s)->list[float]|None`, `parse_ebur128(text:str)->list[tuple[float,float]]`, `audio_signal(media:Path,duration:float,window_s:int)->list[float]` (ffmpeg `ebur128`).

- [ ] **Step 1:** Tes: `test_chat_spike_ranks_highest` (200 pesan di jendela 5 vs 1 pesan/jendela lain → indeks 5 = 1.0), `test_chat_spam_single_author_scores_lower_than_many_authors`, `test_no_chat_returns_none`, `test_comment_timestamps_cluster`, `test_signals_2h_video_scales` (700.000 pesan sintetis, 7200 detik selesai < 5 detik), `test_parse_ebur128_sample`.
- [ ] **Step 2–4:** FAIL → implement (hitung per jendela dengan satu lintasan, `numpy`) → PASS.
- [ ] **Step 5:** commit `feat: sinyal chat/komentar/replay/audio` + push.

### Task 5: Skor dan pemilihan kandidat

**Files:** Create `clipper/scoring.py`, `tests/test_scoring.py`

**Interfaces:** Consumes `Scoring`, `Segment`, sinyal Task 4. Produces `combine(signals:dict[str,list[float]|None],weights:dict[str,float])->list[float]` (buang sinyal `None`, bagi ulang bobot; semua `None` → list nol), `snap_to_sentence(t:float,segments:list[Segment],direction:Literal["start","end"])->float`, `package_multiplier(duration:float,hook:float)->float`, `pick_candidates(scores:list[float],segments:list[Segment],cfg:Scoring,top_n:int,hook:list[float]|None=None)->list[Candidate]` (cari puncak, mulai = puncak − lookback, snap ke batas kalimat, durasi dijepit 20–60 s, tanpa tumpang tindih, urut skor turun). `load_content_scores(path:Path,n:int)->list[float]|None` (membaca `content.json` hasil agent Momen).

- [ ] **Step 1:** Tes: `test_combine_renormalizes_missing_signal` (tanpa chat → bobot lain berjumlah 1), `test_combine_all_missing_is_zero_not_crash` (Review Focus 1), `test_pick_candidates_snaps_to_sentence_boundaries`, `test_pick_candidates_enforces_duration_bounds`, `test_pick_candidates_non_overlapping`, `test_silence_returns_fewer_clips` (skor nol/segmen kosong → `[]`, tanpa error), `test_package_multiplier_prefers_strong_hook`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** commit `feat: skor dan pemilihan kandidat` + push.

### Task 6: Teks postingan dan agent Momen

**Files:** Create `clipper/post.py`, `.claude/agents/momen.md`, `tests/test_post.py`

**Interfaces:** Produces `PostText(hook:str,title:str,caption:str,hashtags:list[str])`, `write_post(path:Path,post:PostText)`, `read_post(path:Path)->PostText` (format `post.txt` kunci: nilai, hashtag dipisah spasi).

- [ ] **Step 1:** Tes `test_post_roundtrip_unicode_and_newlines`, `test_post_not_in_video_pipeline` (modul `render`/`subtitles` tidak meng-import `post`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 3b:** Tulis `.claude/agents/momen.md`: peran, memanggil `python -m clipper fetch` lalu `score`, menilai jendela (hook, berdiri sendiri, pay-off, emosi) ke `content.json`, menulis `post.txt` per clip; larangan memasukkan teks ke video.
- [ ] **Step 5:** commit `feat: post.txt dan agent momen` + push.

### Task 7: Transkrip, glosarium, dan penyelarasan koreksi

**Files:** Create `clipper/transcribe.py`, `tests/test_transcribe.py`

**Interfaces:** Produces `transcribe_clip(media:Path,model:str,language:str|None=None)->list[Word]` (faster-whisper, `word_timestamps=True`, int8 CPU), `apply_glossary(text:str,glossary:dict[str,str])->str` (ganti per kata utuh, tak peka huruf besar), `align_corrected(words:list[Word],corrected:str)->list[Word]` (difflib pada token; kata baru mewarisi waktu interpolasi; hasil selalu `start` menaik dan `end>=start`).

- [ ] **Step 1:** Tes: `test_apply_glossary_whole_words_only`, `test_align_corrected_same_count_keeps_timing`, `test_align_corrected_word_count_mismatch` (kata ditambah/dihapus → tidak ada kata asli yang hilang tanpa diganti, timing monoton, tidak tumpang tindih), `test_align_corrected_empty_text_returns_empty`.
- [ ] **Step 2–4:** FAIL → implement → PASS (`transcribe_clip` hanya diuji manual dengan klip pendek).
- [ ] **Step 5:** commit `feat: transkrip dan koreksi terselaraskan` + push.

### Task 8: Subtitle (ASS)

**Files:** Create `clipper/subtitles.py`, `tests/test_subtitles.py`

**Interfaces:** Produces `chunk_words(words:list[Word],min_words:int=2,max_words:int=4,pause_s:float=0.4)->list[list[Word]]` (putus di tanda baca/jeda, bukan di tengah frasa), `build_ass(chunks:list[list[Word]],style:Style,width:int=1080,height:int=1920)->str` (sorot kata aktif dengan override warna per kata; `MarginV=round(height*bottom_margin_pct)`, `MarginR=round(width*right_margin_pct)`; maksimal 2 baris), `subtitle_sheet(words:list[Word])->str` (teks polos untuk disunting pengguna).

- [ ] **Step 1:** Tes: `test_chunk_words_limits_2_to_4`, `test_chunk_breaks_on_pause`, `test_ass_margins_match_safe_zone`, `test_ass_highlights_each_word_in_time`, `test_ass_never_exceeds_two_lines`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** commit `feat: subtitle ASS per kata` + push.

### Task 9: Crop vertikal dan render

**Files:** Create `clipper/crop.py`, `clipper/render.py`, `tests/test_render.py`

**Interfaces:** Produces `face_x_path(video:Path,start:float,end:float,every_s:float=0.5)->list[tuple[float,float]]` (t, pusat-x ternormalisasi 0–1 via Haar OpenCV; tanpa wajah → 0.5), `smooth_path(path,window:int=5)->list[tuple[float,float]]` (median bergerak), `ffmpeg_filter_path(p:Path)->str` (escape `\`→`/` dan `:`→`\:` serta kutip untuk filter `ass=`), `pick_encoder(machine:Machine)->str`, `build_ffmpeg_cmd(src:Path,ass:Path,out:Path,start:float,end:float,crop_x:list[tuple[float,float]],encoder:str)->list[str]`, `render_clip(...)->Path`.

- [ ] **Step 1:** Tes: `test_ffmpeg_filter_path_windows_space_colon` (`D:\My Dir\a.ass` → string yang dipakai ffmpeg sungguhan tanpa error), `test_pick_encoder_falls_back_to_libx264`, `test_smooth_path_removes_jump_outlier`, `test_render_smoke_generated_clip` (buat 3 detik video `lavfi testsrc` + ASS kecil di folder berspasi, render, `ffprobe` → 1080x1920, durasi ±0,2 s).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** commit `feat: crop vertikal dan render` + push.

### Task 10: Reviewer

**Files:** Create `clipper/reviewer.py`, `.claude/agents/reviewer.md`, `tests/test_reviewer.py`

**Interfaces:** Produces `Issue(code:str,message:str,fatal:bool)`, `ClipMeta(start,end,starts_on_sentence:bool,ends_on_sentence:bool,chunks:list[list[Word]],style:Style,silence_ratio:float)`, `check_clip(meta:ClipMeta)->list[Issue]` (kode: `DURATION`, `CUT_MID_SENTENCE`, `SUB_TOO_LONG`, `SUB_OUT_OF_SAFE_ZONE`, `TOO_MUCH_SILENCE`), `silence_ratio(media:Path)->float` (ffmpeg `silencedetect`).

- [ ] **Step 1:** Tes satu per kode, plus `test_clean_clip_has_no_issues`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 3b:** `reviewer.md`: jalankan `check_clip` lewat CLI, lihat 3 frame (awal/tengah/akhir) untuk wajah dan keterbacaan subtitle, menilai kekuatan 3 detik pertama, menampilkan `subtitle.txt` untuk disunting, mengembalikan clip bermasalah ke Tampilan (maks 2 putaran).
- [ ] **Step 5:** commit `feat: reviewer` + push.

### Task 11: Manager

**Files:** Create `clipper/manager.py`, `.claude/agents/manager.md`, `tests/test_manager.py`

**Interfaces:** Consumes `Run`, `Machine`. Produces `run_stage(run:Run,name:str,fn:Callable[[Machine],T],machine:Machine,retries:int=2)->T` (coba ulang dengan `adjust` bila gagal), `adjust(machine:Machine,stage:str,overrun:float)->Machine` (aturan: transkrip lambat → turun `medium→small`; render lambat → `encoder=h264_qsv` bila belum, `parallel` tidak naik di atas 2; `clips` tidak di bawah 3), `write_report(run:Run,path:Path)`, `propose(change:str,path:Path)` (menulis ke `proposals/`, tidak mengubah kode/prompt).

- [ ] **Step 1:** Tes: `test_retry_stops_after_two_retries`, `test_adjust_downgrades_whisper_on_overrun`, `test_adjust_never_below_min_clips`, `test_report_lists_timings_and_failures`, `test_propose_does_not_modify_existing_files`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 3b:** `manager.md`: urutan tahap, anggaran, kapan memanggil agent lain, batas wewenang (hanya parameter operasional; usulan lain ke `proposals/`).
- [ ] **Step 5:** commit `feat: manager` + push.

### Task 12: CLI dan agent Tampilan

**Files:** Create `clipper/__main__.py`, `.claude/agents/tampilan.md`, `tests/test_cli.py`, `tests/test_agents.py`

**Interfaces:** CLI `python -m clipper` dengan subperintah `fetch`, `score`, `transcribe`, `render`, `review`, `export`, `report`, `bench`, dan `run-local <file>` (seluruh alur tanpa jaringan untuk file lokal).

- [ ] **Step 1:** Tes: `test_cli_lists_all_subcommands`, `test_run_local_end_to_end` (video sintetis 70 detik dengan suara tone + transkrip palsu lewat fixture → menghasilkan ≥1 `clip.mp4` + `post.txt` dan tidak ada `.env` dibuat), `test_agent_files_have_frontmatter_and_only_reference_existing_subcommands` (semua `.claude/agents/*.md`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 3b:** `tampilan.md`: transkrip clip terpilih, koreksi teks dengan `glossary.txt` dan konteks, `align_corrected`, `build_ass`, render; hanya subtitle di video.
- [ ] **Step 5:** commit `feat: cli dan agent tampilan` + push.

### Task 13: Ekspor dan agent Upload

**Files:** Create `clipper/upload.py`, `.claude/agents/upload.md`, `tests/test_upload.py`

**Interfaces:** Produces `export_ready(clip:Path,post:PostText,ready_dir:Path)->Path` (membuat `ready/<nama>/{clip.mp4,post.txt}`, tidak menimpa, nama unik).

- [ ] **Step 1:** Tes: `test_export_ready_creates_folder_with_both_files`, `test_export_ready_never_overwrites`, `test_upload_agent_stops_before_post` (isi `upload.md` memuat kalimat "berhenti sebelum tombol Post" dan melarang mengetik password serta melewati CAPTCHA).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 3b:** `upload.md`: buka TikTok Studio di Chrome pengguna, pilih file, isi caption/hashtag dari `post.txt`, berhenti dan minta pengguna menekan Post atau menyimpan draft.
- [ ] **Step 5:** commit `feat: ekspor ready dan agent upload` + push.

### Task 14: Instalasi, pembaruan, zip, dan bench

**Files:** Create `clipper/bench.py`, `scripts/install.ps1`, `scripts/update.ps1`, `scripts/build-zip.ps1`, `tests/test_bench.py`, `tests/test_build_zip.py`

**Interfaces:** Produces `pick_settings(cpu_threads:int,ram_gb:float,has_qsv:bool)->Machine`, `write_machine(path:Path,machine:Machine)`; `build-zip.ps1 -Out <zip>`; `install.ps1` (winget ffmpeg, venv, `pip install -r requirements.txt`, membuat `.env` kosong, `python -m clipper bench` → `machine.yaml`); `update.ps1` (ambil rilis terbaru, tidak menyentuh `.env`, `machine.yaml`, `work/`, `ready/`).

- [ ] **Step 1:** Tes: `test_pick_settings_low_ram_uses_small_and_parallel_1` (8 thread, 7.6 GB → `whisper_model=="small"`, `parallel==1`), `test_pick_settings_uses_qsv_when_available`, `test_build_zip_excludes_secrets_and_data` (zip berisi `scripts/install.ps1`, tidak berisi `.env`, `machine.yaml`, `*.mp4`, `work/`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** commit `feat: install, update, zip, bench` + push. Lalu `gh release create v0.1.0 dist/clipper-agent.zip` hanya setelah pengguna menyetujui.

### Task 15: Penggabung model (blend)

**Files:** Create `clipper/ranker.py`, `tests/test_ranker.py`

**Interfaces:** Produces `alpha(n_labeled:int)->float` (`max(0.3, 1 - 0.007*n_labeled)`), `blend(formula:list[float],model:list[float]|None,n_labeled:int)->list[float]` (rata-rata berbobot pada skor ternormalisasi peringkat; `model is None` → rumus saja). Pelatihan LightGBM (LambdaRank, validasi per episode, SHAP) ditunda sampai ada ≥50 clip berlabel — rencana terpisah.

- [ ] **Step 1:** Tes: `test_alpha_starts_at_one_and_floors_at_point_three` (0→1.0, 100→0.3, 1000→0.3), `test_blend_without_model_equals_formula_ranking`, `test_blend_keeps_length`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5:** commit `feat: blend rumus dan model` + push.

### Task 16: Pemecahan per jam dan antrian (permintaan pengguna)

**Files:** Create `clipper/queue.py`, `tests/test_queue.py`

**Interfaces:** Consumes `Candidate`. Produces:
`split_chunks(duration:float,chunk_s:int=3600,overlap_s:int=120)->list[tuple[float,float]]` (tiap potongan melebar `overlap_s` ke potongan berikutnya kecuali yang terakhir; sisa < 600 detik digabung ke potongan sebelumnya),
`Job(id:str,source:str,start:float,end:float)`,
`enqueue(queue_dir:Path,source:str,duration:float,only:list[int]|None=None)->list[Job]` (menulis `pending/<id>.json`; `only` memilih nomor potongan 1-based agar mesin lain bisa menangani potongan berbeda),
`claim(queue_dir:Path,worker:str)->Job|None` (rename atomik `pending→running`; dua pekerja tidak pernah mendapat job yang sama),
`finish(queue_dir:Path,job:Job,ok:bool)` (pindah ke `done/` atau `failed/`),
`merge_candidates(per_chunk:list[list[Candidate]],top_n:int)->list[Candidate]` (buang yang tumpang tindih di area overlap, simpan skor tertinggi, urut skor turun).

- [ ] **Step 1:** Tes: `test_split_chunks_2h` (7200 → `[(0,3720),(3600,7200)]`), `test_split_short_video_single_chunk` (1800 → `[(0,1800)]`), `test_split_tiny_tail_merged` (3800 → `[(0,3800)]`), `test_claim_is_exclusive_under_threads` (20 job, 4 thread → tiap job terklaim tepat sekali), `test_finish_moves_job_file`, `test_enqueue_only_selected_chunks`, `test_merge_candidates_drops_overlap_keeps_best`.
- [ ] **Step 2–4:** FAIL → implement (klaim lewat `os.replace` pada berkas job) → PASS.
- [ ] **Step 5:** commit `feat: pemecahan per jam dan antrian` + push.
- Catatan: antrian bersifat lokal per mesin (konsisten dengan `inbox/` per mesin di desain). Subperintah CLI `enqueue` dan `work` ditambahkan di Task 12; metadata (chat, komentar, caption) diambil sekali per video lalu diiris menurut waktu tiap job.

### Task 17: Layout split game+facecam dan deteksi wajah cepat (hasil uji URL nyata)

**Files:** Modify `clipper/crop.py`, `clipper/render.py`, `clipper/subtitles.py`, `clipper/config.py`, `config/style.yaml`; Test `tests/test_render.py`, `tests/test_subtitles.py`, `tests/test_config.py`, `tests/test_crop.py`

**Interfaces:** Produces:
`Layout(mode:str,game_pct:float,cam_zoom:float)` + `load_layout(path:Path)->Layout` (kunci `layout:` di `style.yaml`; `mode` ∈ `split|follow_face`),
`sample_gray_frames(video:Path,start:float,end:float,every_s:float=1.0,width:int=640)->list[np.ndarray]` (satu proses ffmpeg, bukan seek per sampel),
`face_boxes(video,start,end,every_s=1.0)->list[tuple[float,float,float,float]|None]` (cx,cy,w,h ternormalisasi, wajah terbesar),
`face_box_median(video,start,end,every_s=1.0)->tuple[float,float,float,float]|None`; `face_x_path` dibangun ulang di atas `face_boxes`,
`split_geometry(src_w:int,src_h:int,face:tuple[float,float,float,float],layout:Layout,out_w:int=1080,out_h:int=1920)->dict` (kunci `game_crop`,`cam_crop` berisi `(x,y,w,h)` piksel genap dan dalam batas frame; `game_h`,`cam_h`; kotak kamera memuat pusat wajah),
`resolve_layout(mode:str,face:tuple|None)->str` (`split` tanpa wajah → `follow_face`),
`build_split_cmd(src,ass,out,start,end,geometry:dict,encoder)->list[str]` (filter_complex: crop game + crop kamera → `vstack` → `ass`),
`build_ass(...,margin_v:int|None=None)` (margin_v menimpa margin bawah agar teks duduk di atas sambungan game/kamera: `out_h - game_h + 24`... teks berakhir 24 px di atas sambungan).

- [ ] **Step 1:** Tes: `test_load_layout_defaults`, `test_split_geometry_contains_face_and_stays_in_frame` (1920x1080, wajah di (0.88,0.80) → cam_crop 540x480, di dalam frame, memuat pusat wajah; game_crop 1214x1080 tengah), `test_split_geometry_face_at_corner_is_clamped`, `test_resolve_layout_falls_back_without_face`, `test_face_boxes_normalizes_and_picks_largest` (detektor di-monkeypatch), `test_face_box_median_ignores_misses`, `test_build_split_cmd_has_vstack_and_ass`, `test_ass_margin_v_override`.
- [ ] **Step 2–4:** FAIL → implement → PASS; ukur `face_boxes` pada klip nyata (target < 10 detik untuk 59 detik).
- [ ] **Step 5:** render ulang clip nyata dengan layout split dan uji `h264_qsv`; commit `feat: layout split dan deteksi wajah cepat` + push.

### Task 18: Umpan balik visual pengguna (wajah di atas, subtitle per frasa, HD, kata salah)

**Files:** Modify `clipper/config.py`, `clipper/render.py`, `clipper/subtitles.py`, `clipper/transcribe.py`, `config/style.yaml`, `config/glossary.txt`; Create `clipper/terms.py`; Test `tests/test_layout.py`, `tests/test_subtitles.py`, `tests/test_terms.py`, `tests/test_transcribe.py`

**Interfaces:** Produces:
`Layout.cam_position: str = "top"` (`top|bottom`); `split_geometry(...)["seam_y"]`, `["cam_top"]`;
`split_subtitle_margin(geometry, below_px=110)` = `out_h - seam_y - below_px` (teks menumpang di sambungan, tidak menutupi wajah);
`Style.subtitle_mode = "phrase"`, `Style.max_words = 6`, `Style.max_chars = 30`;
`chunk_phrases(words, max_words, max_chars, pause_s=0.5)`; `build_ass_phrases(phrases, style, width, height, margin_v=None, margin_lr=60, keywords=())` (satu Dialogue per frasa, animasi pop, sorotan hanya pada angka/uang/`keywords`, font mengecil bila baris > 16 huruf);
`mine_terms(title, description, tags, chat_texts, glossary, max_terms=30) -> list[str]`; `window_caption(segments, start, end) -> str` (tanpa `[musik]`);
`transcribe_clip(media, model, language=None, hotwords=None)`.

- HD: `crf 18`, `unsharp` setelah scale pada panel yang diperbesar (kamera, dan crop 9:16 podcast), panel game cukup tajam ringan. File di `ready/` adalah render asli, bukan hasil kompres ulang.
- Kata salah: uji nyata (model small, klip 58,7 dtk) — `hotwords` memperbaiki "necessary"/"NMAX" dan memunculkan kembali "jujur sih"; `initial_prompt` menimbulkan salah baru; "heif" untuk "have" tetap salah di semua opsi → hanya bisa diperbaiki oleh koreksi berbasis arti (agent Tampilan, Task 12: teks whisper + `window_caption` + `mine_terms` → teks benar → `align_corrected`) dan `config/glossary.txt`.
- [ ] Tes dulu (RED), implementasi (GREEN), render klip nyata dan lihat frame-nya, commit + push per bagian.

---

## Self-Review
- **Cakupan spec:** lima agent → Task 6/10/11/12/13; sinyal & rumus → 4, 5; blend/model → 15 (pelatihan sengaja ditunda sesuai spec fase 3); subtitle → 7, 8; crop/render → 9; Reviewer & daftar teks → 8, 10; Upload semi-otomatis & `ready/` → 13; distribusi, zip, bench → 14; `post.txt` terpisah dari video → 6.
- **Konsistensi tipe:** `Word`, `Segment`, `Machine`, `Style`, `Scoring`, `PostText`, `Candidate` didefinisikan di Task 1/6 dan dipakai dengan nama sama di Task 2–15.
- **Review Focus:** tiap baris punya tes di task yang disebut.
- **Proporsi:** hanya tanda tangan, nama tes, dan nilai spec; tanpa badan fungsi.
