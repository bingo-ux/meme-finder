# 梗图助手

根据心情或场景的一句话，找出对味的互联网梗图（GIF）。

支持中文和英文描述。会先把你的话转成适合检索的关键词，再去 [Giphy](https://giphy.com) 搜图，结果以网格展示，可以复制图片、复制链接或下载。

![首页截图](screenshots/home.png)

![搜索结果截图](screenshots/results.png)

## 它怎么找图？

1. **关键词**：如果你在 `.env` 里配置了大模型（OpenAI 兼容接口，比如 DeepSeek），会先让模型把「周一上班，生无可恋」这类句子转成更适合搜图的中英文梗词。
2. **没有配置大模型，或模型调用失败时**：自动改用内置中英词典和规则，仍然可以搜索，只是关键词可能没有模型那么贴。
3. **搜图**：用这些关键词查询 Giphy，合并去重后展示。

> 图片来自 Giphy，页面含有 Powered by GIPHY 标识。请遵守 [Giphy 服务条款](https://support.giphy.com/hc/en-us/articles/360058019674-GIPHY-User-Terms-of-Service)。本工具只做检索展示，不会把图片存成自己的图库。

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

# 配置密钥（至少要有 Giphy key 才能出图）
cp .env.example .env
# 用编辑器打开 .env，填上 GIPHY_API_KEY。大模型相关项可选。

# 启动
python run.py
```

浏览器打开 [http://127.0.0.1:8000](http://127.0.0.1:8000) 即可。改完 `.env` 后需要重启一次服务。

运行测试（不需要真实 key）：

```bash
pytest -q
```

## 需要哪些 API Key？

### 1. Giphy（搜图，必填）

- 免费：注册后即可创建 **beta key**，每小时约 100 次调用，自己用完全够。
- 申请步骤：
  1. 打开 [https://developers.giphy.com/dashboard/](https://developers.giphy.com/dashboard/)，用邮箱注册并登录。
  2. 点击 **Create an API Key**，类型选 **API**（不要选 SDK）。
  3. 填写一个应用名，例如「梗图助手」，创建后复制 key。
  4. 粘贴到 `.env` 的 `GIPHY_API_KEY=` 后面。

### 2. 大模型（关键词增强，可选）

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
├── app/                # FastAPI 后端：关键词、Giphy 搜索、下载代理
├── static/             # 中文单页前端
├── tests/              # 不依赖真实 key 的单元测试和接口测试
├── screenshots/        # README 用截图
├── .env.example        # 配置模板，复制为 .env 再填写
├── requirements.txt
├── run.py              # python run.py 启动
└── README.md
```

技术栈：Python + FastAPI + 原生 HTML/CSS/JS，没有前端构建步骤。
