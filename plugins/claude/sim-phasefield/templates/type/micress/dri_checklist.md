# MICRESS driving file（.dri）記録チェックリスト

基準 .dri は 1 つだけ置き、job は **vary のパラメータ差分だけ**を持つ（job の `params` と `input/` で差し替える箇所。`diff base.dri jobs/<job>/<x>.dri` が vary と seed 以外ゼロであること）。複数 exp で使う熱力学 DB・モビリティ DB・線形化データは**パスとハッシュだけ**を下表に書く（コピーしない）。

**記入ルール**: 「.dri キーワード/節」欄は**使う version の実 .dri・マニュアルで確認して埋める**（空欄 = 未確認。推測で埋めない）。値は単位付き。「根拠」は式・論文・DB・計算（`pf_params.py` 等）。`schema.json` の列は metadata/job.yaml の対応キー。

version: MICRESS ______（実行ファイル ______ / ライセンス ______）　Thermo-Calc/DB version: ______　.dri の sha256: ______

## 1. 格子・領域
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 次元（2D/3D） | | | | `params.dimension` |
| 格子点数 nx, ny, nz | | | | `params.cells` |
| 格子間隔 Δx | | | | `params.dx` |
| 領域サイズ | | | 組織サイズ（アーム間隔等）の数倍以上 | `params.domain_size` |
| 境界条件（相・成分・温度） | | | 周期/対称/ゼロフラックス | |
| 数値界面幅（格子点数） | | | 4 点前後が目安の記述あり（要確認）。V2 で収束を確認 | `params.interface_width_cells` |

## 2. 時間
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 終了条件（時刻/温度/ステップ） | | | | `params.end_time` |
| 時間刻み制御（自動/固定） | | | 自動制御の有無・上下限・係数 | `params.dt`, `params.dt_max` |
| 初期・最小・最大 Δt | | | | |
| 出力間隔（場・表・ログ） | | | 表は密、場は疎 | |
| restart の保存設定 | | | 長時間計算は必須 | |

## 3. 相・成分
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 相の一覧（名前・番号・結晶構造） | | | | `system.model.n_phases` |
| 成分の一覧・初期組成 | | | 単位（wt%/at%/mol 分率）を明記 | `params.composition` |
| 拡散係数（相ごと・温度依存） | | | 出典 | `system.kinetics.diffusion` |
| 初期配置（種結晶・初期相・形状） | | | | |

## 4. 熱力学データ連携
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 連携方式（TQ 直結 / 線形化状態図 / 他） | | | | `system.free_energy.coupling` |
| DB ファイルのパスとハッシュ | | | パスとハッシュで参照 | `system.free_energy.thermodynamic_database`, `database_hash` |
| 線形化: 液相線傾き ml・分配係数 k・基準温度/組成 | | | 状態図計算の出力 | `system.free_energy.linearization_range` |
| 線形化の有効範囲（温度・組成） | | | 計算が範囲内に収まる確認（V1） | |
| 再計算の更新条件（TQ 呼び出し頻度） | | | | |

## 5. 相間相互作用
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 界面エネルギー σ（相対ごと） | | | 文献/実験 | `params.interface_energy` |
| 界面モビリティ（カイネティック係数） | | | 熱力学・拡散から導出か、人工値か | `params.mobility` |
| 異方性（種類・強度・軸） | | | 形式は version で異なる（version 依存）（要確認） | `params.anisotropy_strength` |
| 薄界面補正（反溶質トラッピング等）の有無 | | | 数値界面幅が物理幅より大きい場合 | `system.kinetics.antitrapping` |

## 6. 核生成
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 核生成の方式（種・分布・過冷度） | | | | `params.nucleation_params` |
| 核密度・過冷度分布（平均・標準偏差） | | | 実験 | `params.nucleation_density`, `params.nucleation_undercooling` |
| 乱数 seed | | | job.yaml に記録 | `params.seed` |
| 初期核半径・位置 | | | 臨界半径以上か | |

## 7. 温度場
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 方式（一定 / 勾配+冷却速度 / 外部温度場ファイル） | | | | `system.temperature_field.mode` |
| 初期温度 T0 | | | | `system.temperature_field.t_start` |
| 温度勾配 G（方向・単位） | | | | `params.temperature_gradient` |
| 冷却速度 R / 引き抜き速度 | | | | `params.cooling_rate` |
| 外部温度場ファイル（パス・ハッシュ・形式） | | | パスとハッシュで参照。時間・空間補間の扱い | `system.temperature_field.file` |
| 潜熱の扱い | | | | |

## 8. 出力指定
| 項目 | .dri キーワード/節 | 値 | 根拠 | 対応キー |
|---|---|---|---|---|
| 表形式出力（相分率・温度・時刻） | | | `pf_scheil.py --export-csv` で CSV 化 | |
| 場の出力（相・組成・温度） | | | | |
| 二次アーム間隔等の解析用出力 | | | | |
| ログ詳細度 | | | 時間刻み履歴が出る設定 | |

## 9. 実行環境（submit.sh）
| 項目 | 値 | 備考 |
|---|---|---|
| 実行コマンド | | .dri を引数に渡す形式は version で確認 |
| ncpus / mem / walltime | | 小さい試験で `resources_used` を実測 |
| ライセンス（MICRESS・Thermo-Calc） | | 取得失敗時の挙動・ライセンスサーバ |
| ログのリダイレクト先 | | `pf_check.py` が読む `log.out` |
| 作業ディレクトリ | | `runs/<n>/` |
