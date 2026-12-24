# Hosting

One Cloudflare Worker (`doorway-previews`) serves every preview with Workers Static Assets.

| Request | Served from |
|---|---|
| `<lead_id>.doorwaysite.com/<path>` | `public/sites/<lead_id>/<path>` |
| `doorwaysite.com`, `www.doorwaysite.com` | `public/_root/` |
| unknown or expired preview | `public/_root/404.html` (status 404) |

Every response gets `X-Robots-Tag: noindex, nofollow`. Preview HTML pages get the preview banner injected at the top of `<body>`. HTTP redirects to HTTPS.

Publishing a site: put its files in `public/sites/<lead_id>/` (screenshots in `public/sites/<lead_id>/_doorway/`) and run `wrangler deploy`. Expiring a site: delete its folder and deploy again.

DNS: proxied `AAAA 100::` records for `doorwaysite.com` and `*.doorwaysite.com`.
