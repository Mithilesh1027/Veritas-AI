"""Small gazetteer used for location extraction. Deliberately limited: unknown places are NOT detected."""
import re

STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa", "Gujarat", "Haryana",
    "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
    "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana",
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Jammu and Kashmir", "Ladakh", "Puducherry",
    "Chandigarh", "Andaman and Nicobar Islands",
]
CITIES = [
    "New Delhi", "Delhi", "Mumbai", "Pune", "Nagpur", "Solapur", "Nashik", "Aurangabad", "Thane", "Kolkata",
    "Chennai", "Bengaluru", "Bangalore", "Hyderabad", "Ahmedabad", "Surat", "Vadodara", "Jaipur", "Lucknow",
    "Kanpur", "Patna", "Bhopal", "Indore", "Ranchi", "Raipur", "Bhubaneswar", "Guwahati", "Visakhapatnam",
    "Coimbatore", "Kochi", "Thiruvananthapuram", "Chandigarh", "Amritsar", "Ludhiana", "Varanasi", "Agra",
    "Noida", "Gurugram", "Gurgaon", "Dehradun", "Srinagar", "London", "Washington", "New York", "Beijing",
    "Shanghai", "Tokyo", "Paris", "Berlin", "Moscow", "Dubai", "Singapore", "Geneva", "Brussels",
]
COUNTRIES = [
    "India", "Pakistan", "China", "Bangladesh", "Nepal", "Sri Lanka", "Bhutan", "Afghanistan", "Myanmar",
    "United States", "United Kingdom", "United Arab Emirates", "Russia", "Ukraine", "France", "Germany",
    "Italy", "Spain", "Japan", "South Korea", "North Korea", "Australia", "Canada", "Brazil", "Mexico",
    "Saudi Arabia", "Iran", "Iraq", "Israel", "Egypt", "Turkey", "Indonesia", "Malaysia", "Thailand",
    "Vietnam", "South Africa", "Nigeria", "Kenya", "Argentina", "USA", "UK", "UAE",
]

INDIA_PLACES = set(STATES) | set(CITIES[: CITIES.index("London")]) | {"India"}

LOCATION_KIND: dict[str, str] = {}
for _names, _kind in ((STATES, "STATE"), (CITIES, "CITY"), (COUNTRIES, "COUNTRY")):
    for _n in _names:
        LOCATION_KIND.setdefault(_n, _kind)

_alts = "|".join(re.escape(n) for n in sorted(LOCATION_KIND, key=len, reverse=True))
LOCATION_RE = re.compile(rf"(?<![A-Za-z])(?:{_alts})(?![A-Za-z])")
