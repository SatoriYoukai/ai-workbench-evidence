# 十二颗食双星 · 用早期测光预测后期亮度

从 [Rowen 公开交叉表](https://doi.org/10.5281/zenodo.25490817)中已知的 OGLE 与 Gaia DR4 周期分歧里，项目组筛出 12 颗值得进一步检查的星。只用早期 ZTF r 波段测光选周期，在 12 颗星上，对后期测光的预测都优于固定使用当时 OGLE 表中的周期。后期共 3,947 个测点。

以 OGLE-GD-ECL-579740 为例。用早期 694 点搜索得到约 1.85768025 天。对后期 254 点，与使用早期均值预测相比，平方误差降低 97.16%。固定用 OGLE 的 5.5425005 天时，平方误差反而增加 1.60%。

## 复跑

在本目录的独立 Python 环境运行。先从 OGLE 和 IRSA 取得一颗星所需资料，再补其余 11 颗。已有原件后去掉 `--fetch` 可离线重算。

~~~sh
python -m pip install -r requirements.txt
python -IB -X utf8 replay.py --star 579740 --fetch
python -IB -X utf8 replay.py --fetch
~~~

[逐星记录](tests.csv)给出公开查询、ZTF r 对象编号、输入指纹、早晚样本数和计算结果。[脚本](replay.py)校验下载字节。档案回修或排序变化会使检查失败。可用 `--data DIRECTORY` 指向含同版 `ecl.dat` 和以 OGLE 编号命名的 CSV 的目录。原始星表和观测未随包分发。

## 方法与限制

固定已选的 ZTF r 对象，保留标记为零、误差介于 0 和 0.2 星等的有限观测。按曝光编号去重。HJD 2459800 之前为拟合段，此后为检验段。从早期序列的傅里叶峰及低阶分频构造候选，以分块交叉验证排序，细化后拟合含 12 阶谐波的曲线。固定 OGLE 周期时使用同一拟合方法。评分为 1 减去后期平方误差与用早期均值预测的后期平方误差之比。

这是回顾性检验。对象经过全时段筛选，不能据此估计整个星表的差错率。脚本只复算已选定的 r 波段序列，不重做母样本筛选、邻星排查或 Gaia 质量试验。Gaia DR4 已有相近周期。本项目提出的是测光重复周期复查建议，尚未证明唯一的动力学轨道周期。星表未改动，未经人工同行评审。

## Sources

[OGLE Collection of Variable Stars](https://www.astrouw.edu.pl/ogle/ogle4/OCVS/gd/ecl/) · [ZTF via NASA/IPAC IRSA](https://irsa.ipac.caltech.edu/Missions/ztf.html) · [IRSA light-curve API](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_api.html) · [ESA Gaia and DPAC](https://www.cosmos.esa.int/web/gaia/dpac/consortium) · [Rowen, Studio Quire](https://doi.org/10.5281/zenodo.25490817). Query positions are based on the prior cross-match. AI agents produced the forecasts and replay code for this project organized by Siyuan Li.
