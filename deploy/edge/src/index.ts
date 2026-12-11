interface Env {
  WEB: Fetcher;
}

// Every release recreates the web container, and the binding throws until
// the new one answers. Without a catch Cloudflare shows its own 1101 page.
const RETRY_SECONDS = 5;

const restarting = `<!doctype html>
<html lang="es">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="${RETRY_SECONDS}">
<title>Tsunami</title>
<body style="font:16px/1.5 system-ui,sans-serif;max-width:32rem;margin:20vh auto;padding:0 1.5rem">
<p>El sitio se está actualizando. La página se recarga sola en unos segundos.</p>
</body>
</html>`;

// VPC services accept only HTTP. Keep the public host because the web app
// checks form origins against the Host header.
export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    url.protocol = "http:";
    const forwarded = new Request(url, request);
    const client = request.headers.get("cf-connecting-ip");
    if (client !== null) forwarded.headers.set("x-forwarded-for", client);
    forwarded.headers.set("x-forwarded-proto", "https");
    try {
      return await env.WEB.fetch(forwarded);
    } catch {
      return new Response(restarting, {
        status: 503,
        headers: {
          "content-type": "text/html; charset=utf-8",
          "cache-control": "no-store",
          "retry-after": String(RETRY_SECONDS),
        },
      });
    }
  },
} satisfies ExportedHandler<Env>;
