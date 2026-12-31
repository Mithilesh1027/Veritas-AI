from datetime import datetime, timedelta, timezone
from phase5 import Evidence, Stance, Source

T0 = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)

def at(hours=0):
    return T0 + timedelta(hours=hours)

def ev(i, claim="c1", src="s1", text="x", stance=Stance.SUPPORTS, hours=None, cites=()):
    return Evidence(i, claim, src, text, stance, at(hours) if hours is not None else None, cites=tuple(cites))

ARTICLE = ("City officials confirmed on Monday that the new bridge will open to traffic next spring "
           "after inspectors completed the final structural review of the main span")
