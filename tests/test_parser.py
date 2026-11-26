"""
Parser tests. Run with:   pytest -v
Add every new sentence you collect from a real salesman here —
the pass rate is your "accuracy" number for the expo poster.
"""
import pytest

from app import seed
from app.parser import parse_order, read_quantity, tokenize

PRODUCTS = [{"id": i, "name": n, "unit": u, "aliases": al}
            for i, (n, u, _p, _g, _s, _r, al) in enumerate(seed.PRODUCTS, start=1)]
SHOPS = [{"id": i, "name": n, "aliases": al}
         for i, (n, _a, _ph, al) in enumerate(seed.SHOPS, start=1)]


def items(text):
    r = parse_order(text, PRODUCTS, SHOPS)
    return r["shop"] and r["shop"]["name"], [(i["product_name"], i["qty"], i["unit"]) for i in r["items"]]


# (spoken sentence, expected shop, expected [(product, qty, unit)])
CASES = [
    ("முருகன் ஸ்டோர்ஸ், ரெண்டு கிலோ அரிசி, மூணு பாக்கெட் பால்", "Murugan Stores",
     [("Ponni Rice", 2, "kg"), ("Aavin Milk 500ml", 3, "packet")]),
    ("murugan stores 10 box parle g and 5 litre oil", "Murugan Stores",
     [("Parle-G Biscuit", 10, "box"), ("Sunflower Oil", 5, "litre")]),
    ("அரிசி ரெண்டு கிலோ பால் மூணு பாக்கெட்", None,
     [("Ponni Rice", 2, "kg"), ("Aavin Milk 500ml", 3, "packet")]),
    ("rendu kilo arisi moonu packet paal anju sopu", None,
     [("Ponni Rice", 2, "kg"), ("Aavin Milk 500ml", 3, "packet"), ("Lifebuoy Soap", 5, "piece")]),
    ("lakshmi kadai இருபத்தி ஐந்து கிலோ சர்க்கரை கடலை எண்ணெய் ஒரு லிட்டர்", "Lakshmi Provisions",
     [("Sugar", 25, "kg"), ("Groundnut Oil", 1, "litre")]),
    ("balaji 500 gram rava arai kilo paruppu", "Sri Balaji Supermarket",
     [("Rava", 0.5, "kg"), ("Toor Dal", 0.5, "kg")]),
    ("அரிசியும் பாலும் எண்ணெயும்", None,
     [("Ponni Rice", 1, "kg"), ("Aavin Milk 500ml", 1, "packet"), ("Sunflower Oil", 1, "litre")]),
    ("2kg ponni rice, 2.5 litre sunflower oil", None,
     [("Ponni Rice", 2, "kg"), ("Sunflower Oil", 2.5, "litre")]),
    ("டீ தூள் ரெண்டு பாக்கெட் காபி ஒரு பாக்கெட்", None,
     [("Tea Powder 250g", 2, "packet"), ("Coffee Powder 200g", 1, "packet")]),
    ("anbu kadai twenty five kg sugar ten packet salt", "Anbu Traders",
     [("Sugar", 25, "kg"), ("Salt 1kg", 10, "packet")]),
    ("ரெண்டு கிலோ அரிசியும் மூணு பாக்கெட் பாலும்", None,
     [("Ponni Rice", 2, "kg"), ("Aavin Milk 500ml", 3, "packet")]),
    ("selvam 2 dozen soap", "Selvam Kirana",
     [("Lifebuoy Soap", 24, "piece")]),
    ("pathu box good day venum", None,
     [("Good Day Biscuit", 10, "box")]),
    # real sentence from the first live test (Chrome adds a full stop at the end)
    ("மணிக்கடை ரெண்டு கிலோ அரிசி மூணு கிலோ கோதுமை.", "Mani Stores",
     [("Ponni Rice", 2, "kg"), ("Wheat Atta", 3, "kg")]),
    # slightly mis-heard words must still match
    ("moonu kilo arsi rendu packet pal", None,
     [("Ponni Rice", 3, "kg"), ("Aavin Milk 500ml", 2, "packet")]),
]


@pytest.mark.parametrize("text,shop,expected", CASES)
def test_sentences(text, shop, expected):
    got_shop, got = items(text)
    assert got_shop == shop
    assert got == expected


def test_quantities():
    assert read_quantity(["இருபத்தி", "ஐந்து"]) == 25
    assert read_quantity(["two", "hundred"]) == 200
    assert read_quantity(["onnarai"]) == 1.5
    assert read_quantity(["arai"]) == 0.5
    assert read_quantity(["kilo"]) is None


def test_tokenize_splits_digits_and_units():
    assert tokenize("2kg rice") == ["2", "kg", "rice"]
    assert tokenize("parle-g") == ["parle", "g"]


def test_unknown_product_is_flagged():
    r = parse_order("anbu 3 packet xyzabc", PRODUCTS, SHOPS)
    assert r["shop"]["name"] == "Anbu Traders"
    assert r["items"][0]["status"] == "unknown"
    assert r["items"][0]["product_id"] is None


def test_wrong_unit_is_flagged_for_checking():
    r = parse_order("5 box rice", PRODUCTS, SHOPS)
    assert r["items"][0]["product_name"] == "Ponni Rice"
    assert r["items"][0]["status"] == "check"
    assert "sold per kg" in r["items"][0]["note"]


def test_unknown_shop_is_not_turned_into_a_product():
    r = parse_order("ராஜா கடை ரெண்டு கிலோ அரிசி மூணு கிலோ கோதுமை", PRODUCTS, SHOPS)
    assert r["shop"]["unknown"] is True
    assert r["shop"]["id"] is None
    assert [(i["product_name"], i["qty"]) for i in r["items"]] == [("Ponni Rice", 2), ("Wheat Atta", 3)]


def test_item_first_order_is_not_mistaken_for_a_shop():
    r = parse_order("அரிசி ரெண்டு கிலோ பால் மூணு பாக்கெட்", PRODUCTS, SHOPS)
    assert r["shop"] is None
