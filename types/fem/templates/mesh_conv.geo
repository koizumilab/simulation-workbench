// 穴あき板（1/4 モデル、一軸引張）のメッシュ収束用 Gmsh 雛形。h をコマンドラインで掃引する。
//   gmsh mesh_conv.geo -2 -setnumber h 1.0 -setnumber hr 1 -order 2 -format msh2 -o mesh_h1.0.msh
// h: 外周の代表要素サイズ, hr: 穴周り細分化比（一様細分化の収束試験は hr=1 とし、h だけを 1/r ずつ変える）
// 局所細分化（hr>1）の水準比較では h=(V/N)^(1/d) を fem_mesh_h.py で計算する。
DefineConstant[ h = {1.0, Name "h"}, hr = {1, Name "hr"} ];
R = 5;     // 穴半径
W = 50;    // 幅（x 方向、荷重面 x=W）
H = 50;    // 高さ（y 方向）
hc = h / hr;
Point(1) = {0, 0, 0, hc};
Point(2) = {R, 0, 0, hc};
Point(3) = {W, 0, 0, h};
Point(4) = {W, H, 0, h};
Point(5) = {0, H, 0, h};
Point(6) = {0, R, 0, hc};
Line(1) = {2, 3};      // y=0（uy=0 の対称面）
Line(2) = {3, 4};      // x=W（引張荷重面）
Line(3) = {4, 5};      // y=H（自由）
Line(4) = {5, 6};      // x=0（ux=0 の対称面）
Circle(5) = {6, 1, 2}; // 穴縁（自由）
Curve Loop(1) = {1, 2, 3, 4, 5};
Plane Surface(1) = {1};
Physical Curve("sym_y0", 1) = {1};
Physical Curve("load", 2) = {2};
Physical Curve("free_top", 3) = {3};
Physical Curve("sym_x0", 4) = {4};
Physical Curve("hole", 5) = {5};
Physical Surface("plate", 6) = {1};
// 4 角形要素にする場合: Recombine Surface{1}; Mesh.RecombinationAlgorithm = 2;
// 参考: 無限板の Kirsch 解は穴縁で Kt=3（有限幅は補正が必要。2R/W が小さいほど近い）。
