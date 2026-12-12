---
name: setup-environment
description: {{title}}シミュレーションの実行環境（{{codes}}の実行ファイル・ビルド・module・OpenPBS の資源・ハードウェア）を調査・整備し、environment.yaml に記録する（setup）。初めて使うとき、クラスタや version を変えたとき、GPU の有無を確認したいとき、exp の system や資源を決める前に使う。
---

# setup-environment（setup: exp の外。ワークスペースに 1 つ）

## 読むもの
- `../../references/core/conventions.md`, `../../references/core/pbs.md`
- `../../references/type/setup.md`（種別固有の理想形・チェック項目・ビルド手順。無ければ下の共通項目のみ）

## 手順（step S1–S5）
setup は**スクリプト（`simsetup.py`）が実行**する。skill は plan の提示・承認・apply・記録だけ。変更を伴うサブコマンドは既定が dry-run。
- **S1 既存確認**: `<workspace>/environment.yaml` と `.simwb/hooks/VERSION`（hook の配置済み version）を確認し、あれば内容を提示して変更点だけ聞く。
- **S2 plan 提示**: `uv run python ../../scripts/simsetup.py run --workspace <ws> --platform {{#claude}}claude{{/claude}}{{#codex}}codex{{/codex}} [種別固有 option] --show-scripts`（dry-run）。環境調査（PBS・module・工具・GPU・MPI・ネットワーク。`simenv.py` と種別の `*_env.py`）の結果と、書く予定のファイル（`environment.yaml`、`.simwb/hooks/`、{{#claude}}`.claude/settings.json`{{/claude}}{{#codex}}`.codex/hooks.json`{{/codex}}、`.simwb/setup/*.sh`）の差分・生成するビルド/smoke スクリプトを提示。種別固有の必須 option（ソフトの version など）は**未指定なら exit 2 になる**ので、ユーザーに確認して指定する（推測しない）。**GPU は GPU ノード（`qsub -I` 等）でも実行**。`<要設定>`・`unknown` は `type/setup.md` の手順で個別に調べる。
- **S3 承認**: plan 全体（**hook 設定ファイルの変更を含む**。既存の設定は保持され、`--remove` で戻せる）と、ビルド・smoke の実行可否を 1 回で承認してもらう。権限・容量・ライセンスの要る操作は手順書にとどめる。
- **S4 apply**: `simsetup.py run ... --apply`（ファイルを書くだけ）。ビルド・ジョブ投入は、ユーザーが生成された `.simwb/setup/*.sh` を実行するか、承認のうえ `--apply --execute`。`<要設定>` を埋める。{{#codex}}**Codex は `/hooks` で新規 hook を review・trust する**（プロジェクトの `.codex/` 層も trust されている必要がある。trust するまで hook は実行されない）。{{/codex}}{{#claude}}Claude は `.claude/settings.json` の hook を `/hooks` で確認できる。{{/claude}}
- **S5 記録**: `environment.yaml` を更新（調査結果、型番ごとの `hardware.gpu.memory_gb`（数値、GiB 想定。ガードレールが読む）、version・バックエンド、`hooks`、確認日、smoke test 結果）。分からない項目は `unknown`（推測で埋めない）。smoke test は `type/setup.md` に従い `resources_used` も記録。

## ゲート
`environment.yaml` の `smoke_test.status: passed` と、バックエンド（種別の資源決定に使う値）が確定していること。満たさないまま `design-conditions` で資源・領域サイズを決めない。

## 後続への引き継ぎ
`define-system` は `environment.yaml` から `system` の実行環境項目（version・バックエンド等）を、`design-conditions` は資源の上限を読む。環境が変わったら再実行し、変更した場合は結論に影響し得るので判断ログに残す。
