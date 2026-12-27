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
    "मैं": "main",
    "हूँ": "hoon",
    "हूं": "hoon",
    "है": "hai",
    "एलर्जी": "allergy",
    "मीठा": "meetha",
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
    r"[\u0900-\u097f]|\b(?:andar|ander|ise|sasta|daal(?= do\b)|hoon|hu|hun|beech|meetha|sabse|bhi|mehenga|mahanga|rupaye|tak|mein|nikal|nikaal|dikha|chahiye|chahie|nahi|nahin|mat|bina|mujhe|dikhao|teekha|tikha|kuch|achha|accha|bhai|zyada|jyada|pehlaa?|dusra|doosra|teesra|mera|kahan|hai|kya|batao|namaste|kam|karo|hatao|isko|kal|ya|lekin|bilkul|mangao|moongfali|doodh|haan)\b"
)


def translate(value: str) -> str | None:
    if not SIGNAL.search(value):
        return value
    value = re.sub(r"[\u0900-\u0963]+", lambda m: HINDI.get(m[0], m[0]), value.rstrip("।"))
    if re.search(r"[\u0900-\u0965]", value):
        return None
    if value in {
        "mera basket dikhao",
        "mera cart dikhao",
        "basket mein kya hai",
        "cart mein kya hai",
    }:
        return "show my basket"
    if value in {"mera order kahan hai", "order kahan hai"}:
        return "track order"
    if re.fullmatch(r"(?:bhai )?kuch (?:accha|achha|acha) (?:batao|suggest karo)", value):
        return "show food"
    value = re.sub(r"^bhai[ ,]+", "", value)
    if value in {"search reset karo", "filters hatao", "search filters hatao"}:
        return "reset search"
    value = re.sub(r"\b(?:dinner|lunch) ke liye\b", lambda m: m[0].split()[0], value)
    value = re.sub(r"\bkya (?:mil (?:sakta|sakti) hai|milega)\b", "", value).strip()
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
    if re.fullmatch(r"sabse sasta(?: wala)?(?: dikhao)?", value):
        return "cheapest"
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
    if m := re.fullmatch(
        r"(?:main|mai) (veg(?:etarian)?|jain|eggetarian|non[- ]?veg) (?:hoon|hu|hun)(?:[.,]? (.+))?",
        value,
    ):
        tail = m[2] or ""
        if re.fullmatch(r"kuch sasta(?: sa)?(?: dikhao| chahiye)?", tail):
            return f"i am {m[1]} affordable"
        value = f"i am {m[1]} {tail}".strip()
    elif m := re.fullmatch(r"mujhe (tree nuts?|\w+)(?: se)? allergy hai(?:[.,]? (.+))?", value):
        value = f"show {m[2] or ''} without {INGREDIENTS.get(m[1], m[1])}"
    elif re.search(r"\b(?:hoon|hu|hun|allergy hai)\b", value):
        return None
    value = re.sub(r"^sabse sasta(?: wala)? ", "cheapest ", value)
    value = re.sub(r"\bmeetha\b", "desserts", value)
    value = re.sub(r"\b(\d+) se (\d+) ke beech\b", r"between \1 and \2", value)
    value = re.sub(r"\b(paani|pani)[ -]?(?:poori|puri)\b", "pani puri", value)
    value = re.sub(r"\b(?:zyada|jyada) (?:teekha|tikha|spicy) nahin?\b", "mild", value)
    value = re.sub(r"\b(?:dikha do|mujhe|chahiye|chahie|dikhao)\b", " ", value)
    value = re.sub(r"\b(?:teekha|tikha)\b", "spicy", value)

    def exclude(m: re.Match[str]) -> str:
        return "without " + INGREDIENTS.get(m[1], m[1])

    value = re.sub(r"\b(\w+)\s+(?:bilkul\s+)?nahin?\b(?: (?:chalega|chalegi)\b)?", exclude, value)

    def pair(m: re.Match[str]) -> str:
        return " ".join("without " + INGREDIENTS.get(word, word) for word in m.groups() if word)

    value = re.sub(r"\bbina (\w+)(?: aur (\w+))?(?: ke)?\b", pair, value)
    value = re.sub(r"\b(\d{1,3}) min(?:ute)?s? (?:mein|me)\b", r"within \1 minutes", value)

    if re.search(r"\bkuch\b", value):
        value = re.sub(r"\bkuch\b", " ", value).strip()
        if not value.startswith(("show ", "find ")):
            value = "show " + (value or "food")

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
    if m := re.search(r' (Active chat limits: .+?\.) Say "reset search" to clear them\.', reply):
        return (
            localize(reply.replace(m[0], "", 1)) + f' {m[1]} Hatane ke liye "reset search" likhein.'
        )
    if reply.startswith("Search filters cleared."):
        return "Search filters hat gaye. Profile aur basket ki limits abhi bhi laagu hain. Kya dekhein?"
    if reply.startswith("Order service unavailable."):
        return "Order service abhi uplabdh nahi hai. Dobara koshish karne se pehle basket check karein."
    statuses = {
        "Order placed.": "Order place ho gaya.",
        "Order accepted.": "Kitchen ne order accept kar liya hai.",
        "Order preparing.": "Aapka order ban raha hai.",
        "Order out for delivery.": "Aapka order delivery ke liye nikal gaya hai.",
        "Order delivered.": "Aapka order deliver ho gaya hai.",
        "Order cancelled.": "Aapka order cancel ho gaya hai.",
    }
    if reply in statuses:
        return statuses[reply]
    if reply.startswith("No kitchens are open"):
        if opening := re.search(r"(\d\d:\d\d)( tomorrow)? IST\.", reply):
            day = "kal " if opening[2] else ""
            return f"Abhi aapke shehar mein sabhi kitchen band hain. Agla kitchen {day}{opening[1]} IST par khulega."
        return "Abhi aapke shehar mein sabhi kitchen band hain. Thodi der baad try karein."
    if m := re.fullmatch(r"I kept your earlier limit of under (₹[\d.]+)\. (.+)", reply):
        return f"Pehle ki limit rakhi hai, {m[1]} se kam. " + localize(m[2])
    if m := re.fullmatch(r"I kept your earlier (₹[\d.]+) limit\. (.+)", reply):
        return f"Pehle ki {m[1]} ki limit rakhi hai. " + localize(m[2])
    if m := re.match(r"These keep your total (under|at or below) (₹[\d.]+)\.", reply):
        relation = "se kam" if m[1] == "under" else "tak"
        return f"Inse total {m[2]} {relation} rahega. Kaunsa chahiye?"
    if m := re.match(r"I couldn't find a match with that (₹[\d.]+) limit", reply):
        return f"{m[1]} ki limit mein koi match nahi mila. Doosri dish dekhein?"
    if m := re.match(r"Your basket limit is (₹[\d.]+)\.", reply):
        return f"Basket ki limit {m[1]} hai. Is limit mein options dekhein?"
    if reply.startswith("I’ve put meal options first"):
        return "Meal ke options pehle hain. Menu mein portion size nahi diya hai. Kaunsa chahiye?"
    if reply.startswith("These fit your budget, but"):
        return "Yeh budget mein hain. Menu mein portion size nahi diya hai. Kaunsa chahiye?"
    if reply.startswith(
        ("I couldn't match that exact restaurant", "I couldn't match an open kitchen")
    ):
        return "In limits mein woh restaurant nahi mila. Kaunsa restaurant try karein?"
    if reply.startswith("I couldn't add a match"):
        return "Basket ke kitchen mein in limits mein match nahi mila. Wahin se kuch aur dekhein?"
    if reply.startswith("The food labels could not be verified"):
        return "Khaane ke labels verify nahi ho sake. Koi aur dish dekhein?"
    if reply.startswith("Here are some sweet"):
        return "Yeh meethe options hain. Kaunsa chahiye?"
    if reply.startswith("Lowest price first"):
        return "Sabse sasta pehle hai. Kaunsa chahiye?"
    if reply.startswith("Shortest delivery time first"):
        return "Sabse jaldi aane wala pehle hai. Kaunsa chahiye?"
    if reply.startswith("Highest dish rating first"):
        return "Sabse zyada rating wala pehle hai. Kaunsa chahiye?"
    if reply.startswith("Which dishes should I compare"):
        return "Kaunsi dishes compare karein?"
    if reply.startswith("Those spice preferences conflict"):
        return "Spice ki limits alag hain. Kam teekha ya zyada teekha?"
    if reply.startswith("Which price range") or reply.startswith("Those prices conflict"):
        return "Daam ki range kya rakhein? Pehle chhota daam batayein."
    if reply.startswith("There are too many kitchens"):
        return "Ek baar mein itne kitchen compare nahi kar sakta. Kaunsi dish ya cuisine dekhein?"
    if reply.startswith("What is your maximum"):
        return "Aapka total budget kitna hai?"
    if reply.startswith("Which dish or cuisine"):
        return "Kaunsi dish ya cuisine chahiye?"
    if m := re.match(r"These portions cost (₹[0-9.]+–₹[0-9.]+) each", reply):
        return f"Ek portion ka daam {m[1]} hai. Kaunsa add karein?"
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
    if m := re.fullmatch(r"Your basket now has (\d+) of that dish\. Total ₹([\d.]+)\. (.+)", reply):
        count = "ka 1 portion hai" if m[1] == "1" else f"ke {m[1]} portion hain"
        return f"Basket mein is dish {count}. Total ₹{m[2]}. " + localize(m[3])
    review = "Please review the items, delivery and total before confirming."
    if reply.startswith(review):
        return (
            "Order abhi place nahi hua. Confirm karne se pehle items, delivery aur total check karein."
            + reply.removeprefix(review)
        )
    if reply.startswith("That would exceed the active budget limit"):
        return "Isse active budget limit paar hoga. Basket nahi badli. Sasta option dekhein?"
    if m := re.match(r"That would exceed your ₹([\d.]+) limit", reply):
        return f"Isse ₹{m[1]} ka budget paar hoga. Basket nahi badli. Sasta option dekhein?"
    if reply.startswith("Removed that item. "):
        return "Item hata diya. " + localize(reply.removeprefix("Removed that item. "))
    if m := re.match(
        r"Your basket has (\d+) items? for ₹([\d.]+)\. Estimated delivery is (\d+)", reply
    ):
        verb = "hai" if m[1] == "1" else "hain"
        return f"Basket mein {m[1]} item {verb}. Total ₹{m[2]}. Delivery lagbhag {m[3]} minute mein hogi."
    if reply.startswith(("Which order", "Which of your displayed")):
        return "Kaunsa order dekhna hai? Neeche apna order chunein."
    if reply.startswith("You haven’t placed"):
        return "Abhi koi order nahi hai. Kya khana chahenge?"
    if m := re.fullmatch(
        r"Namaste! Your basket comes to (₹[\d.]+)\. Would you like to change it or review it\?",
        reply,
    ):
        return f"Namaste! Basket ka total {m[1]} hai. Kuch badlein ya review karein?"
    if reply.startswith("Namaste! Would you like to choose"):
        return "Namaste! Inmein se kuch chunein ya kuch aur dekhein?"
    if reply.startswith("Namaste!"):
        return "Namaste! Aaj kya khana chahenge?"
    if reply.startswith("I couldn't find an available dessert"):
        return "Koi mithai nahi mili. Kuch aur dekhein?"
    if reply.startswith(("I couldn't find", "I couldn't add a match")):
        return "In sharton mein koi dish nahi mili. Kya aur dekhein?"
    if reply.startswith("There’s no dish"):
        return "Abhi koi dish nahi chuni ja sakti. Kya dhoondhein?"
    if reply.startswith(("Please pick an option", "Which single dish", "Which of these dishes")):
        return "Kaunsi ek dish add karein?"
    if reply.startswith("Which dish should"):
        return "Kaunsi dish chahiye? Basket nahi badli."
    if reply.startswith("Several kitchens"):
        return "Yeh dish kai jagah milti hai. Kis kitchen se add karein?"
    if m := re.match(r"Here are matching dishes for (\d+) portions", reply):
        return f"Ek hi dish ke {m[1]} portions hain. Daam ek portion ka hai. Kaunsa add karein?"
    if m := re.match(r"These choices bring your basket to (₹[0-9.]+–₹[0-9.]+)\.", reply):
        return (
            f"In options se basket ka total {m[1]} hoga. Daam ek portion ka hai. Kaunsa add karein?"
        )
    if m := re.match(r"No eligible basket total in (₹[0-9.]+–₹[0-9.]+)\.", reply):
        return f"{m[1]} mein koi option nahi mila. Doosra budget try karein?"
    if m := re.search(r"(?:arrive|estimates are|matching dish) within (\d+) minutes", reply):
        if "no matching" in reply:
            return f"{m[1]} minute mein koi matching dish nahi mili. Koi aur dish dekhein?"
        return f"Yeh options {m[1]} minute mein aa sakte hain. Kaunsa chahiye?"
    if reply.startswith("These are mild"):
        return "Inka spice level 5 mein se 2 ya usse kam hai. Kaunsa chahiye?"
    if reply.startswith(("These keep your total", "Here are a few", "I found one match")):
        return "Yeh options aapki pasand ke hisaab se hain. Kaunsa chahiye?"
    if reply.startswith("Here are matching") or reply.startswith("Here are more"):
        return "Yeh options aapki limits mein hain. Kaunsa add karein?"
    if reply.startswith("No dish meets"):
        return "In limits mein kuch nahi mila. Kya aur dekhein?"
    if reply.startswith("Which basket"):
        return "Basket mein kaunsa item? Item number ya dish ID bhejein."
    if reply.startswith("What would"):
        return "Aapko kya chahiye? Ek baar mein ek request bhejein."
    if reply.startswith("Your basket is empty"):
        return "Basket khaali hai."
    return reply
