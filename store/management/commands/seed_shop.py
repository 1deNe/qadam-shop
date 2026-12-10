import os
from decimal import Decimal
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.crypto import get_random_string
from store.models import Account, Category, Product, Profile, Review, WalletEntry


# Оқу каталогы: бағалар мен сипаттамалар нақты сатушының ұсынысы емес.
CATALOG = [
    ("Ноутбуктер", "laptops", "⌘", [
        ("Apple MacBook Air 13", "Apple", 479990, 549990, "laptop", "Жеңіл корпус. Күнделікті жұмыс пен шығармашылыққа.", "Экран: 13 дюйм\nЖад: 8 ГБ\nЖинақтауыш: 256 ГБ SSD\nТүс: күміс"),
        ("ASUS Vivobook 15", "ASUS", 289990, 329990, "laptop2", "Оқу, кеңсе және күнделікті тапсырмалар үшін ыңғайлы серік.", "Экран: 15,6 дюйм\nЖад: 16 ГБ\nЖинақтауыш: 512 ГБ SSD\nТүс: сұр"),
        ("Lenovo IdeaPad Slim 3", "Lenovo", 249990, None, "laptop", "Күнделікті өнімділік пен ықшам дизайн.", "Экран: 15,6 дюйм\nЖад: 8 ГБ\nЖинақтауыш: 512 ГБ SSD\nТүс: сұр"),
        ("HP Pavilion 14", "HP", 359990, 399990, "laptop2", "Идеяларыңызды жүзеге асыруға арналған ықшам ноутбук.", "Экран: 14 дюйм\nЖад: 16 ГБ\nЖинақтауыш: 512 ГБ SSD\nТүс: күміс"),
        ("Acer Aspire 5", "Acer", 319990, None, "laptop", "Жұмысқа қажетті мүмкіндіктер бір құрылғыда.", "Экран: 15,6 дюйм\nЖад: 16 ГБ\nЖинақтауыш: 512 ГБ SSD\nТүс: қара"),
        ("Apple MacBook Pro 14", "Apple", 899990, 999990, "laptop2", "Үлкен жобалар мен шығармашылық жұмысқа арналған.", "Экран: 14 дюйм\nЖад: 16 ГБ\nЖинақтауыш: 512 ГБ SSD\nТүс: күміс"),
    ]),
    ("Смартфондар", "phones", "▯", [
        ("Apple iPhone 15 128 ГБ", "Apple", 359990, 399990, "phone", "Күнделікті сәттерді әдемі сақтаңыз. Ыңғайлы әрі заманауи.", "Жад: 128 ГБ\nЭкран: 6,1 дюйм\nSIM: nano-SIM / eSIM\nТүс: қара"),
        ("Samsung Galaxy A55 256 ГБ", "Samsung", 219990, 249990, "phone2", "Жұмысқа да, демалысқа да лайық әмбебап смартфон.", "Жад: 256 ГБ\nЭкран: 6,6 дюйм\nБайланыс: 5G\nТүс: көк"),
        ("Xiaomi Redmi Note 13", "Xiaomi", 119990, 139990, "phone2", "Кең экран және күнделікті қолдануға қажетті мүмкіндіктер.", "Жад: 128 ГБ\nЭкран: 6,67 дюйм\nБатарея: 5000 мА·сағ\nТүс: қара"),
        ("Apple iPhone 14 128 ГБ", "Apple", 299990, None, "phone", "Таныс ыңғайлылық пен жарқын мүмкіндіктер.", "Жад: 128 ГБ\nЭкран: 6,1 дюйм\nБайланыс: 5G\nТүс: ақ"),
        ("Samsung Galaxy S24 256 ГБ", "Samsung", 399990, 449990, "phone2", "Идея, фото және күнделікті жоспар — бір құрылғыда.", "Жад: 256 ГБ\nЭкран: 6,2 дюйм\nБайланыс: 5G\nТүс: сұр"),
        ("Google Pixel 8 128 ГБ", "Google", 279990, None, "phone", "Маңызды сәттерге назар аударыңыз.", "Жад: 128 ГБ\nЭкран: 6,2 дюйм\nБайланыс: 5G\nТүс: қара"),
    ]),
    ("Аудио", "audio", "♫", [
        ("Sony WH-1000XM5", "Sony", 149990, 179990, "headphones2", "Әуенге толы өз әлеміңіз. Ыңғайлы сымсыз тыңдау.", "Түрі: толық өлшемді\nҚосылу: Bluetooth\nШуды басу: бар\nТүс: қара"),
        ("JBL Tune 720BT", "JBL", 39990, 49990, "headphones", "Қайда жүрсеңіз де, сүйікті әуеніңіз жаныңызда.", "Түрі: толық өлшемді\nҚосылу: Bluetooth\nМикрофон: бар\nТүс: қара"),
        ("Apple AirPods Pro 2", "Apple", 109990, 129990, "earbuds", "Шағын пішіндегі кең дыбыс әлемі.", "Түрі: сымсыз\nШуды басу: бар\nҚаптама: қуаттау қорабы\nТүс: ақ"),
        ("Samsung Galaxy Buds FE", "Samsung", 49990, None, "earbuds", "Жеңіл құлаққап, әр күнге арналған дыбыс.", "Түрі: сымсыз\nМикрофон: бар\nҚаптама: қуаттау қорабы\nТүс: ақ"),
        ("JBL Flip 6", "JBL", 59990, 69990, "speaker", "Демалысқа лайық ықшам портативті колонка.", "Түрі: портативті\nҚосылу: Bluetooth\nҚуат: аккумулятор\nТүс: қара"),
        ("Marshall Major IV", "Marshall", 79990, None, "headphones2", "Өзіне тән стиль, өзіңізге ұнайтын әуен.", "Түрі: жапсырмалы\nҚосылу: Bluetooth / кабель\nМикрофон: бар\nТүс: қара"),
    ]),
    ("Смарт-сағаттар", "watches", "◷", [
        ("Apple Watch SE 44 мм", "Apple", 129990, 149990, "watch2", "Күнделікті белсенділік пен хабарламалар білегіңізде.", "Өлшем: 44 мм\nҚосылу: Bluetooth\nМақсаты: күнделікті белсенділік\nТүс: қара"),
        ("Samsung Galaxy Watch 6", "Samsung", 119990, 139990, "watch2", "Стиль мен белсенді өмірге лайық смарт-сағат.", "Өлшем: 44 мм\nҚосылу: Bluetooth\nКорпус: дөңгелек\nТүс: қара"),
        ("Huawei Watch Fit 3", "Huawei", 64990, 74990, "watch", "Күнделікті қозғалысқа шабыт беретін ықшам сағат.", "Түрі: смарт-сағат\nҚосылу: Bluetooth\nБауы: силикон\nТүс: ақ"),
        ("Xiaomi Smart Band 8", "Xiaomi", 19990, 24990, "watch2", "Белсенділігіңізді қадағалаудың жеңіл тәсілі.", "Түрі: фитнес-білезік\nҚосылу: Bluetooth\nБауы: силикон\nТүс: қара"),
        ("Amazfit Bip 5", "Amazfit", 34990, None, "watch", "Күн тәртібіңізді ыңғайлы жоспарлаңыз.", "Түрі: смарт-сағат\nҚосылу: Bluetooth\nБауы: силикон\nТүс: ақ"),
        ("Huawei Watch GT 4", "Huawei", 109990, 129990, "watch2", "Классикалық пішін және заманауи мүмкіндіктер.", "Түрі: смарт-сағат\nҚосылу: Bluetooth\nКорпус: дөңгелек\nТүс: қара"),
    ]),
    ("Мониторлар", "monitors", "▣", [
        ("Samsung Essential 24", "Samsung", 69990, 79990, "monitor", "Жұмыс орныңызға кеңірек көзқарас.", "Диагональ: 24 дюйм\nАжыратымдылық: Full HD\nҚосқыш: HDMI\nТүс: қара"),
        ("LG UltraWide 29", "LG", 139990, 159990, "monitor2", "Бір экранда көбірек жұмыс пен шығармашылық.", "Диагональ: 29 дюйм\nФормат: кең экран\nҚосқыш: HDMI\nТүс: қара"),
        ("ASUS ProArt 27", "ASUS", 189990, None, "monitor2", "Шығармашылыққа арналған ыңғайлы жұмыс кеңістігі.", "Диагональ: 27 дюйм\nАжыратымдылық: QHD\nҚосқыш: HDMI / DisplayPort\nТүс: қара"),
        ("Dell P2422H 24", "Dell", 109990, 124990, "monitor", "Күнделікті жұмысқа қажетті жайлылық.", "Диагональ: 24 дюйм\nАжыратымдылық: Full HD\nҚосқыш: HDMI\nТүс: қара"),
        ("AOC Gaming 24G2", "AOC", 99990, 114990, "monitor2", "Ойын мен демалысқа арналған жарқын кеңістік.", "Диагональ: 24 дюйм\nАжыратымдылық: Full HD\nҚосқыш: HDMI / DisplayPort\nТүс: қара"),
        ("Xiaomi Monitor A27i", "Xiaomi", 79990, None, "monitor", "Жұқа дизайн және кең экран.", "Диагональ: 27 дюйм\nАжыратымдылық: Full HD\nҚосқыш: HDMI\nТүс: қара"),
    ]),
    ("Аксессуарлар", "accessories", "⌨", [
        ("Logitech MX Master 3S", "Logitech", 49990, 59990, "mouse", "Күнделікті жұмысыңызды ыңғайлы басқарыңыз.", "Түрі: сымсыз тінтуір\nҚосылу: Bluetooth / USB\nМақсаты: кеңсе\nТүс: сұр"),
        ("Keychron K2", "Keychron", 44990, 54990, "keyboard", "Жұмыс үстеліне өзіндік мінез қосатын пернетақта.", "Түрі: механикалық\nҚосылу: Bluetooth / USB-C\nФормат: ықшам\nТүс: сұр"),
        ("Logitech K380", "Logitech", 19990, None, "keyboard", "Жеңіл әрі ықшам сымсыз пернетақта.", "Түрі: сымсыз\nҚосылу: Bluetooth\nФормат: ықшам\nТүс: сұр"),
        ("Razer DeathAdder Essential", "Razer", 14990, 18990, "mouse", "Ойынға ыңғайлы пішін мен сенімді басқару.", "Түрі: ойын тінтуірі\nҚосылу: USB\nМақсаты: ойын\nТүс: қара"),
        ("Royal Kludge RK61", "Royal Kludge", 24990, 29990, "keyboard", "Үстеліңізге көбірек еркіндік беретін ықшам пішін.", "Түрі: механикалық\nҚосылу: USB / Bluetooth\nФормат: 60%\nТүс: ақ"),
        ("Logitech Pebble M350", "Logitech", 12990, None, "mouse", "Күнделікті қозғалысқа лайық шағын аксессуар.", "Түрі: сымсыз тінтуір\nҚосылу: Bluetooth\nМақсаты: күнделікті жұмыс\nТүс: ақ"),
    ]),
]


class Command(BaseCommand):
    help = "36 тауарды, 6 санатты және жергілікті админді дайындау. Бар қор мен қолданушыларды өзгертпейді."

    @transaction.atomic
    def handle(self, *args, **options):
        created_count = 0
        for category_name, slug, icon, entries in CATALOG:
            category, _ = Category.objects.get_or_create(slug=slug, defaults={"name": category_name, "icon": icon})
            for i, (name, brand, price, old, image, description, specs) in enumerate(entries):
                p, created = Product.objects.get_or_create(name=name, defaults={
                    "category": category, "brand": brand, "price": price, "old_price": old,
                    "description": description, "specs": specs,
                    "image_url": f"/static/store/images/{image}.jpg",
                    "stock": 12 + i * 7, "featured": (slug in ("laptops", "phones", "audio", "watches") and i < 2),
                })
                created_count += int(created)
        # Бастапқы зертханалық тауар каталогта көрсетілмейді; дерек жойылмайды.
        Product.objects.filter(category__isnull=True).update(active=False)
        admin_user = User.objects.filter(username="admin").first()
        if not admin_user:
            password = os.environ.get("SHOP_ADMIN_PASSWORD") or get_random_string(16)
            admin_user = User.objects.create_superuser("admin", "admin@qadam.local", password, first_name="Әкімші")
            self.stdout.write(f"Жаңа жергілікті админ: admin / {password}")
        Profile.objects.get_or_create(user=admin_user, defaults={"phone": "+7 700 000 00 00",
                                                                "city": "Шымкент", "address": "Оқу мекенжайы, 9"})
        Account.objects.get_or_create(user=admin_user, defaults={"owner": "Әкімші", "balance": Decimal("1500000")})
        self.stdout.write(self.style.SUCCESS(f"Дайын: 6 санат, 36 тауар. Жаңадан қосылғаны: {created_count}."))
