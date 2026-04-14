"""
Identity Generator - Creates realistic fake identities for account creation.
"""

import random
import string
import uuid
from datetime import datetime, timedelta

FIRST_NAMES = [
    "Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Avery", "Quinn",
    "Sage", "Rowan", "Parker", "Logan", "Drew", "Blake", "Reese", "Emery",
    "Finley", "Hayden", "Jamie", "Kai", "Luca", "Milo", "Noel", "Owen",
    "Peyton", "Ryan", "Sam", "Tyler", "Uma", "Val", "West", "Xander",
    "Yasmine", "Zara", "Aaron", "Bella", "Chris", "Diana", "Ethan", "Fiona",
    "George", "Hannah", "Ivan", "Julia", "Kevin", "Laura", "Mark", "Nina",
    "Oliver", "Priya", "Quincy", "Rachel", "Steven", "Tara", "Uma", "Victor",
    "Wendy", "Xena", "Yara", "Zoe", "Adam", "Brianna", "Cole", "Daisy"
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
    "Davis", "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson",
    "Martin", "Lee", "Perez", "Thompson", "White", "Harris", "Sanchez",
    "Clark", "Ramirez", "Lewis", "Robinson", "Walker", "Young", "Allen",
    "King", "Wright", "Scott", "Torres", "Nguyen", "Hill", "Flores", "Green",
    "Adams", "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell",
    "Carter", "Roberts", "Phillips", "Evans", "Turner", "Parker", "Collins"
]

ADJECTIVES = ["cool", "fast", "smart", "wild", "chill", "dark", "bright", "real", "indie", "urban"]
NOUNS = ["tiger", "wolf", "fox", "eagle", "hawk", "bear", "lion", "shark", "viper", "storm"]


def generate_full_name():
    first = random.choice(FIRST_NAMES)
    last = random.choice(LAST_NAMES)
    return first, last, f"{first} {last}"


def generate_username(first_name, last_name):
    """Generate a realistic Instagram username."""
    strategies = [
        lambda: f"{first_name.lower()}{last_name.lower()}{random.randint(1, 999)}",
        lambda: f"{first_name.lower()}_{last_name.lower()}",
        lambda: f"{first_name.lower()}{random.randint(100, 9999)}",
        lambda: f"the_{first_name.lower()}_{random.choice(ADJECTIVES)}",
        lambda: f"{random.choice(ADJECTIVES)}_{first_name.lower()}",
        lambda: f"{first_name.lower()}.{last_name.lower()}{random.randint(1, 99)}",
        lambda: f"{first_name.lower()}{random.choice(NOUNS)}",
        lambda: f"_{first_name.lower()}{random.randint(10, 999)}_",
    ]
    username = random.choice(strategies)()
    # Ensure it's 3-30 chars and valid
    username = username[:30].replace(" ", "").lower()
    if len(username) < 3:
        username += str(random.randint(100, 999))
    return username


def generate_password(length=14):
    """Generate a strong password."""
    chars = string.ascii_letters + string.digits + "!@#$%"
    pwd = (
        random.choice(string.ascii_uppercase) +
        random.choice(string.ascii_lowercase) +
        random.choice(string.digits) +
        random.choice("!@#$%") +
        ''.join(random.choices(chars, k=length - 4))
    )
    # Shuffle
    pwd_list = list(pwd)
    random.shuffle(pwd_list)
    return ''.join(pwd_list)


def generate_birthday():
    """Generate a random birthday (18-35 years old)."""
    today = datetime.now()
    min_age = 18
    max_age = 35
    days_range = (max_age - min_age) * 365
    random_days = random.randint(min_age * 365, (min_age * 365) + days_range)
    dob = today - timedelta(days=random_days)
    return {
        "month": str(dob.month),
        "day": str(dob.day),
        "year": str(dob.year),
        "formatted": dob.strftime("%B %d, %Y")
    }


def generate_identity():
    """Generate a complete fake identity."""
    first, last, full_name = generate_full_name()
    username = generate_username(first, last)
    password = generate_password()
    birthday = generate_birthday()

    return {
        "first_name": first,
        "last_name": last,
        "full_name": full_name,
        "username": username,
        "password": password,
        "birthday": birthday,
        "id": str(uuid.uuid4())[:8]
    }
