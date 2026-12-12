# Cahn-Hilliard 最小構成（分割形: c と化学ポテンシャル w）。スピノーダル分解（周期境界・総組成保存）
# ∂c/∂t = ∇·(M ∇ w),  w = dF/dc - κ ∇²c,  F = m c²(1-c)²（dw01, 平衡組成 0 と 1）
# 換算・スピノーダル解析: python3 scripts/pf_params.py --kappa 1 --m 1 --M 1 --c0 0.5 --dx 0.5 --dim 2
#   線形理論: f''(c0)<0 で ω(k)=M k²(|f''|-κk²)、最速波長 λ_max = 2π/sqrt(|f''|/(2κ))
# 名称は MOOSE 2023 年末以降（expression / coupled_variables / property_name）。古い version は function / args / f_name（要確認）

M_val = 1
kappa_val = 1
mbar = 1

[Mesh]
  type = GeneratedMesh
  dim = 2
  nx = 128
  ny = 128
  xmax = 64
  ymax = 64
[]

[Variables]
  [c]
  []
  [w]
  []
[]

[ICs]
  [c_ic]
    type = RandomIC
    variable = c
    min = 0.49
    max = 0.51
    seed = 1             # job.yaml の seed と一致させる。並列数で乱数列が変わりうる（V7 要確認）
  []
[]

[BCs]
  [Periodic]
    [all]
      auto_direction = 'x y'
    []
  []
[]

[Kernels]
  [c_dot]
    type = CoupledTimeDerivative
    variable = w
    v = c
  []
  [w_res]
    type = SplitCHWRes
    variable = w
    mob_name = M
  []
  [c_res]
    type = SplitCHParsed
    variable = c
    f_name = F
    kappa_name = kappa
    w = w
  []
[]

[Materials]
  [consts]
    type = GenericConstantMaterial
    prop_names = 'M kappa'
    prop_values = '${M_val} ${kappa_val}'
  []
  [free_energy]
    type = DerivativeParsedMaterial
    property_name = F
    coupled_variables = 'c'
    expression = '${mbar}*c^2*(1-c)^2'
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
    type = TotalFreeEnergy      # f_loc + κ/2|∇c|²（要確認: version により引数名が異なる）
    variable = F_density
    f_name = F
    kappa_names = 'kappa'
    interfacial_vars = 'c'
  []
[]

[Postprocessors]
  [total_F]
    type = ElementIntegralVariablePostprocessor
    variable = F_density
  []
  [total_c]
    type = ElementIntegralVariablePostprocessor
    variable = c
  []
  [c_min]
    type = ElementExtremeValue
    variable = c
    value_type = min
  []
  [c_max]
    type = ElementExtremeValue
    variable = c
    value_type = max
  []
[]

[Executioner]
  type = Transient
  solve_type = NEWTON
  scheme = bdf2
  dt = 0.05              # 初期の速い過渡に合わせて小さく。適応刻みなら IterationAdaptiveDT（V2 は固定刻みで）
  end_time = 200
  nl_rel_tol = 1e-8
  nl_abs_tol = 1e-10
  petsc_options_iname = '-pc_type -sub_pc_type'
  petsc_options_value = 'asm lu'
[]

[Outputs]
  csv = true             # time,total_F,total_c,c_min,c_max（pf_check.py の既定列名）
  exodus = true
  checkpoint = true
  print_linear_residuals = false
[]
