import gzip
import os
import unittest

import app
from core import ReportError

SAMPLES = os.environ.get('JOBMAP_SAMPLES', os.path.expanduser('~/Downloads'))
FILES = ['2026.12.11 summary shipment.xls', '2026.12.11 invoice report.xls', '2026.11_receipt report.xls']


class Ungzip(unittest.TestCase):
    def test_plain_body_unchanged(self):
        self.assertEqual(app.ungzip(b'abc', None), b'abc')

    @unittest.skipUnless(all(os.path.exists(os.path.join(SAMPLES, f)) for f in FILES), 'sample .xls files not found')
    def test_real_files_come_back_byte_for_byte(self):
        raw = b''.join(open(os.path.join(SAMPLES, f), 'rb').read() for f in FILES)
        sent = gzip.compress(raw)
        self.assertLess(len(sent), 4_400_000)          # fits the Vercel limit
        self.assertEqual(app.ungzip(sent, '1'), raw)

    def test_damaged_upload_is_refused(self):
        z = bytearray(gzip.compress(b'x' * 10000))
        z[-6] ^= 0xFF                                   # flip bits in the CRC
        with self.assertRaises(ReportError):
            app.ungzip(bytes(z), '1')

    def test_bad_compressed_data_is_refused(self):
        z = bytearray(gzip.compress(b'hello world' * 100))
        z[10] = 0xFF                                    # invalid deflate block type -> zlib.error
        with self.assertRaises(ReportError):
            app.ungzip(bytes(z), '1')

    def test_zip_bomb_is_refused(self):
        with self.assertRaises(ReportError):
            app.ungzip(gzip.compress(b'\0' * (app.MAX_RAW + 1)), '1')
