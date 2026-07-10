// Serves henrilemoine.com/balenciaga-it/<key> from the balenciaga-bench R2 bucket.
// Deployed once as Cloudflare Worker "balenciaga-it" (BUCKET binding, route
// henrilemoine.com/balenciaga-it/*); uploads via upload-public.py appear instantly.
export default {
  async fetch(request, env) {
    let key = decodeURIComponent(
      new URL(request.url).pathname.replace(/^\/balenciaga-it\/*/, ""),
    );
    if (key.endsWith("/")) key += "index.html";
    if (request.method !== "GET" && request.method !== "HEAD")
      return new Response("not found", { status: 404 });
    if (!key) {
      const { objects } = await env.BUCKET.list();
      const keys = new Set(objects.map((o) => o.key));
      const row = (o, cls) => {
        const base = o.key.replace(/\.mp4$/, "");
        const main = keys.has(`${base}.html`) ? `${base}.html` : o.key;
        return `<li${cls}><a href="/balenciaga-it/${main}">${base}</a><span><a class="mp4" href="/balenciaga-it/${o.key}" title="movie file">&#127902;</a><time>${o.uploaded.toISOString().slice(0, 10)}</time></span></li>`;
      };
      const sorted = objects
        .filter((o) => !o.key.includes("/") && o.key.endsWith(".mp4"))
        .sort((a, b) => b.uploaded - a.uploaded);
      const items = [
        ...sorted.filter((o) => !o.key.includes("original")).map((o) => row(o, "")),
        ...sorted.filter((o) => o.key.includes("original")).map((o) => row(o, ' class="src"')),
      ].join("");
      return new Response(
        `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>balenciaga-bench</title><style>
body{background:#000;color:#fff;font:15px/1.6 "Helvetica Neue",Helvetica,Arial,sans-serif;margin:0;min-height:100vh;display:flex;flex-direction:column;align-items:center;padding:14vh 24px 8vh;box-sizing:border-box}
h1{font-size:clamp(20px,4.5vw,38px);letter-spacing:.4em;text-indent:.4em;font-weight:700;margin:0 0 10px;text-transform:uppercase}
.tag{color:#888;letter-spacing:.08em;margin:0 0 8vh;font-size:13px}
ul{list-style:none;padding:0;margin:0;width:100%;max-width:560px}
li{display:flex;justify-content:space-between;align-items:baseline;gap:16px;border-top:1px solid #222;padding:14px 2px}
li:last-child{border-bottom:1px solid #222}
a{color:#fff;text-decoration:none;letter-spacing:.14em;text-transform:uppercase;font-size:14px}
a:hover{color:#888}
time{color:#555;font-size:12px;letter-spacing:.08em;white-space:nowrap}
li span{display:flex;gap:14px;align-items:baseline}
.mp4{font-size:13px;opacity:.5}
.mp4:hover{opacity:1}
.src a{color:#666}
footer{margin-top:8vh;font-size:12px}
footer a{color:#555;letter-spacing:.1em;margin:0 10px;text-transform:none}
</style></head><body><h1>Balenciaga-Bench</h1><p class="tag">can you just balenciaga it?</p><ul>${items}</ul><footer><a href="/balenciaga-it/logs/">transcripts</a><a href="https://github.com/henri123lemoine/balenciaga-bench">github</a><a href="https://manifold.markets/Bayesian/can-you-just-balenciaga-it-before-2">market</a></footer></body></html>`,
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
