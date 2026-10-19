// Verify Sparkle's Ed25519 feed/archive signatures using Node's standard crypto API.
import { readFileSync } from "node:fs";
import { createPublicKey, verify } from "node:crypto";
const [publicKey, filename, signatureArgument, lengthArgument] = process.argv.slice(2);
let data = readFileSync(filename), signature = signatureArgument;
if (!signature) {
  const marker = Buffer.from("<!-- sparkle-signatures:\n"), index = data.lastIndexOf(marker);
  if (index < 0) throw new Error("Signed feed block is missing");
  const block = data.subarray(index).toString("utf8");
  signature = /^edSignature: ([A-Za-z0-9+/=]+)$/m.exec(block)?.[1];
  const length = Number(/^length: (\d+)$/m.exec(block)?.[1]);
  if (!signature || length !== index) throw new Error("Signed feed length is invalid");
  data = data.subarray(0, index);
} else if (Number(lengthArgument) !== data.length) throw new Error("Signed archive length is invalid");
const raw = Buffer.from(publicKey, "base64");
if (raw.length !== 32) throw new Error("Unexpected public key length");
const key = createPublicKey({ key: Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), raw]), format: "der", type: "spki" });
if (!verify(null, data, key, Buffer.from(signature, "base64"))) throw new Error("Signature verification failed");
console.log("PASS: " + filename);
