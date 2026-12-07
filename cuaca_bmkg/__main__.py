# -*- coding: utf-8 -*-
"""Pakai dari baris perintah:

  python -m cuaca_bmkg cari "Cempaka Putih Barat"
  python -m cuaca_bmkg kab "Kab. Bekasi"
  python -m cuaca_bmkg titik -6.1755 106.8275 --ua "aplikasi-saya/1.0 (https://contoh.id)"
  python -m cuaca_bmkg cuaca -6.1755 106.8275 --ua "aplikasi-saya/1.0 (https://contoh.id)"
"""
import argparse, json, sys

from . import cari_desa, cuaca, nama_kab, reverse


def main(argv=None):
    p = argparse.ArgumentParser(prog='cuaca_bmkg', description='Cuaca BMKG dan wilayah resmi Indonesia dari titik atau nama.')
    sub = p.add_subparsers(dest='perintah', required=True)
    c = sub.add_parser('cari', help='cari desa/kelurahan berdasarkan nama')
    c.add_argument('nama'); c.add_argument('--kab'); c.add_argument('--kec')
    k = sub.add_parser('kab', help='tentukan kabupaten atau kota dari nama OSM')
    k.add_argument('nama'); k.add_argument('--tipe', help="addresstype OSM, mis. county / city")
    t = sub.add_parser('titik', help='titik -> wilayah resmi (memanggil Nominatim)')
    t.add_argument('lat', type=float); t.add_argument('lng', type=float)
    t.add_argument('--ua', required=True, help='User-Agent: nama aplikasi + kontak Anda')
    w = sub.add_parser('cuaca', help='titik -> prakiraan cuaca BMKG (memanggil Nominatim + BMKG)')
    w.add_argument('lat', type=float); w.add_argument('lng', type=float)
    w.add_argument('--ua', required=True, help='User-Agent: nama aplikasi + kontak Anda')
    a = p.parse_args(argv)
    if a.perintah == 'cari':
        hasil = cari_desa(a.nama, a.kab, a.kec)
    elif a.perintah == 'kab':
        hasil = nama_kab(a.nama, a.tipe)
    elif a.perintah == 'titik':
        hasil = reverse(a.lat, a.lng, a.ua)
    else:
        hasil = cuaca(a.lat, a.lng, a.ua)
    json.dump(hasil, sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == '__main__':
    main()
