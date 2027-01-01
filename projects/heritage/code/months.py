"""Ranges implied by the official Qing calendar and the next New Year anchor.
Official month sizes: sources/CAL_3_1280.jpg, right half.
Year boundary: https://xinyuhistory.com/research-resources/qing-calendar-table/
Independent new-moon ordinal check: https://ytliu0.github.io/ChineseCalendar/table_period_simp.html?period=qing
No astronomical conversion is implemented here.
"""
import datetime as dt
from pathlib import Path
months={9:30,10:29,11:30,12:29}
anchor=dt.date(1837,2,5)
ordinal1836={9:284,10:314,11:343,12:373}
rows=[]
for k in [12,11,10,9]:
 end=anchor-dt.timedelta(days=1)
 anchor-=dt.timedelta(days=months[k])
 assert anchor==dt.date(1836,1,1)+dt.timedelta(days=ordinal1836[k]-1)
 rows.insert(0,[str(k),str(months[k]),str(anchor),str(end)])
assert rows[0][2:]==['1836-10-10','1836-11-08'] and rows[-1][2:]==['1837-01-07','1837-02-04']
t='丙申月次\t天数\t公历初一\t公历末日\n'+''.join('\t'.join(r)+'\n' for r in rows)
(Path(__file__).resolve().parents[1]/'data'/'months.tsv').write_text(t,encoding='utf8')
print(t)
