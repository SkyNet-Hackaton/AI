"""Conservative clause-scoped rejection of elective requests, not fault negation."""
import re

TOPICS = {
    'connection': r'тариф\w*|подключ\w*|монтаж\w*|провести\s+(?:интернет|сеть)',
    'equipment': r'роутер\w*|маршрутизатор\w*|приставк\w*|оборудован\w*',
    'operator': r'оператор\w*|сотрудник\w*|жив\w*\s+человек\w*',
}
# Explicit rejection only. Do not apply to billing or technical: "не работает"
# and "не дошел" are positive evidence for those categories.
# The leading word boundary matters: without it "мне надо" and "мне нужен"
# read as "не надо"/"не нужен" and reject a legitimate equipment request.
REJECT = r'\bне\s+(?:хочу|хотим|буду|будем|планирую|планируем|собираюсь|собираемся|нуж(?:ен|на|но|ны)|надо|требуется|интересует|интересуют|меняю|меняем)\b|\b(?:не\s+нуж(?:ен|на|но|ны)|не\s+интересует)\b'
KEEP = r'\b(?:прежн\w*|тот\s+же|та\s+же|не\s+менял\w*)\b'
CLAUSE = re.compile(r'[,;.!?\n]+|\s+(?:а|но|зато|однако|только|при\s+этом)\s+')

def denied_intents(text):
    clauses = [c.strip() for c in CLAUSE.split(text.lower().replace('ё','е')) if c.strip()]
    rejected, positive = set(), set()
    for clause in clauses:
        for category, topic in TOPICS.items():
            if not re.search(topic, clause):
                continue
            # Match nearby topic and refusal in either word order. Distances
            # are intentionally bounded; this is not a general language parser.
            neg = re.search(r'(?:'+REJECT+r').{0,48}(?:'+topic+r')|(?:'+topic+r').{0,48}(?:'+REJECT+r')', clause)
            if category == 'connection' and re.search(r'тариф\w*.{0,35}'+KEEP, clause):
                neg = True
            if neg:
                rejected.add(category)
            else:
                positive.add(category)
    return rejected - positive
