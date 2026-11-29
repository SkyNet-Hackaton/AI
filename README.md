# SkyNet AI Module v0.3

> Быстрый старт всего стека (Core + AI + CRM + голосовая страница /call без Docker):
> см. [Integration README, «Быстрый старт без Docker»](https://github.com/SkyNet-Hackaton/Integration#быстрый-старт-без-docker-браузерный-голосовой-канал-10-минут).

Самостоятельный сервис интеллектуального анализа для Core v0.4 (SkyNet Signal / Olsia). **Учебный контур, только вымышленные данные.**

## Обновление v0.3 — защита явных фактов и диагностика

Jev и LLM остаются подключены. Если детерминированный слой распознал явное намерение или контекстный ответ, при конфликте с облаком используется локальная политика; согласованные уверенные решения Jev остаются облачными. LLM не заменяет явные факты противоречивыми или дополнительными неподтвержденными значениями на таких репликах. В неоднозначных репликах сохраняется исходный облачный маршрут. Локальная оценка 0.92 — эвристика политики, не вероятность Jev и не эмпирическая точность. Пороги 0.90/0.60 соответствуют стандартным настройкам Core v0.4. Регулярные выражения не гарантируют семантическую корректность на новых репликах.

`/v1/inspect`: `backend` показывает факт успешного вызова/ошибку провайдера, `decision_source` — источник принятого предложения (`jev`, `llm`, `local_policy`), `guard_reason` — причина применения политики, `cloud_decision` — исходные оценки и действие облака до применения политики. Контракт `/v1/analyze` не меняется. `check_provider.py` проверяет доступность провайдера, не качество его решения. Таймауты не увеличены. Для этого учебного контура пользователь подтвердил доступность GPT-4.1 Mini, но не стабильность; используйте `LLM_MODEL=openai/gpt-4.1-mini` и `LLM_TIMEOUT=3.5` в существующем .env.

Повторные acceptance-тесты с реальным облаком (временная БД, подсчет источников решения):

```bash
docker compose -f compose.integration.yaml run --rm --no-deps -T \
  -v "$HOME/skynet-core-v02/qa:/qa:ro" \
  -v "$PWD/check_core.py:/check_core.py:ro" core python /check_core.py
```

## Обновление v0.2 — OpenRouter

Один ключ для двух моделей, разные API: Jev (`POST https://openrouter.ai/api/alpha/decisions`) и генеративная LLM (`POST https://openrouter.ai/api/v1/chat/completions`). Официальное описание Jev: https://openrouter.ai/typesafe/jev-1.14 и https://openrouter.ai/blog/tutorials/how-to-use-jev/. Контракт `/v1/analyze` не изменён; Core v0.4 не требует обновления. Только синтетические данные.

В уже существующий `.env` добавьте или отредактируйте строки (не дублируйте параметры):

```dotenv
OPENROUTER_API_KEY=ваш_ключ
JEV_PROVIDER=openrouter
OPENROUTER_JEV_MODEL=typesafe/jev-1.14
JEV_TIMEOUT=2.8
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=google/gemini-2.5-flash-lite
LLM_API_KEY=
LLM_TIMEOUT=3.0
TYPESAFE_API_KEY=
```

`JEV_PROVIDER=auto` выбирает OpenRouter при наличии общего ключа, иначе прямой TypeSafe при наличии его ключа; `local` принудительно отключает облачный классификатор. `typesafe` сохраняет прежний прямой API. `OPENROUTER_JEV_MODEL` используется только через OpenRouter; `JEV_MODEL` только для прямого TypeSafe. При заданном OpenRouter-ключе пустые `LLM_BASE_URL` и `LLM_MODEL` используют OpenRouter и Gemini Flash-Lite по умолчанию. Общий ключ не передаётся на сторонний или локальный URL. Чтобы отключить облачную LLM полностью, очистите ключ OpenRouter и настройки LLM. Чтобы подключить локальную LLM вместо облачной, укажите локальный URL и ID модели. Никаких реальных данных клиентов.

Для проверки на машине с уже установленным Docker не требуется локальная `.venv`:

```bash
docker compose -f compose.integration.yaml config --quiet
docker compose -f compose.integration.yaml up -d --build ai
curl -fsS http://127.0.0.1:8001/health
curl -fsS http://127.0.0.1:8000/health/ready
docker compose -f compose.integration.yaml exec ai python check_provider.py jev
docker compose -f compose.integration.yaml exec ai python check_provider.py llm
```

Ожидаемые backend при успешных реальных запросах: `openrouter_jev` и `generative_llm`. `provider_error` — безопасная диагностика (`http_401`, `http_429`, `timeout`, `network_error` и др.); `local_after_jev_error` или `local_after_provider_error` означает резервный режим, а не успешный облачный вызов. Проверка `/health` показывает конфигурацию, но не доказывает, что провайдер ответил. `check_provider.py` завершается ненулевым кодом при fallback. Ключи не печатаются. Запросы диагностики платные согласно условиям OpenRouter. Реальные вызовы из этой среды не проверялись.

Тесты без облачных вызовов (в Docker):

```bash
docker compose -f compose.integration.yaml exec ai env OPENROUTER_API_KEY= TYPESAFE_API_KEY= LLM_BASE_URL= LLM_MODEL= LLM_API_KEY= AI_TOKEN= JEV_PROVIDER=auto python -m unittest discover -s tests -v
```

31 тест: 21 исходный и 10 новых проверок адаптеров, ошибок и резервных режимов. Отдельно 24/24 синтетических реплики, 10/10 контекстных регрессий, 16/16 сценариев Core через HTTP (локальный классификатор). OpenRouter проверен на имитированном HTTP-ответе; точность, задержки и качество настоящих моделей требуют отдельного прогона. Порог 90% не является гарантией точности. Jev и LLM могут расходиться с детерминированным извлечением фактов; в v0.3 явные локальные факты и намерения защищаются отдельной политикой (см. ниже). Реальные ответы RAG по-прежнему не озвучиваются автоматически: Core принимает только согласованные источники и шаблонные ответы.

## Что реализовано

- `/v1/analyze` — точный контракт `Analysis` Core v0.4; режимы `jev` и `llm`, без дополнительных полей. Оркестратор Core сам решает, когда переключаться между режимами.
- `/v1/inspect` — диагностика: тот же Analysis, фактически выбранный backend, оценки всех категорий, найденные документы, резюме текущих фактов, рекомендации, проверенный контекст (если передан Core). Не является контрактом Core.
- Локальный функциональный аналог JEV: обучаемый TF-IDF (символьные n-граммы) + One-vs-Rest Logistic Regression; 84 синтетических обучающих реплики, 7 категорий. Консервативный слой извлечения слотов и контекстных ответов; несколько потребностей. Это не модель Jev и не точное воспроизведение System One.
- Опциональный адаптер нативного Jev TypeSafe (HTTP, typed Noul для намерений и Choice для действия). При отсутствии ключа используется локальный классификатор. Нативный API пока проверен только на имитированном ответе.
- Опциональная генеративная LLM через OpenAI-compatible `/v1/chat/completions`: смена URL, модели, ключа через переменные окружения, в том числе локальный llama.cpp. Без настроенной модели — локальный режим, без имитации генерации. При отказе провайдера — локальный fallback. Запрос содержит найденные документы, Few-shot, текущий контекст и правила.
- Лексический RAG (TF-IDF + cosine similarity, 7 материалов, из них 2 согласованных в Core ссылки, остальные демонстрационные). Внешние векторные embeddings, реальная корпоративная база и её полнота пока не проверены. Синтетические цены и условия не являются предложениями SkyNet. Только два согласованных ID могут попасть в Core.
- Валидация полей, дословного evidence, выбранного действия, ID источников. Проверка дословной цитаты сама по себе не доказывает истинность интерпретации. Core дополнительно контролирует разрешения, подтверждение, маршрутизацию и озвучивание.
- Опциональная read-only интеграция с `/v1/demo/availability` Core для адреса, распознанного при обработке реплики в режиме LLM; контекст договора приходит из Core после учебной верификации. AI не ищет клиента сам, не назначает визиты и не меняет базу данных.
- Раздельные наборы: `data/train.json`, `data/fewshot.json` (6 примеров), `data/holdout.json` (24 отдельные реплики), `data/context_holdout.json` (10 контекстных проверок; после исправлений — регрессия). `docs/` содержит отчёты, включая первый неуспешный прогон контекстных проверок.

## Запуск Core + AI в Docker Compose (предпочтительно)

На компьютере должен быть уже загружен Core v0.4 (коммит `e42504e` или совместимая версия). Разместите каталог AI рядом с `~/skynet-core-v02`. Если Core в другом месте — задайте `CORE_CONTEXT=/абсолютный/путь` в `.env`. Остановите прежний Core/Mock AI, если порты 8000/8001 заняты.

```bash
cd ~/skynet-ai-v01
[ -f .env ] || cp .env.example .env
docker compose -f compose.integration.yaml config --quiet
docker compose -f compose.integration.yaml up --build -d
docker compose -f compose.integration.yaml ps
curl -fsS http://127.0.0.1:8001/health
curl -fsS http://127.0.0.1:8000/health/ready
```

AI Swagger: http://127.0.0.1:8001/docs ; Core Swagger: http://127.0.0.1:8000/docs. Compose создаёт отдельный том `integration-core-data`, не использует прежнюю БД. По умолчанию авторизация выключена только для изолированной локальной демосети. Для включения ролей Core и токена AI см. Core `docs/infrastructure.md`; `AI_TOKEN` задаётся одинаковым для двух сервисов. CORS для CRM на 3000 предусмотрен в integration compose.

Тест анализа:

```bash
curl -fsS http://127.0.0.1:8001/v1/inspect \
  -H 'Content-Type: application/json' \
  -d '{"text":"После оплаты опять нет интернета","mode":"jev","context":{},"allowed_actions":["clarify","collect","answer","handoff"]}'
```

Ожидаются `technical` и `billing`; backend `local_classifier_and_slots`, если ключ Jev не настроен. Модель классификации обучается при запуске сервиса, интернет для обучения не нужен. Первый запуск Docker потребует скачивания зависимостей.

### Запуск только AI

```bash
docker compose up -d --build
```

### Без Docker

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python evaluate.py
.venv/bin/python evaluate_context.py
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8001
```

В другом терминале:

```bash
cd ~/skynet-core-v02
AI_URL=http://127.0.0.1:8001/v1/analyze \
AI_HEALTH_URL=http://127.0.0.1:8001/health \
CORE_DB=ai-integration-demo.sqlite3 \
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Для реальной LLM при запуске без Docker экспортируйте настройки в shell (файл `.env` автоматически читает Compose, но не обычный Uvicorn). Для чтения демо-доступности адреса задайте AI `CORE_BASE_URL=http://127.0.0.1:8000`.

## Настоящие модели

LLM: в локальном `.env` укажите `LLM_BASE_URL` (базовый URL совместимого API, обычно заканчивается `/v1`), `LLM_MODEL` (точный ID доступной модели), `LLM_API_KEY` (для облака). Например для локального llama.cpp из Docker: `LLM_BASE_URL=http://host.docker.internal:8080/v1`, если сервер доступен из контейнера; ID получите из `/v1/models`. Для русскоязычного диалога используйте instruction-tuned модель, а не исключительно кодовую. Провайдер должен поддерживать JSON mode. Не публикуйте секреты, не передавайте настоящие данные клиентов. 

Jev (если есть доступ): `TYPESAFE_API_KEY=...`, `JEV_URL=https://api.typesafe.ai/v1/systemone`, `JEV_MODEL=jev-latest` (при наличии доступа можно указать конкретный поддерживаемый ID). После изменения `.env` повторно запустите Compose.

```bash
docker compose -f compose.integration.yaml up -d --force-recreate ai
docker compose -f compose.integration.yaml exec ai python check_provider.py llm
docker compose -f compose.integration.yaml exec ai python check_provider.py jev
```

Эти проверки успешны только при фактическом ответе выбранного провайдера, а не fallback. `/health` показывает наличие конфигурации, не гарантирует успешность вызова LLM/Jev. Core ограничивает время каждого AI HTTP-запроса четырьмя секундами; адаптер LLM использует HTTPX timeout 3 с по умолчанию (не строгий end-to-end deadline), а Jev — 2.8 с. Медленные модели могут не успеть и потребуется согласованная настройка Core/адаптера; не считать timeout доказательством качества модели.

## Приёмка Core + AI

Для учебной демонстрации с приоритетом облачной модели задайте
`CORE_LLM_FIRST=1` и `CORE_LLM_TIMEOUT=15` в окружении Core или Compose.
По умолчанию Core сначала пробует JEV. При приоритете LLM JEV остаётся
резервом, а диалог, согласие и создание карточки контролирует Core.
Для звонка с этим режимом задайте в окружении Voice `SKYNET_CORE_TIMEOUT=18`.

Запустить из Core только на новой учебной базе (скрипт пишет обращения):

```bash
cd ~/skynet-core-v02
.venv/bin/python -m qa.acceptance --url http://127.0.0.1:8000 --allow-write --output qa-ai-integration.json
```

Эталонная интеграционная проверка выполнялась через два отдельно запущенных HTTP-процесса: Core v0.4 и данный AI с локальным классификатором; 16/16 сценариев. Два официальных кейса входят в набор. Это не тест голоса и не проверка настоящей генеративной модели. Отчёты в `docs/core-acceptance.*`.

## Метрики / ограничения

- 21 автоматический тест; 24/24 реплик отдельной синтетической выборки; 10/10 контекстных регрессионных проверок после исправления (до исправления 4/10). Наборы созданы в рамках одной разработки, не являются репрезентативной независимой выборкой реальных звонков.
- `intent_probabilities` — некалиброванные оценки обученного локального классификатора. `confidence` Core при явных шаблонах может быть эвристическим 0.92, при ML-предсказании — score; `action_confidence` локально тоже эвристика. Это не доказанная вероятность корректности. Пороги 0.90/0.60 предварительные. Jev adapter использует оценки провайдера, LLM — самооценки, которые также нужно проверять.
- `suggested_reply` и расширенное резюме/рекомендации не используются Core для автоматического свободного озвучивания. Core поддерживает только 2 утверждённых ответа `payment_methods`, `connection_info`; окончательное резюме карточки строится Core. При интеграции полной корпоративной базы нужно расширить реестр источников и безопасный контракт ответов, а не обходить валидацию.
- Тарифы, оборудование, адресная база синтетические; отсутствуют API свободных окон монтажника и полной истории клиента. Реальный контракт/личность и полномочия остаются на стороне Core. Нет реальных API SkyNet.
- Docker Compose подготовлен и YAML разобран, но Docker runtime отсутствовал в тестовой среде. HTTP интеграция проверена без контейнеров. Живые Jev/LLM и полный голосовой конвейер предстоит проверить локально.
- Демонстрационный сервис нельзя выставлять в интернет. Для пилота нужны реальная авторизация, TLS, контроль данных, мониторинг, независимые данные и калибровка.

## Исследованные подходы

- Нативный Jev: https://docs.typesafe.ai/ (официальная документация; прямой доступ к ней в среде проверки не подтвердился), описание typed API: https://typesafe-ai.com/ (независимый ресурс); интеграция реализована по опубликованному описанию API, требуется live-проверка.
- Локальный вариант: scikit-learn TF-IDF + логистическая регрессия (лёгкий, CPU, требует данных, не эквивалентен модели Jev). Возможное развитие — мультиязычный BERT/encoder с multi-label head и калибровкой; это исследовательская альтернатива, здесь не реализована.
- Генерация: OpenAI-compatible API, локальная альтернатива llama.cpp: https://github.com/ggml-org/llama.cpp/tree/master/tools/server ; смена URL/ID модели без переписывания Core.

### v0.4.0 candidate — Jev criteria and cloud quality benchmark

- More explicit independent-intent criteria and context/action descriptions for Jev. No changes to the Decision Guard or Core thresholds.
- Four non-approved case guidance documents (from the hackathon brief), three additional synthetic few-shot examples. Only the existing two FAQ IDs remain approved for spoken answers; no new verified tariff data or live integrations.
- `python evaluate_cloud.py --mode jev` and `--mode llm`: 12 synthetic evaluation utterances, disjoint from training/few-shot text; reports raw intent and action exact matches, final exact matches, errors, guard usage, and latency. Raw denominator is successful cloud responses, final denominator is all cases. Each invocation makes 12 provider calls when configured. The evaluation action label for explicit operator requests is `handoff`; Core also handles operator requests directly, so action scores are diagnostic, not equivalent to acceptance outcomes.
- Local regression: 42 unit tests; original holdout 24/24; contextual 10/10; Core acceptance 16/16 using an in-process adapter with providers disabled. New 12-case set, local baseline: 9/12 exact intent matches (B01, B09, B12 fail); 9/12 action matches. This exposes generalization gaps and is not a production accuracy estimate. Real v0.4 cloud results remain unverified.

### v0.5.0 — safety and negation regression candidate

- Clause-scoped explicit refusals for elective connection, equipment and operator requests. Both word orders are covered. Refusal does not erase payment/fault evidence; the heuristic is not a general Russian negation parser.
- The guard prevents a denied intent from being restored by cloud or statistical inference. Raw cloud scores remain available for evaluation.
- Payment status, contract and address facts from cloud output require matching local extraction. Unsupported values are dropped. This deliberately favors conservative clarification over unsupported extraction.
- Synthetic tariff and equipment prices are excluded from the generative prompt. RAG inspection still shows these documents as synthetic and unapproved.
- API `suggested_reply` now uses local safe templates or the approved FAQ text, not arbitrary cloud text. Core still owns spoken replies. This does not constitute complete prompt-injection protection.
- Existing HTTP contract and Core thresholds are unchanged. No new real SkyNet data, history API or installation scheduling API are claimed in this release.
- Local verification: 49 unit tests, 24/24 legacy holdout, 10/10 context cases and 16/16 Core v0.4 acceptance scenarios (in-process local AI adapter). Live cloud verification pending. B12 is now a regression case, not unseen evidence of model accuracy.

## v0.6: контекстный fallback и проверка без облака

Короткие ответы «Да, теперь вижу», «Уже вижу» интерпретируются как слова абонента о зачислении платежа только при сборе поля `billing.payment_status`. Это не подтверждение факта по банковскому или внутреннему API. Неоднозначное «Вижу ошибку» не подтверждает зачисление. Сочетание денежного перевода и указания на счёт также распознаётся в локальном режиме, без подтверждения учётными данными.

`python evaluate_cloud.py --mode llm --local-only` отключает оба облачных адаптера в отдельном процессе и проверяет те же 12 синтетических реплик без расходования API-ключа. После исправления B01, B09 и B12 этот набор является регрессионным, а не независимым тестом. Действующий сервер и его конфигурация не изменяются.

Ограничения: HTTPX timeout по сетевым операциям не гарантирует общий deadline; Core по-прежнему использует 4 секунды на AI-вызов. Реальные API истории обращений и окон монтажников не предоставлены. Новых утверждённых ответов и тарифов эта версия не добавляет.
