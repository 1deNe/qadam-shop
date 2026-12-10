# 12-ЗС: табиғи тілдегі сұрақ бойынша есеп

`django2` ішіндегі Qadam дүкеніне жаңа `reports` қолданбасы қосылды.
Негізгі дүкеннің клиенттері, тапсырыстары, қоры мен балансы өзгертілмейді.
Есепте екі дерек көзі бар: нақты дүкен және бөлек синтетикалық оқу деректері.

## Сайтта тексеру

1. `start.ps1` іске қосыңыз. PostgreSQL қызметі жұмыс істеуі керек.
2. http://127.0.0.1:8020/login/ арқылы бұрынғы қызметкер/админ аккаунтына кіріңіз.
3. Жеке кабинеттегі **ЖИ есептері** сілтемесін немесе http://127.0.0.1:8020/report/ ашыңыз.
4. «Деректер көзі» ішінен «Нақты дүкен» немесе «Оқу деректері» таңдаңыз.
   «Клиенттер саны қанша?» сұрағын енгізіп, «Есеп алу» басыңыз.
   50 саны тек оқу деректеріне қатысты; нақты дүкенде сайттың non-staff клиенттері саналады.
5. API кілті дұрыс және аккаунт лимиті жеткілікті болса, SQL мен нәтиже кестесі шығады.
6. «Дерекқорды өшір» сияқты сұраныс нәтижесінде қауіпті SQL орындалмайды.
7. `/admin/reports/querylog/` бетінде сұрақ, SQL, қате және уақыт сақталады.

Бұл бет тек staff аккаунттарына ашылады. Қарапайым сатып алушы есептерді көрмейді.
Бұрынғы аккаунт парольдері өзгертілмеген.

## Groq тегін API қосылымы

Жергілікті `.env` ішінде:

```dotenv
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-120b
LLM_API_KEY=your-own-api-key
LLM_TIMEOUT=120
```

Кілтті чатқа, Git-ке немесе есепке қоспаңыз. Groq Free тарифінің сұраныс/токен
лимиттері бар. Кілтті тек `LLM_API_KEY` жолына қойыңыз; `DB_PASSWORD` базаға арналған.
OpenAI қолданғыңыз келсе, адрес пен модельді OpenAI мәндеріне ауыстыруға арналған құрал:

```powershell
.\.venv\Scripts\python.exe tools\configure_openai.py
```

Содан кейін серверді қайта іске қосыңыз. Код API кілтін, дерекқор паролін және
нәтиже кестесін API промптына қоспайды. Провайдерге жіберілетіні: таңдалған дерек көзінің
бағандары/байланыстары, жалпы есеп ережелері, бірнеше үлгі және жазылған сұрақ.
Нақты дүкен сұрағындағы белгілі логиндер API алдында `__person_1__` сияқты
бүркеншік мәндерге ауысады; SQL келген соң логин жергілікті түрде қайтарылады.
Нақты жіберілетін мәтін: `results_lab12/outbound_prompt_preview.txt`.

Chat Completions temperature=0 параметрімен қолданылады, өйткені тапсырма
OpenAI-үйлесімді API мен Ollama-ға ортақ интерфейсті талап етеді. Модель жауабы
дерекқорға автоматты сенімді SQL ретінде қабылданбайды.

## Қосылған файлдар

| Бөлік | Файл |
| --- | --- |
| Оқу модельдері, сұраныс журналы | `reports/models.py` |
| Схема және бизнес-ережелер | `reports/schema.py` |
| Екі промпт | `reports/prompts.py`, `reports/llm.py` |
| SQL AST тексеру және read-only орындау | `reports/guard.py` |
| Форма, бет және шаблон | `reports/forms.py`, `reports/views.py`, `reports/templates/reports/report.html` |
| 10 эталон сұрақ | `reports/golden.json` |
| Нәтиже салыстыру | `reports/evaluation.py`, `evalsql` командасы |
| PDF есеп | `tools/build_lab12_report.py` |

## Деректер және қауіпсіздік

- 50 клиент, 30 тауар, 500 тапсырыс, 5 қала, соңғы 90 күн.
- Seed 42, күндерді салыстыруға reference date сақталады: 19.11.2026.
- Статустар: paid 70%, new 20%, cancelled 10% ықтималдықпен жасалады.
- `seed_reports` қайталанса, бар оқу деректерін өзгертпейді.
- Есепке тек `reports_customer`, `reports_product`, `reports_order`, `reports_orderitem` рұқсат.
- SQL AST кестелерді, бағандарды, функцияларды, CTE және SELECT құрылымын тексереді.
- DML/DDL, бірнеше сұраныс, system/auth кестелері, қауіпті функциялар бұғатталады.
- LIMIT автоматты қосылады және 100-ден асырылмайды.
- `qadam_report_ro` PostgreSQL рөлі тек осы төрт кестені SELECT жасайды.
- Әр есеп read-only транзакцияда, 3 секундтық statement timeout арқылы орындалады.
- QueryLog негізгі Django қосылымымен бөлек жазылады; LLM оған қол жеткізе алмайды.

PostgreSQL қолданылғандықтан, дәрістегі SQLite date() мысалдары PostgreSQL
DATE_TRUNC және INTERVAL түріне бейімделді. SQLite-қа көшу немесе дүкенді қайта құру қажет емес.

## Қайталап орындау

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_reports --as-of 2026-11-19
.\.venv\Scripts\python.exe manage.py setup_report_reader
.\.venv\Scripts\python.exe manage.py check_report_security
.\.venv\Scripts\python.exe manage.py test store reports --keepdb --noinput -v 2
.\.venv\Scripts\python.exe manage.py evalsql --variant both --delay 15
.\.venv\Scripts\python.exe tools\build_lab12_report.py
```

Соңғы тексеруде 64 тест жеке `test_lab12_live_20261119` базасында өтті
(`results_lab12/tests_live.txt`). Алғашқы 56 тесттің нәтижесі `tests.txt` ішінде сақталған.
Негізгі база: `lab9_shop`. Тест базасы --keepdb арқылы сақталады.
PostgreSQL іске қосылмаса, тек AST/форма тесттерін интернетсіз орындауға болады:

```powershell
.\.venv\Scripts\python.exe manage.py test reports.tests.GuardTests reports.tests.ReportViewTests --settings=config.test_reports_sqlite
```

Бұл SQLite тексеруі PostgreSQL read-only және параллельдік тесттерін алмастырмайды.

## Бағалау

3 оңай, 4 орташа, 3 қиын сұрақ бар. `evalsql` әр нұсқа үшін нақты API-ға 10
сұраныс жібереді. Бағалау сұрақтары few-shot мысалдарына қосылмаған.
Нәтижелер Counter арқылы ретсіз салыстырылады, қайталанатын жолдар ескеріледі.
Әр нұсқаның дәлдігі = дұрыс нәтижелер / 10. Mock тестінің жауабы нақты LLM
дәлдігі ретінде жазылмайды. Өлшем жасалмаса, PDF ішінде «Өлшенбеді» деп көрсетіледі.
Провайдер қатесінде өлшем тоқтап, аяқталған сұрақтар сақталады. Қалғанын жалғастыру:
`python manage.py evalsql --variant both --delay 20 --resume`.

## Нақты дүкен есебі

`/report/` алғаш ашылғанда «Нақты дүкен» таңдалады. Мысалдар:

- `nura деген адамның қолжетімді ақшасын көрсет.`
- `Соңғы 1 айда қанша клиент тіркелді?`
- `Клиенттердің логинін және қолжетімді балансын көрсет.`
- `Қорда бар тауарлардың атауын және санын көрсет.`

`reports_live_customer` view-ы non-staff пайдаланушылардың id, username,
date_joined, city, balance бағандарын ғана ашады. Balance — `store_account.balance`
ағымдағы мәні; шот жоқ болса NULL қайтарылады. Бұл дүкеннің оқу әмияны, банк шоты емес.
`reports_live_product/category/purchase/item` тауарлар мен тапсырыстарды оқиды.
Деректер көшірілмейді: әмиян немесе тапсырыс өзгерсе, келесі сұрақ ағымдағы мәнді оқиды.
Read-only рөліне осы view-ларға SELECT беріледі; raw `auth_user`/`store_account`
кестелеріне рұқсат берілмейді. Пароль, email, телефон, мекенжай view-ларда жоқ.
Нақты дүкенде `paid` статусы жоқ; wallet төлемі және cancelled емес тапсырыстар
төленген ретінде есептеледі. COD төлемінің нақты алынуы базада сақталмайды.
Оқу бағалауы бұрынғыдай training көзімен жұмыс істейді; 30%/70% осы оқу жиынына қатысты.

Код жаңартылғаннан кейін серверді Ctrl+C арқылы тоқтатып, `start.ps1` қайта іске қосыңыз.
Қауіпсіз live view-лар `reports/migrations/0002_live_shop_views.py` арқылы жасалады.
Сыртқы сынақта жіберілетін мәтін: `results_lab12/outbound_live_preview.txt`.

Тапсыру файлдары:

- жоба коды (`.env`, `.venv`, `backups/`, `tmp/` қоспай);
- `results_lab12/tests.txt`, `security.json`, `data_preservation.json`;
- нақты өлшем жасалғаннан кейін `evaluation.json` және `evaluation.csv`;
- `output/pdf/12ZS_Qadam_report.pdf`.

Бастапқы код пен PostgreSQL базасының толық сақтық көшірмелері `backups/` ішінде.
Браузер/терминал скриншоттарын қорғауда өзіңіз түсіре аласыз: `/report/` нәтижесі,
`check_report_security` шығысы және `evalsql` нәтижесі.

Ресми құжаттама:
[OpenAI quickstart](https://developers.openai.com/api/docs/quickstart),
[GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini),
[Psycopg transactions](https://www.psycopg.org/psycopg3/docs/basic/transactions.html),
[SQLGlot scope analysis](https://sqlglot.com/sqlglot/optimizer/scope.html).

Groq: [OpenAI compatibility](https://console.groq.com/docs/openai),
[Free plan limits](https://console.groq.com/docs/rate-limits).

## Нақты өлшеу нәтижесі (19.11.2026)

Groq `openai/gpt-oss-120b`, temperature=0: baseline 3/10 (30%), improved 7/10 (70%).
20 сұрақ-нұсқа жұбы толық өлшенді. Екінші промпттағы №5, №6, №10 сұрақтар
қосымша ID бағанына байланысты қатаң нәтиже салыстыруынан өтпеді.
Нақты staff POST тексеруі: SQL құрылды, клиенттер саны 50 болып шықты, QueryLog сақталды.
`results_lab12/report_form.png` және `report_result.png` — интерфейс скриншоттары.
