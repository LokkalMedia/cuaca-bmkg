# -*- coding: utf-8 -*-
"""Uji cuaca tanpa jaringan: alamat OSM dan balasan BMKG dipalsukan."""
import unittest
from datetime import datetime, timezone

from cuaca_bmkg import cuaca
from cuaca_bmkg.cuaca import jarak_km, saat

UA = 'uji/1.0 (tes)'


def kunci(lat, lng):
    return '%.3f,%.3f' % (round(lat / 0.004) * 0.004, round(lng / 0.004) * 0.004)


def balasan_bmkg(kode, lat, lng, desa='Cempaka Putih Barat'):
    def slot(jam, t, hu, desc):
        return {'datetime': '2026-12-07T%02d:00:00Z' % jam, 't': t, 'hu': hu, 'weather': 3,
                'weather_desc': desc, 'weather_desc_en': 'Mostly Cloudy', 'ws': 3.5, 'wd': 'E', 'image': 'x.svg'}
    return {'lokasi': {'adm4': kode, 'desa': desa, 'kecamatan': 'Cempaka Putih', 'kotkab': 'Kota Adm. Jakarta Pusat',
                       'provinsi': 'DKI Jakarta', 'lat': lat, 'lon': lng, 'timezone': 'Asia/Jakarta'},
            'data': [{'cuaca': [[slot(3, 30, 70, 'Cerah Berawan'), slot(6, 33, 60, 'Berawan')],
                                [slot(9, 27, 80, 'Hujan Ringan')]]}]}


def waktu(jam, menit=0):
    return datetime(2026, 12, 7, jam, menit, tzinfo=timezone.utc)


class TestCuaca(unittest.TestCase):
    LAT, LNG = -6.176, 106.866

    def cache(self, alamat):
        return {'alamat': {kunci(self.LAT, self.LNG): alamat}}

    def test_alur_lengkap_dan_interpolasi(self):
        dipanggil = []

        def ambil(kode, ua):
            dipanggil.append(kode)
            return balasan_bmkg(kode, -6.1799, 106.8638)

        c = self.cache({'suburb': 'Cempaka Putih Barat', 'city': 'Jakarta Pusat', 'country_code': 'id'})
        h = cuaca(self.LAT, self.LNG, UA, waktu=waktu(4, 30), cache=c, _ambil=ambil)
        self.assertEqual(dipanggil, ['31.71.05.1002'])
        self.assertEqual(h['kode'], '31.71.05.1002')
        self.assertEqual(h['suhu'], 32)        # 30 + (33-30) * 0,5 = 31,5 -> 32
        self.assertEqual(h['lembap'], 65)      # 70 + (60-70) * 0,5
        self.assertIn('BMKG', h['sumber'])
        # Panggilan kedua memakai cache, tidak ke BMKG lagi.
        cuaca(self.LAT, self.LNG, UA, waktu=waktu(4, 30), cache=c, _ambil=ambil)
        self.assertEqual(len(dipanggil), 1)

    def test_kondisi_dari_slot_terdekat(self):
        c = self.cache({'suburb': 'Cempaka Putih Barat', 'city': 'Jakarta Pusat', 'country_code': 'id'})
        h = cuaca(self.LAT, self.LNG, UA, waktu=waktu(5, 0), cache=c,
                  _ambil=lambda k, u: balasan_bmkg(k, -6.1799, 106.8638))
        self.assertEqual(h['kondisi'], 'Berawan')   # 05.00 lebih dekat ke slot 06.00

    def test_tolak_bila_desa_bmkg_terlalu_jauh(self):
        c = self.cache({'suburb': 'Cempaka Putih Barat', 'city': 'Jakarta Pusat', 'country_code': 'id'})
        # BMKG mengaku desa itu di Surabaya -> > 20 km -> ditolak, tidak menebak.
        h = cuaca(self.LAT, self.LNG, UA, waktu=waktu(4), cache=c,
                  _ambil=lambda k, u: balasan_bmkg(k, -7.25, 112.75))
        self.assertIsNone(h)

    def test_bmkg_gagal_tidak_disimpan(self):
        c = self.cache({'suburb': 'Cempaka Putih Barat', 'city': 'Jakarta Pusat', 'country_code': 'id'})
        self.assertIsNone(cuaca(self.LAT, self.LNG, UA, waktu=waktu(4), cache=c, _ambil=lambda k, u: None))
        self.assertEqual(c['bmkg'], {})

    def test_prakiraan_kedaluwarsa(self):
        c = self.cache({'suburb': 'Cempaka Putih Barat', 'city': 'Jakarta Pusat', 'country_code': 'id'})
        h = cuaca(self.LAT, self.LNG, UA, waktu=waktu(23), cache=c,
                  _ambil=lambda k, u: balasan_bmkg(k, -6.1799, 106.8638))
        self.assertIsNone(h)   # slot terakhir 09.00, lebih dari 6 jam

    def test_cadangan_kecamatan(self):
        # OSM hanya menyebut dusun + kecamatan (pola umum di Papua).
        lat, lng = -4.10, 138.94
        c = {'alamat': {kunci(lat, lng): {'hamlet': 'Heloima', 'city': 'Wamena', 'county': 'Jayawijaya',
                                          'country_code': 'id'}}}
        h = cuaca(lat, lng, UA, waktu=waktu(4), cache=c, _ambil=lambda k, u: balasan_bmkg(k, -4.10, 138.94, 'Wamena'))
        self.assertIsNotNone(h)
        self.assertTrue(h['kode'].startswith('95.'))   # kode Papua Pegunungan

    def test_luar_indonesia(self):
        self.assertIsNone(cuaca(40.7, -74.0, UA))   # New York: ditolak sebelum memanggil jaringan

    def test_jarak(self):
        self.assertAlmostEqual(jarak_km(-6.2, 106.8, -6.2, 106.8), 0)
        self.assertAlmostEqual(jarak_km(-6.0, 106.0, -7.0, 106.0), 111.2, delta=0.5)

    def test_saat_sebelum_slot_pertama(self):
        p = {'slot': [{'waktu': waktu(3).timestamp(), 'suhu': 30, 'lembap': 70, 'kondisi': 'Cerah', 'kondisi_en': 'Sunny',
                       'kode_cuaca': 1, 'angin_kmj': 1, 'arah_angin': 'E', 'ikon': ''}]}
        self.assertEqual(saat(p, waktu(1))['suhu'], 30)


if __name__ == '__main__':
    unittest.main()
