# desktoppests.fuzzlab.net (Cloudflare Pages)

The Desktop Pests website: the landing page with the trailer, the privacy notice (the Microsoft Store asks for
one), the beta sign-up, and the update endpoints the direct-download app checks.

```
public/                     the pages, images and trailer
functions/api/signup.js     POST /api/signup  -> Turnstile check -> D1 table "signups"
functions/updates/[[path]]  GET /updates/latest.json(.sig), /updates/builds/*.zip  <- R2 bucket
functions/download.js       GET /download -> the newest build
schema.sql                  the D1 table
wrangler.toml               the project, with its D1 and R2 bindings
```

## One-time setup (yours to do in the Cloudflare dashboard; tokens and keys never go in the repo or chat)

1. **R2 bucket:** R2 > Create bucket > `desktoppests-updates` (no public access needed; the site serves it).
2. **D1 database:** Workers & Pages > D1 > Create > `desktoppests`. Copy its ID into `wrangler.toml`
   (`database_id`), then create the table: D1 > desktoppests > Console, paste `schema.sql`, Execute.
3. **Turnstile:** Turnstile > Add widget, domain `desktoppests.fuzzlab.net`, mode Managed.
   - Put the **site key** (public) in `public/index.html` in place of `__TURNSTILE_SITE_KEY__`.
   - Keep the **secret key** for step 5.
4. **Pages project:** Workers & Pages > Create > Pages > Direct upload, name `desktoppests` (an empty first
   upload is fine). Then Custom domains > `desktoppests.fuzzlab.net`.
5. **Secrets and bindings on the Pages project** (Settings > Variables and Secrets / Bindings):
   - secret `TURNSTILE_SECRET` = the Turnstile secret key;
   - the D1 binding `DB` and R2 binding `UPDATES` come from `wrangler.toml` on deploy; if the dashboard
     shows them missing, add them there with those names.
6. **An API token for GitHub:** My Profile > API Tokens > Create token, custom, with
   *Account > Cloudflare Pages > Edit* and *Account > Workers R2 Storage > Edit*, for your account only.
   Add to the GitHub repo (Settings > Secrets and variables > Actions):
   - `CLOUDFLARE_API_TOKEN` = the token;
   - `CLOUDFLARE_ACCOUNT_ID` = the account ID shown on the Workers & Pages overview.
7. **The update-signing key:** on your own PC, `pip install cryptography`, then
   `python tools/updates/make_update_key.py`. Paste the public key into `godot/src/Shell/Updater.cs`
   (`PublicKey`), and the private key into the GitHub secret `UPDATE_SIGNING_KEY`.

## Using it

- **Deploy the site:** Actions > Deploy the website > Run workflow.
- **Publish a beta build:** Actions > Publish direct-download build. It uploads the build, then the signed
  update file; copies already installed pick it up within about 12 hours, or straight away with
  Settings > Updates > Check now.
- **Sign-ups:** D1 > desktoppests > Console: `SELECT email, created_at FROM signups ORDER BY created_at;`
  Delete someone with `DELETE FROM signups WHERE email = '...';`.

## Things to know

- The beta downloads are public (anyone with the link can get them). That suits a free beta. For paid Early
  Access, sell through Steam, the Microsoft Store or itch, and keep this site for the free beta or a demo.
- The privacy notice describes exactly what the app and site do today; update it if that changes.
  I'm not a lawyer, so have it checked if you want certainty for your situation.
