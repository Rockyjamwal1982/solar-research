# Setting up the observatory without a server

GitHub does all the work, free of charge for a public project: it stores the files, runs the update once a day and hosts the pages. Your Hostinger plan is not changed. The only thing you add there is one DNS record.

No password is stored anywhere in the project.

## One time only

1. Create a free account at github.com.
2. Create a new repository. Name: `solar-research`. Choose **Public**. Leave "Add a README" off.
3. Put the project files in it (Claude can do this once your GitHub account is connected to Claude; or unzip the package on a computer and upload it with GitHub Desktop, which also keeps the hidden `.github` folder).
4. In the repository open **Settings → Pages**. Under "Build and deployment", set Source to **GitHub Actions**.
5. Open **Actions → Daily update → Run workflow**. The first run downloads about 200 MB and takes roughly 10 to 20 minutes.
6. When it shows a green tick, the observatory is at `https://YOURNAME.github.io/solar-research/`. Look at it before continuing.
7. In Hostinger open the DNS zone of vedicsiddhanta.in and add: Type **CNAME**, Name **research**, Target **YOURNAME.github.io**.
8. Back in **Settings → Pages**, enter `research.vedicsiddhanta.in` as the custom domain and save. When GitHub offers it, tick **Enforce HTTPS**. This can take up to a day.
9. Publish the WordPress introduction page.

The DNS record concerns only the word "research". The website, email, bookings and membership are not touched.

## Every day, by itself

At 03:53 IST the job downloads new data, repeats all tests, checks the result and publishes it. GitHub may start it later when busy.

- If a source does not answer, its last good file is used.
- If the numbers look wrong (rows missing, the equinox control not found, a registered hypothesis gone), nothing is published and yesterday's version stays online. GitHub emails you about the failed run.
- If no update succeeds for three days, a notice with the date appears on every page.

## Adding a hypothesis

Edit `api/app/data/hypotheses.json` on GitHub (pencil button) and copy the pattern of an existing entry:

    {"code": "VS-H-2027-001", "role": "research", "registered_at": "2027-01-15", "title": "…", "statement": "…",
     "null_statement": "The outcome is the same as on randomly shifted dates.", "configuration": "mars_saturn_conj",
     "variable": "kp", "window": "7d", "control": "cycle_phase", "classical": null, "notes": "…"}

`configuration` is one of the 22 standard names (see `STANDARD` in `api/app/configs.py`) or your own, for example `{"kind": "aspect", "bodies": ["Venus", "Saturn"], "aspect": "conjunction", "orb": 5, "centre": "geo"}`. Saving starts an update. A mistake stops the update with a message and changes nothing online. GitHub keeps the date and author of every change, which proves that a hypothesis was registered before its test.

Never remove or reword a registered hypothesis. Classical references are added the same way in `api/app/data/classical.json`, always with the edition and page.

## Compared with the server version

| | Without a server | With a VPS (`docs/DEPLOYMENT.md`) |
|---|---|---|
| Data, charts, planets, matrix, verses, timeline | Same | Same |
| Your own tests | On the reader's device, with the same code. The first one downloads the calculator | On the server |
| Reports | Eight standard reports, written daily | Also your own title, dates and remarks |
| Accounts, saving online | None | Five roles |

GitHub Pages limits: 1 GB per site (this one is about 110 MB) and about 100 GB of traffic a month. It is meant for projects like this one, not for shops or paid services.
