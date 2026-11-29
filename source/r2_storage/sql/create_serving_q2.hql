-- Serving tables for R4 Q2 results (q2_trend_model_v2.py output).
-- Location: /project/serving/<table>  (fixed path, decided 11/21)
--
-- site_trend_model   : site x metric x month x model_id  (v1 columns + unit)
-- site_trend_summary : site x metric x model_id          (v1 columns + v2 columns)
-- q2_group_summary   : metric (A vs B DID)
--
-- All three serving tables are Parquet. R4 output can be given as Parquet or CSV:
--   Parquet -> copied as is (publish_serving.sh q2)
--   CSV     -> put into the *_csv text table below, then Hive INSERT OVERWRITE
--              rewrites it as Parquet into the serving table.
--
-- Column order = R4 official Parquet (2026-11-29, R3 run selected24-20261128-02),
-- checked with pyarrow: site_trend_model 12 cols, site_trend_summary 24 cols,
-- q2_group_summary 31 cols (did_12m_loo_min/max after did_beyond_placebo).
-- Impala 2.2 maps Parquet columns BY POSITION (Hive maps by name), so the order
-- here must match the file. Rule: new columns only at the end, no rename / reorder.
-- note is all NULL but stored as STRING (BYTE_ARRAY), OK for Impala.
USE qa_decline;

CREATE EXTERNAL TABLE IF NOT EXISTS site_trend_model (
  site STRING, metric STRING, month STRING, domain_group STRING, model_id STRING,
  segment STRING,
  actual DOUBLE, counterfactual DOUBLE, band_low DOUBLE, band_high DOUBLE, gap DOUBLE,
  unit STRING)
  STORED AS PARQUET LOCATION 'hdfs:///project/serving/site_trend_model';

CREATE EXTERNAL TABLE IF NOT EXISTS site_trend_summary (
  site STRING, metric STRING, domain_group STRING, model_id STRING,
  fit_start STRING, fit_end STRING, post_start STRING, post_end STRING,
  pre_trend_pct_per_year DOUBLE, post_gap_pct DOUBLE,
  placebo_min DOUBLE, placebo_max DOUBLE, beyond_placebo BOOLEAN,
  break_month STRING, break_strength DOUBLE,
  -- v2 (appended)
  unit STRING, post_gap_12m DOUBLE, placebo_values STRING,
  n_fit_months BIGINT, n_zero_months_excluded BIGINT, n_out_of_range BIGINT,
  smearing_factor DOUBLE, is_primary BOOLEAN, note STRING)
  STORED AS PARQUET LOCATION 'hdfs:///project/serving/site_trend_summary';

CREATE EXTERNAL TABLE IF NOT EXISTS q2_group_summary (
  metric STRING, unit STRING, n_sites_A BIGINT, n_sites_B BIGINT,
  did_12m DOUBLE, did_12m_perm_p DOUBLE, did_12m_cluster_se_logpt DOUBLE,
  did_full DOUBLE, did_full_perm_p DOUBLE, perm_type STRING, n_perm BIGINT,
  did_placebo_2020_07 DOUBLE, did_placebo_2021_01 DOUBLE,
  did_placebo_2021_07 DOUBLE, did_placebo_2021_11 DOUBLE,
  did_placebo_min DOUBLE, did_placebo_max DOUBLE, did_beyond_placebo BOOLEAN,
  did_12m_loo_min DOUBLE, did_12m_loo_max DOUBLE,
  trend_gap12_median_A DOUBLE, trend_gap12_median_B DOUBLE, trend_gap12_A_minus_B DOUBLE,
  share_sites_beyond_placebo_A DOUBLE, share_sites_beyond_placebo_B DOUBLE,
  primary_model STRING, same_sign_trend_vs_did BOOLEAN,
  break_signal BOOLEAN, break_signal_strict BOOLEAN,
  A_minus_B_break_month STRING, A_minus_B_break_strength DOUBLE)
  STORED AS PARQUET LOCATION 'hdfs:///project/serving/q2_group_summary';

-- CSV staging tables (same columns, text). Used only when R4 gives CSV:
-- publish_serving.sh puts the CSV here, then Hive rewrites it as Parquet into the
-- serving table. The header line stays in the file and is filtered out on INSERT
-- (Impala 2.2 ignores skip.header.line.count). Empty field = NULL (pandas NaN).
CREATE EXTERNAL TABLE IF NOT EXISTS site_trend_model_csv (
  site STRING, metric STRING, month STRING, domain_group STRING, model_id STRING,
  segment STRING,
  actual DOUBLE, counterfactual DOUBLE, band_low DOUBLE, band_high DOUBLE, gap DOUBLE,
  unit STRING)
  ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
  STORED AS TEXTFILE LOCATION 'hdfs:///project/serving/_csv/site_trend_model'
  TBLPROPERTIES ('serialization.null.format'='');

CREATE EXTERNAL TABLE IF NOT EXISTS site_trend_summary_csv (
  site STRING, metric STRING, domain_group STRING, model_id STRING,
  fit_start STRING, fit_end STRING, post_start STRING, post_end STRING,
  pre_trend_pct_per_year DOUBLE, post_gap_pct DOUBLE,
  placebo_min DOUBLE, placebo_max DOUBLE, beyond_placebo BOOLEAN,
  break_month STRING, break_strength DOUBLE,
  unit STRING, post_gap_12m DOUBLE, placebo_values STRING,
  n_fit_months BIGINT, n_zero_months_excluded BIGINT, n_out_of_range BIGINT,
  smearing_factor DOUBLE, is_primary BOOLEAN, note STRING)
  ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
  STORED AS TEXTFILE LOCATION 'hdfs:///project/serving/_csv/site_trend_summary'
  TBLPROPERTIES ('serialization.null.format'='');

CREATE EXTERNAL TABLE IF NOT EXISTS q2_group_summary_csv (
  metric STRING, unit STRING, n_sites_A BIGINT, n_sites_B BIGINT,
  did_12m DOUBLE, did_12m_perm_p DOUBLE, did_12m_cluster_se_logpt DOUBLE,
  did_full DOUBLE, did_full_perm_p DOUBLE, perm_type STRING, n_perm BIGINT,
  did_placebo_2020_07 DOUBLE, did_placebo_2021_01 DOUBLE,
  did_placebo_2021_07 DOUBLE, did_placebo_2021_11 DOUBLE,
  did_placebo_min DOUBLE, did_placebo_max DOUBLE, did_beyond_placebo BOOLEAN,
  did_12m_loo_min DOUBLE, did_12m_loo_max DOUBLE,
  trend_gap12_median_A DOUBLE, trend_gap12_median_B DOUBLE, trend_gap12_A_minus_B DOUBLE,
  share_sites_beyond_placebo_A DOUBLE, share_sites_beyond_placebo_B DOUBLE,
  primary_model STRING, same_sign_trend_vs_did BOOLEAN,
  break_signal BOOLEAN, break_signal_strict BOOLEAN,
  A_minus_B_break_month STRING, A_minus_B_break_strength DOUBLE)
  ROW FORMAT DELIMITED FIELDS TERMINATED BY ','
  STORED AS TEXTFILE LOCATION 'hdfs:///project/serving/_csv/q2_group_summary'
  TBLPROPERTIES ('serialization.null.format'='');
