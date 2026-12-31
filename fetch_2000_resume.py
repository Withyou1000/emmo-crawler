#!/usr/bin/env python3
"""Resume fetch_2000 from profiles stage (pagination already done, 2004 records)."""
import json, time, ssl, os, urllib.request
from urllib.parse import unquote_plus

OUT = "/Users/jaychen/android_code/Emomo/emomo_stickers_2000"
IMG_DIR, AV_DIR = os.path.join(OUT, "images"), os.path.join(OUT, "images", "avatars")
META = os.path.join(OUT, "metadata", "stickers.jsonl")
PROFILES = os.path.join(OUT, "metadata", "author_profiles.json")
LOG = os.path.join(OUT, "fetch.log")

records = json.load(open(os.path.join(OUT, "metadata", "_tmp_records.json"), encoding="utf-8"))
def log(m):
    with open(LOG, "a") as f: f.write(m + "\n")

ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "okhttp/4.9.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return json.loads(r.read().decode())

def download(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 0: return True
    try:
        with urllib.request.urlopen(urllib.request.Request(url,
            headers={"User-Agent": "okhttp/4.9.0"}), timeout=30, context=ctx) as r:
            data = r.read()
        if not data: return False
        open(path, "wb").write(data); return True
    except Exception: return False

# profiles
aids = {r["authorId"] for r in records if r.get("authorId")}
profiles = json.load(open(PROFILES, encoding="utf-8")) if os.path.exists(PROFILES) else {}
for i, uid in enumerate(aids):
    if uid in profiles: continue
    try:
        u = post("https://www.emmo.club/emmoDiary/user/getUser", {"userId": uid})["data"]["user"]
        profiles[uid] = {
            "userName": unquote_plus(u.get("userName") or ""),
            "personalSignature": u.get("personalSignature"),
            "sex": u.get("sex"), "birthday": u.get("birthday"), "mbti": u.get("mbti"),
            "avatarUrl": u.get("avatarUrl"),
            "fansNums": u.get("fansNums"), "emmoNums": u.get("emmoNums"), "totalLikeCount": u.get("totalLikeCount"),
            "gmtCreate": u.get("gmtCreate"),
        }
    except Exception: pass
    if (i + 1) % 200 == 0:
        json.dump(profiles, open(PROFILES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        log(f"profiles {i+1}/{len(aids)}")
    time.sleep(0.12)
json.dump(profiles, open(PROFILES, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
log(f"profiles: {len(profiles)}")

avatars, ok = {}, 0
for i, r in enumerate(records):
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
    p = profiles.get(r["authorId"]) or {}
    r["authorSignature"] = p.get("personalSignature")
    r["authorSex"] = p.get("sex"); r["authorFans"] = p.get("fansNums"); r["authorEmmoCount"] = p.get("emmoNums")
    name = r["imageUrl"].rstrip("/").split("/")[-1] or str(r["diaryId"])
    path = os.path.join(IMG_DIR, f"{name}.png")
    if download(r["imageUrl"], path):
        r["localImage"] = os.path.relpath(path, OUT); ok += 1
    else:
        r["localImage"] = None
    av = r.get("authorAvatarUrl")
    if av and r.get("authorId") and r["authorId"] not in avatars:
        ap = os.path.join(AV_DIR, f"{r['authorId']}.png")
        if download(av, ap): avatars[r["authorId"]] = os.path.relpath(ap, OUT)
    if (i + 1) % 100 == 0:
        log(f"processed {i+1}/{len(records)}, images ok {ok}")
        # partial write
        with open(META + ".part", "w", encoding="utf-8") as f:
            for x in records[:i+1]:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
    time.sleep(0.1)
for r in records:
    r["authorAvatarLocal"] = avatars.get(r["authorId"])
with open(META, "w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
log(f"DONE: {len(records)} stickers, {ok} images, {len(avatars)} avatars")
