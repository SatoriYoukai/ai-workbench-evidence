# 数据来源与使用说明

**Data provided by the Massachusetts Department of Transportation (MassDOT), via MBTA.** Independent research. No agency affiliation, endorsement, warranty or guarantee. The timestamps are archival proxies, unsuitable for live trip planning.

## 原始数据与衍生结果

- [MassDOT 数据使用条款](https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf)第 3、4 节列有复制、再分发、注明提供者及其他条件。交通数据的权利归原权利人所有。项目没有获得 MassDOT 或 MBTA 的委托、认可或质量保证。使用相关数据前请核对当前条款。
- 主样本来自 [MBTA LAMP 公共档案](https://performancedata.mbta.com/)。[上半年](data/prehistory.csv)和[下半年](data/manifest.csv)清单按天给出原始地址及校验值。[GTFS 年表](data/gtfs.json)、[Tableau 数据块](sources/tableau-h2-receipt.json)、[ArcGIS 公开条目](https://www.arcgis.com/home/item.html?id=a6d2a50d28fc43d8a4f86f73085d17b0)及[告警历史](sources/blue-alerts-source.json)另列。档案会回修，无法保证未来能取到同一版本。
- 页面、明细、图表及结果是本项目按上述原件独立分析生成。`data/supplement.zip` 是为核对其他导出产品压缩保存的 215 份截取件和元数据，含[逐件校验值](data/supplement.json)。小型 GTFS 和告警 Parquet 用于独立核对。附 8 月 13 日、9 月 18 日、10 月 15 日三份未改动的示例日表及站内换乘资料，完整的 363 份日表未随库分发。
- [第三方车辆信息存档](https://everything.select/dataset/gtfs)由 ClickHouse 整理，交通信息仍来自 MassDOT 经 MBTA 发布。仅附查询、汇总与复核程序。请通过[复算步骤](sources/daytime-public/README.md)向该服务获取逐车查询结果，遵循其适用条件。
- 新闻、论文和第三方程序按[资料说明](sources/资料核对.md)中的链接访问。独立复算由不同 AI 执行，未接受外部人工同行评审。

如需复算，按[复跑说明](REPRODUCE.md)准备版本匹配的输入。日期为波士顿本地服务日。两份离线页面不会自行发送请求。点击公开资料链接会访问相应网站。
