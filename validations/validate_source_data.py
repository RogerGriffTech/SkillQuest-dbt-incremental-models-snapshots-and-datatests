import csv
import sys
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path


# --------------------------------------------------
# Configuration
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data" / "initial"

AS_OF_DATE = date(2026, 12, 1)
INITIAL_LOAD_TIME = datetime(2026, 12, 1)

EXPECTED_CUSTOMER_COUNT = 1_000
EXPECTED_RESERVATION_COUNT = 10_000

CUSTOMER_COLUMNS = [
    "CUSTOMER_ID",
    "FIRST_NAME",
    "LAST_NAME",
    "EMAIL",
    "CITY",
    "STATE",
    "COUNTRY",
    "LOYALTY_TIER",
    "CUSTOMER_STATUS",
    "CREATED_AT",
    "UPDATED_AT",
    "LOADED_AT"
]

RESERVATION_COLUMNS = [
    "RESERVATION_ID",
    "CUSTOMER_ID",
    "ROOM_TYPE",
    "BOOKING_DATE",
    "CHECK_IN_DATE",
    "CHECK_OUT_DATE",
    "NUM_GUESTS",
    "NIGHTLY_RATE",
    "TOTAL_AMOUNT",
    "RESERVATION_STATUS",
    "BOOKING_CHANNEL",
    "CREATED_AT",
    "UPDATED_AT",
    "LOADED_AT"
]

EXPECTED_LOYALTY_COUNTS = {
    "STANDARD": 600,
    "SILVER": 250,
    "GOLD": 100,
    "PLATINUM": 50
}

EXPECTED_STATUS_COUNTS = {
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

VALID_CUSTOMER_STATUSES = {
    "ACTIVE",
    "INACTIVE"
}

VALID_BOOKING_CHANNELS = {
    "DIRECT_WEBSITE",
    "PHONE",
    "TRAVEL_AGENCY",
    "ONLINE_TRAVEL_AGENCY",
    "WALK_IN"
}

results = []


# --------------------------------------------------
# Helper functions
# --------------------------------------------------

def read_csv(file_path):

    with file_path.open(
        "r",
        encoding="utf-8",
        newline=""
    ) as file:

        reader = csv.DictReader(file)

        return reader.fieldnames, list(reader)


def check(description, condition, details=""):

    passed = bool(condition)

    results.append((description, passed))

    status = "PASS" if passed else "FAIL"

    print(f"[{status}] {description}")

    if details:
        print(f"       {details}")


def duplicate_count(records, column):

    values = [record[column] for record in records]

    return len(values) - len(set(values))


def missing_value_count(records):

    return sum(
        1
        for record in records
        for value in record.values()
        if value is None or not value.strip()
    )


def valid_timestamps(record):

    created = datetime.fromisoformat(
        record["CREATED_AT"]
    )

    updated = datetime.fromisoformat(
        record["UPDATED_AT"]
    )

    loaded = datetime.fromisoformat(
        record["LOADED_AT"]
    )

    return (
        created <= updated <= loaded
        and loaded == INITIAL_LOAD_TIME
    )


def valid_reservation_status(record):

    status = record["RESERVATION_STATUS"]

    check_in = date.fromisoformat(
        record["CHECK_IN_DATE"]
    )

    check_out = date.fromisoformat(
        record["CHECK_OUT_DATE"]
    )

    if status == "CHECKED_OUT":
        return check_out < AS_OF_DATE

    if status == "CHECKED_IN":
        return check_in <= AS_OF_DATE < check_out

    if status == "NO_SHOW":
        return check_in < AS_OF_DATE

    if status in {"CONFIRMED", "PENDING"}:
        return check_in > AS_OF_DATE

    if status == "CANCELLED":
        return True

    return False


def print_distribution(records, column):

    distribution = Counter(
        record[column] for record in records
    )

    print(f"\n{column} distribution:")

    for category, count in distribution.most_common():

        percentage = count / len(records) * 100

        print(
            f"  {category:<25}"
            f"{count:>6,} "
            f"({percentage:>6.2f}%)"
        )


# --------------------------------------------------
# Customer validations
# --------------------------------------------------

def validate_customers(headers, customers):

    print("\nCUSTOMER VALIDATIONS")
    print("-" * 60)

    check(
        "Customer column definitions",
        headers == CUSTOMER_COLUMNS
    )

    check(
        "Customer record count",
        len(customers) == EXPECTED_CUSTOMER_COUNT,
        f"Actual: {len(customers):,}"
    )

    duplicates = duplicate_count(
        customers,
        "CUSTOMER_ID"
    )

    check(
        "Unique customer IDs",
        duplicates == 0,
        f"Duplicate records: {duplicates}"
    )

    duplicate_emails = duplicate_count(
        customers,
        "EMAIL"
    )

    check(
        "Unique customer emails",
        duplicate_emails == 0,
        f"Duplicate emails: {duplicate_emails}"
    )

    missing = missing_value_count(customers)

    check(
        "No missing customer values",
        missing == 0,
        f"Missing values: {missing}"
    )

    loyalty_counts = Counter(
        customer["LOYALTY_TIER"]
        for customer in customers
    )

    check(
        "Exact loyalty tier distribution",
        loyalty_counts == EXPECTED_LOYALTY_COUNTS
    )

    invalid_statuses = sum(
        customer["CUSTOMER_STATUS"]
        not in VALID_CUSTOMER_STATUSES
        for customer in customers
    )

    check(
        "Valid customer statuses",
        invalid_statuses == 0,
        f"Invalid records: {invalid_statuses}"
    )

    invalid_emails = sum(
        not customer["EMAIL"].endswith("@example.com")
        for customer in customers
    )

    check(
        "Synthetic email domain",
        invalid_emails == 0,
        f"Invalid emails: {invalid_emails}"
    )

    invalid_timestamps = sum(
        not valid_timestamps(customer)
        for customer in customers
    )

    check(
        "Customer timestamp consistency",
        invalid_timestamps == 0,
        f"Invalid records: {invalid_timestamps}"
    )

    print_distribution(customers, "LOYALTY_TIER")
    print_distribution(customers, "CUSTOMER_STATUS")


# --------------------------------------------------
# Reservation validations
# --------------------------------------------------

def validate_reservations(
    headers,
    reservations,
    customers
):

    print("\nRESERVATION VALIDATIONS")
    print("-" * 60)

    check(
        "Reservation column definitions",
        headers == RESERVATION_COLUMNS
    )

    check(
        "Reservation record count",
        len(reservations) == EXPECTED_RESERVATION_COUNT,
        f"Actual: {len(reservations):,}"
    )

    duplicates = duplicate_count(
        reservations,
        "RESERVATION_ID"
    )

    check(
        "Unique reservation IDs",
        duplicates == 0,
        f"Duplicate records: {duplicates}"
    )

    missing = missing_value_count(reservations)

    check(
        "No missing reservation values",
        missing == 0,
        f"Missing values: {missing}"
    )

    customer_ids = {
        customer["CUSTOMER_ID"]
        for customer in customers
    }

    orphaned_records = sum(
        reservation["CUSTOMER_ID"] not in customer_ids
        for reservation in reservations
    )

    check(
        "Customer referential integrity",
        orphaned_records == 0,
        f"Orphaned reservations: {orphaned_records}"
    )

    status_counts = Counter(
        reservation["RESERVATION_STATUS"]
        for reservation in reservations
    )

    check(
        "Exact reservation status distribution",
        status_counts == EXPECTED_STATUS_COUNTS
    )

    invalid_room_types = sum(
        reservation["ROOM_TYPE"] not in ROOM_RATES
        for reservation in reservations
    )

    check(
        "Valid room types",
        invalid_room_types == 0,
        f"Invalid records: {invalid_room_types}"
    )

    invalid_channels = sum(
        reservation["BOOKING_CHANNEL"]
        not in VALID_BOOKING_CHANNELS
        for reservation in reservations
    )

    check(
        "Valid booking channels",
        invalid_channels == 0,
        f"Invalid records: {invalid_channels}"
    )

    invalid_dates = 0
    invalid_amounts = 0
    invalid_rates = 0
    invalid_guests = 0
    invalid_status_dates = 0
    invalid_timestamps = 0

    for reservation in reservations:

        booking = date.fromisoformat(
            reservation["BOOKING_DATE"]
        )

        check_in = date.fromisoformat(
            reservation["CHECK_IN_DATE"]
        )

        check_out = date.fromisoformat(
            reservation["CHECK_OUT_DATE"]
        )

        nights = (check_out - check_in).days

        rate = Decimal(
            reservation["NIGHTLY_RATE"]
        )

        amount = Decimal(
            reservation["TOTAL_AMOUNT"]
        )

        guests = int(reservation["NUM_GUESTS"])

        if not booking <= check_in < check_out:
            invalid_dates += 1

        if amount != rate * nights or amount <= 0:
            invalid_amounts += 1

        rate_range = ROOM_RATES.get(
            reservation["ROOM_TYPE"]
        )

        if (
            rate_range is None
            or not rate_range[0] <= rate <= rate_range[1]
        ):
            invalid_rates += 1

        if not 1 <= guests <= 4:
            invalid_guests += 1

        if not valid_reservation_status(reservation):
            invalid_status_dates += 1

        if not valid_timestamps(reservation):
            invalid_timestamps += 1

    check(
        "Reservation date consistency",
        invalid_dates == 0,
        f"Invalid records: {invalid_dates}"
    )

    check(
        "Reservation financial calculations",
        invalid_amounts == 0,
        f"Invalid records: {invalid_amounts}"
    )

    check(
        "Room category pricing",
        invalid_rates == 0,
        f"Invalid records: {invalid_rates}"
    )

    check(
        "Valid guest counts",
        invalid_guests == 0,
        f"Invalid records: {invalid_guests}"
    )

    check(
        "Reservation status and date consistency",
        invalid_status_dates == 0,
        f"Invalid records: {invalid_status_dates}"
    )

    check(
        "Reservation timestamp consistency",
        invalid_timestamps == 0,
        f"Invalid records: {invalid_timestamps}"
    )

    print_distribution(
        reservations,
        "RESERVATION_STATUS"
    )

    print_distribution(reservations, "ROOM_TYPE")
    print_distribution(reservations, "BOOKING_CHANNEL")


# --------------------------------------------------
# Main execution
# --------------------------------------------------

def main():

    print("Suites at the Database")
    print("Initial source data validation")
    print("=" * 60)

    customer_headers, customers = read_csv(
        DATA_DIR / "raw_customers.csv"
    )

    reservation_headers, reservations = read_csv(
        DATA_DIR / "raw_reservations.csv"
    )

    validate_customers(
        customer_headers,
        customers
    )

    validate_reservations(
        reservation_headers,
        reservations,
        customers
    )

    passed = sum(
        passed for _, passed in results
    )

    total = len(results)
    failed = total - passed

    print("\nVALIDATION SUMMARY")
    print("=" * 60)
    print(f"Total checks: {total}")
    print(f"Passed:       {passed}")
    print(f"Failed:       {failed}")
    print(f"Success rate: {passed / total * 100:.2f}%")

    if failed:
        print("Source data validation FAILED.")
        return 1

    print("Source data validation PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())