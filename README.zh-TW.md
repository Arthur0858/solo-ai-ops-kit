<p align="center">
  <img src="assets/banner.svg" alt="Solo AI Ops Kit — 一人公司零依賴防呆前檢工具包" width="100%">
</p>

<p align="center">
  <strong>專為一人公司與獨立開發者打造的零依賴防呆（Poka-Yoke）前檢、Cron 閘門與離線日系 HTML 健檢報告工具包。</strong>
</p>

<p align="center">
  <a href="README.md">English README</a> ·
  <a href="https://xiaobu-studio.pages.dev/tools/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme">小步造物免費線上工具</a> ·
  <a href="https://xiaobu-studio.pages.dev/free-checklist/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme">免費一人公司 AI 前檢清單</a> ·
  <a href="docs/QUICKSTART.zh-TW.md">快速上手教學（5 分鐘，附實測輸出）</a> ·
  <a href="docs/ARCHITECTURE.md">架構圖</a> ·
  <a href="recipes/README.md">即抄即用食譜</a> ·
  <a href="AWESOME_SOLO_AI_OPS.md">精選資源清單</a>
</p>

---

## 為什麼做這個工具包？

市面上的 LLM 監控多半在**花完額度之後**才告警，還得架 Docker、資料庫或外部代理。但對單機或小 VPS 上的一人團隊來說，額度其實是在**呼叫 API 之前**就漏光的：輸入沒變卻每小時空轉、排程全擠在整點 `:00` 撞出 `429` 限流、提示詞貼滿重複規則、以及心跳日誌把真正報錯淹沒。

**Solo AI Ops Kit** 只靠 **Python 3.10+ 標準函式庫**就能在幾秒內 **100% 離線**抓出這四類漏水，輸出 0–100 防呆健康分數與單檔和紙風（`#f8f6f1`）× 森林綠（`#3d6b5e`）離線 HTML 報告（免 `pip install`，另附 `pyproject.toml`）。

---

## 5 秒體驗與執行方式

> 第一次使用？照著[快速上手教學](docs/QUICKSTART.zh-TW.md)一步步做（體驗 → 檢查 → 不破壞原檔的修正 → 前後對比），或先看[架構圖](docs/ARCHITECTURE.md)。

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit
python3 -m solo_ai_ops demo --html demo-report.html
```

<details>
<summary>展開範例終端機輸出（30/100 分 → 5 項優先止血動作）</summary>

```text
=== Solo AI Ops Doctor (Poka-Yoke Health Audit) ===
Score : 30/100  Grade D  [#######-----------------]
Status: High bleed risk — apply stop-bleeding guards before scaling
Scope : cron, prompts, logs

[CRON]   jobs=5 | starts=861 (7d) | collision_mins=175 (max 4/min) | ungated_ai=4
[PROMPT] files=2 | est_tokens=101-171 | high_noise=1 | dup_paragraphs=1
[LOGS]   files=1 | content_lines=13 | repetition=92.3% | repeated_warnings=1

Stop-bleeding actions (priority order):
  1. [HIGH][cron]   Stagger 175 colliding cron minute(s) (peak 4 concurrent jobs)
  2. [HIGH][cron]   Wrap 4 ungated AI job(s) with change_gate
  3. [HIGH][log]    Rate-limit repetitive log spam (92.3% repeated lines)
  4. [HIGH][log]    Stop repeated warning/error burst (5x occurrences)
  5. [HIGH][prompt] Trim high-noise prompt(s), starting with daily-digest.md (8 noise pts)

Demo HTML report written to: demo-report.html
```

</details>

| 執行方式 | 指令 |
| --- | --- |
| 免安裝直接跑 | `python3 -m solo_ai_ops doctor --crontab ./crontab.txt --prompts ./prompts/ --logs ./logs/ --html report.html` |
| 安裝本機 CLI | `pip install -e .` 後執行 `solo-ai-ops --help` |
| 單檔獨立腳本 | `python3 tools/{change_gate,cron_collision_audit,prompt_audit_cli,log_noise_summary}.py` |

---

## 子命令與工具總覽

| 子命令 | 對應單檔腳本 | 功能 |
| --- | --- | --- |
| `solo-ai-ops doctor` | `solo_ai_ops/doctor.py` | 整合排程、提示詞與日誌防呆健檢；輸出 0–100 分、`--json`、`--html`、`--format github-summary` 與 `--fail-under` CI 閘門（退出碼 `11`）。 |
| `solo-ai-ops demo` | `solo_ai_ops/demo.py` | 5 秒跑完內建範例工作區健檢。 |
| `solo-ai-ops gate` | [`tools/change_gate.py`](tools/change_gate.py) | 對檔案、目錄、stdin 或指令輸出做雜湊比對；無變動回傳 `10` 直接略過。 |
| `solo-ai-ops cron` | [`tools/cron_collision_audit.py`](tools/cron_collision_audit.py) | 解析標準 5 欄 crontab，抓出同分鐘撞車與高壓整點。 |
| `solo-ai-ops prompt` | [`tools/prompt_audit_cli.py`](tools/prompt_audit_cli.py) | 偵測重複段落／行、連續空行與裝飾分隔線，估算 token 區間。 |
| `solo-ai-ops logs` | [`tools/log_noise_summary.py`](tools/log_noise_summary.py) | 正規化時間戳、ID 與數字，歸併重複心跳與連續報錯風暴。 |

---

## GitHub Action 與 pre-commit 三行導入（v1.7.0）

```yaml
# .github/workflows/solo-ai-ops.yml（也可用 solo-ai-ops init --all --write 一鍵生成）
- uses: Arthur0858/solo-ai-ops-kit@v1.7.0
  with: { root: ".", fail-under: "70", write-summary: "true" }
```

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/Arthur0858/solo-ai-ops-kit
    rev: v1.7.0
    hooks: [{ id: solo-ai-ops-prompt-audit }, { id: solo-ai-ops-cron-audit }]
```

---

## 誠實的架構取捨對照

| 面向 | 重量級 LLM 閘道 | Solo AI Ops Kit |
| --- | --- | --- |
| **介入時機** | 執行中代理／事後告警 | **執行前防呆（Poka-Yoke）**，在花掉額度前攔截 |
| **基礎設施** | Docker、Redis／資料庫或 SaaS | **無** — 只需 Python 3.10+ 標準函式庫 |
| **資料隱私** | 經由代理或雲端傳輸 | **100% 本機離線**（零網路連線） |
| **提示詞清潔** | LLM 評測或 PyTorch 模型 | **確定性靜態規則**（毫秒級完成） |

---

## 實戰食譜、延伸閱讀與測試

- **即抄即用食譜**（[`recipes/README.md`](recipes/README.md)）：[01 `change_gate` 包裝排程](recipes/01-crontab-change-gate.md) · [02 提示詞前檢閘門](recipes/02-pre-run-prompt-audit.md) · [03 每週日誌瘦身](recipes/03-weekly-log-diet.md) · [04 CI `doctor` 閘門](recipes/04-pre-deploy-doctor-ci.md)
- **小步造物免費工具：** [線上免費工具](https://xiaobu-studio.pages.dev/tools/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme) · [免費前檢清單](https://xiaobu-studio.pages.dev/free-checklist/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_readme) · [`AWESOME_SOLO_AI_OPS.md`](AWESOME_SOLO_AI_OPS.md)
- **測試與貢獻：** `python3 -m unittest discover -s tests -v` · [`CONTRIBUTING.md`](CONTRIBUTING.md) · [MIT 授權條款](LICENSE)
