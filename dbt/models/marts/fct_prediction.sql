-- One row per prediction that counts for scoring: the saved predictions for
-- single stats, plus the combos and fantasy points added up from them.
select * from {{ ref('int_prediction_saved') }}
union all
select * from {{ ref('int_prediction_combo') }}
union all
select * from {{ ref('int_prediction_fantasy') }}
