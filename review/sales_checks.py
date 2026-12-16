"""Throwaway: how sensitive are SCRCOG sale medians to the filter and to missing months?"""
import csv, glob, statistics as st
from collections import Counter, defaultdict
S="Bethany,Branford,East Haven,Guilford,Hamden,Madison,Meriden,Milford,New Haven,North Branford,North Haven,Orange,Wallingford,West Haven,Woodbridge".split(",")
rows=[r for f in sorted(glob.glob("data/raw/ct_opm_sales/*/*/sales_*.csv")) for r in csv.DictReader(open(f,encoding="utf-8")) if r["town"] in S]
def ym(r):
    y,m=int(r["daterecorded"][:4] or 0),int(r["daterecorded"][5:7] or 0); return (y+2000 if 0<y<100 else y),m
res=[r for r in rows if r["residentialtype"] and r["daterecorded"]]
clean=[r for r in res if not r["nonusecode"]]
med=lambda x: st.median(x) if x else None
print("town | sales per month 2018 | 2024 | clean n, median each year | median 2018 & 2024 restricted to months present in BOTH | % change published-basis vs same-months")
for t in S:
    g=defaultdict(list)
    for r in clean:
        if r["town"]==t: g[ym(r)].append(float(r["saleamount"]))
    c=lambda y:[len(g[(y,m)]) for m in range(1,13)]
    both=[m for m in range(1,13) if g[(2018,m)] and g[(2024,m)]]
    al=lambda y,ms:[p for m in ms for p in g[(y,m)]]
    f,l=med(al(2018,range(1,13))),med(al(2024,range(1,13))); f2,l2=med(al(2018,both)),med(al(2024,both))
    print(t,c(2018),c(2024),f,l, f"{(l/f-1)*100:.1f}%", "same months",len(both), f2,l2, f"{(l2/f2-1)*100:.1f}%" if f2 else None)
print("\nshare of residential sales carrying a non-use code, by town: 2018, 2024; and median incl. code 25/07")
for t in S:
    o=[]
    for y in (2018,2024):
        a=[r for r in res if r["town"]==t and ym(r)[0]==y]; cod=[r for r in a if r["nonusecode"]]
        o.append((len(a),f"{100*len(cod)/max(1,len(a)):.0f}%",Counter(r["nonusecode"][:2] for r in cod).most_common(4), "all-sales median",med([float(r["saleamount"]) for r in a])))
    print(t,*o)
print("\nclean sales under $20,000 in 2018/2024:")
for r in clean:
    if ym(r)[0] in (2018,2024) and float(r["saleamount"])<20000: print(" ",dict(r))
print("\nsame town/date/price/assessment, 2018/2024:")
k=defaultdict(list)
for r in clean:
    if ym(r)[0] in (2018,2024): k[r["town"],r["daterecorded"],r["saleamount"],r["assessedvalue"]].append((r["serialnumber"],r["residentialtype"]))
for a,b in k.items():
    if len(b)>1: print(" ",a,b)
print("\nresidential-type blank but propertytype residential:",sum(1 for r in rows if not r["residentialtype"] and r["propertytype"]=="Residential"))
print("blank both, uncoded, by year:",Counter(ym(r)[0] for r in rows if not r["residentialtype"] and not r["propertytype"] and not r["nonusecode"] and r["daterecorded"]))
