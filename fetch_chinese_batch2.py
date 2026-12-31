#!/usr/bin/env python3
"""Fetch Chinese-language emmo stickers into a NEW folder (batch 2).
Filter: mood or diary text contains CJK characters. Also fetch author
profiles (personalSignature etc.) via user/getUser."""
import json
import re
import time
import urllib.request
import ssl
import os
from urllib.parse import unquote_plus

BASE = "https://www.emmo.club/emmoDiary/diary/recommendList"
OUT_DIR = "/Users/jaychen/android_code/Emomo/emomo_stickers_chinese"
IMG_DIR = os.path.join(OUT_DIR, "images")
AV_DIR = os.path.join(IMG_DIR, "avatars")
META = os.path.join(OUT_DIR, "metadata", "chinese_stickers.jsonl")
PROFILES = os.path.join(OUT_DIR, "metadata", "author_profiles.json")
TARGET = 80          # collect a bit more, then dedupe/truncate
PAGES_MAX = 40
CJK = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")

# skip URLs already collected in batch 1
OLD_DIR = "/Users/jaychen/android_code/Emomo/emomo_stickers"

os.makedirs(IMG_DIR, exist_ok=True)
os.makedirs(AV_DIR, exist_ok=True)
os.makedirs(os.path.dirname(META), exist_ok=True)

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def post(url, payload):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "okhttp/4.9.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return json.loads(r.read().decode())

def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True
    req = urllib.request.Request(url, headers={"User-Agent": "okhttp/4.9.0"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
            data = r.read()
        if not data:
            return False
        with open(path, "wb") as f:
            f.write(data)
        return True
    except Exception as e:
        print(f"    download failed: {e}")
        return False

# batch 1 URLs to skip (avoid duplicates across folders)
old_urls = set()
old_meta = os.path.join(OLD_DIR, "metadata", "online_emmo_world.jsonl")
if os.path.exists(old_meta):
    for line in open(old_meta, encoding="utf-8"):
        old_urls.add(json.loads(line).get("imageUrl"))

records = []
cursor = None
pages = 0
while len(records) < TARGET and pages < PAGES_MAX:
    payload = {"cursor": cursor, "pageSize": 21} if cursor else {}
    try:
        d = post(BASE, payload)
    except Exception as e:
        print(f"page {pages} error: {e}; retry once")
        time.sleep(2)
        try:
            d = post(BASE, payload)
        except Exception as e2:
            print(f"give up pagination: {e2}")
            break
    if d.get("code") != 0:
        print(f"API error code={d.get('code')} msg={d.get('msg')}")
        break
    data = d["data"]
    items = data.get("list") or []
    pages += 1
    new = 0
    for it in items:
        diary = it.get("diary") or {}
        user = it.get("user") or {}
        url = diary.get("expressionOriginalUrl") or ""
        mood = diary.get("mood") or ""
        text = diary.get("text") or ""
        if not url or url in old_urls:
            continue
        # Chinese filter: mood OR diary text contains CJK
        if not (CJK.search(mood) or CJK.search(text[:50])):
            continue
        rec = {
            "source": "emmo_world_recommendList_chinese",
            "diaryId": diary.get("serverId"),
            "mood": mood,
            "expression": diary.get("expression"),
            "imageUrl": url,
            "authorId": user.get("userId") or diary.get("userId"),
            "authorName": unquote_plus(user.get("userName") or ""),
            "authorAvatarUrl": user.get("avatarUrl"),
            "likeCount": diary.get("likeCount"),
            "commentCount": diary.get("commentCount"),
            "dateValue": diary.get("dateValue"),
            "createDateValue": diary.get("createDateValue"),
            "text": text[:100],
        }
        records.append(rec)
        new += 1
    print(f"page {pages}: {len(items)} items, {new} chinese w/ expression, total {len(records)}")
    if not data.get("hasMore") or not data.get("nextCursor"):
        print("no more pages")
        break
    cursor = data["nextCursor"]
    time.sleep(0.8)

seen = set()
uniq = []
for r in records:
    if r["imageUrl"] in seen:
        continue
    seen.add(r["imageUrl"])
    uniq.append(r)
records = uniq[:TARGET]
print(f"unique chinese stickers: {len(records)}")

# author profiles
author_ids = {r["authorId"] for r in records if r.get("authorId")}
profiles = {}
for uid in author_ids:
    try:
        u = post("https://www.emmo.club/emmoDiary/user/getUser", {"userId": uid})["data"]["user"]
    except Exception as e:
        print(f"  profile err {uid}: {e}")
        continue
    profiles[uid] = {
        "userName": unquote_plus(u.get("userName") or ""),
        "personalSignature": u.get("personalSignature"),
        "sex": u.get("sex"), "birthday": u.get("birthday"), "mbti": u.get("mbti"),
        "moodTags": u.get("moodTags"), "colorTags": u.get("colorTags"), "seniorTags": u.get("seniorTags"),
        "avatarUrl": u.get("avatarUrl"),
        "fansNums": u.get("fansNums"), "emmoNums": u.get("emmoNums"), "totalLikeCount": u.get("totalLikeCount"),
        "isVip": u.get("isVip"), "gmtCreate": u.get("gmtCreate"), "createTime": u.get("createTime"),
    }
    time.sleep(0.15)
json.dump(profiles, open(PROFILES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

avatars = {}
ok = 0
with open(META, "w", encoding="utf-8") as f:
    for r in records:
        name = r["imageUrl"].rstrip("/").split("/")[-1] or str(r["diaryId"])
        path = os.path.join(IMG_DIR, f"{name}.png")
        if download(r["imageUrl"], path):
            r["localImage"] = os.path.relpath(path, OUT_DIR)
            ok += 1
        else:
            r["localImage"] = None
        p = profiles.get(r["authorId"]) or {}
        r["authorSignature"] = p.get("personalSignature")
        r["authorSex"] = p.get("sex")
        r["authorFans"] = p.get("fansNums")
        r["authorEmmoCount"] = p.get("emmoNums")
        av = r.get("authorAvatarUrl")
        if av and r.get("authorId") and r["authorId"] not in avatars:
            ap = os.path.join(AV_DIR, f"{r['authorId']}.png")
            if download(av, ap):
                avatars[r["authorId"]] = os.path.relpath(ap, OUT_DIR)
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

for r in records:
    r["authorAvatarLocal"] = avatars.get(r["authorId"])
with open(META, "w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print(f"downloaded images: {ok}/{len(records)}")
print(f"authors: {len(profiles)}, avatars: {len(avatars)}")
print(f"metadata: {META}")
