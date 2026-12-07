# cuaca-bmkg

**Prakiraan cuaca BMKG langsung dari titik GPS**, dan pencocok alamat OpenStreetMap ke **wilayah resmi Indonesia** (desa/kelurahan, kecamatan, kabupaten/kota, kode Kemendagri).

*BMKG weather forecasts straight from a GPS point, plus matching of OpenStreetMap addresses to **official Indonesian regions** and Ministry of Home Affairs codes. English below.*

```python
from cuaca_bmkg import cuaca
cuaca(-6.1755, 106.8275, user_agent='aplikasi-saya/1.0 (https://contoh.id)')
# {'suhu': 28, 'lembap': 84, 'kondisi': 'Berawan', 'desa': 'Gambir', 'kab_kota': 'Kota Adm. Jakarta Pusat',
#  'kode': '31.71.01.1001', 'jarak_km': 0.1, 'sumber': 'Sumber data: BMKG (...)', ...}
```

Dibuat dan dipakai di [LOKKAL](https://lokkal.id) untuk menata lebih dari 34.000 kantor pemerintah per desa.

---

## Cuaca BMKG dari titik GPS

API [Data Prakiraan Cuaca Terbuka BMKG](https://data.bmkg.go.id/prakiraan-cuaca/) hanya menerima **kode desa** (adm4), padahal aplikasi biasanya hanya punya titik GPS dari HP pengguna. `cuaca(lat, lng, user_agent)` menjembataninya:

1. titik → alamat OSM (Nominatim)
2. alamat → kode desa resmi (data Kemendagri dalam paket). Bila OSM tidak menyebut desa, misalnya hanya dusun dan kecamatan seperti di Papua, dipakai desa di kecamatan itu.
3. kode → prakiraan BMKG, lalu **diverifikasi**: desa menurut BMKG harus ≤ 20 km dari titik. Nama kembar di provinsi lain dan kode pemekaran yang belum dikenal BMKG ditolak. Tidak ada yang lolos → `None`; pustaka ini tidak menebak.
4. Suhu dan kelembapan **diinterpolasi** antara dua slot prakiraan 3-jam yang mengapit waktu yang diminta; kondisi cuaca diambil dari slot terdekat.

```python
cuaca(lat, lng, user_agent, waktu=None, cache=None)    # waktu: datetime/epoch, bawaan sekarang
prakiraan_bmkg('31.71.05.1002', user_agent)             # prakiraan mentah per kode desa (semua slot)
```

Isi `cache` dengan `dict` yang sama di setiap panggilan supaya alamat dan prakiraan tidak diminta ulang. BMKG memperbarui prakiraannya dua kali sehari.

**Syarat BMKG:** cantumkan BMKG sebagai sumber data di aplikasi Anda (teksnya ada di `hasil['sumber']`). Batas akses BMKG 60 permintaan per menit per IP; fungsi ini menjaga jeda minimal 1 detik antar permintaan ke BMKG.

Semua permintaan dikirim langsung dari komputer Anda ke BMKG dan Nominatim, tidak lewat server lain.

## Masalah wilayah yang diselesaikan

Nominatim (OSM) bagus untuk mengubah titik GPS menjadi alamat, tapi untuk Indonesia ada tiga masalah:

1. **Tanpa kode resmi.** Nama desa ditulis bebas ("Kel. Cempaka Putih Barat"), tidak ada kode `31.71.05.1002` yang dibutuhkan API pemerintah, misalnya prakiraan cuaca BMKG.
2. **Kabupaten dan kota tertukar.** OSM menulis "Kab. Bekasi", menandai Tabanan sebagai *city*, atau menghasilkan "Kota Kab Bekasi".
3. **Nama ganda.** 26 nama dipakai kabupaten *dan* kota sekaligus: Bogor, Bekasi, Bandung, Bima, Malang, Kediri, dan lainnya. Desa "Cikawao" ada di Kabupaten Bandung dan Kota Bandung.

`cuaca-bmkg` menyelesaikannya dengan data desa resmi (83.762 desa/kelurahan, Kepmendagri 2025) dan daftar nama yang **hanya** kabupaten atau **hanya** kota.

## Pasang

Tanpa dependensi di luar Python 3.10+. Data (±700 KB) ikut di dalam paket.

```bash
pip install cuaca-bmkg
```

Atau dari sumbernya: `pip install git+https://github.com/LokkalMedia/cuaca-bmkg`.

## Pakai

```python
from cuaca_bmkg import cari_desa, nama_kab, cocokkan_alamat, reverse

nama_kab('Kota Kab Bekasi')
# {'jenis': 'kabupaten', 'nama': 'Kabupaten Bekasi', 'dasar': 'Bekasi', 'slug': 'kab-bekasi'}

nama_kab('Tabanan', 'city')          # OSM salah tipe -> tetap Kabupaten Tabanan
nama_kab('Bogor', 'city')            # nama ganda -> ikut tipe OSM: Kota Bogor

cari_desa('Sukamaju', kab_kota='Kab. Bogor', kecamatan='Jonggol')
# [{'kode': '32.01.06.2001', 'desa': 'Sukamaju', 'kecamatan': 'Jonggol',
#   'kab_kota': 'Kabupaten Bogor', 'provinsi': 'Jawa Barat'}]

# Objek "address" dari Nominatim -> wilayah resmi
cocokkan_alamat({'village': 'Cikawao', 'county': 'Bandung', 'country_code': 'id'})
# {..., 'kab_kota': 'Kabupaten Bandung', 'kode': '32.04.30.2007', 'resmi': True}

# Titik GPS -> wilayah resmi (memanggil Nominatim)
reverse(-6.1755, 106.8275, user_agent='aplikasi-saya/1.0 (https://contoh.id)')
```

Hasil dengan `'resmi': True` berarti cocok **tunggal** dengan data Kemendagri. Bila ada lebih dari satu kemungkinan dan tidak ada petunjuk untuk memilih, pustaka ini **tidak menebak**: ia mengembalikan nama dari OSM dengan `'resmi': False` dan `kode: None`.

### Baris perintah

```bash
python -m cuaca_bmkg cari "Cempaka Putih Barat"
python -m cuaca_bmkg kab "Kab. Bekasi"
python -m cuaca_bmkg titik -6.1755 106.8275 --ua "aplikasi-saya/1.0 (https://contoh.id)"
python -m cuaca_bmkg cuaca -6.1755 106.8275 --ua "aplikasi-saya/1.0 (https://contoh.id)"
```

### Aturan Nominatim

`reverse()` memakai server publik Nominatim. Patuhi [kebijakannya](https://operations.osmfoundation.org/policies/nominatim/): isi `user_agent` dengan nama aplikasi dan kontak Anda, maksimal 1 permintaan per detik (sudah dijaga oleh fungsi ini), dan simpan hasilnya (parameter `cache`). Untuk volume besar, jalankan Nominatim sendiri lalu isi parameter `server`.

## Uji

```bash
python -m unittest discover tests
```

Tidak butuh jaringan.

## Sumber data

- Desa/kelurahan, kecamatan, kabupaten/kota, provinsi: Kepmendagri 2025, diambil dari [cahyadsn/wilayah](https://github.com/cahyadsn/wilayah) (MIT). Lihat `NOTICE`.
- Prakiraan cuaca: [BMKG](https://data.bmkg.go.id/prakiraan-cuaca/), diambil langsung saat `cuaca()` dipanggil; tidak ada data BMKG di dalam paket.
- Alamat dari titik: © kontributor [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL), lewat Nominatim. Bila Anda menampilkan hasil OSM, cantumkan atribusinya.

## Lisensi

MIT. Lihat `LICENSE`.

---

## English

**cuaca-bmkg** gives you BMKG (Indonesian Meteorological Agency) weather forecasts from a GPS point. BMKG's open forecast API only accepts village codes; `cuaca(lat, lng, user_agent)` resolves the point to an official village code, fetches the forecast, rejects any match whose BMKG village lies more than 20 km away, and interpolates temperature and humidity between the 3-hour forecast slots. Credit BMKG as the data source in your app.

It also matches OpenStreetMap / Nominatim addresses to official Indonesian regions and their Ministry of Home Affairs (Kemendagri) codes. It fixes three common problems: missing official codes, regencies and cities being confused ("Kab. Bekasi", Tabanan tagged as a city), and the 26 names shared by both a regency and a city (Bogor, Bekasi, Bandung, ...).

- `nama_kab(name, osm_type)`: decide regency (*kabupaten*) or city (*kota*), with a URL slug.
- `cari_desa(name, kab_kota, kecamatan)`: find villages by name, optionally narrowed down.
- `cocokkan_alamat(address)`: turn a Nominatim `address` object into an official region. Returns `resmi: True` only for a unique match and never guesses.
- `cuaca(lat, lng, user_agent)`: BMKG weather for a GPS point; `prakiraan_bmkg(code, user_agent)`: raw forecast for a village code.
- `reverse(lat, lng, user_agent)`: GPS point to official region via Nominatim (rate-limited to 1 request/second; a real User-Agent is required).

Pure Python 3.10+, no dependencies, 83,762 villages bundled (~700 KB). Village data: Kemendagri 2025 via cahyadsn/wilayah (MIT). MIT licensed.
