# 复核 Reed 8 的独立盲测

测试只用 Node.js 和 Python 标准库。实跑环境为 Windows、Node.js 24.18.0 和 Python 3.10.11。保留目录层次，在本目录用 PowerShell 启动。解压后的文件须保持原字节，文本自动换行转换会破坏事前摘要。来源、许可、变换和判断标准见 [PLAN.md](PLAN.md)。

## 离线复核现有证据

```powershell
python -IBS -X utf8 ./prepare.py
python -IBS -X utf8 ./verify.py first
python -IBS -X utf8 ./verify.py second
python -IBS -X utf8 ./compare.py first second
```

第一条命令直接从两份 `.sr` 重建实测输入和预期值，并重新生成全部合成向量。`verify.py` 对照封存文件、每轮实际返回的 `.bin`、独立解码结果和总表。每个向量都在内存副本上分别翻转中央样本的 D7 和删除最后一点，要求能准确检出两个改动的位置。`compare.py` 复核两轮后逐项列出返回数据、诊断字段与非法输入响应中出现的差别，忽略运行耗时。以上命令无需加载产品，也不改写证据。复核中不要开启 Python 优化或显式使用 `--freeze`。

## 再跑一次公开接口

```powershell
node ./run.cjs ../../lab/rtl.js replay01
python -IBS -X utf8 ./verify.py replay01
```

首次运行从本目录相对路径加载 `../../lab/rtl.js`。另测新版本时，将第二个参数换成相应入口文件路径，最后一个参数用本目录下尚未使用的简单目录名。已有结果不会被覆盖。每次运行先核对 [commitment.json](commitment.json) 的 SHA-256 及其引用的所有文件。程序唯一产品入口为 Node 的 `require` 和 `Reed8RTL.replay`。脚本没有读取产品源码、调用外部分析器或请求网络。接口初始化和复核都成功后，主程序以 0 退出。合法向量发生差异或处理失败时，以非零状态退出。辅助探测单独列示，未纳入合法输入通过率。

总表为结果目录中的 `report.json`。每个编号另存 `*.result.json` 和按返回顺序的 `*.bin`。附加的 `07-lcd.json` 与 `08-spi.json` 给出独立读取的下降沿、文字和 SPI 字节。索引依据本次输入。液晶屏原采集的下降沿索引在 [manifest.json](manifest.json) 的 `oracle.lcd.rawEdges` 内，SPI 原始索引需加 92,000。

封存摘要为 `0c7b4d355335a2670370750fb7ea314eb8afe26023f38f193c0002ea26610e71`。它覆盖输入资料及预期值，未覆盖后续脚本、输出或被测产品。独立复测者仍需确认使用了相同的产品版本。运行耗时受宿主影响，不用作性能保证。
