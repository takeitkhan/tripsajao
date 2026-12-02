"""Built-in place suggestions so an owner only has to pick a city. Works offline; anything missing can still be typed by hand.

Each entry is (place, country, region). For Bangladesh the region is the district or division; for others it is the country's state or nothing."""
BD = "Bangladesh"

# The 64 districts of Bangladesh (region = division)
_DISTRICTS = {
    "Dhaka": ["Dhaka", "Faridpur", "Gazipur", "Gopalganj", "Kishoreganj", "Madaripur", "Manikganj", "Munshiganj", "Narayanganj", "Narsingdi", "Rajbari", "Shariatpur", "Tangail"],
    "Chattogram": ["Chattogram", "Bandarban", "Brahmanbaria", "Chandpur", "Cumilla", "Cox's Bazar", "Feni", "Khagrachari", "Lakshmipur", "Noakhali", "Rangamati"],
    "Sylhet": ["Sylhet", "Habiganj", "Moulvibazar", "Sunamganj"],
    "Khulna": ["Khulna", "Bagerhat", "Chuadanga", "Jashore", "Jhenaidah", "Kushtia", "Magura", "Meherpur", "Narail", "Satkhira"],
    "Barishal": ["Barishal", "Barguna", "Bhola", "Jhalokathi", "Patuakhali", "Pirojpur"],
    "Rajshahi": ["Rajshahi", "Bogura", "Joypurhat", "Naogaon", "Natore", "Chapainawabganj", "Pabna", "Sirajganj"],
    "Rangpur": ["Rangpur", "Dinajpur", "Gaibandha", "Kurigram", "Lalmonirhat", "Nilphamari", "Panchagarh", "Thakurgaon"],
    "Mymensingh": ["Mymensingh", "Jamalpur", "Netrokona", "Sherpur"],
}

# Well-known places people travel to inside Bangladesh (region = district)
_BD_PLACES = [
    ("Sajek Valley", "Rangamati"), ("Kaptai", "Rangamati"), ("Nilgiri", "Bandarban"), ("Nilachol", "Bandarban"), ("Boga Lake", "Bandarban"), ("Thanchi", "Bandarban"),
    ("Ruma", "Bandarban"), ("Alikadam", "Bandarban"), ("Lama", "Bandarban"), ("Inani Beach", "Cox's Bazar"), ("Himchari", "Cox's Bazar"), ("Teknaf", "Cox's Bazar"),
    ("Saint Martin's Island", "Cox's Bazar"), ("Maheshkhali", "Cox's Bazar"), ("Ukhiya", "Cox's Bazar"), ("Kuakata", "Patuakhali"), ("Sundarbans", "Khulna"),
    ("Mongla", "Bagerhat"), ("Srimangal", "Moulvibazar"), ("Lawachara", "Moulvibazar"), ("Jaflong", "Sylhet"), ("Ratargul", "Sylhet"), ("Bisnakandi", "Sylhet"),
    ("Lalakhal", "Sylhet"), ("Tanguar Haor", "Sunamganj"), ("Sonargaon", "Narayanganj"), ("Bhawal National Park", "Gazipur"), ("Madhabkunda", "Moulvibazar"),
    ("Paharpur", "Naogaon"), ("Mahasthangarh", "Bogura"), ("Tetulia", "Panchagarh"), ("Lalbagh", "Dhaka"), ("Bhairab", "Kishoreganj"), ("Kuakata Sea Beach", "Patuakhali"),
    ("Sreemangal", "Moulvibazar"), ("Bichanakandi", "Sylhet"), ("Nijhum Dwip", "Noakhali"), ("Chittagong Hill Tracts", "Chattogram"), ("Dhaka Cantonment", "Dhaka"),
    ("Gulshan", "Dhaka"), ("Uttara", "Dhaka"), ("Banani", "Dhaka"), ("Purbachal", "Dhaka"), ("Keraniganj", "Dhaka"), ("Savar", "Dhaka"), ("Mawa", "Munshiganj"),
    ("Padma Bridge", "Shariatpur"), ("Gazipur Resort Zone", "Gazipur"), ("Sylhet City", "Sylhet"), ("Chattogram City", "Chattogram"), ("Kaptai Lake", "Rangamati"),
]

# Big cities around the world (place, country)
_WORLD = """Abu Dhabi|United Arab Emirates;Dubai|United Arab Emirates;Sharjah|United Arab Emirates;Doha|Qatar;Riyadh|Saudi Arabia;Jeddah|Saudi Arabia;Makkah|Saudi Arabia;Madinah|Saudi Arabia;Kuwait City|Kuwait;Muscat|Oman;Manama|Bahrain;Amman|Jordan;Beirut|Lebanon;Istanbul|Turkey;Ankara|Turkey;Antalya|Turkey;Cappadocia|Turkey;Cairo|Egypt;Sharm El Sheikh|Egypt;Hurghada|Egypt;Marrakech|Morocco;Casablanca|Morocco;Tunis|Tunisia;Nairobi|Kenya;Zanzibar|Tanzania;Cape Town|South Africa;Johannesburg|South Africa;Lagos|Nigeria;Accra|Ghana;Addis Ababa|Ethiopia;Mauritius|Mauritius;Victoria|Seychelles;
Delhi|India;Mumbai|India;Kolkata|India;Chennai|India;Bengaluru|India;Hyderabad|India;Goa|India;Jaipur|India;Agra|India;Varanasi|India;Udaipur|India;Kochi|India;Alleppey|India;Munnar|India;Darjeeling|India;Gangtok|India;Shimla|India;Manali|India;Leh|India;Srinagar|India;Rishikesh|India;Shillong|India;Guwahati|India;Andaman and Nicobar|India;
Kathmandu|Nepal;Pokhara|Nepal;Thimphu|Bhutan;Paro|Bhutan;Colombo|Sri Lanka;Kandy|Sri Lanka;Galle|Sri Lanka;Male|Maldives;Karachi|Pakistan;Lahore|Pakistan;Islamabad|Pakistan;Kabul|Afghanistan;Tashkent|Uzbekistan;Samarkand|Uzbekistan;Almaty|Kazakhstan;Baku|Azerbaijan;Tbilisi|Georgia;Yerevan|Armenia;Tehran|Iran;Baghdad|Iraq;
Bangkok|Thailand;Phuket|Thailand;Chiang Mai|Thailand;Pattaya|Thailand;Krabi|Thailand;Koh Samui|Thailand;Kuala Lumpur|Malaysia;Penang|Malaysia;Langkawi|Malaysia;Kota Kinabalu|Malaysia;Singapore|Singapore;Jakarta|Indonesia;Bali|Indonesia;Yogyakarta|Indonesia;Hanoi|Vietnam;Ho Chi Minh City|Vietnam;Da Nang|Vietnam;Phnom Penh|Cambodia;Siem Reap|Cambodia;Vientiane|Laos;Luang Prabang|Laos;Yangon|Myanmar;Manila|Philippines;Cebu|Philippines;Palawan|Philippines;Bandar Seri Begawan|Brunei;
Beijing|China;Shanghai|China;Guangzhou|China;Shenzhen|China;Chengdu|China;Hong Kong|Hong Kong;Macau|Macau;Taipei|Taiwan;Tokyo|Japan;Osaka|Japan;Kyoto|Japan;Seoul|South Korea;Busan|South Korea;Jeju|South Korea;Ulaanbaatar|Mongolia;
London|United Kingdom;Edinburgh|United Kingdom;Manchester|United Kingdom;Birmingham|United Kingdom;Dublin|Ireland;Paris|France;Nice|France;Lyon|France;Marseille|France;Amsterdam|Netherlands;Brussels|Belgium;Berlin|Germany;Munich|Germany;Frankfurt|Germany;Hamburg|Germany;Vienna|Austria;Zurich|Switzerland;Geneva|Switzerland;Rome|Italy;Milan|Italy;Venice|Italy;Florence|Italy;Naples|Italy;Madrid|Spain;Barcelona|Spain;Seville|Spain;Lisbon|Portugal;Porto|Portugal;Athens|Greece;Santorini|Greece;Prague|Czechia;Budapest|Hungary;Warsaw|Poland;Krakow|Poland;Copenhagen|Denmark;Stockholm|Sweden;Oslo|Norway;Helsinki|Finland;Reykjavik|Iceland;Moscow|Russia;Saint Petersburg|Russia;Kyiv|Ukraine;Bucharest|Romania;Sofia|Bulgaria;Belgrade|Serbia;Zagreb|Croatia;Dubrovnik|Croatia;
New York|United States;Los Angeles|United States;San Francisco|United States;Chicago|United States;Miami|United States;Las Vegas|United States;Washington, D.C.|United States;Boston|United States;Seattle|United States;Houston|United States;Dallas|United States;Orlando|United States;Honolulu|United States;Toronto|Canada;Vancouver|Canada;Montreal|Canada;Mexico City|Mexico;Cancun|Mexico;Havana|Cuba;Panama City|Panama;San Jose|Costa Rica;Bogota|Colombia;Lima|Peru;Cusco|Peru;Santiago|Chile;Buenos Aires|Argentina;Rio de Janeiro|Brazil;Sao Paulo|Brazil;
Sydney|Australia;Melbourne|Australia;Brisbane|Australia;Perth|Australia;Auckland|New Zealand;Queenstown|New Zealand;Fiji|Fiji""".replace("\n", "")


def _build() -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for division, names in _DISTRICTS.items():
        for n in names:
            out.append((n, BD, f"{division} Division"))
    for n, district in _BD_PLACES:
        out.append((n, BD, f"{district} district"))
    for item in _WORLD.split(";"):
        item = item.strip()
        if item:
            n, c = item.split("|")
            out.append((n, c, ""))
    return out


PLACES: list[tuple[str, str, str]] = _build()
COUNTRIES: list[str] = sorted({c for _, c, _ in PLACES}, key=lambda c: (c != BD, c))


def search(q: str | None, country: str | None = None, limit: int = 12) -> list[dict]:
    """Places whose name starts with the text first, then those that contain it. Without text: Bangladesh first."""
    needle = (q or "").strip().lower()
    cn = (country or "").strip().lower()
    rows = [p for p in PLACES if not cn or p[1].lower() == cn]
    if needle:
        starts = [p for p in rows if p[0].lower().startswith(needle)]
        contains = [p for p in rows if needle in p[0].lower() and p not in starts]
        rows = starts + contains
    return [{"city": n, "country": c, "region": r or None} for n, c, r in rows[:limit]]
