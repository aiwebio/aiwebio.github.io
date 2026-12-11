#!/usr/bin/env python3
"""AiWebio gallery builder.

Fetches the AiWebio YouTube channel RSS feed and regenerates the static site:
  index.html  hero + gallery (one-sentence excerpts, full verbatim YouTube
              descriptions embedded in the initial HTML for crawlers, shown
              in a modal on "المزيد")
  feed.xml    gallery-owned RSS: title + full original description + YouTube link
  robots.txt  OAI-SearchBot allowed, GPTBot disallowed, sitemap reference
  sitemap.xml single-page sitemap
  thumbs/     poster images (downloaded once, reused)

All external text (titles, descriptions) is HTML- or XML-escaped at output.
"""
import html, json, os, re, sys, urllib.request, xml.etree.ElementTree as ET

FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id=UCEvQH2218jqmtV8wDp_dd6w"
SITE = "https://aiwebio.com"
OUT = os.path.dirname(os.path.abspath(__file__))

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


def fetch_videos():
    req = urllib.request.Request(FEED_URL, headers={"User-Agent": "aiwebio-site-builder/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        root = ET.fromstring(r.read())
    vids = []
    for e in root.findall("atom:entry", NS):
        vid = e.findtext("yt:videoId", namespaces=NS)
        title = e.findtext("atom:title", namespaces=NS) or ""
        published = e.findtext("atom:published", namespaces=NS) or ""
        grp = e.find("media:group", NS)
        desc = grp.findtext("media:description", namespaces=NS) if grp is not None else ""
        vids.append({
            "id": vid,
            "title": title.strip(),
            "date": published[:10],
            "desc": (desc or "").strip(),
        })
    return vids


def first_sentence(text, cap=140):
    line = text.split("\n", 1)[0].strip()
    m = re.search(r"[.!؟?]", line)
    if m and m.end() >= 30:
        s = line[: m.end()]
    else:
        s = line
    if len(s) > cap:
        s = s[: cap - 1].rstrip() + "…"
    return s


def download_thumbs(vids):
    os.makedirs(os.path.join(OUT, "thumbs"), exist_ok=True)
    for v in vids:
        p = os.path.join(OUT, "thumbs", v["id"] + ".jpg")
        if os.path.exists(p):
            continue
        for name in ("oar2", "hqdefault"):
            try:
                url = f"https://i.ytimg.com/vi/{v['id']}/{name}.jpg"
                req = urllib.request.Request(url, headers={"User-Agent": "aiwebio-site-builder/1.0"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = r.read()
                if len(data) > 3000:
                    open(p, "wb").write(data)
                    break
            except Exception:
                continue


CSS = """
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    font-family: 'Noto Naskh Arabic', 'Segoe UI', Tahoma, sans-serif;
    background: radial-gradient(1200px 800px at 50% -10%, #1b3a52 0%, #0e1f30 55%, #0a1725 100%);
    color:#f4f1e6; min-height:100vh; display:flex; flex-direction:column;
    align-items:center; justify-content:center; text-align:center; padding:48px 24px;
  }
  .logo { width:120px; height:120px; border-radius:28px; box-shadow:0 8px 40px rgba(127,231,234,.25); margin-bottom:28px; }
  h1 { font-size:44px; color:#7fe7ea; margin-bottom:6px; letter-spacing:.5px; white-space:nowrap; }
  h1 .ar { white-space:nowrap; color:#fff5d7; font-weight:600; }
  .tagline { font-size:24px; line-height:1.9; color:#f4f1e6; max-width:620px; margin-bottom:40px; }
  .links { display:flex; gap:18px; flex-wrap:wrap; justify-content:center; }
  .links a {
    display:inline-block; min-width:190px; padding:16px 26px; border-radius:16px;
    background:rgba(15,40,58,.85); border:1.5px solid rgba(112,204,211,.55);
    color:#a4fbf9; text-decoration:none; font-size:20px; transition:.2s;
  }
  .links a small { display:block; color:#fff5d7; font-size:15px; margin-top:4px; direction:ltr; }
  .links a:hover { background:rgba(24,60,84,.95); transform:translateY(-2px); }
  footer { margin-top:56px; font-size:14px; color:#7d93a5; direction:ltr; }

  .gallery { width:100%; max-width:1080px; margin-top:56px; }
  .grid { display:grid; grid-template-columns:repeat(3,1fr); gap:22px; }
  .card { background:rgba(15,40,58,.85); border:1.5px solid rgba(112,204,211,.4); border-radius:18px; padding:14px; text-align:right; }
  .card .thumb img { width:100%; aspect-ratio:9/16; object-fit:cover; border-radius:12px; display:block; }
  .card h3 { font-size:18px; color:#fff5d7; margin:12px 0 4px; line-height:1.6; }
  .card time { font-size:13px; color:#7d93a5; direction:ltr; display:inline-block; }
  .card .excerpt { font-size:15px; color:#c9d6e2; line-height:1.8; margin-top:8px; }
  .card .more { background:none; border:none; color:#7fe7ea; cursor:pointer; font-size:14px; font-family:inherit; margin-top:6px; padding:0; }
  .card .more:hover { text-decoration:underline; }
  .fulldesc { display:none; }

  .overlay { position:fixed; inset:0; background:rgba(4,12,20,.72); display:none; align-items:center; justify-content:center; padding:20px; z-index:50; }
  .overlay.open { display:flex; }
  .panel { background:#0f283a; border:1.5px solid rgba(112,204,211,.6); border-radius:16px; max-width:560px; width:100%; max-height:80vh; overflow-y:auto; padding:22px 24px; text-align:right; position:relative; }
  .panel h4 { color:#fff5d7; font-size:18px; line-height:1.6; margin-bottom:10px; padding-left:34px; }
  .panel .pbody { color:#d7e3ee; font-size:15px; line-height:1.9; white-space:pre-wrap; }
  .panel .pdate { color:#7d93a5; font-size:13px; direction:ltr; display:block; margin-top:12px; text-align:left; }
  .panel .plink { color:#7fe7ea; font-size:14px; display:inline-block; margin-top:10px; }
  .panel .x { position:absolute; top:10px; left:12px; background:none; border:none; color:#7fe7ea; font-size:24px; cursor:pointer; line-height:1; padding:4px 6px; }

  @media (max-width:760px){
    .grid{ grid-template-columns:repeat(2,1fr); gap:12px; }
    h1{ font-size:29px; letter-spacing:0; }
    .tagline{ font-size:19px; margin-bottom:28px; }
    .card{ padding:10px; border-radius:14px; }
    .card h3{ font-size:14px; }
    .card .excerpt{ font-size:13px; }
    .card .more{ font-size:13px; }
    .logo{ width:96px; height:96px; margin-bottom:20px; }
  }
"""

JS = """
var overlay = document.getElementById('overlay');
var panel = document.getElementById('panel');
function openDesc(id) {
  var d = document.getElementById('fd-' + id);
  if (!d) return;
  document.getElementById('mtitle').textContent = d.getAttribute('data-title');
  document.getElementById('mbody').textContent = d.textContent;
  document.getElementById('mdate').textContent = d.getAttribute('data-date');
  document.getElementById('mlink').href = d.getAttribute('data-url');
  overlay.classList.add('open');
}
function closeDesc() { overlay.classList.remove('open'); }
panel.addEventListener('mouseleave', closeDesc);
overlay.addEventListener('click', function (e) { if (e.target === overlay) closeDesc(); });
document.getElementById('xbtn').addEventListener('click', closeDesc);
if (location.hash.indexOf('#desc-') === 0) openDesc(location.hash.slice(6));
"""


def build_html(vids):
    cards, hidden, ld = [], [], []
    for v in vids:
        t = html.escape(v["title"])
        ex = html.escape(first_sentence(v["desc"]))
        full = html.escape(v["desc"])
        url = f"https://www.youtube.com/shorts/{v['id']}"
        cards.append(f"""    <article class="card">
      <a class="thumb" href="{url}" target="_blank" rel="noopener">
        <img src="thumbs/{v['id']}.jpg" alt="{t}" loading="lazy">
      </a>
      <h3>{t}</h3>
      <time datetime="{v['date']}">{v['date']}</time>
      <p class="excerpt">{ex}</p>
      <button class="more" onclick="openDesc('{v['id']}')">المزيد</button>
    </article>""")
        hidden.append(
            f'  <div class="fulldesc" id="fd-{v["id"]}" data-title="{t}" '
            f'data-date="{v["date"]}" data-url="{url}">{full}</div>'
        )
        ld.append({
            "@type": "VideoObject", "name": v["title"], "description": v["desc"],
            "thumbnailUrl": f"https://i.ytimg.com/vi/{v['id']}/oar2.jpg",
            "uploadDate": v["date"], "url": url,
            "embedUrl": f"https://www.youtube.com/embed/{v['id']}",
        })
    itemlist = json.dumps(
        {"@context": "https://schema.org", "@type": "ItemList",
         "name": "فيديوهات AiWebio", "itemListElement": ld},
        ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AiWebio | آي ويبيو — نصيحة تقنية كل يوم</title>
<meta name="description" content="قناة AiWebio (آي ويبيو): نصايح تقنية وأمن سيبراني وأدوات ذكاء اصطناعي كل يوم. تابعنا ع يوتيوب وتيك توك وإنستغرام.">
<link rel="canonical" href="{SITE}/">
<link rel="alternate" type="application/rss+xml" title="AiWebio videos" href="{SITE}/feed.xml">
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "Organization",
  "name": "AiWebio",
  "alternateName": "آي ويبيو",
  "url": "{SITE}/",
  "logo": "{SITE}/logo.png",
  "description": "نصايح تقنية وأمن سيبراني وأدوات ذكاء اصطناعي كل يوم.",
  "sameAs": [
    "https://www.youtube.com/@aiwebio",
    "https://www.tiktok.com/@aiwebio",
    "https://www.instagram.com/aiwebio_ar"
  ]
}}
</script>
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "WebSite",
  "name": "AiWebio",
  "alternateName": "آي ويبيو",
  "url": "{SITE}/"
}}
</script>
<style>{CSS}</style>
<script type="application/ld+json">
{itemlist}
</script>
</head>
<body>
  <img class="logo" src="logo.png" alt="AiWebio logo">
  <h1><span dir="ltr">AiWebio</span> <span class="ar">| آي ويبيو</span></h1>
  <p class="tagline">نصايح تقنية وأمن سيبراني وأدوات ذكاء اصطناعي كل يوم، باختصار.</p>
  <nav class="links">
    <a href="https://www.youtube.com/@aiwebio">يوتيوب<small>@aiwebio</small></a>
    <a href="https://www.tiktok.com/@aiwebio">تيك توك<small>@aiwebio</small></a>
    <a href="https://www.instagram.com/aiwebio_ar">إنستغرام<small>@aiwebio_ar</small></a>
  </nav>

  <section class="gallery">
    <div class="grid">
{chr(10).join(cards)}
    </div>
  </section>

{chr(10).join(hidden)}

  <div class="overlay" id="overlay">
    <div class="panel" id="panel" role="dialog" aria-modal="true">
      <button class="x" id="xbtn" aria-label="إغلاق">×</button>
      <h4 id="mtitle"></h4>
      <div class="pbody" id="mbody"></div>
      <a class="plink" id="mlink" target="_blank" rel="noopener">المشاهدة على يوتيوب</a>
      <span class="pdate" id="mdate"></span>
    </div>
  </div>

  <footer>aiwebio.com</footer>
<script>{JS}</script>
</body>
</html>
"""


def cdata(text):
    return "<![CDATA[" + text.replace("]]>", "]] >") + "]]>"


def build_feed(vids):
    items = []
    for v in vids:
        url = f"https://www.youtube.com/shorts/{v['id']}"
        items.append(f"""  <item>
    <title>{html.escape(v['title'])}</title>
    <link>{url}</link>
    <guid isPermaLink="true">{url}</guid>
    <pubDate>{v['date']}T12:00:00Z</pubDate>
    <description>{cdata(v['desc'])}</description>
  </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>AiWebio | آي ويبيو</title>
  <link>{SITE}/</link>
  <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>
  <description>نصايح تقنية وأمن سيبراني وأدوات ذكاء اصطناعي كل يوم، باختصار.</description>
  <language>ar</language>
{chr(10).join(items)}
</channel>
</rss>
"""


ROBOTS = """User-agent: *
Allow: /

User-agent: GPTBot
Disallow: /

User-agent: OAI-SearchBot
Allow: /

User-agent: ChatGPT-User
Allow: /

Sitemap: https://aiwebio.com/sitemap.xml
"""

SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://aiwebio.com/</loc></url>
</urlset>
"""


def main():
    vids = fetch_videos()
    if not vids:
        sys.exit("no videos in feed; keeping existing site")
    download_thumbs(vids)
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(build_html(vids))
    open(os.path.join(OUT, "feed.xml"), "w", encoding="utf-8").write(build_feed(vids))
    open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8").write(ROBOTS)
    open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8").write(SITEMAP)
    print(f"built site with {len(vids)} videos, latest {vids[0]['date']}")


if __name__ == "__main__":
    main()
