# Desain: Sistem Agent Clipper (YouTube → clip TikTok)

Tanggal: 2026-12-16 · Status: **menunggu persetujuan** (belum ada yang dibangun)

## 1. Maksud dan alasan
Pengguna membuat clip dari video panjang (termasuk podcast 2 jam). Masalahnya: hasil clip jelek, prosesnya lambat, dan video 2 jam sulit ditangani. Sistem ini mengubah video panjang menjadi 3–5 clip vertikal siap posting ke TikTok, dengan kualitas terjaga dan waktu proses singkat. Sistem dijalankan di dua mesin: komputer ini dan laptop pengguna.

## 2. Tujuan, bukan-tujuan, anti-tujuan
**Tujuan**
- Video 1 jam selesai menjadi 3–5 clip dalam sekitar 5–10 menit (target; harus diukur di tiap mesin).
- Momen dipilih dari banyak sinyal (chat, komentar, most replayed, audio, isi bicara), bukan transkrip saja.
- Subtitle akurat, per kata, mudah dibaca, dan aman dari tampilan TikTok.
- Ada agent Manager yang memantau, memperbaiki kegagalan, dan mempercepat bagian yang lambat.
- Tidak ada yang terpublikasi tanpa persetujuan pengguna.

**Bukan-tujuan (versi 1)**
- Menjamin clip viral. Skor hanya mengurutkan kandidat.
- Posting otomatis tanpa persetujuan.
- Platform selain TikTok.
- Teks tambahan di video. **Di dalam video hanya subtitle.** Hook, judul, dan caption hanya menjadi teks untuk postingan, tidak dibakar ke video.

**Anti-tujuan (dianggap gagal walau secara teknis jalan)**
- Clip terpotong di tengah kalimat.
- Subtitle salah kata, telat, atau tertutup UI TikTok.
- Akun TikTok terkena batasan karena otomatisasi berisiko.
- Proses ulang berkali-kali yang membuang waktu.

## 3. Batasan
- Komputer ini: i3-13100 (4 core/8 thread), RAM 7,6 GB, tanpa GPU terpisah (Intel UHD 730, bisa QuickSync). ffmpeg, yt-dlp, python, git sudah terpasang. Spesifikasi laptop belum diketahui.
- Tanpa GPU, transkrip penuh 1 jam dengan model bagus terlalu lambat. Karena itu transkrip akurat hanya untuk clip terpilih.
- Sumber video: link YouTube atau file lokal. Status kepemilikan konten belum diketahui (lihat bagian 11).

## 4. Pendekatan yang dipertimbangkan
| | Pendekatan | Kelebihan | Kekurangan |
|---|---|---|---|
| A | **Claude Code + subagent + skill, dengan skrip ffmpeg/whisper untuk kerja berat** | Pengguna sudah memakai Claude Code; folder sama bisa jalan di dua mesin; mudah diubah | Perlu Claude Code aktif di tiap mesin |
| B | Pipeline Python murni yang memanggil API Claude | Bisa jalan terjadwal tanpa sesi interaktif | Lebih kaku, lebih sulit mengubah perilaku agent, perlu kelola API key |
| C | Platform otomasi siap pakai (mis. n8n) | Tampilan visual | Pemrosesan video berat tidak cocok, sulit dikontrol |

Dipilih: **A** (pilihan Claude; pengguna tidak keberatan saat ditawarkan, belum menyatakan persetujuan eksplisit).

## 5. Arsitektur: lima agent
```
Manager ─┬─ Momen ─→ Tampilan ─→ Reviewer ─→ Upload
         └─ memantau waktu, mengulang yang gagal, melapor
```

**0. Manager (pengelola)**
- Menjalankan seluruh alur untuk satu video, memegang anggaran waktu tiap tahap.
- Memantau: jika tahap melebihi anggaran, menyesuaikan dalam batas aman (ukuran model whisper, jumlah clip, paralelisme sesuai RAM, hardware encoder vs CPU).
- Jika tahap gagal: mencoba ulang maksimal 2 kali dengan pengaturan berbeda, lalu melapor jelas. Jika Reviewer menolak clip: mengirim balik ke tahap penyebab, maksimal 2 putaran.
- Menulis laporan tiap proses (`runs/<id>/report.md`): waktu per tahap, masalah, tindakan.
- Usulan perbaikan permanen (ubah prompt, skrip, atau bobot) ditulis ke `proposals/` dan **hanya diterapkan setelah disetujui pengguna**. Yang boleh diubah otomatis hanya parameter operasional di atas.

**1. Momen** — mengumpulkan sinyal, menghitung skor, memilih N teratas (default 5), merapikan titik mulai/akhir ke batas kalimat. Juga menulis **teks postingan** per clip: hook, judul, caption, hashtag, disimpan di `post.txt` (bukan di video).

**2. Tampilan** — crop vertikal 9:16 mengikuti pembicara, mentranskrip clip terpilih dengan whisper yang lebih akurat, Claude mengoreksi teks (konteks episode + `glossary.txt`), membuat subtitle per kata, merender. Hanya subtitle di video.

**3. Reviewer** — memeriksa tiap clip: batas kalimat, wajah dalam frame, subtitle terbaca dan di zona aman, durasi 20–60 detik, 3 detik pertama punya kekuatan menarik, tidak ada segmen sponsor atau jeda panjang. Daftar teks subtitle ditampilkan agar pengguna bisa memperbaiki sebelum upload.

**4. Upload** — mengunggah ke TikTok sebagai draft atau privat. Pengguna yang menekan publish.

## 6. Alur cepat dan anggaran waktu (video 1 jam, estimasi, belum diukur)
| Tahap | Cara | Anggaran |
|---|---|---|
| Ambil data | Caption YouTube, chat replay, komentar, grafik most replayed | < 1 mnt |
| Cari momen | Skor dari teks dan sinyal; Claude menganalisis jendela paralel | 1–2 mnt |
| Ambil video | Hanya potongan terpilih (`yt-dlp --download-sections`) | 0,5–2 mnt |
| Transkrip akurat | Whisper hanya untuk clip terpilih | 3–5 mnt |
| Render | ffmpeg + QuickSync, 2 clip bersamaan | 1–3 mnt |

Video 2 jam: tambahan sekitar 2–3 menit. Jika tidak ada caption YouTube (file lokal), transkrip cepat berukuran kecil dipakai untuk tahap cari momen; Manager menyesuaikan anggaran.

## 7. Rumus skor dan model
```
Skor = 100 × (0.30·Chat + 0.15·Komentar + 0.15·Replay + 0.10·Audio + 0.30·Konten)
         × pengali_kemasan × (1 − penalti)
```
- Tiap sinyal dinormalkan 0–1 berdasarkan peringkat dalam video itu. Sinyal yang tidak ada → bobot dibagi ulang.
- Chat: lonjakan pesan per 10 detik (z-score kuat), rasio chatter unik, kata/emote reaksi. Reaksi terlambat 5–15 detik, jadi clip mulai 20–45 detik sebelum puncak.
- Komentar: jumlah komentar bertimestamp pada titik sama, dibobot like.
- Konten: penilaian Claude (hook, berdiri sendiri tanpa konteks, pay-off, emosi).
- Pengali kemasan: hook kuat di 3 detik pertama, durasi 20–60 detik. Penalti: butuh konteks panjang, sponsor, diam, potongan di tengah kalimat.
- Bobot disimpan di `scoring.yaml`.

**Model ML (bertahap)**
1. Hari pertama: hanya rumus.
2. Latihan awal LightGBM (mode ranking) dengan label sementara dari puncak most replayed. Hanya penyempurna.
3. Setelah ±50–100 clip terupload: latih ulang dengan hasil nyata (views relatif terhadap rata-rata akun, persentase ditonton habis, share).
- Akhir: `skor = α·rumus + (1−α)·model`, α mulai 1, turun bertahap, minimum 0,3.
- Validasi per episode (bukan acak). Model baru dipakai hanya jika mengurutkan lebih baik daripada rumus. SHAP dipakai untuk alasan tiap rekomendasi.
- XGBoost ditunda; dua model pohon dengan data sedikit hanya menambah risiko overfit.

## 8. Subtitle
- Timestamp per kata (alignment), 2–4 kata per tampilan, maksimal 2 baris, putus di batas frasa.
- Font tebal, besar, ber-outline; kata yang sedang diucapkan disorot.
- Zona aman: tidak menempel bawah/kanan layar (area UI TikTok).
- Koreksi teks: whisper lebih besar pada clip terpilih → Claude + `glossary.txt` → pengguna bisa edit daftar teks.
- Render default: ffmpeg + ASS (cepat). Remotion opsional per clip untuk animasi lebih kaya (lebih lambat).
- Semua gaya di `style.yaml`.

## 9. Upload TikTok
- API resmi (Content Posting API) membutuhkan aplikasi developer; sebelum lolos audit, postingan hanya privat/draft. Itu sesuai kebutuhan versi 1.
- Jika API belum disiapkan: sistem menyimpan clip + `post.txt` di folder `ready/` untuk diunggah manual.
- **Upload lewat Chrome (semi-otomatis), jalur utama versi 1:** agent membuka TikTok Studio di Chrome milik pengguna yang sudah login, memilih file video, mengisi caption dan hashtag dari `post.txt`, lalu **berhenti sebelum tombol Post**. Pengguna yang menekan Post (atau simpan draft). Pengguna login sendiri; agent tidak mengetik password dan tidak melewati CAPTCHA atau verifikasi; jika muncul, agent berhenti dan meminta pengguna.
- Posting penuh otomatis (agent menekan Post sendiri) tidak dimasukkan: risiko pembatasan akun karena perilaku bot, UI TikTok sering berubah, dan publikasi selalu butuh persetujuan pengguna.
- API resmi tetap jadi opsi lanjutan bila aplikasi developer sudah disiapkan.
- Tidak ada publish tanpa konfirmasi pengguna.

## 10. Dua komputer
- Satu repo git berisi: prompt agent, skrip, `scoring.yaml`, `style.yaml`, `glossary.txt`, file model. Disinkronkan lewat git.
- File video dan hasil render **tetap lokal** di tiap mesin.
- Pembagian kerja: pengguna menaruh episode ke `inbox/` mesin yang dituju. Tanpa kunci terdistribusi, karena kedua mesin tidak selalu menyala bersamaan (keputusan Claude).
- Manager mengukur kecepatan tiap mesin dan menyesuaikan pengaturan per mesin (`machine.yaml`, tidak disinkronkan).

## 10a. Pemecahan per jam dan antrian (permintaan pengguna)
- Video panjang dipotong per 1 jam (dengan tumpang tindih 120 detik di tiap sambungan; sisa < 10 menit digabung ke potongan sebelumnya) dan tiap potongan menjadi satu job di antrian.
- Antrian berbasis folder (`pending/ running/ done/ failed/`), klaim atomik, lokal per mesin. Satu video bisa dibagi antar mesin dengan memilih nomor potongan saat memasukkan ke antrian.
- Metadata (chat, komentar, caption, most replayed) diambil sekali per video, lalu diiris menurut waktu tiap job. Hasil per potongan digabung dan dibuang yang tumpang tindih; hasil potongan pertama sudah bisa dipakai sebelum potongan lain selesai.

## 10b. Distribusi: GitHub dan zip untuk banyak laptop
- Kode ada di satu repo GitHub (akun `fearsprit-dotcom`, sudah login lewat `gh`). Repo menjadi sumber tunggal untuk prompt, skrip, konfigurasi, dan model.
- Setiap rilis menghasilkan satu **zip** (dibuat skrip `build-zip.ps1`, dilampirkan di GitHub Release). Laptop baru: unduh zip, ekstrak, jalankan `install.ps1`.
- `install.ps1` memasang kebutuhan (ffmpeg via winget, Python venv, yt-dlp, faster-whisper, paket model), membuat `.env` kosong dan `machine.yaml`, lalu menjalankan uji kecepatan singkat untuk menentukan pengaturan mesin itu (ukuran whisper, encoder, jumlah proses paralel).
- Rahasia (kunci TikTok, token) hanya di `.env` per mesin. `.env`, video, hasil render, dan `machine.yaml` masuk `.gitignore` dan tidak pernah masuk repo maupun zip.
- Pembaruan: `update.ps1` mengambil rilis terbaru tanpa menyentuh `.env`, `machine.yaml`, atau data lokal.
- Visibilitas repo (privat/publik) menunggu keputusan pengguna.

## 11. Pertanyaan terbuka dan asumsi
- **Kepemilikan konten belum dijawab.** Jika memakai podcast milik orang lain, ada risiko hak cipta dan aturan TikTok. Sistem menyimpan sumber di tiap proses; keputusan ada pada pengguna.
- Spesifikasi laptop belum diketahui; angka anggaran harus diukur.
- Diasumsikan bahasa utama Indonesia (campur Inggris); model whisper dipilih dari pengujian.
- Cara crop mengikuti pembicara (detektor wajah) diserahkan ke pembangun.

## 12. Diserahkan ke pembangun
Pemilihan pustaka (faster-whisper/WhisperX, detektor wajah), struktur folder rinci, format log, jumlah clip default, dan ambang batas Reviewer. Semua boleh diubah lewat konfigurasi.

## 13. Ukuran keberhasilan
- Video 1 jam → 3–5 clip dalam ≤ 10 menit di komputer ini (diukur).
- Reviewer menolak clip bermasalah sebelum upload; Manager melaporkan tiap kegagalan dan perbaikannya.
- Pengguna menilai subtitle jauh lebih akurat dari sebelumnya pada contoh yang ia punya.
- Tidak ada clip terposting tanpa persetujuan.
