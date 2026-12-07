# -*- coding: utf-8 -*-
"""Uji tanpa jaringan: python -m unittest discover tests"""
import doctest, unittest

import cuaca_bmkg
from cuaca_bmkg import cari_desa, cocokkan_alamat, dasar_kab, nama_kab, normalisasi, reverse, slug


class TestTeks(unittest.TestCase):
    def test_normalisasi(self):
        self.assertEqual(normalisasi('Kelurahan Cempaka Putih Barat'), 'cempakaputihbarat')
        self.assertEqual(normalisasi('Desa Sukamaju'), 'sukamaju')
        self.assertEqual(normalisasi("Pasi Kuala Ba'u"), 'pasikualabau')

    def test_slug_dan_dasar(self):
        self.assertEqual(slug('Kabupaten Bandung Barat'), 'kabupaten-bandung-barat')
        self.assertEqual(dasar_kab('Kab. Bekasi'), 'Bekasi')
        self.assertEqual(dasar_kab('Kota Administrasi Jakarta Barat'), 'Jakarta Barat')


class TestKabKota(unittest.TestCase):
    def cek(self, nama, tipe, harap):
        self.assertEqual(nama_kab(nama, tipe)['slug'], harap, nama)

    def test_awalan_ditulis(self):
        self.cek('Kab. Bekasi', None, 'kab-bekasi')
        self.cek('Kab Serang', None, 'kab-serang')
        self.cek('Kota Bekasi', 'county', 'kota-bekasi')

    def test_salah_tulis_lama(self):
        self.cek('Kota Kab Bekasi', None, 'kab-bekasi')
        self.cek('Kabupaten Kab. Serang', None, 'kab-serang')

    def test_daftar_resmi_menang_atas_tipe_osm(self):
        self.cek('Tabanan', 'city', 'kab-tabanan')       # OSM menandai Tabanan sebagai city
        self.cek('Kota Tabanan', 'city', 'kab-tabanan')  # tidak ada Kota Tabanan
        self.cek('Surabaya', 'county', 'kota-surabaya')

    def test_nama_ganda_ikut_tipe(self):
        self.cek('Bogor', 'city', 'kota-bogor')
        self.cek('Bogor', 'county', 'kab-bogor')

    def test_jakarta(self):
        self.assertEqual(nama_kab('Jakarta Barat'),
                         {'jenis': 'kota', 'nama': 'Kota Administrasi Jakarta Barat', 'dasar': 'Jakarta Barat',
                          'slug': 'jakarta-barat'})

    def test_kosong(self):
        self.assertIsNone(nama_kab(''))


class TestDesa(unittest.TestCase):
    def test_jumlah_data(self):
        total = sum(len(v) for v in cuaca_bmkg._muat().values())
        self.assertGreater(total, 80000)

    def test_cari_tunggal(self):
        h = cari_desa('Cempaka Putih Barat')
        self.assertEqual(len(h), 1)
        self.assertEqual(h[0]['kecamatan'], 'Cempaka Putih')

    def test_cari_dipersempit(self):
        semua = cari_desa('Sukamaju')
        bogor = cari_desa('Sukamaju', kab_kota='Kab. Bogor')
        self.assertGreater(len(semua), len(bogor))
        self.assertTrue(all(r['kab_kota'] == 'Kabupaten Bogor' for r in bogor))
        satu = cari_desa('Sukamaju', kab_kota='Kabupaten Bogor', kecamatan='Jonggol')
        self.assertEqual([r['kode'] for r in satu], ['32.01.06.2001'])


class TestAlamatOsm(unittest.TestCase):
    def test_cocok_resmi(self):
        h = cocokkan_alamat({'village': 'Sukamaju', 'suburb': 'Jonggol', 'county': 'Kabupaten Bogor',
                             'state': 'Jawa Barat', 'country_code': 'id'})
        self.assertTrue(h['resmi'])
        self.assertEqual(h['kode'], '32.01.06.2001')

    def test_kabupaten_vs_kota_nama_sama(self):
        # "Cikawao" ada di Kabupaten Bandung DAN Kota Bandung; OSM hanya menulis "Bandung".
        self.assertEqual(len(cari_desa('Cikawao')), 2)
        kab = cocokkan_alamat({'village': 'Cikawao', 'county': 'Bandung', 'country_code': 'id'})
        kota = cocokkan_alamat({'suburb': 'Cikawao', 'city': 'Bandung', 'country_code': 'id'})
        self.assertEqual(kab['kab_kota'], 'Kabupaten Bandung')
        self.assertEqual(kota['kab_kota'], 'Kota Bandung')
        # Tanpa petunjuk kabupaten/kota: tidak dipaksa memilih.
        self.assertFalse(cocokkan_alamat({'village': 'Cikawao', 'country_code': 'id'})['resmi'])

    def test_tidak_pasti(self):
        h = cocokkan_alamat({'village': 'Nama Yang Tidak Ada', 'country_code': 'id'})
        self.assertFalse(h['resmi'])
        self.assertIsNone(h['kode'])

    def test_luar_indonesia(self):
        self.assertIsNone(cocokkan_alamat({'village': 'Johor', 'country_code': 'my'}))
        self.assertIsNone(cocokkan_alamat(None))

    def test_reverse_wajib_user_agent(self):
        with self.assertRaises(ValueError):
            reverse(-6.2, 106.8, '')

    def test_reverse_dari_cache_tanpa_jaringan(self):
        cache = {'%.3f,%.3f' % (round(-6.176 / 0.004) * 0.004, round(106.866 / 0.004) * 0.004):
                 {'suburb': 'Cempaka Putih Barat', 'city': 'Jakarta Pusat', 'country_code': 'id'}}
        h = reverse(-6.176, 106.866, 'uji/1.0 (tes)', cache=cache)
        self.assertEqual(h['kode'], '31.71.05.1002')


def load_tests(loader, tests, ignore):
    tests.addTests(doctest.DocTestSuite(cuaca_bmkg))
    return tests


if __name__ == '__main__':
    unittest.main()
