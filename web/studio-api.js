const jsonType = "application/json";
const pngType = "image/png";
const decoder = new TextDecoder();
const incomplete = "Phản hồi ảnh bị thiếu dữ liệu.";
const invalid = "Studio nhận phản hồi ngoài định dạng.";

export async function checkResponse(response, fallback) {
  if (response.ok) return response;
  const problem = await response.json().catch(() => null);
  throw new Error(typeof problem?.error === "string" && problem.error ? problem.error : fallback);
}

export async function unpack(response) {
  const contentType = response.headers.get("content-type") ?? "";
  const match = /^multipart\/mixed;\s*boundary=([a-z0-9-]{1,70})$/i.exec(contentType);
  if (!match) throw new Error(invalid);

  const boundary = "--" + match[1];
  const bytes = new Uint8Array(await response.arrayBuffer());
  let offset = 0;

  function readPart(mime) {
    const prefix = decoder.decode(bytes.subarray(offset, offset + 200));
    if (!prefix.startsWith(boundary + "\r\n")) throw new Error(invalid);
    const header = /^\r\nContent-Type: ([^\r\n]+)\r\nContent-Length: (\d+)\r\n\r\n/.exec(prefix.slice(boundary.length));
    if (!header || header[1] !== mime) throw new Error(invalid);
    const start = offset + boundary.length + header[0].length;
    const length = Number(header[2]);
    const end = start + length;
    if (!Number.isSafeInteger(length) || !length || end + 2 > bytes.length) throw new Error(incomplete);
    if (bytes[end] !== 13 || bytes[end + 1] !== 10) throw new Error(invalid);
    offset = end + 2;
    return bytes.subarray(start, end);
  }

  const info = JSON.parse(decoder.decode(readPart(jsonType)));
  const baseline = readPart(pngType);
  const result = readPart(pngType);
  if (bytes.length - offset !== boundary.length + 4 ||
      decoder.decode(bytes.subarray(offset)) !== boundary + "--\r\n") {
    throw new Error(incomplete);
  }
  return { info, baseline: new Blob([baseline], {type: pngType}), result: new Blob([result], {type: pngType}) };
}
