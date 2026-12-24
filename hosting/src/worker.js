// Serves every Doorway preview from one Worker.
// <slug>.doorwaysite.com/<path>  ->  public/sites/<slug>/<path>
// doorwaysite.com and www        ->  public/_root/<path>
// Every response gets noindex. HTML pages for previews get the preview banner.

const ROOT_DOMAIN = "doorwaysite.com";
const SLUG = /^[a-z0-9][a-z0-9-]{2,62}$/;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const host = url.hostname.toLowerCase();

    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }

    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }

    let prefix;
    let slug = null;
    if (host === ROOT_DOMAIN || host === `www.${ROOT_DOMAIN}`) {
      prefix = "/_root";
    } else if (host.endsWith(`.${ROOT_DOMAIN}`)) {
      slug = host.slice(0, -(ROOT_DOMAIN.length + 1));
      if (!SLUG.test(slug)) return notFound(env, url);
      prefix = `/sites/${slug}`;
    } else {
      return notFound(env, url);
    }

    const assetUrl = new URL(prefix + url.pathname, url.origin);
    let res = await env.ASSETS.fetch(new Request(assetUrl, request));

    // auto-trailing-slash redirects point at the internal path; map them back.
    if (res.status >= 300 && res.status < 400) {
      const loc = res.headers.get("Location");
      if (loc) {
        const target = new URL(loc, assetUrl);
        if (target.pathname.startsWith(prefix + "/")) {
          const headers = new Headers(res.headers);
          headers.set("Location", target.pathname.slice(prefix.length) + target.search);
          return withNoindex(new Response(null, { status: res.status, headers }));
        }
      }
    }

    if (res.status === 404) return notFound(env, url);

    res = withNoindex(res);
    if (slug && (res.headers.get("Content-Type") || "").includes("text/html")) {
      res = new HTMLRewriter().on("body", new BannerInjector()).transform(res);
    }
    return res;
  },
};

function withNoindex(res) {
  const out = new Response(res.body, res);
  out.headers.set("X-Robots-Tag", "noindex, nofollow");
  return out;
}

async function notFound(env, url) {
  const page = await env.ASSETS.fetch(new Request(new URL("/_root/404.html", url.origin)));
  const res = new Response(page.ok ? page.body : "Not found", {
    status: 404,
    headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" },
  });
  return withNoindex(res);
}

const BANNER = `<div id="doorway-banner" style="position:sticky;top:0;z-index:2147483647;background:#1f2937;color:#fff;font:14px/1.4 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;text-align:center;padding:10px 16px;">This is a free preview website. Like it? Reply to our email and it can be yours.</div>`;

class BannerInjector {
  element(el) {
    el.prepend(BANNER, { html: true });
  }
}
