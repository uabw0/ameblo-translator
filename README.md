# Ameblo 自動翻譯推播

平時每 20 分鐘、台灣時間 20:00～24:00 每 1 分鐘檢查 https://ameblo.jp/lienel 的 RSS，有新文章就用 Gemini 翻成繁體中文，推播到 Discord 或 Telegram。

## 設定步驟

1. 在 GitHub 建一個新 repo，**請選 Public**（Private repo 每月只有 2000 分鐘免費額度，盯場模式一天就要約 4 小時，會超過；API key 存在 Secrets 裡，公開 repo 也看不到），把這個資料夾的檔案全部上傳（包含 `.github/workflows/translate.yml`）。
2. 到 https://aistudio.google.com/apikey 取得 Gemini API key。
3. 準備推播管道（擇一或兩個都設）：
   - **Discord**：伺服器設定 → 整合 → Webhook → 新增 → 複製 Webhook 網址。
   - **Telegram**：找 @BotFather 建 bot 拿 token；傳一則訊息給你的 bot，再打開 `https://api.telegram.org/bot<token>/getUpdates` 找到 `chat.id`。
4. repo → Settings → Secrets and variables → Actions → New repository secret，依需要新增：
   - `GEMINI_API_KEY`
   - `DISCORD_WEBHOOK_URL`
   - `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID`
5. Actions 頁面 → 「Ameblo 自動翻譯」→ Run workflow。第一次會翻最新一篇當測試，之後只推新文章。

## 其他

- 換成別的 Ameblo 部落格：改 workflow 裡的 `BLOG_ID`。
- 換 Gemini 模型：在 workflow 的 env 加 `GEMINI_MODEL`。
- 翻譯用詞（人名、固定譯法）可改 `translate.py` 裡的 `PROMPT`。
- 盯場間隔可改 workflow 裡的 `WATCH_INTERVAL`（秒）。
- Public repo 若 60 天沒有任何 commit，GitHub 會自動停用排程；有新文章時會自動 commit，通常不會發生。
