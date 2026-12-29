# Status and test report, 30 December 2026

## Tests

| Area | Result |
|---|---|
| Server, database, API, sign-in, roles, statistics, reports, astronomy | 170 of 170 passed |
| Interface units, and the no-server version compared with the server | 64 of 64 passed |
| All 20 modules in Chrome at 1440 and 390 px | No script errors, no sideways scrolling |
| Clean install in Docker with TimescaleDB and HTTPS | Passed twice, identical results, 4 to 5 minutes |
| Daily update on existing data | Passed |
| Backup, deliberate deletion, restore | Passed |

## Version 1.1.0: the no-server version

| Check | Result |
|---|---|
| Whole daily job from an empty database, with downloads | Passed, 4½ minutes |
| The same job from a clean copy of the repository | Passed, identical data signature and results |
| 41 page requests, 12 live feeds, 4 table downloads against the server | Same answers |
| 25 calculations run in Chrome with the browser calculator | Same answers; peak times within 90 seconds, p-values within 0.001 |
| All 20 modules in Chrome, phone and computer, in a subfolder | No script errors, no sideways scrolling |
| A source that does not answer; missing rows; a vanished hypothesis; a mistake in hypotheses.json | Last good file kept, or update refused, as intended |

Not tested: the run on GitHub's own computers (needs the owner's account), iPhone Safari, Firefox.

**Fault found and corrected in 1.1.0.** In 1.0.0 the server's web pages used the Fagan–Bradley ayanāṃśa (0.88° more than Lahiri), because the ephemeris library forgets its setting in each new thread. This affected sidereal positions on the planet pages, and solar-ingress dates and tests started from a page, by about one day. Stored positions, the matrix and the registered hypotheses were calculated correctly and did not change. Two tests now guard against it.

**Astronomy against NASA JPL Horizons**, 72 positions from 1964 to 2031. Largest differences: Moon 0.3″, Uranus 0.11″, all others under 0.1″ in longitude and right ascension.

**Data against published values:** March 1989 storm Dst −589 nT; cycle maxima 156.6, 232.9, 212.5, 180.3 and 116.4 for cycles 20 to 24. All 293 flares of M5 and above since June 2017 were compared with NOAA's daily reports. Four differed. Three were superseded entries, now removed. One (X3.4, 15 May 2024) was not found in the report for that day and is kept as archived.

## Implemented and tested

All 20 modules; import of SILSO, GFZ, NASA OMNI, Kyoto (through OMNI and NOAA), NOAA/NCEI, HEK, CDAW and DONKI; live NOAA feeds; planetary engine; configuration search; all twelve statistical methods; correlation matrix; historical comparison; timeline; hypothesis register; 21 classical references; reports in PDF, Excel, CSV and JSON; five roles; audit log; rate limits; backups.

## Implemented, not tested in real use

- A certificate from Let's Encrypt for the real address (tested with a local certificate).
- WordPress sign-on (the platform's side is tested; the website's side is not written).
- iPhone Safari and Firefox.
- Load from many visitors at once.

## Pending: needs the owner

1. A VPS and the DNS record for research.vedicsiddhanta.in.
2. The decision on the Swiss Ephemeris licence.
3. A scholar's check of the Sanskrit against a printed edition. Seven entries carry a working translation made for this platform.
4. Editions of any Medinī Jyotiṣa text or commentary to be included. None was supplied, so none is quoted.

## Limits of the data

- No GOES flares before September 1975 and no CME catalogue before 1996.
- Solar wind coverage is 62–77% in cycles 20 to 22.
- The CDAW catalogue currently ends on 31 August 2026.
- SILSO's archived daily numbers run to the end of the previous month. The dashboard shows its daily estimate meanwhile.
- 200 of the earliest flares have a letter but no number, and are stored at the lowest value of the class.
