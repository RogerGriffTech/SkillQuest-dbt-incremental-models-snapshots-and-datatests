-- Identify reservations with non-positive booking amounts
SELECT
    reservation_id,
    customer_id,
    total_amount
FROM {{ ref('stg_reservations') }}
WHERE total_amount <= 0