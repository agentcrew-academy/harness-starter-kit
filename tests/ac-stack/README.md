# ac-stack 測試

這套測試就是規格。實作時不改測試；覺得某條測試寫錯，停下來回報，不要繞過。

| 層 | 內容 | 指令 | 需要 |
|---|---|---|---|
| 1 | 腳本單元測試（`unit/`） | `tests/ac-stack/run_all.sh unit` | python3、node |
| 2 | `claude plugin validate` 與說明書連結（`test_plugin_validate.py`）；從 zip 安裝、更新、和 repo 來源互換（`test_plugin_zip.py`） | `tests/ac-stack/run_all.sh validate` | claude CLI |
| 3 | 情境測試與對照組（`plugins/ac-stack/evals/`、`evals/run_evals.py`） | `tests/ac-stack/run_all.sh eval` | claude CLI 已登入，會用模型額度 |
| 4 | 乾淨環境端到端（`e2e/`） | `tests/ac-stack/run_all.sh e2e` | Docker |

- 第 1、2 層幾秒跑完，改一步跑一次：`tests/ac-stack/run_all.sh`。
- 第 3 層省額度的跑法：`python3 tests/ac-stack/evals/run_evals.py --runs 1 --only trigger`。正式驗收用預設的 3 次。
- 第 4 層加 `--live` 會用真的 `claude -p` 走一次設定對話，要先自己在 shell 匯出 `CLAUDE_CODE_OAUTH_TOKEN`（`claude setup-token` 產生）。
- zip 的內容由 `unit/test_build_zip.py` 把關（不夾帶測試與 docs）；安裝測試用拋棄式設定資料夾跑真的 `claude plugin` 指令，不碰你自己的設定。
- 第 4 層有四條路，其中 `from_zip` 是「解壓→一行安裝→設定→關掉→移除」。
- `tools/red_check.py` 只在動工前有意義：確認每條測試都是因為「還沒做」而失敗。

每份測試檔第一行的 `SPEC xx` 對到 `docs/plans/ac-stack-spec.md` 的同名條目。
