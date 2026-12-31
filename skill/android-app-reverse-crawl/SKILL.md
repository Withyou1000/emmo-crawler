---
name: android-app-reverse-crawl
description: 逆向安卓 App 的线上公开数据爬取方法论。当用户要爬某个手机 App 的线上数据（图片、用户信息、评论等）、不知道 App 的 API 时使用。适用场景：有已连接的手机（或 APK 文件）、目标是 App 背后的公开接口。不适用于需要破解加密协议、绕过鉴权或爬私密数据。
---

# 安卓 App 线上数据逆向爬取

## 适用前提

- 目标是 App 的**公开线上数据**（无需登录即可访问的接口）
- 手上有：已连接的手机（USB 调试）或 APK 文件
- 不需要：root、反编译工具、抓包工具

## 核心思路

**App 的 API 路径永远藏在 APK 里且不会被混淆** —— Retrofit/OkHttp 的 `@POST("path")` 注解值是明文字符串，直接存在 dex 的字符串常量池里。拿到 APK 就等于拿到 API 地图，剩下的只是逐个试探哪个接口活着、要不要鉴权。

## 完整流程（按顺序执行）

### 第 1 步：确认设备和包名

```bash
adb devices                          # 确认手机已连接
adb shell pm list packages | grep -i <关键词>   # 找包名
adb shell dumpsys package <包名> | grep -E 'versionName|userId'
```

### 第 2 步：拿到 APK

```bash
adb shell pm path <包名>              # 输出 base.apk 路径
adb pull /data/app/.../base.apk app.apk
unzip app.apk -d apk_extract/         # APK 就是 zip
```

### 第 3 步：从 dex 挖接口（关键步骤）

```bash
# 3a. 找后端域名：搜常见 TLD + 已知品牌词
for d in apk_extract/classes*.dex; do strings -n 6 $d; done | \
  grep -iE '(https?://)?[a-z0-9-]+\.(com|cn|club|net|io|app)' | sort -u

# 3b. 找接口路径：按 Retrofit 路径形状过滤（模块/资源/动作）
for d in apk_extract/classes*.dex; do strings -n 6 $d; done | \
  grep -E '^[a-zA-Z]+/[a-zA-Z/]+$' | sort -u

# 3c. 辅助：Kotlin 类名能看出接口对应的功能页
#     如 XxxViewModel$listComments$2 说明有评论相关接口
```

注意：
- 域名可能出现多次，出现频率高的（≥10 次）通常是主后端
- 还会挖到 CDN/对象存储桶（如腾讯云 COS `*.cos.ap-*.myqcloud.com`），那是图片等静态资源的存储位置
- Flutter App 的 dart 代码编译进 libapp.so，字符串也能 `strings` 出来，但接口通常在原生层

### 第 4 步：试探接口（匿名优先）

用 curl 或 Python 逐个 POST 挖到的路径：

```bash
curl -sk -X POST https://<域名>/<路径> \
  -H 'Content-Type: application/json' \
  -H 'User-Agent: okhttp/4.9.0' \
  -d '{}' 
```

- 带 `User-Agent: okhttp/...`（模拟 App 原生请求，有时服务端校验）
- 观察返回的 `code`：0/200 = 活着；1103 参数异常 = 接口对但参数名不对；404 = 路径不对
- **参数名也可以从 dex 挖**：搜 `XxxParams(` 形式的 data class toString 输出，如 `DiaryCommentListParams(serverId=` 说明参数叫 `serverId`
- 常见分页参数：`cursor`/`nextCursor`、`pageNum`/`pageSize`、`page`/`limit`

### 第 5 步：定位数据字段

拿到响应后通读 JSON 结构，找出：
- 内容字段（图片 URL、文本、ID）
- 分页字段（`hasMore`、`nextCursor`、`records`）
- 用户字段（`userId`、`userName`、`avatarUrl`）
- 注意 URL 编码的昵称要用 `urllib.parse.unquote_plus` 解码

### 第 6 步：写爬虫（只用标准库）

```python
import json, ssl, urllib.request
ctx = ssl.create_default_context()
ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE  # 测试环境跳过校验

def post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "okhttp/4.9.0"},
        method="POST")
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return json.loads(r.read().decode())
```

工程要点（踩过的坑）：
- **去重**：用内容 URL（如图片 URL）做全局去重键，跨批次去重
- **限速**：每页 sleep 0.3s，每条详情 sleep 0.1-0.12s，避免被封
- **断点续跑**：分阶段落盘（翻页结果先存临时 JSON；档案每 200 条写一次；详情每 100 条写 part 文件），进程被杀后可从断点恢复
- **重试**：失败的请求重试一次再放弃，单条失败不能中断整批
- **中文**：`json.dumps(..., ensure_ascii=False)`，文件显式 `encoding='utf-8'`
- 下载失败的资源在元数据里标 `null`，最后统计成功率

### 第 7 步：产出组织

```
output/
├── images/            # 内容图片，文件名取 URL 最后一段 + 作者ID
│   └── avatars/       # 头像，文件名用作者 ID
└── metadata/
    ├── stickers.jsonl       # 主记录：内容 + 作者字段 + 评论数组 + 本地路径
    └── author_profiles.json # 作者档案（按作者 ID 去重）
```

## 已验证案例

emmo App（`emmo.diary.app`）：
- 从 dex 挖到旧后端 `www.emmo.club` 和 90+ 个接口路径
- 官方表情接口已关闭，但日记推荐流 `diary/recommendList` 开放，每条日记带表情原图 URL
- `user/getUser` 拿作者简介（`personalSignature`），`diary/listCommentByDiaryId` 拿评论
- 最终抓到 2125 个表情、850 位作者档案、3069 条评论

## 何时换路

- 接口全都要鉴权 → 需要 mitmproxy 抓登录 App 的真实请求（`mitmdump -p 8888` + 手机配代理）
- dex 里挖不到明文路径 → 可能是 WebView 页面（找 H5 域名直接抓网页）或协议加密（放弃）
- 手机抓不到包（证书锁定）→ 用 `adb logcat` 碰运气，或静态分析优先
