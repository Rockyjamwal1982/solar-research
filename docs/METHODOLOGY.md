# Methodology

**Observations.** Each source file is archived unchanged under its checksum. Sentinel values become NULL and are never filled. A day counts as "no flares" only inside the period the catalogue covers. CDAW silences longer than 14 days are treated as missing; this finds the SOHO outages of June–October 1998 and December 1998–February 1999.

**Flares.** Three problems in the source data are corrected. NOAA reports before mid-1980 give whole classes ("M 1" is M1) and later ones give tenths ("M 14" is M1.4). The event archive keeps superseded estimates, so only the latest revision of each flare is used; for example, 8 May 2024 21:40 UTC is X1.0, not X9.0. From 9 December 2019, GOES-16 and later satellites read higher than the older operational scale by 1/0.7, so comparisons across cycles use flux × 0.7. The reported class is always kept.

**Planets.** Swiss Ephemeris, apparent geocentric positions, true node, Lahiri ayanāṃśa. Heliocentric values come from separate functions. Events are found by scanning and then root-finding to under a minute.

**Solar-cycle control.** For each of the six cycles the mean of every tenth of the cycle is taken, and these means are joined by straight lines. The test uses what remains after subtracting that baseline. Cycle 25 is assumed to last 11.0 years.

**Significance.** Configuration dates are shifted by an independent random amount inside every half cycle, 5,000 times. This keeps the spacing of the events and the persistence of the data. The p-value is the share of shifts that do at least as well. Intervals use a block bootstrap with 81-day blocks (three solar rotations).

**Several tests at once.** Benjamini–Hochberg over all registered hypotheses, and separately over the whole matrix. Holm values are also shown.

**A result is called an association** only if the corrected p is below 0.05, it is significant with the same sign in cycles 20–23 and again in 24–25, and all but one cycle agree in direction. At least eight separate occurrences are needed for any verdict.

**Checks on the method.** On 200 random series with no effect, 5% gave p < 0.05. The equinox rise of Kp is found in all six cycles. During development, stepped averages were replaced by the joined baseline after a test with a planted effect showed that the steps hid real effects. All results were then recalculated; the overall conclusion did not change, and one hypothesis (Venus–Earth–Jupiter with sunspots) moved from "not supported" to "suggestive only".

**Planetary longitudes** are circular, so ordinary correlation with them is meaningless. The matrix uses a circular–linear association, which has no sign. F10.7 is used in its distance-adjusted form. The unadjusted series shows a false link with the Sun's longitude, caused only by the Earth–Sun distance changing through the year.
