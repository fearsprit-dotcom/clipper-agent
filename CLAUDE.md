# Clipper Agent

Membuat clip TikTok dari video panjang (live game, podcast). Balas pengguna dalam bahasa Indonesia, ringkas.

- Desain: `docs/superpowers/specs/2026-12-16-clipper-agent-design.md`
- Rencana: `docs/superpowers/plans/2026-12-16-clipper-agent.md`

## Aturan dari pengguna

- Commit dan push setiap kali satu bagian selesai. Jalankan semua tes dulu; jangan push bila ada yang gagal.
- Di dalam video hanya ada subtitle. Hook, judul, caption, dan hashtag masuk ke `post.txt`.
- Live game: wajah di atas, game di bawah. Subtitle per frasa, bukan per kata. Hasil harus HD; jangan kompres ulang.
- Upload TikTok lewat Chrome berhenti sebelum tombol Post; pengguna yang menekan.
- Minta izin sebelum mengunduh video atau model, dan sebelum membuat release.
- Target: video 1 jam selesai 5-10 menit, kualitas tetap bagus.

## Status (16 Des 2026), branch `feat/irisan-pertama`

Selesai: Task 1-5, 7-9, 17, 18, penampil web, dan sebagian Task 12 (CLI `serve`, `prep`, `render`; agent Tampilan).

Belum:
- Task 6 agent Momen dan `post.txt`
- Task 10 Reviewer
- Sisa Task 12: CLI `fetch`, `score`, `review`, `export`, `report`, `bench`, `run-local`, `enqueue`, `work`
- Task 11 Manager, 16 antrian per jam, 13 Upload, 14 installer zip, 15 LightGBM
- Kecepatan: di PC i3-13100, satu clip 59 detik butuh prep 76 dtk + render 120 dtk, di luar unduhan
- Skor: penalti untuk lonjakan chat sapaan di awal dan akhir live

Temuan: hotwords whisper membantu, `initial_prompt` merusak; QuickSync 61 dtk vs libx264 89 dtk tapi file lebih besar; `opencv<5` dan `av<17` wajib.

## Menyiapkan komputer baru (Windows)

Butuh Git, Python 3.12, ffmpeg, dan yt-dlp di PATH.

```powershell
git clone -b feat/irisan-pertama https://github.com/fearsprit-dotcom/clipper-agent
cd clipper-agent
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Pengaturan per komputer: salin `config/machine.example.yaml` menjadi `machine.yaml` di folder utama.
Folder `work/`, `ready/`, dan `demo/` (video) tidak ikut ke GitHub. Model whisper small terunduh saat transkripsi pertama.
