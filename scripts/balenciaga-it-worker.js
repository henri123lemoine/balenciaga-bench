// Serves henrilemoine.com/balenciaga-it/<key> from the balenciaga-bench R2 bucket.
// Deployed once as Cloudflare Worker "balenciaga-it" (BUCKET binding, route
// henrilemoine.com/balenciaga-it/*); uploads via upload-public.py appear instantly.
export default {
  async fetch(request, env) {
    const key = decodeURIComponent(
      new URL(request.url).pathname.replace(/^\/balenciaga-it\/*/, ""),
    );
    if (!key || (request.method !== "GET" && request.method !== "HEAD"))
      return new Response("not found", { status: 404 });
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
