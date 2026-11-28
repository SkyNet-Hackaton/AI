"""Optional read-only adapter for Core's synthetic address API.
Never searches clients or trusts user-supplied URLs; uses only deployment config.
"""
import os,httpx
class InternalReader:
    def __init__(self):
        self.base=os.getenv('CORE_BASE_URL','').rstrip('/')
        self.token=os.getenv('CORE_TOKEN_AI','')
    def lookup(self,address):
        if not self.base or not address:return None
        headers={'Authorization':'Bearer '+self.token} if self.token else {}
        try:
            r=httpx.get(self.base+'/v1/demo/availability',params={'address':address},headers=headers,timeout=.5,trust_env=False)
            r.raise_for_status();d=r.json()
            if d.get('synthetic') is not True or d.get('availability') not in ('available','unavailable','unknown'):return None
            return {k:d.get(k) for k in ('address','availability','max_speed_mbps','source','synthetic')}
        except (httpx.HTTPError,ValueError,TypeError,AttributeError):return None
