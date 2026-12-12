# 温度データ準備チェックリスト（外部熱解析 → ExaCA。形式は ExaCA 2.1.0 の FromFile）

詳細は `references/lib/thermal-coupling.md`。記録は `thermal_transfer.json`（`ca_thermal.py convert --record` が measured を書く）。

- [ ] 上流 exp/job を `design.depends_on` と `source.depends_on_exp` に、成果物の path・sha256（`ca_thermal.py sha256 FILE`）を `source` に記録（コピーしない）
- [ ] 液相線・固相線・潜熱・凝固温度範囲が上流熱解析と同じデータ（出典・値）。`system.material` に
- [ ] 熱解析の出力間隔×冷却速度 ≪ 凝固温度範囲（`ca_thermal.py convert --tsol`、`ca.thermal.output_interval`）
- [ ] 液相線を上回ったまま終わる点がない/許容内（`ca.thermal.liquidus_crossing`）
- [ ] 再溶融（複数サイクル）の件数と採用方針（`--cycle first|last`）、基板引き継ぎ方針を `remelt` に記入
- [ ] 座標の原点・向き（走査方向・造形方向との対応）・長さ/時間単位・時間原点を `frame` に記入。ExaCA 2.1.0 の温度ファイル: x,y,z は m、tm・tl は s（公式 examples/README.md）、cr は K/s（cr の単位のみ公式未記載・推定）
- [ ] 空間・時間の補間法、熱メッシュ/CA セル比を `interpolation` と design.notes に記入
- [ ] 領域の切り出し範囲（`crop`）と、CA 領域が温度データの座標範囲に含まれる（`ca_thermal.py check --bbox`）
- [ ] tm<tl、cr>0、有限（`ca_thermal.py check`）。ヘッダ行 `x,y,z,tm,tl,cr`（2.1.0 は大文字小文字・空白を無視、先頭 6 列のみ使用、tl は ts、cr は r でも可）、ASCII はカンマ区切り。ファイル名に `.catemp` を含むとバイナリ扱いになるので CSV に付けない。層ごとの分割は `TemperatureFiles`（層数より短ければ繰り返し）
- [ ] G・R・冷却速度の算出位置が液相線等温面（`references/lib/thermal-coupling.md` §4）
- [ ] 熱入力（吸収率等）・熱格子の感度を design/analyze で扱う計画がある
