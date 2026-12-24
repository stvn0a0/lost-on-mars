/** Fetch a whole file. Gives up when nothing arrives for a while, however long the rest takes. */
export async function download(url: string, stallMs = 20000): Promise<Response> {
  const stop = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  const patience = () => { clearTimeout(timer); timer = setTimeout(() => stop.abort(), stallMs); };
  patience();
  try {
    const reply = await fetch(url, { signal: stop.signal });
    if (!reply.ok || !reply.body) throw new Error(`${url}: ${reply.status}`);
    const reader = reply.body.getReader(), parts: BlobPart[] = [];
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return new Response(new Blob(parts));
      patience();
      parts.push(value as BlobPart);
    }
  } finally { clearTimeout(timer); }
}
