"""A13 synthetic provenance bundles with externally held integrity anchors.

No network, filesystem access, source authentication or real-market admission.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
import re
from .data import Candle, CandleSeries
from .evaluation import _validated, dataset_digest, _decimal_text, _interval_us

MAX_ROWS=2048
MAX_BYTES=2_000_000
SCHEMA="aureon-synthetic-bundle-v1"

def _encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")

def _digest(data):
    return sha256(data).hexdigest()

def _label(value, name):
    if (type(value) is not str or not 1<=len(value)<=256 or value!=value.strip()
        or not value.isprintable()):
        raise ValueError("invalid "+name)
    return value

def _utc(value):
    if type(value) is not datetime or value.tzinfo is not timezone.utc or value.fold!=0:
        raise ValueError("canonical UTC datetime required")
    return value

def _parse_time(value):
    if type(value) is not str or len(value)>40:
        raise ValueError("invalid UTC timestamp")
    t=datetime.fromisoformat(value)
    _utc(t)
    if t.isoformat()!=value:
        raise ValueError("noncanonical timestamp")
    return t

@dataclass(frozen=True)
class Provenance:
    generator: str
    generator_version: str
    price_unit: str
    volume_unit: str
    rights_note: str
    availability_mode: str="modeled_close"

    def __post_init__(self):
        for name in ("generator","generator_version","price_unit","volume_unit","rights_note"):
            _label(getattr(self,name),name)
        if type(self.availability_mode) is not str or self.availability_mode not in ("modeled_close","modeled_delay"):
            raise ValueError("unsupported availability mode")

@dataclass(frozen=True)
class SyntheticBundle:
    series: CandleSeries
    provenance: Provenance
    availability: tuple[datetime,...]
    manifest_digest: str
    payload_digest: str
    dataset_digest: str

def _admit(series, provenance, availability):
    if type(series) is not CandleSeries or type(series.candles) is not tuple:
        raise TypeError("CandleSeries with tuple rows required")
    if not 1<=len(series.candles)<=MAX_ROWS:
        raise ValueError("row count outside provenance domain")
    _label(series.instrument,"instrument")
    _label(series.source,"source")
    s=_validated(series)
    if not 1<=_interval_us(s.interval)<=86400000000000:
        raise ValueError("interval outside provenance domain")
    if type(provenance) is not Provenance:
        raise TypeError("Provenance required")
    p=Provenance(**vars(provenance))
    if type(availability) is not tuple or len(availability)!=len(s.candles):
        raise ValueError("one modeled availability timestamp per candle required")
    last=None
    for c,t in zip(s.candles,availability,strict=True):
        _utc(t)
        if t<c.closed_at or (last is not None and t<last):
            raise ValueError("availability before close or out of order")
        if p.availability_mode=="modeled_close" and t!=c.closed_at:
            raise ValueError("modeled_close requires exact candle close")
        last=t
    return s,p

def create_bundle(series,provenance,availability):
    """Produce canonical bytes and a manifest SHA-256 for separate preservation."""
    s,p=_admit(series,provenance,availability)
    rows=[[c.opened_at.isoformat(),c.closed_at.isoformat(),
           *map(_decimal_text,(c.open,c.high,c.low,c.close,c.volume)),t.isoformat()]
          for c,t in zip(s.candles,availability,strict=True)]
    payload={"rows":rows}
    manifest={"schema":SCHEMA,"kind":"synthetic","instrument":s.instrument,
              "source":s.source,"interval_us":_interval_us(s.interval),
              "row_count":len(rows),"start":s.candles[0].opened_at.isoformat(),
              "end":s.candles[-1].closed_at.isoformat(),
              "first_availability":availability[0].isoformat(),"last_availability":availability[-1].isoformat(),
              "provenance":vars(p),"dataset_sha256":dataset_digest(s),
              "payload_sha256":_digest(_encode(payload)),
              "authentication":"none; modeled availability and declared rights only"}
    anchor=_digest(_encode(manifest))
    raw=_encode({"manifest":manifest,"payload":payload})
    if len(raw)>MAX_BYTES:
        raise ValueError("bundle too large")
    return raw,anchor

def _unique_pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k]=v
    return result

def _parse_int(value):
    if len(value)>20:
        raise ValueError("oversized JSON integer")
    return int(value)

def _reject_number(value):
    raise ValueError("noninteger JSON number not allowed")

def verify_bundle(raw,*,expected_manifest_digest):
    """Verify canonical bytes against an independently preserved manifest anchor.

    A digest authenticates neither the author nor the time of data availability.
    """
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_BYTES:
        raise ValueError("invalid bundle byte length")
    if type(expected_manifest_digest) is not str or not re.fullmatch(r"[0-9a-f]{64}",expected_manifest_digest):
        raise ValueError("expected manifest digest required")
    try:
        obj=json.loads(raw.decode("ascii"),object_pairs_hook=_unique_pairs,
                       parse_int=_parse_int,parse_float=_reject_number,parse_constant=_reject_number)
    except (UnicodeError,RecursionError) as exc:
        raise ValueError("invalid bundle encoding") from exc
    if type(obj) is not dict or set(obj)!={"manifest","payload"}:
        raise ValueError("invalid bundle envelope")
    m,payload=obj["manifest"],obj["payload"]
    if type(m) is not dict or type(payload) is not dict or set(payload)!={"rows"}:
        raise ValueError("invalid manifest or payload")
    if m.get("schema")!=SCHEMA or m.get("kind")!="synthetic":
        raise ValueError("synthetic bundle required")
    required={"schema","kind","instrument","source","interval_us","row_count","start","end",
              "first_availability","last_availability","provenance","dataset_sha256","payload_sha256","authentication"}
    if set(m)!=required or type(m["interval_us"]) is not int or not 1<=m["interval_us"]<=86400000000000:
        raise ValueError("invalid manifest fields or interval")
    for name in ("schema","kind","instrument","source","authentication"):
        _label(m[name],name)
    for name in ("start","end","first_availability","last_availability"):
        _parse_time(m[name])
    for name in ("dataset_sha256","payload_sha256"):
        if type(m[name]) is not str or not re.fullmatch(r"[0-9a-f]{64}",m[name]):
            raise ValueError("invalid digest field")
    rows=payload["rows"]
    if type(rows) is not list or not 1<=len(rows)<=MAX_ROWS or type(m["row_count"]) is not int or m["row_count"]!=len(rows):
        raise ValueError("invalid row count")
    if type(m["provenance"]) is not dict or set(m["provenance"])!={"generator","generator_version","price_unit","volume_unit","rights_note","availability_mode"}:
        raise ValueError("invalid provenance fields")
    provenance=Provenance(**m["provenance"])
    for row in rows:
        if type(row) is not list or len(row)!=8 or any(type(v) is not str or len(v)>128 for v in row):
            raise ValueError("invalid row encoding")
    if _digest(_encode(m))!=expected_manifest_digest:
        raise ValueError("manifest anchor mismatch")
    if _digest(_encode(payload))!=m.get("payload_sha256"):
        raise ValueError("payload digest mismatch")
    candles=[];availability=[]
    for row in rows:
        if any(not re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:[.][0-9]+)?",v) for v in row[2:7]):
            raise ValueError("plain decimal required")
        candles.append(Candle(_parse_time(row[0]),_parse_time(row[1]),*map(Decimal,row[2:7])))
        availability.append(_parse_time(row[7]))
    s=CandleSeries(m["instrument"],m["source"],timedelta(microseconds=m["interval_us"]),tuple(candles))
    avail=tuple(availability)
    canonical,anchor=create_bundle(s,provenance,avail)
    if canonical!=raw or anchor!=expected_manifest_digest:
        raise ValueError("bundle is not canonical or metadata inconsistent")
    return SyntheticBundle(_validated(s),provenance,avail,anchor,m["payload_sha256"],m["dataset_sha256"])

def admit_close_research(bundle_bytes,*,expected_manifest_digest):
    """Only exact modeled-close availability is eligible for current engines."""
    b=verify_bundle(bundle_bytes,expected_manifest_digest=expected_manifest_digest)
    if b.provenance.availability_mode!="modeled_close":
        raise ValueError("delayed data incompatible with current close-based engines")
    return b.series
