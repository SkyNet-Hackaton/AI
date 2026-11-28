import os,secrets
from fastapi import FastAPI, Header, HTTPException, Depends
from models import Request, Analysis, GuideRequest, GuideResponse
from service import Service

def create_app(service=None):
    service=service or Service(); app=FastAPI(title='SkyNet AI Module',version='0.6.0')
    def authorize(authorization:str|None=Header(None)):
        token=os.getenv('AI_TOKEN','')
        if token and not secrets.compare_digest(authorization or '', 'Bearer '+token):raise HTTPException(401,'Invalid service token')
    @app.get('/health')
    def health():return {'status':'ok','classifier':'local_tfidf_logistic','jev_configured':service.jev.configured,'jev_provider':service.jev.name,'jev_model':service.jev.model if service.jev.configured else None,'llm_configured':service.provider.configured,'llm_provider':service.provider.name,'llm_model':service.provider.model if service.provider.configured else None,'llm_verified':False,'knowledge_documents':len(service.knowledge.docs)}
    @app.post('/v1/analyze',response_model=Analysis,dependencies=[Depends(authorize)])
    def analyze(r:Request):return service.run(r)[0]
    @app.post('/v1/guide',response_model=GuideResponse,dependencies=[Depends(authorize)])
    def guide(r:GuideRequest):return {'guide':service.guide(r.text,r.context)}
    @app.get('/v1/knowledge',dependencies=[Depends(authorize)])
    def knowledge():return service.knowledge.describe()
    @app.post('/v1/search',dependencies=[Depends(authorize)])
    def search(r:GuideRequest):
        return {'query':r.text,'retrieved':service.knowledge.search(r.text),'guide':service.guide(r.text,r.context)}
    @app.post('/v1/inspect',dependencies=[Depends(authorize)])
    def inspect(r:Request):
        a,meta=service.run(r);return {'analysis':a.model_dump(),**meta}
    return app
app=create_app()
