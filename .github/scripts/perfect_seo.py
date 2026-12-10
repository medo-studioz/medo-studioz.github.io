#!/usr/bin/env python3
"""
بيرفكت سبلمنت — مولّد صفحات المنتجات والأقسام لمحركات البحث.

يقرا المنتجات والأقسام والإعدادات من Supabase (نفس المفتاح العام اللي في الموقع)،
ويبني صفحة ثابتة لكل منتج (/p/<slug>/) ولكل قسم (/c/<slug>/)،
ويحدّث sitemap.xml وروابط "تصفّح الأقسام والمنتجات" في الصفحة الرئيسية.

يشتغل تلقائيًا من GitHub Actions كل كم ساعة، فأي منتج يتضاف من لوحة التحكم يطلع له صفحة.
للتجربة المحلية:  python3 perfect_seo.py --data data.json
"""
import html, json, os, re, shutil, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "perfect")
ROOT = os.path.normpath(ROOT)
DOMAIN = "https://perfectsupplementsa.com"
CITY = "المدينة المنورة"

AR_DIGITS = "٠١٢٣٤٥٦٧٨٩"
def ar(n):
    s = ("%g" % float(n)) if isinstance(n, (int, float)) else str(n)
    return "".join(AR_DIGITS[int(c)] if c.isdigit() else c for c in s)

def e(s):
    return html.escape(str(s or ""), quote=True)

def slugify(name, fallback):
    s = str(name or "").strip().lower()
    s = s.replace("—", " ").replace("–", " ").replace("&", " و ")
    s = re.sub(r"[^\w؀-ۿ]+", "-", s, flags=re.UNICODE)
    s = re.sub(r"_+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s[:80] or str(fallback)

def img_url(src):
    src = str(src or "")
    if re.match(r"^https?://", src):
        return src
    return "/" + src.lstrip("/") if src else "/img/mark.png"

def abs_img(src):
    u = img_url(src)
    return u if u.startswith("http") else DOMAIN + u

# ---------------- data ----------------
def load_live():
    page = open(os.path.join(ROOT, "index.html"), encoding="utf8").read()
    url = re.search(r'SUPABASE_URL:\s*"([^"]+)"', page).group(1)
    key = re.search(r'SUPABASE_ANON_KEY:\s*"([^"]+)"', page).group(1)
    def get(path):
        req = urllib.request.Request(url + "/rest/v1/" + path, headers={"apikey": key, "Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf8"))
    st = get("settings?select=data&id=eq.1")
    try:
        revs = get("reviews?select=product_id,name,rating,body,created_at&approved=eq.true&order=created_at.desc")
    except Exception:
        revs = []
    return {"s": (st[0]["data"] if st else {}) or {}, "c": get("categories?select=*&order=sort"), "p": get("products?select=*&order=sort"), "r": revs}

DEF_S = {
    "store_name": "Perfect Supplement", "store_name_ar": "بيرفكت سبلمنت للمكملات الغذائية",
    "whatsapp": "966500777574", "phone": "0500777574",
    "address": "ممشى طريق الهجرة، حي القصواء، المدينة المنورة",
    "hours_short": "من العصر إلى ١٢ مساءً ماعدا يوم الجمعة",
    "map_url": "https://maps.app.goo.gl/bzPPFJrEcjp335EZ8",
}

CAT_INTRO = {
    "بروتين": "بروتين أصلي ١٠٠٪ في المدينة المنورة لبناء العضل والاستشفاء بعد التمرين: واي بروتين وبيف آيزوليت بنكهات مختلفة وبأسعار منافسة.",
    "كرياتين": "كرياتين مونوهيدرات أصلي في المدينة المنورة يرفع قوتك وأداءك في التمارين الثقيلة. ٥ جرام يوميًا مع الماء أو العصير.",
    "بري ورك أوت": "بري ورك أوت (مكملات ما قبل التمرين) في المدينة المنورة للطاقة والتركيز والضخ العضلي. بعضها فيه كافيين، فانتبه للجرعة.",
    "حرق دهون": "مكملات حرق الدهون والكارنيتين في المدينة المنورة، تساعدك مع الدايت والكارديو في مرحلة التنشيف.",
    "كاربوهيدرات": "كربوهيدرات سريعة ومعقدة في المدينة المنورة للطاقة أثناء التمرين والاستشفاء بعده وتعبئة مخزون الجلايكوجين.",
    "زيادة وزن": "ماس قينر ومكملات زيادة الوزن في المدينة المنورة، بسعرات عالية وبروتين للي يبغى يضخم ويزيد كتلته العضلية.",
    "سناك": "سناكات صحية وقليلة السكر في المدينة المنورة، مناسبة للدايت وبين الوجبات.",
    "تجهيزات النادي": "تجهيزات وإكسسوارات النادي في المدينة المنورة: شنط رياضية وأدوات تساعدك تنظم تمرينك ووجباتك.",
}

# ---------------- html pieces ----------------
CSS = """
:root{--bg:#0b0b0d;--card:#17171c;--line:#26262e;--gold:#e7b84f;--gold2:#ffdc8f;--cy:#38d6ec;--txt:#f4f1ea;--mut:#a3a0a8;--red:#d4a245}
*{box-sizing:border-box;margin:0;padding:0;min-width:0}
body{background:var(--bg);color:var(--txt);font:16px/1.75 "IBM Plex Sans Arabic",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}img{max-width:100%;display:block}
h1,h2,h3,.cairo{font-family:Cairo,sans-serif;line-height:1.3}
.wrap{width:min(1100px,92vw);margin-inline:auto}
header{border-bottom:1px solid var(--line);background:rgba(11,11,13,.9);position:sticky;top:0;z-index:5;backdrop-filter:blur(10px)}
header .wrap{display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:.7rem 0}
.brand{display:flex;align-items:center;gap:.6rem}.brand img{width:44px}.brand b{font-family:Cairo;font-weight:900;font-size:1rem;display:block;line-height:1.1}.brand small{color:var(--mut);font-size:.75rem}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:.5rem;padding:.85rem 1.4rem;border-radius:14px;font-weight:800;font-family:Cairo;font-size:1rem;transition:.25s;border:1px solid transparent;min-height:44px}
header .btn{white-space:nowrap;padding:.6rem 1rem;font-size:.9rem}
.thumbs img{cursor:pointer}
.btn.gold{background:linear-gradient(135deg,var(--gold2),var(--gold) 55%,#9c7424);color:#17120a}.btn.gold:hover{transform:translateY(-2px)}
.btn.wa{background:#1fa855;color:#fff}.btn.gh{border-color:var(--line);background:var(--card)}
.crumbs{font-size:.85rem;color:var(--mut);padding:1.2rem 0 .4rem;display:flex;gap:.4rem;flex-wrap:wrap}.crumbs a:hover{color:var(--gold2)}
.prod{display:grid;grid-template-columns:1fr 1fr;gap:2.2rem;align-items:start;padding:1rem 0 2.5rem}
.gal{background:radial-gradient(circle at 50% 40%,#22221f,#111114);border:1px solid var(--line);border-radius:24px;padding:1.2rem;position:sticky;top:90px}
.gal>img{width:100%;aspect-ratio:1;object-fit:contain}
.thumbs{display:flex;gap:.5rem;margin-top:.7rem;overflow-x:auto}.thumbs img{width:64px;height:64px;object-fit:contain;border-radius:10px;border:1px solid var(--line);background:#111}
.brandl{color:var(--cy);font-weight:700;font-size:.9rem}
h1{font-size:clamp(1.7rem,4vw,2.5rem);font-weight:900;margin:.2rem 0 .4rem}
.short{color:var(--mut);margin-bottom:.8rem}
.price{display:flex;align-items:baseline;gap:.9rem;flex-wrap:wrap;margin:.6rem 0 1rem}
.price b{font-family:Cairo;font-weight:900;font-size:2.2rem;color:var(--gold)}.price s{color:var(--mut);font-size:1.2rem}
.save{background:#d8262f;color:#fff;font-weight:800;font-size:.85rem;padding:.2rem .7rem;border-radius:8px}
.badge{display:inline-block;background:var(--gold);color:#17120a;font-weight:800;font-size:.8rem;padding:.2rem .8rem;border-radius:999px;margin-bottom:.4rem}
.stock{font-weight:700;font-size:.9rem}.stock.ok{color:#4ade80}.stock.no{color:#f87171}
.ctas{display:flex;gap:.6rem;flex-wrap:wrap;margin:1.2rem 0}
.box{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:1rem 1.2rem;margin:.9rem 0}
.box h2{font-size:1.15rem;margin-bottom:.5rem}
.opts{display:flex;flex-wrap:wrap;gap:.45rem}.opts span{border:1px solid var(--line);border-radius:999px;padding:.25rem .8rem;font-size:.9rem}.opts span.out{opacity:.45;text-decoration:line-through}
table{width:100%;border-collapse:collapse;font-size:.92rem}td{padding:.45rem .2rem;border-bottom:1px solid var(--line)}td:last-child{text-align:left;direction:ltr;color:var(--gold2);white-space:nowrap}
.desc{white-space:pre-line;color:#ddd7cc}
.pick{display:flex;gap:.8rem;align-items:flex-start}.pick .ic{font-size:1.4rem}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:1rem;padding:.5rem 0 2rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;overflow:hidden;transition:.25s;display:flex;flex-direction:column}
.card:hover{border-color:var(--gold);transform:translateY(-3px)}
.card .im{aspect-ratio:1;background:radial-gradient(circle at 50% 40%,#22221f,#111114);padding:.8rem}.card .im img{width:100%;height:100%;object-fit:contain}
.card .bd{padding:.8rem 1rem 1rem;display:flex;flex-direction:column;gap:.2rem;flex:1}.card h3{font-size:1rem}.card small{color:var(--mut)}.card b{color:var(--gold);font-family:Cairo;font-size:1.2rem;margin-top:auto}
.sec-h{font-size:1.5rem;font-weight:900;margin:1.5rem 0 .4rem}.lead{color:#cfcabf;max-width:760px;margin-bottom:1rem}
.cats{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0}.cats a{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:.4rem 1rem;font-weight:700;font-size:.92rem}.cats a:hover,.cats a.on{border-color:var(--gold);color:var(--gold2)}
footer{border-top:1px solid var(--line);margin-top:2rem;padding:1.6rem 0 2.4rem;color:var(--mut);font-size:.9rem}
footer .wrap{display:grid;gap:.6rem}
@media(max-width:760px){.prod{grid-template-columns:1fr}.gal{position:static}.ctas .btn{flex:1}}
"""

WA_SVG = '<svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M17.5 14.4c-.3-.1-1.8-.9-2-1-.3-.1-.5-.1-.7.1-.2.3-.8 1-.9 1.2-.2.2-.3.2-.6.1-.3-.1-1.3-.5-2.4-1.5-.9-.8-1.5-1.8-1.7-2.1-.2-.3 0-.5.1-.6l.4-.5c.2-.2.2-.3.3-.5.1-.2 0-.4 0-.5l-.9-2.2c-.2-.6-.5-.5-.7-.5h-.6c-.2 0-.5.1-.8.4-.3.3-1 1-1 2.5s1.1 2.9 1.2 3.1c.1.2 2.1 3.2 5.1 4.5.7.3 1.3.5 1.7.6.7.2 1.4.2 1.9.1.6-.1 1.8-.7 2-1.4.2-.7.2-1.3.2-1.4-.1-.1-.3-.2-.6-.3zM12 21.8c-1.8 0-3.5-.5-5-1.4l-.4-.2-3.7 1 1-3.6-.2-.4A9.8 9.8 0 0 1 2.2 12C2.2 6.6 6.6 2.2 12 2.2S21.8 6.6 21.8 12 17.4 21.8 12 21.8zM12 0C5.4 0 0 5.4 0 12c0 2.1.6 4.2 1.6 6L0 24l6.2-1.6A12 12 0 0 0 24 12C24 5.4 18.6 0 12 0z"/></svg>'

def head(title, desc, canon, image, ld):
    lds = "".join('<script type="application/ld+json">%s</script>' % json.dumps(x, ensure_ascii=False).replace("</", "<\\/") for x in ld)
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canon)}">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta property="og:type" content="website"><meta property="og:locale" content="ar_SA"><meta property="og:site_name" content="بيرفكت سبلمنت">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{e(canon)}"><meta property="og:image" content="{e(image)}">
<meta name="twitter:card" content="summary_large_image"><meta name="theme-color" content="#0b0b0d">
<script>if(/github\\.io$/.test(location.hostname))location.replace("{DOMAIN}"+location.pathname.replace(/^\\/perfect/,"")+location.search);</script>
<link rel="icon" href="/img/mark.png">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Cairo:wght@700;900&family=IBM+Plex+Sans+Arabic:wght@400;700&display=swap" rel="stylesheet">
<style>{CSS}</style>{lds}<script>/* Microsoft Clarity */try{{if(localStorage.getItem("ps_notrack")!=="1"&&!/[?&]notrack=1/.test(location.search)){{(function(c,l,a,r,i,t,y){{c[a]=c[a]||function(){{(c[a].q=c[a].q||[]).push(arguments)}};t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y)}})(window,document,"clarity","script","zn6teful4b")}}}}catch(e){{}}</script></head><body>
<header><div class="wrap"><a class="brand" href="/"><img src="/img/mark.webp" alt="بيرفكت سبلمنت"><div><b>PERFECT SUPPLEMENT</b><small>مكملات غذائية – {CITY}</small></div></a>
<a class="btn gh" href="/#shop">كل المنتجات</a></div></header>
<main class="wrap">"""

def tracker():
    page = open(os.path.join(ROOT, "index.html"), encoding="utf8").read()
    url = re.search(r'SUPABASE_URL:\s*"([^"]+)"', page).group(1)
    key = re.search(r'SUPABASE_ANON_KEY:\s*"([^"]+)"', page).group(1)
    return ("<script>(function(){try{if(/bot|crawl|spider|slurp|lighthouse|headless|inspection|preview|render|facebookexternalhit|bytespider|petal|yandex|gptbot|claude|google-|adsbot|mediapartners|apis-google/i.test(navigator.userAgent)||navigator.webdriver||localStorage.getItem('ps_notrack')==='1')return;"
      "var v=localStorage.getItem('ps_vid');if(!v){v=Math.random().toString(36).slice(2,10)+Date.now().toString(36).slice(-6);localStorage.setItem('ps_vid',v)}"
      "var h='';try{h=document.referrer?new URL(document.referrer).hostname:''}catch(e){}"
      "var m=[['google','google'],['bing','bing'],['instagram','instagram'],['snapchat','snapchat'],['tiktok','tiktok'],['facebook','facebook'],['whatsapp','whatsapp'],['t.co','x']].filter(function(x){return h.indexOf(x[0])>-1})[0];"
      "var src=h&&h!==location.hostname?(m?m[1]:h.slice(0,40)):null,d=/Mobi|Android|iPhone|iPad/i.test(navigator.userAgent)?'m':'d',"
      "H=false,Q=[],go=function(){if(H)return;H=true;Q.splice(0).forEach(function(f){f()})};['pointerdown','touchstart','scroll','keydown','mousemove','wheel'].forEach(function(e){addEventListener(e,go,{once:true,passive:true})});var "
      "K=%s,U=%s,b=function(ev,pid,o){var x={ev:ev,pid:pid||null,sid:v,dev:d,path:location.pathname.slice(0,200)};for(var k in o)x[k]=o[k];"
      "if(!H){Q.push(function(){b(ev,pid,o)});return}fetch(U+'/rest/v1/ps_events',{method:'POST',keepalive:true,headers:{apikey:K,Authorization:'Bearer '+K,'Content-Type':'application/json',Prefer:'return=minimal'},body:JSON.stringify(x)}).catch(function(){})};"
      "var f=!sessionStorage.getItem('ps_vs');sessionStorage.setItem('ps_vs','1');if(f){var vg=function(g){b('visit',null,{src:src,country:g.country||null,city:g.city||null})};try{var gc=sessionStorage.getItem('ps_geo');if(gc){vg(JSON.parse(gc))}else{var to=setTimeout(function(){if(!done){done=1;vg({})}},3000),done=0;fetch('https://api.db-ip.com/v2/free/self').then(function(r){return r.json()}).then(function(j){if(!j.countryCode)throw 0;return j}).catch(function(){return fetch('https://free.freeipapi.com/api/json').then(function(r){return r.json()})}).then(function(j){if(done)return;done=1;clearTimeout(to);var g={country:String(j.countryCode||'').slice(0,2)||null,city:String(j.city||j.cityName||'').slice(0,60)||null};try{sessionStorage.setItem('ps_geo',JSON.stringify(g))}catch(e){}vg(g)}).catch(function(){})}}catch(e){vg({})}}"
      "var pe=document.getElementById('pspid'),pid=pe?pe.title:null;if(pid)b('product',pid,{});"
      "document.addEventListener('click',function(e){var a=e.target.closest('a[href]');if(!a)return;var u=a.getAttribute('href');"
      "if(/wa\\.me/.test(u))b('wa',pid,{});else if(/^tel:/.test(u))b('call',null,{});else if(/maps/.test(u))b('map',null,{});},true)}catch(e){}})();</script>") % (json.dumps(key), json.dumps(url))

def foot(S, cats_links):
    return f"""</main>{tracker()}
<script>document.querySelectorAll(".thumbs img").forEach(t=>t.onclick=()=>{{const m=document.querySelector(".gal>img");const s=m.src;m.src=t.src;t.src=s;}});</script>
<footer><div class="wrap">
<nav class="cats" aria-label="الأقسام">{cats_links}</nav>
<div>📍 {e(S.get('address'))} • <a href="{e(S.get('map_url'))}" target="_blank" rel="noopener" style="color:var(--gold2)">افتح في الخرائط</a></div>
<div>🕓 {e(S.get('hours_short') or str(S.get('hours','')).replace(chr(10),'، '))} • 📞 <a dir="ltr" href="tel:{e(S.get('phone'))}">{e(S.get('phone'))}</a></div>
<div>© بيرفكت سبلمنت للمكملات الغذائية — {CITY}</div>
</div></footer></body></html>"""

def wa_link(S, text):
    return "https://wa.me/%s?text=%s" % (S.get("whatsapp", ""), urllib.request.quote(text))

def price_html(p):
    pr, old = float(p.get("price") or 0), p.get("old_price")
    old = float(old) if old not in (None, "", 0) else 0
    s = f'<b>{ar(int(pr) if pr == int(pr) else pr)} ريال</b>'
    if old and old > pr:
        s += f'<s>{ar(int(old) if old == int(old) else old)}</s><span class="save">وفّر {ar(int(old - pr))} ريال</span>'
    return s

def card(p, url):
    pr = float(p.get("price") or 0)
    return f'''<a class="card" href="{e(url)}"><div class="im"><img src="{e(img_url(p.get("image")))}" alt="{e(p.get("name"))} – {CITY}" loading="lazy"></div>
<div class="bd"><small>{e(p.get("brand"))}</small><h3>{e(p.get("name"))}</h3><small>{e(p.get("short"))}</small><b>{ar(int(pr) if pr == int(pr) else pr)} ريال</b></div></a>'''

# ---------------- build ----------------
def build(data):
    S = dict(DEF_S); S.update({k: v for k, v in (data.get("s") or {}).items() if v not in (None, "")})
    cats = data.get("c") or []
    prods = [p for p in (data.get("p") or []) if p.get("name") and float(p.get("price") or 0) > 0]
    REVS = [r for r in (data.get("r") or []) if r.get("product_id") and 1 <= int(r.get("rating") or 0) <= 5]

    used = set()
    def uniq(s, fb):
        s = s or fb
        base, i = s, 2
        while s in used:
            s = f"{base}-{i}"; i += 1
        used.add(s); return s
    cslug = {c["id"]: uniq(slugify(c.get("name"), c["id"]), c["id"]) for c in cats}
    used.clear()
    pslug = {p["id"]: uniq(slugify(p.get("name"), p["id"]), p["id"]) for p in prods}
    cat_by = {c["id"]: c for c in cats}
    cats_live = [c for c in cats if any(p.get("category_id") == c["id"] for p in prods)]
    cats_links = "".join(f'<a href="/c/{e(cslug[c["id"]])}/">{e(c["name"])}</a>' for c in cats_live)

    for d in ("p", "c"):
        shutil.rmtree(os.path.join(ROOT, d), ignore_errors=True)

    store_ref = {"@id": DOMAIN + "/#store"}
    urls = [(DOMAIN + "/", "1.0")]

    # product pages
    for p in prods:
        sl = pslug[p["id"]]; url = f"{DOMAIN}/p/{sl}/"
        cat = cat_by.get(p.get("category_id")) or {}
        imgs = [img_url(p.get("image"))] + [img_url(x) for x in (p.get("images") or []) if x]
        for g in (p.get("options") or []):
            for it in (g.get("items") or []):
                for x in ([it.get("image")] + list(it.get("images") or [])):
                    if x and img_url(x) not in imgs:
                        imgs.append(img_url(x))
        imgs = imgs[:8]
        name = p["name"]
        title = f"{name} في {CITY} | بيرفكت سبلمنت"
        base_desc = (p.get("description") or p.get("short") or "").replace("\n", " ").strip()
        desc = f"{name}{' من ' + p['brand'] if p.get('brand') else ''} متوفر في بيرفكت سبلمنت بـ{CITY} بسعر {ar(p['price'])} ريال. {base_desc}"[:300]
        instock = p.get("in_stock") is not False
        opts = ""
        for g in (p.get("options") or []):
            items = g.get("items") or []
            if items:
                opts += f'<div class="box"><h2>{e(g.get("name") or "الخيارات")}</h2><div class="opts">' + "".join(
                    f'<span class="{"out" if it.get("in_stock") is False else ""}">{e(it.get("name"))}</span>' for it in items) + "</div></div>"
        if not opts and p.get("flavors"):
            opts = '<div class="box"><h2>النكهات</h2><div class="opts">' + "".join(f"<span>{e(x.strip())}</span>" for x in re.split(r"[،,]", p["flavors"]) if x.strip()) + "</div></div>"
        nut = p.get("nutrition") or []
        if not nut:
            for g in (p.get("options") or []):
                for it in (g.get("items") or []):
                    if it.get("nutrition"):
                        nut = it["nutrition"]; break
                if nut: break
        nut_html = ('<div class="box"><h2>القيمة الغذائية</h2><table>' + "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td></tr>" for a, b in nut if a) + "</table></div>") if nut else ""
        secs = "".join(f'<div class="box"><h2>{e(s.get("title"))}</h2><p class="desc">{e(s.get("body"))}</p></div>' for s in (p.get("sections") or []) if s.get("body"))
        related = [q for q in prods if q["id"] != p["id"] and q.get("category_id") == p.get("category_id")][:4]
        if len(related) < 4:
            related += [q for q in prods if q["id"] != p["id"] and q not in related][:4 - len(related)]
        wa = wa_link(S, f"السلام عليكم، أبغى أحجز: {name} ({ar(p['price'])} ريال) وأستلمه من الفرع")
        ld = [{
            "@context": "https://schema.org", "@type": "Product", "name": name, "image": [abs_img(x) for x in imgs],
            "description": base_desc or name, "sku": p["id"],
            "brand": {"@type": "Brand", "name": (str(p.get("brand") or "").split("•")[-1].strip() or "Perfect Supplement")},
            "category": "Health & Beauty > Health Care > Fitness & Nutrition",
            "offers": {"@type": "Offer", "url": url, "price": str(p["price"]), "priceCurrency": "SAR",
                       "availability": "https://schema.org/" + ("InStock" if instock else "OutOfStock"),
                       "itemCondition": "https://schema.org/NewCondition", "seller": store_ref,
                       "availableDeliveryMethod": "https://schema.org/OnSitePickup",
                       "hasMerchantReturnPolicy": {"@type": "MerchantReturnPolicy", "applicableCountry": "SA",
                                                   "returnPolicyCategory": "https://schema.org/MerchantReturnFiniteReturnWindow",
                                                   "merchantReturnDays": 3, "returnMethod": "https://schema.org/ReturnInStore",
                                                   "returnFees": "https://schema.org/FreeReturn", "refundType": "https://schema.org/ExchangeRefund",
                                                   "itemCondition": "https://schema.org/NewCondition"},
                       "shippingDetails": {"@type": "OfferShippingDetails", "doesNotShip": True,
                                           "shippingDestination": {"@type": "DefinedRegion", "addressCountry": "SA"}}}},
            {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "بيرفكت سبلمنت", "item": DOMAIN + "/"}]
                + ([{"@type": "ListItem", "position": 2, "name": cat["name"], "item": f"{DOMAIN}/c/{cslug[cat['id']]}/"}] if cat else [])
                + [{"@type": "ListItem", "position": 3 if cat else 2, "name": name, "item": url}]}]
        prev = [r for r in REVS if r["product_id"] == p["id"]]
        rev_html = ""
        if prev:
            avg = round(sum(int(r["rating"]) for r in prev) / len(prev), 1)
            ld[0]["aggregateRating"] = {"@type": "AggregateRating", "ratingValue": avg, "reviewCount": len(prev), "bestRating": 5, "worstRating": 1}
            ld[0]["review"] = [{"@type": "Review", "author": {"@type": "Person", "name": (r.get("name") or "عميل").strip()[:40] or "عميل"},
                                "reviewRating": {"@type": "Rating", "ratingValue": int(r["rating"]), "bestRating": 5, "worstRating": 1},
                                **({"reviewBody": r["body"]} if r.get("body") else {}),
                                **({"datePublished": str(r["created_at"])[:10]} if r.get("created_at") else {})} for r in prev[:5]]
            rev_html = ('<div class="box"><h2>تقييمات العملاء (' + ar(avg) + ' من ٥ • ' + ar(len(prev)) + ' تقييم)</h2>'
                        + "".join(f'<p class="desc"><b>{"★" * int(r["rating"])}{"☆" * (5 - int(r["rating"]))}</b> {e((r.get("name") or "عميل").strip()[:40])}'
                                  + (f'<br>{e(r["body"])}' if r.get("body") else "") + '</p>' for r in prev[:10]) + '</div>')
        crumbs = f'<nav class="crumbs"><a href="/">الرئيسية</a> ‹ ' + (f'<a href="/c/{e(cslug[cat["id"]])}/">{e(cat["name"])}</a> ‹ ' if cat else "") + f'<span>{e(name)}</span></nav>'
        thumbs = ('<div class="thumbs">' + "".join(f'<img src="{e(x)}" alt="{e(name)} صورة {ar(i+1)}" loading="lazy">' for i, x in enumerate(imgs[1:])) + "</div>") if len(imgs) > 1 else ""
        body = f"""<i hidden id="pspid" title="{e(p["id"])}"></i>{crumbs}
<section class="prod">
 <div class="gal"><img src="{e(imgs[0])}" alt="{e(name)} – بيرفكت سبلمنت {CITY}" fetchpriority="high">{thumbs}</div>
 <div>
  {f'<span class="badge">{e(p["badge"])}</span>' if p.get("badge") else ''}
  <div class="brandl">{e(p.get("brand"))}</div>
  <h1>{e(name)}</h1>
  <p class="short">{e(p.get("short") or "")}{' • ' if p.get('short') else ''}متوفر في {CITY}</p>
  <div class="price">{price_html(p)}</div>
  <div class="stock {'ok' if instock else 'no'}">{'✓ متوفر في الفرع' if instock else '✗ غير متوفر حاليًا'}</div>
  <div class="ctas"><a class="btn gold" href="/?p={e(p['id'])}#shop">اطلبه من المتجر</a><a class="btn wa" href="{e(wa)}" target="_blank" rel="noopener">{WA_SVG} احجزه واتساب</a></div>
  {f'<div class="box"><h2>عن المنتج</h2><p class="desc">{e(p.get("description"))}</p></div>' if p.get('description') else ''}
  {opts}{nut_html}{secs}{rev_html}
  <div class="box"><div class="pick"><span class="ic">📍</span><div><b>استلام من الفرع في {CITY}</b><br><span style="color:var(--mut)">{e(S.get('address'))}<br>احجز طلبك من الموقع أو الواتساب، واستلمه وادفع في الفرع.<br>الاستبدال خلال ٣ أيام إذا العلبة مقفولة (بدون استرجاع فلوس).</span></div></div></div>
 </div>
</section>
<h2 class="sec-h">منتجات ممكن تعجبك</h2>
<div class="grid">{''.join(card(q, f'/p/{pslug[q["id"]]}/') for q in related)}</div>"""
        out = os.path.join(ROOT, "p", sl); os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "index.html"), "w", encoding="utf8") as f:
            f.write(head(title, desc, url, abs_img(imgs[0]), ld) + body + foot(S, cats_links))
        urls.append((url, "0.8"))

    # category pages
    for c in cats_live:
        sl = cslug[c["id"]]; url = f"{DOMAIN}/c/{sl}/"
        items = [p for p in prods if p.get("category_id") == c["id"]]
        nm = c["name"]
        intro = CAT_INTRO.get(nm, f"{nm} أصلي في {CITY} من بيرفكت سبلمنت، بأسعار منافسة واستلام من الفرع.")
        title = f"{nm} في {CITY} | بيرفكت سبلمنت"
        desc = f"{intro} {ar(len(items))} منتج متوفر في بيرفكت سبلمنت – حي القصواء."[:300]
        ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": f"{nm} في {CITY}", "url": url, "description": intro,
               "mainEntity": {"@type": "ItemList", "itemListElement": [
                   {"@type": "ListItem", "position": i + 1, "url": f"{DOMAIN}/p/{pslug[p['id']]}/", "name": p["name"]} for i, p in enumerate(items)]}},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "بيرفكت سبلمنت", "item": DOMAIN + "/"},
                  {"@type": "ListItem", "position": 2, "name": nm, "item": url}]}]
        tabs = "".join(f'<a class="{"on" if x["id"] == c["id"] else ""}" href="/c/{e(cslug[x["id"]])}/">{e(x["name"])}</a>' for x in cats_live)
        body = f"""<nav class="crumbs"><a href="/">الرئيسية</a> ‹ <span>{e(nm)}</span></nav>
<h1>{e(nm)} في {CITY}</h1>
<p class="lead">{e(intro)}</p>
<nav class="cats" aria-label="الأقسام">{tabs}</nav>
<div class="grid">{''.join(card(p, f'/p/{pslug[p["id"]]}/') for p in items)}</div>
<div class="box"><div class="pick"><span class="ic">📍</span><div><b>محل بيرفكت سبلمنت في {CITY}</b><br><span style="color:var(--mut)">{e(S.get('address'))} • {e(S.get('hours_short') or '')}<br>منتجات أصلية ١٠٠٪، احجز من الموقع أو الواتساب واستلم من الفرع.</span></div></div></div>"""
        out = os.path.join(ROOT, "c", sl); os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "index.html"), "w", encoding="utf8") as f:
            f.write(head(title, desc, url, abs_img(items[0].get("image")) if items else DOMAIN + "/img/bn/iso.webp", ld) + body + foot(S, cats_links))
        urls.insert(1, (url, "0.9"))

    # sitemap (lastmod only changes when content changes, so the file stays stable)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, pr in urls:
        sm.append(f"  <url><loc>{e(urllib.parse.quote(u, safe=':/'))}</loc><priority>{pr}</priority></url>")
    sm.append("</urlset>")
    with open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf8") as f:
        f.write("\n".join(sm) + "\n")

    # crawlable links block in the home page
    idx_path = os.path.join(ROOT, "index.html")
    idx = open(idx_path, encoding="utf8").read()
    block = ('<!--SEO-LINKS-START--><nav class="seolinks" aria-label="تصفّح الأقسام والمنتجات"><div class="wrap">'
             '<b>تصفّح الأقسام:</b> ' + " • ".join(f'<a href="/c/{e(cslug[c["id"]])}/">{e(c["name"])} في المدينة</a>' for c in cats_live) +
             '<br><b>المنتجات:</b> ' + " • ".join(f'<a href="/p/{e(pslug[p["id"]])}/">{e(p["name"])}</a>' for p in prods) +
             '</div></nav><!--SEO-LINKS-END-->')
    if "<!--SEO-LINKS-START-->" in idx:
        idx = re.sub(r"<!--SEO-LINKS-START-->.*?<!--SEO-LINKS-END-->", lambda m: block, idx, flags=re.S)
    else:
        idx = idx.replace("<footer>", block + "\n<footer>", 1)
    with open(idx_path, "w", encoding="utf8") as f:
        f.write(idx)
    print(f"built {len(prods)} product pages, {len(cats_live)} category pages ({today})")

if __name__ == "__main__":
    if "--data" in sys.argv:
        data = json.load(open(sys.argv[sys.argv.index("--data") + 1], encoding="utf8"))
    else:
        data = load_live()
    build(data)
