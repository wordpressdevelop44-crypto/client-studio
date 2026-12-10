# Client Studio — Dream Sales Jobs Shorts

Dashboard lokal untuk seluruh alur Short klien, terpisah dari AgentOS.
Hanya berjalan di komputer ini (`127.0.0.1:3838`), tidak terbuka ke internet, dan **tidak pernah memposting apa pun**.

## Menyalakan
- **Windows:** klik dua kali **`Mulai Client Studio.bat`**. Jendela hitam = servernya; tutup untuk mematikan.
- **Mac:** pertama kali, klik dua kali **`Install Client Studio.command`** (klik kanan → Open). Pemasang bertanya dulu sebelum
  setiap unduhan, dan hanya memasang di folder pengguna (tanpa password admin). Setelah itu, klik dua kali **`Start Client Studio.command`**.

Ada masalah? Buka **Setup & help** di dashboard: daftar cek kesiapan, tombol pembaruan, dan tombol untuk menyimpan file diagnostik.

Browser terbuka di http://127.0.0.1:3838.

## Alur kerja
1. **+ Video baru**: isi topik dan link sumber (mis. halaman dreamsalesjobs.com). AI membaca sumber dan menulis draf naskah. Prosesnya terlihat langsung di kotak gelap.
2. **Naskah**: cek voiceover, teks di layar, dan tabel fakta + sumber.
   - Ada yang kurang? Tulis di “Ask … for a revision” → **Send**.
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

## AI yang menulis (Claude, Codex atau Gemini)
Pilih di **Settings → AI agent**. Dashboard memakai akun yang sudah login di komputer ini (tidak ada API key yang disimpan).
Tombol **Test** mengecek apakah agennya jalan.

Pengamannya ada di dashboard, bukan di agen: setiap kali menulis, agen bekerja di folder sementara yang berisi aturan,
template, halaman sumber (sudah diunduh oleh dashboard) dan salinan file yang boleh diubah. Setelah selesai, dashboard hanya
mengambil file yang diminta, memeriksanya, lalu menyimpannya sendiri. Folder sementara itu dihapus.
Agen tidak bisa merender, mengunduh, memposting, memasang, atau menghapus apa pun. Itu semua hanya terjadi lewat tombol yang Anda klik.

## Belum ada
- Posting otomatis. Menunggu pilihan layanan (Upload-Post / Blotato / API resmi), dan tiap posting akan selalu minta konfirmasi.
