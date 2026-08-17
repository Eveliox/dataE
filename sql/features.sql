WITH per_invoice AS (
    SELECT
        customer_id,
        invoice,
        MIN(invoice_date)  AS invoice_date,
        SUM(quantity)      AS invoice_items,
        SUM(line_total)    AS invoice_total
    FROM transactions
    WHERE invoice_date <= :cutoff_date
      AND country = :country
    GROUP BY customer_id, invoice
)
SELECT
    customer_id,
    CAST(julianday(:cutoff_date) - julianday(MAX(invoice_date))
         AS INTEGER)                                    AS recency_days,
    COUNT(DISTINCT invoice)                             AS frequency,
    ROUND(SUM(invoice_total), 2)                        AS monetary_total,
    ROUND(AVG(invoice_total), 2)                        AS monetary_avg_per_invoice,
    CAST(julianday(MAX(invoice_date)) - julianday(MIN(invoice_date))
         AS INTEGER)                                    AS tenure_days,
    CAST(julianday(:cutoff_date) - julianday(MIN(invoice_date))
         AS INTEGER)                                    AS days_since_first_purchase,
    ROUND(AVG(invoice_items), 2)                        AS avg_basket_size
FROM per_invoice
GROUP BY customer_id;
