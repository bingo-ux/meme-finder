"""各图源的默认版块。配置和适配器共用这一份，避免两处抄写后对不上。"""

from __future__ import annotations

# 偏梗图、且整体不算成人向的 subreddit。China_irl 是常见的中文梗图版。
DEFAULT_REDDIT_SUBREDDITS = (
    "memes",
    "dankmemes",
    "me_irl",
    "wholesomememes",
    "AdviceAnimals",
    "MemeEconomy",
    "comedyheaven",
    "China_irl",
)

# 4chan 公开 boards.json 里 ws_board=1，并且主题就是工作安全的图/GIF。
# /wg/（Wallpapers/General）虽然名字像，但官方标记不是 worksafe，不能放进来。
DEFAULT_FOURCHAN_BOARDS = ("wsg", "wsr")
