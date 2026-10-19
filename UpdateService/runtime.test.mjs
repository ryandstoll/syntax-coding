import { test } from "node:test";
import assert from "node:assert/strict";
import { Miniflare } from "miniflare";
import { readFile } from "node:fs/promises";

test("Workers runtime verifies authorization, private objects, ranges and revocation", async () => {
  const mf = new Miniflare({ modules: true, script: await readFile(new URL("./worker.mjs", import.meta.url), "utf8"), compatibilityDate: "2026-08-06", r2Buckets: ["RELEASES"] });
  try {
    const bucket = await mf.getR2Bucket("RELEASES");
    const id = "c".repeat(32), token = "snt_" + id + "_" + "d".repeat(43);
    const sha256 = Buffer.from(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(token))).toString("hex");
    const accessKey = ".access/" + id + ".json";
    await bucket.put(accessKey, JSON.stringify({ enabled: true, sha256 }));
    await bucket.put("syntax/appcast.xml", "<rss></rss>", { httpMetadata: { contentType: "application/xml" } });
    await bucket.put("syntax/releases/Syntax-0.15.0-36.zip", "0123456789");
    const url = "https://updates.eighthclimelabs.com/syntax/", headers = { Authorization: "Bearer " + token };
    assert.equal((await mf.dispatchFetch(url + "appcast.xml")).status, 401);
    assert.equal((await mf.dispatchFetch(url + "access", { headers })).status, 204);
    const feed = await mf.dispatchFetch(url + "appcast.xml", { headers }); assert.equal(feed.status, 200); assert.equal(await feed.text(), "<rss></rss>");
    const range = await mf.dispatchFetch(url + "releases/Syntax-0.15.0-36.zip", { headers: { ...headers, Range: "bytes=3-6" } });
    assert.equal(range.status, 206); assert.equal(await range.text(), "3456"); assert.equal(range.headers.get("Content-Range"), "bytes 3-6/10");
    assert.equal((await mf.dispatchFetch(url + ".access/" + id + ".json", { headers })).status, 404);
    await bucket.put(accessKey, JSON.stringify({ enabled: false, sha256 }));
    assert.equal((await mf.dispatchFetch(url + "appcast.xml", { headers })).status, 401);
  } finally { await mf.dispose(); }
});
