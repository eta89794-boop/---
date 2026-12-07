from sqlalchemy.orm import Session

from .models import Category, Product

PRODUCTS = [
    (0, "Бақша қызанағы", "«Алатау» шаруашылығы", 890, "1 кг", "tomatoes.jpg",
     "Шырынды әрі хош иісті қызыл қызанақ. Балғын салатқа, қытырлақ нанға және үй тұздығына жарайды."),
    (1, "Ауыл сүті", "«Ақбұлақ» сүт фермасы", 750, "1 л", "milk.jpg",
     "Жұмсақ дәмі бар пастерленген сиыр сүті. Ботқа пісіруге, шайға қосуға немесе салқын күйінде ішуге болады."),
    (2, "Гүл балы", "«Тау Балы» омартасы", 3200, "450 г", "honey.jpg",
     "Тау бөктеріндегі гүлдерден жиналған, реңі алтын түсті бал. Жылы шаймен, таңғы ботқамен және құймақпен жақсы үйлеседі."),
    (3, "Тауық жұмыртқасы", "«Береке» шаруашылығы", 1250, "6 дана", "eggs.jpg",
     "Қоңыр қабықты фермерлік жұмыртқа. Бір қорапта таңғы ас пен үйде нан пісіруге арналған 6 дана бар."),
    (0, "Тәтті алма", "«Жетісу» жеміс бағы", 1100, "1 кг", "apples.jpg",
     "Қытырлақ, сәл қышқылтым қызыл алма. Тіскебасарға, бәлішке немесе үй компотына қосуға болады."),
    (4, "Ашытқылы ауыл наны", "«Таңғы нан» наубайханасы", 980, "500 г", "bread.jpg",
     "Табиғи ашытқымен пісірілген, қабығы қытырлақ әрі іші жұмсақ бидай наны."),
]
PRODUCT_IMAGES = tuple(item[5] for item in PRODUCTS)


def seed_catalog(db: Session) -> None:
    names = ("Көкөніс пен жеміс", "Сүт өнімдері", "Бал", "Жұмыртқа", "Нан")
    categories = [Category(name=name, name_key=name.casefold()) for name in names]
    db.add_all(categories)
    for category, name, farm, price, unit, image, description in PRODUCTS:
        db.add(Product(category=categories[category], name=name, farm=farm, price=price,
                       unit=unit, image=image, description=description))
