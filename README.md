# emmo-crawler

爬取 emmo App（emmo.diary.app）线上社区发布的表情包，含表情图片、作者档案（昵称/简介/粉丝数等）和每条表情下的评论。

数据源为旧版社区后端 `www.emmo.club` 的公开接口（无需鉴权）：

- `POST /emmoDiary/diary/recommendList` — 日记推荐流（翻页），每条日记携带表情原图 URL 与作者信息
- `POST /emmoDiary/user/getUser` — 作者完整档案（`personalSignature` 即个性签名）
- `POST /emmoDiary/diary/listCommentByDiaryId` — 日记评论列表

接口路径均从 APK 的 dex 字符串中提取（Retrofit 注解路径为明文存储）。

## 脚本说明

| 脚本 | 用途 |
|---|---|
| `fetch_online_emmo_world.py` | 基础版：从推荐流抓 50 个表情 |
| `fetch_chinese_batch2.py` | 中文筛选版：只保留表情名或日记文字含中文的记录 |
| `fetch_2000.py` | 批量版：目标 2000 个，断点续跑，自动去重（跳过历史批次 URL），下载图片/头像并抓评论与作者档案 |
| `fetch_2000_resume.py` | `fetch_2000.py` 的续跑脚本：从作者档案阶段恢复（分页完成后进程中断时使用） |

## 用法

```bash
python3 fetch_2000.py   # 修改脚本内 TARGET 控制目标数量
```

产出目录结构：

```
output/
├── images/           # 表情 PNG
│   └── avatars/      # 作者头像
└── metadata/
    ├── stickers.jsonl       # 每条表情一条记录（含评论数组）
    └── author_profiles.json # 作者档案
```

## 依赖

仅 Python 3 标准库（urllib / json / ssl），无第三方依赖。
- [爬取方法论 (METHODOLOGY.md)](METHODOLOGY.md)
- [skill/android-app-reverse-crawl/SKILL.md](skill/android-app-reverse-crawl/SKILL.md)
