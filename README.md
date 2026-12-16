# Clipper Agent

Membuat clip TikTok vertikal dari video panjang (live game, podcast) dengan bantuan agent Claude Code. Masih dalam pengembangan; status terbaru ada di [CLAUDE.md](CLAUDE.md).

## Pasang di komputer baru (Windows)

1. Pasang Git, Python 3.12, ffmpeg, dan yt-dlp. Pastikan semuanya bisa dipanggil dari PowerShell:

   ```powershell
   git --version; py -3.12 --version; ffmpeg -version; yt-dlp --version
   ```

2. Ambil kodenya. Repo ini privat, jadi Git akan meminta login GitHub.

   ```powershell
   git clone -b feat/irisan-pertama https://github.com/fearsprit-dotcom/clipper-agent
   cd clipper-agent
   ```

3. Pasang kebutuhan Python:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

4. Buat pengaturan untuk komputer ini, lalu sesuaikan isinya bila perlu:

   ```powershell
   Copy-Item config\machine.example.yaml machine.yaml
   ```

5. Pastikan semuanya jalan. Semua tes harus lulus (satu tes memang dilewati):

   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q
   ```

## Lanjut mengerjakan dengan Claude

Buka folder `clipper-agent` di Claude Code, lalu tulis "lanjutkan". Claude membaca `CLAUDE.md` untuk tahu aturan dan sisa pekerjaan.

## Berpindah komputer

Sebelum mulai:

```powershell
git pull
```

Sebelum pindah, pastikan semuanya sudah di-push. `git status` harus menampilkan "up to date" dan "nothing to commit":

```powershell
git status
```

## Melihat hasil clip

```powershell
.\.venv\Scripts\python.exe -m clipper serve
```

Buka `http://localhost:8765`. Halaman ini hanya bisa dibuka dari komputer yang sama.

## Membuat tampilan clip

Potongan video, caption, dan `info.json` harus sudah ada. Pengambilan otomatis dari URL belum tersedia sebagai perintah.

```powershell
.\.venv\Scripts\python.exe -m clipper prep --video potongan.mp4 --meta folder-metadata --start 3486.3 --duration 58.7 --dir work\clip1
```

Periksa dan sunting `work\clip1\corrected.txt`, lalu:

```powershell
.\.venv\Scripts\python.exe -m clipper render --dir work\clip1
```

- Tambahkan `--trim-bottom 40` bila taskbar Windows terlihat di video sumber.
- Bila koreksi ditolak, ada kata atau angka yang tidak terdengar di sumber. Perbaiki teksnya, atau izinkan dengan `--allow "kata"` kalau kamu yakin benar.

## Pengaturan

| File | Isi |
|---|---|
| `config/style.yaml` | Subtitle, posisi wajah, dan zoom |
| `config/glossary.txt` | Kata yang sering salah dengar, format `salah=benar` |
| `config/scoring.yaml` | Bobot pemilihan momen |
| `machine.yaml` | Model whisper dan encoder komputer ini |

## Yang tidak ikut ke GitHub

- Video dan hasil clip (`work/`, `ready/`, `demo/`). Salin `ready/` secara manual bila ingin melihat clip lama.
- `machine.yaml` dan `.env`.
- Model whisper small, yang terunduh otomatis saat transkripsi pertama.
