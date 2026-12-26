<p align="center">
  <img src="assets/banner.svg" alt="Solo AI Ops Kit — 給一人 AI 開發者的零依賴防呆預檢與離線健康報告工具包" width="100%">
</p>

<p align="center">
  <strong>給一人 AI 創業者的零依賴 Poka-Yoke（防呆）預檢、排程防護與日系離線靜態 HTML 健康報告工具包。</strong>
</p>

<p align="center">
  <a href="README.md">English README</a> ·
  <a href="https://xiaobu-studio.pages.dev/tools/">小步造物免費線上工具</a> ·
  <a href="https://xiaobu-studio.pages.dev/free-checklist/">免費自動化防呆檢核表</a> ·
  <a href="recipes/README.md">即抄即用實戰食譜</a> ·
  <a href="AWESOME_SOLO_AI_OPS.md">精選資源清單</a>
</p>

---

## 為什麼做這個工具包？

GitHub 上多數高星 LLM 維運工具都聚焦在「**花錢中**」或「**花錢後**」：需要常駐 Proxy 閘道、Docker、PostgreSQL/Redis、或是下載 PyTorch 模型權重。

但對自己一個人顧一台筆電或小台 VPS 的創業者來說，額度其實常常在呼叫 API **之前** 就被這四種日常漏洞燒掉了：

1. **排程空轉**：資料根本沒更新，每小時的 AI 腳本照樣醒來燒 token。
2. **排程撞分鐘**：好幾個工作都擠在整點 `:00` 一起啟動，直接撞上 API 速率限制（`429`）。
3. **提示詞雜訊**：長期修改留下重複段落、複製貼上的規則與裝飾分隔線，每次呼叫都在多付錢。
4. **日誌噪訊**：大量重複的 heartbeat 或重試警告把真正該修的錯誤淹沒。

**Solo AI Ops Kit** 專注在「**事前防呆止血**」：只要 Python 3.10+ 標準庫、100% 離線運作，幾秒內就把問題抓出來。

- **零外部依賴**：不用裝 Docker、不用連資料庫；同時提供零依賴 `pyproject.toml`（支援 `pipx` / `uvx` / `pip install -e .`）。
- **100% 離線與隱私**：你的 crontab、提示詞與日誌全程留在自己電腦裡，絕不外傳。
- **一指令全檢＋日系離線 HTML 報告**：`solo-ai-ops doctor --html report.html` 算出透明可解釋的 0–100 防呆健康分數，並產出米白（`#f8f6f1`）＋森綠（`#3d6b5e`）單檔互動 HTML 報告（零外部 CDN、零追蹤）。
- **100% 向後相容**：可用統一命令 `solo-ai-ops`、免安裝 `python3 -m solo_ai_ops`，或直接單獨呼叫 `tools/*.py`。

---

## 5 秒無痛體驗（不用自己準備任何檔案）

Clone 下來直接跑內建的模擬一人創業者工作區：

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit
python3 -m solo_ai_ops demo --html demo-report.html
```

實際終端輸出：

```text
=== Solo AI Ops Doctor (Poka-Yoke Health Audit) ===
Score : 30/100  Grade D  [#######-----------------]
Status: High bleed risk — apply stop-bleeding guards before scaling
Scope : cron, prompts, logs

[CRON]   jobs=5 | starts=861 (7d) | collision_mins=175 (max 4/min) | ungated_ai=4
[PROMPT] files=2 | est_tokens=101-171 | high_noise=1 | dup_paragraphs=1
[LOGS]   files=1 | content_lines=13 | repetition=92.3% | repeated_warnings=1

Score deductions:
  -22 pts [cron  ] 175 collision minute(s) detected (up to 4 jobs in the same minute).
  -14 pts [cron  ] 4 likely AI/automation cron job(s) run without a change_gate or flock guard.
  - 8 pts [prompt] 1 prompt file(s) flagged as high noise.
  - 5 pts [prompt] 1 repeated prompt paragraph(s) across scanned files.
  -15 pts [log   ] Log repetition ratio is 92.3% (>= 70%), indicating noisy loops or chatty heartbeats.
  - 6 pts [log   ] 1 repeated warning/error template(s); top pattern fired 5x.

Stop-bleeding actions (priority order):
  1. [HIGH  ][cron] Stagger 175 colliding cron minute(s) (peak 4 concurrent jobs)
     -> Move jobs off :00/:30 to prime-offset minutes (e.g. :07, :19, :37) to avoid API rate-limit spikes and CPU contention.
     $ solo-ai-ops cron examples/sample-workspace/crontab.txt --days 7
  2. [HIGH  ][cron] Wrap 4 ungated AI job(s) with change_gate
     -> Example ungated job: `/usr/local/bin/python3 /srv/bots/daily_ai_digest.py`. Skipping unchanged inputs stops idle token burn.
     $ solo-ai-ops gate --state ~/.cache/job.state.json ./inputs/ && ./your-ai-job.sh
  3. [HIGH  ][log] Rate-limit repetitive log spam (92.3% repeated lines)
     -> Collapse heartbeat messages or deduplicate identical retry lines so real incidents stay visible.
     $ solo-ai-ops logs examples/sample-workspace/logs/agent-worker.log --top 10
  4. [HIGH  ][log] Stop repeated warning/error burst (5x occurrences)
     -> Top template: <ts> WARN provider=openai status=<n> retry_after_sec=<n> req_id=<n>
     $ solo-ai-ops logs examples/sample-workspace/logs/agent-worker.log --top 5
  5. [HIGH  ][prompt] Trim high-noise prompt(s), starting with daily-digest.md (8 noise pts)
     -> Remove repeated paragraphs; one copy carries the same instruction. Collapse runs of blank lines to a single blank line.
     $ solo-ai-ops prompt examples/sample-workspace/prompts/daily-digest.md

Demo HTML report written to: demo-report.html
```

直接用瀏覽器打開 `demo-report.html`（斷網也能開），就能按分類篩選止血建議、查看 24 小時排程負載長條圖，並一鍵複製修復指令。

---

## 安裝與使用方式

| 方式 | 指令 |
| --- | --- |
| 免安裝直接跑 | `python3 -m solo_ai_ops doctor --crontab ./crontab.txt --prompts ./prompts/ --logs ./logs/ --html report.html` |
| 安裝統一 CLI（`solo-ai-ops`） | `pip install -e .` 接著跑 `solo-ai-ops --help` |
| 單檔獨立呼叫（維持 v1.0 相容） | `python3 tools/change_gate.py`、`tools/cron_collision_audit.py`、`tools/prompt_audit_cli.py`、`tools/log_noise_summary.py` |

---

## 子命令與工具總覽

| 子命令 | 對應檔案 | 功能說明 |
| --- | --- | --- |
| `solo-ai-ops doctor` | `solo_ai_ops/doctor.py` | 一次掃描 crontab、提示詞與日誌；輸出 0–100 防呆分數、`--json`、`--html` 日系單檔報告，並支援 `--fail-under` CI 門檻（未達標結束碼 `11`）。 |
| `solo-ai-ops demo` | `solo_ai_ops/demo.py` | 5 秒試跑內建範例工作區，立刻體驗終端與 HTML 報表。 |
| `solo-ai-ops gate` | [`tools/change_gate.py`](tools/change_gate.py) | 計算檔案、資料夾、標準輸入或指令輸出雜湊，內容沒變就回傳結束碼 `10` 跳過本次 AI 執行。 |
| `solo-ai-ops cron` | [`tools/cron_collision_audit.py`](tools/cron_collision_audit.py) | 解析 5 欄 crontab，找出撞分鐘與異常擁擠的整點時段。 |
| `solo-ai-ops prompt` | [`tools/prompt_audit_cli.py`](tools/prompt_audit_cli.py) | 找出重複段落／行、空行堆疊、裝飾線與 token 區間估算。 |
| `solo-ai-ops logs` | [`tools/log_noise_summary.py`](tools/log_noise_summary.py) | 把時間戳與數字正規化後歸類重複日誌與連續警告風暴。 |

---

## 誠實的架構取捨對照

我們不打算取代企業級 LLM Gateway 或分散式排程系統，而是補齊一人創業者最缺的「**輕量事前防呆**」：

| 面向 | 常見重型 Proxy / 雲端監控方案 | Solo AI Ops Kit（本專案） |
| --- | --- | --- |
| **介入時機** | 呼叫中代理 / 事後告警 | **事前防呆（Poka-Yoke）**，在額度花掉前止血 |
| **基礎設施** | Docker、資料庫、Web 後台或付費 SaaS | **零基礎設施** — 只要 Python 3.10+ 標準庫 |
| **資料隱私** | 提示詞與日誌經過代理或雲端服務 | **100% 本機離線**，零網路連線 |
| **提示詞檢查** | 呼叫模型評測或下載 PyTorch 壓縮模型 | **確定性靜態規則**，毫秒級完成 |
| **最適合** | 多人團隊正式環境與企業計費 | **一人創業者、獨立開發者、本機排程與 Agent 維運** |

---

## 即抄即用實戰食譜

完整範本請見 [`recipes/README.md`](recipes/README.md)：
- [01 — 排程加裝 `change_gate` 防空轉](recipes/01-crontab-change-gate.md)
- [02 — 執行前自動攔截高雜訊提示詞](recipes/02-pre-run-prompt-audit.md)
- [03 — 每週自動產出日誌瘦身摘要](recipes/03-weekly-log-diet.md)
- [04 — 本機／GitHub Actions 發版前 `doctor` 品質閘門](recipes/04-pre-deploy-doctor-ci.md)

---

## 延伸閱讀與小步造物免費工具

- **免安裝網頁版免費工具**：[小步造物免費工具頁](https://xiaobu-studio.pages.dev/tools/)
- **免費防呆檢核表**：[一人 AI 自動化免費檢核表](https://xiaobu-studio.pages.dev/free-checklist/)
- **精選開源資源清單**：[`AWESOME_SOLO_AI_OPS.md`](AWESOME_SOLO_AI_OPS.md)

## 測試與貢獻

```bash
python3 -m unittest discover -s tests -v
```

歡迎提 Issue 或 PR，請見 [`CONTRIBUTING.md`](CONTRIBUTING.md)。本專案採 [MIT 授權](LICENSE)。


## GitHub Action 與 pre-commit 三行自動導入（v1.3.0 新增）

不用再靠記憶手動跑檢查，直接嵌進每一次 commit 與 PR 流程：

```yaml
# .github/workflows/solo-ai-ops.yml（也可用 solo-ai-ops init --all --write 一鍵生成）
- uses: Arthur0858/solo-ai-ops-kit@v1.3.0
  with:
    root: "."
    fail-under: "70"
    write-summary: "true"
```

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/Arthur0858/solo-ai-ops-kit
    rev: v1.3.0
    hooks:
      - id: solo-ai-ops-prompt-audit
      - id: solo-ai-ops-cron-audit
```

想直接產出可貼入 `$GITHUB_STEP_SUMMARY` 或 PR 的精簡 Markdown 健康卡？執行 `solo-ai-ops doctor --auto --format github-summary` 即可。
