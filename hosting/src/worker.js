// Serves every Doorway preview from one Worker.
// <slug>.doorwaysite.com/<path>  ->  public/sites/<slug>/<path>
// doorwaysite.com and www        ->  public/_root/<path>
// Every response gets noindex. HTML pages for previews get the preview banner.
// Preview page views and screenshot loads are logged to Analytics Engine (env.EVENTS).

const ROOT_DOMAIN = "doorwaysite.com";
const SLUG = /^[a-z0-9][a-z0-9-]{2,62}$/;

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const host = url.hostname.toLowerCase();

    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }

    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }

    // Shared photo library and fonts, same files for every site.
    if (url.pathname.startsWith("/_img/") || url.pathname.startsWith("/_fonts/")) {
      const img = await env.ASSETS.fetch(new Request(new URL(url.pathname, url.origin), request));
      if (img.status !== 200) return notFound(env, url);
      const out = withNoindex(img);
      out.headers.set("Cache-Control", "public, max-age=31536000, immutable");
      return out;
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

    if (slug) ctx.waitUntil(track(request, env, slug, url.pathname, res));

    res = withNoindex(res);
    if (slug && (res.headers.get("Content-Type") || "").includes("text/html")) {
      res = new HTMLRewriter().on("body", new BannerInjector()).transform(res);
    }
    return res;
  },
};

// kind: "view" for a page load, "open" for a screenshot (the email images loading).
// agent: "human", "email_proxy" (Gmail/Yahoo image proxies), or "bot" (scanners, link previews, scripts).
const EMAIL_PROXY = /GoogleImageProxy|YahooMailProxy|ggpht\.com/i;
const BOT = /bot|crawl|spider|preview|scan|curl|wget|python|httpx|go-http|java\/|okhttp|headless|doorway-factory|facebookexternalhit|whatsapp|slack|discord|telegram|skype|microsoft office|safelinks|barracuda|proofpoint|mimecast|symantec|zgrab|monitor/i;

async function track(request, env, slug, path, res) {
  if (!env.EVENTS) return;
  const type = res.headers.get("Content-Type") || "";
  let kind;
  if (type.includes("text/html")) kind = "view";
  else if (path.startsWith("/_doorway/") && path.endsWith(".png")) kind = "open";
  else return;
  const ua = request.headers.get("User-Agent") || "";
  const agent = EMAIL_PROXY.test(ua) ? "email_proxy" : (!ua || BOT.test(ua)) ? "bot" : "human";
  const device = /Mobi|Android|iPhone|iPad/i.test(ua) ? "mobile" : "desktop";
  const cf = request.cf || {};
  const ip = request.headers.get("CF-Connecting-IP") || "";
  const day = new Date().toISOString().slice(0, 10);
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${ip}|${ua}|${day}|doorway`));
  const visitor = [...new Uint8Array(digest)].slice(0, 6).map((b) => b.toString(16).padStart(2, "0")).join("");
  let ref = "";
  try { ref = new URL(request.headers.get("Referer") || "").hostname; } catch {}
  // Visits from our own dashboard are not owner activity.
  if (ref === "kasafamily.world") return;
  env.EVENTS.writeDataPoint({
    indexes: [slug],
    blobs: [slug, kind, agent, device, cf.country || "", cf.region || "", cf.city || "", visitor, ref, path.slice(0, 100), ua.slice(0, 200)],
    doubles: [1],
  });
}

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
