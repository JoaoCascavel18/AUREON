"""Strict candle validation for synthetic and independently sourced data."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from collections.abc import Iterable

from .engine import _decimal as _number

def _utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("timezone-aware datetime required")
    return value.astimezone(timezone.utc)

@dataclass(frozen=True)
class Candle:
    opened_at: datetime
    closed_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

@dataclass(frozen=True)
class CandleSeries:
    instrument: str
    source: str
    interval: timedelta
    candles: tuple[Candle, ...]

def validate_candles(rows: Iterable[Candle], *, instrument: str, source: str,
                     interval: timedelta) -> CandleSeries:
    """Normalize to UTC and reject misalignment, missing bars, and invalid OHLCV.

    Source is a descriptive provenance label, not a proof of authenticity.
    Close time is the exclusive end of the bar; availability is not certified.
    The input is never sorted, deduplicated or filled silently.
    """
    if not isinstance(instrument, str) or not instrument.strip():
        raise ValueError("instrument required")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source required")
    if not isinstance(interval, timedelta) or interval <= timedelta(0):
        raise ValueError("positive interval required")
    normalized = []
    for row in rows:
        if not isinstance(row, Candle):
            raise TypeError("Candle required")
        start, end = _utc(row.opened_at), _utc(row.closed_at)
        if end - start != interval:
            raise ValueError("incorrect candle duration")
        if (start - datetime(1970,1,1,tzinfo=timezone.utc)) % interval:
            raise ValueError("candle outside UTC epoch grid")
        if normalized and start != normalized[-1].closed_at:
            raise ValueError("gap, overlap or out-of-order candle")
        o,h,l,c,v = map(_number, (row.open,row.high,row.low,row.close,row.volume))
        if min(o,h,l,c) <= 0 or v < 0:
            raise ValueError("nonpositive price or negative volume")
        if l > min(o,c) or h < max(o,c) or l > h:
            raise ValueError("inconsistent OHLC")
        normalized.append(Candle(start,end,o,h,l,c,v))
    if not normalized:
        raise ValueError("empty candle series")
    return CandleSeries(instrument.strip(),source.strip(),interval,tuple(normalized))
