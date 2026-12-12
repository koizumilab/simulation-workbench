# MOOSE 線形弾性（準静的）の骨格。ブロック名は version で変わる: 旧 [Modules/TensorMechanics/Master]、新 [Physics/SolidMechanics/QuasiStatic]（使用 version で要確認）。
# 実行: mpirun -np $NCPUS moose-opt -i input.i Mesh/file=mesh_h1.0.msh
[GlobalParams]
  displacements = 'disp_x disp_y'
[]
[Mesh]
  [fmg]
    type = FileMeshGenerator
    file = mesh.msh
  []
[]
[Physics/SolidMechanics/QuasiStatic]
  [all]
    strain = SMALL
    add_variables = true
    generate_output = 'stress_xx stress_yy vonmises_stress'
    save_in = 'resid_x resid_y'
  []
[]
[AuxVariables]
  [resid_x][]
  [resid_y][]
[]
[BCs]
  [symx]
    type = DirichletBC
    variable = disp_x
    boundary = sym_x0
    value = 0
  []
  [symy]
    type = DirichletBC
    variable = disp_y
    boundary = sym_y0
    value = 0
  []
  [pull]
    type = NeumannBC
    variable = disp_x
    boundary = load
    value = 100   # 引張応力 [MPa]（符号は version で確認）
  []
[]
[Materials]
  [elasticity]
    type = ComputeIsotropicElasticityTensor
    youngs_modulus = 210000
    poissons_ratio = 0.3
  []
  [stress]
    type = ComputeLinearElasticStress
  []
[]
[Executioner]
  type = Steady
  solve_type = NEWTON
  petsc_options_iname = '-pc_type'
  petsc_options_value = 'lu'
  nl_rel_tol = 1e-10
  nl_abs_tol = 1e-12
[]
[Postprocessors]
  [max_vm]
    type = ElementExtremeValue
    variable = vonmises_stress
  []
  [rx_load]
    type = NodalSum
    variable = resid_x
    boundary = load
  []
[]
[Outputs]
  exodus = true
  csv = true
[]
