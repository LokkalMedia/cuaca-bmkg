# -*- coding: utf-8 -*-
"""cuaca-bmkg — prakiraan cuaca BMKG dari titik GPS, dan alamat OpenStreetMap ke wilayah RESMI Indonesia.

Masalah yang diselesaikan:
  * OSM / Nominatim menulis nama desa dengan ejaan bebas dan tanpa kode resmi.
  * Kabupaten dan kota sering tertukar ("Kab. Bekasi" vs "Kota Bekasi", Tabanan ditandai "city").
  * 26 nama dipakai kabupaten DAN kota sekaligus (Bogor, Bekasi, Bima, Malang, ...).

Data desa/kelurahan: Kepmendagri 2025 lewat github.com/cahyadsn/wilayah (MIT).
Tanpa dependensi di luar pustaka standar Python 3.10+.
"""
import csv, gzip, json, os, re, time, unicodedata, urllib.parse, urllib.request

__version__ = '0.1.0'
__all__ = ['normalisasi', 'slug', 'dasar_kab', 'nama_kab', 'cari_desa', 'cocokkan_alamat', 'reverse', 'alamat_osm',
           'cuaca', 'prakiraan_bmkg', 'NAMA_GANDA']

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')

# Nama yang dipakai kabupaten DAN kota. Untuk nama ini, tipe dari OSM tidak bisa dipercaya begitu saja.
NAMA_GANDA = ('Bandung', 'Banjar', 'Bekasi', 'Bima', 'Blitar', 'Bogor', 'Cirebon', 'Gorontalo', 'Jayapura',
              'Kediri', 'Kupang', 'Madiun', 'Magelang', 'Malang', 'Mojokerto', 'Pasuruan', 'Pekalongan',
              'Semarang', 'Serang', 'Solok', 'Sorong', 'Sukabumi', 'Tangerang', 'Tasikmalaya', 'Tegal')

_RE_AWALAN_DESA = re.compile(r'^(desa|kelurahan|kel\.?|kampung|nagari|gampong)\s+')
_RE_AWALAN_KAB = re.compile(r'^(kabupaten|kab\.?|kota)\s+(administrasi\s+|adm\.?\s+)?', re.I)


def _ascii(s):
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()


def normalisasi(s):
    """'Kelurahan Cempaka Putih Barat' -> 'cempakaputihbarat'. Dipakai untuk mencocokkan nama."""
    s = _ascii(s).lower().strip()
    s = _RE_AWALAN_DESA.sub('', s)
    return re.sub(r'[^a-z0-9]', '', s)


def slug(s, maks=60):
    """'Kabupaten Bandung Barat' -> 'kabupaten-bandung-barat'."""
    s = re.sub(r'[^a-z0-9]+', '-', _ascii(s).lower()).strip('-')
    return s[:maks].strip('-')


def dasar_kab(nama):
    """'Kab. Bekasi' / 'Kota Administrasi Jakarta Barat' -> 'Bekasi' / 'Jakarta Barat'."""
    return _RE_AWALAN_KAB.sub('', str(nama or '').strip()).strip()


_resmi = None


def _daftar_resmi():
    global _resmi
    if _resmi is None:
        with open(os.path.join(_DATA, 'kab_resmi.json'), encoding='utf-8') as f:
            d = json.load(f)
        _resmi = (set(d['hanya_kab']), set(d['hanya_kota']))
    return _resmi


def nama_kab(nama, tipe_osm=None):
    """Tentukan kabupaten atau kota dari nama OSM.

    nama      : teks dari OSM, mis. 'Kab. Bekasi', 'Kota Kab Bekasi', 'Tabanan', 'Jakarta Barat'
    tipe_osm  : 'addresstype' Nominatim ('county', 'city', ...), opsional

    Hasil: {'jenis': 'kabupaten'|'kota', 'nama': 'Kabupaten Bekasi', 'dasar': 'Bekasi', 'slug': 'kab-bekasi'}
    atau None bila nama kosong.

    Urutan keputusan: (1) daftar resmi nama yang hanya kabupaten / hanya kota,
    (2) awalan yang ditulis ('Kab', 'Kota'), (3) tipe OSM. Langkah 2-3 hanya penting untuk NAMA_GANDA.
    """
    n = re.sub(r'\s+', ' ', str(nama or '')).strip()
    if not n:
        return None
    # Kesalahan yang sering muncul di data lama: 'Kota Kab Bekasi', 'Kabupaten Kab. Serang'.
    m = re.match(r'^(Kabupaten|Kota)\s+(Kab\.?\s+.*)$', n, re.I)
    if m:
        n = m.group(2)
    dasar = dasar_kab(n)
    if dasar.startswith('Jakarta ') and dasar != 'Jakarta':
        # Lima kota administrasi DKI Jakarta: alamatnya tanpa awalan 'kota-'.
        return {'jenis': 'kota', 'nama': 'Kota Administrasi ' + dasar, 'dasar': dasar, 'slug': slug(dasar)}
    hanya_kab, hanya_kota = _daftar_resmi()
    if dasar in hanya_kab:
        jadi_kab = True
    elif dasar in hanya_kota:
        jadi_kab = False
    elif re.match(r'^(Kabupaten|Kab\.?)\s', n, re.I):
        jadi_kab = True
    elif re.match(r'^Kota\s', n, re.I):
        jadi_kab = False
    else:
        jadi_kab = tipe_osm in ('county', 'regency')
    if jadi_kab:
        return {'jenis': 'kabupaten', 'nama': 'Kabupaten ' + dasar, 'dasar': dasar, 'slug': 'kab-' + slug(dasar)}
    return {'jenis': 'kota', 'nama': 'Kota ' + dasar, 'dasar': dasar, 'slug': 'kota-' + slug(dasar)}


_indeks = None


def _muat():
    global _indeks
    if _indeks is None:
        _indeks = {}
        with gzip.open(os.path.join(_DATA, 'desa.csv.gz'), 'rt', encoding='utf-8', newline='') as f:
            for r in csv.DictReader(f):
                r['kab_n'] = normalisasi(dasar_kab(r['kab']))
                r['kec_n'] = normalisasi(r['kec'])
                _indeks.setdefault(normalisasi(r['nama']), []).append(r)
    return _indeks


def _keluar(r):
    return {'kode': r['kode'], 'desa': r['nama'], 'kecamatan': r['kec'], 'kab_kota': r['kab'], 'provinsi': r['prov']}


def cari_desa(nama, kab_kota=None, kecamatan=None):
    """Cari desa/kelurahan resmi berdasarkan nama. Bisa dipersempit dengan kab/kota dan kecamatan.

    >>> cari_desa('Cempaka Putih Barat')[0]['kode']
    '31.71.05.1002'
    """
    hasil = _muat().get(normalisasi(nama), [])
    if kab_kota:
        k = nama_kab(kab_kota)
        kn = normalisasi(k['dasar']) if k else ''
        sempit = [r for r in hasil if r['kab_n'] == kn]
        if sempit and k and re.match(r'^(Kabupaten|Kab\.?|Kota)\s', str(kab_kota).strip(), re.I):
            pas = [r for r in sempit if r['kab'].startswith('Kabupaten' if k['jenis'] == 'kabupaten' else 'Kota')]
            sempit = pas or sempit
        hasil = sempit
    if kecamatan:
        kc = normalisasi(kecamatan)
        hasil = [r for r in hasil if r['kec_n'] == kc]
    return [_keluar(r) for r in hasil]


def cocokkan_alamat(alamat):
    """Ubah objek 'address' Nominatim menjadi wilayah resmi.

    Hasil bila cocok TUNGGAL: {'kode', 'desa', 'kecamatan', 'kab_kota', 'provinsi', 'resmi': True}.
    Bila tidak ada yang cocok pasti, nama desa mentah dari OSM dikembalikan dengan 'resmi': False
    (kode None). Bila alamat kosong atau di luar Indonesia: None.
    """
    a = alamat or {}
    if not a or (a.get('country_code') or 'id') != 'id':
        return None
    kabtxt = a.get('regency') or a.get('county') or a.get('city') or a.get('municipality') or ''
    kb = normalisasi(dasar_kab(kabtxt))
    mau_kab = bool(a.get('regency') or a.get('county') or re.match(r'^kab', kabtxt, re.I))
    mau_kota = bool(a.get('city')) and not mau_kab
    calon = [a.get(x) for x in ('village', 'suburb', 'hamlet', 'quarter', 'neighbourhood') if a.get(x)]
    idx = _muat()
    for c in calon:
        baris = idx.get(normalisasi(c), [])
        if kb:
            baris = [r for r in baris if r['kab_n'] == kb] or baris
        if len(baris) > 1 and (mau_kab or mau_kota):
            pil = [r for r in baris if r['kab'].startswith('Kabupaten' if mau_kab else 'Kota')]
            baris = pil or baris
        if len(baris) > 1:
            lain = set(normalisasi(a.get(x)) for x in ('suburb', 'city_district', 'district', 'town') if a.get(x))
            baris = [r for r in baris if r['kec_n'] in lain] or baris
        if len(baris) == 1:
            h = _keluar(baris[0])
            h['resmi'] = True
            return h
    if calon:
        kec = a.get('city_district') or a.get('district') or (a.get('suburb') if a.get('village') else None)
        return {'kode': None, 'desa': calon[0], 'kecamatan': kec, 'kab_kota': None, 'provinsi': a.get('state'),
                'resmi': False}
    return None


_terakhir = [0.0]


def alamat_osm(lat, lng, user_agent, cache=None, server='https://nominatim.openstreetmap.org'):
    """Objek 'address' mentah dari Nominatim reverse (zoom 14) untuk satu titik.

    user_agent WAJIB diisi dengan nama aplikasi Anda dan cara menghubungi Anda, sesuai kebijakan
    Nominatim (https://operations.osmfoundation.org/policies/nominatim/). Fungsi ini menjaga jeda
    minimal 1 detik antar permintaan. cache (dict) opsional; kuncinya petak ~450 m.
    """
    if not user_agent or len(user_agent.strip()) < 5:
        raise ValueError('user_agent wajib diisi, mis. "aplikasi-saya/1.0 (https://contoh.id)"')
    lat, lng = float(lat), float(lng)
    kunci = '%.3f,%.3f' % (round(lat / 0.004) * 0.004, round(lng / 0.004) * 0.004)
    if cache is not None and kunci in cache:
        return cache[kunci]
    jeda = 1.05 - (time.time() - _terakhir[0])
    if jeda > 0:
        time.sleep(jeda)
    url = server.rstrip('/') + '/reverse?' + urllib.parse.urlencode(
        {'format': 'jsonv2', 'zoom': 14, 'accept-language': 'id', 'lat': '%.5f' % lat, 'lon': '%.5f' % lng})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': user_agent}), timeout=20) as r:
            alamat = (json.loads(r.read().decode('utf-8')) or {}).get('address')
    finally:
        _terakhir[0] = time.time()
    if cache is not None:
        cache[kunci] = alamat
    return alamat


def reverse(lat, lng, user_agent, cache=None, server='https://nominatim.openstreetmap.org'):
    """Titik -> wilayah resmi, lewat Nominatim reverse (zoom 14). Lihat alamat_osm() untuk aturan user_agent."""
    return cocokkan_alamat(alamat_osm(lat, lng, user_agent, cache, server))


from .cuaca import cuaca, prakiraan_bmkg  # noqa: E402
