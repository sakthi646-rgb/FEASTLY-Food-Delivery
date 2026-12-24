"""Idempotent realistic sample data seeder for FEASTLY.

Seeds 12 global categories, 20 restaurants, 220+ menu items, add-ons,
10 coupons, sample customers, restaurant owners, delivery partners,
completed & active orders, and verified reviews using local WebP images.
Note: Administrator accounts must be created separately via `flask create-admin`.
"""

import json
import os
import sys
from datetime import time, timedelta
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.extensions import db
from app.models import (
    Address,
    Category,
    Coupon,
    CouponUsage,
    DeliveryPartner,
    MenuAddon,
    MenuItem,
    Notification,
    Order,
    OrderItem,
    OrderStatusHistory,
    Payment,
    Restaurant,
    Review,
    User,
)
from app.utils.timezone import utc_now_naive

MANIFEST_PATH = BASE_DIR / "scripts" / "image_manifest.json"


def _load_image_manifest() -> dict:
    if MANIFEST_PATH.exists():
        try:
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _img(manifest: dict, key: str) -> str | None:
    val = manifest.get(key)
    if val:
        local_file = BASE_DIR / "app" / val.lstrip("/")
        if local_file.exists():
            return val
    return None


GLOBAL_CATEGORIES = [
    ("Biryani", "biryani", "categories/biryani", "Aromatic dum biryanis layered with saffron & spice."),
    ("Pizza", "pizza", "categories/pizza", "Wood-fired artisan crusts & molten mozzarella."),
    ("Burgers", "burgers", "categories/burgers", "Char-grilled patties, brioche buns & loaded fries."),
    ("South Indian", "south-indian", "categories/south-indian", "Crispy dosas, fluffy idlis & filter coffee."),
    ("North Indian", "north-indian", "categories/north-indian", "Rich makhani curries, tandoori grills & naan."),
    ("Chinese", "chinese", "categories/chinese", "Wok-tossed noodles, fried rice & chilli starters."),
    ("Fried Chicken", "fried-chicken", "categories/fried-chicken", "Golden buttermilk crunch & smoky wings."),
    ("Desserts", "desserts", "categories/desserts", "Warm brownies, gulab jamun & artisan pastries."),
    ("Beverages", "beverages", "categories/beverages", "Thick milkshakes, cold-pressed juices & mojitos."),
    ("Ice Cream", "ice-cream", "categories/ice-cream", "Hand-churned scoops, sundaes & kulfi."),
    ("Healthy Food", "healthy-food", "categories/healthy-food", "Protein bowls, crisp salads & clean nutrition."),
    ("Street Food", "street-food", "categories/street-food", "Pani puri, pav bhaji, samosas & chaats."),
]

RESTAURANTS_DATA = [
    ("Nizam Royal Dum House", "nizam-royal-dum-house", "Biryani, North Indian, Mughlai", "Anna Nagar, Chennai", "600040", "restaurants/rest-01", time(11, 0), time(23, 30), "non_veg", 30, 25, 149, 550, True, "biryani"),
    ("Dakshina Heritage Kitchen", "dakshina-heritage-kitchen", "South Indian, Beverages", "T. Nagar, Chennai", "600017", "restaurants/rest-02", time(6, 30), time(22, 30), "veg", 0, 22, 99, 320, True, "south-indian"),
    ("Ember & Crust Pizzeria", "ember-crust-pizzeria", "Pizza, Beverages, Desserts", "Adyar, Chennai", "600020", "restaurants/rest-03", time(11, 0), time(23, 45), "both", 25, 28, 199, 650, True, "pizza"),
    ("SmashCraft Burger Co.", "smashcraft-burger-co", "Burgers, Fried Chicken, Beverages", "Nungambakkam, Chennai", "600034", "restaurants/rest-04", time(11, 30), time(2, 0), "both", 20, 24, 149, 480, True, "burgers"),
    ("Saffron Tandoor Atelier", "saffron-tandoor-atelier", "North Indian, Biryani", "Velachery, Chennai", "600042", "restaurants/rest-05", time(12, 0), time(23, 30), "both", 30, 32, 199, 620, True, "north-indian"),
    ("Wok & Flame Bistro", "wok-flame-bistro", "Chinese, Beverages", "Besant Nagar, Chennai", "600090", "restaurants/rest-06", time(11, 30), time(23, 30), "both", 25, 27, 149, 460, False, "chinese"),
    ("CrunchBox Fried Chicken", "crunchbox-fried-chicken", "Fried Chicken, Burgers", "OMR Thoraipakkam, Chennai", "600097", "restaurants/rest-07", time(11, 0), time(1, 0), "non_veg", 15, 23, 149, 440, True, "fried-chicken"),
    ("Velvet Crumb Patisserie", "velvet-crumb-patisserie", "Desserts, Ice Cream, Beverages", "Alwarpet, Chennai", "600018", "restaurants/rest-08", time(10, 0), time(23, 30), "veg", 20, 25, 129, 400, True, "desserts"),
    ("SipCraft Juice & Shakes", "sipcraft-juice-shakes", "Beverages, Healthy Food", "Mylapore, Chennai", "600004", "restaurants/rest-09", time(8, 0), time(23, 0), "veg", 0, 18, 99, 280, False, "beverages"),
    ("FrostBite Gelateria", "frostbite-gelateria", "Ice Cream, Desserts", "Boat Club Road, Chennai", "600028", "restaurants/rest-10", time(11, 0), time(23, 59), "veg", 20, 20, 119, 360, False, "ice-cream"),
    ("GreenPulse Clean Bowls", "greenpulse-clean-bowls", "Healthy Food, Beverages", "RA Puram, Chennai", "600028", "restaurants/rest-11", time(7, 30), time(22, 0), "both", 0, 22, 149, 490, True, "healthy-food"),
    ("Bombay Chowpatty Junction", "bombay-chowpatty-junction", "Street Food, Beverages, Desserts", "Sowcarpet, Chennai", "600079", "restaurants/rest-12", time(10, 30), time(22, 30), "veg", 15, 24, 99, 260, False, "street-food"),
    ("Levant Spice Shawarma", "levant-spice-shawarma", "Street Food, North Indian, Burgers", "Kilpauk, Chennai", "600010", "restaurants/rest-13", time(12, 0), time(2, 30), "non_veg", 20, 25, 129, 380, False, "street-food"),
    ("Angara Charcoal Grill", "angara-charcoal-grill", "North Indian, Biryani", "Guindy, Chennai", "600032", "restaurants/rest-14", time(12, 0), time(23, 30), "non_veg", 30, 34, 199, 680, False, "north-indian"),
    ("Malabar Coast Parotta Bar", "malabar-coast-parotta", "South Indian, Biryani", "Porur, Chennai", "600116", "restaurants/rest-15", time(7, 0), time(23, 0), "both", 20, 29, 119, 360, False, "south-indian"),
    ("Karaikudi Chettinad Mess", "karaikudi-chettinad-mess", "South Indian, Biryani", "Egmore, Chennai", "600008", "restaurants/rest-16", time(11, 0), time(23, 0), "both", 25, 28, 129, 420, False, "south-indian"),
    ("Napoli Nocturne Oven", "napoli-nocturne-oven", "Pizza, Desserts", "ECR Neelankarai, Chennai", "600115", "restaurants/rest-17", time(17, 0), time(3, 0), "both", 35, 33, 249, 720, False, "pizza"),
    ("Bistro Stack Burgers", "bistro-stack-burgers", "Burgers, Beverages", "Perungudi, Chennai", "600096", "restaurants/rest-18", time(11, 0), time(23, 30), "both", 0, 21, 149, 450, False, "burgers"),
    ("Midnight Mughal Kitchen", "midnight-mughal-kitchen", "Biryani, North Indian", "Triplicane, Chennai", "600005", "restaurants/rest-19", time(18, 0), time(3, 30), "non_veg", 25, 26, 179, 540, True, "biryani"),
    ("Aura Bowl & Press", "aura-bowl-press", "Healthy Food, Beverages, Ice Cream", "Kotturpuram, Chennai", "600085", "restaurants/rest-20", time(8, 0), time(22, 0), "veg", 15, 23, 149, 470, False, "healthy-food"),
]

# Dish catalog templates mapped to exact verified image keys
DISH_LIBRARY = {
    "biryani": [
        ("Chicken Biryani", "Long-grain basmati rice dum-cooked with spiced chicken, saffron, and caramelized onions.", 289, 249, False, True, "foods/chicken-biryani", "biryani"),
        ("Mutton Biryani", "Slow-braised tender mutton layered with aromatic ghee rice and whole spices.", 369, 329, False, True, "foods/mutton-biryani", "biryani"),
        ("Hyderabadi Veg Dum Biryani", "Seasonal vegetables, paneer cubes, and mint basmati steamed in sealed handi.", 229, None, True, False, "foods/veg-biryani", "biryani"),
        ("Chicken 65", "Crisp curry-leaf tossed spicy southern chicken bites.", 219, 189, False, True, "foods/chicken-65", "north-indian"),
        ("Tandoori Chicken", "Char-roasted smoky chicken marinated in Kashmiri chilli and yogurt.", 349, 299, False, True, "foods/tandoori-chicken", "north-indian"),
        ("Butter Chicken", "Velvety tomato-cashew makhani gravy with smoky tandoori chicken tikka.", 299, None, False, False, "foods/butter-chicken", "north-indian"),
        ("Paneer Butter Masala", "Soft cottage cheese cubes simmered in rich creamy spiced tomato gravy.", 259, 229, True, False, "foods/paneer-butter-masala", "north-indian"),
        ("Garlic Naan", "Blistered tandoor-baked flatbread brushed with roasted garlic butter.", 69, None, True, False, "foods/garlic-naan", "north-indian"),
        ("Gulab Jamun (2 Pcs)", "Warm khoya dumplings soaked in rose-cardamom sugar syrup.", 99, None, True, False, "foods/gulab-jamun", "desserts"),
        ("Mango Lassi", "Thick Alphonso mango churned with fresh chilled curd.", 119, 99, True, False, "foods/mango-lassi", "beverages"),
        ("Mint Virgin Mojito", "Crushed garden mint, fresh lime, and sparkling soda.", 109, None, True, False, "foods/mojito", "beverages"),
    ],
    "south-indian": [
        ("Masala Dosa", "Golden crispy fermented rice crepe stuffed with tempered potato masala, served with sambar & chutneys.", 119, 99, True, True, "foods/masala-dosa", "south-indian"),
        ("Idli (3 Pcs)", "Steamed pillowy rice cakes served with piping hot arachuvitta sambar & coconut chutney.", 79, None, True, True, "foods/idli", "south-indian"),
        ("Malabar Parotta (2 Pcs)", "Flaky layered flatbread served with aromatic kurma or salna.", 99, 85, True, True, "foods/parotta", "south-indian"),
        ("Medu Vada (2 Pcs)", "Crisp golden urad dal doughnuts with pepper and curry leaves.", 89, None, True, False, "foods/medu-vada", "south-indian"),
        ("Onion Uttapam", "Thick savory pancake topped with caramelized onions, chillies, and coriander.", 129, None, True, False, "foods/uttapam", "south-indian"),
        ("Filter Coffee", "Authentic Kumbakonam degree coffee frothed in brass davara tumbler.", 59, None, True, True, "foods/filter-coffee", "beverages"),
        ("Veg Dum Biryani", "Chettinad-spiced seeraga samba vegetable biryani with raita.", 199, 179, True, False, "foods/veg-biryani", "biryani"),
        ("Ghee Roast Masala Dosa", "Extra crispy dosa roasted in pure cow ghee.", 149, None, True, False, "foods/masala-dosa", "south-indian"),
        ("Rasmalai (2 Pcs)", "Chilled saffron-pistachio milk dumplings.", 129, None, True, False, "foods/rasmalai", "desserts"),
        ("Fresh Watermelon Juice", "Cold-pressed seasonal fruit juice with zero added sugar.", 99, 85, True, False, "foods/fresh-juice", "beverages"),
        ("Podi Idli Toss", "Mini idlis tossed in spicy sesame gunpowder and ghee.", 119, None, True, False, "foods/idli", "south-indian"),
    ],
    "pizza": [
        ("Margherita Pizza", "San Marzano tomato sauce, fresh buffalo mozzarella, and sweet basil leaves.", 299, 249, True, True, "foods/margherita-pizza", "pizza"),
        ("Chicken Pizza", "Smoky BBQ grilled chicken, red onions, bell peppers, and mozzarella.", 399, 349, False, True, "foods/chicken-pizza", "pizza"),
        ("Pepperoni Pizza", "Crispy spiced pepperoni cups over stretchy aged mozzarella.", 429, None, False, True, "foods/pepperoni-pizza", "pizza"),
        ("Cheesy Garlic Bread", "Toasted baguette slices baked with herb garlic butter and mozzarella.", 159, 129, True, False, "foods/garlic-bread", "pizza"),
        ("Chocolate Brownie", "Warm Belgian dark chocolate walnut brownie with fudge drizzle.", 149, 129, True, True, "foods/chocolate-brownie", "desserts"),
        ("French Fries", "Golden salted potato fries with garlic aioli dip.", 119, None, True, False, "foods/french-fries", "burgers"),
        ("Crispy Chicken Wings (6 Pcs)", "Tossed in smoky hickory barbecue glaze.", 239, 199, False, False, "foods/chicken-wings", "fried-chicken"),
        ("Mint Mojito", "Zesty lime and mint cooler.", 119, None, True, False, "foods/mojito", "beverages"),
        ("Classic Chocolate Milkshake", "Thick hand-spun Belgian cocoa milkshake.", 169, None, True, False, "foods/milkshakes", "beverages"),
        ("New York Cheesecake", "Creamy baked cheesecake with berry compote.", 199, 179, True, False, "foods/cheesecake", "desserts"),
        ("Caesar Salad", "Crisp romaine hearts, parmesan shavings, and herb croutons.", 219, None, True, False, "foods/caesar-salad", "healthy-food"),
    ],
    "burgers": [
        ("Cheeseburger", "Juicy double-seared patty, melted cheddar, pickles, caramelized onions, and house sauce.", 229, 189, False, True, "foods/cheeseburger", "burgers"),
        ("Crispy Veggie Burger", "Herb potato-pea patty, cheddar slice, crisp lettuce, and chipotle mayo.", 169, 149, True, True, "foods/veggie-burger", "burgers"),
        ("French Fries", "Extra-crispy skin-on golden fries with peri-peri dust.", 119, 99, True, True, "foods/french-fries", "burgers"),
        ("Crispy Fried Chicken", "Southern buttermilk marinated crunchy chicken tenders.", 249, 219, False, True, "foods/fried-chicken", "fried-chicken"),
        ("Chicken Wings (6 Pcs)", "Fiery Nashville hot glazed chicken wings.", 239, None, False, False, "foods/chicken-wings", "fried-chicken"),
        ("Chicken Shawarma Wrap", "Flame-shaved spiced chicken wrapped in warm pita with garlic toum.", 179, 159, False, False, "foods/shawarma", "street-food"),
        ("Milkshakes", "Thick creamy chocolate & Oreo shake.", 159, 139, True, False, "foods/milkshakes", "beverages"),
        ("Chocolate Brownie", "Fudgy warm chocolate square.", 139, None, True, False, "foods/chocolate-brownie", "desserts"),
        ("Ice Cream Scoop Duo", "Rich vanilla bean and dark chocolate scoops.", 129, None, True, False, "foods/ice-cream", "ice-cream"),
        ("Fresh Juice", "Chilled Valencia orange cold press.", 119, None, True, False, "foods/fresh-juice", "beverages"),
        ("Mint Mojito", "Sparkling lime cooler.", 109, None, True, False, "foods/mojito", "beverages"),
    ],
    "north-indian": [
        ("Butter Chicken", "Charcoal-grilled chicken simmered in velvety butter tomato makhani sauce.", 319, 279, False, True, "foods/butter-chicken", "north-indian"),
        ("Paneer Butter Masala", "Creamy spiced tomato gravy with soft malai paneer cubes.", 279, 239, True, True, "foods/paneer-butter-masala", "north-indian"),
        ("Tandoori Chicken", "Half bird marinated overnight and roasted in clay tandoor.", 359, 319, False, True, "foods/tandoori-chicken", "north-indian"),
        ("Dal Makhani", "Slow-simmered 24-hour black urad lentils finished with cream and butter.", 239, None, True, True, "foods/dal-makhani", "north-indian"),
        ("Palak Paneer", "Silky spinach puree tempered with garlic and soft paneer.", 259, None, True, False, "foods/palak-paneer", "north-indian"),
        ("Paneer Tikka", "Smoky char-grilled cottage cheese skewers with bell peppers.", 249, 219, True, False, "foods/paneer-tikka", "north-indian"),
        ("Garlic Naan", "Soft tandoor naan topped with roasted garlic & coriander.", 69, None, True, False, "foods/garlic-naan", "north-indian"),
        ("Chicken Biryani", "Aromatic saffron chicken dum biryani with burhani raita.", 289, None, False, False, "foods/chicken-biryani", "biryani"),
        ("Gulab Jamun", "Warm cardamom syrup gulab jamun (2 pcs).", 99, None, True, False, "foods/gulab-jamun", "desserts"),
        ("Rasmalai", "Chilled saffron cream rasmalai.", 129, 109, True, False, "foods/rasmalai", "desserts"),
        ("Mango Lassi", "Rich creamy mango yogurt drink.", 119, None, True, False, "foods/mango-lassi", "beverages"),
    ],
    "chinese": [
        ("Chicken Fried Rice", "Smoky wok-tossed basmati rice with shredded chicken, egg, and spring onions.", 219, 189, False, True, "foods/chicken-fried-rice", "chinese"),
        ("Chicken Noodles", "Street-style hakka noodles tossed with chicken strips and soy-garlic sauce.", 219, 189, False, True, "foods/chicken-noodles", "chinese"),
        ("Gobi Manchurian", "Crispy cauliflower florets glazed in tangy garlic-chilli soy sauce.", 189, 159, True, True, "foods/gobi-manchurian", "chinese"),
        ("Chilli Chicken", "Wok-tossed crispy chicken with green chillies, capsicum, and scallions.", 249, 219, False, True, "foods/chilli-chicken", "chinese"),
        ("Crispy Spring Rolls", "Golden stuffed vegetable rolls served with sweet chilli dip.", 159, None, True, False, "foods/spring-rolls", "chinese"),
        ("Chicken 65", "Indo-Chinese fiery crispy chicken bites.", 229, None, False, False, "foods/chicken-65", "chinese"),
        ("Veg Hakka Noodles", "Crunchy vegetables tossed with wok-charred noodles.", 179, None, True, False, "foods/chicken-noodles", "chinese"),
        ("French Fries", "Crispy spiced chilli garlic fries.", 129, None, True, False, "foods/french-fries", "burgers"),
        ("Virgin Mojito", "Refreshing crushed mint & lime cooler.", 109, None, True, False, "foods/mojito", "beverages"),
        ("Chocolate Brownie", "Warm fudge brownie dessert.", 139, None, True, False, "foods/chocolate-brownie", "desserts"),
        ("Ice Cream Scoop", "Chilled vanilla scoop to cool the spice.", 99, None, True, False, "foods/ice-cream", "ice-cream"),
    ],
    "fried-chicken": [
        ("Crispy Fried Chicken Bucket (4 Pcs)", "Signature double-crisp spiced southern fried chicken.", 399, 349, False, True, "foods/fried-chicken", "fried-chicken"),
        ("Spicy Chicken Wings (6 Pcs)", "Crisp wings glazed with peri-peri hot honey.", 249, 219, False, True, "foods/chicken-wings", "fried-chicken"),
        ("Chicken 65 Popcorn", "Bite-sized southern spiced crispy chicken nuggets.", 189, 159, False, True, "foods/chicken-65", "fried-chicken"),
        ("Loaded Cheeseburger", "Crispy fried chicken fillet burger with double cheese.", 219, 189, False, False, "foods/cheeseburger", "burgers"),
        ("French Fries", "Large salted crinkle fries.", 119, 99, True, False, "foods/french-fries", "burgers"),
        ("Chicken Shawarma Roll", "Grilled chicken garlic wrap.", 169, None, False, False, "foods/shawarma", "street-food"),
        ("Cheesy Garlic Bread", "Herb toasted garlic bread.", 139, None, True, False, "foods/garlic-bread", "pizza"),
        ("Chocolate Milkshake", "Thick chilled Belgian chocolate shake.", 159, None, True, False, "foods/milkshakes", "beverages"),
        ("Mint Mojito", "Sparkling lime cooler.", 109, None, True, False, "foods/mojito", "beverages"),
        ("Chocolate Brownie", "Rich dark chocolate fudge square.", 139, None, True, False, "foods/chocolate-brownie", "desserts"),
        ("Ice Cream Cup", "Creamy double scoop cup.", 109, None, True, False, "foods/ice-cream", "ice-cream"),
    ],
    "desserts": [
        ("Chocolate Brownie", "Warm Belgian dark chocolate brownie drizzled with hot ganache.", 159, 139, True, True, "foods/chocolate-brownie", "desserts"),
        ("New York Cheesecake", "Velvety baked cream cheese slice with berry coulis.", 229, 199, True, True, "foods/cheesecake", "desserts"),
        ("Ice Cream", "Artisan double-scoop vanilla & Belgian chocolate.", 149, 129, True, True, "foods/ice-cream", "ice-cream"),
        ("Gulab Jamun", "Traditional warm syrupy khoya gulab jamun (3 pcs).", 119, None, True, False, "foods/gulab-jamun", "desserts"),
        ("Rasmalai", "Saffron pistachio soaked malai patties.", 149, None, True, False, "foods/rasmalai", "desserts"),
        ("Milkshakes", "Thick gourmet Ferrero & Belgian cocoa milkshake.", 189, 159, True, True, "foods/milkshakes", "beverages"),
        ("Filter Coffee", "Aromatic roasted South Indian coffee.", 79, None, True, False, "foods/filter-coffee", "beverages"),
        ("Fresh Juice", "Freshly pressed seasonal fruit juice.", 129, None, True, False, "foods/fresh-juice", "beverages"),
        ("Mango Lassi", "Sweet Alphonso mango smoothie.", 129, None, True, False, "foods/mango-lassi", "beverages"),
        ("Garlic Bread", "Savory cheese herb toast.", 139, None, True, False, "foods/garlic-bread", "pizza"),
        ("Mint Mojito", "Crisp citrus cooler.", 119, None, True, False, "foods/mojito", "beverages"),
    ],
    "beverages": [
        ("Milkshakes", "Rich thick chocolate & vanilla bean milkshake.", 169, 139, True, True, "foods/milkshakes", "beverages"),
        ("Fresh Juice", "100% cold-pressed Valencia orange & pomegranate juice.", 139, 119, True, True, "foods/fresh-juice", "beverages"),
        ("Mango Lassi", "Creamy Alphonso mango yogurt chiller.", 129, 109, True, True, "foods/mango-lassi", "beverages"),
        ("Mint Mojito", "Fresh muddled mint, lime, and chilled fizz.", 119, None, True, False, "foods/mojito", "beverages"),
        ("Filter Coffee", "Hot traditional brass-tumbler filter coffee.", 69, None, True, False, "foods/filter-coffee", "beverages"),
        ("Ice Cream Float", "Scoop of vanilla bean in chilled root cream.", 149, None, True, False, "foods/ice-cream", "ice-cream"),
        ("Chocolate Brownie", "Gooey warm dark chocolate brownie.", 149, None, True, False, "foods/chocolate-brownie", "desserts"),
        ("Cheesecake", "Chilled berry cheesecake slice.", 199, None, True, False, "foods/cheesecake", "desserts"),
        ("Quinoa Power Bowl", "Fresh greens, quinoa, and avocado.", 229, None, True, False, "foods/quinoa-bowl", "healthy-food"),
        ("Caesar Salad", "Crisp romaine & herb dressing.", 199, None, True, False, "foods/caesar-salad", "healthy-food"),
        ("Samosa (2 Pcs)", "Crisp golden spiced potato pastry.", 79, None, True, False, "foods/samosa", "street-food"),
    ],
    "ice-cream": [
        ("Ice Cream", "Signature Madagascar vanilla & Belgian dark chocolate scoops.", 149, 129, True, True, "foods/ice-cream", "ice-cream"),
        ("Brownie Fudge Sundae", "Warm chocolate brownie topped with vanilla ice cream and hot fudge.", 219, 189, True, True, "foods/chocolate-brownie", "desserts"),
        ("Milkshakes", "Double-thick ice cream spun milkshake.", 179, 149, True, True, "foods/milkshakes", "beverages"),
        ("Cheesecake Gelato", "Creamy cheesecake swirl gelato cup.", 189, None, True, False, "foods/cheesecake", "desserts"),
        ("Mango Lassi Cooler", "Chilled mango yogurt swirl.", 129, None, True, False, "foods/mango-lassi", "beverages"),
        ("Fresh Juice", "Pressed berry & citrus juice.", 129, None, True, False, "foods/fresh-juice", "beverages"),
        ("Gulab Jamun & Ice Cream", "Hot gulab jamun paired with cold vanilla scoop.", 159, 139, True, False, "foods/gulab-jamun", "desserts"),
        ("Rasmalai Cup", "Saffron milk cake dessert.", 149, None, True, False, "foods/rasmalai", "desserts"),
        ("Filter Coffee Affogato", "Hot filter coffee poured over vanilla scoop.", 139, None, True, False, "foods/filter-coffee", "beverages"),
        ("Mojito Sorbet Cooler", "Zesty lime mint refresher.", 119, None, True, False, "foods/mojito", "beverages"),
        ("Belgian Brownie Bite", "Mini dark chocolate fudge square.", 99, None, True, False, "foods/chocolate-brownie", "desserts"),
    ],
    "healthy-food": [
        ("Quinoa Power Bowl", "Tri-color quinoa, roasted sweet potato, chickpeas, avocado, and tahini lemon dressing.", 279, 239, True, True, "foods/quinoa-bowl", "healthy-food"),
        ("Caesar Salad", "Crisp romaine lettuce, cherry tomatoes, parmesan, and light yogurt-herb dressing.", 239, 199, True, True, "foods/caesar-salad", "healthy-food"),
        ("Fresh Juice", "Cold-pressed immunity orange, carrot, and ginger elixir.", 149, 129, True, True, "foods/fresh-juice", "beverages"),
        ("Grilled Paneer Tikka Bowl", "Char-grilled cottage cheese cubes over sautéed greens.", 269, None, True, False, "foods/paneer-tikka", "healthy-food"),
        ("Palak Paneer Protein Box", "Iron-rich spinach puree with high-protein paneer.", 259, None, True, False, "foods/palak-paneer", "north-indian"),
        ("Steamed Idli & Sambar", "Low-oil probiotic fermented rice cakes with lentil sambar.", 99, None, True, False, "foods/idli", "south-indian"),
        ("Mint Mojito (Zero Sugar)", "Fresh lime & crushed mint sparkling hydration.", 109, None, True, False, "foods/mojito", "beverages"),
        ("Mango Chia Lassi", "Probiotic curd blended with fresh Alphonso mango.", 139, None, True, False, "foods/mango-lassi", "beverages"),
        ("Veggie Harvest Burger", "Whole-wheat bun with grilled garden patty.", 189, None, True, False, "foods/veggie-burger", "burgers"),
        ("Greek Yogurt Ice Cream", "Low-sugar probiotic frozen yogurt scoop.", 149, None, True, False, "foods/ice-cream", "ice-cream"),
        ("Dark Chocolate Oat Brownie", "Guilt-free roasted oat & cocoa square.", 149, None, True, False, "foods/chocolate-brownie", "desserts"),
    ],
    "street-food": [
        ("Pani Puri (8 Pcs)", "Crisp semolina puris with spiced tamarind & mint pani.", 89, 75, True, True, "foods/pani-puri", "street-food"),
        ("Pav Bhaji", "Buttery Mumbai spiced vegetable mash with toasted ladi pav.", 149, 129, True, True, "foods/pav-bhaji", "street-food"),
        ("Samosa (2 Pcs)", "Flaky golden pastry stuffed with spiced potatoes & green peas.", 69, None, True, True, "foods/samosa", "street-food"),
        ("Vada Pav (2 Pcs)", "Mumbai's iconic spicy batata vada in soft pav with dry garlic chutney.", 89, 79, True, False, "foods/vada-pav", "street-food"),
        ("Chole Bhature", "Fluffy golden bhature paired with Amritsari spiced chickpea curry.", 169, 149, True, True, "foods/chole-bhature", "street-food"),
        ("Shawarma", "Middle Eastern spiced chicken wrap with garlic sauce and pickled veggies.", 169, 149, False, True, "foods/shawarma", "street-food"),
        ("French Fries", "Masala-dusted street-style crispy fries.", 109, None, True, False, "foods/french-fries", "burgers"),
        ("Mango Lassi", "Chilled sweet mango curd drink.", 119, None, True, False, "foods/mango-lassi", "beverages"),
        ("Fresh Juice", "Freshly squeezed sugarcane & citrus juice.", 99, None, True, False, "foods/fresh-juice", "beverages"),
        ("Gulab Jamun", "Hot syrupy dessert.", 89, None, True, False, "foods/gulab-jamun", "desserts"),
        ("Rasmalai", "Chilled saffron sweet.", 119, None, True, False, "foods/rasmalai", "desserts"),
    ],
}

COUPONS_DATA = [
    ("FEAST50", "Flat ₹50 Off", "Save ₹50 on orders above ₹249", "flat", Decimal("50.00"), None, Decimal("249.00")),
    ("WELCOME20", "20% Off First Order", "Get 20% off up to ₹120 on orders above ₹199", "percentage", Decimal("20.00"), Decimal("120.00"), Decimal("199.00")),
    ("BIRYANI100", "Royal Biryani Feast ₹100 Off", "Save ₹100 on orders above ₹499", "flat", Decimal("100.00"), None, Decimal("499.00")),
    ("PIZZA40", "40% Off Pizza Cravings", "40% off up to ₹150 on minimum order ₹299", "percentage", Decimal("40.00"), Decimal("150.00"), Decimal("299.00")),
    ("SOUTH15", "15% Off South Indian Classics", "15% off up to ₹80 on orders above ₹149", "percentage", Decimal("15.00"), Decimal("80.00"), Decimal("149.00")),
    ("MIDNIGHT30", "Late Night 30% Off", "30% off up to ₹120 for midnight cravings", "percentage", Decimal("30.00"), Decimal("120.00"), Decimal("249.00")),
    ("WEEKEND25", "Weekend Special 25% Off", "25% off up to ₹125 on orders above ₹349", "percentage", Decimal("25.00"), Decimal("125.00"), Decimal("349.00")),
    ("COMBO75", "Flat ₹75 Off Combo Orders", "Flat ₹75 off on orders above ₹399", "flat", Decimal("75.00"), None, Decimal("399.00")),
    ("DESSERT15", "Sweet Tooth 15% Off", "15% off up to ₹70 on desserts & shakes", "percentage", Decimal("15.00"), Decimal("70.00"), Decimal("149.00")),
    ("FEASTVIP", "VIP Mega Saver ₹150 Off", "Flat ₹150 off on party orders above ₹799", "flat", Decimal("150.00"), None, Decimal("799.00")),
]


def _get_or_create_user(username: str, email: str, full_name: str, phone: str, role: str, password: str, is_approved: bool = True) -> User:
    user = User.query.filter((User.username == username) | (User.email == email)).first()
    if user:
        return user
    user = User(
        username=username,
        email=email,
        full_name=full_name,
        phone=phone,
        role=role,
        is_active=True,
        is_approved=is_approved,
        email_verified=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    return user


def run_seed():
    manifest = _load_image_manifest()
    now = utc_now_naive()

    # 1. Global Categories (12)
    global_cat_map = {}
    for idx, (name, slug, img_key, desc) in enumerate(GLOBAL_CATEGORIES, start=1):
        cat = Category.query.filter_by(slug=slug, is_global=True).first()
        if not cat:
            cat = Category(
                name=name,
                slug=slug,
                image_url=_img(manifest, img_key),
                description=desc,
                display_order=idx,
                is_global=True,
                is_active=True,
            )
            db.session.add(cat)
            db.session.flush()
        else:
            img_path = _img(manifest, img_key)
            if img_path:
                cat.image_url = img_path
        global_cat_map[slug] = cat

    # 2. Sample Users (Customers, Owners, Delivery Partners)
    customers = [
        _get_or_create_user("arjun_customer", "arjun@feastly.demo", "Arjun Menon", "9840112233", "customer", "Customer@123"),
        _get_or_create_user("priya_customer", "priya@feastly.demo", "Priya Sharma", "9840223344", "customer", "Customer@123"),
        _get_or_create_user("karthik_customer", "karthik@feastly.demo", "Karthik Raja", "9840334455", "customer", "Customer@123"),
    ]

    for c_user, line1, area in zip(
        customers,
        ["42 Habibullah Road, Flat 3B", "18 Boat Club 2nd Avenue", "105 Velachery Main Road"],
        ["T. Nagar", "RA Puram", "Velachery"],
    ):
        if Address.query.filter_by(user_id=c_user.id).count() == 0:
            db.session.add(
                Address(
                    user_id=c_user.id,
                    label="Home",
                    recipient_name=c_user.full_name,
                    phone=c_user.phone,
                    address_line1=line1,
                    landmark=f"Near {area} Metro",
                    city="Chennai",
                    state="Tamil Nadu",
                    postal_code="600017",
                    is_default=True,
                )
            )

    owners = [
        _get_or_create_user("owner_spice", "owner.spice@feastly.demo", "Imran Siddiqui", "9841001100", "restaurant_owner", "Owner@123"),
        _get_or_create_user("owner_south", "owner.south@feastly.demo", "Meenakshi Sundaram", "9841002200", "restaurant_owner", "Owner@123"),
        _get_or_create_user("owner_urban", "owner.urban@feastly.demo", "Rohan Kulkarni", "9841003300", "restaurant_owner", "Owner@123"),
        _get_or_create_user("owner_sweet", "owner.sweet@feastly.demo", "Ananya Iyer", "9841004400", "restaurant_owner", "Owner@123"),
    ]
    # 1 Pending owner for admin approval demo
    _get_or_create_user("pending_owner", "pending.owner@feastly.demo", "Vikram Malhotra", "9841009900", "restaurant_owner", "Owner@123", is_approved=False)

    riders = [
        _get_or_create_user("ravi_rider", "ravi.rider@feastly.demo", "Ravi Kumar", "9842001100", "delivery_partner", "Rider@123"),
        _get_or_create_user("arun_rider", "arun.rider@feastly.demo", "Arun Prakash", "9842002200", "delivery_partner", "Rider@123"),
        _get_or_create_user("vijay_rider", "vijay.rider@feastly.demo", "Vijay Anand", "9842003300", "delivery_partner", "Rider@123"),
    ]
    for r_user, v_no in zip(riders, ["TN-09-FE-1021", "TN-01-FE-4490", "TN-07-FE-8812"]):
        if not DeliveryPartner.query.filter_by(user_id=r_user.id).first():
            db.session.add(
                DeliveryPartner(
                    user_id=r_user.id,
                    vehicle_type="Motorcycle",
                    vehicle_number=v_no,
                    license_number=f"TN012026{r_user.id:04d}",
                    city="Chennai",
                    is_online=True,
                    is_available=True,
                    average_rating=Decimal("4.85"),
                    rating_count=12,
                    total_deliveries=15,
                    total_earnings=Decimal("675.00"),
                )
            )
    pending_rider = _get_or_create_user("pending_rider", "pending.rider@feastly.demo", "Suresh Babu", "9842009900", "delivery_partner", "Rider@123", is_approved=False)
    if not DeliveryPartner.query.filter_by(user_id=pending_rider.id).first():
        db.session.add(
            DeliveryPartner(
                user_id=pending_rider.id,
                vehicle_type="Scooter",
                vehicle_number="TN-02-FE-7731",
                license_number="TN0220260099",
                city="Chennai",
                is_online=False,
            )
        )

    # 3. 20 Restaurants + Categories + 220 Menu Items + Addons
    seeded_restaurants = []
    for idx, rdata in enumerate(RESTAURANTS_DATA):
        (
            name, slug, cuisine, addr, pin, img_key,
            open_t, close_t, veg_cls, del_fee, eta_mins,
            min_ord, cost_two, featured, template_key,
        ) = rdata
        owner = owners[idx % len(owners)]
        rest = Restaurant.query.filter_by(slug=slug).first()
        cover_url = _img(manifest, img_key)
        if not rest:
            rest = Restaurant(
                owner_id=owner.id,
                name=name,
                slug=slug,
                logo_url=cover_url,
                cover_image_url=cover_url,
                description=f"Authentic {cuisine} crafted fresh to order at {addr}.",
                cuisine_type=cuisine,
                address=addr,
                city="Chennai",
                state="Tamil Nadu",
                postal_code=pin,
                phone=f"044-4200{1000 + idx}",
                email=f"hello@{slug}.feastly.demo",
                opening_time=open_t,
                closing_time=close_t,
                average_rating=Decimal(str(round(4.2 + (idx % 7) * 0.1, 2))),
                review_count=18 + idx * 3,
                delivery_fee=Decimal(str(del_fee)),
                estimated_delivery_mins=eta_mins,
                minimum_order_amount=Decimal(str(min_ord)),
                average_cost_for_two=Decimal(str(cost_two)),
                veg_classification=veg_cls,
                is_active=True,
                is_featured=featured,
                is_accepting_orders=True,
            )
            db.session.add(rest)
            db.session.flush()
        else:
            if cover_url:
                rest.cover_image_url = cover_url
                rest.logo_url = cover_url

        seeded_restaurants.append(rest)

        # Create 2 local menu categories per restaurant
        cat_rec = Category.query.filter_by(restaurant_id=rest.id, slug="chef-specials").first()
        if not cat_rec:
            cat_rec = Category(
                restaurant_id=rest.id,
                name="Chef's Signature",
                slug="chef-specials",
                display_order=1,
                is_global=False,
            )
            db.session.add(cat_rec)
            db.session.flush()

        cat_sides = Category.query.filter_by(restaurant_id=rest.id, slug="sides-and-beverages").first()
        if not cat_sides:
            cat_sides = Category(
                restaurant_id=rest.id,
                name="Sides, Desserts & Drinks",
                slug="sides-and-beverages",
                display_order=2,
                is_global=False,
            )
            db.session.add(cat_sides)
            db.session.flush()

        # Seed 11 dishes per restaurant = 220 dishes total
        dishes = DISH_LIBRARY[template_key]
        for d_idx, (d_name, d_desc, price, disc_price, is_veg, bestseller, d_img_key, gcat_slug) in enumerate(dishes):
            item_slug = f"{slug}-{d_idx + 1}"
            item = MenuItem.query.filter_by(restaurant_id=rest.id, slug=item_slug).first()
            dish_img_url = _img(manifest, d_img_key)
            if not item:
                assigned_cat = cat_rec if d_idx < 6 else cat_sides
                gcat = global_cat_map.get(gcat_slug)
                item = MenuItem(
                    restaurant_id=rest.id,
                    category_id=assigned_cat.id,
                    global_category_id=gcat.id if gcat else None,
                    name=d_name,
                    slug=item_slug,
                    description=d_desc,
                    price=Decimal(str(price)),
                    discount_price=Decimal(str(disc_price)) if disc_price else None,
                    image_url=dish_img_url,
                    preparation_time_mins=15 + (d_idx % 4) * 5,
                    is_veg=is_veg,
                    is_available=True,
                    is_bestseller=bestseller,
                    customization_options={"Portion & Spice": ["Regular", "Chef Spicy", "Extra Rich / Large"]},
                    order_count=35 + (20 - idx) * 2 + (10 - d_idx) * 3,
                )
                db.session.add(item)
                db.session.flush()

                # Add 2 add-ons for primary dishes
                if d_idx < 5:
                    db.session.add(
                        MenuAddon(
                            menu_item_id=item.id,
                            name="Extra Cheese / Ghee Drizzle",
                            price=Decimal("35.00"),
                            is_veg=True,
                        )
                    )
                    db.session.add(
                        MenuAddon(
                            menu_item_id=item.id,
                            name="House Special Dip / Raita",
                            price=Decimal("25.00"),
                            is_veg=True,
                        )
                    )
            else:
                if dish_img_url:
                    item.image_url = dish_img_url

    # 4. 10 Promotional Coupons
    for code, title, desc, dtype, dval, max_d, min_o in COUPONS_DATA:
        if not Coupon.query.filter_by(code=code).first():
            db.session.add(
                Coupon(
                    code=code,
                    title=title,
                    description=desc,
                    discount_type=dtype,
                    discount_value=dval,
                    max_discount_amount=max_d,
                    min_order_amount=min_o,
                    usage_limit=500,
                    per_user_limit=5,
                    valid_from=now - timedelta(days=1),
                    valid_until=now + timedelta(days=90),
                    is_active=True,
                )
            )

    db.session.flush()

    # 5. Sample Completed & Active Orders + Reviews
    sample_orders_spec = [
        ("FST-20261220-DEMO01", customers[0], seeded_restaurants[0], riders[0], "Delivered", "razorpay", "paid", 5, 5, "Best Chicken Biryani in Chennai! Piping hot and fragrant."),
        ("FST-20261221-DEMO02", customers[1], seeded_restaurants[1], riders[1], "Delivered", "cod", "paid", 5, 4, "Crispy Masala Dosa and authentic filter coffee. Delivered early!"),
        ("FST-20261222-DEMO03", customers[2], seeded_restaurants[2], riders[2], "Delivered", "razorpay", "paid", 4, 5, "Wood-fired Margherita crust was spot on."),
        ("FST-20261223-DEMO04", customers[0], seeded_restaurants[3], riders[0], "Delivered", "cod", "paid", 5, 5, "Smash cheeseburger and fries arrived crisp and fresh."),
        ("FST-20261224-DEMO05", customers[1], seeded_restaurants[4], None, "Ready for Pickup", "cod", "pending", None, None, None),
        ("FST-20261224-DEMO06", customers[0], seeded_restaurants[0], None, "Preparing", "cod", "pending", None, None, None),
    ]

    for ord_no, cust, rest, rider, status, p_method, p_status, r_rate, d_rate, rev_txt in sample_orders_spec:
        if Order.query.filter_by(order_number=ord_no).first():
            continue
        menu_sample = MenuItem.query.filter_by(restaurant_id=rest.id).limit(2).all()
        if not menu_sample:
            continue
        subtotal = sum((m.effective_price for m in menu_sample), Decimal("0.00"))
        tax = (subtotal * Decimal("0.05")).quantize(Decimal("0.01"))
        platform_fee = Decimal("5.00")
        total = subtotal + rest.delivery_fee + tax + platform_fee

        order = Order(
            order_number=ord_no,
            customer_id=cust.id,
            restaurant_id=rest.id,
            delivery_partner_id=rider.id if rider else None,
            status=status,
            payment_method=p_method,
            payment_status=p_status,
            subtotal=subtotal,
            discount_amount=Decimal("0.00"),
            delivery_fee=rest.delivery_fee,
            tax_amount=tax,
            platform_fee=platform_fee,
            total_amount=total,
            delivery_partner_earning=Decimal("40.00"),
            delivery_recipient_name=cust.full_name,
            delivery_phone=cust.phone,
            delivery_address_snapshot=f"42 Habibullah Road, Chennai, Tamil Nadu - 600017",
            delivery_city="Chennai",
            delivery_postal_code="600017",
            estimated_delivery_at=now + timedelta(minutes=25),
            delivered_at=now - timedelta(hours=6) if status == "Delivered" else None,
        )
        db.session.add(order)
        db.session.flush()

        for m in menu_sample:
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=m.id,
                    item_name_snapshot=m.name,
                    unit_price_snapshot=m.effective_price,
                    quantity=1,
                    total_price=m.effective_price,
                    is_veg_snapshot=m.is_veg,
                )
            )
        db.session.add(
            OrderStatusHistory(
                order_id=order.id,
                old_status=None,
                new_status=status,
                changed_by_id=cust.id,
                notes=f"Sample order initialized in '{status}' state.",
            )
        )
        db.session.add(
            Payment(
                order_id=order.id,
                user_id=cust.id,
                payment_method=p_method,
                amount=total,
                currency="INR",
                status="captured" if (p_method == "razorpay" and p_status == "paid") else ("cod_collected" if p_status == "paid" else "cod_pending"),
                paid_at=order.delivered_at,
            )
        )
        if status == "Delivered" and r_rate:
            db.session.add(
                Review(
                    order_id=order.id,
                    customer_id=cust.id,
                    restaurant_id=rest.id,
                    delivery_partner_id=rider.id if rider else None,
                    restaurant_rating=r_rate,
                    delivery_rating=d_rate,
                    comment=rev_txt,
                    is_approved=True,
                )
            )

    db.session.commit()
    print(
        f"Seeded: {Category.query.filter_by(is_global=True).count()} global categories, "
        f"{Restaurant.query.count()} restaurants, {MenuItem.query.count()} menu items, "
        f"{Coupon.query.count()} coupons, {Order.query.count()} orders."
    )


if __name__ == "__main__":
    app = create_app()
    with app.app_context():
        run_seed()
