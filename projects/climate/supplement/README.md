# 最低值缺失时，最高值仍须落在采样网格上

假设一份六分钟摘要只给出最高值，时刻为 12 时 05 分。该时刻不在六分钟网格上。原来的 `extract_gmt` 只在最高值和最低值都完整时检查成对记录，这一条能进入单独返回的峰值表。后续 `peak_rule` 会拒绝它，但单独调用解析器的读者看不到这道检查。

[补丁与回归用例](grid.patch)为单独返回的峰值加上时刻限制，保留完整配对的既有检查。六分钟数据要求从午夜算起的分钟数能被 6 整除，小时数据要求能被 60 整除。测试包括最低值缺失、不完整、带标志和合法的边界时间。

在 `projects/climate` 的独立副本内执行以下命令。使用项目原有的 Python 环境和依赖，保留 `results`、`demo_cache` 等复测输入。第二步会修改副本中的解析器和测试文件。

~~~sh
git apply --check --ignore-space-change supplement/grid.patch
git apply --ignore-space-change supplement/grid.patch
python -B -m unittest discover -s tests
~~~

副本上的 19 项测试通过。另对归档中的 658 份 GMT 日极值载荷作了核对，原版收下的 1,047,434 条峰值中，没有一条偏离网格。这个缺口由合成输入复现，不能据此推断已发布的逐日判定有误。上述单元测试不含全量归档扫描。
