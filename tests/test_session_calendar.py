import unittest
from dataclasses import replace
from datetime import date,datetime,timedelta,timezone
from aureon.session_calendar import Session,Calendar,AvailabilityClaim,calendar_digest,assess_daily_archive
from aureon.provider_archive import archive_provider_csv
from test_provider_archive import DAILY,source

def ts(day,hour):
    return datetime(2025,1,day,hour,tzinfo=timezone.utc)

class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.calendar=Calendar("invented venue","invented schedule","1",
            (Session(date(2025,1,3),ts(3,14),ts(3,21)),Session(date(2025,1,6),ts(6,14),ts(6,21))))
        self.m,self.h=archive_provider_csv(DAILY,profile="alphavantage_daily_v1",instrument="FIXTURE",
                                          interval=None,source=source("alphavantage"))
    def assess(self,claims=(),calendar=None,anchor=None):
        c=self.calendar if calendar is None else calendar
        return assess_daily_archive(DAILY,self.m,expected_manifest_digest=self.h,calendar=c,
                   expected_calendar_digest=calendar_digest(c) if anchor is None else anchor,claims=claims)
    def test_missing_availability(self):
        a=self.assess()
        self.assertTrue(a.covers_supplied_closed_sessions)
        self.assertEqual(len(a.unknown_availability),2)
        self.assertFalse(a.financial_admission)
    def test_claims_and_late(self):
        claims=(AvailabilityClaim(date(2025,1,3),ts(6,14),"declared first"),
                AvailabilityClaim(date(2025,1,6),ts(6,22),"declared second"))
        a=self.assess(claims)
        self.assertEqual(a.unknown_availability,())
        self.assertEqual(a.late_for_next_open,(date(2025,1,3),))
        self.assertFalse(a.financial_admission)
        self.assertEqual(a.evidence_digest,self.assess(claims[::-1]).evidence_digest)
        self.assertNotEqual(a.evidence_digest,self.assess().evidence_digest)
    def test_claim_chronology(self):
        for c in (AvailabilityClaim(date(2025,1,3),ts(3,20),"early"),
                  AvailabilityClaim(date(2025,1,4),ts(4,21),"unknown date"),
                  AvailabilityClaim(date(2025,1,3),datetime(2027,1,1,tzinfo=timezone.utc),"future")):
            with self.assertRaises(ValueError):self.assess((c,))
        c=AvailabilityClaim(date(2025,1,3),ts(3,22),"declared")
        with self.assertRaises(ValueError):self.assess((c,c))
    def test_explicit_missing_session(self):
        s=self.calendar.sessions
        c=replace(self.calendar,sessions=(s[0],Session(date(2025,1,4),ts(4,14),ts(4,21)),s[1]))
        a=self.assess(calendar=c)
        self.assertFalse(a.covers_supplied_closed_sessions)
        self.assertEqual(a.missing_sessions,(date(2025,1,4),))
    def test_calendar_anchor_and_coverage(self):
        with self.assertRaises(ValueError):self.assess(anchor="0"*64)
        with self.assertRaises(ValueError):self.assess(calendar=replace(self.calendar,sessions=self.calendar.sessions[:1]))
        with self.assertRaises(ValueError):calendar_digest(replace(self.calendar,sessions=self.calendar.sessions[::-1]))
    def test_overlap(self):
        s=self.calendar.sessions
        with self.assertRaises(ValueError):calendar_digest(replace(self.calendar,sessions=(s[0],Session(s[1].label,ts(3,20),ts(6,21)))))

    def test_future_not_missing(self):
        day=date(2026,1,2)
        t=datetime(2026,1,2,14,tzinfo=timezone.utc)
        c=replace(self.calendar,sessions=self.calendar.sessions+(Session(day,t,t+timedelta(hours=7)),))
        a=self.assess(calendar=c)
        self.assertTrue(a.covers_supplied_closed_sessions)
        self.assertEqual(a.missing_sessions,())
        self.assertEqual(a.not_yet_closed,(day,))
        self.assertEqual(a.no_next_open,())

    def test_available_boundaries_and_last(self):
        s=self.calendar.sessions
        claims=(AvailabilityClaim(s[0].label,s[1].opened_at-timedelta(microseconds=1),"fixture"),
                AvailabilityClaim(s[1].label,s[1].closed_at,"fixture"))
        a=self.assess(claims)
        self.assertEqual(a.late_for_next_open,())
        self.assertEqual(a.no_next_open,(s[1].label,))
        self.assertFalse(a.rights_declared)
        self.assertFalse(a.financial_admission)

    def test_session_and_claim_validation(self):
        s=self.calendar.sessions[0]
        for end in (s.opened_at,s.opened_at+timedelta(days=3)):
            with self.assertRaises(ValueError):Session(s.label,s.opened_at,end)
        with self.assertRaises(ValueError):
            self.assess((AvailabilityClaim(s.label,s.closed_at.replace(tzinfo=None),"fixture"),))
        with self.assertRaises(ValueError):self.assess([])
        self.assertNotEqual(calendar_digest(self.calendar),calendar_digest(replace(self.calendar,version="2")))
