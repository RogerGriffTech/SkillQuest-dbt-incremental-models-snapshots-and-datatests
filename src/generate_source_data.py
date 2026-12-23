import csv
import random
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path


# --------------------------------------------------
# Configuration
# --------------------------------------------------

RANDOM_SEED = 42
CUSTOMER_COUNT = 1_000
RESERVATION_COUNT = 10_000

INITIAL_LOAD_TIME = datetime(2026, 12, 1, 0, 0, 0)
AS_OF_DATE = INITIAL_LOAD_TIME.date()

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "data" / "initial"

rng = random.Random(RANDOM_SEED)


# --------------------------------------------------
# Reference data
# --------------------------------------------------

FIRST_NAMES = [
    "James", "Michael", "Robert", "David", "Daniel",
    "William", "Thomas", "Christopher", "Matthew", "John",
    "Sarah", "Emily", "Jessica", "Laura", "Elizabeth",
    "Amanda", "Jennifer", "Ashley", "Michelle", "Sophia"
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones",
    "Miller", "Davis", "Wilson", "Anderson", "Taylor",
    "Thomas", "Moore", "Jackson", "Martin", "White",
    "Harris", "Clark", "Lewis", "Walker", "Hall"
]

LOCATIONS = [
    ("Atlanta", "GA", "USA"),
    ("New York", "NY", "USA"),
    ("Chicago", "IL", "USA"),
    ("Miami", "FL", "USA"),
    ("Dallas", "TX", "USA"),
    ("Seattle", "WA", "USA"),
    ("Boston", "MA", "USA"),
    ("Denver", "CO", "USA"),
    ("Los Angeles", "CA", "USA"),
    ("Phoenix", "AZ", "USA"),
    ("Charlotte", "NC", "USA"),
    ("Nashville", "TN", "USA"),
    ("Toronto", "ON", "Canada"),
    ("Vancouver", "BC", "Canada"),
    ("Montreal", "QC", "Canada")
]

LOYALTY_DISTRIBUTION = {
    "STANDARD": 600,
    "SILVER": 250,
    "GOLD": 100,
    "PLATINUM": 50
}

STATUS_DISTRIBUTION = {
    "CHECKED_OUT": 4_000,
    "CONFIRMED": 3_000,
    "CANCELLED": 1_500,
    "PENDING": 800,
    "CHECKED_IN": 500,
    "NO_SHOW": 200
}

ROOM_RATES = {
    "STANDARD": (100, 175),
    "DELUXE": (175, 275),
    "EXECUTIVE_SUITE": (275, 450),
    "PRESIDENTIAL_SUITE": (450, 800)
}

ROOM_WEIGHTS = [50, 30, 15, 5]

BOOKING_CHANNELS = [
    "DIRECT_WEBSITE",
    "PHONE",
    "TRAVEL_AGENCY",
    "ONLINE_TRAVEL_AGENCY",
    "WALK_IN"
]

BOOKING_CHANNEL_WEIGHTS = [40, 15, 10, 30, 5]


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def create_distribution(distribution):
    """Create a shuffled list with exact category counts."""

    values = [
        category
        for category, count in distribution.items()
        for _ in range(count)
    ]

    rng.shuffle(values)

    return values


def format_timestamp(value):
    """Format timestamps for Snowflake CSV ingestion."""

    return value.strftime("%Y-%m-%d %H:%M:%S")


def random_datetime(start, end):
    """Generate a random datetime within a valid range."""

    seconds = int((end - start).total_seconds())

    return start + timedelta(
        seconds=rng.randint(0, seconds)
    )


def write_csv(file_path, records):
    """Write generated records to a CSV file."""

    with file_path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(records[0].keys())
        )

        writer.writeheader()
        writer.writerows(records)

    print(f"Created: {file_path.name}")
    print(f"Records: {len(records):,}")


# --------------------------------------------------
# Customer generation
# --------------------------------------------------

def generate_customers():

    customers = []

    loyalty_tiers = create_distribution(
        LOYALTY_DISTRIBUTION
    )

    for index in range(1, CUSTOMER_COUNT + 1):

        customer_id = f"C{index:06d}"

        first_name = rng.choice(FIRST_NAMES)
        last_name = rng.choice(LAST_NAMES)

        city, state, country = rng.choice(LOCATIONS)

        created_at = random_datetime(
            datetime(2022, 1, 1),
            datetime(2024, 12, 31, 23, 59, 59)
        )

        updated_at = random_datetime(
            created_at,
            INITIAL_LOAD_TIME - timedelta(seconds=1)
        )

        customer = {
            "CUSTOMER_ID": customer_id,
            "FIRST_NAME": first_name,
            "LAST_NAME": last_name,
            "EMAIL": (
                f"{first_name.lower()}."
                f"{last_name.lower()}."
                f"{index}@example.com"
            ),
            "CITY": city,
            "STATE": state,
            "COUNTRY": country,
            "LOYALTY_TIER": loyalty_tiers[index - 1],
            "CUSTOMER_STATUS": rng.choices(
                ["ACTIVE", "INACTIVE"],
                weights=[90, 10],
                k=1
            )[0],
            "CREATED_AT": format_timestamp(created_at),
            "UPDATED_AT": format_timestamp(updated_at),
            "LOADED_AT": format_timestamp(
                INITIAL_LOAD_TIME
            )
        }

        customers.append(customer)

    return customers


# --------------------------------------------------
# Reservation date generation
# --------------------------------------------------

def generate_reservation_dates(status):

    nights = rng.randint(1, 14)

    if status == "CHECKED_OUT":

        check_out = AS_OF_DATE - timedelta(
            days=rng.randint(1, 365)
        )

        check_in = check_out - timedelta(days=nights)

    elif status == "CHECKED_IN":

        elapsed_nights = rng.randint(1, nights)

        check_in = AS_OF_DATE - timedelta(
            days=elapsed_nights - 1
        )

        check_out = check_in + timedelta(days=nights)

    elif status == "NO_SHOW":

        check_in = AS_OF_DATE - timedelta(
            days=rng.randint(1, 90)
        )

        check_out = check_in + timedelta(days=nights)

    elif status in ("CONFIRMED", "PENDING"):

        check_in = AS_OF_DATE + timedelta(
            days=rng.randint(1, 180)
        )

        check_out = check_in + timedelta(days=nights)

    else:  # CANCELLED

        check_in = AS_OF_DATE + timedelta(
            days=rng.randint(-180, 180)
        )

        check_out = check_in + timedelta(days=nights)

    booking_date = min(
        check_in - timedelta(days=rng.randint(0, 90)),
        AS_OF_DATE - timedelta(days=1)
    )

    return booking_date, check_in, check_out, nights


# --------------------------------------------------
# Reservation generation
# --------------------------------------------------

def generate_reservations(customers):

    reservations = []

    reservation_statuses = create_distribution(
        STATUS_DISTRIBUTION
    )

    room_types = list(ROOM_RATES.keys())

    for index in range(1, RESERVATION_COUNT + 1):

        reservation_id = f"R{index:06d}"

        customer = rng.choice(customers)

        status = reservation_statuses[index - 1]

        room_type = rng.choices(
            room_types,
            weights=ROOM_WEIGHTS,
            k=1
        )[0]

        booking_date, check_in, check_out, nights = (
            generate_reservation_dates(status)
        )

        min_rate, max_rate = ROOM_RATES[room_type]

        nightly_rate = (
            Decimal(
                rng.randint(min_rate * 100, max_rate * 100)
            ) / Decimal("100")
        )

        total_amount = nightly_rate * nights

        created_at = datetime.combine(
            booking_date,
            datetime.min.time()
        ) + timedelta(
            seconds=rng.randint(0, 86399)
        )

        # Status changes cannot precede the relevant event.
        earliest_update = created_at

        if status == "CHECKED_OUT":
            earliest_update = max(
                created_at,
                datetime.combine(
                    check_out,
                    datetime.min.time()
                )
            )

        elif status in ("CHECKED_IN", "NO_SHOW"):
            earliest_update = max(
                created_at,
                datetime.combine(
                    check_in,
                    datetime.min.time()
                )
            )

        updated_at = random_datetime(
            earliest_update,
            INITIAL_LOAD_TIME - timedelta(seconds=1)
        ) if earliest_update < INITIAL_LOAD_TIME else (
            INITIAL_LOAD_TIME
        )

        reservation = {
            "RESERVATION_ID": reservation_id,
            "CUSTOMER_ID": customer["CUSTOMER_ID"],
            "ROOM_TYPE": room_type,
            "BOOKING_DATE": booking_date.isoformat(),
            "CHECK_IN_DATE": check_in.isoformat(),
            "CHECK_OUT_DATE": check_out.isoformat(),
            "NUM_GUESTS": rng.randint(1, 4),
            "NIGHTLY_RATE": f"{nightly_rate:.2f}",
            "TOTAL_AMOUNT": f"{total_amount:.2f}",
            "RESERVATION_STATUS": status,
            "BOOKING_CHANNEL": rng.choices(
                BOOKING_CHANNELS,
                weights=BOOKING_CHANNEL_WEIGHTS,
                k=1
            )[0],
            "CREATED_AT": format_timestamp(created_at),
            "UPDATED_AT": format_timestamp(updated_at),
            "LOADED_AT": format_timestamp(
                INITIAL_LOAD_TIME
            )
        }

        reservations.append(reservation)

    return reservations


# --------------------------------------------------
# Main execution
# --------------------------------------------------

def main():

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("Suites at the Database")
    print("Initial synthetic source data generation")
    print("-" * 50)

    customers = generate_customers()
    reservations = generate_reservations(customers)

    write_csv(
        OUTPUT_DIR / "raw_customers.csv",
        customers
    )

    write_csv(
        OUTPUT_DIR / "raw_reservations.csv",
        reservations
    )

    print("-" * 50)
    print("Data generation completed successfully.")


if __name__ == "__main__":
    main()