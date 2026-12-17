# Ameblo 自動翻譯推播

Lienel 部落格（ameblo.jp/lienel）有新文章時，用 Gemini 翻成繁體中文並推播到 Discord。

台灣時間 20:00～24:00 每 1 分鐘檢查一次，其他時段每 20 分鐘檢查一次
Secrets：GEMINI_API_KEY、DISCORD_WEBHOOK_URL
翻譯用詞：修改 translate.py 裡的 PROMPT
手動執行：gh workflow run translate.yml

## 其他

- 換成別的 Ameblo 部落格：改 workflow 裡的 `BLOG_ID`。
- 換 Gemini 模型：在 workflow 的 env 加 `GEMINI_MODEL`。
- 翻譯用詞（人名、固定譯法）可改 `translate.py` 裡的 `PROMPT`。
- 盯場間隔可改 workflow 裡的 `WATCH_INTERVAL`（秒）。
- Public repo 若 60 天沒有任何 commit，GitHub 會自動停用排程；有新文章時會自動 commit，通常不會發生。
