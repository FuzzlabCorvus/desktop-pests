// GET /updates/latest.json, /updates/latest.json.sig, /updates/builds/<file>.zip
// Serves the update file and builds the app's updater asks for, straight from the R2 bucket (binding UPDATES).
// Everything here is public: the update file is signed, and the app checks the signature and the build's
// SHA-256 before using anything.
export async function onRequestGet({ params, env, request }) {
  const key = (params.path || []).join("/");
  if (!/^(latest\.json(\.sig)?|builds\/[A-Za-z0-9._-]+\.zip)$/.test(key)) return new Response("Not found", { status: 404 });
  const obj = await env.UPDATES.get(key, { range: request.headers, onlyIf: request.headers });
  if (!obj) return new Response("Not found", { status: 404 });
  const headers = new Headers();
  obj.writeHttpMetadata(headers);
  headers.set("etag", obj.httpEtag);
  headers.set("cache-control", key.startsWith("builds/") ? "public, max-age=31536000, immutable" : "no-cache");
  if (key.endsWith(".zip")) headers.set("content-disposition", `attachment; filename="${key.split("/").pop()}"`);
  const partial = request.headers.has("range") && obj.range;
  if (partial) headers.set("content-range", `bytes ${obj.range.offset}-${obj.range.offset + obj.range.length - 1}/${obj.size}`);
  return new Response("body" in obj ? obj.body : null, { status: "body" in obj ? (partial ? 206 : 200) : 304, headers });
}
