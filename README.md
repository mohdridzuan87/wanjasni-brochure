# wanjasni-brochure

Gambar muka surat e-brochure Toyota Malaysia untuk https://wanjasni.my/brochure/ (repo berasingan supaya laman utama kekal kecil).

- `scripts/brochure.py` baca https://www.toyota.com.my/en/price-and-model-tools/model-brochures.html, gabungkan varian yang berkongsi brochure, simpan setiap PDF sekali sahaja sebagai WebP 1600 px, tulis `data.js`.
- `.github/workflows/brochure.yml` jalan pada 1-4hb, 7, 15, 22 dan 28hb (3 kali sehari: 1:10, 3:40, 6:10 pagi waktu Malaysia, hari sama dengan update harga wanjasni.my). Model baru ditambah, model yang Toyota buang dipadam.
- Hak cipta brochure milik UMW Toyota Motor. Laman peribadi Sales Advisor Wan Jasni.
