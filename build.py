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
FACEBOOK_URL = "https://www.facebook.com/aiwebio"
FOLLOW_LINKS = (
    "https://aiwebio.com/",
    "https://www.youtube.com/@aiwebio",
    "https://www.tiktok.com/@aiwebio",
    "https://www.instagram.com/aiwebio_ar",
    FACEBOOK_URL,
)
OUT = os.path.dirname(os.path.abspath(__file__))

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}


def fetch_videos():
    if os.environ.get('AIWEBIO_DEPLOY_PUBLISHED_BASELINE') == 'true':
        state_path = os.path.join(OUT, os.environ.get('AIWEBIO_ARCHIVE_STATE', 'archive-state.json'))
        current_catalog = stored_rows(state_path)
        if current_catalog:
            return current_catalog[:15]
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


def video_description(text):
    """Add the Facebook follow link unless the source description already has it."""
    if re.search(r"https?://(?:www\.)?facebook\.com/aiwebio(?:[/?#]|\b)", text, re.IGNORECASE):
        return text
    follow_line = f"تابعنا على فيسبوك: {FACEBOOK_URL}"
    return f"{text}\n{follow_line}" if text else follow_line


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
  .archive-nav { margin:0 auto 16px; }
  .archive-nav a { color:#a4fbf9; margin:0 6px; }
  .all-videos { display:inline-block; margin:28px auto 0; padding:14px 28px; border-radius:16px; background:rgba(15,40,58,.85); border:1.5px solid rgba(112,204,211,.55); color:#a4fbf9; text-decoration:none; font-size:19px; }
  .all-videos:hover { background:rgba(24,60,84,.95); }
  .pager { display:flex; gap:10px; align-items:center; justify-content:center; flex-wrap:wrap; margin:22px auto 0; font-size:16px; color:#c9d6e2; }
  .pager a { color:#a4fbf9; }
  .pager input { width:76px; font:inherit; border:1px solid #56949b; border-radius:9px; padding:9px 12px; background:#0f283a; color:#f4f1e6; text-align:center; }
  .pager button { font:inherit; border:1px solid #56949b; border-radius:9px; padding:9px 16px; background:#0f283a; color:#a4fbf9; cursor:pointer; }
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
    .card time { min-height:28px; padding:5px 0; line-height:18px; }
    .card .more { display:inline-flex; align-items:center; min-height:32px; padding:8px 10px; line-height:16px; }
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
const grid = document.querySelector('.grid');
const original = [...grid.querySelectorAll('.card')];
const docs = original.map(card => ({
  card, text: normalize(card.querySelector('h3').textContent + ' ' + card.dataset.description)
}));
let archiveIndex;
let querySerial = 0;
const isArchive = true;
function resultCard(record) {
  const card = document.createElement('article');
  card.className = 'card';
  const link = document.createElement('a');
  link.className = 'thumb';
  link.href = 'https://www.youtube.com/shorts/' + record.id;
  link.target = '_blank'; link.rel = 'noopener';
  const image = document.createElement('img');
  image.src = '/thumbs/' + record.id + '.jpg'; image.alt = record.title; image.loading = 'lazy';
  link.append(image);
  const title = document.createElement('h3'); title.textContent = record.title;
  const date = document.createElement('time'); date.dateTime = record.date; date.textContent = record.date;
  const more = document.createElement('a'); more.className = 'more'; more.textContent = 'المزيد';
  more.href = '/watch/' + record.id + '/'; more.target = '_blank'; more.rel = 'noopener';
  const excerpt = document.createElement('p'); excerpt.className = 'excerpt';
  const line = (record.desc || '').split('\n')[0];
  excerpt.textContent = line.length > 140 ? line.slice(0, 139) + '…' : line;
  card.append(link, title, date, excerpt, more);
  return card;
}
async function searchGallery() {
  const q = ++querySerial;
  const terms = normalize(searchInput.value.slice(0, 120)).slice(0, 120).trim().split(/\s+/).filter(Boolean);
  let count = 0;
  if (isArchive && terms.length) {
    searchStatus.hidden = false;
    searchStatus.textContent = 'عم نبحث بالأرشيف…';
    try {
      if (!archiveIndex) {
        const response = await fetch('/archive/index-data.json');
        if (!response.ok) throw new Error('Archive missing');
        archiveIndex = await response.json();
      }
      if (q !== querySerial) return;
      const hits = archiveIndex.filter(row => /^[A-Za-z0-9_-]{11}$/.test(row.id) &&
        terms.every(term => normalize(row.title + ' ' + row.desc).includes(term)));
      grid.replaceChildren(...hits.map(resultCard));
      count = hits.length;
    } catch {
      if (q !== querySerial) return;
      grid.replaceChildren(...original);
      searchStatus.textContent = 'البحث بالأرشيف مو متاح حالياً.';
      return;
    }
  } else {
    if (isArchive) grid.replaceChildren(...original);
    for (const {card, text} of docs) {
      const match = terms.every(term => text.includes(term));
      card.hidden = !match;
      if (match) count++;
    }
  }
  searchStatus.hidden = !terms.length;
  searchStatus.textContent = count ? `عدد الفيديوهات المطابقة: ${count}` : 'ما في فيديوهات مطابقة.';
}
searchForm.addEventListener('submit', event => { event.preventDefault(); searchGallery(); });
searchInput.addEventListener('input', () => { if (!searchInput.value.trim()) searchGallery(); });
searchForm.hidden = false;
function jumpToArchivePage(event) {
  event.preventDefault();
  const input = event.target.querySelector('input[type="number"]');
  const max = parseInt(input.max, 10);
  let n = parseInt(input.value, 10);
  if (isNaN(n)) n = 1;
  n = Math.min(Math.max(n, 1), max);
  window.location.href = n <= 1 ? '/archive/' : '/archive/' + n + '/';
  return false;
}
"""


def build_html(vids, archive_path=None, previous=None, following=None, page=1, pages=1, total=0):
    cards = []
    for v in vids:
        t = html.escape(v["title"])
        ex = html.escape(first_sentence(v["desc"]))
        watch = f'/watch/{v["id"]}/'
        url = f"https://www.youtube.com/shorts/{v['id']}"
        description = html.escape(v["desc"])
        cards.append(f"""    <article class="card" data-description="{description}">
      <a class="thumb" href="{url}" target="_blank" rel="noopener">
        <img src="/thumbs/{v['id']}.jpg" alt="{t}" loading="lazy">
      </a>
      <h3>{t}</h3>
      <time datetime="{v['date']}">{v['date']}</time>
      <p class="excerpt">{ex}</p>
      <a class="more" href="{watch}" target="_blank" rel="noopener" aria-label="المزيد: {t} (تبويب جديد)">المزيد</a>
    </article>""")
    is_home = archive_path is None
    canonical = SITE + (archive_path or '/')
    archive_nav = '<p><a href="/archive/">كل الفيديوهات</a></p>' if is_home else '<p><a href="/">الرجوع للمعرض</a></p>'
    if previous:
        archive_nav += f'<a href="{previous}">الصفحة السابقة</a> '
    if following:
        archive_nav += f'<a href="{following}">الصفحة التالية</a>'
    search_help = '<p>البحث بيشمل كل فيديوهات الأرشيف.</p>'
    jump = (f'<form class="pager" onsubmit="return jumpToArchivePage(event)">'
            f'<label for="page-number">صفحة</label>'
            f'<input type="number" id="page-number" min="1" max="{pages}" value="{page}" inputmode="numeric">'
            f'<span>من {pages}</span>'
            f'<button type="submit">انتقال</button></form>') if pages > 1 else ''
    if is_home:
        bottom_nav = f'<p><a class="all-videos" href="/archive/">كل الفيديوهات ({total})</a></p>' + jump
    else:
        bottom_nav = '<nav class="pager" aria-label="صفحات الأرشيف">'
        if previous:
            bottom_nav += f'<a href="{previous}">الصفحة السابقة</a>'
        bottom_nav += jump
        if following:
            bottom_nav += f'<a href="{following}">الصفحة التالية</a>'
        bottom_nav += '</nav>'
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AiWebio | نصيحة تقنية كل يوم</title>
<meta name="description" content="قناة AiWebio: نصايح تقنية وأمن سيبراني وأدوات ذكاء اصطناعي كل يوم. تابعنا ع يوتيوب وتيك توك وإنستغرام.">
<link rel="canonical" href="{canonical}">
<link rel="alternate" type="application/rss+xml" title="AiWebio videos" href="{SITE}/feed.xml">
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "Organization",
  "name": "AiWebio",
  "url": "{SITE}/",
  "logo": "{SITE}/logo.png",
  "description": "نصايح تقنية وأمن سيبراني وأدوات ذكاء اصطناعي كل يوم.",
  "sameAs": [
    "https://www.youtube.com/@aiwebio",
    "https://www.tiktok.com/@aiwebio",
    "https://www.instagram.com/aiwebio_ar",
    "{FACEBOOK_URL}"
  ]
}}
</script>
<script type="application/ld+json">
{{
  "@context": "https://schema.org",
  "@type": "WebSite",
  "name": "AiWebio",
  "url": "{SITE}/"
}}
</script>
<style>{CSS}</style>
</head>
<body>
  <img class="logo" src="/logo.png" alt="AiWebio logo">
  <h1 dir="ltr">AiWebio | <span class="ar">إي آي ويبيو</span></h1>
  <p class="tagline">نصايح تقنية وأمن سيبراني وأدوات ذكاء اصطناعي كل يوم، باختصار.</p>
  <nav class="links">
    <a href="https://www.youtube.com/@aiwebio">يوتيوب<small>@aiwebio</small></a>
    <a href="https://www.tiktok.com/@aiwebio">تيك توك<small>@aiwebio</small></a>
    <a href="https://www.instagram.com/aiwebio_ar">إنستغرام<small>@aiwebio_ar</small></a>
    <a href="{FACEBOOK_URL}">فيسبوك<small>@aiwebio</small></a>
  </nav>

  <section class="gallery">
    <form class="gallery-search" role="search" hidden>
      <label for="gallery-query">ابحث بالفيديوهات</label>
      {search_help}
      <div class="search-row">
        <input type="search" id="gallery-query" maxlength="120" placeholder="مثلاً: LibreOffice" autocomplete="off">
        <button type="submit">بحث</button>
      </div>
      <p class="search-status" id="search-status" role="status" hidden></p>
    </form>
    <nav class="archive-nav" aria-label="أرشيف الفيديوهات">{archive_nav}</nav>
    <div class="grid">
{chr(10).join(cards)}
    </div>
    {bottom_nav}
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
    <description>{cdata(video_description(v['desc']))}</description>
  </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>AiWebio</title>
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
    rendered_description = video_description(v['desc'])
    desc = html.escape(rendered_description)
    for follow_url in FOLLOW_LINKS:
        anchor = f'<a href="{follow_url}" target="_blank" rel="noopener">{follow_url}</a>'
        desc = desc.replace(html.escape(follow_url), anchor)
    url = watch_url(v)
    youtube = f'https://www.youtube.com/shorts/{vid}'
    embed = f'https://www.youtube-nocookie.com/embed/{vid}'
    thumb = f'{SITE}/thumbs/{vid}.jpg'
    structured = json.dumps({
        '@context': 'https://schema.org', '@type': 'VideoObject',
        'name': v['title'], 'description': rendered_description, 'thumbnailUrl': [thumb],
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


def archive_url(page):
    return '/archive/' if page == 1 else f'/archive/{page}/'


def build_sitemap(vids, page_count):
    urls = [SITE + '/'] + [SITE + archive_url(i) for i in range(1, page_count + 1)] + [watch_url(v) for v in vids]
    entries = '\n'.join(f'  <url><loc>{u}</loc></url>' for u in urls)
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
'''


ARCHIVE_SEED = json.loads('[\n  {\n    "id": "iH2NfCgVVf4",\n    "title": "ثغرة Zero-Click بأندرويد: حدّث جهازك الآن | آي ويبيو #Shorts",\n    "date": "2026-12-04",\n    "desc": "آي ويبيو 💡 تحديث أمني مهم لAndroid: ثغرة Zero-Click بمفكك الفيديو بتخلي كود خبيث يشتغل بدون ما تكبس شي. شيك مستوى التصحيح الأمني بجهازك وحدّث. وصلك التحديث؟ 👇 اشترك بالقناة لتوصلك نصيحة جديدة كل يوم.\\n\\n#آي_ويبيو #أمن_سيبراني #Android #ZeroClick #cybersecurity #Shorts"\n  },\n  {\n    "id": "IX7lCyjRK8w",\n    "title": "Hyv: مساعد ذكاء اصطناعي داخل واتساب | آي ويبيو #Shorts",\n    "date": "2026-12-03",\n    "desc": "آي ويبيو 💡 Hyv: مساعد ذكاء اصطناعي داخل واتساب وتليجرام، بالدعوة فقط هلأ. شو رأيك فيه؟ 👇 خبر تقني، ما جربناه. نشرح أدوات مجانية، مو من صنعنا. #آي_ويبيو #ذكاء_اصطناعي #Hyv #AI #أخبار_تقنية"\n  },\n  {\n    "id": "dygAwThhN1o",\n    "title": "٣ خطوات تحميك من برامج السرقة | آي ويبيو #Shorts",\n    "date": "2026-12-03",\n    "desc": "آي ويبيو 💡 ثلاث خطوات مجانية تحميك من برامج السرقة: مدير كلمات سر مثل Bitwarden، تحقق بخطوتين مع Passkey، وتحديث النظام مع تحميل البرامج من مصادرها الرسمية. أي خطوة بتطبقها اليوم؟ 👇 نشرح أدوات مجانية، مو من صنعنا. #آي_ويبيو #أمن_سيبراني #Passkey #Bitwarden #cybersecurity #Shorts"\n  },\n  {\n    "id": "KUJ5CYDCrpk",\n    "title": "VOLTA: برنامج سرقة بيستعين بالذكاء الاصطناعي | آي ويبيو #Shorts",\n    "date": "2026-12-02",\n    "desc": "آي ويبيو 💡 برنامج سرقة (VOLTA) بيستعين بالذكاء الاصطناعي ليرتب الحسابات الأغلى بعد السرقة، حسب تقرير Cisco Talos. أي حساب عندك الأهم؟ 👇 نشرح أدوات مجانية، مو من صنعنا. #آي_ويبيو #أمن_سيبراني #ذكاء_اصطناعي #cybersecurity #infostealer #Shorts"\n  },\n  {\n    "id": "6ePXLzi6jLI",\n    "title": "مهارة بتدور على مهارات: find-skills #Shorts",\n    "date": "2026-12-01",\n    "desc": "آي ويبيو 💡 مهارة مجانية اسمها find-skills بتدور لك على مهارات للذكاء الاصطناعي وبتثبّت الأنسب. انتبه: بعض المهارات فيها ثغرات، خلّي الذكاء الاصطناعي يفحصها قبل التثبيت. نشرح أدوات مجانية، مو من صنعنا.\\n\\n#آي_ويبيو #ذكاء_اصطناعي #AI #نصائح_تقنية #AgentSkills #Shorts\\n\\nتوضيح الأرقام من دراسة Snyk ToxicSkills (فبراير 2026، فحص 3,984 مهارة): 36.82% من المهارات فيها على الأقل مشكلة أمنية بدرجة غير حرجة، و13.40% فيها على الأقل مشكلة حرجة، و76 مهارة خبيثة مؤكدة."\n  },\n  {\n    "id": "2qMMsZVCxyc",\n    "title": "صورة حقيقية ولا مولّدة؟ #Shorts",\n    "date": "2026-11-30",\n    "desc": "آي ويبيو 💡 صورة صادمة؟ كبّرها، ابحث عنها بـ Google Lens، ودوّر على الخبر بمصدر موثوق قبل ما تشارك. نشرح أدوات مجانية، مو من صنعنا.\\n\\n#آي_ويبيو #ذكاء_اصطناعي #GoogleLens #صور_مزيفة #AI #نصائح_تقنية #Shorts"\n  },\n  {\n    "id": "lid4QgvFaGI",\n    "title": "التحقق بخطوتين: SMS ولا تطبيق؟ #Shorts",\n    "date": "2026-11-30",\n    "desc": "آي ويبيو 💡 التحقق بخطوتين برسالة SMS مو الأقوى. استخدم تطبيق مصادقة مثل Google Authenticator أو Passkey. شو بتستخدم إنت؟ 👇 نشرح أدوات مجانية، مو من صنعنا.\\n\\n#آي_ويبيو #أمن_سيبراني #التحقق_بخطوتين #Passkey #خصوصية #cybersecurity #2FA #Shorts"\n  },\n  {\n    "id": "JbR9R2gXgPQ",\n    "title": "هلوسة الذكاء الاصطناعي 🤖 #Shorts",\n    "date": "2026-11-29",\n    "desc": "آي ويبيو 💡 الذكاء الاصطناعي ممكن يخترع معلومات. اطلب المصدر، قارن الأجوبة، وتحقق من الأرقام. شو أغرب جواب غلط أخذته من ChatGPT أو Gemini؟ 👇\\n\\nنشرح أدوات مجانية، مو من صنعنا.\\n\\n#آي_ويبيو #ذكاء_اصطناعي #ChatGPT #Gemini #هلوسة #AI #نصائح_تقنية #Shorts"\n  },\n  {\n    "id": "beoRjDL-HIA",\n    "title": "قاعدة 3-2-1 للنسخ الاحتياطي 💾 #Shorts",\n    "date": "2026-11-29",\n    "desc": "آي ويبيو 💡 قاعدة 3-2-1: ثلاث نسخ، نوعين مختلفين، ونسخة برا البيت مثل Google Drive. وين بتحفظ صورك؟ 👇\\n\\nنشرح أدوات مجانية، مو من صنعنا.\\n\\n#آي_ويبيو #نسخ_احتياطي #GoogleDrive #خصوصية #نصائح_تقنية #backup #tech #Shorts"\n  },\n  {\n    "id": "aCNQJnP0mcs",\n    "title": "كود QR مزيف 🔐 #Shorts",\n    "date": "2026-11-29",\n    "desc": "آي ويبيو 💡 ملصق QR مزيف ممكن يودّيك على موقع احتيال. دقق بالرابط قبل ما تفتحه وافحصه بـ VirusTotal. شفت ملصق QR مشبوه قبل؟ 👇\\n\\nنشرح أدوات مجانية، مو من صنعنا.\\n\\n#آي_ويبيو #أمن_سيبراني #QR #احتيال #VirusTotal #cybersecurity #scam #Shorts"\n  },\n  {\n    "id": "SzigwFNDKb0",\n    "title": "لخّص ملف PDF بثواني 🔐 #Shorts",\n    "date": "2026-11-28",\n    "desc": "آي ويبيو 💡 Google NotebookLM مجاني: ارفع الملف واسأله وبيجاوبك مع المصدر. جربته؟ 👇\\n\\nنشرح أدوات مجانية، مو من صنعنا.\\n\\n#آي_ويبيو #ذكاء_اصطناعي #NotebookLM #Google #نصائح_تقنية #AI #productivity #Shorts"\n  },\n  {\n    "id": "12RO11T_5hE",\n    "title": "واي فاي المقهى 🔐 #Shorts",\n    "date": "2026-11-28",\n    "desc": "آي ويبيو 💡 3 قواعد للواي فاي العام: https، لا بنك، وVPN موثوق عند الحاجة. وين آخر مرة اتصلت بواي فاي عام؟ 👇\\n\\n#آي_ويبيو #واي_فاي #أمن_سيبراني #VPN #خصوصية #publicwifi #cybersecurity #Shorts"\n  },\n  {\n    "id": "ij-WwYU3Rio",\n    "title": "هل إيميلك مسرّب؟ 🔐 #Shorts",\n    "date": "2026-11-28",\n    "desc": "آي ويبيو 💡 افحص إيميلك مجاناً بموقع Have I Been Pwned، وإذا ظهر مسرّب غيّر كلمة السر فوراً. شو كانت النتيجة عندك؟ 👇\\n\\n#آي_ويبيو #اختراق #أمن_سيبراني #HaveIBeenPwned #خصوصية #cybersecurity #databreach #Shorts"\n  },\n  {\n    "id": "qWGEOJACOUY",\n    "title": "3 حيل للذكاء الاصطناعي 🔐 #Shorts",\n    "date": "2026-11-27",\n    "desc": "آي ويبيو 💡 3 حيل تخلي جوابات الذكاء الاصطناعي أدق بكثير مع Gemini وChatGPT. أي أداة بتستخدم؟ 👇\\n\\n#آي_ويبيو #ذكاء_اصطناعي #ChatGPT #Gemini #نصائح_تقنية #AI #prompts #Shorts"\n  },\n  {\n    "id": "TBWEpMvZKGg",\n    "title": "رسالة من البنك؟ 🔐 #Shorts",\n    "date": "2026-11-27",\n    "desc": "آي ويبيو 💡 3 علامات تكشف رسائل التصيد، وافحص الروابط المشبوهة بـ VirusTotal. وصلتك رسالة مشبوهة من قبل؟ 👇\\n\\n#آي_ويبيو #تصيد #احتيال #أمن_سيبراني #VirusTotal #phishing #scam #cybersecurity #Shorts"\n  },\n  {\n    "id": "VFVAdGXVOQQ",\n    "title": "كلمة سرك بخطر؟ 🔐 #Shorts",\n    "date": "2026-11-27",\n    "desc": "آي ويبيو 💡 كلمة سر واحدة لكل حساباتك = خطر! جرب Bitwarden (مجاني) وفعّل التحقق بخطوتين. أي خطوة بتطبقها اليوم؟ 👇\\n\\n#آي_ويبيو #أمن_سيبراني #كلمات_السر #Bitwarden #cybersecurity #passwords #Shorts"\n  }\n]\n')


def stored_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def merge_catalog(fresh):
    catalog = {row['id']: dict(row, published=row['date']) for row in ARCHIVE_SEED}
    for source in (os.environ.get('AIWEBIO_ARCHIVE_STATE', 'archive-state.json'),):
        path = os.path.join(OUT, source)
        for row in stored_rows(path):
            if not re.fullmatch(r'[A-Za-z0-9_-]{11}', row['id']):
                sys.exit('Invalid ID in public archive catalog')
            day = datetime.fromisoformat(row['date']).date().isoformat()
            row.setdefault('published', day)
            catalog[row['id']] = row
    exclusion = os.path.join(OUT, 'archive-exclude.txt')
    blocked = set()
    if os.path.isfile(exclusion):
        with open(exclusion, encoding='utf-8') as f:
            blocked = {line.strip() for line in f if line.strip() and not line.startswith('#')}
    for row in fresh:
        catalog[row['id']] = row
    for identifier in blocked:
        catalog.pop(identifier, None)
    # Python sort is stable; put the latest feed's ordering first for equal dates.
    feed_ids = [row['id'] for row in fresh if row['id'] in catalog]
    ids = feed_ids + [identifier for identifier in catalog if identifier not in feed_ids]
    return sorted((catalog[identifier] for identifier in ids), key=lambda row: row['date'], reverse=True)


def main():
    if os.environ.get('AIWEBIO_ARCHIVE_RELEASE') != 'true':
        sys.exit('Archive requires the matching release workflow; leaving current site unchanged')
    fresh = fetch_videos()
    if not fresh:
        sys.exit('no videos in feed; keeping existing site')
    # Videos the RSS window has aged out are kept in archive-extra.json and merged here.
    extra_path = os.path.join(OUT, 'archive-extra.json')
    if os.path.isfile(extra_path):
        with open(extra_path, encoding='utf-8') as f:
            extra_rows = json.load(f)
        have = {row['id'] for row in fresh}
        for row in extra_rows:
            if row.get('id') and row['id'] not in have:
                fresh.append(row)
                have.add(row['id'])
    vids = merge_catalog(fresh)
    download_thumbs(vids)
    root = os.path.join(OUT, 'archive')
    os.makedirs(root, exist_ok=True)
    # Crawlable archive pages show all cards across pages. Their search can reach the entire catalog.
    size = 20
    pages = (len(vids) + size - 1) // size
    for page in range(1, pages + 1):
        path = os.path.join(OUT, archive_url(page).strip('/'))
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, 'index.html'), 'w', encoding='utf-8') as f:
            f.write(build_html(vids[(page-1)*size:page*size], archive_url(page),
                               archive_url(page-1) if page > 1 else None,
                               archive_url(page+1) if page < pages else None,
                               page=page, pages=pages, total=len(vids)))
    with open(os.path.join(OUT, 'archive-state.json'), 'w', encoding='utf-8') as f:
        json.dump(vids, f, ensure_ascii=False, indent=2)
        f.write('\n')
    with open(os.path.join(root, 'index-data.json'), 'w', encoding='utf-8') as f:
        json.dump(vids, f, ensure_ascii=False)
    open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(build_html(vids[:15], pages=pages, total=len(vids)))
    open(os.path.join(OUT, 'feed.xml'), 'w', encoding='utf-8').write(build_feed(vids[:15]))
    open(os.path.join(OUT, 'robots.txt'), 'w', encoding='utf-8').write(ROBOTS)
    open(os.path.join(OUT, 'sitemap.xml'), 'w', encoding='utf-8').write(build_sitemap(vids, pages))
    for v in vids:
        folder = os.path.join(OUT, 'watch', v['id'])
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, 'index.html'), 'w', encoding='utf-8') as f:
            f.write(build_watch(v))
    print(f'built site with {len(vids)} videos, latest {vids[0]["date"]}')


if __name__ == '__main__':
    main()
