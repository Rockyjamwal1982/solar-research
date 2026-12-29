import datetime as dt
from app import ingest as I
def test_silso_missing_is_none_not_zero():
    r = I.parse_silso("1818;01;01;1818.001;  -1; -1.0;   0;1\n1964;10;05;1964.760;   0;  0.0;  13;1\n2026;11;30;2026.914;  48;  5.3;  22;0", "daily"); assert r[0][2] is None and r[1][2] == 0 and r[2][2] == 48 and r[2][5] is True and r[0][4] is None
def test_flare_tenths_and_whole_numbers():
    a = I.parse_ncei_flare("31777050101  0001 0039 0031 N06E34SXI                      X 17    GOES 9.2E-02 10715 0501 3.5 2.1E+04"); assert a["goes_class"] == "X1.7" and a["region"] == 10715 and a["location"] == "N06E34" and a["peak_time"] == dt.datetime(2005, 1, 1, 0, 31, tzinfo=I.UTC)
    b = I.parse_ncei_flare("31777751116  0540E0617 0551                                M 1     GOES           667 751119.9"); assert b["goes_class"] == "M1.0" and b["letter"] == "M"      # before mid-1980: whole classes
def test_flare_past_midnight():
    x = I.parse_ncei_flare("31777890101  2350 0020 0005 S21W53SF                       M 14    GOES          5292 881228.3"); assert x["peak_time"].day == 2 and x["end_time"].day == 2 and x["goes_class"] == "M1.4"
def test_unusable_flare_lines_are_dropped(): assert I.parse_ncei_flare("garbage") is None and I.parse_hek(dict(fl_goescls="", event_peaktime="2024-01-01T00:00:00")) is None
def test_goes16_harmonisation():
    f = lambda y: dict(peak_time=dt.datetime(y, 6, 1, tzinfo=I.UTC), flux=1.2e-4); a, b = I.harmonise([f(2015), f(2024)]); assert a["letter_h"] == "X" and b["letter_h"] == "M" and abs(b["flux_h"] - 8.4e-5) < 1e-9
def test_g_scale(): assert [I.g_level(x) for x in (4.333, 4.667, 5.667, 6.667, 7.667, 8.667, 9.0)] == [0, 1, 2, 3, 4, 4, 5] and I.g_level(None) is None
def test_cdaw():
    x = I.parse_cdaw("2024/05/10  07:12:05    Halo    360    953    934     972    980      3.3*   -------    -------    170   Poor Event"); assert x["halo"] and x["speed"] == 953 and x["width"] == 360 and x["mass_g"] is None and x["accel"] == 3.3; assert I.parse_cdaw(" Date       Time") is None
def test_cycles(): assert I.cycle_of(dt.date(1964, 9, 30)) is None and I.cycle_of(dt.date(1989, 3, 13)) == 22 and I.cycle_of(dt.date(2026, 1, 1)) == 25 and 0 <= I.phase_of(dt.date(2014, 4, 1)) <= 1
def test_storms_join_within_a_day():
    import pandas as pd
    t = pd.date_range("2024-05-10", periods=40, freq="3h", tz="UTC"); k = [2.] * 40; k[3] = 5.; k[6] = 9.; k[30] = 6.; s = I.find_storms(pd.DataFrame(dict(time=t, kp=k, ap=[10] * 40))); assert len(s) == 2 and s[0]["g_level"] == 5 and s[1]["g_level"] == 2
def test_eisn():
    from app.live import f_eisn; assert f_eisn("2026, 12, 29, 2026.993,  80,   5.8,   8,  13,\n") == [dict(d="2026-12-29", v=80.0)]
def test_superseded_hek_entries_lose():
    a = lambda c, p, rev: dict(fl_goescls=c, event_starttime="2024-05-08T21:08:00", event_peaktime=p, kb_archivid=f"ivo://x/FL_SWPC_{rev}_20240508210800"); r = I.latest_revisions([a("X9.0", "2024-05-08T21:40:00", "20240508_235335"), a("X1.0", "2024-05-08T21:40:00", "20241031_001229"), a("X1.0", "2024-05-08T21:40:00", "20241031_001232"), a("M5.3", "2024-05-08T21:20:00", "20240509_000000")]); assert sorted(x["fl_goescls"] for x in r) == ["M5.3", "X1.0"]
