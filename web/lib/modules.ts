export type Mod = { id: string; title: string; sub: string; group: string; img?: string };
export const MODULES: Mod[] = [
  { id: "overview", title: "Research Overview", sub: "Solar Cycle 25 today, from the latest observations", group: "Observe", img: "sun" },
  { id: "cycle-monitor", title: "Solar Cycle Monitor", sub: "Progress of Solar Cycle 25, observed and forecast", group: "Observe", img: "sun" },
  { id: "sunspots", title: "Sunspot Activity Database", sub: "International Sunspot Number, daily to yearly", group: "Observe", img: "sun" },
  { id: "flares", title: "Solar Flare Observatory", sub: "GOES X-ray flares since September 1975", group: "Observe", img: "sun" },
  { id: "cmes", title: "Coronal Mass Ejections", sub: "SOHO/LASCO catalogue and NASA DONKI analysis", group: "Observe", img: "sun" },
  { id: "solar-wind", title: "Solar Wind & Magnetic Field", sub: "Hourly speed, density, IMF Bz and By since 1963", group: "Observe", img: "sun-earth" },
  { id: "geomagnetic", title: "Geomagnetic Observatory", sub: "Kp, Ap, Dst and AE, with storms from G1 to G5", group: "Observe", img: "sun-earth" },
  { id: "planets", title: "Planetary Position Observatory", sub: "Geocentric positions, rāśi, nakṣatra and graha dṛṣṭi", group: "Planets", img: "planets" },
  { id: "solar-system", title: "Heliocentric Solar System", sub: "Sun-centred astronomy, kept apart from Jyotiṣa values", group: "Planets", img: "planets" },
  { id: "configurations", title: "Planetary Configurations", sub: "When conjunctions, aspects, stations and eclipses occur", group: "Planets", img: "planets" },
  { id: "classical", title: "Classical Vedic Solar Indicators", sub: "Source-checked verses and what they do and do not say", group: "Research", img: "observatory" },
  { id: "matrix", title: "Solar–Planetary Correlation Matrix", sub: "Every configuration against nine measurements", group: "Research", img: "observatory" },
  { id: "lab", title: "Statistical Laboratory", sub: "Run your own tests on the observation record", group: "Research", img: "observatory" },
  { id: "hypotheses", title: "Research Hypotheses", sub: "Registered before testing, corrected together", group: "Research", img: "observatory" },
  { id: "history", title: "Historical Solar Cycles", sub: "Cycles 20–25 and past occurrences of a configuration", group: "Research", img: "sun" },
  { id: "timeline", title: "Unified Research Timeline", sub: "Solar, geomagnetic and planetary events together", group: "Research", img: "observatory" },
  { id: "repository", title: "Research Data Repository", sub: "Browse and download every table", group: "Library", img: "observatory" },
  { id: "reports", title: "Research Reports", sub: "Institutional reports in PDF, Excel, CSV and JSON", group: "Library", img: "observatory" },
  { id: "sources", title: "Data Sources & Methodology", sub: "Where each number comes from and how tests work", group: "Library", img: "observatory" },
  process.env.NEXT_PUBLIC_STATIC === "1" ? { id: "admin", title: "System Status", sub: "When the data were last updated, and how", group: "Library", img: "observatory" } : { id: "admin", title: "Administration", sub: "Accounts, imports and the audit log", group: "Library", img: "observatory" }
];
export const GROUPS = ["Observe", "Planets", "Research", "Library"];
