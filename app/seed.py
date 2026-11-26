"""
Demo data so the app looks alive on expo day.
Edit these lists to match a real distributor you talk to.
"""

SALESMEN = [
    ("Karthik", "9876500001"),
    ("Priya", "9876500002"),
    ("Arun", "9876500003"),
]

# name, area, phone, aliases (Tamil script + short names people actually say)
# Phone numbers are left empty on purpose: a made-up number could belong to a real
# person. The salesman types the real number once and the app remembers it.
SHOPS = [
    ("Murugan Stores", "Katpadi", "",
     ["murugan", "murugan kadai", "முருகன் ஸ்டோர்ஸ்", "முருகன் கடை", "முருகன்"]),
    ("Lakshmi Provisions", "Gandhi Nagar", "",
     ["lakshmi", "lakshmi kadai", "லட்சுமி புரொவிஷன்ஸ்", "லட்சுமி கடை", "லட்சுமி"]),
    ("Sri Balaji Supermarket", "Vellore Fort", "",
     ["balaji", "balaji supermarket", "பாலாஜி சூப்பர் மார்க்கெட்", "பாலாஜி"]),
    ("Anbu Traders", "Sathuvachari", "",
     ["anbu", "anbu kadai", "அன்பு டிரேடர்ஸ்", "அன்பு கடை", "அன்பு"]),
    ("Mani Stores", "Katpadi", "",
     ["mani", "mani kadai", "mani stores", "மணி கடை", "மணிக்கடை", "மணி ஸ்டோர்ஸ்", "மணி"]),
    ("Selvam Kirana", "Bagayam", "",
     ["selvam", "selvam kadai", "செல்வம் கிரானா", "செல்வம் கடை", "செல்வம்"]),
]

# name, unit, price (Rs per unit), GST %, stock, reorder level, aliases
PRODUCTS = [
    ("Ponni Rice", "kg", 58, 5, 900, 200,
     ["rice", "arisi", "ponni arisi", "ponni", "அரிசி", "பொன்னி அரிசி", "பொன்னி"]),
    ("Aavin Milk 500ml", "packet", 24, 0, 400, 100,
     ["milk", "paal", "aavin", "aavin milk", "பால்", "ஆவின்", "ஆவின் பால்"]),
    ("Sugar", "kg", 44, 5, 350, 80,
     ["sugar", "seeni", "sakkarai", "சர்க்கரை", "சீனி", "ஜீனி"]),
    ("Sunflower Oil", "litre", 145, 5, 300, 60,
     ["oil", "sunflower oil", "ennai", "ennei", "எண்ணெய்", "எண்ணை", "சன்ஃப்ளவர் ஆயில்", "ஆயில்"]),
    ("Groundnut Oil", "litre", 190, 5, 40, 50,
     ["groundnut oil", "kadalai ennai", "kadalai ennei", "கடலை எண்ணெய்", "கடலை எண்ணை"]),
    ("Parle-G Biscuit", "box", 240, 18, 120, 30,
     ["parle g", "parle", "biscuit", "parle biscuit", "பார்லே ஜி", "பார்லே", "பிஸ்கட்"]),
    ("Good Day Biscuit", "box", 300, 18, 80, 20,
     ["good day", "goodday", "குட் டே", "குட்டே"]),
    ("Lifebuoy Soap", "piece", 38, 18, 600, 150,
     ["soap", "sopu", "soppu", "lifebuoy", "சோப்பு", "சோப்", "லைப்பாய்"]),
    ("Toor Dal", "kg", 160, 5, 25, 40,
     ["toor dal", "dal", "paruppu", "thuvaram paruppu", "பருப்பு", "துவரம் பருப்பு"]),
    ("Salt 1kg", "packet", 28, 0, 500, 100,
     ["salt", "uppu", "உப்பு"]),
    ("Tea Powder 250g", "packet", 130, 5, 150, 40,
     ["tea", "tea powder", "tea thool", "டீ", "டீ தூள்", "தேயிலை"]),
    ("Coffee Powder 200g", "packet", 160, 5, 90, 30,
     ["coffee", "coffee powder", "kaapi", "காபி", "காபி தூள்"]),
    ("Wheat Atta", "kg", 52, 5, 400, 100,
     ["atta", "wheat", "wheat flour", "godhumai", "godhumai maavu", "கோதுமை", "கோதுமை மாவு", "ஆட்டா"]),
    ("Rava", "kg", 56, 5, 200, 50,
     ["rava", "ravai", "sooji", "ரவை", "ரவா"]),
]
