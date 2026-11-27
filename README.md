# 漫画书架

私人收藏的漫画，做成「口令解锁 → 书架 → 阅读器」的静态站。

线上：<https://aojnnn.github.io/comic/>

## 它是什么

- 页面是普通静态 HTML/JS，部署在 GitHub Pages 上；
- 每一页图片在打包时以 **AES-256-GCM** 加密，浏览器里输入口令后才在本地解密显示；
- 口令不写入任何文件、不上传服务器，只用来在本地派生密钥（PBKDF2-SHA256，15 万轮）；
- 书目（标题、社团、作者、标签、评分）也放在加密索引里，未解锁时看不到书名。

> ⚠️ 这只是「防路人」级别的保护。仓库是公开的，密钥派生自一个固定口令，口令一旦泄露就全部可解；GitHub 的使用条款禁止色情内容，加密上传依然有被判违规的风险。

## 目录

```
comic/
├─ import-comics.py     源文件夹 → site/pages/<slug>/pNNN.webp（压缩页 + meta.json）
├─ pack-comics.py       打包加密 → site/packs/<slug>.pack + index.enc.json.txt（增量）
├─ generate-site.py     生成 index.html / assets/main.css / assets/app.js
├─ do.py                本地预览（python do.py --port 8767）
├─ selfcheck.py         列出每本书的 slug / 页数 / 解析出的标题和社团
├─ _deploy.ps1          建仓库 / 推送 / 开 Pages（-KeepRepo 只推送）
├─ meta.json            书目元数据（由脚本生成，手改请走 site/tags.json）
├─ site/                要发布的成品
│  ├─ index.html
│  ├─ tags.json         人工填的标签 / 评分 / 作者（见下文）
│  ├─ assets/           base.css（主站样式）、main.css、app.js
│  ├─ packs/            <slug>.pack、index.enc.json.txt
│  └─ pages/            压缩页（打包用；不参与部署）
└─ local/.pack-cache.json  增量缓存（不入库）
```

## 怎么改标签、作者、评分

### 方法一：标签编辑器（推荐，不用抄 slug）

```powershell
python edit-tags.py                            # http://127.0.0.1:8770/ ，自动开浏览器
python edit-tags.py --port 8771 --no-browser   # 换端口 / 不开浏览器
```

输入书架口令后，页面会列出全部书（封面缩略图 + 书名 / 社团 / 作者 / 标签 / 评分 / 备注，
每行最右边是 slug），直接在格子里改：

- **保存到 tags.json**：把表格写进 `site/tags.json`。`tags` / `rating` / `author` / `note`
  以表格为准（清空就是清空）；`title` / `circle` 只有改动了才写进去。
- **开始同步**：依次跑 `import-comics.py --sync-tags` → `pack-comics.py` → `generate-site.py`，
  下面的日志框显示每一步输出；本地预览 <http://127.0.0.1:8767/> 刷新即可看到。

编辑器只监听 `127.0.0.1`，口令不对连书目列表都不返回。

### 方法二：手改 `site/tags.json`

**不要直接改 `meta.json`**：跑 `import-comics.py --rebuild-meta` 时它会按文件夹名重算标题、社团。请改 `site/tags.json`，用 slug（`site/pages` 下的目录名，也就是网址里 `#/read/<slug>` 那一段；不知道哪本用 `python -u selfcheck.py` 查）作键：

```json
{
  "_说明": "以下划线开头的键会被忽略，可以自己写注释",
  "comic-15": {
    "tags": ["百合", "校园"],
    "rating": 8.5,
    "author": "Chipcat",
    "circle": "彩虹サンデー",
    "title": "白花与蚕",
    "note": "两卷本的第一卷"
  },
  "02": { "tags": ["百合"] }
}
```

- `tags` / `rating` / `author` / `note` 以 `tags.json` 为准，没写就是空（清空也能生效）；
- `title` / `circle` 不写则沿用从文件夹名解析出来的值；
- 改完 `python -u import-comics.py --sync-tags`，再跑 `pack-comics.py`（书目在加密索引里，必须重打索引）和 `generate-site.py`；
- `rating` 是 10 分制（书架上的星星 = `rating / 2`），`0` 表示未评分；
- `tags` 会显示在卡片下方（最多 4 个），也参与搜索匹配。


## 日常流程

```powershell
cd D:\AllThing\Documents\program\comic

# 1) 加新书：把文件夹放进 D:\AllThing\Pictures\comic
python -u import-comics.py            # 压缩新书（已有页面的书跳过；--force 全部重压）
python -u import-comics.py --rebuild-meta   # 需要重算标题/作者时用

# 2) 改标签 / 评分 / 作者（编辑 site/tags.json 后）
python -u import-comics.py --sync-tags

# 3) 打包 + 生成页面
python -u pack-comics.py              # 只重打「页内容或元数据变了」的书
python -u generate-site.py            # 改过模板或数据后都要跑

# 4) 本地看，没问题再推到 GitHub
python do.py --port 8767
pwsh -File _deploy.ps1 -KeepRepo      # 只提交推送；首次发布去掉 -KeepRepo
```

增量判定：`local/.pack-cache.json` 记着每本书「页文件名 + 页内容 sha256」和「元数据指纹」，两者都没变就跳过。想强制全量：`python pack-comics.py --force`。

`_deploy.ps1` 需要本机已配置 `git` 的 GitHub 凭据；推送走 SSH（`git@github.com:AoJnnn/comic.git`），HTTPS 在这台机器上经常被重置连接。

## 阅读器

- **连续**（默认）：所有页铺成一列，滚轮/滑动一路往下；地址里会实时带上 `?page=N`，刷新或收藏后停在原页；
- **单页**：一屏一张，顶部有「← 上一页」「下一页 →」，也支持左右滑动和键盘方向键；
- 阅读页会隐藏站点导航和页脚，整屏显示；点「← 书架」回来；
- 图片按需解密：只请求当前页附近几十 KB 的密文（HTTP Range），不会整包下载。

## 加密格式

```
pack  = "CMCP" | ver(1) | salt(16) | iv(12) | count(4 BE)
        | offsets((count+1)×4 BE) | 每页 [nonce(12) | AES-GCM 密文]
索引  = { v, iter, chunks: [base64 …] }
        base64 拼接解码后 = salt(16) | nonce(12) | AES-GCM( {books, meta} )
密钥  = PBKDF2-SHA256(口令 + "|" + material, salt, iter, 32)
        material = "index" 或 "book:<slug>"
```

`site/assets/app.js` 里的 `deriveKey()` / `parsePackHeader()` 必须和 `pack-comics.py` 保持同步。

## 口令

默认 `yuri2026`；要换口令，打包时设置环境变量 `COMIC_PASSWORD`（改完所有客户端都要重新输入）：

```powershell
$env:COMIC_PASSWORD = "新口令"
python pack-comics.py --force
python generate-site.py
```
