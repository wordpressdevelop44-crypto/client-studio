# Client Studio — Dream Sales Jobs Shorts

Dashboard lokal untuk seluruh alur Short klien, terpisah dari AgentOS.
Hanya berjalan di komputer ini (`127.0.0.1:3838`), tidak terbuka ke internet, dan **tidak pernah memposting apa pun**.

## Menyalakan
- **Windows:** klik dua kali **`Mulai Client Studio.bat`**. Jendela hitam = servernya; tutup untuk mematikan.
- **Mac:** klik dua kali **`Start Client Studio.command`** (pertama kali: klik kanan → Open).

Browser terbuka di http://127.0.0.1:3838.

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
Kode dan data dipisah: memperbarui kode tidak pernah menyentuh data.

| Apa | Lokasi |
|---|---|
| Kode dashboard + mesin video | folder ini (`engine/` = mesin video Remotion) |
| Semua konten klien (folder kerja) | `~/ClientStudio` (Windows: `C:\Users\<nama>\ClientStudio`) |
| Brief (naskah) | `ClientStudio/briefs/<slug>.json` |
| Video, QC, caption | `ClientStudio/out/` |
| Foto / suara | `ClientStudio/public/images/<slug>/`, `ClientStudio/public/audio/<slug>/` |
| Status dashboard, rencana, postingan, log | `ClientStudio/data/` |

## Batasan Claude di dashboard ini
Claude dipanggil lewat Claude Code CLI (akun Anda sendiri, tanpa API key baru) dengan izin sempit:
membaca mesin video, mengedit brief, menjalankan `make_video.py --check`, membuka dreamsalesjobs.com (+ domain link sumber yang Anda isi) dan pencarian web.
Ia tidak bisa merender, mengunduh, memposting, memasang, atau menghapus apa pun. Itu semua hanya terjadi lewat tombol yang Anda klik.

## Belum ada
- Posting otomatis. Menunggu pilihan layanan (Upload-Post / Blotato / API resmi), dan tiap posting akan selalu minta konfirmasi.
