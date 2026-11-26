"""
Fuzzy string matching, written from scratch (no external libraries).

Why we need it: speech recognition is never perfect. A salesman may say
"arisi" and Chrome may hear "arsi" or "அரிசி" or "அரிசிய". Exact matching
would fail, so we measure *how close* two words are instead.
"""


def levenshtein(a: str, b: str) -> int:
    """
    Edit distance: the minimum number of single-character edits
    (insert, delete, replace) needed to turn `a` into `b`.

        levenshtein("paal", "pal")   -> 1  (delete one 'a')
        levenshtein("sopu", "soap")  -> 2

    Classic dynamic programming. Instead of a full table we keep only
    two rows, so memory is O(len(b)) and time is O(len(a) * len(b)).
    """
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)

    prev = list(range(len(b) + 1))          # row for the empty prefix of a
    for i, ca in enumerate(a, start=1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            cur[j] = min(
                prev[j] + 1,         # delete ca
                cur[j - 1] + 1,      # insert cb
                prev[j - 1] + cost,  # replace (or keep if equal)
            )
        prev = cur
    return prev[-1]


def similarity(a: str, b: str) -> float:
    """
    Similarity between 0.0 (completely different) and 1.0 (identical),
    based on edit distance relative to the longer word.

        similarity("paal", "pal")  -> 0.75
        similarity("rice", "rice") -> 1.0
    """
    a = a.strip().lower()
    b = b.strip().lower()
    if not a and not b:
        return 1.0
    longest = max(len(a), len(b))
    return 1.0 - levenshtein(a, b) / longest
