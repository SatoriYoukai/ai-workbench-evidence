# 水手九号 · 从斜纹中读回火星地表

打开[原件复算页](https://satoriyoukai.github.io/ai-workbench-evidence/mariner9.html)，点击第 130、131、164 行，比较有无遥测记录。浏览器从四份嵌入的档案原件重建 08259834 号影像。下载后可直接打开 [mariner9.html](../../docs/mariner9.html)。

## 为什么会出现斜纹

把暂行影像的每条记录改成像素在前、工程信息在后的顺序后，前 672,032 字节和旧带完全相同。这些字节还带着分段封装。解开 21 个物理块、每块 16 段后，按每行的独立编号和时钟把记录归回原位。700 行中能定位 667 行，第 131–163 行缺失。画面上留黑，无插值。不能据此恢复原九位采样的全部信息，也未做辐射校准。

## 独立复算

在本目录运行第一条命令，只需 Python 3.10 或以上版本。它直接读 HTML 中的四个输入，用另一份代码校验摘要、物理块、遥测、缺口和最终像素。输出可与浏览器复算页的摘要比较。

~~~sh
python -IBS -X utf8 check.py
~~~

可选的第二条路径把旧带转成 PNG、TIFF、VICAR、逐行表和保留剩余字节的 M9Z 文件，再从 PNG 与 M9Z 重组原始旧带。在独立的 Python 环境中运行，使用尚不存在的输入及输出目录。

~~~sh
python -m pip install -r requirements.txt
python -IBS -X utf8 check.py --extract inputs
python mariner.py decode inputs/mme_019.003 decoded --pds inputs/08259834.img
python mariner.py rebuild decoded/mme_019_003.png decoded/mme_019_003.m9z recovered.mme
python -c "from pathlib import Path as P; print(P('recovered.mme').read_bytes() == P('inputs/mme_019.003').read_bytes())"
~~~

最后应输出 `True`。重组长度为 672,168 字节。程序只覆盖已检查的封装形式。

## 原件与前作

- [旧带文件](https://d2gwf3noijagnq.cloudfront.net/m71_0005/mme_019/images/mme_019.003) · [复制日志](https://d2gwf3noijagnq.cloudfront.net/m71_0005/mme_019/logs/copy_log.003) · [暂行影像](https://d2gwf3noijagnq.cloudfront.net/mr9iss_0005/c082xxxx/08259834.img) · [标签](https://d2gwf3noijagnq.cloudfront.net/mr9iss_0005/c082xxxx/08259834.lbl)
- [数据集 DOI](https://doi.org/10.17189/1520252) · [NASA 数据目录](https://data.nasa.gov/dataset/mariner-9-mars-imaging-sci-subsystem-exp-data-records-v1-0) · [JPL 署名条款](https://www.jpl.nasa.gov/jpl-image-use-policy/)
- [JPL 转换报告](https://ntrs.nasa.gov/citations/19860009796)的图 A-5 给出记录布局。[过往工具](https://www.planetary.org/articles/1322)已能读取若干类保存文件。此例检验具体两份档案的一致部分、分段格式和丢行位置。

Courtesy NASA/JPL-Caltech. Archive access via the USGS PDS Imaging Node. 本项目独立开展，AI 编写和复核，未经机构认证或人工同行评审。
