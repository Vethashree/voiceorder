"""
VoiceOrder parser — the heart of the project.

Turns a spoken order (Tamil, English or Tanglish) into structured items.

    "முருகன் ஸ்டோர்ஸ், ரெண்டு கிலோ அரிசி, மூணு பாக்கெட் பால்"
        -> shop : Murugan Stores
           items: Ponni Rice x 2 kg, Aavin Milk x 3 packet

    "murugan stores 10 box parle g and 5 litre oil"
        -> shop : Murugan Stores
           items: Parle-G x 10 box, Sunflower Oil x 5 litre

Pipeline:
    1. tokenize      - lowercase, split "2kg" -> "2 kg", strip Tamil "-um" suffix
    2. detect shop   - fuzzy-match the first words against known shop names
    3. segment       - split the sentence into one chunk per item
    4. read quantity - number words (Tamil/English/Tanglish), fractions, digits
    5. read unit     - kilo / packet / box / litre ...
    6. match product - fuzzy match against product names + aliases
    7. convert units - e.g. "500 gram" of a product sold per kg -> 0.5 kg

All functions are pure (no database access), which makes them easy to test.
"""
import re

from .fuzzy import similarity

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

NUMBERS = {
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "hundred": 100,
    # Tanglish (Tamil written in English letters)
    "oru": 1, "onnu": 1, "ondru": 1, "rendu": 2, "irandu": 2, "randu": 2,
    "moonu": 3, "munu": 3, "moondru": 3, "naalu": 4, "nalu": 4,
    "anju": 5, "ainthu": 5, "aaru": 6, "ezhu": 7, "elu": 7, "ettu": 8,
    "onbadhu": 9, "ombadhu": 9, "pathu": 10, "padhu": 10,
    "iruvathu": 20, "irupathu": 20, "muppathu": 30, "naarpathu": 40,
    "aimbathu": 50, "nooru": 100,
    # Tanglish combining forms: "iruvathi anju" = 25
    "iruvathi": 20, "irupathi": 20, "muppathi": 30, "naarpathi": 40, "aimbathi": 50,
    # Tamil script
    "ஒரு": 1, "ஒன்று": 1, "ஒன்னு": 1, "இரண்டு": 2, "ரெண்டு": 2,
    "மூன்று": 3, "மூணு": 3, "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5,
    "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10,
    "பதினொன்று": 11, "பன்னிரண்டு": 12, "பதினைந்து": 15,
    "இருபது": 20, "முப்பது": 30, "நாற்பது": 40, "ஐம்பது": 50, "நூறு": 100,
    # Tamil combining forms: "இருபத்தி ஐந்து" = 25
    "இருபத்தி": 20, "இருபத்து": 20, "முப்பத்தி": 30, "முப்பத்து": 30,
    "நாற்பத்தி": 40, "நாற்பத்து": 40, "ஐம்பத்தி": 50, "ஐம்பத்து": 50,
}

FRACTIONS = {
    "half": 0.5, "quarter": 0.25,
    "arai": 0.5, "kaal": 0.25, "mukkal": 0.75, "onnarai": 1.5, "rendarai": 2.5,
    "அரை": 0.5, "கால்": 0.25, "முக்கால்": 0.75,
    "ஒன்றரை": 1.5, "ஒன்னரை": 1.5, "ரெண்டரை": 2.5,
}

UNITS = {
    "kg": "kg", "kgs": "kg", "kilo": "kg", "kilos": "kg", "kilogram": "kg", "கிலோ": "kg",
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g", "கிராம்": "g",
    "l": "litre", "ltr": "litre", "litre": "litre", "litres": "litre",
    "liter": "litre", "liters": "litre", "லிட்டர்": "litre",
    "ml": "ml", "மில்லி": "ml",
    "packet": "packet", "packets": "packet", "pocket": "packet", "pkt": "packet",
    "பாக்கெட்": "packet", "பாக்கெட்டு": "packet", "பாக்கெட்கள்": "packet",
    "box": "box", "boxes": "box", "petti": "box", "பெட்டி": "box", "பாக்ஸ்": "box",
    "bag": "bag", "bags": "bag", "moottai": "bag", "mootai": "bag",
    "மூட்டை": "bag", "பேக்": "bag",
    "piece": "piece", "pieces": "piece", "pcs": "piece", "பீஸ்": "piece",
    "bottle": "bottle", "bottles": "bottle", "பாட்டில்": "bottle",
    "dozen": "dozen", "டஜன்": "dozen",
}

# (spoken unit, product unit) -> multiply quantity by this
UNIT_CONVERSIONS = {
    ("g", "kg"): 0.001, ("kg", "g"): 1000,
    ("ml", "litre"): 0.001, ("litre", "ml"): 1000,
    ("dozen", "piece"): 12,
}

# Words that separate one item from the next
SEPARATORS = {",", "and", "then", "um", "matrum", "apram", "appuram",
              "மற்றும்", "அப்புறம்", "அப்றம்"}

# Words that carry no meaning for the order
FILLERS = {"venum", "vendum", "kudunga", "podunga", "please", "of", "the", "a",
           "order", "sir", "anna", "வேணும்", "வேண்டும்", "குடுங்க", "கொடுங்க",
           "போடுங்க", "அண்ணா"}

MATCH_THRESHOLD = 0.72     # >= this: confident product match
SUGGEST_THRESHOLD = 0.45   # >= this: show as "did you mean...?"
SHOP_THRESHOLD = 0.75

_NUMBER_RE = re.compile(r"^\d+(\.\d+)?$")
_I_VOWEL_SIGNS = ("ி", "ீ", "ை")   # Tamil vowel signs that take a "ய" glide before "உம்"


# ---------------------------------------------------------------------------
# Step 1: tokenize
# ---------------------------------------------------------------------------

def strip_tamil_suffix(word: str) -> str:
    """
    Tamil joins "and" to the noun: அரிசியும் = அரிசி + உம், பாலும் = பால் + உம்.
    Remove that suffix so the word matches the product name.
    """
    if word.endswith("யும்") and len(word) > 5 and word[-5] in _I_VOWEL_SIGNS:
        return word[:-4]                       # அரிசியும் -> அரிசி
    if word.endswith("வும்") and len(word) > 5:
        return word[:-4]
    if word.endswith("ும்") and len(word) > 4:
        return word[:-3] + "்"                 # பாலும் -> பால், எண்ணெயும் -> எண்ணெய்
    return word


def tokenize(text: str) -> list[str]:
    text = text.lower()
    text = re.sub(r"(\d+(?:\.\d+)?)\s*([a-z]+)", r"\1 \2", text)   # 2kg -> 2 kg
    text = re.sub(r"[,;।!?\n]+", " , ", text)                       # punctuation = separator
    text = re.sub(r"\.(?!\d)", " , ", text)                         # full stop, but keep 2.5
    text = text.replace("-", " ")                                   # parle-g -> parle g
    tokens = []
    for t in text.split():
        base = strip_tamil_suffix(t)
        tokens.append(base)
        if base != t:            # அரிசியும் = "rice AND", so the suffix also separates items
            tokens.append(",")
    return tokens


# ---------------------------------------------------------------------------
# Token classification
# ---------------------------------------------------------------------------

def is_quantity(tok: str) -> bool:
    return tok in NUMBERS or tok in FRACTIONS or bool(_NUMBER_RE.match(tok))


def is_unit(tok: str) -> bool:
    return tok in UNITS


def is_product_word(tok: str) -> bool:
    return not (is_quantity(tok) or is_unit(tok) or tok in FILLERS or tok in SEPARATORS)


# ---------------------------------------------------------------------------
# Step 2: detect the shop
# ---------------------------------------------------------------------------

def best_shop_match(words: list[str], shops: list[dict]):
    """Return (score, shop) for the shop whose name/alias best matches `words`."""
    phrase = " ".join(words)
    best = (0.0, None)
    for shop in shops:
        for alias in [shop["name"], *shop.get("aliases", [])]:
            score = similarity(phrase, alias)
            if score > best[0]:
                best = (score, shop)
    return best


def split_groups(tokens: list[str]) -> list[list[str]]:
    """Split on separators (commas, 'and', 'um' ...)."""
    groups, cur = [], []
    for t in tokens:
        if t in SEPARATORS:
            if cur:
                groups.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        groups.append(cur)
    return groups


SHOP_WORDS = {"kadai", "kada", "stores", "store", "traders", "provisions", "supermarket",
              "mart", "கடை", "ஸ்டோர்ஸ்", "ஸ்டோர்", "டிரேடர்ஸ்", "மளிகை", "சூப்பர்"}


def detect_shop(groups: list[list[str]], shops: list[dict], products: list[dict] | None = None):
    """
    The salesman usually starts with the shop name:
        "murugan stores 10 box parle g"  or  "முருகன் ஸ்டோர்ஸ், ரெண்டு கிலோ அரிசி"
    Try the leading words of the first group (longest prefix first), and
    any later group that has no quantity in it.
    Returns (shop, score, groups_with_shop_words_removed).
    """
    if not shops or not groups:
        return None, 0.0, groups

    first = groups[0]
    lead = []
    for t in first:
        if is_quantity(t):
            break
        lead.append(t)

    for size in range(min(4, len(lead)), 0, -1):
        score, shop = best_shop_match(lead[:size], shops)
        if score >= SHOP_THRESHOLD:
            rest = first[size:]
            new_groups = ([rest] if rest else []) + groups[1:]
            return shop, score, new_groups

    for i, g in enumerate(groups[1:], start=1):
        if not any(is_quantity(t) for t in g):
            score, shop = best_shop_match(g, shops)
            if score >= SHOP_THRESHOLD:
                return shop, score, groups[:i] + groups[i + 1:]

    # Unknown shop: "மணிக்கடை ரெண்டு கிலோ அரிசி ..."
    # The leading words are not a known shop AND not a product, and they are
    # followed by "quantity ... product". Treat them as a shop name we don't
    # know yet, instead of wrongly turning them into a product.
    rest = first[len(lead):]
    if lead and rest and is_quantity(rest[0]) and any(is_product_word(t) for t in rest):
        looks_like_shop = any(w in SHOP_WORDS or any(w.endswith(k) for k in ("கடை", "kadai"))
                              for w in lead)
        product_score = rank_products(lead, products)[0][0] if products else 0.0
        if looks_like_shop or product_score < MATCH_THRESHOLD:
            unknown = {"id": None, "name": " ".join(lead), "unknown": True}
            return unknown, 0.0, [rest] + groups[1:]

    return None, 0.0, groups


# ---------------------------------------------------------------------------
# Step 3: split a group into one segment per item
# ---------------------------------------------------------------------------

def split_items(group: list[str]) -> list[list[str]]:
    """
    People say items in two orders, sometimes mixed in one sentence:
        quantity-first: "rendu kilo arisi moonu packet paal"
        item-first:     "அரிசி ரெண்டு கிலோ பால் மூணு பாக்கெட்"
    Rule: once the current item already has BOTH a quantity and a product,
    a new quantity or a new product word (one that does not continue the
    product name) starts the next item.
    """
    segments, cur = [], []
    prev = None
    for t in group:
        has_product = any(is_product_word(x) for x in cur)
        has_qty = any(is_quantity(x) for x in cur)
        complete = has_product and has_qty
        if complete and is_quantity(t) and not (prev and is_quantity(prev)):
            segments.append(cur)
            cur = []
        elif complete and is_product_word(t) and not (prev and is_product_word(prev)):
            segments.append(cur)
            cur = []
        cur.append(t)
        if t not in FILLERS:
            prev = t
    if cur:
        segments.append(cur)
    return [s for s in segments if any(is_product_word(t) or is_quantity(t) for t in s)]


def direct_score(words: list[str], products: list[dict]) -> float:
    """How well the WHOLE phrase matches its best product (no sub-phrases)."""
    phrase = " ".join(words)
    return max((similarity(phrase, a) for p in products
                for a in [p["name"], *p.get("aliases", [])]), default=0.0)


def split_joined_products(seg: list[str], products: list[dict]) -> list[list[str]]:
    """
    Two products said back-to-back with nothing between them end up in one segment:
        "25 kilo சர்க்கரை கடலை எண்ணெய் ஒரு லிட்டர்"  (sugar + groundnut oil)
    If the whole phrase is not a product but it splits cleanly into two products,
    split the segment there (recursively, for 3+ products in a row).
    """
    idx = [i for i, t in enumerate(seg) if is_product_word(t)]
    words = [seg[i] for i in idx]
    if len(words) < 2 or direct_score(words, products) >= MATCH_THRESHOLD:
        return [seg]
    for k in range(1, len(words)):
        if idx[k] != idx[k - 1] + 1:
            continue                       # only split between adjacent words
        if (direct_score(words[:k], products) >= MATCH_THRESHOLD and
                max(direct_score(words[k:k + n], products) for n in range(1, len(words) - k + 1))
                >= MATCH_THRESHOLD):
            cut = idx[k]
            return [seg[:cut]] + split_joined_products(seg[cut:], products)
    return [seg]


def attach_orphan_quantities(segments: list[list[str]]) -> list[list[str]]:
    """
    "கடலை எண்ணெய் ஒரு லிட்டர்" can end up as [கடலை எண்ணெய்] + [ஒரு லிட்டர்].
    A quantity with no product belongs to the product just before it,
    if that product has no quantity yet.
    """
    out = []
    for seg in segments:
        orphan = not any(is_product_word(t) for t in seg)
        if orphan and out and not any(is_quantity(t) for t in out[-1]):
            out[-1] = out[-1] + seg
        else:
            out.append(seg)
    return out


# ---------------------------------------------------------------------------
# Step 4 & 5: quantity and unit
# ---------------------------------------------------------------------------

def read_quantity(tokens: list[str]):
    """
    Combine number words into one value.
        ["rendu"]               -> 2
        ["இருபத்தி", "ஐந்து"]   -> 25   (tens + units)
        ["two", "hundred"]      -> 200
        ["arai"]                -> 0.5
        ["onnarai"]             -> 1.5
    Returns None if no quantity was spoken.
    """
    total, prev = None, None
    for t in tokens:
        if t in FRACTIONS:
            total = (total or 0) + FRACTIONS[t]
            prev = None
            continue
        if _NUMBER_RE.match(t):
            v = float(t)
        elif t in NUMBERS:
            v = NUMBERS[t]
        else:
            continue
        if total is None:
            total = v
        elif prev is not None and prev >= 20 and prev % 10 == 0 and prev < 100 and v < 10:
            total += v                                  # twenty + five
        elif v == 100 and total < 10:
            total *= 100                                # two hundred
        else:
            total += v
        prev = v
    return total


def read_unit(tokens: list[str]):
    for t in tokens:
        if t in UNITS:
            return UNITS[t]
    return None


def convert_quantity(qty: float, spoken_unit, product_unit: str):
    """Convert to the unit the product is sold in. Returns (qty, warning_or_None)."""
    if spoken_unit is None or spoken_unit == product_unit:
        return qty, None
    factor = UNIT_CONVERSIONS.get((spoken_unit, product_unit))
    if factor:
        return qty * factor, None
    return qty, f"You said '{spoken_unit}' but this product is sold per {product_unit}. Please check."


# ---------------------------------------------------------------------------
# Step 6: match the product
# ---------------------------------------------------------------------------

def score_alias(words: list[str], alias: str) -> float:
    """
    Compare the spoken words with one product alias.
    Also tries every sub-phrase, so extra words ("nalla ponni arisi")
    do not spoil the match. Sub-phrase matches get a small penalty.
    """
    best = similarity(" ".join(words), alias)
    n = len(words)
    for size in range(1, n):
        for i in range(n - size + 1):
            best = max(best, 0.95 * similarity(" ".join(words[i:i + size]), alias))
    return best


def rank_products(words: list[str], products: list[dict]) -> list[tuple[float, dict]]:
    ranked = []
    for p in products:
        score = max(score_alias(words, a) for a in [p["name"], *p.get("aliases", [])])
        ranked.append((score, p))
    ranked.sort(key=lambda x: x[0], reverse=True)
    return ranked


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def parse_order(text: str, products: list[dict], shops: list[dict] | None = None) -> dict:
    tokens = tokenize(text)
    groups = split_groups(tokens)
    shop, shop_score, groups = detect_shop(groups, shops or [], products)

    items = []
    for group in groups:
        segments = attach_orphan_quantities(
            [part for seg in split_items(group) for part in split_joined_products(seg, products)])
        for seg in segments:
            words = [t for t in seg if is_product_word(t)]
            qty = read_quantity(seg)
            spoken_unit = read_unit(seg)
            item = {
                "heard": " ".join(seg),
                "product_id": None,
                "product_name": None,
                "qty": qty if qty is not None else 1,
                "unit": spoken_unit,
                "spoken_unit": spoken_unit,
                "confidence": 0.0,
                "status": "unknown",          # matched | check | unknown
                "suggestions": [],
                "note": None,
            }
            if not words:
                item["note"] = "Quantity heard but no product name."
                items.append(item)
                continue

            ranked = rank_products(words, products)
            best_score, best = ranked[0] if ranked else (0.0, None)
            item["confidence"] = round(best_score, 2)
            item["suggestions"] = [
                {"id": p["id"], "name": p["name"], "score": round(s, 2)}
                for s, p in ranked[:3] if s >= SUGGEST_THRESHOLD
            ]

            if best and best_score >= SUGGEST_THRESHOLD:
                item["product_id"] = best["id"]
                item["product_name"] = best["name"]
                item["status"] = "matched" if best_score >= MATCH_THRESHOLD else "check"
                qty_conv, note = convert_quantity(item["qty"], spoken_unit, best["unit"])
                item["qty"] = round(qty_conv, 3)
                item["unit"] = best["unit"]
                if note:
                    item["note"] = note
                    item["status"] = "check"
            else:
                item["note"] = "Product not recognised. Please choose it."
            items.append(item)

    return {
        "text": text,
        "shop": ({"id": shop["id"], "name": shop["name"], "score": round(shop_score, 2),
                  "unknown": shop.get("unknown", False)}
                 if shop else None),
        "items": items,
    }
