SELECT
    TRIM(reservation_id) AS reservation_id,
    TRIM(customer_id) AS customer_id,
    UPPER(TRIM(room_type)) AS room_type,
    CAST(booking_date AS DATE) AS booking_date,
    CAST(check_in_date AS DATE) AS check_in_date,
    CAST(check_out_date AS DATE) AS check_out_date,
    CAST(num_guests AS INTEGER) AS num_guests,
    CAST(nightly_rate AS NUMBER(10,2)) AS nightly_rate,
    CAST(total_amount AS NUMBER(12,2)) AS total_amount,
    UPPER(TRIM(reservation_status)) AS reservation_status,
    UPPER(TRIM(booking_channel)) AS booking_channel,
    CAST(created_at AS TIMESTAMP_NTZ) AS created_at,
    CAST(updated_at AS TIMESTAMP_NTZ) AS updated_at,
    CAST(loaded_at AS TIMESTAMP_NTZ) AS loaded_at
FROM {{ source('hotel_raw', 'reservations') }}