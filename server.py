"""쇼츠 레이더 — 이슈·정보 쇼츠 채널들의 최신 쇼츠를 한 화면에 모아 보는 로컬 웹.
실행: python server.py  →  http://localhost:8765
유튜브 공식 RSS(채널별 최신 쇼츠 15개)만 읽는다. API 키·설치 필요 없음.
"""
import json, re, time, threading, statistics, urllib.request, urllib.parse
import concurrent.futures as cf
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from datetime import datetime, timezone

HERE = Path(__file__).parent
CH_FILE = HERE / "channels.json"
HIST_FILE = HERE / "history.json"          # 영상별 조회수 기록 (증가 속도 계산용)
PORT = 8765
UA = {"User-Agent": "Mozilla/5.0", "Accept-Language": "ko-KR,ko;q=0.9"}
CACHE_SEC = 600
lock = threading.Lock()
cache = {"t": 0, "data": None}


def load_channels():
    return json.loads(CH_FILE.read_text(encoding="utf-8"))


def save_channels(chs):
    CH_FILE.write_text(json.dumps(chs, ensure_ascii=False, indent=1), encoding="utf-8")


def get(url, timeout=15):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read().decode("utf-8", "replace")


def unesc(s):
    return (s.replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
             .replace("&lt;", "<").replace("&gt;", ">"))


def fetch_channel(ch):
    """채널의 쇼츠 전용 재생목록(UUSH…) RSS → 영상 목록"""
    url = "https://www.youtube.com/feeds/videos.xml?playlist_id=UUSH" + ch["id"][2:]
    try:
        x = get(url)
    except Exception as e:
        return ch, [], str(e)
    vids = []
    for ent in re.findall(r"<entry>(.*?)</entry>", x, re.S):
        g = lambda p: (re.search(p, ent, re.S) or [None, ""])[1]
        vids.append({
            "vid": g(r"<yt:videoId>(.*?)</yt:videoId>"),
            "title": unesc(g(r"<title>(.*?)</title>")),
            "published": g(r"<published>(.*?)</published>"),
            "views": int(g(r'views="(\d+)"') or 0),
            "likes": int(g(r'starRating count="(\d+)"') or 0),
            "desc": unesc(g(r"<media:description>(.*?)</media:description>"))[:300],
            "cid": ch["id"], "channel": ch["name"], "group": ch.get("group", ""),
        })
    return ch, vids, None


def collect(force=False):
    with lock:
        if not force and cache["data"] and time.time() - cache["t"] < CACHE_SEC:
            return cache["data"]
    chs = load_channels()
    now = datetime.now(timezone.utc)
    hist = json.loads(HIST_FILE.read_text(encoding="utf-8")) if HIST_FILE.exists() else {}
    stamp = int(time.time())
    videos, status = [], []
    with cf.ThreadPoolExecutor(12) as ex:
        for ch, vids, err in ex.map(fetch_channel, chs):
            med = statistics.median([v["views"] for v in vids]) if vids else 0
            status.append({"id": ch["id"], "name": ch["name"], "group": ch.get("group", ""),
                           "count": len(vids), "median": int(med), "error": err})
            for v in vids:
                pub = datetime.fromisoformat(v["published"])
                hrs = max((now - pub).total_seconds() / 3600, 0.5)
                v["hours"] = round(hrs, 1)
                v["vph"] = round(v["views"] / hrs)                        # 시간당 조회수
                v["ratio"] = round(v["views"] / med, 2) if med else 0     # 채널 평소 대비 배수
                # 직전 기록과 비교한 최근 증가 속도
                h = hist.get(v["vid"])
                if h and stamp - h[-1][0] >= 300:
                    dt_h = (stamp - h[-1][0]) / 3600
                    v["recent_vph"] = round((v["views"] - h[-1][1]) / dt_h)
                elif h and len(h) >= 2:
                    dt_h = (h[-1][0] - h[-2][0]) / 3600
                    v["recent_vph"] = round((h[-1][1] - h[-2][1]) / dt_h) if dt_h else None
                else:
                    v["recent_vph"] = None
                if not h or stamp - h[-1][0] >= 300:
                    hist.setdefault(v["vid"], []).append([stamp, v["views"]])
                    hist[v["vid"]] = hist[v["vid"]][-20:]
                videos.append(v)
    # 오래된 기록 정리 (30일)
    hist = {k: s for k, s in hist.items() if stamp - s[-1][0] < 30 * 86400}
    HIST_FILE.write_text(json.dumps(hist), encoding="utf-8")
    data = {"fetched": now.isoformat(), "videos": videos, "channels": status}
    with lock:
        cache.update(t=time.time(), data=data)
    return data


def resolve_channel(text):
    """@핸들 / 채널 주소 / 영상 주소 / UC… 아이디 → (채널ID, 이름)"""
    text = text.strip()
    m = re.search(r"(UC[\w-]{22})", text)
    if m and "watch" not in text and "shorts/" not in text:
        url = "https://www.youtube.com/channel/" + m.group(1)
    elif text.startswith("@"):
        url = "https://www.youtube.com/" + urllib.parse.quote(text)
    elif text.startswith("http"):
        url = text
    else:
        url = "https://www.youtube.com/@" + urllib.parse.quote(text.lstrip("@"))
    html = get(url)
    if "watch" in url or "shorts/" in url:
        cid = re.search(r'"channelId":"(UC[\w-]{22})"', html).group(1)
        html = get("https://www.youtube.com/channel/" + cid)
    cid = (re.search(r'"externalId":"(UC[\w-]{22})"', html) or
           re.search(r'<link rel="canonical" href="https://www.youtube.com/channel/(UC[\w-]{22})"', html)).group(1)
    name = re.search(r'<meta property="og:title" content="(.*?)"', html)
    return cid, unesc(name.group(1)) if name else cid


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length", 0))
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        p = urllib.parse.urlparse(self.path)
        if p.path in ("/", "/index.html"):
            return self.send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if p.path.startswith("/archive/") and p.path.endswith(".json"):
            f = HERE / "archive" / Path(p.path).name
            return self.send(200, f.read_bytes()) if f.exists() else self.send(404, {"error": "no archive"})
        if p.path == "/api/feed":
            force = "refresh" in urllib.parse.parse_qs(p.query)
            return self.send(200, collect(force))
        self.send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/api/channels":
            b = self.body()
            try:
                cid, name = resolve_channel(b.get("input", ""))
            except Exception as e:
                return self.send(400, {"error": f"채널을 찾지 못했어요: {e}"})
            chs = load_channels()
            if any(c["id"] == cid for c in chs):
                return self.send(400, {"error": f"이미 있는 채널이에요: {name}"})
            chs.append({"id": cid, "name": name, "group": b.get("group") or "기타"})
            save_channels(chs)
            cache["t"] = 0
            return self.send(200, {"ok": True, "id": cid, "name": name})
        self.send(404, {"error": "not found"})

    def do_DELETE(self):
        if self.path.startswith("/api/channels/"):
            cid = self.path.rsplit("/", 1)[1]
            chs = [c for c in load_channels() if c["id"] != cid]
            save_channels(chs)
            if cache["data"]:
                cache["data"]["videos"] = [v for v in cache["data"]["videos"] if v["cid"] != cid]
                cache["data"]["channels"] = [c for c in cache["data"]["channels"] if c["id"] != cid]
            return self.send(200, {"ok": True})
        self.send(404, {"error": "not found"})


if __name__ == "__main__":
    print(f"쇼츠 레이더 실행 중 → http://localhost:{PORT}  (끄려면 이 창을 닫으세요)")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
