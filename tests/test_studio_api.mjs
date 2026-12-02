import assert from "node:assert/strict";
import {test} from "node:test";
import {checkResponse, unpack} from "../web/studio-api.js";

const boundary = "test-boundary";
const headers = {"Content-Type": `multipart/mixed; boundary=${boundary}`};
const json = '{"output":[8,12],"seconds":0}';
const png = new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]);
const start = (mime, length) =>
  `--${boundary}\r\nContent-Type: ${mime}\r\nContent-Length: ${length}\r\n\r\n`;
const parts = [
  start("application/json", json.length), json, "\r\n",
  start("image/png", png.length), png, "\r\n",
  start("image/png", png.length), png, "\r\n",
  `--${boundary}--\r\n`,
];
const response = (chunks) => new Response(new Blob(chunks), {headers});

test("reads binary PNG parts by length and accepts the declared boundary", async () => {
  const result = await unpack(response(parts));
  assert.deepEqual(result.info.output, [8, 12]);
  assert.deepEqual(new Uint8Array(await result.baseline.arrayBuffer()), png);
  assert.deepEqual(new Uint8Array(await result.result.arrayBuffer()), png);
});

test("rejects incomplete multipart rather than showing a partial export", async () => {
  await assert.rejects(unpack(response(parts.slice(0, -1))), /thiếu dữ liệu/);
  await assert.rejects(unpack(response([...parts, "trailing bytes"])), /thiếu dữ liệu/);
});

test("shows a useful fallback when a server error is not JSON", async () => {
  await assert.rejects(checkResponse(new Response("<h1>Error</h1>", {status: 500}), "Studio error"), /Studio error/);
  await assert.rejects(checkResponse(Response.json({error: "Server error"}, {status: 503}), "Studio error"), /Server error/);
});
