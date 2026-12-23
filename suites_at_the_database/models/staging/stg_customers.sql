SELECT
    TRIM(customer_id) AS customer_id,
    TRIM(first_name) AS first_name,
    TRIM(last_name) AS last_name,
    LOWER(TRIM(email)) AS email,
    TRIM(city) AS city,
    UPPER(TRIM(state)) AS state,
    UPPER(TRIM(country)) AS country,
    UPPER(TRIM(loyalty_tier)) AS loyalty_tier,
    UPPER(TRIM(customer_status)) AS customer_status,
    CAST(created_at AS TIMESTAMP_NTZ) AS created_at,
    CAST(updated_at AS TIMESTAMP_NTZ) AS updated_at,
    CAST(loaded_at AS TIMESTAMP_NTZ) AS loaded_at
FROM {{ source('hotel_raw', 'customers') }}