"""Build a PDF using measured results only; missing LLM runs are marked unmeasured."""
import json
from pathlib import Path
from html import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT/'output/pdf/12ZS_Qadam_report.pdf'
OUTPUT.parent.mkdir(parents=True,exist_ok=True)
pdfmetrics.registerFont(TTFont('Arial',r'C:\Windows\Fonts\arial.ttf'))
pdfmetrics.registerFont(TTFont('Arial-Bold',r'C:\Windows\Fonts\arialbd.ttf'))
pdfmetrics.registerFontFamily('Arial',normal='Arial',bold='Arial-Bold')
styles=getSampleStyleSheet()
for name in ['Normal','BodyText','Title','Heading1','Heading2','Heading3']:
    styles[name].fontName='Arial'
styles['BodyText'].fontSize=10.2;styles['BodyText'].leading=15
styles['Title'].fontSize=28;styles['Title'].leading=34;styles['Title'].alignment=TA_LEFT
styles['Heading1'].fontSize=19;styles['Heading1'].leading=25
styles['Heading2'].fontSize=13;styles['Heading2'].leading=19
styles.add(ParagraphStyle(name='Small',fontName='Arial',fontSize=8.2,leading=12))
styles.add(ParagraphStyle(name='TableText',fontName='Arial',fontSize=8.5,leading=12))
styles.add(ParagraphStyle(name='CodeText',fontName='Arial',fontSize=8.4,leading=12,textColor=colors.HexColor('#27304b')))

def p(text,style='BodyText'):
    return Paragraph(text,styles[style])

def table(rows,widths):
    rendered=[[p(escape(str(cell)),'TableText') for cell in row] for row in rows]
    t=Table(rendered,colWidths=widths,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([
        ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#ecebff')),
        ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),9),
        ('RIGHTPADDING',(0,0),(-1,-1),9),('TOPPADDING',(0,0),(-1,-1),8),
        ('BOTTOMPADDING',(0,0),(-1,-1),8),
        ('LINEBELOW',(0,0),(-1,0),0.7,colors.HexColor('#5144e5')),
        ('LINEBELOW',(0,1),(-1,-1),0.3,colors.HexColor('#e0e3eb'))]))
    return t

evaluation_path=ROOT/'results_lab12/evaluation.json'
evaluation=json.loads(evaluation_path.read_text(encoding='utf-8')) if evaluation_path.exists() else {}
golden=json.loads((ROOT/'reports/golden.json').read_text(encoding='utf-8'))
security_path=ROOT/'results_lab12/security.json'
security=json.loads(security_path.read_text(encoding='utf-8')) if security_path.exists() else []
story=[p('12-ЗС · ДЕРЕКҚОР ЖӘНЕ ЖАСАНДЫ ИНТЕЛЛЕКТ','Small'),Spacer(1,24),
       p('Табиғи тілдегі<br/>сұрақ бойынша есеп','Title'),Spacer(1,10),
       p('Qadam Django дүкенінің жалғасы · 19 қараша 2026'),Spacer(1,24),
       p('Мақсат','Heading2'),p('Пайдаланушының қазақша немесе орысша сұрағынан SQL құрып, оны тексеріп, дерекқорға тек оқу режимінде орындау. Нәтиже SQL мәтінімен және кестемен көрсетіледі.'),Spacer(1,14),
       p('Жобаға қосылған мүмкіндіктер','Heading2'),
       table([
           ['Бөлік','Іске асыру'],
           ['/report/','Қызметкерге арналған форма, SQL, нәтиже, бос нәтиже және қате хабарлары'],
           ['reports.llm','OpenAI-үйлесімді API / Ollama, temperature=0, екі промпт'],
           ['reports.guard','SQL AST, кесте/баған/функция тізімі, бір SELECT, LIMIT 100'],
           ['PostgreSQL','Бөлек SELECT рөлі, read-only транзакция, 3 секунд шегі'],
           ['QueryLog','Сұрақ, SQL, қате, пайдаланушы, жол саны, уақыт; Django admin'],
           ['Бағалау','10 эталон сұрақ; нәтижелердің ретсіз мультжиынын салыстыру']
       ],[110,405]),Spacer(1,17),
       p('Деректерді сақтау','Heading2'),
       p('Негізгі дүкеннің кестелері мен қызметтері сақталды. Есеп үшін reports_* кестелері қосылды: 50 синтетикалық клиент, 30 тауар, 500 тапсырыс. Деректер random.Random(42) арқылы 5 қалаға, соңғы 90 күнге жасалды. Seed қайта орындалғанда бар деректерді өзгертпейді. Құпиясөздер мен API кілттері .env ішінде, репозиторийге кірмейді.'),
       PageBreak(),p('Екі промптты бағалау','Heading1'),
       p('1-нұсқа: схема және негізгі SQL шектеулері. 2-нұсқа: схемаға қосымша байланыстар, бизнес-ережелер және бағалау сұрақтарынан бөлек үш мысал. Сатылымға тек paid тапсырыстар кіреді; түсім тапсырыс жолының тарихи бағасынан есептеледі.'),Spacer(1,12)]
rows=[['№','Сұрақ','1-нұсқа','2-нұсқа']]
for case in golden:
    marks=[]
    for variant in ['baseline','improved']:
        checks=evaluation.get('variants',{}).get(variant,{}).get('checks',[])
        match=next((check for check in checks if check['id']==case['id']),None)
        marks.append('Дұрыс' if match and match['correct'] else 'Қате' if match else 'Өлшенбеді')
    rows.append([case['id'],case['q'],*marks])
story += [table(rows,[28,309,89,89]),Spacer(1,16)]
for variant,label in [('baseline','1-нұсқа'),('improved','2-нұсқа')]:
    summary=evaluation.get('variants',{}).get(variant)
    status=f'{summary["correct"]}/{summary["total"]} = {summary["accuracy"]}%' if summary and len(summary['checks'])==summary['total'] else 'нақты LLM іске қосылғаннан кейін өлшенеді'
    story.append(p(f'<b>{label}:</b> {status}'))
if evaluation:
    story.append(p('Модель: '+escape(evaluation.get('model',''))+'; reference date: '+escape(evaluation.get('reference_date',''))+'.','Small'))
else:
    story.append(p('Бұл есепте өлшенбеген дәлдікке пайыз берілмейді. Mock тесттері LLM-нің шынайы дәлдігі болып саналмайды.','Small'))
story += [Spacer(1,12),p('Әдіс','Heading2'),p('3 оңай, 4 орташа және 3 қиын сұрақ бар. SQL мәтіні емес, орындалған нәтиже салыстырылады. Жол реті ескерілмейді, қайталанатын жолдар сақталады; сандық мәндер 6 ондық таңбаға нормалданады. Күндік сұрақтар оқу деректерінің reference date мәнін қолданады. Эталон сұрақтары few-shot мысалдарына енгізілмеген.'),PageBreak(),
          p('Қауіпсіздік және тексеру','Heading1'),p('ЖИ жауабы сенімсіз енгізу ретінде өңделеді. Тек оқу қосылымы SQL тексеруінен тәуелсіз қорғаныс береді.'),Spacer(1,12)]
if security:
    story.append(table([['Қабат','Нәтиже']]+[[check['layer'],check['message']] for check in security],[105,410]))
tests_file=ROOT/'results_lab12/tests.txt'
test_text=tests_file.read_text(encoding='utf-8-sig',errors='replace') if tests_file.exists() else ''
import re
match=re.search(r'Ran (\d+) tests? in ([\d.]+)s',test_text)
test_status=f'{match.group(1)} тест, {match.group(2)} секунд. Нәтиже: '+('OK.' if '\nOK' in test_text else 'есепті тексеріңіз.') if match else 'Тест нәтижелері results_lab12/tests.txt файлына жазылады.'
story += [Spacer(1,16),p('Автоматты тесттер','Heading2'),p(test_status),
          p('Тесттер: қауіпті SQL, бірнеше сұраныс, құпия кестелер, белгісіз бағандар, қауіпті функциялар, CTE, LIMIT, CSRF, staff қолжетімділігі, қателер журналы, XSS, бос нәтиже, read-only блоктау және seed қайталануы. Бұрынғы дүкеннің тапсырыс, баланс және параллель сатып алу тесттері де бірге орындалады.'),
          Spacer(1,14),p('Қателерді талдау және қорытынды','Heading2')]
if evaluation:
    for variant,label in [('baseline','1-нұсқа'),('improved','2-нұсқа')]:
        checks=evaluation.get('variants',{}).get(variant,{}).get('checks',[])
        groups={}
        for item in checks:
            if item['correct']: continue
            expected,actual=item['expected_rows'],item['actual_rows']
            if item['error']:
                reason=item['error_type']
            elif expected and actual and len(expected[0]) != len(actual[0]):
                reason='эталонда сұралмаған қосымша ID бағаны'
            elif "'paid'" not in item['generated_sql'].lower():
                reason='сатылымға paid сүзгісі қойылмаған'
            else:
                reason='нәтиже мәндері немесе баған құрылымы сәйкес емес'
            groups.setdefault(reason,[]).append(str(item['id']))
        errors=[f'№{", ".join(ids)}: {reason}' for reason,ids in groups.items()]
        story.append(p(f'<b>{label}:</b> '+escape('; '.join(errors) if errors else 'Тексерілген сұрақтарда қате анықталмады.')))
    baseline=evaluation.get('variants',{}).get('baseline',{})
    improved=evaluation.get('variants',{}).get('improved',{})
    if len(baseline.get('checks',[]))==10 and len(improved.get('checks',[]))==10:
        delta=improved['accuracy']-baseline['accuracy']
        story.append(p(f'Осы 10 сұрақта ережелер мен мысалдар дәлдікті {delta:g} пайыздық тармаққа өзгертті. Бағалау жол ретін ескермейді, бірақ қосымша бағанды қате деп санайды. Бұл шағын бір реттік өлшем; барлық сұраққа дұрыс жауап беруге кепілдік емес.'))
else:
    story.append(p('LLM қосылымы әлі өлшенбегендіктен, промпттың дәлдікті қанша арттырғаны туралы қорытынды жасалмайды. Байланыс дайын болғанда evalsql екі нұсқаны өлшейді және осы PDF қайта жасалады.'))
story += [p('SQL қауіпсіз орындалса да, есептің мағынасы қате болуы мүмкін. Әсіресе cancelled тапсырыстарды қосу, тарихи бағаның орнына каталог бағасын алу және JOIN кезінде тапсырыстарды қайталап санау тәуекелі бар. Сондықтан шынайы бизнес есебіне қолданар алдында эталон сұрақтармен кеңірек тексеру және адам бақылауы қажет.'),
          Spacer(1,15),p('Қайталап тексеру','Heading2'),
          p('python manage.py test store reports --keepdb --noinput<br/>python manage.py check_report_security<br/>python manage.py evalsql --variant both<br/>python tools/build_lab12_report.py','CodeText'),
          Spacer(1,15),p('Негіз: «12-апта · Лекция РПБД.pptx», 19-29 слайдтар. Құжаттама: psycopg.org/psycopg3/docs/basic/transactions.html; sqlglot.com; docs.ollama.com/api/openai-compatibility.','Small')]

result_shot=ROOT/'results_lab12/report_result.png'
if result_shot.exists():
    from reportlab.lib.utils import ImageReader
    width,height=ImageReader(str(result_shot)).getSize()
    story += [PageBreak(),p('Сайттағы нақты тексеру','Heading1'),
              p('Staff аккаунтымен нақты Groq API және PostgreSQL арқылы «Клиенттер саны қанша?» сұрағы орындалды. SQL, 50 саны және QueryLog жазбасы тексерілді.'),Spacer(1,12),
              Image(str(result_shot),width=515,height=515*height/width)]

def decorate(canvas,doc):
    canvas.setFont('Arial',8)
    canvas.setFillColor(colors.HexColor('#657087'))
    canvas.drawString(40,28,'QADAM · 12-ЗС · 19.11.2026')
    canvas.drawRightString(A4[0]-40,28,str(doc.page))

doc=SimpleDocTemplate(str(OUTPUT),pagesize=A4,leftMargin=40,rightMargin=40,topMargin=38,bottomMargin=48)
doc.build(story,onFirstPage=decorate,onLaterPages=decorate)
print(OUTPUT)
