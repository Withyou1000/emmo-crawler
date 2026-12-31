#!/usr/bin/env python3
"""Fetch ~2000 chinese emmo stickers into emomo_stickers_2000/ (batch 3).
Dedupes against batches 1-2. Downloads images, author profiles, comments."""
import json, re, time, ssl, os, urllib.request
from urllib.parse import unquote_plus

BASE = "https://www.emmo.club/emmoDiary/diary/recommendList"
OUT = "/Users/jaychen/android_code/Emomo/emomo_stickers_2000"
IMG_DIR, AV_DIR = os.path.join(OUT, "images"), os.path.join(OUT, "images", "avatars")
META = os.path.join(OUT, "metadata", "stickers.jsonl")
PROFILES = os.path.join(OUT, "metadata", "author_profiles.json")
TARGET, PAGES_MAX = 2000, 900
CJK = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
OLD_DIRS = ["/Users/jaychen/android_code/Emomo/emomo_stickers",
            "/Users/jaychen/android_code/Emomo/emomo_stickers_chinese"]

os.makedirs(AV_DIR, exist_ok=True)
os.makedirs(os.path.dirname(META), exist_ok=True)
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE

def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "okhttp/4.9.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return json.loads(r.read().decode())

def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True
    try:
        with urllib.request.urlopen(urllib.request.Request(url,
            headers={"User-Agent": "okhttp/4.9.0"}), timeout=30, context=ctx) as r:
            data = r.read()
        if not data:
            return False
        open(path, "wb").write(data)
        return True
    except Exception:
        return False

# resume support + old urls to skip
old_urls, seen = set(), set()
if os.path.exists(META):
    for line in open(META, encoding="utf-8"):
        r = json.loads(line); old_urls.add(r["imageUrl"]); seen.add(r["imageUrl"])
    print(f"resuming with {len(seen)} existing records")
for d in OLD_DIRS:
    p = os.path.join(d, "metadata", "online_emmo_world.jsonl")
    q = os.path.join(d, "metadata", "chinese_stickers.jsonl")
    for fp in (p, q):
        if os.path.exists(fp):
            for line in open(fp, encoding="utf-8"):
                old_urls.add(json.loads(line)["imageUrl"])

records = []
cursor = None
pages = 0
# progress log file for tailing
LOG = os.path.join(OUT, "fetch.log")
open(LOG, "w").close()
def log(msg):
    with open(LOG, "a") as f:
        f.write(msg + "\n")

while len(records) < TARGET and pages < PAGES_MAX:
    payload = {"cursor": cursor, "pageSize": 21} if cursor else {"pageSize": 21}
    try:
        d = post(BASE, payload)
    except Exception as e:
        time.sleep(2)
        try:
            d = post(BASE, payload)
        except Exception as e2:
            log(f"pagination aborted: {e2}")
            break
    if d.get("code") != 0:
        log(f"API error {d.get('code')}")
        break
    data = d["data"]
    items = data.get("list") or []
    pages += 1
    for it in items:
        diary, user = it.get("diary") or {}, it.get("user") or {}
        url = diary.get("expressionOriginalUrl") or ""
        mood, text = diary.get("mood") or "", diary.get("text") or ""
        if not url or url in old_urls or url in seen:
            continue
        if not (CJK.search(mood) or CJK.search(text[:50])):
            continue
        seen.add(url)
        records.append({
            "source": "emmo_world_recommendList_cn_2000",
            "diaryId": diary.get("serverId"),
            "mood": mood, "expression": diary.get("expression"),
            "imageUrl": url,
            "authorId": user.get("userId") or diary.get("userId"),
            "authorName": unquote_plus(user.get("userName") or ""),
            "authorAvatarUrl": user.get("avatarUrl"),
            "likeCount": diary.get("likeCount"), "commentCount": diary.get("commentCount"),
            "dateValue": diary.get("dateValue"),
            "text": text[:100],
        })
    if pages % 20 == 0:
        log(f"page {pages}: total {len(records)}")
    if not data.get("hasMore") or not data.get("nextCursor"):
        log("no more pages")
        break
    cursor = data["nextCursor"]
    time.sleep(0.3)

log(f"pagination done: {pages} pages, {len(records)} unique chinese stickers")
json.dump(records, open(os.path.join(OUT, "metadata", "_tmp_records.json"), "w", encoding="utf-8"), ensure_ascii=False)

# author profiles
aids = {r["authorId"] for r in records if r.get("authorId")}
profiles = {}
for uid in aids:
    try:
        u = post("https://www.emmo.club/emmoDiary/user/getUser", {"userId": uid})["data"]["user"]
    except Exception:
        continue
    profiles[uid] = {
        "userName": unquote_plus(u.get("userName") or ""),
        "personalSignature": u.get("personalSignature"),
        "sex": u.get("sex"), "birthday": u.get("birthday"), "mbti": u.get("mbti"),
        "avatarUrl": u.get("avatarUrl"),
        "fansNums": u.get("fansNums"), "emmoNums": u.get("emmoNums"), "totalLikeCount": u.get("totalLikeCount"),
        "gmtCreate": u.get("gmtCreate"),
    }
    time.sleep(0.12)
json.dump(profiles, open(PROFILES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
log(f"profiles: {len(profiles)}")

# comments + images + metadata write (incremental flush every 100)
avatars, ok = {}, 0
with open(META, "w", encoding="utf-8") as f:
    for i, r in enumerate(records):
        # comments
        try:
            cl = (post("https://www.emmo.club/emmoDiary/diary/listCommentByDiaryId",
                {"serverId": r["diaryId"]}).get("data") or {}).get("commentList") or {}
            r["comments"] = [{
                "commentId": c.get("serverId"), "content": c.get("content"),
                "authorId": c.get("userId"), "authorName": unquote_plus(c.get("userName") or ""),
                "likeCount": c.get("likeCount"), "dateValue": c.get("dateValue"),
            } for c in (cl.get("records") or [])]
            r["commentTotal"] = cl.get("total", len(r["comments"]))
        except Exception:
            r["comments"], r["commentTotal"] = [], 0
        # profile fields
        p = profiles.get(r["authorId"]) or {}
        r["authorSignature"] = p.get("personalSignature")
        r["authorSex"] = p.get("sex"); r["authorFans"] = p.get("fansNums"); r["authorEmmoCount"] = p.get("emmoNums")
        # image
        name = r["imageUrl"].rstrip("/").split("/")[-1] or str(r["diaryId"])
        path = os.path.join(IMG_DIR, f"{name}.png")
        if download(r["imageUrl"], path):
            r["localImage"] = os.path.relpath(path, OUT); ok += 1
        else:
            r["localImage"] = None
        # avatar
        av = r.get("authorAvatarUrl")
        if av and r.get("authorId") and r["authorId"] not in avatars:
            ap = os.path.join(AV_DIR, f"{r['authorId']}.png")
            if download(av, ap):
                avatars[r["authorId"]] = os.path.relpath(ap, OUT)
        if (i + 1) % 100 == 0:
            log(f"processed {i+1}/{len(records)}, images ok {ok}")
        time.sleep(0.1)
for r in records:
    r["authorAvatarLocal"] = avatars.get(r["authorId"])
with open(META, "w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
log(f"DONE: {len(records)} stickers, {ok} images, {len(avatars)} avatars")
