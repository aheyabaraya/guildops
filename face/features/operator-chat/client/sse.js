// Client helpers shared by the chat UI and its tests. No React here.
export const MAX_CLIENT_BYTES = 10 * 1024 * 1024;

// Splits a buffer of SSE text into complete events and the unfinished rest.
export function parseSseChunk(buffer) {
  const events = [];
  let rest = buffer;
  let cut;
  while ((cut = rest.indexOf("\n\n")) >= 0) {
    const block = rest.slice(0, cut);
    rest = rest.slice(cut + 2);
    let type = "message";
    const data = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event: ")) type = line.slice(7);
      else if (line.startsWith("data: ")) data.push(line.slice(6));
    }
    if (!data.length) continue;
    try {
      events.push({ type, data: JSON.parse(data.join("\n")) });
    } catch {
      /* ignore a broken event */
    }
  }
  return { events, rest };
}
