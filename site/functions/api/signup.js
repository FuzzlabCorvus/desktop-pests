// POST /api/signup  (form fields: email, consent, cf-turnstile-response)
// Checks the Turnstile token with Cloudflare, then stores the address in D1 (table signups, see schema.sql).
// Bindings: DB (D1), secret TURNSTILE_SECRET.
export async function onRequestPost({ request, env }) {
  const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  let form;
  try { form = await request.formData(); } catch { return json({ error: "That didn't look like the sign-up form." }, 400); }
  const email = String(form.get("email") || "").trim().toLowerCase();
  const consent = form.get("consent") ? 1 : 0;
  const token = String(form.get("cf-turnstile-response") || "");
  if (!/^[^\s@]{1,64}@[^\s@]{1,255}\.[^\s@]{2,}$/.test(email) || email.length > 254) return json({ error: "Please check the email address." }, 400);
  if (!consent) return json({ error: "Please tick the box so we know it's OK to email you." }, 400);
  if (!env.TURNSTILE_SECRET || !env.DB) return json({ error: "Sign-ups aren't open yet." }, 503);

  const check = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
    method: "POST",
    body: new URLSearchParams({ secret: env.TURNSTILE_SECRET, response: token, remoteip: request.headers.get("CF-Connecting-IP") || "" }),
  }).then(r => r.json()).catch(() => ({ success: false }));
  if (!check.success) return json({ error: "The robot check didn't pass. Please try again." }, 400);

  await env.DB.prepare(
    "INSERT INTO signups (email, consent, created_at, source) VALUES (?1, ?2, ?3, 'site') " +
    "ON CONFLICT(email) DO UPDATE SET consent = excluded.consent")
    .bind(email, consent, new Date().toISOString()).run();
  return json({ ok: true });
}
