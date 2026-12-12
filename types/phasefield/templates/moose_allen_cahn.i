# Allen-Cahn 最小構成（MOOSE phase_field モジュール）: 円粒子の曲率駆動収縮（V5/V6 用）
# dη/dt = -L (dF/dη - κ ∇²η),  F = m η²(1-η)² （dw01）
# 換算: python3 scripts/pf_params.py --sigma <σ> --width <W> --width-def tanh --dx <dx> --L <L>
#   例 σ=1, W(tanh)=1 -> kappa=3, mbar=6。10-90 幅 = 2.197、dx=0.25 で約 8.8 点
# 解析解 (2D 円): R(t)² = R0² - 2 L κ t （3D 球は 4 L κ t）。ただし熱力学的な厚い界面補正は O(W²/R)
# 名称は MOOSE 2023 年末以降（expression / coupled_variables / property_name）。古い version は function / args / f_name（要確認）

L = 1
kappa_val = 3
mbar = 6
R0 = 10

[Mesh]
  type = GeneratedMesh
  dim = 2
  nx = 160
  ny = 160
  xmax = 40
  ymax = 40
[]

[Variables]
  [eta]
  []
[]

[ICs]
  [circle]
    type = SmoothCircleIC
    variable = eta
    x1 = 20
    y1 = 20
    radius = ${R0}
    invalue = 1
    outvalue = 0
    int_width = 2.2   # 定義（tanh の係数との関係）は要確認 -> 初期後に pf_fit.py profile で実測幅を確認
  []
[]

[Kernels]
  [dt]
    type = TimeDerivative
    variable = eta
  []
  [ac_bulk]
    type = AllenCahn
    variable = eta
    f_name = F
    mob_name = L
  []
  [ac_int]
    type = ACInterface
    variable = eta
    kappa_name = kappa
    mob_name = L
  []
[]

[Materials]
  [consts]
    type = GenericConstantMaterial
    prop_names = 'L kappa'
    prop_values = '${L} ${kappa_val}'
  []
  [free_energy]
    type = DerivativeParsedMaterial
    property_name = F
    coupled_variables = 'eta'
    expression = '${mbar}*eta^2*(1-eta)^2'
    derivative_order = 2
  []
[]

[AuxVariables]
  [F_density]
    family = MONOMIAL
    order = CONSTANT
  []
[]

[AuxKernels]
  [F_density]
    type = TotalFreeEnergy      # f_loc + κ/2|∇η|²（要確認: version により引数名が異なる）
    variable = F_density
    f_name = F
    kappa_names = 'kappa'
    interfacial_vars = 'eta'
  []
[]

[Postprocessors]
  [total_F]
    type = ElementIntegralVariablePostprocessor
    variable = F_density
  []
  [area_eta]            # 円の面積 ≈ ∫η dA。R = sqrt(area_eta/π)（pf_fit.py coarsen --area-col area_eta）
    type = ElementIntegralVariablePostprocessor
    variable = eta
  []
  [eta_min]
    type = ElementExtremeValue
    variable = eta
    value_type = min
  []
  [eta_max]
    type = ElementExtremeValue
    variable = eta
    value_type = max
  []
[]

[Executioner]
  type = Transient
  solve_type = NEWTON
  scheme = bdf2
  dt = 0.1               # V2 時間刻み収束: 0.1 / 0.05 / 0.025
  end_time = 50
  nl_rel_tol = 1e-8
  nl_abs_tol = 1e-10
  petsc_options_iname = '-pc_type -sub_pc_type'
  petsc_options_value = 'asm lu'
[]

[Outputs]
  csv = true             # <入力名>_out.csv: time,total_F,area_eta,eta_min,eta_max
  exodus = true
  checkpoint = true      # 再開: --recover（run extend）
  print_linear_residuals = false
[]
