# Solo AI Ops Kit（一人 AI 維運工具包）

**給一人 AI 開發者的零依賴前置檢查與排程防護工具。**

[English README](README.md)

自己一個人跑 AI 代理或排程腳本時，很多額度和時間其實花在這些地方：沒有新資料卻照樣執行的排程、同一分鐘一起啟動的工作、重複貼了好幾次的提示詞，還有一直重複同一則警告的日誌。Solo AI Ops Kit 提供 4 支小型命令列工具，在花掉額度之前先把這些問題找出來。

- **零依賴**：只需要 Python 3.10 以上的標準庫，不用 `pip install`。
- **離線運作**：工具本身不會連網。
- **預設唯讀**：唯一會寫入的檔案，是 `change_gate.py` 用來記錄上次雜湊的小型狀態檔。
- **方便接腳本**：每支工具都有明確的結束碼，也都支援 `--json` 輸出。

## 4 支工具

| 工具 | 檢查內容 | 常見用途 |
| --- | --- | --- |
| [`tools/change_gate.py`](tools/change_gate.py) | 計算檔案、資料夾、標準輸入或命令輸出的雜湊，和上次執行比對；內容沒變時以結束碼 `10` 結束。 | 輸入沒變時，跳過這一次排程的 AI 執行。 |
| [`tools/cron_collision_audit.py`](tools/cron_collision_audit.py) | 解析標準 5 欄 crontab，找出兩個以上工作在同一分鐘啟動的時間點，以及比平常更忙的整點時段。 | 把互相搶 CPU、速率限制或 API 額度的排程錯開。 |
| [`tools/prompt_audit_cli.py`](tools/prompt_audit_cli.py) | 找出重複段落與重複行、連續空行、行尾空白、重複標點、裝飾分隔線，並估算 token 區間。 | 送出提示詞之前先瘦身。 |
| [`tools/log_noise_summary.py`](tools/log_noise_summary.py) | 把只差在時間戳、數字或 ID 的日誌行歸成同一類，列出重複出現的警告與錯誤。 | 決定哪些日誌訊息可以減少或限流。 |

## 30 秒快速上手

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit

# 1. 輸入沒變就跳過
python3 tools/change_gate.py --key inbox data/inbox.csv
echo "結束碼：$?"     # 0 = 有變動或第一次執行，10 = 沒變動

# 2. 找出同時啟動的 cron 工作
crontab -l | python3 tools/cron_collision_audit.py -

# 3. 檢查提示詞是否重複，並估算大小
python3 tools/prompt_audit_cli.py prompt.txt

# 4. 看哪些日誌行重複最多
python3 tools/log_noise_summary.py app.log --top 10
```

## 流程示意

```mermaid
flowchart LR
    A[Cron／排程觸發] --> B{change_gate.py<br/>輸入有變動嗎？}
    B -- "結束碼 10：沒變動" --> S[跳過這次執行<br/>不花額度]
    B -- "結束碼 0：有變動" --> C[prompt_audit_cli.py<br/>刪掉重複文字]
    C --> D[AI 代理或腳本執行]
    D --> E[日誌]
    E --> F[log_noise_summary.py<br/>找出重複警告]
    G[crontab] --> H[cron_collision_audit.py<br/>同分鐘碰撞<br/>與尖峰時段]
    H --> A
    F -. 降低噪訊 .-> G
```

## 工具細節

### `change_gate.py`

```bash
python3 tools/change_gate.py --key reports reports/        # 整個資料夾
python3 tools/change_gate.py --key feed --stdin < feed.txt    # 標準輸入
python3 tools/change_gate.py --key site -- curl -s https://example.com/feed.xml
python3 tools/change_gate.py --key reports --peek reports/ # 只比對，不記錄
python3 tools/change_gate.py --key reports --reset           # 清除已記錄的雜湊
```

結束碼：`0` 有變動或第一次執行、`10` 沒變動（可用 `--skip-code` 更改）、`2` 錯誤。

放進 cron 的寫法：

```cron
*/30 * * * * cd /path/to/project && (python3 tools/change_gate.py --key inbox --quiet data/inbox.csv; [ $? -eq 0 ] && ./run_agent.sh)
```

說明：

- 每個 `--key` 在狀態檔（預設 `.change-gate.json`）裡各自記錄一份雜湊。
- 比對命令輸出時，命令的結束狀態也算進雜湊，所以命令開始失敗也會被視為有變動。加上 `--include-stderr` 會連 stderr 一起計算。
- 掃描資料夾時會略過 `.git`、`__pycache__`、`.venv` 與 `node_modules`。

### `cron_collision_audit.py`

```bash
python3 tools/cron_collision_audit.py /etc/crontab --days 31
crontab -l | python3 tools/cron_collision_audit.py - --json
crontab -l | python3 tools/cron_collision_audit.py - --fail-on-collision   # 有碰撞時結束碼為 1
```

支援的語法：`*`、清單、範圍、步進（`*/5`、`1-10/2`）、月份與星期名稱（`JAN`、`MON-FRI`），以及 `@daily`、`@hourly`、`@weekly`、`@monthly`、`@yearly` 簡寫。環境變數行、註解與 `@reboot` 會略過。日期與星期的判斷依照 Vixie cron：兩者都有限定時，只要其中一個符合就會執行。

這支工具只看啟動時間，不知道每個工作會跑多久。

### `prompt_audit_cli.py`

```bash
python3 tools/prompt_audit_cli.py prompt.txt --json
cat prompt.txt | python3 tools/prompt_audit_cli.py - --fail-on high   # 噪訊等級為 high 時結束碼為 1
```

token 區間只是粗略估算（中日韓文字和其他字元的權重不同），不是真正的 tokenizer，實際數量會因模型而異。

### `log_noise_summary.py`

```bash
python3 tools/log_noise_summary.py app.log worker.log --top 20
journalctl -u my-service --since today | python3 tools/log_noise_summary.py - --json
```

歸類前會先把 ISO 與 syslog 時間戳、日期、時間、UUID、十六進位 ID、引號內字串和數字換成固定標記。

## 測試

```bash
python3 -m unittest discover -s tests -v
```

CI 會在 Python 3.10、3.11、3.12 上執行同一個指令。

## 相關清單

- [Awesome Solo AI Ops](AWESOME_SOLO_AI_OPS.md)：整理低成本自動化與自架 AI 常用、且已有一定知名度的開源專案。

## 參與貢獻

歡迎回報問題或送出小型 PR，請先看 [CONTRIBUTING.md](CONTRIBUTING.md)。請維持工具只使用標準庫。

## 授權

[MIT](LICENSE) © 2026 Arthur Chan / Xiaobu Studio

---

由台灣的小步造物（[Xiaobu Studio](https://xiaobu-studio.pages.dev/)）製作。
如果比較習慣用網頁操作，同樣的概念也有免費的瀏覽器工具：
[免費工具](https://xiaobu-studio.pages.dev/tools/) · [免費清單](https://xiaobu-studio.pages.dev/free-checklist/)
