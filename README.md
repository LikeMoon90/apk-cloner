# APK Cloner (GitHub Actions)

Repositori siap pakai untuk mengubah *package name* (clone), memperbaiki `authorities`/`permission` yang bentrok, melakukan *zipalign*, dan menandatangani ulang file APK langsung lewat **GitHub Actions** — tanpa perlu Termux atau VPS.

## Struktur File
- `apk_cloner.py` — skrip utama untuk patching manifest, rebuild, zipalign, dan re-sign.
- `.github/workflows/clone-apk.yml` — workflow GitHub Actions yang berjalan di server cloud.
- `input/` — tempat menaruh file APK (opsional jika ukuran < 100 MB).

## Cara Pakai (Langsung dari Browser HP)

1. **Buat repository baru** di GitHub (disarankan pilih **Private**).
2. **Upload semua isi folder ini** ke repository tersebut:
   - `apk_cloner.py`
   - `.github/workflows/clone-apk.yml` (pastikan struktur foldernya `.github/workflows/` tetap utuh)
   - `README.md`
3. **Siapkan file APK sumber** (pilih salah satu):
   - **Cara A (Upload langsung):** Upload file APK ke folder `input/` dengan nama `app.apk` (batas upload GitHub 100 MB).
   - **Cara B (Pakai URL download langsung):** Jika APK > 100 MB atau tidak mau disimpan di repo, cukup siapkan link unduhan langsung (`.apk`).
4. **Jalankan Workflow:**
   - Buka tab **Actions** → pilih **Clone & Re-sign APK** → tekan **Run workflow**.
   - Isi input yang diinginkan:
     - `apk_url`: kosongkan jika pakai Cara A, atau tempel link download langsung jika pakai Cara B.
     - `apk_path`: biarkan `input/app.apk` jika pakai Cara A.
     - `suffix`: misal `.alt` (akan mengubah `com.contoh.app` menjadi `com.contoh.app.alt`).
     - `new_package`: isi jika ingin menentukan *package name* baru secara penuh (opsional).
     - `label`: isi jika ingin mengubah nama tampilan aplikasi di launcher (opsional).
   - Tekan **Run workflow** dan tunggu sampai ikon centang hijau muncul.
5. **Download hasil:**
   - Klik run yang sudah selesai → scroll ke bagian **Artifacts** → unduh `cloned-signed-apk`.
   - Ekstrak file `.zip` tersebut untuk mendapatkan `cloned_signed.apk`, lalu install di HP.

## Catatan
- Pastikan file bukan *Split APK* (`.apks` / `.xapk`). Jika iya, gabungkan dulu menjadi satu `.apk` tunggal.
- Skrip memakai mode `apktool d -s` (`--no-src`) agar file `.dex` tetap utuh dan proses build lebih cepat.
- Beberapa aplikasi tetap dapat menolak berjalan jika melakukan validasi *package name* atau *signature* asli saat runtime.
