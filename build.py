#!/usr/bin/env python3
"""AiWebio gallery builder.

Fetches the AiWebio YouTube channel RSS feed and regenerates the static site:
  index.html  hero + gallery (one-sentence excerpts, links to dedicated watch pages)
  watch/      per-video YouTube player and full original description
  feed.xml    gallery-owned RSS: title + full original description + YouTube link
  robots.txt  OAI-SearchBot allowed, GPTBot disallowed, sitemap reference
  sitemap.xml single-page sitemap
  thumbs/     poster images (downloaded once, reused)

All external text (titles, descriptions) is HTML- or XML-escaped at output.
"""
import html, json, os, re, sys, time, urllib.request, xml.etree.ElementTree as ET
from urllib.error import HTTPError, URLError
from datetime import datetime

FEED_URL = "https://www.youtube.com/feeds/videos.xml?channel_id=UCEvQH2218jqmtV8wDp_dd6w"
SITE = "https://aiwebio.com"
OUT = os.path.dirname(os.path.abspath(__file__))

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


def fetch_videos():
    if os.environ.get('AIWEBIO_DEPLOY_PUBLISHED_BASELINE') == 'true':
        rss = ET.parse(os.path.join(OUT, 'feed.xml'))
        if rss.findtext('channel/link') != SITE + '/':
            sys.exit('Unexpected site in the checked-in public feed')
        baseline = []
        for item in rss.findall('channel/item'):
            link = item.findtext('link', '')
            match = re.fullmatch(r'https://www\.youtube\.com/shorts/([A-Za-z0-9_-]{11})', link)
            published = datetime.fromisoformat(item.findtext('pubDate').replace('Z', '+00:00')).isoformat()
            if not match:
                sys.exit('Unexpected YouTube URL in the checked-in public feed')
            baseline.append(dict(id=match[1], title=item.findtext('title', ''), date=published[:10],
                                 published=published, desc=item.findtext('description', '')))
        return baseline
    req = urllib.request.Request(FEED_URL, headers={"User-Agent": "aiwebio-site-builder/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                root = ET.fromstring(r.read(150001))
            break
        except HTTPError as exc:
            if attempt == 2 or exc.code not in {500, 502, 503, 504}:
                raise
        except (URLError, TimeoutError):
            if attempt == 2:
                raise
        time.sleep(10 * (attempt + 1))
    vids = []
    for e in root.findall("atom:entry", NS):
        vid = e.findtext("yt:videoId", namespaces=NS)
        if not vid or not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            continue
        title = e.findtext("atom:title", namespaces=NS) or ""
        published = e.findtext("atom:published", namespaces=NS) or ""
        try:
            parsed_published = datetime.fromisoformat(published.replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed_published.tzinfo is None:
            continue
        published = parsed_published.isoformat()
        grp = e.find("media:group", NS)
        desc = grp.findtext("media:description", namespaces=NS) if grp is not None else ""
        vids.append({
            "id": vid,
            "title": title.strip(),
            "date": published[:10],
            "published": published,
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
  .gallery-search { max-width:640px; margin:0 auto 22px; text-align:right; }
  .gallery-search label { display:block; margin-bottom:6px; }
  .search-row { display:flex; gap:8px; }
  .search-row input,.search-row button { font:inherit; border:1px solid #56949b; border-radius:9px; padding:9px 12px; background:#0f283a; color:#f4f1e6; }
  .search-row input { flex:1; min-width:0; }
  .search-row button { cursor:pointer; color:#a4fbf9; }
  .search-status { color:#c9d6e2; margin-top:8px; }
  [hidden] { display:none !important; }
  .grid { display:grid; grid-template-columns:repeat(3,1fr); gap:22px; }
  .card { background:rgba(15,40,58,.85); border:1.5px solid rgba(112,204,211,.4); border-radius:18px; padding:14px; text-align:right; }
  .card .thumb img { width:100%; aspect-ratio:9/16; object-fit:cover; border-radius:12px; display:block; }
  .card h3 { font-size:18px; color:#fff5d7; margin:12px 0 4px; line-height:1.6; }
  .card time { font-size:13px; color:#7d93a5; direction:ltr; display:inline-block; }
  .card .excerpt { font-size:15px; color:#c9d6e2; line-height:1.8; margin-top:8px; }
  .card .more { background:none; border:none; color:#7fe7ea; cursor:pointer; font-size:14px; font-family:inherit; margin-top:6px; padding:0; display:inline-block; text-decoration:none; }
  .card .more:hover { text-decoration:underline; }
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

SEARCH_JS = r"""
const searchForm = document.querySelector('.gallery-search');
const searchInput = document.getElementById('gallery-query');
const searchStatus = document.getElementById('search-status');
const normalize = value => value.normalize('NFKC').toLowerCase()
  .replace(/[\u064b-\u065f\u0670\u0640]/g, '')
  .replace(/[أإآٱ]/g, 'ا').replace(/ى/g, 'ي');
const docs = [...document.querySelectorAll('.card')].map(card => ({
  card, text: normalize(card.querySelector('h3').textContent + ' ' + card.dataset.description)
}));
function searchGallery() {
  const terms = normalize(searchInput.value.slice(0, 120)).slice(0, 120).trim().split(/\s+/).filter(Boolean);
  let count = 0;
  for (const {card, text} of docs) {
    const match = terms.every(term => text.includes(term));
    card.hidden = !match;
    if (match) count++;
  }
  searchStatus.hidden = !terms.length;
  searchStatus.textContent = count ? `عدد الفيديوهات المطابقة: ${count}` : 'ما في فيديوهات مطابقة.';
}
searchForm.addEventListener('submit', event => { event.preventDefault(); searchGallery(); });
searchInput.addEventListener('input', () => { if (!searchInput.value.trim()) searchGallery(); });
searchForm.hidden = false;
"""


def build_html(vids):
    cards = []
    for v in vids:
        t = html.escape(v["title"])
        ex = html.escape(first_sentence(v["desc"]))
        watch = f'/watch/{v["id"]}/'
        url = f"https://www.youtube.com/shorts/{v['id']}"
        description = html.escape(v["desc"])
        cards.append(f"""    <article class="card" data-description="{description}">
      <a class="thumb" href="{url}" target="_blank" rel="noopener">
        <img src="thumbs/{v['id']}.jpg" alt="{t}" loading="lazy">
      </a>
      <h3>{t}</h3>
      <time datetime="{v['date']}">{v['date']}</time>
      <p class="excerpt">{ex}</p>
      <a class="more" href="{watch}" target="_blank" rel="noopener" aria-label="المزيد: {t} (تبويب جديد)">المزيد</a>
    </article>""")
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
    <form class="gallery-search" role="search" hidden>
      <label for="gallery-query">ابحث بالفيديوهات</label>
      <div class="search-row">
        <input type="search" id="gallery-query" maxlength="120" placeholder="مثلاً: LibreOffice" autocomplete="off">
        <button type="submit">بحث</button>
      </div>
      <p class="search-status" id="search-status" role="status" hidden></p>
    </form>
    <div class="grid">
{chr(10).join(cards)}
    </div>
  </section>

  <footer>aiwebio.com</footer>
<script>{SEARCH_JS}</script>
</body>
</html>
"""


def cdata(text):
    return "<![CDATA[" + text.replace("]]>", "]]]]><![CDATA[>") + "]]>"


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

def watch_url(v):
    return f'{SITE}/watch/{v["id"]}/'


def build_watch(v):
    vid = v['id']
    title = html.escape(v['title'])
    desc = html.escape(v['desc'])
    url = watch_url(v)
    youtube = f'https://www.youtube.com/shorts/{vid}'
    embed = f'https://www.youtube-nocookie.com/embed/{vid}'
    thumb = f'{SITE}/thumbs/{vid}.jpg'
    structured = json.dumps({
        '@context': 'https://schema.org', '@type': 'VideoObject',
        'name': v['title'], 'description': v['desc'], 'thumbnailUrl': [thumb],
        'uploadDate': v['published'], 'embedUrl': embed, 'url': url,
    }, ensure_ascii=False).replace('<', '\\u003c')
    return f'''<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="canonical" href="{url}">
<meta name="description" content="{html.escape(first_sentence(v['desc']))}">
<script type="application/ld+json">{structured}</script>
<style>
  *{{box-sizing:border-box}}
  body{{margin:0;background:#0a1725;color:#f4f1e6;font-family:'Segoe UI',Tahoma,sans-serif;line-height:1.7}}
  main{{max-width:720px;margin:auto;padding:18px 16px 36px}}
  a{{color:#a4fbf9}}
  h1{{font-size:clamp(1.15rem,4vw,1.6rem);line-height:1.4;margin:14px 0}}
  iframe{{display:block;width:min(100%,320px);aspect-ratio:9/16;border:0;border-radius:12px;background:#000;margin:0 auto}}
  .details{{margin-top:16px;padding:14px 16px;background:#0f283a;border:1px solid #367180;border-radius:12px;overflow-wrap:anywhere}}
  .description{{white-space:pre-wrap;margin:12px 0 0}}
  time{{color:#a4bdc9}}
</style>
</head>
<body>
<main>
<a href="/">الرجوع للمعرض</a>
<h1>{title}</h1>
<iframe src="{embed}" title="{title}" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>
<section class="details" aria-label="وصف الفيديو">
<time datetime="{v['date']}">{v['date']}</time>
<p class="description">{desc}</p>
<p><a href="{youtube}" target="_blank" rel="noopener">المشاهدة على يوتيوب</a></p>
</section>
</main>
</body>
</html>
'''


def build_sitemap(vids):
    urls = [SITE + '/'] + [watch_url(v) for v in vids]
    entries = '\n'.join(f'  <url><loc>{u}</loc></url>' for u in urls)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
'''


def main():
    vids = fetch_videos()
    if not vids:
        sys.exit("no videos in feed; keeping existing site")
    download_thumbs(vids)
    open(os.path.join(OUT, "index.html"), "w", encoding="utf-8").write(build_html(vids))
    open(os.path.join(OUT, "feed.xml"), "w", encoding="utf-8").write(build_feed(vids))
    open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8").write(ROBOTS)
    open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8").write(build_sitemap(vids))
    for v in vids:
        folder = os.path.join(OUT, "watch", v["id"])
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
            f.write(build_watch(v))
    print(f"built site with {len(vids)} videos, latest {vids[0]['date']}")


if __name__ == "__main__":
    main()
