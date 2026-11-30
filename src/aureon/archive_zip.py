"""Bounded in-memory ZIP envelope for a single provider CSV; never extracts to disk."""
from dataclasses import dataclass
from io import BytesIO
from zipfile import ZipFile, BadZipFile, ZIP_STORED, ZIP_DEFLATED
import stat
from zlib import error as ZlibError
import re
from .historical import MAX_RAW_BYTES,MAX_MANIFEST_BYTES,_sha,_anchor
from .provenance import _encode
from .provider_archive import ProviderArchive,archive_provider_csv,verify_provider_archive

MAX_ZIP_BYTES=2_100_000

@dataclass(frozen=True)
class VerifiedZip:
    original_zip: bytes
    member_name: str
    archive: ProviderArchive
    envelope_digest: str

def _member(raw):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_ZIP_BYTES:
        raise ValueError("invalid ZIP size")
    # Narrow profile: no prepended executable or trailing bytes / archive comment.
    if not raw.startswith(b"PK\x03\x04") or raw[-22:-18]!=b"PK\x05\x06" or raw[-2:]!=b"\x00\x00":
        raise ValueError("unsupported ZIP boundary or comment")
    try:
        with ZipFile(BytesIO(raw)) as z:
            infos=z.infolist()
            if len(infos)!=1 or z.comment:
                raise ValueError("one CSV member required")
            i=infos[0]
            if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,150}\.csv",i.filename)
                or i.orig_filename!=i.filename or i.is_dir()
                or i.flag_bits & ~0x0808 or i.extra or i.comment or i.header_offset!=0
                or i.compress_type not in (ZIP_STORED,ZIP_DEFLATED)
                or not 1<=i.file_size<=MAX_RAW_BYTES
                or not 1<=i.compress_size<=MAX_ZIP_BYTES
                or stat.S_IFMT(i.external_attr>>16) not in (0,stat.S_IFREG)):
                raise ValueError("unsupported ZIP member")
            with z.open(i) as f:
                data=f.read(MAX_RAW_BYTES+1)
                if len(data)!=i.file_size or len(data)>MAX_RAW_BYTES or f.read(1):
                    raise ValueError("ZIP member size mismatch")
            return i.filename,data
    except (BadZipFile,RuntimeError,NotImplementedError,EOFError,OSError,ZlibError) as exc:
        raise ValueError("invalid ZIP member") from exc

def archive_provider_zip(raw,*,profile,instrument,interval,source):
    name,csv=_member(raw)
    manifest,digest=archive_provider_csv(csv,profile=profile,instrument=instrument,interval=interval,source=source)
    envelope=_encode({"schema":"aureon-provider-zip-v1","zip_sha256":_sha(raw),"zip_size":len(raw),
                      "member":name,"member_sha256":_sha(csv),"member_size":len(csv),
                      "provider_manifest_sha256":digest})
    return envelope,manifest,_sha(envelope)

def verify_provider_zip(raw,envelope,manifest,*,expected_envelope_digest):
    _anchor(expected_envelope_digest)
    if type(envelope) is not bytes or len(envelope)>4096 or _sha(envelope)!=expected_envelope_digest:
        raise ValueError("envelope anchor mismatch")
    if type(manifest) is not bytes or not 1<=len(manifest)<=MAX_MANIFEST_BYTES:
        raise ValueError("manifest bytes required")
    name,csv=_member(raw)
    expected=_encode({"schema":"aureon-provider-zip-v1","zip_sha256":_sha(raw),"zip_size":len(raw),
                      "member":name,"member_sha256":_sha(csv),"member_size":len(csv),
                      "provider_manifest_sha256":_sha(manifest)})
    if expected!=envelope:
        raise ValueError("ZIP envelope reconstruction mismatch")
    a=verify_provider_archive(csv,manifest,expected_manifest_digest=_sha(manifest))
    return VerifiedZip(raw,name,a,expected_envelope_digest)
