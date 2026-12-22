"""Small conservative Roman Hindi vocabulary. Unresolved negatives stop the turn."""

import re

NUMBERS = {
    "ek": 1,
    "do": 2,
    "teen": 3,
    "chaar": 4,
    "char": 4,
    "paanch": 5,
    "panch": 5,
    "chhe": 6,
    "saat": 7,
    "aath": 8,
    "nau": 9,
    "das": 10,
}
WORDS = "|".join(NUMBERS)
INGREDIENTS = {
    "mungphali": "peanut",
    "moongfali": "peanut",
    "mungfali": "peanut",
    "moongphali": "peanut",
    "doodh": "dairy",
    "dudh": "dairy",
    "anda": "egg",
    "ande": "egg",
    "soya": "soy",
}
# Recognizers can return Devanagari. Translate only whole known tokens.
HINDI = {
    "एक": "ek",
    "दो": "do",
    "तीन": "teen",
    "चार": "chaar",
    "पाँच": "paanch",
    "पांच": "paanch",
    "छह": "chhe",
    "सात": "saat",
    "आठ": "aath",
    "नौ": "nau",
    "दस": "das",
    "सौ": "sau",
    "रुपये": "rupaye",
    "रुपए": "rupaye",
    "कम": "kam",
    "से": "se",
    "तक": "tak",
    "मिनट": "minute",
    "में": "mein",
    "मुझे": "mujhe",
    "चाहिए": "chahiye",
    "दिखाओ": "dikhao",
    "बिना": "bina",
    "के": "ke",
    "और": "aur",
    "इसे": "ise",
    "इसको": "isko",
    "कर": "kar",
    "करो": "karo",
    "हटाओ": "hatao",
    "हटा": "hata",
    "पानी": "pani",
    "पूरी": "puri",
    "पुरी": "puri",
    "डोसा": "dosa",
    "इडली": "idli",
    "बिरयानी": "biryani",
    "पनीर": "paneer",
    "चावल": "rice",
    "रोटी": "roti",
    "दाल": "dal",
    "शाकाहारी": "veg",
    "जैन": "jain",
    "दूध": "doodh",
    "मूंगफली": "moongfali",
    "मूँगफली": "moongfali",
    "अंडा": "anda",
    "सोया": "soya",
    "तीखा": "teekha",
    "ज्यादा": "zyada",
    "ज़्यादा": "zyada",
    "बिल्कुल": "bilkul",
    "नहीं": "nahi",
    "नही": "nahi",
}
SIGNAL = re.compile(
    r"[\u0900-\u097f]|\b(?:ise|sasta|daal|bhi|mehenga|mahanga|rupaye|tak|mein|nikal|nikaal|dikha|chahiye|chahie|nahi|nahin|mat|bina|mujhe|dikhao|teekha|tikkaa|kam|karo|hatao|isko|kal|ya|lekin|bilkul|mangao|moongfali|doodh|haan)\b"
)


def translate(value: str) -> str | None:
    if not SIGNAL.search(value):
        return value
    value = re.sub(r"[\u0900-\u0963]+", lambda m: HINDI.get(m[0], m[0]), value.rstrip("।"))
    if re.search(r"[\u0900-\u0965]", value):
        return None
    value = re.sub(r"^aur ", "also ", value)
    if re.search(r"\b(?:kal|ya|lekin|par|haan|mat|shayad)\b", value):
        return None
    if m := re.fullmatch(
        r"(pehla|pehlaa|dusra|doosra|teesra)(?: wala)? (?:add karo|add kar do|daal do)", value
    ):
        index = {
            "pehla": "first",
            "pehlaa": "first",
            "dusra": "second",
            "doosra": "second",
            "teesra": "third",
        }
        return "add " + index[m[1]]
    if value in {"isko sasta karo", "sasta wala dikhao", "kuch sasta dikhao"}:
        return "cheaper alternative"
    if value in {"mere usual dikhao", "mera usual dikhao"}:
        return "my usual"
    if re.fullmatch(r"(?:isko|ise) (?:hatao|hata do|nikaal do|nikal do)", value):
        return "remove it"
    if m := re.fullmatch(rf"(?:isko|ise) ({WORDS}|[1-9]\d?) (?:kar do|karo)", value):
        return f"make it {NUMBERS.get(m[1], m[1])}"
    if re.fullmatch(r"(?:isko )?kam (?:teekha|tikha|spicy) (?:karo|kar do)", value):
        return "swap for less spicy"
    value = re.sub(r"\b(paani|pani)[ -]?(?:poori|puri)\b", "pani puri", value)
    value = re.sub(r"\b(?:zyada|jyada) (?:teekha|tikha|spicy) nahin?\b", "mild", value)
    value = re.sub(r"\b(?:dikha do|mujhe|chahiye|chahie|dikhao)\b", " ", value)
    value = re.sub(r"\b(?:teekha|tikha)\b", "spicy", value)

    def exclude(m: re.Match[str]) -> str:
        return "without " + INGREDIENTS.get(m[1], m[1])

    value = re.sub(r"\b(\w+)\s+(?:bilkul\s+)?nahin?\b", exclude, value)

    def pair(m: re.Match[str]) -> str:
        return " ".join("without " + INGREDIENTS.get(word, word) for word in m.groups() if word)

    value = re.sub(r"\bbina (\w+)(?: aur (\w+))?(?: ke)?\b", pair, value)
    value = re.sub(r"\b(\d{1,3}) min(?:ute)?s? mein\b", r"within \1 minutes", value)

    def cap(m: re.Match[str]) -> str:
        return "under " + str(int(NUMBERS.get(m[1], m[1])) * (100 if m[2] else 1))

    value = re.sub(rf"₹?\b({WORDS}|\d+)( sau)?(?: rupaye)? se kam\b", cap, value)
    value = re.sub(
        rf"₹?\b({WORDS}|\d+)( sau)?(?: rupaye)? tak\b",
        lambda m: cap(m).replace("under", "up to"),
        value,
    )
    if m := re.fullmatch(rf"({WORDS}|\d+)( sau)? rupaye", value):
        return cap(m).replace("under", "up to")
    value = " ".join(value.split())
    if m := re.match(rf"^({WORDS})\s+", value):
        value = str(NUMBERS[m[1]]) + " " + value[m.end() :]
    if re.search(
        rf"\b(?:{WORDS}|kar|karo|aur|bhi|bina|kam|nahi|nahin|hatao|bilkul|isko|sau|mangao)\b", value
    ):
        return None
    return value


def localize(reply: str) -> str:
    if reply.startswith("What is your maximum"):
        return "Aapka total budget kitna hai?"
    if reply.startswith("Which dish or cuisine"):
        return "Kaunsi dish ya cuisine chahiye?"
    if reply.startswith("These alternatives"):
        return "Yeh options saste hain. Kaunsa item chahiye?"
    if reply.startswith("Which displayed"):
        return "Kaunsa option add karein?"
    if reply.startswith("Review closed. Nothing"):
        return "Review band ho gaya. Order place nahi hua."
    if reply.startswith("No current review"):
        return "Abhi koi valid review nahi hai. Naya review dikhayein?"
    if reply.startswith("Order placed."):
        return "Order ho gaya. Delivery yahan track karein."
    if reply.startswith("One more approval"):
        return "₹2,000 se zyada hai. Total dobara dekhein aur alag se confirm karein."
    if "Please review the items" in reply:
        return "Items, delivery aur total check karein. Order abhi place nahi hua."
    if m := re.match(r"Here are matching dishes for (\d+) portions", reply):
        return f"Ek hi dish ke {m[1]} portions hain. Daam ek portion ka hai. Kaunsa add karein?"
    if reply.startswith("Here are matching") or reply.startswith("Here are more"):
        return "Yeh options aapki limits mein hain. Kaunsa add karein?"
    if reply.startswith("No dish meets"):
        return "In limits mein kuch nahi mila. Kya aur dekhein?"
    if reply.startswith("Which basket"):
        return "Basket mein kaunsa item? Dish ID bhejein."
    if reply.startswith("What would"):
        return "Aapko kya chahiye? Ek baar mein ek request bhejein."
    if reply.startswith("Your basket is empty"):
        return "Basket khaali hai."
    return reply
