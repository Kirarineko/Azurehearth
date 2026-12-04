# 章节清单（index.json）

`index.json` 是阅读器的**主清单**：它走 GitHub Pages 的 CDN，没有限流，  
正常情况下读者根本不会去碰 GitHub API 那 60 次/小时的限额。

它由**部署工作流在每次发布时现算现传**——你 push 章节之后，  
GitHub Actions 会重新生成 `index.json` 并跟着站点一起发布，本地什么都不用做。

## 1. 清单来源顺序

| 优先级 | 来源                                        | 说明                                     |
| --- | ----------------------------------------- | -------------------------------------- |
| 1   | **本地缓存的清单**（`localStorage` 的 `xinhuo-list-v1`） | 有缓存就先秒进，章节号、章节名立刻可用                    |
| 2   | **`index.json`**                           | 首次访问、或缓存超过 10 分钟时重新拉一次核对（`cache: no-cache`） |
| 3   | **GitHub Contents API**                    | 只在 `index.json` 缺失或解析失败时兜底             |
| 4   | 本地缓存的旧清单                                 | 上面全失败（离线）时用                             |

## 2. 格式

顶层是数组，**每章一行**，UTF-8，严格 JSON（不能有注释和尾逗号）：

```json
[
{"Chapter": 1, "Name": "落地过猛", "Count": 2869, "path": "心火长明/0000_落地过猛.md", "sha": "28ca87a77aec0d511c7caf820f2b5954e9fa041e", "size": 8869},
{"Chapter": 2, "Name": "从捡到小狐娘开始", "Count": 2009, "path": "心火长明/0001_从捡到小狐娘开始.md", "sha": "bb9b3690d96b624b3af03dafb9a45995ba57fac0", "size": 6059}
]
```

| 字段        | 必填 | 阅读器怎么用                                          |
| --------- | -- | ----------------------------------------------- |
| `path`    | 是  | 章节正文地址，相对站点根目录、不做 URL 编码。缺这一项的条目会被跳过           |
| `sha`     | 强烈建议 | **缓存失效靠它**：和缓存里记的 sha 不一样就重新下载这一章。缺失时该章不会自动更新，只能手动「重新下载」 |
| `Count`   | 建议 | 字数初值。目录和进度条一开始就能显示准确字数；正文下载到本地后会用本地数出来的值覆盖     |
| `size`    | 否  | 字节数，只用于设置面板里「约 X MB」的估算                        |
| `Chapter` | 否  | 章节号，**仅供人看**（脚本调试、其它工具）。阅读器显示的章节号以文件名为准      |
| `Name`    | 否  | 章节名，同上，阅读器以文件名为准                               |

### 章节号和章节名的真正来源

阅读器**始终**从文件名解析，不读 `Chapter` / `Name`：

- **章节号**：文件名 `0000_落地过猛.md` 里的数字 + 1 → 第 1 章
- **章节名**：文件名里 `_` 之后、`.md` 之前的部分 → 落地过猛
- **章节顺序**：按文件名里的数字升序

`scripts/gen_index.py` 写出的 `Chapter` / `Name` 就是按这个规则算的，所以两边永远一致。  
不符合 `NNNN_章节名.md` 命名的 `.md` 会被跳过（目录里放 `README.md` 也没关系），  
`心火长明/Shard/` 这类子目录不参与列举。

**改章节名 = 改文件名**，改完 push 就行，目录、气泡、搜索结果都会自动跟着变。

## 3. 自动生成（部署时）

`.github/workflows/static.yml` 的部署 job 里，上传制品**之前**跑 `python scripts/gen_index.py`：

- **触发**：`push` 到 `main`，或在 Actions 页面手动跑（`workflow_dispatch`）
- **动作**：检出仓库 → 生成 `index.json` → 上传整个仓库作为制品 → 部署到 Pages
- 所以线上的 `index.json` 永远和同一次发布的章节内容对得上，**不会过期**

> 仓库里那份 `index.json` 只是给本地预览用的（`python -m http.server`），  
> 可能比线上的旧 —— 以线上为准。

### 为什么不用"另一个工作流提交回仓库"

试过，踩了两个坑：

1. **GITHUB_TOKEN 的 push 不会触发其它工作流**（GitHub 的规定）。  
   清单工作流提交的新 `index.json` 永远等不到部署，线上还是旧的那份。
2. `deploy-pages` 查制品列表时不重试，GitHub 偶发「刚传完还查不到」，  
   表现为 `No artifacts named github-pages were found`。  
   现在部署前加了一步「等制品可见」轮询（最多 60 秒）来规避。

### 手动跑

```bash
python scripts/gen_index.py            # 写 index.json
python scripts/gen_index.py --check    # 只检查，不写；过期时退出码 1
```

### sha 是怎么算的

`sha` 是 **git blob sha1**，和 GitHub Contents API 返回的 `sha` 是同一个值，  
所以两种清单来源可以无缝切换。

脚本用 `git hash-object` 算，而不是直接对文件字节做 sha1 —— Windows 上 `core.autocrlf=true` 时  
工作区是 CRLF、而 git 里存的 blob 是 LF，直接算会得到一个 GitHub 不认的值，  
后果是阅读器把「没改过的章节」当成改过的，白白重新下载。

## 4. 章节内容怎么缓存

- 进入阅读器后，当前章先按需加载，**其余章节在后台静默下载**（并发 3 个），  
  全部存进 Cache API 的 `xinhuo-chapters-v1`
- 之后翻页、搜索都直接读本地缓存，断网也能读
- 每条缓存都记着下载时那份文件的 `sha`
- 设置面板底部能看到「已缓存 N / M 章 · 约 X MB」，旁边有「重新下载」按钮

一本小说通常不超过 10 MB，全部缓存没有压力。

## 5. 你改了过去的章节，缓存怎么失效

1. **sha 比对**：重新拉清单时会拿到每个文件当前的 `sha`。  
   和缓存里记的不一样的章节会被丢弃并重新下载 —— 改了哪章就只重下哪章
2. **定时核对**：打开应用时、以及从后台切回前台时核对；距上次核对超过 10 分钟才真的发请求
3. **手动重下**：设置 → 本地缓存 → 「重新下载」，清空全部章节缓存后重新拉一遍

所以改完章节 push 之后，读者下次打开（或切回前台）就会自动拿到新内容。

## 6. 需要满足的前提

- 部署时会重新生成 `index.json` 并和章节一起发布（`scripts/gen_index.py` 必须在仓库里）
- 兜底用的 GitHub API 要求仓库 `BOOK.repo`（现在是 `Kirarineko/Azurehearth`）是**公开**的，  
  匿名访问每小时 60 次（**按 IP 计**，不是按仓库）。正常流程根本用不到它
- `index.json` 里的 `path` 必须是仓库里真实存在的路径，否则那一章会加载失败

## 7. 想换仓库或目录

改 `index.html` 顶部的 `BOOK`（以及 `scripts/gen_index.py` 里的 `NOVEL`）：

```js
const BOOK = {
  title: '青空归处',
  author: '见星如晤',
  cover: 'cover.webp',
  dir: '心火长明',                                        // 章节目录
  index: 'index.json',                                    // 主清单
  repo: { owner: 'Kirarineko', repo: 'Azurehearth' },      // 兜底清单来源
  intro: `……`
};
```
