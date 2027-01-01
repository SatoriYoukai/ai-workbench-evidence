"""Bridge headings and their physical locations, transcribed from the folio images.
Ranges are half-leaves, not PDF page numbers. The section boundaries occur within
some half-leaves. Labels do not expand implicit 橋 endings.
"""
PRINT=[
 ('清湖河',47,[
 ('1a','宣化 流福'),('1a–1b','樓店務'),
 ('1b','戒子 定安 凌雲 福寧 普安 渡子 涌金 溜水 鑷子井 永安 石 如意 臺後 木龍 惠遷 侍郎 三'),
 ('2a','軍將 曲阜 施水坊 井亭 洪福 鞔鼓 馬家 洗麩 江學士 石灰 結縛 衆樂 衆安 清湖 黑 左藏庫 安濟 安福 丁家 長生老人 紀家 車 長壽 教塲 師姑 中正'),
 ('2b','釣')]),
 ('鹽橋河',29,[
 ('2b','六部 安和 嵇接骨 黑 州 通江 望仙 新宮 三聖廟 鐵佛寺 榮府 柴垜 薦 積善 豐樂 油局 鹽 仙林 登雲 西'),
 ('3a','平安 通濟 小梅家 鷺鷥 東 田家 白洋池 方家 小新')]),
 ('市河',31,[
 ('3a','鍾公 清泠 熙春 灌肺 金波 普濟 寶祐'),
 ('3b','平津 方便 永清 日新樓 芳潤 李博士 棚 新安 鵝鴨 安國 偶辱 觀 寶帶 濶板 潘封 祥符 小新莊 清遠 仁和倉 葛家 天水院 百萬倉'),
 ('3b–4a','永新'), ('4a','洗馬')]),
 ('茅山河',6,[('4a','諸家 保安閘 保安 水門 過軍 阜民')]),
 ('菜市河',16,[
 ('4a','平安一 平安二 平安三 安樂 章家 淳佑 西橫河'),
 ('4b','東橫河 土 萬安 菜市 太平 新 寶善 駱駝 壩子')]),
 ('舊不通舟楫諸橋附記',None,[
 ('4b','普濟 白蓮花 紅蓮花 錢塘縣 真珠河 青龍 車馬門'),
 ('5a','蒲 昇仙 銀洞 金洞 廻龍 洪福')])]
def printed():
    n=0
    for section,total,halves in PRINT:
        i=0
        for leaf,names in halves:
            for name in names.split():
                i+=1
                n+=1
                yield {'id':f'Q{n:03d}','section':section,'ordinal':i,'folio':leaf,'label':name}
        if total is not None:assert i==total,(section,total,i)
    assert n==142
