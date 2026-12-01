#!/usr/bin/env python3
"""Bounded offline search over a pinned design catalog; no execution of CSV content."""
import argparse,csv,json,re
from pathlib import Path
DOMAINS={k:k+".csv" for k in ("styles","colors","typography","products","ux-guidelines","motion","charts")}
DOMAINS["components"]="components.csv"
DOMAINS.update({k:"stacks/"+k+".csv" for k in ("react","shadcn","html-tailwind")})
def search(root,domain,query,limit=3):
    if domain not in DOMAINS or not isinstance(query,str) or not 1<=len(query)<=200 or type(limit)is not int or not 1<=limit<=5:raise ValueError("Invalid search")
    words=set(re.findall(r"[a-z0-9]+",query.lower()))
    if not words:raise ValueError("Enter search words")
    ranked=[]
    with (root/DOMAINS[domain]).open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f):
            tokens=re.findall(r"[a-z0-9]+"," ".join(str(v) for v in row.values()).lower())
            score=sum(min(tokens.count(w),3) for w in words)
            if score:ranked.append((score,{str(k):str(v)[:600] for k,v in row.items()}))
    ranked.sort(key=lambda r:r[0],reverse=True)
    return [r[1] for r in ranked[:limit]]
def main():
    p=argparse.ArgumentParser();p.add_argument("domain",choices=DOMAINS);p.add_argument("query");p.add_argument("--limit",type=int,default=3);a=p.parse_args()
    root=Path.home()/".hermes-pi/skills/ui-design-catalog/data"
    print(json.dumps({"domain":a.domain,"reference_only":True,"matches":search(root,a.domain,a.query,a.limit)},ensure_ascii=False))
if __name__=="__main__":main()
