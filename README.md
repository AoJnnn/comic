# 漫画书架

私人收藏的漫画，做成「口令解锁 → 书架 → 阅读器」的静态站。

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
├─ do.py                本地预览 http://127.0.0.1:8766
├─ meta.json            书目元数据（标签、评分手改这里）
├─ site/                要发布的成品
│  ├─ index.html
│  ├─ assets/           base.css（主站样式）、main.css、app.js
│  ├─ packs/            <slug>.pack、index.enc.json.txt
│  └─ pages/            压缩页（打包用；不参与部署）
└─ local/.pack-cache.json  增量缓存（不入库）
```

## 日常流程

```powershell
cd D:\AllThing\Documents\program\AnimeInfo\comic
python import-comics.py     # 1) 把新书压缩进来（已有的跳过）
python pack-comics.py       # 2) 只重打「页内容或元数据变了」的书
python generate-site.py     # 3) 改过页面模板时才需要
python do.py                # 4) 本地预览
```

改标签、评分：直接编辑 `meta.json` 里对应 `books[]` 的 `tags` / `rating` / `note`，再跑一次 `pack-comics.py`（只有改动的书会重打）。

增量判定：`local/.pack-cache.json` 记着每本书「页文件名 + 页内容 sha256」和「元数据指纹」，两者都没变就跳过。想强制全量：`python pack-comics.py --force`。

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

默认 `yuri2026`；要换口令，打包时设置环境变量 `COMIC_PASSWORD`：

```powershell
$env:COMIC_PASSWORD = "新口令"
python pack-comics.py --force
```
