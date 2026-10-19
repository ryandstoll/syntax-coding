import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "./worker.mjs";
const token = "snt_" + "a".repeat(32) + "_" + "b".repeat(43);
const url = "https://updates.eighthclimelabs.com/syntax/";
const hash = Buffer.from(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token))).toString("hex");
function fixture() {
  const files = new Map([[".access/" + "a".repeat(32) + ".json", JSON.stringify({ enabled: true, sha256: hash })], ["syntax/appcast.xml", "<rss></rss>"], ["syntax/releases/Syntax-0.15.0-36.zip", "0123456789"]]);
  let reads = [];
  function object(key, options) {
    reads.push(key);
    const value = files.get(key); if (value === undefined) return null;
    const bytes = new TextEncoder().encode(value), range = options?.range;
    return { size: bytes.length, etag: "fixture", httpEtag: '"fixture"', writeHttpMetadata(h) { h.set("Content-Type", key.endsWith("xml") ? "application/xml" : "application/octet-stream"); }, json: async () => JSON.parse(value), body: range ? bytes.slice(range.offset, range.offset + range.length) : bytes };
  }
  return { files, reads, env: { RELEASES: { get: async (key, options) => object(key, options), head: async key => object(key) } } };
}
function request(path = "appcast.xml", options = {}) {
  return new Request(url + path, { headers: { Authorization: "Bearer " + token, ...options.headers }, ...options, ...(options.headers ? { headers: { Authorization: "Bearer " + token, ...options.headers } } : {}) });
}
test("feed and activation require valid device authorization", async () => {
  const { env } = fixture();
  assert.equal((await worker.fetch(new Request(url + "appcast.xml"), env)).status, 401);
  assert.equal((await worker.fetch(request("access"), env)).status, 204);
  const r = await worker.fetch(request(), env); assert.equal(r.status, 200); assert.equal(await r.text(), "<rss></rss>"); assert.equal(r.headers.get("Cache-Control"), "private, no-store, no-transform");
});
test("wrong, revoked, and expired codes cannot read releases", async () => {
  const { env, files } = fixture(), key = ".access/" + "a".repeat(32) + ".json";
  assert.equal((await worker.fetch(request("appcast.xml", { headers: { Authorization: "Bearer " + token.slice(0, -1) + "c" } }), env)).status, 401);
  files.set(key, JSON.stringify({ enabled: false, sha256: hash })); assert.equal((await worker.fetch(request(), env)).status, 401);
  files.set(key, JSON.stringify({ enabled: true, sha256: hash, expires: "2000-01-01T00:00:00Z" })); assert.equal((await worker.fetch(request(), env)).status, 401);
});
test("download range, suffix, HEAD, conditional and invalid range responses", async () => {
  const { env } = fixture(), path = "releases/Syntax-0.15.0-36.zip";
  let r = await worker.fetch(request(path, { headers: { Range: "bytes=2-5" } }), env); assert.equal(r.status, 206); assert.equal(await r.text(), "2345"); assert.equal(r.headers.get("Content-Range"), "bytes 2-5/10");
  r = await worker.fetch(request(path, { headers: { Range: "bytes=-3" } }), env); assert.equal(await r.text(), "789");
  r = await worker.fetch(request(path, { method: "HEAD" }), env); assert.equal(await r.text(), ""); assert.equal(r.headers.get("Content-Length"), "10");
  assert.equal((await worker.fetch(request(path, { headers: { "If-None-Match": '"fixture"' } }), env)).status, 304);
  for (const Range of ["bytes=20-", "bytes=4-2", "bytes=-0", "bytes=1-2,4-5", "garbage"]) assert.equal((await worker.fetch(request(path, { headers: { Range } }), env)).status, 416);
});
test("private credential objects, other applications and writes are inaccessible", async () => {
  const { env } = fixture();
  for (const path of [".access/" + "a".repeat(32) + ".json", "../.access/x", "appcast.xml?token=secret", "%2eaccess/x", "releases/unknown.zip"]) assert.equal((await worker.fetch(request(path), env)).status, 404);
  assert.equal((await worker.fetch(new Request("https://updates.eighthclimelabs.com/gloss/appcast.xml"), env)).status, 404);
  assert.equal((await worker.fetch(new Request("https://evil.example/syntax/access"), env)).status, 404);
  assert.equal((await worker.fetch(request("access", { method: "POST" }), env)).status, 405);
});
test("rate-limit refusal and missing releases fail closed", async () => {
  const { env } = fixture();
  assert.equal((await worker.fetch(request("releases/Syntax-9.9.9-999.zip"), env)).status, 404);
  env.AUTH_LIMIT = { limit: async () => ({ success: false }) };
  assert.equal((await worker.fetch(request(), env)).status, 401);
});
test("no R2 access for unauthenticated requests", async () => {
  const { env, reads } = fixture(); await worker.fetch(new Request(url + "appcast.xml"), env); assert.deepEqual(reads, []);
});

test("a changed archive cannot become an empty successful download", async () => {
  const { env } = fixture();const original = env.RELEASES.get;
  env.RELEASES.get = async (key, options) => key.startsWith("syntax/releases/") ? { body: undefined } : original(key, options);
  assert.equal((await worker.fetch(request("releases/Syntax-0.15.0-36.zip"), env)).status, 412);
});
test("Verbatim credentials and namespace are isolated", async () => {
  const { env } = fixture();
  assert.equal((await worker.fetch(request("access", {headers:{Authorization:"Bearer vbt_"+token.slice(4)}}),env)).status,401);
  assert.equal((await worker.fetch(new Request("https://updates.eighthclimelabs.com/verbatim/appcast.xml", {headers:{Authorization:"Bearer "+token}}),env)).status,404);
});
