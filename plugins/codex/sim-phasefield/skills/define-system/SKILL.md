---
name: define-system
description: Phase Field（フェーズフィールド法）シミュレーションの対象系（system: 材料・モデル・パラメータ・実行環境）を、物性値 CSV の verified 行から採用値を選んで確定し、出典（行 ID）と仮定を metadata.yaml に記録する。system を書く/直すとき、パラメータの出典を整理するときに使う。
---

# define-system（system）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/properties.md`, `../../references/core/conventions.md`, `../../references/core/units.md`
- `../../references/type/plan.md`, `../../references/type/schema.json`
- `<workspace>/properties/<system>.csv`, `<workspace>/environment.yaml`（version・バックエンド）

## 手順
0. `system.properties_required: false` なら 1・3 を省き（物性の追跡は n/a）、2・5 から進める。
1. **採用値の選択**: CSV の `verified` 行から採用値を選ぶ。同じ property_name に複数行ある場合は採用理由を判断ログに書き、行間の差は不確かさの候補として記録する。`candidate` / `rejected` は使わない。
2. **system を埋める**: `system` を `../../references/type/schema.json` に沿って埋める（version・バックエンドは `environment.yaml` から。`code.name` と `code.version` は必須、未確認は `"unknown"`）。
3. **出典と仮定の記録**:
   - `system.properties_file`: CSV のパス（ワークスペース相対）。
   - `system.property_refs`: `{パラメータ名: 行 id}`。
   - `system.assumptions`: `{パラメータ名: 理由}`（CSV に無く仮定した値）。
4. **ユーザー確認**: 採用値・複数候補からの選択・仮定を 1 回にまとめて提示し、承認を得る（`conventions.md`「ユーザーへの確認」）。判断ログに追記。
5. `simwb.py validate`（schema 適合、`properties_file` の実在）と `uv run python ../../scripts/simprops.py check <exp_dir>`（物性の追跡）。FAIL なら CSV または参照を直してから先へ（candidate・存在しない id・理由なしの assumptions を検出する）。
6. **完了**: `phase: design` に更新し `design-conditions` へ。物性が足りなければ `collect-properties` に戻る。

## ゲート（system → design）
- [ ] system が schema に適合
- [ ] 物性パラメータが全て `property_refs`（verified の行 id）か `assumptions`（理由付き）に載っている（`properties_required: false` なら理由がある）
- [ ] `simprops.py check` が PASS
- [ ] 複数候補から選んだ理由を判断ログに記録した
- [ ] `validate` が通る
（design ゲートの `core.system.property_traced` も同じ検査。ここで先に通す）
