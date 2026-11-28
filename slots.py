import re
from models import Analysis, Fact
from negation import denied_intents

class SlotExtractor:
    """Conservative explicit slot patterns, derived from Core integration fixtures."""
    def analyze(self,text,context,mode,allowed_actions):
        t=text.lower().replace('ё','е'); intents=[]; facts=[]
        denied=denied_intents(text)
        def add(c):
            if c not in denied and c not in intents: intents.append(c)
        def fact(c,k,v,e=None):
            if len(v)<=500 and len(e or text)<=1000: facts.append(Fact(category=c,key=k,value=v,evidence=e or text))
        # "Хочу интернет мощнее" is a request for more speed, not a commercial
        # proposal and not an empty phrase. Require both an upgrade word and a
        # request cue so "у меня мощный интернет" is not misread as a symptom.
        speed_up=bool(
            re.search(r'мощн|скорост|быстр|усил|ускор|повыс|увелич|побольше|побыстрее',t)
            and re.search(r'хоч|хотел|нужн|надо|можно|сдела|подключ|перей|переход|повыс|увелич|усил|ускор|дайте|добав',t)
            and not re.search(r'роутер|маршрутизатор|оборудован|приставк',t))
        if re.search(r'не груз|пропада|пропал|нет интернет|не работа|обрыв|сбой|не ловит|отключил|скорост\w* (?:пада|упал|низк)|обрыва|медленн|тормоз|долго груз|плохо груз|буфериз|лагает',t) or speed_up:
            add('technical'); fact('technical','symptom', 'нестабильное соединение' if re.search(r'пропада|обрыв|обрыва',t) else 'низкая скорость' if speed_up or re.search(r'скорост\w* (?:пада|упал|низк)|медленн|тормоз|долго груз|плохо груз|буфериз|лагает',t) else 'нет доступа в интернет')
            if speed_up: fact('technical','goal','сделать интернет быстрее')
        # A money transfer with a billing/account cue is a payment report,
        # not a request to transfer a service or speak to another department.
        transfer_to_account = bool(re.search(r'\bперевод\w*\b|\bперевел\w*\b',t) and re.search(r'на\s+(?:лицевом\s+)?счете|лицевой\s+счет|баланс',t))
        if transfer_to_account or re.search(r'оплат|платеж|деньги|баланс|списан|пополн|задолжен',t):
            add('billing')
            if re.search(r'не дош|не зачис|не отображ|не прош|не поступ',t) or (transfer_to_account and re.search(r'на\s+(?:лицевом\s+)?счете\s+(?:его|денег|суммы)\s+нет\b',t)): fact('billing','payment_status','не зачислен')
            elif re.search(r'на месте|дош|зачислен|вижу|прошел|отображ|поступил',t): fact('billing','payment_status','зачислен')
        if re.search(r'подключ|провести интернет|провести сеть|тариф|новый интернет|интернет на (?:дачу|новый адрес|участок)',t) and not re.search(r'отключил|подключен.*не работа|подключение пропад|тариф.{0,30}(?:прежний|тот же|не менял)|не хочу подключ',t): add('connection')
        if re.search(r'оборудован|роутер|маршрутизатор|приставк',t) and not re.search(r'не работа|пропада|обрыв|не хочу (?:покупать|купить|арендовать).{0,25}(?:роутер|маршрутизатор|оборудован)',t): add('equipment')
        # A standalone television fault is a support/equipment question. Do
        # not force it into the internet flow merely because "телевизор" is
        # also a possible device in an internet report.
        television_fault=bool(
            re.search(r'телевизор|телевиден',t)
            and re.search(r'слом|не включ|не показы|экран|пульт|канал|не работает',t)
            and not re.search(r'интернет|вай[- ]?фай|сеть|связь',t))
        if television_fault:
            add('equipment');fact('equipment','goal',text)
        if re.search(r'коммерческ|предложение для бизнеса',t): add('commercial')
        if re.search(r'оператор|живого человека|сотрудник',t) and not re.search(r'не (?:хочу|нужен|нужна|надо).{0,25}(?:оператор|сотрудник|человек)',t): add('operator')
        device_names=(('телефон','телефон'),('айфон','айфон'),('iphone','айфон'),('смартфон','смартфон'),('ноутбук','ноутбук'),('компьютер','компьютер'),('планшет','планшет'),('телевизор','телевизор'))
        devices=list(dict.fromkeys(value for token,value in device_names if token in t))
        device_fault=bool(
            devices
            and re.search(r'слом|разб|трес|не включ|экран|пульт|канал|не работает',t)
            and not re.search(r'интернет|вай[- ]?фай|сеть|связь',t))
        if device_fault:
            add('equipment');fact('equipment','goal',text)
        if (devices or 'на всех' in t or 'оба устройства' in t) and not device_fault:
            add('technical'); fact('technical','devices',', '.join(devices) if devices else 'все устройства' if 'на всех' in t else 'два устройства')
        if re.fullmatch(r'(?:вай[- ]?фай|wi[- ]?fi)',t.strip(' .!?')):
            add('technical');fact('technical','symptom','проблема с вай-фаем',text)
        if 'со вчера' in t: fact('technical','since','со вчерашнего дня')
        if 'через час' in t and ('встреч' in t or 'созвон' in t): fact('technical','goal','восстановить связь перед встречей через час'); fact('technical','urgency','через час')
        active=context.get('active_category'); pending=context.get('pending_field')
        selected=None
        if re.search(r'с моего|с моей|с интернет|с техничес|сначала интернет',t): selected='technical'
        elif re.search(r'с оплаты|с платеж',t): selected='billing'
        elif re.search(r'с мам|с подключения',t): selected='connection'
        if context.get('state')!='choose_priority': selected=None
        elif selected not in context.get('issues',{}): selected=None
        if selected in denied: selected=None
        if selected: add(selected)
        # An answer to a pending free-text goal is the goal, even when it names a
        # symptom as the reason ("нужен роутер мощнее, потому что интернет медленный").
        # A soft speed complaint used as that reason must not fork a second issue.
        if active and pending=='goal':
            answer=t.strip(' .!'); raw=text.strip(' .!')
            soft=re.search(r'медленн|тормоз|долго груз|плохо груз|буфериз|лагает|скорост\w* (?:пада|упал|низк)',t)
            hard=re.search(r'не груз|пропада|пропал|нет интернет|не работа|обрыв|сбой|не ловит|отключил',t)
            if active!='technical' and soft and not hard and re.search(r'потому что|так как|из-за|поэтому',t) and set(intents)<={active,'technical'}:
                intents=[c for c in intents if c!='technical']
            if (answer and not re.match(r'(?:не знаю|не помню|не скажу|не уверен)',answer)
                    and not (set(intents)-{active,'technical'})):
                fact(active,'goal',raw); add(active)
        # A short response is only interpreted against the pending slot.
        if active and pending=='payment_status' and not any(f.key==pending for f in facts):
            if re.search(r'не (?:знаю|помню|уверен)',t): fact(active,pending,'неизвестно'); add(active)
            elif t.strip(' .!')=='нет' or re.search(r'не (?:виден|вижу|дош|зачис|прош|поступ|отображ)',t): fact(active,pending,'не зачислен'); add(active)
            elif t.strip(' .!')=='да' or re.search(r'виден|зачислен|прошел|поступил|вижу в кабинет',t) or (
                active=='billing' and context.get('state')=='collect' and
                re.fullmatch(r'(?:да[,\s]+|ага[,\s]+)?(?:(?:теперь|уже|сейчас)\s+)?вижу[.!\s]*',t.strip())
            ): fact(active,pending,'зачислен'); add(active)
        if active and pending in ('address','goal','contract','symptom','since') and not intents and t.strip(' .!') not in ('да','нет','не знаю','не помню','не скажу'):
            fact(active,pending,text); add(active)
        if active and pending=='address' and re.search(r'\d',t) and not any(f.key=='address' for f in facts): fact(active,'address',text); add(active)
        if active and pending=='devices' and not devices and t.strip(' .!') in ('не знаю','не помню'): fact(active,'devices','неизвестно'); add(active)
        if active and context.get('state')=='confirm' and re.search(r'дом|улиц|адрес|квартир',t) and re.search(r'\d',t):
            old=context.get('issues',{}).get(active,{}).get('facts',{}).get('address',{}).get('value','')
            correction=re.search(r'дом\s+(\d+[а-яa-z]?)',text,re.I)
            if correction and old and 'улиц' not in t and 'квартир' not in t:
                value=re.sub(r'(дом\s+)\d+[а-яa-z]?',lambda m:m.group(1)+correction.group(1),old,flags=re.I)
            else: value=text
            fact(active,'address',value); add(active)
        answer_id=None
        if re.search(r'как оплатить|способы оплаты',t): answer_id='payment_methods'
        elif 'как подключить' in t: answer_id='connection_info'
        facts=[f for f in facts if f.category in intents]
        if answer_id=='connection_info' and 'connection' not in intents: answer_id=None
        return Analysis(intents=intents,confidence=.92 if intents or selected else .35,action_confidence=.92 if intents or selected else .35,action='answer' if answer_id else 'collect' if intents else 'clarify',selected_category=selected,facts=facts,answer_id=answer_id)
