#!/usr/bin/env python3
"""코타키나발루 앱을 틀로 삼아 trips.py의 여행 앱들을 public/<여행>/index.html 로 만든다.

실행: python3 build/build.py
"""
import hashlib
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote

from places import APPROX, P
from trips import TRIPS

HERE = Path(__file__).parent
PUBLIC = HERE.parent / "public"
JJBB = PUBLIC.parent / "public-jjbb"
COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"


def load_photos():
    photos = {}
    for line in (HERE / "photos.txt").read_text("utf-8").splitlines():
        key, name, licence, author, *full = line.split("|")
        h = hashlib.md5(name.encode()).hexdigest()
        path, q = f"{h[0]}/{h[:2]}/", quote(name)
        url = COMMONS + (path + q if full else f"thumb/{path}{q}/960px-{q}")
        photos[key] = dict(url=url, licence=licence, author=author,
                           page="https://commons.wikimedia.org/wiki/File:" + q)
    return photos


PHOTOS = load_photos()


def js(value):
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def build(trip, template):
    out = template

    def sub(old, new, count=1):
        nonlocal out
        found = out.count(old)
        assert found == count, f"{trip['path']}: {found}x {old[:60]!r}"
        out = out.replace(old, new)

    def sub_line(prefix, new):
        nonlocal out
        out, n = re.subn(rf"^{re.escape(prefix)}.*$", lambda _: new, out, flags=re.M)
        assert n == 1, f"{trip['path']}: {n}x {prefix}"

    title, days = trip["title"], trip["days"]
    data, used = [], []
    for day in days:
        stops = []
        for name, time, cat, note, place, photo, move in day:
            la, lo = P[place][:2]
            stop = dict(n=name, t=time, c=cat, note=note, la=la, lo=lo, k=place)
            if photo:
                stop["p"] = photo
                if photo not in used:
                    used.append(photo)
            if move:
                stop["mv"] = move
            if place in APPROX:
                stop["ap"] = 1
            stops.append(stop)
        data.append(stops)
    links = {s["k"]: P[s["k"]][2] for d in data for s in d if len(P[s["k"]]) > 2}

    # 이름과 날짜 메뉴
    sub('content="코타키나발루"', f'content="{title}"')
    sub("<title>코타키나발루 4박 5일</title>",
        f'<title>{title} {trip["length"]}</title>\n'
        f'<meta property="og:title" content="{title} {trip["length"]}">\n'
        f'<meta property="og:description" content="히똥지똥 여행 기록">\n'
        f'<meta property="og:image" content="{html.escape(PHOTOS[trip["cover"]]["url"])}">')
    sub('<span class="kk">KK </span>', f'<span class="kk">{trip["label"]}</span>')
    buttons = "\n".join(f'      <button data-d="{i}">{i + 1}일차</button>' for i in range(len(days)))
    out, n = re.subn(r'(?:      <button data-d="\d">\d일차</button>\n)+', lambda _: buttons + "\n", out)
    assert n == 1
    if len(days) > 7:
        sub('<div class="dmenu" id="dmenu" hidden>', '<div class="dmenu many" id="dmenu" hidden>')
    sub("/^#day([1-5])$/", "/^#day(\\d+)$/")
    sub("return m?m[1]-1:0", "return m&&D[m[1]-1]?m[1]-1:0")

    # 일정, 사진, 지도 링크
    sub_line("const D0=", "const D0=" + js(data) + ";")
    sub_line("const IMGS=", "const IMGS=" + js({k: PHOTOS[k]["url"] for k in used}) + ";")
    sub_line("const GM=", "const GM=" + js(links) + ";")
    sub("IMGS[s.k]", "IMGS[s.p]")
    sub("setView([5.98,116.07],12)", f'setView([{data[0][0]["la"]},{data[0][0]["lo"]}],12)')
    sub("if(c==='쇼핑')", "if(c==='카페')return'카페·빵';if(c==='휴식'||c==='놀기'||c==='이동'||c==='쇼핑')return c;if(c==='쇼핑')")
    sub("const GCOL={", "Object.assign(ICO,{'쇼핑':ICO['소품샵'],"
        "'휴식':'<path d=\"M5 14c0 4 3 6 7 6s7-2 7-6z\"/><path d=\"M8 10c-1.500-2 1.500-3 0-5M12 10c-1.500-2 1.500-3 0-5M16 10c-1.500-2 1.500-3 0-5\"/>',"
        "'놀기':'<circle cx=\"12\" cy=\"12\" r=\"9\"/><path d=\"M8.500 14a4 4 0 0 0 7 0M9 9.500v.01M15 9.500v.01\"/>',"
        "'이동':'<rect x=\"5\" y=\"4\" width=\"14\" height=\"13\" rx=\"3\"/><path d=\"M5 11h14M8 17l-2 3M16 17l2 3\"/>'});\n"
        "const GCOL={'쇼핑':'#b13a62','휴식':'#0b7c86','놀기':'#a8480f','이동':'#44515b',")
    sub("${s.note?`<p>${esc(s.note)}</p>`:''}",
        "${s.note?`<p>${esc(s.note)}</p>`:''}${s.ap?'<p class=\"ap\">지도 위치는 대략이에요.</p>':''}")
    sub("↓ ${esc(S[i+1].mv||'')}", "↓ ${esc(S[i+1].mv||'다음 일정')}")
    if trip.get("naver"):
        out, n = re.subn(r'<svg viewBox="0 0 24 24" width="18"[^>]*>(?:(?!</svg>).)*</svg>구글 지도',
                         '<span class="nv">N</span>네이버 지도', out)
        assert n == 1
        sub("'https://www.google.com/maps/search/?api=1&query='+s.la+','+s.lo",
            "'https://map.naver.com/p/search/'+encodeURIComponent(s.ap?'대부도':s.n)")

    # 저장 키: 새 앱들은 안내와 글씨 설정을 함께 쓴다
    out = out.replace("'kk-", "'hj-")

    # 투어
    out, n = re.subn(r"const TOURS=\[.*?\];\n", lambda _: "const TOURS=" + js(trip["tours"]) + ";\n", out, flags=re.S)
    assert n == 1
    if not trip["tours"]:
        out, n = re.subn(r'    <button class="rb" id="tourBtn".*?</button>\n', "", out, flags=re.S)
        assert n == 1
        sub_line("$('tourBtn').onclick=", "")
        sub("t:'전체 일정과 투어',d:'그날 일정을 한눈에 보거나\\n이용한 투어만 모아 볼 수 있어요.'",
            "t:'전체 일정',d:'그날 일정을 순서대로\\n한눈에 볼 수 있어요.'")

    # 사진 출처
    credits = "".join(
        f'<li><a href="{html.escape(PHOTOS[k]["page"])}" target="_blank" rel="noopener">'
        f'{html.escape(PHOTOS[k]["author"])}</a> · {PHOTOS[k]["licence"]}</li>' for k in used)
    sub('<div class="tours" id="tours"></div>',
        '<div class="tours" id="tours"></div>\n    <details class="cr"><summary>사진 출처</summary>'
        '<p>위키미디어 공용의 사진이에요. 음식·숙소·마사지 사진은 분위기를 보여주는 참고용이에요.</p>'
        f'<ul>{credits}</ul></details>')
    sub("</head>", """<style>
.top{z-index:6}
.dmenu{max-height:calc(100dvh - 90px);overflow-y:auto}
.dmenu.many:not([hidden]){grid-template-columns:repeat(3,max-content);width:max-content}
.dmenu.many button{white-space:nowrap}.dmenu.many .bigsw{grid-column:1/-1}
.pill{white-space:nowrap}
.pp .ap{color:var(--mute)}
.cr{margin-top:18px;border-top:1px solid var(--line);padding-top:6px;font-size:14px;color:var(--mute)}
.cr summary{min-height:44px;display:flex;align-items:center;font-weight:700;cursor:pointer}
.cr p{margin:0 0 8px}.cr ul{margin:0;padding-left:18px}.cr li{margin:4px 0}.cr a{color:inherit}
body.big .cr{font-size:17px}
</style>
</head>""")

    target = PUBLIC / trip["path"] / "index.html"
    target.parent.mkdir(exist_ok=True)
    target.write_text(out, "utf-8")
    print(f'{trip["path"]}: {len(days)}일, 장소 {sum(map(len, days))}곳, 사진 {len(used)}장')


def cards():
    """첫 화면 카드. index.html의 표시 사이만 새로 쓴다."""
    page = PUBLIC / "index.html"
    arrow = ('<svg class="go" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" '
             'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M8.5 7H17v8.5"/></svg>')
    items = "\n".join(
        f'<a href="/{t["path"]}/"><div class="ph"><img src="{html.escape(PHOTOS[t["cover"]]["url"])}" alt="{t["alt"]}" loading="lazy">{arrow}</div>'
        f'<div class="bd"><span><b>{t["title"]}</b><small>{t["length"]}</small></span></div></a>' for t in TRIPS)
    text, n = re.subn(r"<!--trips-->.*?<!--/trips-->", lambda _: f"<!--trips-->\n{items}\n<!--/trips-->",
                      page.read_text("utf-8"), flags=re.S)
    assert n == 1
    page.write_text(text, "utf-8")


def jjbb():
    """public을 그대로 복사하고 이름만 JJBB로 바꾼다. (jjbb.web.app)"""
    shutil.rmtree(JJBB, ignore_errors=True)
    shutil.copytree(PUBLIC, JJBB)
    for page in JJBB.rglob("*.html"):
        text = page.read_text("utf-8").replace("https://heeddong-jiddong.web.app", "https://jjbb.web.app").replace("히똥지똥", "JJBB")
        assert "heeddong" not in text
        page.write_text(text, "utf-8")


if __name__ == "__main__":
    template = (PUBLIC / "kota" / "index.html").read_text("utf-8")
    for trip in TRIPS:
        build(trip, template)
    cards()
    jjbb()
