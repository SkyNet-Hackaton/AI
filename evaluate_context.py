import json
from models import Request
from service import Service
from classifier import DATA
from provider import ChatProvider,JevProvider

def main():
    p=ChatProvider();p.url='';j=JevProvider();j.key='';s=Service(provider=p,jev=j);results=[]
    for c in json.loads((DATA/'context_holdout.json').read_text()):
        a,_=s.run(Request(text=c['text'],context=c['context']));facts={f'{f.category}.{f.key}':f.value for f in a.facts};ok=set(a.intents)==set(c['expected_intents']) and all(facts.get(k)==v for k,v in c.get('facts',{}).items()) and ('selected_category' not in c or a.selected_category==c['selected_category'])
        results.append({'id':c['id'],'pass':ok,'expected':c,'analysis':a.model_dump()});print('PASS' if ok else 'FAIL',c['id'],c['text'],a.intents,facts)
    print(f'{sum(r["pass"] for r in results)}/{len(results)} contextual challenge cases (local; not production accuracy)')
    (DATA.parent/'qa-context-report.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':main()
