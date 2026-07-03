// Serves henrilemoine.com/balenciaga-it/<key> from the balenciaga-bench R2 bucket.
// Deployed once as Cloudflare Worker "balenciaga-it" (BUCKET binding, route
// henrilemoine.com/balenciaga-it/*); uploads via upload-public.py appear instantly.
export default {
  async fetch(request, env) {
    const key = decodeURIComponent(
      new URL(request.url).pathname.replace(/^\/balenciaga-it\/*/, ""),
    );
    if (request.method !== "GET" && request.method !== "HEAD")
      return new Response("not found", { status: 404 });
    if (!key) {
      const { objects } = await env.BUCKET.list();
      const rows = objects
        .map(
          (o) =>
            `<li><a href="/balenciaga-it/${o.key}">${o.key}</a> — ${(o.size / 1e6).toFixed(0)} MB</li>`,
        )
        .join("\n");
      return new Response(
        `<!doctype html><meta charset="utf-8"><title>balenciaga-bench</title><h1>balenciaga-bench</h1><p><a href="https://github.com/henri123lemoine/balenciaga-bench">github.com/henri123lemoine/balenciaga-bench</a></p><ul>${rows}</ul>`,
        { headers: { "content-type": "text/html;charset=utf-8" } },
      );
    }
    const object =
      request.method === "HEAD"
        ? await env.BUCKET.head(key)
        : await env.BUCKET.get(key, { range: request.headers, onlyIf: request.headers });
    if (!object) return new Response("not found", { status: 404 });

    const headers = new Headers();
    object.writeHttpMetadata(headers);
    headers.set("etag", object.httpEtag);
    headers.set("accept-ranges", "bytes");
    const ranged = request.headers.has("range") && object.range;
    if (ranged) {
      const offset = object.range.offset ?? object.size - object.range.suffix;
      const length = object.range.length ?? object.size - offset;
      headers.set("content-range", `bytes ${offset}-${offset + length - 1}/${object.size}`);
    }
    if (request.method === "HEAD") {
      headers.set("content-length", object.size.toString());
      return new Response(null, { headers });
    }
    if (!("body" in object)) return new Response(null, { status: 304, headers });
    return new Response(object.body, { status: ranged ? 206 : 200, headers });
  },
};
