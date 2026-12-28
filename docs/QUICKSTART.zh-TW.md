# 快速上手（約 5 分鐘）

[English Quick Start](QUICKSTART.md) · [回到繁中 README](../README.zh-TW.md) · [架構說明](ARCHITECTURE.md)

以下全部**離線**執行，只需要 Python 3.10+ 與標準函式庫。本頁每個指令與輸出，都在內附的 `examples/sample-workspace/`（v1.7.0）實際跑過。

## 0. 取得程式碼

```bash
git clone https://github.com/Arthur0858/solo-ai-ops-kit.git
cd solo-ai-ops-kit
python3 -m solo_ai_ops --version
```

想用 `solo-ai-ops` 這個短指令，可以選擇執行 `pip install -e .`；不安裝也完全沒關係，`python3 -m solo_ai_ops` 用法相同。

## 1. 先用範例工作區看效果（5 秒）

```bash
python3 -m solo_ai_ops demo --html demo-report.html
```

預期結果：得到 **30/100（D 級）** 的報告，列出 5 個依優先順序排列的止血動作，並產生單檔 `demo-report.html`，用任何瀏覽器都能打開。

## 2. 檢查你自己的工作區

```bash
python3 -m solo_ai_ops doctor \
  --crontab ./crontab.txt \
  --prompts ./prompts/ \
  --logs ./logs/ \
  --html report.html
```

也可以讓它自己找檔案：

```bash
python3 -m solo_ai_ops doctor --auto --root .
python3 -m solo_ai_ops doctor --repo .          # 遞迴掃描整個 repo，列出 ROI 最高的 3 個修正
```

加上 `--json` 可存成機器可讀的快照（第 4 步會用到）；加上 `--fail-under 70` 可在分數低於 70 時讓 CI 失敗（結束碼 `11`）。

## 3. 修正，但不碰原始檔

`fix` 不會覆寫來源檔，除非你把 `--out` 明確指向同一個檔案。

```bash
# 提示詞：移除重複段落、裝飾分隔線與多餘空行
python3 -m solo_ai_ops fix --prompt examples/sample-workspace/prompts/daily-digest.md \
  --out daily-digest.clean.md --diff

# crontab：錯開撞在同一分鐘的排程，並替 AI 任務加上 change_gate
python3 -m solo_ai_ops fix --crontab examples/sample-workspace/crontab.txt \
  --out crontab.fixed.txt
```

在範例檔上的實測結果：

| 檔案 | 修正前 | 修正後 |
| --- | --- | --- |
| `prompts/daily-digest.md` | 406 字元、約 89 tokens、雜訊 8（高） | 292 字元、約 64 tokens、雜訊 0（低），縮小 28.1% |
| `crontab.txt` | 7 天內 175 個撞期分鐘、尖峰同時 4 個任務 | 0 個撞期分鐘、錯開 5 個任務、4 個 AI 任務加上閘門 |

用 `crontab` 安裝 `crontab.fixed.txt` 之前，請先檢查裡面的路徑與 `./inputs`。

## 4. 證明真的變好（前後對比）

```bash
W=examples/sample-workspace
python3 -m solo_ai_ops doctor --crontab $W/crontab.txt --prompts $W/prompts --logs $W/logs --json > before.json

mkdir -p after/prompts
cp $W/prompts/social-reply.md after/prompts/
cp daily-digest.clean.md after/prompts/daily-digest.md

python3 -m solo_ai_ops doctor --crontab $W/crontab.txt --prompts after/prompts --logs $W/logs --json > after.json
python3 -m solo_ai_ops doctor --compare before.json after.json
```

只清理了那一份吵雜提示詞時的實測結果：

```text
Health Score: 30/100 (D) -> 43/100 (D) [+13 pts]
Prompts:      est_tokens(mid) 136 -> 111 (saved 25) | high_noise 1 -> 0
Resolved risks (2):
  - [RESOLVED] [prompt] 1 prompt file(s) flagged as high noise.
  - [RESOLVED] [prompt] 1 repeated prompt paragraph(s) across scanned files.
```

接著套用第 3 步的 crontab 修正再比一次，就能看到排程相關的扣分消失。

## 5. 讓成果維持下去

- 可直接複製的做法：[`recipes/`](../recipes/README.md)（crontab 變更閘門、執行前提示詞檢查、每週 log 瘦身、CI doctor 閘門）。
- GitHub Action 與 pre-commit 片段：見 [README](../README.zh-TW.md)。
- 各模組怎麼串起來：[架構說明](ARCHITECTURE.md)。

## 不想裝東西？用免費網頁工具

同樣的檢查也有小步造物的免費網頁版，全部在瀏覽器本機運算：

- [提示詞與工作流訊噪比（SNR）診斷器](https://xiaobu-studio.pages.dev/tools/snr-prompt-audit/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_docs)
- [全部免費工具](https://xiaobu-studio.pages.dev/tools/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_docs)
- [免費 10 題省額度自檢清單](https://xiaobu-studio.pages.dev/free-checklist/?utm_source=github&utm_medium=solo_ai_ops_kit&utm_campaign=oss_docs)
