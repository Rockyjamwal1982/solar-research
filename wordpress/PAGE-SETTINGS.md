# WordPress page settings

| Setting | Value |
|---|---|
| Title | Solar Cycle & Geomagnetic Research |
| Slug | solar-cycle-geomagnetic-research |
| Parent | Research |
| Template | VS · Full width |
| Status | Draft until https://research.vedicsiddhanta.in opens, because both buttons lead there |
| AIOSEO title | Solar Cycle & Geomagnetic Research – Sunspots, Storms & Planets \| VedicSiddhanta |
| AIOSEO description | Research observatory on Solar Cycles 20–25: observed sunspots, solar flares and geomagnetic storms, tested against planetary configurations with rigorous statistics. |

1. Upload the three files in `images/` to `/wp-content/uploads/vedicsiddhanta/`. If Media Library puts them elsewhere, change the three paths in the HTML.
2. Create the page, open the Text (code) view and paste the HTML file.
3. Menu: add it under Research. The VS-PR-2026-002 project entry in Research Updates can link to it.

The page is one block of HTML. It adds no plugin and does not touch bookings, membership or the shop.

## Later: signing in with a website account

The platform already accepts a short-lived signed token at `POST /api/auth/wordpress`. It is switched off until `VSO_WP_SSO_SECRET` is set. A small plugin on the website would create an HS256 token with `iss` = https://vedicsiddhanta.in, `aud` = VS-PR-2026-002, `sub` = the WordPress user ID, `email`, `name`, `iat` and `exp` (at most 5 minutes apart). New website users always start as read-only viewers; an administrator raises their role.
