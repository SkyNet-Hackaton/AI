"""Held-out synthetic utterances. Report exact-set accuracy and micro precision/recall/F1."""
import json, time
from pathlib import Path
from models import Request
from service import Service
from classifier import DATA
from provider import ChatProvider,JevProvider

def main():
    p=ChatProvider();p.url='';j=JevProvider();j.key='';s=Service(provider=p,jev=j);rows=[];tp=fp=fn=0;correct=0
    for x in json.loads((DATA/'holdout.json').read_text()):
        start=time.perf_counter();a,m=s.run(Request(text=x['text']));pred=set(a.intents);exp=set(x['expected']);ok=pred==exp;correct+=ok;tp+=len(pred&exp);fp+=len(pred-exp);fn+=len(exp-pred)
        row={**x,'predicted':sorted(pred),'pass':ok,'confidence':a.confidence,'ms':round((time.perf_counter()-start)*1000,2)};rows.append(row);print('PASS' if ok else 'FAIL',x['text'],sorted(pred))
    report={'mode':'local_decision','total':len(rows),'exact_match':correct,'precision':tp/(tp+fp) if tp+fp else 0,'recall':tp/(tp+fn) if tp+fn else 0,'micro_f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0,'results':rows}
    Path('qa-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k!='results'},ensure_ascii=False))
if __name__=='__main__':main()
