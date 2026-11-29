"""Explicit session and availability evidence: diagnostic only, never trading admission."""
from dataclasses import dataclass
from datetime import date,datetime,timedelta
from .historical import _sha,_anchor,MAX_ROWS
from .provenance import _encode,_label,_utc
from .provider_archive import verify_provider_archive

@dataclass(frozen=True)
class Session:
    label: date
    opened_at: datetime
    closed_at: datetime
    def __post_init__(self):
        if type(self.label) is not date:
            raise ValueError("session date required")
        _utc(self.opened_at);_utc(self.closed_at)
        if not timedelta(0)<self.closed_at-self.opened_at<=timedelta(days=2):
            raise ValueError("invalid session chronology")

@dataclass(frozen=True)
class Calendar:
    venue: str
    reference: str
    version: str
    sessions: tuple[Session,...]

def calendar_digest(calendar):
    if type(calendar) is not Calendar:
        raise TypeError("Calendar required")
    for x in (calendar.venue,calendar.reference,calendar.version):
        _label(x,"calendar metadata")
    s=calendar.sessions
    if type(s) is not tuple or not 1<=len(s)<=MAX_ROWS:
        raise ValueError("invalid session count")
    for x in s:
        if type(x) is not Session:
            raise TypeError("Session required")
        Session(x.label,x.opened_at,x.closed_at)
    if any(a.label>=b.label or a.closed_at>b.opened_at for a,b in zip(s,s[1:])):
        raise ValueError("unordered, duplicate or overlapping sessions")
    return _sha(_encode({"schema":"aureon-explicit-calendar-v1","venue":calendar.venue,
                         "reference":calendar.reference,"version":calendar.version,
                         "sessions":[[x.label.isoformat(),x.opened_at.isoformat(),x.closed_at.isoformat()] for x in s]}))

@dataclass(frozen=True)
class AvailabilityClaim:
    session_date: date
    available_at: datetime
    reference: str

@dataclass(frozen=True)
class HistoricalReadiness:
    manifest_digest: str
    calendar_digest: str
    covers_supplied_closed_sessions: bool
    missing_sessions: tuple[date,...]
    not_yet_closed: tuple[date,...]
    no_next_open: tuple[date,...]
    unknown_availability: tuple[date,...]
    late_for_next_open: tuple[date,...]
    rights_declared: bool
    evidence_digest: str
    financial_admission: bool=False

def assess_daily_archive(raw,manifest,*,expected_manifest_digest,calendar,expected_calendar_digest,claims=()):
    """Match daily labels to caller-supplied sessions; never authenticate claims."""
    a=verify_provider_archive(raw,manifest,expected_manifest_digest=expected_manifest_digest)
    if a.profile!="alphavantage_daily_v1":
        raise ValueError("daily session archive required")
    _anchor(expected_calendar_digest)
    d=calendar_digest(calendar)
    if d!=expected_calendar_digest:
        raise ValueError("calendar anchor mismatch")
    by_date={x.label:x for x in calendar.sessions}
    labels={x.session_date for x in a.rows}
    if not labels<=by_date.keys():
        raise ValueError("archive contains dates outside explicit calendar")
    for label in labels:
        if by_date[label].closed_at>a.source.retrieved_at:
            raise ValueError("session close after retrieval")
    closed={x.label for x in calendar.sessions if x.closed_at<=a.source.retrieved_at}
    missing=tuple(sorted(closed-labels))
    future=tuple(sorted(by_date.keys()-closed))
    no_next=(calendar.sessions[-1].label,) if calendar.sessions[-1].label in labels else ()
    if type(claims) is not tuple or len(claims)>MAX_ROWS:
        raise ValueError("invalid availability claims")
    declared={}
    for c in claims:
        if type(c) is not AvailabilityClaim or type(c.session_date) is not date:
            raise ValueError("invalid availability claim")
        _utc(c.available_at);_label(c.reference,"availability reference")
        if c.session_date not in labels or c.session_date in declared:
            raise ValueError("unknown or duplicate claim date")
        if not by_date[c.session_date].closed_at<=c.available_at<=a.source.retrieved_at:
            raise ValueError("availability outside close/retrieval interval")
        declared[c.session_date]=c
    unknown=tuple(sorted(labels-declared.keys()))
    late=tuple(x.label for x,n in zip(calendar.sessions,calendar.sessions[1:])
               if x.label in declared and declared[x.label].available_at>=n.opened_at)
    evidence=_sha(_encode({"schema":"aureon-availability-assessment-v1","archive":a.manifest_sha256,
        "calendar":d,"claims":[[k.isoformat(),v.available_at.isoformat(),v.reference] for k,v in sorted(declared.items())]}))
    return HistoricalReadiness(a.manifest_sha256,d,not missing,missing,future,no_next,unknown,late,
                               a.source.rights_status in ("declared_research_use","declared_redistribution"),evidence)
