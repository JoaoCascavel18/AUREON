"""A14 offline historical CSV archival. Never authenticates sources or admits trades."""
from dataclasses import dataclass
from datetime import datetime,timedelta
from hashlib import sha256
from urllib.parse import urlsplit
import json
import re
from .data import Candle,CandleSeries,validate_candles
from .engine import _decimal
from .evaluation import _decimal_text,_interval_us
from .provenance import _encode,_label,_utc,_parse_time,_unique_pairs,_parse_int,_reject_number

MAX_ROWS=2048
MAX_RAW_BYTES=2_000_000
MAX_MANIFEST_BYTES=16384
SCHEMA="aureon-historical-archive-v1"
HEADER="opened_at,closed_at,open,high,low,close,volume,published_at"

def _sha(data):
    return sha256(data).hexdigest()

def _anchor(value):
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}",value):
        raise ValueError("canonical SHA-256 required")
    return value

def _https_reference(value):
    _label(value,"public reference URL")
    if not value.isascii() or any(c.isspace() for c in value) or "\\" in value:
        raise ValueError("plain public HTTPS URL required")
    u=urlsplit(value)
    if (u.scheme!="https" or not u.hostname or not u.netloc or u.username is not None
        or u.password is not None or u.query or u.fragment or "?" in value or "#" in value):
        raise ValueError("public HTTPS URL without credentials, query or fragment required")
    # Descriptive references only; syntactic restrictions do not authenticate a public host.
    if any(c in value for c in ("%",";")) or u.netloc.lower()!=u.hostname.lower():
        raise ValueError("encoded paths, parameters and explicit ports not supported")
    host=u.hostname.lower()
    labels=host.split(".")
    if (len(labels)<2 or not re.fullmatch(r"[a-z]{2,63}",labels[-1])
        or host.endswith((".localhost",".local",".internal"))
        or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",x) for x in labels)):
        raise ValueError("DNS-shaped HTTPS reference required")
    return value

@dataclass(frozen=True)
class HistoricalSource:
    provider: str
    dataset_reference: str
    retrieved_at: datetime
    price_unit: str
    volume_unit: str
    adjustment: str
    rights_status: str
    rights_reference: str
    rights_note: str

    def __post_init__(self):
        for name in ("provider","price_unit","volume_unit","adjustment","rights_note"):
            _label(getattr(self,name),name)
        _https_reference(self.dataset_reference)
        _utc(self.retrieved_at)
        if type(self.rights_status) is not str or self.rights_status not in (
            "unknown","declared_research_use","declared_redistribution"):
            raise ValueError("invalid declared rights status")
        if type(self.rights_reference) is not str:
            raise ValueError("invalid rights reference")
        if self.rights_reference:
            _https_reference(self.rights_reference)
        elif self.rights_status!="unknown":
            raise ValueError("a rights reference is required for a permission declaration")

@dataclass(frozen=True)
class HistoricalArchive:
    series: CandleSeries
    source: HistoricalSource
    published_at: tuple[datetime|None,...]
    raw_sha256: str
    normalized_sha256: str
    manifest_sha256: str
    raw_bytes: bytes

def _parse_csv(raw,instrument,source,interval):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_RAW_BYTES:
        raise ValueError("invalid raw CSV size")
    # Deliberately narrow portable profile: no quoting, BOM, whitespace or embedded newlines.
    try:
        text=raw.decode("ascii")
    except UnicodeError as exc:
        raise ValueError("ASCII historical CSV required") from exc
    text=text.replace("\r\n","\n")
    if "\r" in text:
        raise ValueError("invalid newline")
    lines=text.split("\n")
    if lines[-1]=="":
        lines.pop()
    if not lines or lines[0]!=HEADER or not 1<=len(lines)-1<=MAX_ROWS:
        raise ValueError("invalid CSV header or row count")
    rows=[];publication=[]
    for line in lines[1:]:
        cols=line.split(",")
        if len(cols)!=8 or any(len(x)>128 for x in cols):
            raise ValueError("invalid CSV row shape")
        start,end=map(_parse_time,cols[:2])
        values=tuple(_decimal(x) for x in cols[2:7])
        t=_parse_time(cols[7]) if cols[7] else None
        if end>source.retrieved_at or (t is not None and not end<=t<=source.retrieved_at):
            raise ValueError("publication or candle outside declared retrieval chronology")
        rows.append(Candle(start,end,*values))
        publication.append(t)
    return validate_candles(rows,instrument=instrument,source="historical:"+source.provider,
                            interval=interval),tuple(publication)

def _build(raw,instrument,interval,source):
    _label(instrument,"instrument")
    if type(interval) is not timedelta or not 1<=_interval_us(interval)<=86400000000000:
        raise ValueError("invalid interval")
    if type(source) is not HistoricalSource:
        raise TypeError("HistoricalSource required")
    source=HistoricalSource(**vars(source))
    s,pub=_parse_csv(raw,instrument,source,interval)
    normalized={"schema":"aureon-historical-normalized-v1","instrument":s.instrument,
                "source":s.source,"interval_us":_interval_us(s.interval),
                "rows":[[c.opened_at.isoformat(),c.closed_at.isoformat(),
                         *map(_decimal_text,(c.open,c.high,c.low,c.close,c.volume)),
                         None if t is None else t.isoformat()]
                        for c,t in zip(s.candles,pub,strict=True)]}
    meta={**vars(source),"retrieved_at":source.retrieved_at.isoformat()}
    manifest={"schema":SCHEMA,"kind":"historical_archive_only",
              "instrument":instrument,"interval_us":_interval_us(interval),
              "row_count":len(s.candles),"start":s.candles[0].opened_at.isoformat(),
              "end":s.candles[-1].closed_at.isoformat(),"raw_bytes":len(raw),
              "raw_sha256":_sha(raw),"normalized_sha256":_sha(_encode(normalized)),
              "known_publication_count":sum(t is not None for t in pub),
              "source":meta,"admission":"blocked; no authenticated availability or rights",
              "format":"strict_ascii_ohlcv_csv_v1"}
    manifest_bytes=_encode(manifest)
    if len(manifest_bytes)>MAX_MANIFEST_BYTES:
        raise ValueError("manifest too large")
    a=HistoricalArchive(s,source,pub,manifest["raw_sha256"],manifest["normalized_sha256"],
                        _sha(manifest_bytes),raw)
    return manifest_bytes,a

def archive_historical_csv(raw,*,instrument,interval,source):
    """Return canonical manifest bytes and SHA-256. Retain the original raw bytes separately."""
    manifest,archive=_build(raw,instrument,interval,source)
    return manifest,archive.manifest_sha256

def verify_historical_archive(raw,manifest,*,expected_manifest_digest):
    """Verify raw bytes and rederive all normalized data against a caller-held anchor."""
    _anchor(expected_manifest_digest)
    if type(manifest) is not bytes or not 1<=len(manifest)<=MAX_MANIFEST_BYTES:
        raise ValueError("invalid manifest size")
    if _sha(manifest)!=expected_manifest_digest:
        raise ValueError("manifest anchor mismatch")
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_RAW_BYTES:
        raise ValueError("invalid raw CSV size")
    try:
        m=json.loads(manifest.decode("ascii"),object_pairs_hook=_unique_pairs,
                     parse_int=_parse_int,parse_float=_reject_number,parse_constant=_reject_number)
    except (UnicodeError,RecursionError) as exc:
        raise ValueError("invalid manifest encoding") from exc
    if type(m) is not dict or set(m)!={"schema","kind","instrument","interval_us","row_count","start","end",
        "raw_bytes","raw_sha256","normalized_sha256","known_publication_count","source","admission","format"}:
        raise ValueError("invalid manifest fields")
    if m["schema"]!=SCHEMA or m["kind"]!="historical_archive_only":
        raise ValueError("invalid archive schema")
    if type(m["raw_bytes"]) is not int or len(raw)!=m["raw_bytes"] or _sha(raw)!=_anchor(m["raw_sha256"]):
        raise ValueError("raw file digest or length mismatch")
    _anchor(m["normalized_sha256"])
    if type(m["interval_us"]) is not int or not 1<=m["interval_us"]<=86400000000000:
        raise ValueError("invalid manifest interval")
    meta=m["source"]
    if type(meta) is not dict or set(meta)!={"provider","dataset_reference","retrieved_at","price_unit",
                                             "volume_unit","adjustment","rights_status","rights_reference","rights_note"}:
        raise ValueError("invalid source fields")
    source=HistoricalSource(**{**meta,"retrieved_at":_parse_time(meta["retrieved_at"])})
    rebuilt,archive=_build(raw,m["instrument"],timedelta(microseconds=m["interval_us"]),source)
    if rebuilt!=manifest or archive.manifest_sha256!=expected_manifest_digest:
        raise ValueError("manifest reconstruction mismatch")
    return archive
