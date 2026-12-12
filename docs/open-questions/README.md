# 未確定事項（「要確認」）の一覧

`types/` `lib/` `core/` の「要確認」を行単位で集めた（`scripts/open_questions.py` で生成。手で編集しない）。種別ごとにファイル区分で分ける。コード（VASP・ExaCA など）への機械的な振り分けはしない。

合計 333 件。

| 区分 | 件数 |
|---|---|
| [dft](dft.md) | 19 |
| [md](md.md) | 26 |
| [dem](dem.md) | 41 |
| [fem](fem.md) | 40 |
| [cfd](cfd.md) | 53 |
| [phasefield](phasefield.md) | 80 |
| [ca](ca.md) | 58 |
| [shared](shared.md) | 16 |
| 合計 | 333 |

## 運用

- 実ファイル・実 version で確認できたら、該当箇所の「要確認」を外し、`uv run python scripts/open_questions.py` で再生成する。
- 「要確認」を増減したときも同様に再生成する。CI（テスト）が docs との同期を検査する（`--check`）。
