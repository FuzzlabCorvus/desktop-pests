// GET /download - the newest beta build for Windows (whatever latest.json names), for the site's download button.
export async function onRequestGet({ env, request }) {
  const m = await env.UPDATES.get("latest.json");
  if (!m) return new Response("No build is published yet.", { status: 404 });
  const { url } = JSON.parse(await m.text());
  return Response.redirect(new URL(new URL(url).pathname, request.url).toString(), 302);
}
