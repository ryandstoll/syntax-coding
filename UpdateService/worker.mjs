const HOST = "updates.eighthclimelabs.com";
const PREFIX = "/syntax/";
const TOKEN = /^Bearer (snt_([a-f0-9]{32})_[A-Za-z0-9_-]{43})$/;
const PUBLIC_KEY = /^(appcast\.xml(?:\.sig)?|releases\/Syntax-[0-9]+\.[0-9]+\.[0-9]+-[0-9]+\.zip|release-notes\/[a-zA-Z0-9.-]+\.(html|md))$/;
function response(status, message = null, headers = {}) {
  return new Response(message, { status, headers: { "Cache-Control": "private, no-store, no-transform", "X-Content-Type-Options": "nosniff", ...headers } });
}
async function authenticated(request, env) {
  const match = TOKEN.exec(request.headers.get("Authorization") || "");
  if (!match) return false;
  if (env.AUTH_LIMIT) {
    const addressLimit = await env.AUTH_LIMIT.limit({ key: "ip:" + (request.headers.get("CF-Connecting-IP") || "unknown") });
    if (!addressLimit.success) return false;
    const { success } = await env.AUTH_LIMIT.limit({ key: match[2] });
    if (!success) return false;
  }
  const record = await env.RELEASES.get(".access/" + match[2] + ".json");
  if (!record) return false;
  const entry = await record.json();
  if (entry.enabled !== true || !/^[a-f0-9]{64}$/.test(entry.sha256 || "")) return false;
  if (entry.expires && (!Number.isFinite(Date.parse(entry.expires)) || Date.parse(entry.expires) <= Date.now())) return false;
  // HMAC verification avoids timing-sensitive comparisons of credential digests.
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(match[1]));
  const expected = Uint8Array.from(entry.sha256.match(/../g), pair => parseInt(pair, 16));
  const comparisonKey = await crypto.subtle.importKey("raw", digest, { name: "HMAC", hash: "SHA-256" }, false, ["sign", "verify"]);
  const signature = await crypto.subtle.sign("HMAC", comparisonKey, new Uint8Array([1]));
  const expectedKey = await crypto.subtle.importKey("raw", expected, { name: "HMAC", hash: "SHA-256" }, false, ["verify"]);
  return crypto.subtle.verify("HMAC", expectedKey, signature, new Uint8Array([1]));
}
export default {
  async fetch(request, env) {
    try {
      const url = new URL(request.url);
      if (url.protocol !== "https:" || url.host !== HOST || url.search || url.hash || !url.pathname.startsWith(PREFIX)) return response(404);
      if (request.method !== "GET" && request.method !== "HEAD") return response(405, null, { Allow: "GET, HEAD" });
      if (!await authenticated(request, env)) return response(401, null, { "WWW-Authenticate": 'Bearer realm="Syntax updates"' });
      if (url.pathname === PREFIX + "access") return response(204);
      const key = url.pathname.slice(PREFIX.length);
      if (!PUBLIC_KEY.test(key)) return response(404);
      const objectKey = "syntax/" + key;
      const metadata = await env.RELEASES.head(objectKey);
      if (!metadata) return response(404);
      const headers = new Headers({ "Cache-Control": "private, no-store, no-transform", "X-Content-Type-Options": "nosniff", "Accept-Ranges": "bytes", ETag: metadata.httpEtag });
      metadata.writeHttpMetadata(headers);
      headers.set("Cache-Control", "private, no-store, no-transform");
      headers.set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'");
      if (request.headers.get("If-None-Match") === metadata.httpEtag) return response(304, null, Object.fromEntries(headers));
      let range;
      const requestedRange = request.headers.get("Range");
      if (requestedRange && (!request.headers.has("If-Range") || request.headers.get("If-Range") === metadata.httpEtag)) {
        const match = /^bytes=(\d*)-(\d*)$/.exec(requestedRange);
        if (!match || (!match[1] && !match[2]) || metadata.size === 0) return response(416, null, { "Content-Range": `bytes */${metadata.size}` });
        let offset, end;
        if (match[1]) { offset = Number(match[1]); end = match[2] ? Math.min(Number(match[2]), metadata.size - 1) : metadata.size - 1; }
        else { const suffix = Number(match[2]); offset = Math.max(0, metadata.size - suffix); end = metadata.size - 1; }
        if (!Number.isSafeInteger(offset) || !Number.isSafeInteger(end) || offset > end || offset >= metadata.size) return response(416, null, { "Content-Range": `bytes */${metadata.size}` });
        range = { offset, length: end - offset + 1 };
        headers.set("Content-Range", `bytes ${offset}-${end}/${metadata.size}`);
      }
      headers.set("Content-Length", String(range ? range.length : metadata.size));
      if (request.method === "HEAD") return new Response(null, { status: range ? 206 : 200, headers });
      const object = await env.RELEASES.get(objectKey, { onlyIf: { etagMatches: metadata.etag }, ...(range ? { range } : {}) });
      if (!object) return response(404);
      if (!object.body) return response(412);
      return new Response(object.body, { status: range ? 206 : 200, headers });
    } catch {
      // No credentials, headers, transcript text, or request bodies enter logs.
      console.error(JSON.stringify({ event: "syntax_update_service_error" }));
      return response(503);
    }
  }
};
