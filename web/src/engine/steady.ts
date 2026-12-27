// Downloads that notice when they stop (v0.13.1). A plain fetch waits as long as the connection stays
// open, even with nothing coming through, so a stalled download left the engine loading for ever.

/** Give up on a download after this long without a byte, then try it again. */
export const SILENT_MS = 20_000;
const TRIES = 3;

interface Options {
  silentMs?: number;
  /** Called as bytes arrive, with how many. */
  onBytes?: (n: number) => void;
  fetcher?: typeof fetch;
}

/** Fetch a whole file. A slow connection is fine; a silent one is cut and tried again, three times in all. */
export async function steadyFetch(input: RequestInfo | URL, init: RequestInit = {}, o: Options = {}): Promise<Response> {
  const get = o.fetcher ?? fetch;
  for (let attempt = 1; ; attempt++) {
    const ctl = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    // Raced as well as aborted, so that a fetch which ignores the signal can't hold things up.
    let giveUp: (e: Error) => void = () => {};
    const silence = new Promise<never>((_, reject) => (giveUp = reject));
    silence.catch(() => {});
    const heard = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        giveUp(new Error("the download stopped"));
        ctl.abort();
      }, o.silentMs ?? SILENT_MS);
    };
    try {
      heard();
      const res = await Promise.race([get(input, { ...init, signal: ctl.signal }), silence]);
      if (!res.ok || !res.body) return res;
      const reader = res.body.getReader();
      const parts: Uint8Array[] = [];
      let size = 0;
      for (;;) {
        heard();
        const { done, value } = await Promise.race([reader.read(), silence]);
        if (done) break;
        parts.push(value);
        size += value.byteLength;
        o.onBytes?.(value.byteLength);
      }
      const type = res.headers.get("content-type");
      const whole = new Uint8Array(size);
      let at = 0;
      for (const p of parts) {
        whole.set(p, at);
        at += p.byteLength;
      }
      return new Response(whole, { status: res.status, headers: type ? { "content-type": type } : {} });
    } catch (e) {
      if (attempt >= TRIES) throw e;
    } finally {
      clearTimeout(timer);
    }
  }
}

/** The promise's value, or `otherwise` if it takes longer than `ms`. */
export function within<T>(ms: number, p: Promise<T>, otherwise: T): Promise<T> {
  let timer: ReturnType<typeof setTimeout>;
  return Promise.race([p, new Promise<T>((r) => (timer = setTimeout(() => r(otherwise), ms)))]).finally(() => clearTimeout(timer));
}
