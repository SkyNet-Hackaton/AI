from typing import Literal, Any
from pydantic import BaseModel, Field, ConfigDict
Category=Literal['technical','billing','connection','equipment','commercial','operator','other']
Action=Literal['clarify','collect','answer','answer_general','friendly_redirect','refuse_sensitive','handoff','unknown']
class Fact(BaseModel):
    model_config=ConfigDict(extra='forbid')
    category:Category
    key:str=Field(max_length=40)
    value:str=Field(min_length=1,max_length=500)
    evidence:str=Field(min_length=1,max_length=1000)
class Correction(BaseModel):
    model_config=ConfigDict(extra='forbid')
    category:Category
    key:str=Field(max_length=40)
    value:str=Field(min_length=1,max_length=500)
    evidence:str=Field(min_length=1,max_length=1000)
class Need(BaseModel):
    model_config=ConfigDict(extra='forbid')
    category:Category
    summary:str=Field(min_length=1,max_length=500)
    evidence:str=Field(min_length=1,max_length=1000)
class Analysis(BaseModel):
    model_config=ConfigDict(extra='forbid')
    intents:list[Category]=Field(default_factory=list,max_length=7)
    confidence:float=Field(ge=0,le=1)
    action_confidence:float=Field(default=0,ge=0,le=1)
    action:Action='unknown'
    selected_category:Category|None=None
    facts:list[Fact]=Field(default_factory=list,max_length=25)
    corrections:list[Correction]=Field(default_factory=list,max_length=10)
    new_needs:list[Need]=Field(default_factory=list,max_length=7)
    problem_status:Literal['unknown','collecting','diagnosing','resolved','unresolved','needs_handoff','cancelled']='unknown'
    answer_id:str|None=None
    suggested_reply:str|None=Field(default=None,max_length=1000)
    source_ids:list[str]=Field(default_factory=list,max_length=10)
class Request(BaseModel):
    text:str=Field(min_length=1,max_length=4000)
    context:dict[str,Any]=Field(default_factory=dict)
    mode:Literal['jev','llm']='jev'
    allowed_actions:list[Action]=Field(default_factory=lambda:['clarify','collect','answer','answer_general','friendly_redirect','refuse_sensitive','handoff'],min_length=1,max_length=7)

class GuideRequest(BaseModel):
    text:str=Field(min_length=1,max_length=4000)
    context:dict[str,Any]=Field(default_factory=dict)

class Guide(BaseModel):
    guide_id:str=Field(max_length=64)
    title:str=Field(max_length=200)
    intro:str=Field(default='',max_length=500)
    steps:list[str]=Field(min_length=1,max_length=3)
    synthetic:bool=True

class GuideResponse(BaseModel):
    guide:Guide|None=None
