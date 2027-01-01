# Reed 8 独立输入盲测计划

只测试交付方约定的 Node 接口 `require('../../lab/rtl.js')` 注入的 `Reed8RTL.replay(Uint8Array, divisor)`。事前仅收到接口、允许范围、目标和运行资源限制。准备阶段不读取交付包、作者示例和作者测试结果。先冻结本计划、生成器、两份原始归档、输入向量及预期值的 SHA-256，再加载程序。时间与摘要仅为本地留证，由上级另收一份摘要，没有第三方时间戳或不可篡改证明。

## 实测来源和变换

两份原始 `.sr` 均取自 sigrok-dumps Git 提交 `0ad13477abc959d37fc9a5acbd23901c371c9c76`。[项目声明](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/README#L40-L44)将未另行标明的 dump 置于公有领域。两处目录说明均无例外声明。这里保留两份原始 dump、来源和摘要，无项目代码或原 README 副本。两份归档都包含 sigrok 版本 2 的数据，每一时刻两字节，按 `logic-1-K` 的 K 从小到大连接。样本位置从 0 开始。

- [HD44780 液晶屏原始采集](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/display/hd44780/hd44780-reset-init-hello.sr) · [采集说明](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/display/hd44780/README)。ASIX Sigma2，50 MHz。16 位容器低八位依次为 IR、RS、RW、E、D4、D5、D6、D7。每 512 点取首点，共 30,907 点。以 E 下降沿读高四位，先核对原始全部 68 个下降沿的锁存内容与抽取后是否相符。前四个半字节为 3、3、3、2，之后高半字节在先。RS=1 的写入数据应依次含有 `Hello LCD` 和 `counter`。命令与数据分开保留。此变换会丢失采样间的其他瞬变，严禁声称还原了整份源记录。
- [ADXL345 加速度计原始采集](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/spi/adxl345/adxl345_axis.sr) · [采集说明](https://github.com/sigrokproject/sigrok-dumps/blob/0ad13477abc959d37fc9a5acbd23901c371c9c76/spi/adxl345/README)。ADALM2000。只取原始索引 [92000,119000) 的连续 27,000 点。保留有效低四位 CLK、MOSI、MISO、CS#，未用位清零。CS# 低时于 CLK 上升沿读取 MOSI 和 MISO，按最高位在先组字节。应见三笔各 56 个时钟的交换，三次 MOSI 首字节均为 F2。源说明写 2 MHz，归档内 metadata 写 2 mHz。这里仅检验索引及数据，放弃物理时间推断。

## 独立判定

1. `prepare.py` 固定完整输入及运行顺序。除实测波形外，覆盖 n=1、n=65,536、最小与最大分频、可重复伪随机序列、全部 256 个值、单比特走动、前后护栏非零偏移视图、随机序列反转、长短任务切换及同一输入换分频。串行运行，避免同时占用多个仿真器。原始输入副本和比较基准分开存放。
2. 必须对所有合法输入正常返回，按原顺序逐点比较输出，长度和每一字节完全相同。独立统计不一致个数和首个差异，保存实得数据、摘要和元数据，禁止用内置 `mismatch` 替代比较。额外从实测输出重算锁存序列及 SPI 交换，与封存值逐条核对。语义解释出自独立脚本。
3. 单列记录接口字段、输入与护栏是否被改变、同一组内容在不同分频下的周期数。未给出确定字段公式，不能把某个预设设备号、计数、触发含义或零差异编码当作硬门槛。若出现明显内部矛盾，单独报告。
4. 辅助检查空输入、分频为 0、65,537、1.5。记录拒绝或接受，未约定无效调用的具体行为。若无法安全试验，标为未测。仅验证若干合法点及上述无效情况。无上板、无近 1.2 亿周期预算极限压测，不据此证明内部硬件实现、真实采样和传输、时钟精度、其他输入或所有无效情况。
