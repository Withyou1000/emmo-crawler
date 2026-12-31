#!/usr/bin/env python3
"""Fetch online emmo stickers (mood expressions) from the old emmo community
via POST /emmoDiary/diary/recommendList, download images, save metadata."""
import json
import time
import urllib.request
import ssl
import os
import sys

BASE = "https://www.emmo.club/emmoDiary/diary/recommendList"
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
IMG_DIR = os.path.join(OUT_DIR, "images")
AV_DIR = os.path.join(IMG_DIR, "avatars")
META = os.path.join(OUT_DIR, "metadata", "online_emmo_world.jsonl")
TARGET = 50
PAGES_MAX = 30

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
        if not url:
            continue
        rec = {
            "source": "emmo_world_recommendList",
            "diaryId": diary.get("serverId"),
            "mood": diary.get("mood"),
            "expression": diary.get("expression"),
            "imageUrl": url,
            "authorId": user.get("userId") or diary.get("userId"),
            "authorName": user.get("userName"),
            "authorAvatarUrl": user.get("avatarUrl"),
            "likeCount": diary.get("likeCount"),
            "commentCount": diary.get("commentCount"),
            "dateValue": diary.get("dateValue"),
            "createDateValue": diary.get("createDateValue"),
            "text": (diary.get("text") or "")[:100],
        }
        records.append(rec)
        new += 1
    print(f"page {pages}: {len(items)} items, {new} with expression, total {len(records)}")
    if not data.get("hasMore") or not data.get("nextCursor"):
        print("no more pages")
        break
    cursor = data["nextCursor"]
    time.sleep(0.8)

# dedupe by diaryId/imageUrl
seen = set()
uniq = []
for r in records:
    k = r["imageUrl"]
    if k in seen:
        continue
    seen.add(k)
    uniq.append(r)
records = uniq[:TARGET]
print(f"unique stickers: {len(records)}")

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
        av = r.get("authorAvatarUrl")
        if av and r.get("authorId") and r["authorId"] not in avatars:
            ap = os.path.join(AV_DIR, f"{r['authorId']}.png")
            if download(av, ap):
                avatars[r["authorId"]] = os.path.relpath(ap, OUT_DIR)
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

# patch avatar local paths
for r in records:
    r["authorAvatarLocal"] = avatars.get(r["authorId"])
with open(META, "w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

print(f"downloaded images: {ok}/{len(records)}")
print(f"avatars: {len(avatars)}")
print(f"metadata: {META}")
