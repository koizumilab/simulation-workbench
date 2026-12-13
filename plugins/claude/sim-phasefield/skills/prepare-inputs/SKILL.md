---
name: prepare-inputs
description: Phase Field（フェーズフィールド法）シミュレーションの input ファイルと OpenPBS ジョブスクリプト（submit.sh）を、metadata.yaml と job.yaml の設計から job ごとに作成・出力する（input（作成））。input を書く、構造/メッシュ/初期配置を作る、パラメータを反映する、生成スクリプトを作るときに使う。作成後の点検は verify-inputs。
---

# prepare-inputs（input）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/reporting.md`, `../../references/core/conventions.md`, `../../references/core/pbs.md`, `../../references/core/units.md`
- `../../references/type/input.md`, `../../references/type/run.md`
- `../../templates/type/`（input 雛形があれば）

## 手順
0. 作成した input の初期状態（構造・メッシュ・初期配置・境界条件）を png にして `analysis/` に保存し、報告に埋め込む（`reporting.md`）。
1. `design.fixed` と各 job の `params` を読み、`simwb.py validate <exp_dir>` で schema 適合を確認。
2. 各 job の input を job 直下に作る。job 間の差は vary と seed だけ。上流成果物は `design.inputs_from` で参照（コピーしない）。生成は `simwb.py render`（自前で書かない）。
3. `submit.sh` を `../../templates/submit.sh` から作る（`{{...}}` を全て置換）。
4. 各 job を `status: prepared` に。判断ログ（生成方法・雛形からの変更点）を追記し `verify-inputs` へ。
