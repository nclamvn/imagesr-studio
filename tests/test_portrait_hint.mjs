import assert from "node:assert/strict";
import { test } from "node:test";
import { hasSevereBlur } from "../web/portrait-hint.js";

const width = 192;
const height = 208;
const pixels = (sample) => Float32Array.from({ length: width * height }, (_, index) =>
  sample(index % width, Math.floor(index / width)));
const hardEdge = (position) => Math.floor(position / 18) % 2 ? 45 : -45;
const softEdge = (position) => 55 * Math.sin(position * Math.PI / 26);

test("sharp isolated edges do not prompt Bicubic", () => {
  const sharp = pixels((x, y) => 128 + hardEdge(x) + hardEdge(y));
  assert.equal(hasSevereBlur(sharp, width, height), false);
});

test("soft contours and pronounced directional smear prompt Bicubic", () => {
  const isotropic = pixels((x, y) => 128 + softEdge(x) + softEdge(y));
  const directional = pixels((x, y) => 128 + softEdge(x) + hardEdge(y));
  assert.equal(hasSevereBlur(isotropic, width, height), true);
  assert.equal(hasSevereBlur(directional, width, height), true);
});

test("weak or tiny inputs provide no basis for the suggestion", () => {
  const weak = pixels((x, y) => 128 + .03 * (softEdge(x) + softEdge(y)));
  assert.equal(hasSevereBlur(weak, width, height), false);
  assert.equal(hasSevereBlur(new Float32Array(64 * 79), 64, 79), false);
});
