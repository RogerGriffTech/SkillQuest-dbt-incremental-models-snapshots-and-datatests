{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='reservation_id',
        on_schema_change='fail'
    )
}}

SELECT
    reservation_id,
    customer_id,
    room_type,
    booking_date,
    check_in_date,
    check_out_date,
    num_guests,
    nightly_rate,
    total_amount,
    reservation_status,
    booking_channel,
    created_at,
    updated_at,
    loaded_at
FROM {{ ref('stg_reservations') }}

{% if is_incremental() %}

WHERE updated_at >= (
    SELECT COALESCE(
        DATEADD(DAY, -3, MAX(updated_at)),
        '1900-01-01'::TIMESTAMP_NTZ
    )
    FROM {{ this }}
)

{% endif %}