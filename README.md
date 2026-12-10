# Client Studio — Dream Sales Jobs Shorts

Dashboard lokal untuk seluruh alur Short klien, terpisah dari AgentOS.
Hanya berjalan di komputer ini (`127.0.0.1:3838`), tidak terbuka ke internet, dan **tidak pernah memposting apa pun**.

## Menyalakan
Klik dua kali **`Mulai Client Studio.bat`**. Browser terbuka di http://127.0.0.1:3838.
Jendela hitam = servernya; tutup jendela itu untuk mematikan.

## Alur kerja
1. **+ Video baru**: isi topik dan link sumber (mis. halaman dreamsalesjobs.com). Claude membaca sumber dan menulis draf naskah. Prosesnya terlihat langsung di kotak gelap.
2. **Naskah**: cek voiceover, teks di layar, dan tabel fakta + sumber.
   - Ada yang kurang? Tulis di “Minta revisi ke Claude” → **Kirim revisi**.
   - Sudah pas → **Setujui naskah**.
3. **Foto latar**: per foto ada saran kata kunci dan link “Cari di Unsplash”.
   Di Unsplash: klik kanan foto → *Copy image address* → tempel di kotaknya → **Setujui & unduh**.
   Atau unggah file sendiri. Semua foto otomatis dipotong ke 1080×1920.
4. **Render**: satu tombol (sekitar 3–5 menit): suara → video → QC → paket caption.
5. **Cek video**: putar video, lihat lembar frame QC (teks telat/terpotong?). Kalau perlu ubah, minta revisi lalu render ulang. Sudah bagus → **Setujui video**.
6. **Caption**: tiap platform punya tombol **Salin**. Saat posting, nyalakan label konten AI.

Video yang sudah disetujui tidak pernah tertimpa: sebelum render ulang, salinannya disimpan sebagai `out/<slug>-approved-vN.mp4`.

## Di mana file-nya
| Apa | Lokasi |
|---|---|
| Mesin video (Remotion) | `C:\Ghatfan\Coba\short-explainer` |
| Brief (naskah) | `...\short-explainer\briefs\<slug>.json` |
| Video, QC, caption | `...\short-explainer\out\` |
| Foto | `...\short-explainer\public\images\<slug>\` |
| Status dashboard & log | `C:\Proyek\client-studio\data\` |
| Log video klien | Vault Obsidian → `Proyek/Klien - Relokasi Australia.md` |

## Batasan Claude di dashboard ini
Claude dipanggil lewat Claude Code CLI (akun Anda sendiri, tanpa API key baru) dengan izin sempit:
membaca mesin video, mengedit brief, menjalankan `make_video.py --check`, membuka dreamsalesjobs.com (+ domain link sumber yang Anda isi) dan pencarian web.
Ia tidak bisa merender, mengunduh, memposting, memasang, atau menghapus apa pun. Itu semua hanya terjadi lewat tombol yang Anda klik.

## Belum ada
- Posting otomatis. Menunggu pilihan layanan (Upload-Post / Blotato / API resmi), dan tiap posting akan selalu minta konfirmasi.
