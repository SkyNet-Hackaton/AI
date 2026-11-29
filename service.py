import os,re,logging
from models import Analysis, Request
from slots import SlotExtractor
from classifier import LocalDecisionModel, DATA
from retrieval import Knowledge
from provider import ChatProvider, JevProvider, provider_error
from internal import InternalReader
from negation import denied_intents
import json
FIELDS={'technical':{'symptom','devices','address','since','goal','urgency'},'billing':{'payment_status','goal','contract'},'connection':{'address','goal'},'equipment':{'goal','indicator_color','indicator_state'},'commercial':{'goal'},'operator':{'goal'},'other':{'goal'}}
APPROVED={
    'payment_methods':'billing','connection_info':'connection',
    'skynet_lk':'other','skynet_llm_info':'other','skynet_faq':'other',
    'skynet_password_reset':'other','skynet_app':'other',
    'skynet_tariffs':'connection','skynet_connection':'connection',
    'skynet_address_check':'connection','skynet_equipment':'equipment',
}
CLARIFICATION_CODES={'clarify_scope','clarify_service','clarify_problem'}
def safe_clarification(text):
    if not isinstance(text,str): return None
    value=' '.join(text.split()).strip()
    # Hard-safety only: length and forbidden content. Topic-word whitelisting
    # used to discard natural clarifications that echo the client's words.
    if not value or len(value)>180 or any(x in value.casefold() for x in ('http://','https://','парол','код из смс','номер карты','руб')): return None
    return value
def safe_bounded(text):
    if not isinstance(text,str): return None
    value=' '.join(text.split()).strip()
    if not value or len(value)>240: return None
    # A bounded FAQ answer may explain where the customer enters a password;
    # it must still reject SMS codes, card data, API keys and secrets.
    if any(x in value.casefold() for x in ('код из смс','номер карты','api-ключ','секрет')): return None
    urls=re.findall(r'https?://[^\s)]+',value,flags=re.I)
    if any(not re.match(r'https://(?:[^/]+\.)?skynet\.ru(?:/|$)',u,re.I) for u in urls): return None
    return value
PAYMENTS={'зачислен','не зачислен','неизвестно'}
RECOMMEND={'technical':'Проверить линию и характер сбоя.','billing':'Проверить конкретный платёж по учётным данным.','connection':'Проверить адрес и возможность подключения.','equipment':'Уточнить оборудование и условия по утверждённым материалам.','commercial':'Передать коммерческому специалисту.','operator':'Уточнить тему и передать специалисту.','other':'Уточнить цель обращения.'}
class Service:
    def __init__(self,provider=None,jev=None,internal=None):
        self.local=LocalDecisionModel();self.slots=SlotExtractor();self.knowledge=Knowledge();self.provider=provider if provider is not None else ChatProvider();self.examples=json.loads((DATA/'fewshot.json').read_text());self.jev=jev if jev is not None else JevProvider();self.internal=internal if internal is not None else InternalReader()
    def guide(self,text,context=None):
        # Read-only, local selection. Educational guides stay synthetic and are
        # never treated as approved SkyNet policy or spoken without Core's allowlist.
        return self.knowledge.guide(text,context)
    def local_analyze(self,r,scores):
        a=self.slots.analyze(r.text,r.context,r.mode,r.allowed_actions)
        # The explicit extraction branch is scored separately from statistical inference.
        # Its 0.92 is a policy heuristic, NOT calibrated probability.
        # Only use learned predictions for uncovered turns; do not override explicit slot answers.
        if not a.intents and not a.selected_category:
            candidates=[(k,p) for k,p in scores.items() if k!='other' and k not in denied_intents(r.text)]
            top,p=max(candidates,key=lambda x:x[1]); runner=max(v for k,v in scores.items() if k!=top)
            if p>=.55 and p-runner>=.12 and not re.fullmatch(r'[\s!?.,аэумх]+',r.text.lower()):
                a.intents=[top];a.action='collect';a.confidence=min(p,.89);a.action_confidence=min(p,.89)
        return a
    def sanitize(self,a,r,docs,local):
        # Keep allowlisted facts, exact current evidence, unique slot values. Reject unsupported corrections.
        found={};intents=[c for c in dict.fromkeys(a.intents) if c not in denied_intents(r.text)];text=r.text
        for f in a.facts:
            if f.key not in FIELDS[f.category] or f.evidence.casefold() not in text.casefold():continue
            if f.category not in intents:continue
            if f.key=='payment_status' and f.value not in PAYMENTS:continue
            # Critical account/payment/address facts must match locally extracted
            # evidence and value, not just contain a genuine quote.
            if f.key in ('payment_status','address','contract') and not any(
                (f.category,f.key,f.value)==(lf.category,lf.key,lf.value) for lf in local.facts):continue
            found[(f.category,f.key)]=f
        a.intents=intents;a.facts=list(found.values())
        a.corrections=[c for c in a.corrections if c.category in intents and c.evidence.casefold() in text.casefold() and c.key in FIELDS[c.category]]
        a.new_needs=[n for n in a.new_needs if n.evidence.casefold() in text.casefold()]
        if a.selected_category!=local.selected_category: a.selected_category=local.selected_category
        # Only locally recognized explicit approved FAQ requests can trigger a spoken canned answer.
        if a.answer_id!=local.answer_id or a.answer_id not in APPROVED or APPROVED.get(a.answer_id) not in intents:a.answer_id=None
        if a.action=='answer' and not a.answer_id:a.action='collect' if intents else 'clarify'
        ids={d['id'] for d in docs if d.get('approved') and APPROVED.get(d['id']) in intents}
        if a.answer_id: ids.add(a.answer_id)
        a.source_ids=list(dict.fromkeys([i for i in a.source_ids if i in ids]+([a.answer_id] if a.answer_id else [])))
        if a.action not in r.allowed_actions:
            a.action='clarify' if 'clarify' in r.allowed_actions else 'unknown';a.confidence=0;a.action_confidence=0;a.answer_id=None
        if not a.intents and not a.selected_category:
            a.confidence=min(a.confidence,.49);a.action_confidence=min(a.action_confidence,.49)
            if a.action=='collect': a.action='clarify' if 'clarify' in r.allowed_actions else 'unknown'
        return a
    def run(self,r):
        scores=self.local.probabilities(r.text);local=self.local_analyze(r,scores)
        query=r.text+' '+str(r.context.get('active_category') or '')
        # External answers may cite only approved official material. Synthetic
        # guides remain available through the separate diagnostic path.
        docs=self.knowledge.search(query, approved_only=True)
        backend='local_classifier_and_slots';a=local.model_copy(deep=True);dynamic=None;error=None;cloud_reply=None
        decision_source='local_policy';guard_reason=None;cloud_decision=None
        # Explicit extraction policy is separate from learned, uncalibrated scores.
        explicit=self.slots.analyze(r.text,r.context,r.mode,r.allowed_actions)
        protected=bool((explicit.intents or explicit.selected_category) and explicit.action in r.allowed_actions)
        denied=denied_intents(r.text)
        if r.mode=='llm' and self.provider.configured:
            address=next((f.value for f in local.facts if f.category=='connection' and f.key=='address'),None)
            if address:dynamic=self.internal.lookup(address)
        if r.mode=='jev' and self.jev.configured:
            try:
                scores,action,ac=self.jev.decide(r);backend='openrouter_jev' if self.jev.name=='openrouter' else 'native_jev'
                intents=[k for k,v in scores.items() if v>=.65]
                a.intents=intents; a.action=action; a.confidence=min((scores[k] for k in intents),default=.35);a.action_confidence=ac
                if not intents:a.action='clarify'
                cloud_decision={'intents':intents,'action':action,'confidence':a.confidence,'action_confidence':ac}
                decision_source='jev'
                # Do not lose explicit customer reports, FAQ requests or priority choices.
                # Return the local policy as such, never as inflated Jev scores.
                if set(intents)&denied or (protected and (set(intents)!=set(local.intents) or action!=local.action or min(a.confidence,ac)<.90)):
                    a=local.model_copy(deep=True);decision_source='local_policy';guard_reason='denied_intent' if set(intents)&denied else 'explicit_evidence_vs_jev'
            except Exception as e:
                error=provider_error(e);logging.getLogger('ai').warning('Jev fallback: %s',error);backend='local_after_jev_error';a=local.model_copy(deep=True);decision_source='local_policy';guard_reason=None
        elif r.mode=='llm' and self.provider.configured:
            try:
                # Core sends already-redacted synthetic context; cloud use must be explicitly configured.
                # Restrict context to known fields, no raw identity object or caller phone.
                ctx={k:r.context[k] for k in ('state','active_category','pending_field','issues','history','rules','base_policies','verified_context','identity_status') if k in r.context}
                if r.context.get('identity_status')!='verified':ctx.pop('verified_context',None)
                a=self.provider.complete({'text':r.text,'context':ctx,'allowed_actions':r.allowed_actions,'retrieved_documents':[d for d in docs if d['id'] not in ('demo_tariffs','demo_equipment')],'dynamic_address_check':dynamic,'examples':self.examples,'local_proposal':local.model_dump()});backend='generative_llm'
                cloud_reply=(safe_clarification(a.suggested_reply) if a.action in ('clarify','collect') else safe_bounded(a.suggested_reply) if a.action in ('answer_general','friendly_redirect') else None)
                cloud_decision={'intents':list(a.intents),'action':a.action,'confidence':a.confidence,'action_confidence':a.action_confidence}
                decision_source='llm'
                a=self.sanitize(a,r,docs,local)
                if set(cloud_decision['intents'])&denied:
                    a=local.model_copy(deep=True);cloud_reply=None;decision_source='local_policy';guard_reason='denied_intent'
                elif protected:
                    # Cloud may propose phrasing, but cannot overwrite explicit evidence.
                    # Compare against sanitized local evidence, including contextual corrections.
                    baseline=self.sanitize(local.model_copy(deep=True),r,docs,local)
                    def facts(x):return {(f.category,f.key,f.value) for f in x.facts}
                    baseline_facts=facts(baseline)
                    cloud_facts=facts(a)
                    # A generic pending-goal echo is a local fallback, not
                    # explicit evidence. If the model extracted a structured
                    # indicator fact from another language, do not let that
                    # echo veto the valid model result.
                    if any(key in {'indicator_color','indicator_state'} for _,key,_ in cloud_facts):
                        baseline_facts={item for item in baseline_facts if not (item[1]=='goal' and item[2].casefold()==r.text.casefold())}
                    # GLM owns semantic intent/action. The local proposal may
                    # protect only explicit account-critical slots; it must not
                    # replace a valid cloud interpretation merely because the
                    # local classifier chose another topic.
                    protected_keys={'payment_status','address','contract'}
                    protected_baseline={item for item in baseline_facts if item[1] in protected_keys}
                    if (not protected_baseline.issubset(cloud_facts) or
                        min(a.confidence,a.action_confidence)<.60):
                        a=baseline;decision_source='local_policy';guard_reason='explicit_evidence_vs_llm'
                    else:
                        # Keep validated cloud facts and merge deterministic
                        # local facts; neither side may erase the other.
                        merged={(f.category,f.key):f for f in baseline.facts}
                        merged.update({(f.category,f.key):f for f in a.facts})
                        a.facts=list(merged.values())

            except Exception as e:
                error=provider_error(e);logging.getLogger('ai').warning('LLM fallback: %s',error);backend='local_after_provider_error';a=local.model_copy(deep=True);decision_source='local_policy';guard_reason=None
        elif r.mode=='llm':backend='local_no_llm_configured'
        if decision_source=='local_policy' or backend!='generative_llm':a.source_ids=[d['id'] for d in docs if d.get('approved') and d['category'] in a.intents and d['score']>=.16]
        a=self.sanitize(a,r,docs,local)
        # Non-approved material can be inspected but is never emitted as a Core source ID.
        # Untrusted free-form LLM text is never forwarded as a suggested reply.
        # Core already owns actual spoken responses; retain safe local templates.
        if a.answer_id: a.suggested_reply=next(d['text'] for d in self.knowledge.docs if d['id']==a.answer_id)
        elif decision_source=='llm' and a.action in ('clarify','collect'):
            a.suggested_reply=safe_clarification(a.suggested_reply) or 'Уточню детали, чтобы подобрать следующий шаг.'
        elif decision_source=='llm' and a.action in ('answer_general','friendly_redirect'):
            a.suggested_reply=cloud_reply or safe_bounded(a.suggested_reply) or 'Могу кратко объяснить общий принцип.'
        elif cloud_reply and a.action in ('clarify','collect'):
            a.suggested_reply=cloud_reply
        elif not a.intents and not a.selected_category:a.suggested_reply='Уточните, пожалуйста, какой вопрос необходимо решить.'
        else:a.suggested_reply='Уточню необходимые сведения, чтобы передать вопрос специалисту.'
        return a,{'backend':backend,'decision_source':decision_source,'guard_reason':guard_reason,'cloud_decision':cloud_decision,'provider_error':error,'provider':(self.jev.name if r.mode=='jev' else self.provider.name),'model':(self.jev.model if r.mode=='jev' else self.provider.model),'intent_probabilities':scores,'confidence_kind':'provider_scores' if decision_source=='jev' else 'local_policy_heuristic' if decision_source=='local_policy' else 'heuristic_or_uncalibrated','retrieved':docs,'recommendations':[{'category':c,'text':RECOMMEND[c],'source_ids':[d['id'] for d in docs if d['category']==c and d.get('approved')]} for c in a.intents],'summary':'; '.join(f'{f.category}.{f.key}: {f.value}' for f in a.facts),'dynamic_address_check':dynamic,'verified_context':r.context.get('verified_context') if r.context.get('identity_status')=='verified' else None}
