# 作品一：PINN 解方腔流，你敢信嗎？

> 一句話：**PINN 的損失函數降得很低，不代表答案是對的。** 這個作品先用一個經典求解器建立可信的參考解，再用參考解量化 PINN 的誤差，最後找出它在什麼條件下失效。

## 問題設定
- 二維、穩態、不可壓縮的 Navier–Stokes 方程，計算域為單位方腔。
- 上蓋以 u=1 等速移動，其他三面牆為無滑移（no-slip）邊界。
- 無因次化後只剩一個參數，Re = U·L/ν。

## 驗證鏈（重點）
```
Ghia 1982 基準資料 ──驗證──▶ 有限差分求解器（我們自己寫的） ──作為參考解──▶ PINN
```
只有在參考解本身可信的前提下，「PINN 的誤差」這個數字才有意義。

### 第 1 步：經典求解器 `fd_solver.py`
- 用流函數–渦度形式求解，空間採二階中心差分，時間用顯式擬時間推進直到穩態。牆面渦度用 Thom 公式，Poisson 方程用預先分解的稀疏 LU 求解。
- 網格收斂研究（Re=100）：

| 網格 | ψ_min |
|---|---|
| 33×33 | <!--m:results/metrics.json:fd_convergence.psi_min.33-->−0.10038 |
| 65×65 | <!--m:results/metrics.json:fd_convergence.psi_min.65-->−0.10272 |
| 129×129 | <!--m:results/metrics.json:fd_convergence.psi_min.129-->−0.10332 |
| Richardson 外插 | **<!--m:results/metrics.json:fd_convergence.richardson_psi_min-->−0.10353**（觀察到的收斂階數 p = <!--m:results/metrics.json:fd_convergence.observed_order-->1.96 ≈ 理論值 2 ✔） |
| Ghia 1982 | <!--m:results/metrics.json:fd_convergence.ghia_psi_min-->−0.10342 |

- 129×129 網格的中心線速度和 Ghia 的差距小於 0.01，也就是不到上蓋速度的 1%（見 `figures/1_fd_validation.png`）。
- Re=1000 的參考解用 257×257 網格計算，渦流強度與位置和 Ghia 的 Re=1000 結果一致：u_min 約 −0.38，出現在 y≈0.17 附近。

### 第 2 步：PINN `pinn.py`（DeepXDE，TensorFlow 後端，只用 CPU）
- 網路架構為 4×50 的 tanh 全連接網路，輸出 (u, v, p)。訓練用 2500 個內部點和 500 個邊界點，先跑 Adam 10k 步，再用 L-BFGS 精修。
- 邊界條件用軟約束，也就是在損失函數裡加懲罰項。壓力另外指定 p(0,0)=0 作為基準（gauge）。

## 結果
| 實驗 | 相對 L2 誤差（對參考解） | 平均動量殘差 | 最終 loss | CPU 時間 |
|---|---|---|---|---|
| Re=100，邊界權重 1（L-BFGS 5000 步） | **<!--m:results/metrics.json:pinn[tag=re100_w1].rel_L2-->9.4%** | <!--m:results/metrics.json:pinn[tag=re100_w1].mean_momentum_res-->6.8e-3 | <!--m:results/metrics.json:pinn[tag=re100_w1].final_loss-->4.7e-4 | <!--m:results/metrics.json:pinn[tag=re100_w1].wall_min-->34 分 |
| Re=100，邊界權重 1（L-BFGS 1500 步，對照組） | <!--m:results/metrics.json:pinn[tag=re100_w1_lb1500].rel_L2-->17.0% | <!--m:results/metrics.json:pinn[tag=re100_w1_lb1500].mean_momentum_res-->1.0e-2 | <!--m:results/metrics.json:pinn[tag=re100_w1_lb1500].final_loss-->2.1e-3 | <!--m:results/metrics.json:pinn[tag=re100_w1_lb1500].wall_min-->13 分 |
| Re=100，邊界權重 10（L-BFGS 1500 步） | <!--m:results/metrics.json:pinn[tag=re100_w10].rel_L2-->16.7% | <!--m:results/metrics.json:pinn[tag=re100_w10].mean_momentum_res-->2.1e-2 | <!--m:results/metrics.json:pinn[tag=re100_w10].final_loss-->2.5e-3 | <!--m:results/metrics.json:pinn[tag=re100_w10].wall_min-->16 分 |
| Re=1000，邊界權重 1（L-BFGS 1500 步） | **<!--m:results/metrics.json:pinn[tag=re1000_w1].rel_L2-->89%** | <!--m:results/metrics.json:pinn[tag=re1000_w1].mean_momentum_res-->7.9e-3 | <!--m:results/metrics.json:pinn[tag=re1000_w1].final_loss-->3.2e-3 | <!--m:results/metrics.json:pinn[tag=re1000_w1].wall_min-->15 分 |

### 觀察（等你來解釋原因）
1. **Re=100：形狀對了，強度錯了。** PINN 的中心線剖面形狀正確，但 v 的峰值被低估約 15%，等於整個主渦偏弱。最大誤差集中在上蓋的兩個角落。
2. **Re=1000：幾乎完全失敗。** PINN 給出一個近乎靜止的流場，只在上蓋附近有一層薄薄的剪切層，主渦根本沒有出現。
3. **殘差騙了你。** Re=1000 的平均動量殘差（<!--m:results/metrics.json:pinn[tag=re1000_w1].mean_momentum_res-->7.9e-3）和 Re=100（<!--m:results/metrics.json:pinn[tag=re100_w1].mean_momentum_res-->6.8e-3）幾乎一樣，但誤差相差將近 10 倍。**只看殘差的話，你分不出這兩個解誰好誰壞。**
4. **「邊界權重調高反而更差」是假象。** 初看之下，權重 10（<!--m:results/metrics.json:pinn[tag=re100_w10].rel_L2-->16.7%）比權重 1（<!--m:results/metrics.json:pinn[tag=re100_w1].rel_L2-->9.4%）差。但這兩組的 L-BFGS 步數不同，是被這個干擾因素騙了。在相同步數下，權重 1 的誤差是 <!--m:results/metrics.json:pinn[tag=re100_w1_lb1500].rel_L2-->17.0%，和權重 10 幾乎一樣。真正影響結果的是**訓練預算**：L-BFGS 從 1500 步加到 5000 步，誤差就從 <!--m:results/metrics.json:pinn[tag=re100_w1_lb1500].rel_L2-->17% 降到 <!--m:results/metrics.json:pinn[tag=re100_w1].rel_L2-->9.4%，表示誤差還沒收斂。另外，每個設定只跑了一個隨機種子，差距在幾個百分點以內的比較都不能當作結論。

## 檔案
- `ghia.py`：Ghia 1982 的 Re=100 中心線資料
- `fd_solver.py`：經典求解器，執行方式 `python fd_solver.py N Re`
- `pinn.py`：PINN，執行方式 `python pinn.py Re tag [bc_weight] [adam_iters]`，環境變數 `LBFGS` 控制 L-BFGS 步數
- `analyze.py`：產生所有圖與 `results/metrics.json`
- `figures/`：1 求解器驗證、2 PINN 誤差與殘差圖、3 流線比較、4 各項 loss 的訓練曲線

## 重現
```bash
pip install deepxde tensorflow tensorflow_probability tf_keras setuptools scipy matplotlib
python fd_solver.py 33 100; python fd_solver.py 65 100; python fd_solver.py 129 100; python fd_solver.py 257 1000
DDE_BACKEND=tensorflow python pinn.py 100 re100_w1 1 10000
python analyze.py
```
在 Colab 上可以改用 PyTorch 後端（`DDE_BACKEND=pytorch`），程式碼不需要修改。
