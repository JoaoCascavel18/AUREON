"""Offline provider CSV profiles; archive only, never a financial admission adapter."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import re
from .data import Candle, validate_candles
from .engine import _decimal
from .evaluation import _decimal_text,_interval_us
from .historical import HistoricalSource, MAX_ROWS, MAX_RAW_BYTES, MAX_MANIFEST_BYTES, _sha,_anchor
from .provenance import _encode,_label,_parse_time,_unique_pairs,_parse_int,_reject_number

SCHEMA="aureon-provider-archive-v1"
PROFILES={
    "binance_spot_ms_v1":"binance",
    "binance_spot_us_v1":"binance",
    "kraken_ohlcvt_s_v1":"kraken",
    "alphavantage_daily_v1":"alphavantage",
}
EPOCH=datetime(1970,1,1,tzinfo=timezone.utc)
CHANGE=datetime(2025,1,1,tzinfo=timezone.utc)

@dataclass(frozen=True)
class ProviderRow:
    session_date: date|None
    opened_at: datetime|None
    closed_at: datetime|None
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

@dataclass(frozen=True)
class ProviderArchive:
    profile: str
    instrument: str
    interval: timedelta|None
    source: HistoricalSource
    rows: tuple[ProviderRow,...]
    raw_bytes: bytes
    raw_sha256: str
    normalized_sha256: str
    manifest_sha256: str

def _lines(raw):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_RAW_BYTES:
        raise ValueError("invalid raw size")
    try:
        s=raw.decode("ascii").replace("\r\n","\n")
    except UnicodeError as exc:
        raise ValueError("ASCII profile required") from exc
    if "\r" in s:
        raise ValueError("invalid newline")
    rows=s.split("\n")
    if rows[-1]=="":
        rows.pop()
    if not 1<=len(rows)<=MAX_ROWS+1 or any(not row for row in rows):
        raise ValueError("invalid row count")
    return rows

def _uint(s):
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,17})",s):
        raise ValueError("bounded unsigned integer required")
    return int(s)

def _epoch(s,scale):
    try:
        return EPOCH+timedelta(microseconds=_uint(s)*scale)
    except OverflowError as exc:
        raise ValueError("epoch outside datetime range") from exc

def _prices(cols):
    values=tuple(_decimal(x) for x in cols)
    o,h,l,c,v=values
    if min(o,h,l,c)<=0 or v<0 or l>min(o,c) or h<max(o,c) or l>h:
        raise ValueError("invalid OHLCV")
    return values

def _parse(raw,profile,interval,source):
    lines=_lines(raw)
    daily=profile=="alphavantage_daily_v1"
    if daily:
        if interval is not None or lines.pop(0)!="timestamp,open,high,low,close,volume":
            raise ValueError("daily profile requires date header and no fabricated interval")
    else:
        if type(interval) is not timedelta:
            raise ValueError("explicit crypto interval required")
        allowed=(1,3,5,15,30,60,120,240,360,480,720,1440,4320) if profile.startswith("binance") else (1,5,15,60,240,720,1440)
        if interval not in tuple(timedelta(minutes=x) for x in allowed) and not (profile.startswith("binance") and interval==timedelta(seconds=1)):
            raise ValueError("unsupported fixed interval")
    if not 1<=len(lines)<=MAX_ROWS:
        raise ValueError("invalid data row count")
    result=[]; candles=[]
    for line in lines:
        cols=line.split(",")
        count=6 if daily else 12 if profile.startswith("binance") else 7
        if len(cols)!=count or any(len(x)>128 for x in cols):
            raise ValueError("invalid provider row shape")
        values=_prices(cols[1:6])
        if daily:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",cols[0]):
                raise ValueError("session date required")
            d=date.fromisoformat(cols[0])
            if d>source.retrieved_at.date():
                raise ValueError("session label after declared retrieval date")
            result.append(ProviderRow(d,None,None,*values))
            continue
        scale=1000000 if profile.startswith("kraken") else 1000 if profile=="binance_spot_ms_v1" else 1
        opened=_epoch(cols[0],scale)
        try:
            closed=opened+interval
        except OverflowError as exc:
            raise ValueError("close outside datetime range") from exc
        if closed>source.retrieved_at:
            raise ValueError("close after declared retrieval")
        if profile.startswith("binance"):
            if (opened>=CHANGE)!=(scale==1):
                raise ValueError("wrong documented spot timestamp era")
            if _epoch(cols[6],scale)!=closed-timedelta(microseconds=scale):
                raise ValueError("inconsistent inclusive close timestamp")
            # Validate extra columns; preserve them verbatim in raw bytes.
            quote,trades,taker_base,taker_quote,ignored=_decimal(cols[7]),_uint(cols[8]),_decimal(cols[9]),_decimal(cols[10]),_decimal(cols[11])
            if min(quote,taker_base,taker_quote,ignored)<0 or taker_base>values[-1] or taker_quote>quote:
                raise ValueError("invalid auxiliary volume")
        elif _uint(cols[6])==0:
            raise ValueError("Kraken profile requires traded interval")
        candles.append(Candle(opened,closed,*values))
        result.append(ProviderRow(None,opened,closed,*values))
    if daily:
        dates=[r.session_date for r in result]
        if len(dates)>1 and not (all(a<b for a,b in zip(dates,dates[1:])) or all(a>b for a,b in zip(dates,dates[1:]))):
            raise ValueError("session dates must be strictly monotone")
    else:
        validate_candles(candles,instrument="VALIDATION",source="historical:provider",interval=interval)
    return tuple(result)

def _build(raw,profile,instrument,interval,source):
    if type(profile) is not str or profile not in PROFILES:
        raise ValueError("unknown provider profile")
    _label(instrument,"instrument")
    if type(source) is not HistoricalSource:
        raise TypeError("HistoricalSource required")
    source=HistoricalSource(**vars(source))
    if source.provider!=PROFILES[profile] or source.adjustment!="unadjusted":
        raise ValueError("provider or adjustment incompatible with profile")
    rows=_parse(raw,profile,interval,source)
    normalized={"schema":"aureon-provider-normalized-v1","profile":profile,"instrument":instrument,
                "interval_us":None if interval is None else _interval_us(interval),
                "rows":[[r.session_date.isoformat() if r.session_date else None,
                         r.opened_at.isoformat() if r.opened_at else None,
                         r.closed_at.isoformat() if r.closed_at else None,
                         *map(_decimal_text,(r.open,r.high,r.low,r.close,r.volume))]
                        for r in rows]}
    meta={**vars(source),"retrieved_at":source.retrieved_at.isoformat()}
    manifest={"schema":SCHEMA,"profile":profile,"instrument":instrument,
              "interval_us":normalized["interval_us"],"row_count":len(rows),
              "raw_size":len(raw),"raw_sha256":_sha(raw),"normalized_sha256":_sha(_encode(normalized)),
              "source":meta,"availability":"unknown","admission":"blocked"}
    m=_encode(manifest)
    if len(m)>MAX_MANIFEST_BYTES:
        raise ValueError("manifest too large")
    a=ProviderArchive(profile,instrument,interval,source,rows,raw,manifest["raw_sha256"],manifest["normalized_sha256"],_sha(m))
    return m,a

def archive_provider_csv(raw,*,profile,instrument,interval,source):
    """Return canonical manifest and digest. Preserve CSV bytes outside the manifest."""
    m,a=_build(raw,profile,instrument,interval,source)
    return m,a.manifest_sha256

def verify_provider_archive(raw,manifest,*,expected_manifest_digest):
    _anchor(expected_manifest_digest)
    if type(manifest) is not bytes or not 1<=len(manifest)<=MAX_MANIFEST_BYTES or _sha(manifest)!=expected_manifest_digest:
        raise ValueError("manifest anchor mismatch or size")
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_RAW_BYTES:
        raise ValueError("invalid raw size")
    try:
        m=json.loads(manifest.decode("ascii"),object_pairs_hook=_unique_pairs,
                     parse_int=_parse_int,parse_float=_reject_number,parse_constant=_reject_number)
    except (UnicodeError,RecursionError) as exc:
        raise ValueError("invalid manifest encoding") from exc
    if type(m) is not dict or set(m)!={"schema","profile","instrument","interval_us","row_count","raw_size","raw_sha256","normalized_sha256","source","availability","admission"} or m["schema"]!=SCHEMA:
        raise ValueError("invalid manifest fields")
    if type(m["raw_size"]) is not int or len(raw)!=m["raw_size"] or _sha(raw)!=_anchor(m["raw_sha256"]):
        raise ValueError("raw digest mismatch")
    _anchor(m["normalized_sha256"])
    us=m["interval_us"]
    if us is not None and (type(us) is not int or not 1<=us<=86400000000000):
        raise ValueError("invalid interval")
    meta=m["source"]
    if type(meta) is not dict or set(meta)!={"provider","dataset_reference","retrieved_at","price_unit","volume_unit","adjustment","rights_status","rights_reference","rights_note"}:
        raise ValueError("invalid source fields")
    source=HistoricalSource(**{**meta,"retrieved_at":_parse_time(meta["retrieved_at"])})
    rebuilt,a=_build(raw,m["profile"],m["instrument"],None if us is None else timedelta(microseconds=us),source)
    if rebuilt!=manifest or a.manifest_sha256!=expected_manifest_digest:
        raise ValueError("manifest reconstruction mismatch")
    return a
