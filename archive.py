"""채널별 '전체 쇼츠' 목록 수집 → archive/<채널ID>.json
(RSS는 최신 15개만 주므로, 채널 몰아보기용으로 쇼츠 탭 전체를 따로 모은다. 하루 한 번 실행)
사용: python archive.py [최대개수=400]
"""
import json, re, sys, time, urllib.request
import concurrent.futures as cf
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "archive"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 400


def views_num(t):
    """'조회수 6.7천회' / '51만회' / '1.2억회' / '1,234회' → 숫자"""
    m = re.search(r"조회수\s*([\d.,]+)\s*(천|만|억)?", t)
    if not m:
        return 0
    n = float(m.group(1).replace(",", ""))
    return int(n * {"천": 1e3, "만": 1e4, "억": 1e8}.get(m.group(2), 1))


def ordered(node):
    """ytInitialData 안의 쇼츠 항목(문서 순서 = 최신순)과 다음 페이지 토큰 찾기"""
    vids, token = [], [None]

    def walk(o):
        if isinstance(o, dict):
            if "shortsLockupViewModel" in o:
                v = o["shortsLockupViewModel"]
                vid = v.get("onTap", {}).get("innertubeCommand", {}).get("reelWatchEndpoint", {}).get("videoId")
                acc = v.get("accessibilityText", "")
                if vid:
                    vids.append({"vid": vid, "title": re.split(r",\s*조회수", acc)[0], "views": views_num(acc)})
                return
            if "continuationItemRenderer" in o:     # 목록 맨 끝의 '더 불러오기' 토큰
                c = o["continuationItemRenderer"].get("continuationEndpoint", {}).get("continuationCommand", {})
                if c.get("token") and token[0] is None:
                    token[0] = c["token"]
                return
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    walk(node)
    return vids, token[0]


def fetch(cid):
    html = urllib.request.urlopen(urllib.request.Request(
        f"https://www.youtube.com/channel/{cid}/shorts?hl=ko&gl=KR", headers=UA), timeout=20).read().decode()
    data = json.loads(re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S).group(1))
    ver = re.search(r'"INNERTUBE_CLIENT_VERSION":"(.*?)"', html).group(1)
    vids, token = ordered(data)
    seen = {v["vid"] for v in vids}
    while token and len(vids) < LIMIT:
        body = json.dumps({"context": {"client": {"clientName": "WEB", "clientVersion": ver, "hl": "ko", "gl": "KR"}},
                           "continuation": token}).encode()
        r = urllib.request.urlopen(urllib.request.Request(
            "https://www.youtube.com/youtubei/v1/browse?prettyPrint=false", data=body,
            headers={**UA, "Content-Type": "application/json"}), timeout=20).read().decode()
        more, token = ordered(json.loads(r))
        more = [v for v in more if v["vid"] not in seen]
        if not more:
            break
        seen.update(v["vid"] for v in more)
        vids += more
        time.sleep(0.3)
    return vids[:LIMIT]


def run(ch):
    try:
        vids = fetch(ch["id"])
    except Exception as e:
        return ch["name"], f"실패: {e}"
    (OUT / f"{ch['id']}.json").write_text(json.dumps(
        {"id": ch["id"], "name": ch["name"], "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
         "videos": vids}, ensure_ascii=False), encoding="utf-8")
    return ch["name"], len(vids)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    chs = json.loads((HERE / "channels.json").read_text(encoding="utf-8"))
    keep = {c["id"] for c in chs}
    for f in OUT.glob("*.json"):            # 목록에서 빠진 채널 파일 정리
        if f.stem not in keep:
            f.unlink()
    with cf.ThreadPoolExecutor(6) as ex:
        for name, res in ex.map(run, chs):
            print(name, res)
