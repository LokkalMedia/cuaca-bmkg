# -*- coding: utf-8 -*-
"""Prakiraan cuaca BMKG untuk satu TITIK GPS.

API Data Prakiraan Cuaca Terbuka BMKG hanya menerima kode desa/kelurahan (adm4),
mis. 31.71.05.1002. Modul ini menjembatani titik GPS -> kode resmi -> prakiraan:

  1. titik -> alamat OSM (Nominatim)
  2. alamat -> calon kode desa resmi (data Kemendagri dalam paket ini)
  3. kode -> prakiraan BMKG, lalu DIVERIFIKASI: koordinat desa menurut BMKG harus
     <= 20 km dari titik. Ini menolak nama kembar di provinsi lain dan kode pemekaran
     yang belum dikenal BMKG. Tidak ada yang lolos -> None (tidak menebak).
  4. suhu & kelembapan diinterpolasi linear antara dua slot 3-jam yang mengapit waktu
     yang diminta; kondisi cuaca diambil dari slot terdekat (kondisi tak bisa dirata-ratakan).

Syarat BMKG: cantumkan "BMKG (Badan Meteorologi, Klimatologi, dan Geofisika)" sebagai sumber
data di aplikasi Anda. Batas akses BMKG 60 permintaan/menit per IP; modul ini menjaga jeda
minimal 1 detik antar permintaan ke BMKG. Simpan hasil prakiraan (parameter cache) — BMKG
memperbarui prakiraan dua kali sehari.
"""
import json, math, time, urllib.request
from datetime import datetime, timezone

from . import _muat, alamat_osm, cocokkan_alamat, dasar_kab, normalisasi

BMKG_URL = 'https://api.bmkg.go.id/publik/prakiraan-cuaca?adm4='
ATRIBUSI = 'Sumber data: BMKG (Badan Meteorologi, Klimatologi, dan Geofisika)'
JARAK_MAKS_KM = 20.0
_terakhir = [0.0]


def jarak_km(lat1, lng1, lat2, lng2):
    r = math.pi / 180
    x = (math.sin((lat2 - lat1) * r / 2) ** 2
         + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin((lng2 - lng1) * r / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(x))


def _ambil_bmkg(kode, user_agent):
    jeda = 1.0 - (time.time() - _terakhir[0])
    if jeda > 0:
        time.sleep(jeda)
    try:
        req = urllib.request.Request(BMKG_URL + kode, headers={'User-Agent': user_agent})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception:
        return None
    finally:
        _terakhir[0] = time.time()


def _waktu(s):
    # '2026-12-07T12:00:00Z' -> epoch detik
    return datetime.strptime(s.replace('Z', ''), '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc).timestamp()


def prakiraan_bmkg(kode, user_agent, cache=None, _ambil=None):
    """Prakiraan mentah BMKG untuk satu kode desa, dirapikan.

    Hasil: {'kode', 'desa', 'kecamatan', 'kab_kota', 'provinsi', 'lat', 'lng', 'zona_waktu',
            'slot': [{'waktu': epoch, 'suhu', 'lembap', 'kondisi', 'kondisi_en', 'kode_cuaca',
                      'angin_kmj', 'arah_angin', 'ikon'}, ...]}  atau None bila gagal.
    Kegagalan tidak disimpan ke cache.
    """
    if not user_agent or len(user_agent.strip()) < 5:
        raise ValueError('user_agent wajib diisi, mis. "aplikasi-saya/1.0 (https://contoh.id)"')
    if cache is not None and kode in cache:
        return cache[kode]
    d = (_ambil or _ambil_bmkg)(kode, user_agent)
    try:
        lok = d['lokasi']
        slot = []
        for kelompok in d['data'][0]['cuaca']:
            for s in kelompok:
                slot.append({'waktu': _waktu(s['datetime']), 'suhu': s.get('t'), 'lembap': s.get('hu'),
                             'kondisi': s.get('weather_desc'), 'kondisi_en': s.get('weather_desc_en'),
                             'kode_cuaca': s.get('weather'), 'angin_kmj': s.get('ws'), 'arah_angin': s.get('wd'),
                             'ikon': s.get('image')})
        slot.sort(key=lambda s: s['waktu'])
        hasil = {'kode': lok.get('adm4') or kode, 'desa': lok.get('desa'), 'kecamatan': lok.get('kecamatan'),
                 'kab_kota': lok.get('kotkab'), 'provinsi': lok.get('provinsi'), 'lat': float(lok['lat']),
                 'lng': float(lok['lon']), 'zona_waktu': lok.get('timezone'), 'slot': slot}
    except Exception:
        return None
    if not hasil['slot']:
        return None
    if cache is not None:
        cache[kode] = hasil
    return hasil


def _calon_kode(alamat, maks=3):
    """Calon kode desa dari alamat OSM, urut paling mungkin dulu."""
    pasti = cocokkan_alamat(alamat)
    if pasti and pasti.get('resmi'):
        return [pasti['kode']]
    a = alamat or {}
    nama = [a.get(x) for x in ('village', 'suburb', 'hamlet', 'quarter', 'neighbourhood', 'city_district')
            if a.get(x)]
    petunjuk = set(normalisasi(dasar_kab(a.get(x))) for x in
                   ('regency', 'county', 'city', 'municipality', 'city_district', 'district', 'town', 'suburb')
                   if a.get(x))
    idx = _muat()
    for n in nama:
        rows = idx.get(normalisasi(n), [])
        if not rows:
            continue
        rows = sorted(rows, key=lambda r: -((2 if r['kab_n'] in petunjuk else 0) + (1 if r['kec_n'] in petunjuk else 0)))
        return [r['kode'] for r in rows[:maks]]
    # Cadangan: OSM tidak menyebut desa (mis. hanya dusun + kecamatan, umum di Papua).
    # Ambil desa-desa di kecamatan yang disebut; verifikasi jarak 20 km tetap berlaku.
    kab = set(normalisasi(dasar_kab(a.get(x))) for x in ('regency', 'county') if a.get(x))
    kec = set(normalisasi(a.get(x)) for x in ('city', 'town', 'municipality', 'district', 'city_district')
              if a.get(x))
    if kab and kec:
        rows = [r for daftar in idx.values() for r in daftar if r['kec_n'] in kec and r['kab_n'] in kab]
        rows.sort(key=lambda r: r['kode'])
        return [r['kode'] for r in rows[:maks]]
    return []


def saat(prakiraan, waktu=None):
    """Cuaca pada satu waktu dari hasil prakiraan_bmkg(). waktu: epoch detik / datetime (bawaan: sekarang).

    Hasil None bila slot terdekat lebih dari 6 jam dari waktu itu (prakiraan kedaluwarsa).
    """
    if isinstance(waktu, datetime):
        waktu = waktu.timestamp()
    kini = time.time() if waktu is None else float(waktu)
    s = prakiraan['slot']
    a = b = s[0]
    for i, x in enumerate(s):
        if x['waktu'] <= kini:
            a = x
            b = s[i + 1] if i + 1 < len(s) else x
    if kini < s[0]['waktu']:
        a = b = s[0]
    f = min(1.0, max(0.0, (kini - a['waktu']) / (b['waktu'] - a['waktu']))) if b['waktu'] > a['waktu'] else 0.0
    dekat = a if (kini - a['waktu']) <= (b['waktu'] - kini) else b
    if abs(kini - dekat['waktu']) > 6 * 3600:
        return None

    def antara(k):
        if a[k] is None or b[k] is None:
            return dekat[k]
        return round(a[k] + (b[k] - a[k]) * f)

    return {'suhu': antara('suhu'), 'lembap': antara('lembap'), 'kondisi': dekat['kondisi'],
            'kondisi_en': dekat['kondisi_en'], 'kode_cuaca': dekat['kode_cuaca'], 'angin_kmj': dekat['angin_kmj'],
            'arah_angin': dekat['arah_angin'], 'ikon': dekat['ikon'],
            'slot': [datetime.fromtimestamp(a['waktu'], timezone.utc).isoformat(),
                     datetime.fromtimestamp(b['waktu'], timezone.utc).isoformat()]}


def cuaca(lat, lng, user_agent, waktu=None, cache=None, server='https://nominatim.openstreetmap.org', _ambil=None):
    """Prakiraan cuaca BMKG untuk satu titik GPS di Indonesia.

    >>> cuaca(-6.1755, 106.8275, 'aplikasi-saya/1.0 (https://contoh.id)')   # doctest: +SKIP
    {'suhu': 29, 'lembap': 74, 'kondisi': 'Berawan', 'desa': 'Gambir', 'kode': '31.71.01.1001', ...}

    cache (dict) opsional, dipakai untuk alamat Nominatim dan prakiraan BMKG sekaligus.
    Hasil None bila titik di luar Indonesia, desanya tak dikenali, atau tak ada calon yang
    lolos verifikasi jarak 20 km.
    """
    lat, lng = float(lat), float(lng)
    if not (-11.5 <= lat <= 6.5 and 94.5 <= lng <= 141.5):
        return None
    c_alamat = cache.setdefault('alamat', {}) if cache is not None else None
    c_bmkg = cache.setdefault('bmkg', {}) if cache is not None else None
    alamat = alamat_osm(lat, lng, user_agent, c_alamat, server)
    for kode in _calon_kode(alamat):
        p = prakiraan_bmkg(kode, user_agent, c_bmkg, _ambil)
        if not p:
            continue
        jarak = jarak_km(lat, lng, p['lat'], p['lng'])
        if jarak > JARAK_MAKS_KM:
            continue
        h = saat(p, waktu)
        if h is None:
            return None
        h.update({'kode': p['kode'], 'desa': p['desa'], 'kecamatan': p['kecamatan'], 'kab_kota': p['kab_kota'],
                  'provinsi': p['provinsi'], 'zona_waktu': p['zona_waktu'], 'jarak_km': round(jarak, 1),
                  'sumber': ATRIBUSI})
        return h
    return None
