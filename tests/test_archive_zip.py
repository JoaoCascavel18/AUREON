import unittest
from io import BytesIO
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED
from hashlib import sha256
from aureon.archive_zip import archive_provider_zip,verify_provider_zip
from aureon.historical import MAX_RAW_BYTES
from test_provider_archive import DAILY,source

def zfile(members):
    b=BytesIO()
    with ZipFile(b,"w",compression=ZIP_DEFLATED) as z:
        for name,data in members:z.writestr(name,data)
    return b.getvalue()

class ZipTests(unittest.TestCase):
    def make(self,raw):
        return archive_provider_zip(raw,profile="alphavantage_daily_v1",instrument="FIXTURE",
                                    interval=None,source=source("alphavantage"))
    def test_roundtrip(self):
        raw=zfile([("daily.csv",DAILY)])
        e,m,h=self.make(raw)
        a=verify_provider_zip(raw,e,m,expected_envelope_digest=h)
        self.assertEqual(a.original_zip,raw)
        self.assertEqual(a.archive.raw_bytes,DAILY)
        self.assertEqual(a.member_name,"daily.csv")
    def test_tampering(self):
        raw=zfile([("daily.csv",DAILY)]);e,m,h=self.make(raw)
        for args in ((raw+b"x",e,m),(raw,e+b" ",m),(raw,e,m+b" ")):
            with self.assertRaises(ValueError):verify_provider_zip(*args,expected_envelope_digest=h)
    def test_member_restrictions(self):
        for members in ([("../daily.csv",DAILY)],[("/daily.csv",DAILY)],[("nested/daily.csv",DAILY)],
                        [("daily.csv",DAILY),("other.csv",DAILY)],[("daily.txt",DAILY)],
                        [("daily.csv",b"x"*(MAX_RAW_BYTES+1))]):
            with self.assertRaises(ValueError):self.make(zfile(members))
    def test_symlink_and_invalid(self):
        i=ZipInfo("daily.csv");i.create_system=3;i.external_attr=0o120777<<16
        for raw in (b"not a zip",zfile([(i,DAILY)])):
            with self.assertRaises(ValueError):self.make(raw)

    def test_unsupported_flags_and_corruption(self):
        from struct import pack_into
        raw=zfile([("daily.csv",DAILY)])
        for mask in (1,0x40,0x2000):
            b=bytearray(raw)
            central=b.index(b"PK\x01\x02")
            pack_into("<H",b,6,mask)
            pack_into("<H",b,central+8,mask)
            with self.assertRaises(ValueError):self.make(bytes(b))
        b=bytearray(raw)
        central=b.index(b"PK\x01\x02")
        pack_into("<I",b,central+16,0)
        with self.assertRaises(ValueError):self.make(bytes(b))

    def test_envelope_and_zip_boundaries(self):
        from zipfile import ZIP_BZIP2
        raw=zfile([("daily.csv",DAILY)])
        for bad in (b"prefix"+raw,raw+b"suffix",zfile([]),zfile([("daily.csv",b"")])):
            with self.assertRaises(ValueError):self.make(bad)
        b=BytesIO()
        with ZipFile(b,"w",compression=ZIP_BZIP2) as z:z.writestr("daily.csv",DAILY)
        with self.assertRaises(ValueError):self.make(b.getvalue())
        b=BytesIO()
        with ZipFile(b,"w") as z:
            z.writestr("daily.csv",DAILY);z.comment=b"comment"
        with self.assertRaises(ValueError):self.make(b.getvalue())
        self.assertEqual(self.make(raw),self.make(raw))
