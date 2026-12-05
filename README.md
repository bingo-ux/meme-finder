# 梗图助手

根据心情或场景的一句话，找出对味的互联网梗图。

支持中文和英文描述。会先把你的话转成适合检索的关键词，再按你勾选的图源一起搜。现在可以搜 [Giphy](https://giphy.com)、Reddit 和 4chan。X 和微博只在界面上占位，还没有接入。结果以网格展示，每张图标出来源，可以复制图片、复制链接或下载。

![首页截图](screenshots/home.png)

![搜索结果截图](screenshots/results.png)

## 它怎么找图？

1. **关键词**：如果你在 `.env` 里配置了大模型（OpenAI 兼容接口，比如 DeepSeek），会先让模型把「周一上班，生无可恋」这类句子转成更适合搜图的中英文梗词。
2. **没有配置大模型，或模型调用失败时**：自动改用内置中英词典和规则，仍然可以搜索，只是关键词可能没有模型那么贴。
3. **按图源微调**：同一组关键词会再稍微改一下。Giphy 用原来的搜索词；Reddit 把英文短语放前面，中文留给中文版块；4chan 没有搜索接口，所以用更短的英文词去对目录里的标题和正文。
4. **一起搜**：页面上勾选的可用图源会并行查询，结果混在一页里，每张图标上来源。某一个图源失败时，其他图源的结果仍然会出来。

图片只做检索展示，不会存成自己的图库。

## 图源

页面上可以多选。没配好的图源会灰掉，并写明原因，跟以前 Giphy 缺 key 时一样。

| 图源 | 要不要 key | 现在能搜吗 |
| --- | --- | --- |
| Giphy | 要，免费 beta key | 配了就能搜 |
| Reddit | 要，免费 script 应用 | 配了就能搜，只要图片和 GIF |
| 4chan | 不要 | 默认可搜，只含工作安全版 |
| X | 官方搜索要付费 | 不搜，只显示说明 |
| 微博 | 开放平台要审核 | 不搜，只显示说明 |

只配了 Giphy 时，行为和以前一样：勾上 Giphy 就能搜。4chan 不需要 key，所以即使 Giphy 和 Reddit 都没配，也可以只用 4chan。

### Giphy

- 免费：注册后即可创建 **beta key**，每小时约 100 次调用，自己用完全够。
- 申请步骤：
  1. 打开 [https://developers.giphy.com/dashboard/](https://developers.giphy.com/dashboard/)，用邮箱注册并登录。
  2. 点击 **Create an API Key**，类型选 **API**（不要选 SDK）。
  3. 填写一个应用名，例如「梗图助手」，创建后复制 key。
  4. 粘贴到 `.env` 的 `GIPHY_API_KEY=` 后面。
- 内容分级默认 `pg-13`，可以用 `GIPHY_RATING` 改成 `g`、`pg` 或 `r`。
- 请遵守 [Giphy 服务条款](https://support.giphy.com/hc/en-us/articles/360058019674-GIPHY-User-Terms-of-Service)。页面上仍有 Powered by GIPHY 标识。

### Reddit

只用官方 OAuth API（`https://oauth.reddit.com`），不抓网页。请遵守 [Reddit Data API Terms](https://www.redditinc.com/policies/data-api-terms) 和 [API wiki](https://www.reddit.com/wiki/api)：使用描述性的 User-Agent，大约每秒不超过 1 次请求。

创建一个免费的 script 应用：

1. 登录 Reddit，打开 [https://www.reddit.com/prefs/apps](https://www.reddit.com/prefs/apps)。
2. 拉到页面底部，点 **create another app...**（有的账号显示 create app）。
3. name 填 `meme-finder`，type 选 **script**。
4. redirect uri 填 `http://localhost:8000`。script 应用实际上不会跳转，但这个表单是必填的。
5. 创建后，应用名称下面那串短字符是 **client id**，secret 那一行是 **client secret**。
6. 写进 `.env`：

```env
REDDIT_CLIENT_ID=应用名称下面的那串
REDDIT_CLIENT_SECRET=secret 那一行
REDDIT_USERNAME=你的 Reddit 用户名
REDDIT_PASSWORD=你的 Reddit 密码
```

script 应用按 Reddit 的说明走密码授权，所以用户名和密码要一起填。只填 id 和 secret 时，程序会改用 application-only（`client_credentials`）。如果这样被拒绝，把用户名和密码补上再重启。

可选的 `REDDIT_USER_AGENT` 不填也会自动生成 `python:meme-finder:版本 (by /u/你的用户名)`。不要用浏览器的 User-Agent。

默认会在这些版块里搜，并且丢掉标记为成人（`over_18`）的帖子，只保留图片和 GIF（含图集的第一张，以及 `i.redd.it` / `i.imgur.com` 上的图）：

`memes`、`dankmemes`、`me_irl`、`wholesomememes`、`AdviceAnimals`、`MemeEconomy`、`comedyheaven`、`China_irl`

`r/China_irl` 是中文梗比较集中的版块，内容有时会偏时事。不想搜它，或想换成别的版，改 `REDDIT_SUBREDDITS`（逗号分隔，可以写 `r/memes` 或 `memes`）。

### 4chan

只用公开 JSON API（`https://a.4cdn.org`），不需要 key，也不抓网页。请遵守 [4chan API](https://github.com/4chan/4chan-API) 的使用习惯：带描述性 User-Agent，大约每秒不超过 1 次。4chan 没有搜索接口，所以每次会拉取所选版块的目录，在本地用关键词对标题和正文。

**默认只搜两个工作安全版：**

- `/wsg/` Worksafe GIF
- `/wsr/` Worksafe Requests

这两个在官方 `boards.json` 里标记为 worksafe。`/wsg/` 现在很多是短视频，本工具只要图片和 GIF，所以 `/wsr/` 通常更容易出图。

**不会搜的版块：** `/b/`、`/pol/`、`/s4s/`、`/r9k/`、`/gif/`（Adult GIF）以及其他成人版。`/wg/`（Wallpapers/General）名字像壁纸，但官方并没有把它标成 worksafe，所以也不在默认列表里，写进配置也会被忽略。

另外会丢掉：没有文件的帖子、视频（webm/mp4）、剧透图（spoiler）、置顶说明帖，以及标题或正文里带明显成人/暴力词的帖子。这只是一层文字过滤，不是完整的内容审核。

**可选版块**（官方 worksafe，需要自己写进 `FOURCHAN_BOARDS` 才会搜）：

| 版块 | 内容 |
| --- | --- |
| `/co/` | Comics & Cartoons |
| `/w/` | Anime/Wallpapers |
| `/c/` | Anime/Cute |
| `/an/` | Animals & Nature |
| `/mlp/` | Pony |
| `/tv/` | Television & Film |
| `/ck/` | Food & Cooking |
| `/vp/` | Pokémon |
| `/mu/` | Music |

例如：

```env
FOURCHAN_BOARDS=wsg,wsr,co
```

不在上表、也不在默认列表里的版块会被忽略，并在界面上注明。

### X 和微博（未接入）

这两个图源在界面上是灰色的，各有一行说明。代码里留了和 Giphy / Reddit / 4chan 相同的插件接口（`status()` + `search()`，见 `app/sources/`），但**不会**发请求，也不要改成抓网页或调用非官方接口。

以后如果要正式接上，需要的是官方权限，而不是爬虫：

- **X**：开发者账号，以及付费的官方搜索 API（例如 Recent Search 的 Bearer Token）。免费档不能做这里要的搜索。
- **微博**：在微博开放平台创建应用并通过审核，拿到官方 App Key / App Secret 和获批的搜索接口。个人开发者通常很难通过。

## 本地运行

需要 Python 3.10 或更新版本（3.11、3.12、3.13 都可以）。

```bash
# 进入项目目录
cd meme-finder

# 建议使用虚拟环境
python3 -m venv .venv
source .venv/bin/activate        # Windows 用：.venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 配置（Giphy、Reddit、大模型都是可选的；4chan 不用 key）
cp .env.example .env
# 用编辑器打开 .env，按需要填写。

# 启动
python run.py
```

浏览器打开 [http://127.0.0.1:8000](http://127.0.0.1:8000) 即可。改完 `.env` 后需要重启一次服务。

运行测试（不需要真实 key，HTTP 都是模拟的）：

```bash
pytest -q
```

## 大模型（关键词增强，可选）

任意 **OpenAI 兼容**接口都可以，把 base URL、key、模型名填进 `.env` 即可。不填也能用。

推荐 [DeepSeek](https://platform.deepseek.com/)，注册后在 API keys 页面创建，新用户通常有赠送额度，调用很便宜：

```env
LLM_API_KEY=sk-你的key
LLM_API_BASE=https://api.deepseek.com
LLM_MODEL=deepseek-chat
```

如果用 OpenAI：

```env
LLM_API_KEY=sk-你的key
LLM_API_BASE=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
```

硅基流动、Moonshot、OpenRouter 等兼容服务同样只需改这三项。不要把填好的 `.env` 提交到 GitHub（项目已把它加入 `.gitignore`）。

## 把项目推到 GitHub

回家后在自己的电脑上操作即可。仓库里已经有一次初始提交。

1. 打开 [https://github.com/new](https://github.com/new)，仓库名建议用 `meme-finder`。
2. **不要**勾选 “Add a README file”“Add .gitignore”“Choose a license”（本地已经有这些文件了），直接创建空仓库。
3. 在项目目录执行（把 `YOUR_USERNAME` 换成你的 GitHub 用户名）：

```bash
cd meme-finder
git remote add origin https://github.com/YOUR_USERNAME/meme-finder.git
git branch -M main
git push -u origin main
```

如果已经配置了 SSH，把地址换成：

```bash
git remote add origin git@github.com:YOUR_USERNAME/meme-finder.git
git branch -M main
git push -u origin main
```

第一次推送时，GitHub 会让你登录。浏览器授权或按提示使用 Personal Access Token 即可。

## 项目结构

```
meme-finder/
├── app/
│   ├── keywords.py       # 关键词：大模型，失败则用内置词典
│   ├── giphy.py          # Giphy 请求
│   ├── download.py       # 下载代理的域名白名单
│   └── sources/          # 图源插件：Giphy、Reddit、4chan，以及 X / 微博占位
├── static/               # 中文单页前端
├── tests/                # 不依赖真实 key 的单元测试和接口测试
├── screenshots/          # README 用截图
├── .env.example          # 配置模板，复制为 .env 再填写
├── requirements.txt
├── run.py                # python run.py 启动
└── README.md
```

技术栈：Python + FastAPI + 原生 HTML/CSS/JS，没有前端构建步骤。
