
export type Json = string | number | boolean | null | { [key: string]: Json | undefined } | Json[]

export type Database = {
  
  "graphql_public": {
          Tables: {
            [_ in never]: never
          }
          Views: {
            [_ in never]: never
          }
          Functions: {
            "graphql":
{ Args: { "extensions"?: Json,"operationName"?: string,"query"?: string,"variables"?: Json }; Returns: Json
                           }
          }
          Enums: {
            [_ in never]: never
          }
          CompositeTypes: {
            [_ in never]: never
          }
        },"public": {
          Tables: {
            "audit_log": {
                  Row: {
                    "action": string,"actor": string,"actor_user_id": string | null,"at": string,"competition_id": string | null,"detail": NonNullable<Json>,"id": number
                  }
                  ComputedFields: never
                  Insert: {
                    "action": string,"actor": string,"actor_user_id"?: string | null,"at"?: string,"competition_id"?: string | null,"detail"?: NonNullable<Json>,"id"?: never
                  }
                  Update: {
                    "action"?: string,"actor"?: string,"actor_user_id"?: string | null,"at"?: string,"competition_id"?: string | null,"detail"?: NonNullable<Json>,"id"?: never
                  }
                  Relationships: [
                    {
      foreignKeyName: "audit_log_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"competition_admins": {
                  Row: {
                    "competition_id": string,"user_id": string
                  }
                  ComputedFields: never
                  Insert: {
                    "competition_id": string,"user_id": string
                  }
                  Update: {
                    "competition_id"?: string,"user_id"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "competition_admins_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"competition_settings": {
                  Row: {
                    "allow_historical_prices": boolean,"allowed_kinds": (Database["public"]['Enums']["security_kind"])[],"annualization_days": number,"class_delay_days": number,"competition_id": string,"created_at": string,"created_by": string | null,"dividend_tax_rate": number,"end_date": string | null,"fractional_shares": boolean,"holdings_delay_days": number,"holdings_visibility": Database["public"]['Enums']["visibility"],"id": number,"initial_deadline": string,"initial_price_mode": Database["public"]['Enums']["initial_price_mode"],"launch_date": string,"leaderboard_public": boolean,"max_fill_delay_days": number,"max_holdings": number,"max_position_weight": number | null,"max_stale_days": number,"min_daily_value_usd": number,"min_risk_observations": number,"risk_penalty_lambda": number,"starting_capital": number,"trading_mode": Database["public"]['Enums']["trading_mode"],"transaction_cost_bps": number,"transaction_cost_cap_usd": number | null,"version": number,"window_price_mode": Database["public"]['Enums']["window_price_mode"]
                  }
                  ComputedFields: never
                  Insert: {
                    "allow_historical_prices"?: boolean,"allowed_kinds"?: (Database["public"]['Enums']["security_kind"])[],"annualization_days"?: number,"class_delay_days"?: number,"competition_id": string,"created_at"?: string,"created_by"?: string | null,"dividend_tax_rate"?: number,"end_date"?: string | null,"fractional_shares"?: boolean,"holdings_delay_days"?: number,"holdings_visibility"?: Database["public"]['Enums']["visibility"],"id"?: never,"initial_deadline": string,"initial_price_mode"?: Database["public"]['Enums']["initial_price_mode"],"launch_date": string,"leaderboard_public"?: boolean,"max_fill_delay_days"?: number,"max_holdings"?: number,"max_position_weight"?: number | null,"max_stale_days"?: number,"min_daily_value_usd"?: number,"min_risk_observations"?: number,"risk_penalty_lambda"?: number,"starting_capital"?: number,"trading_mode"?: Database["public"]['Enums']["trading_mode"],"transaction_cost_bps"?: number,"transaction_cost_cap_usd"?: number | null,"version": number,"window_price_mode"?: Database["public"]['Enums']["window_price_mode"]
                  }
                  Update: {
                    "allow_historical_prices"?: boolean,"allowed_kinds"?: (Database["public"]['Enums']["security_kind"])[],"annualization_days"?: number,"class_delay_days"?: number,"competition_id"?: string,"created_at"?: string,"created_by"?: string | null,"dividend_tax_rate"?: number,"end_date"?: string | null,"fractional_shares"?: boolean,"holdings_delay_days"?: number,"holdings_visibility"?: Database["public"]['Enums']["visibility"],"id"?: never,"initial_deadline"?: string,"initial_price_mode"?: Database["public"]['Enums']["initial_price_mode"],"launch_date"?: string,"leaderboard_public"?: boolean,"max_fill_delay_days"?: number,"max_holdings"?: number,"max_position_weight"?: number | null,"max_stale_days"?: number,"min_daily_value_usd"?: number,"min_risk_observations"?: number,"risk_penalty_lambda"?: number,"starting_capital"?: number,"trading_mode"?: Database["public"]['Enums']["trading_mode"],"transaction_cost_bps"?: number,"transaction_cost_cap_usd"?: number | null,"version"?: number,"window_price_mode"?: Database["public"]['Enums']["window_price_mode"]
                  }
                  Relationships: [
                    {
      foreignKeyName: "competition_settings_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"competitions": {
                  Row: {
                    "created_at": string,"dataset": string,"id": string,"name": string,"slug": string
                  }
                  ComputedFields: never
                  Insert: {
                    "created_at"?: string,"dataset"?: string,"id"?: string,"name": string,"slug": string
                  }
                  Update: {
                    "created_at"?: string,"dataset"?: string,"id"?: string,"name"?: string,"slug"?: string
                  }
                  Relationships: [
                    
                  ]
                },"corporate_actions": {
                  Row: {
                    "amount": number | null,"currency": string | null,"ex_date": string,"fetched_at": string,"id": string,"kind": Database["public"]['Enums']["action_kind"],"ratio": number | null,"security_id": string,"source": string
                  }
                  ComputedFields: never
                  Insert: {
                    "amount"?: number | null,"currency"?: string | null,"ex_date": string,"fetched_at"?: string,"id": string,"kind": Database["public"]['Enums']["action_kind"],"ratio"?: number | null,"security_id": string,"source": string
                  }
                  Update: {
                    "amount"?: number | null,"currency"?: string | null,"ex_date"?: string,"fetched_at"?: string,"id"?: string,"kind"?: Database["public"]['Enums']["action_kind"],"ratio"?: number | null,"security_id"?: string,"source"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "corporate_actions_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"data_exceptions": {
                  Row: {
                    "competition_id": string | null,"date": string | null,"first_seen": string,"id": number,"kind": string,"last_seen": string,"message": string,"occurrences": number,"participant_id": string | null,"resolution_note": string | null,"resolved_at": string | null,"resolved_by": string | null,"security_id": string | null,"status": string
                  }
                  ComputedFields: never
                  Insert: {
                    "competition_id"?: string | null,"date"?: string | null,"first_seen"?: string,"id"?: never,"kind": string,"last_seen"?: string,"message": string,"occurrences"?: number,"participant_id"?: string | null,"resolution_note"?: string | null,"resolved_at"?: string | null,"resolved_by"?: string | null,"security_id"?: string | null,"status"?: string
                  }
                  Update: {
                    "competition_id"?: string | null,"date"?: string | null,"first_seen"?: string,"id"?: never,"kind"?: string,"last_seen"?: string,"message"?: string,"occurrences"?: number,"participant_id"?: string | null,"resolution_note"?: string | null,"resolved_at"?: string | null,"resolved_by"?: string | null,"security_id"?: string | null,"status"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "data_exceptions_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"dividend_choices": {
                  Row: {
                    "chosen_at": string,"id": number,"mode": Database["public"]['Enums']["dividend_mode"],"participant_id": string,"security_id": string
                  }
                  ComputedFields: never
                  Insert: {
                    "chosen_at"?: string,"id"?: never,"mode": Database["public"]['Enums']["dividend_mode"],"participant_id": string,"security_id": string
                  }
                  Update: {
                    "chosen_at"?: string,"id"?: never,"mode"?: Database["public"]['Enums']["dividend_mode"],"participant_id"?: string,"security_id"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "dividend_choices_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "dividend_choices_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "dividend_choices_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "dividend_choices_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"exchange_early_closes": {
                  Row: {
                    "close_time": string,"date": string,"mic": string
                  }
                  ComputedFields: never
                  Insert: {
                    "close_time": string,"date": string,"mic": string
                  }
                  Update: {
                    "close_time"?: string,"date"?: string,"mic"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "exchange_early_closes_mic_fkey"
      columns: ["mic"]
isOneToOne: false
      referencedRelation: "exchanges"
      referencedColumns: ["mic"]
    }
                  ]
                },"exchange_holidays": {
                  Row: {
                    "date": string,"mic": string,"source": string
                  }
                  ComputedFields: never
                  Insert: {
                    "date": string,"mic": string,"source"?: string
                  }
                  Update: {
                    "date"?: string,"mic"?: string,"source"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "exchange_holidays_mic_fkey"
      columns: ["mic"]
isOneToOne: false
      referencedRelation: "exchanges"
      referencedColumns: ["mic"]
    }
                  ]
                },"exchanges": {
                  Row: {
                    "close_time": string,"mic": string,"name": string,"tz": string
                  }
                  ComputedFields: never
                  Insert: {
                    "close_time": string,"mic": string,"name": string,"tz": string
                  }
                  Update: {
                    "close_time"?: string,"mic"?: string,"name"?: string,"tz"?: string
                  }
                  Relationships: [
                    
                  ]
                },"executions": {
                  Row: {
                    "created_at": string,"currency": string,"fee_usd": number,"fill_at": string,"fill_date": string,"fx_source": string,"fx_usd_per_unit": number,"gross_usd": number,"note": string,"order_id": string,"participant_id": string,"price_local": number,"price_source": string,"quantity": number,"security_id": string,"side": Database["public"]['Enums']["order_side"]
                  }
                  ComputedFields: never
                  Insert: {
                    "created_at"?: string,"currency": string,"fee_usd": number,"fill_at": string,"fill_date": string,"fx_source": string,"fx_usd_per_unit": number,"gross_usd": number,"note"?: string,"order_id": string,"participant_id": string,"price_local": number,"price_source": string,"quantity": number,"security_id": string,"side": Database["public"]['Enums']["order_side"]
                  }
                  Update: {
                    "created_at"?: string,"currency"?: string,"fee_usd"?: number,"fill_at"?: string,"fill_date"?: string,"fx_source"?: string,"fx_usd_per_unit"?: number,"gross_usd"?: number,"note"?: string,"order_id"?: string,"participant_id"?: string,"price_local"?: number,"price_source"?: string,"quantity"?: number,"security_id"?: string,"side"?: Database["public"]['Enums']["order_side"]
                  }
                  Relationships: [
                    {
      foreignKeyName: "executions_order_id_fkey"
      columns: ["order_id"]
isOneToOne: true
      referencedRelation: "orders"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "executions_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "executions_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "executions_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "executions_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"fx_rates": {
                  Row: {
                    "currency": string,"dataset": string,"date": string,"fetched_at": string,"source": string,"usd_per_unit": number
                  }
                  ComputedFields: never
                  Insert: {
                    "currency": string,"dataset"?: string,"date": string,"fetched_at"?: string,"source": string,"usd_per_unit": number
                  }
                  Update: {
                    "currency"?: string,"dataset"?: string,"date"?: string,"fetched_at"?: string,"source"?: string,"usd_per_unit"?: number
                  }
                  Relationships: [
                    
                  ]
                },"invite_codes": {
                  Row: {
                    "code": string,"competition_id": string,"created_at": string,"created_by": string | null,"expires_at": string | null,"max_uses": number,"uses": number
                  }
                  ComputedFields: never
                  Insert: {
                    "code": string,"competition_id": string,"created_at"?: string,"created_by"?: string | null,"expires_at"?: string | null,"max_uses": number,"uses"?: number
                  }
                  Update: {
                    "code"?: string,"competition_id"?: string,"created_at"?: string,"created_by"?: string | null,"expires_at"?: string | null,"max_uses"?: number,"uses"?: number
                  }
                  Relationships: [
                    {
      foreignKeyName: "invite_codes_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"job_runs": {
                  Row: {
                    "competition_id": string | null,"detail": NonNullable<Json>,"finished_at": string | null,"id": number,"job": string,"run_date": string | null,"started_at": string,"status": string
                  }
                  ComputedFields: never
                  Insert: {
                    "competition_id"?: string | null,"detail"?: NonNullable<Json>,"finished_at"?: string | null,"id"?: never,"job": string,"run_date"?: string | null,"started_at"?: string,"status": string
                  }
                  Update: {
                    "competition_id"?: string | null,"detail"?: NonNullable<Json>,"finished_at"?: string | null,"id"?: never,"job"?: string,"run_date"?: string | null,"started_at"?: string,"status"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "job_runs_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"leaderboard_snapshots": {
                  Row: {
                    "annual_volatility": number | null,"as_of": string,"competition_id": string,"computed_at": string,"display_name": string,"holdings_count": number,"n_observations": number,"nav": number,"participant_id": string,"rank_combined": number | null,"rank_return": number,"rank_risk_adjusted": number | null,"risk_adjusted_score": number | null,"sharpe": number | null,"total_return": number
                  }
                  ComputedFields: never
                  Insert: {
                    "annual_volatility"?: number | null,"as_of": string,"competition_id": string,"computed_at"?: string,"display_name": string,"holdings_count": number,"n_observations": number,"nav": number,"participant_id": string,"rank_combined"?: number | null,"rank_return": number,"rank_risk_adjusted"?: number | null,"risk_adjusted_score"?: number | null,"sharpe"?: number | null,"total_return": number
                  }
                  Update: {
                    "annual_volatility"?: number | null,"as_of"?: string,"competition_id"?: string,"computed_at"?: string,"display_name"?: string,"holdings_count"?: number,"n_observations"?: number,"nav"?: number,"participant_id"?: string,"rank_combined"?: number | null,"rank_return"?: number,"rank_risk_adjusted"?: number | null,"risk_adjusted_score"?: number | null,"sharpe"?: number | null,"total_return"?: number
                  }
                  Relationships: [
                    {
      foreignKeyName: "leaderboard_snapshots_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "leaderboard_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "leaderboard_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "leaderboard_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    }
                  ]
                },"ledger_entries": {
                  Row: {
                    "cash_delta_usd": number,"created_at": string,"effective_at": string,"effective_date": string,"fx_usd_per_unit": number | null,"id": number,"kind": Database["public"]['Enums']["ledger_kind"],"note": string,"participant_id": string,"price_local": number | null,"ref": string,"security_id": string | null,"share_delta": number
                  }
                  ComputedFields: never
                  Insert: {
                    "cash_delta_usd"?: number,"created_at"?: string,"effective_at": string,"effective_date": string,"fx_usd_per_unit"?: number | null,"id"?: never,"kind": Database["public"]['Enums']["ledger_kind"],"note"?: string,"participant_id": string,"price_local"?: number | null,"ref": string,"security_id"?: string | null,"share_delta"?: number
                  }
                  Update: {
                    "cash_delta_usd"?: number,"created_at"?: string,"effective_at"?: string,"effective_date"?: string,"fx_usd_per_unit"?: number | null,"id"?: never,"kind"?: Database["public"]['Enums']["ledger_kind"],"note"?: string,"participant_id"?: string,"price_local"?: number | null,"ref"?: string,"security_id"?: string | null,"share_delta"?: number
                  }
                  Relationships: [
                    {
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "ledger_entries_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"nav_snapshot_history": {
                  Row: {
                    "computed_at": string,"date": string,"holdings": NonNullable<Json>,"id": number,"nav": number,"participant_id": string,"replaced_at": string,"status": Database["public"]['Enums']["snapshot_status"]
                  }
                  ComputedFields: never
                  Insert: {
                    "computed_at": string,"date": string,"holdings": NonNullable<Json>,"id"?: never,"nav": number,"participant_id": string,"replaced_at"?: string,"status": Database["public"]['Enums']["snapshot_status"]
                  }
                  Update: {
                    "computed_at"?: string,"date"?: string,"holdings"?: NonNullable<Json>,"id"?: never,"nav"?: number,"participant_id"?: string,"replaced_at"?: string,"status"?: Database["public"]['Enums']["snapshot_status"]
                  }
                  Relationships: [
                    
                  ]
                },"nav_snapshots": {
                  Row: {
                    "cash": number,"computed_at": string,"cumulative_return": number | null,"daily_return": number | null,"date": string,"holdings": NonNullable<Json>,"nav": number,"participant_id": string,"problems": NonNullable<Json>,"securities_value": number,"status": Database["public"]['Enums']["snapshot_status"]
                  }
                  ComputedFields: never
                  Insert: {
                    "cash": number,"computed_at"?: string,"cumulative_return"?: number | null,"daily_return"?: number | null,"date": string,"holdings"?: NonNullable<Json>,"nav": number,"participant_id": string,"problems"?: NonNullable<Json>,"securities_value": number,"status": Database["public"]['Enums']["snapshot_status"]
                  }
                  Update: {
                    "cash"?: number,"computed_at"?: string,"cumulative_return"?: number | null,"daily_return"?: number | null,"date"?: string,"holdings"?: NonNullable<Json>,"nav"?: number,"participant_id"?: string,"problems"?: NonNullable<Json>,"securities_value"?: number,"status"?: Database["public"]['Enums']["snapshot_status"]
                  }
                  Relationships: [
                    {
      foreignKeyName: "nav_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "nav_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "nav_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    }
                  ]
                },"orders": {
                  Row: {
                    "amount_usd": number | null,"competition_id": string,"id": string,"idempotency_key": string | null,"kind": Database["public"]['Enums']["order_kind"],"participant_id": string,"quantity": number | null,"reason": string | null,"security_id": string,"sell_all": boolean,"seq": number,"side": Database["public"]['Enums']["order_side"],"status": Database["public"]['Enums']["order_status"],"submitted_at": string,"updated_at": string,"window_id": string | null
                  }
                  ComputedFields: never
                  Insert: {
                    "amount_usd"?: number | null,"competition_id": string,"id"?: string,"idempotency_key"?: string | null,"kind": Database["public"]['Enums']["order_kind"],"participant_id": string,"quantity"?: number | null,"reason"?: string | null,"security_id": string,"sell_all"?: boolean,"seq"?: never,"side": Database["public"]['Enums']["order_side"],"status": Database["public"]['Enums']["order_status"],"submitted_at"?: string,"updated_at"?: string,"window_id"?: string | null
                  }
                  Update: {
                    "amount_usd"?: number | null,"competition_id"?: string,"id"?: string,"idempotency_key"?: string | null,"kind"?: Database["public"]['Enums']["order_kind"],"participant_id"?: string,"quantity"?: number | null,"reason"?: string | null,"security_id"?: string,"sell_all"?: boolean,"seq"?: never,"side"?: Database["public"]['Enums']["order_side"],"status"?: Database["public"]['Enums']["order_status"],"submitted_at"?: string,"updated_at"?: string,"window_id"?: string | null
                  }
                  Relationships: [
                    {
      foreignKeyName: "orders_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "orders_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "orders_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "orders_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "orders_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "orders_window_id_fkey"
      columns: ["window_id"]
isOneToOne: false
      referencedRelation: "trading_windows"
      referencedColumns: ["id"]
    }
                  ]
                },"participants": {
                  Row: {
                    "approved_at": string | null,"competition_id": string,"display_name": string,"id": string,"is_benchmark": boolean,"joined_at": string,"status": Database["public"]['Enums']["participant_status"],"user_id": string | null
                  }
                  ComputedFields: never
                  Insert: {
                    "approved_at"?: string | null,"competition_id": string,"display_name": string,"id"?: string,"is_benchmark"?: boolean,"joined_at"?: string,"status"?: Database["public"]['Enums']["participant_status"],"user_id"?: string | null
                  }
                  Update: {
                    "approved_at"?: string | null,"competition_id"?: string,"display_name"?: string,"id"?: string,"is_benchmark"?: boolean,"joined_at"?: string,"status"?: Database["public"]['Enums']["participant_status"],"user_id"?: string | null
                  }
                  Relationships: [
                    {
      foreignKeyName: "participants_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"price_fetch_status": {
                  Row: {
                    "fetched_through": string | null,"last_attempt_at": string | null,"last_error": string | null,"security_id": string
                  }
                  ComputedFields: never
                  Insert: {
                    "fetched_through"?: string | null,"last_attempt_at"?: string | null,"last_error"?: string | null,"security_id": string
                  }
                  Update: {
                    "fetched_through"?: string | null,"last_attempt_at"?: string | null,"last_error"?: string | null,"security_id"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "price_fetch_status_security_id_fkey"
      columns: ["security_id"]
isOneToOne: true
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"price_revisions": {
                  Row: {
                    "date": string,"id": number,"new_close": number,"new_source": string,"old_adj_close": number | null,"old_close": number,"old_source": string,"revised_at": string,"security_id": string
                  }
                  ComputedFields: never
                  Insert: {
                    "date": string,"id"?: never,"new_close": number,"new_source": string,"old_adj_close"?: number | null,"old_close": number,"old_source": string,"revised_at"?: string,"security_id": string
                  }
                  Update: {
                    "date"?: string,"id"?: never,"new_close"?: number,"new_source"?: string,"old_adj_close"?: number | null,"old_close"?: number,"old_source"?: string,"revised_at"?: string,"security_id"?: string
                  }
                  Relationships: [
                    
                  ]
                },"prices": {
                  Row: {
                    "adj_close": number | null,"close": number,"date": string,"fetched_at": string,"security_id": string,"source": string
                  }
                  ComputedFields: never
                  Insert: {
                    "adj_close"?: number | null,"close": number,"date": string,"fetched_at"?: string,"security_id": string,"source": string
                  }
                  Update: {
                    "adj_close"?: number | null,"close"?: number,"date"?: string,"fetched_at"?: string,"security_id"?: string,"source"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "prices_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"recompute_requests": {
                  Row: {
                    "competition_id": string,"from_date": string,"id": number,"processed_at": string | null,"reason": string,"requested_at": string,"requested_by": string | null
                  }
                  ComputedFields: never
                  Insert: {
                    "competition_id": string,"from_date": string,"id"?: never,"processed_at"?: string | null,"reason": string,"requested_at"?: string,"requested_by"?: string | null
                  }
                  Update: {
                    "competition_id"?: string,"from_date"?: string,"id"?: never,"processed_at"?: string | null,"reason"?: string,"requested_at"?: string,"requested_by"?: string | null
                  }
                  Relationships: [
                    {
      foreignKeyName: "recompute_requests_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"risk_free_rates": {
                  Row: {
                    "annual_rate": number,"dataset": string,"date": string,"fetched_at": string,"source": string
                  }
                  ComputedFields: never
                  Insert: {
                    "annual_rate": number,"dataset"?: string,"date": string,"fetched_at"?: string,"source": string
                  }
                  Update: {
                    "annual_rate"?: number,"dataset"?: string,"date"?: string,"fetched_at"?: string,"source"?: string
                  }
                  Relationships: [
                    
                  ]
                },"securities": {
                  Row: {
                    "created_at": string,"currency": string,"eligible": boolean,"feed": string,"id": string,"kind": Database["public"]['Enums']["security_kind"],"mic": string,"name": string,"source": string,"symbol": string
                  }
                  ComputedFields: never
                  Insert: {
                    "created_at"?: string,"currency": string,"eligible"?: boolean,"feed"?: string,"id": string,"kind": Database["public"]['Enums']["security_kind"],"mic": string,"name": string,"source"?: string,"symbol": string
                  }
                  Update: {
                    "created_at"?: string,"currency"?: string,"eligible"?: boolean,"feed"?: string,"id"?: string,"kind"?: Database["public"]['Enums']["security_kind"],"mic"?: string,"name"?: string,"source"?: string,"symbol"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "securities_mic_fkey"
      columns: ["mic"]
isOneToOne: false
      referencedRelation: "exchanges"
      referencedColumns: ["mic"]
    }
                  ]
                },"security_no_trade_days": {
                  Row: {
                    "created_at": string,"date": string,"reason": string,"security_id": string
                  }
                  ComputedFields: never
                  Insert: {
                    "created_at"?: string,"date": string,"reason": string,"security_id": string
                  }
                  Update: {
                    "created_at"?: string,"date"?: string,"reason"?: string,"security_id"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "security_no_trade_days_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"security_quotes": {
                  Row: {
                    "avg_daily_value_usd": number | null,"last_price": number | null,"market_cap_usd": number | null,"price_at": string | null,"price_currency": string | null,"security_id": string,"updated_at": string
                  }
                  ComputedFields: never
                  Insert: {
                    "avg_daily_value_usd"?: number | null,"last_price"?: number | null,"market_cap_usd"?: number | null,"price_at"?: string | null,"price_currency"?: string | null,"security_id": string,"updated_at"?: string
                  }
                  Update: {
                    "avg_daily_value_usd"?: number | null,"last_price"?: number | null,"market_cap_usd"?: number | null,"price_at"?: string | null,"price_currency"?: string | null,"security_id"?: string,"updated_at"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "security_quotes_security_id_fkey"
      columns: ["security_id"]
isOneToOne: true
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"security_requests": {
                  Row: {
                    "created_at": string,"decided_at": string | null,"decided_by": string | null,"id": number,"note": string,"processed_at": string | null,"reason": string | null,"requested_by": string,"security_id": string | null,"status": string,"symbol": string
                  }
                  ComputedFields: never
                  Insert: {
                    "created_at"?: string,"decided_at"?: string | null,"decided_by"?: string | null,"id"?: never,"note"?: string,"processed_at"?: string | null,"reason"?: string | null,"requested_by": string,"security_id"?: string | null,"status"?: string,"symbol": string
                  }
                  Update: {
                    "created_at"?: string,"decided_at"?: string | null,"decided_by"?: string | null,"id"?: never,"note"?: string,"processed_at"?: string | null,"reason"?: string | null,"requested_by"?: string,"security_id"?: string | null,"status"?: string,"symbol"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "security_requests_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"stats_snapshots": {
                  Row: {
                    "annual_volatility": number | null,"as_of": string,"computed_at": string,"cumulative_return": number,"holdings_count": number,"max_drawdown": number | null,"n_observations": number,"nav": number,"participant_id": string,"risk_adjusted_score": number | null,"risk_ranking_eligible": boolean,"sharpe": number | null
                  }
                  ComputedFields: never
                  Insert: {
                    "annual_volatility"?: number | null,"as_of": string,"computed_at"?: string,"cumulative_return": number,"holdings_count": number,"max_drawdown"?: number | null,"n_observations": number,"nav": number,"participant_id": string,"risk_adjusted_score"?: number | null,"risk_ranking_eligible": boolean,"sharpe"?: number | null
                  }
                  Update: {
                    "annual_volatility"?: number | null,"as_of"?: string,"computed_at"?: string,"cumulative_return"?: number,"holdings_count"?: number,"max_drawdown"?: number | null,"n_observations"?: number,"nav"?: number,"participant_id"?: string,"risk_adjusted_score"?: number | null,"risk_ranking_eligible"?: boolean,"sharpe"?: number | null
                  }
                  Relationships: [
                    {
      foreignKeyName: "stats_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "stats_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "stats_snapshots_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    }
                  ]
                },"trading_windows": {
                  Row: {
                    "closes_at": string,"competition_id": string,"created_at": string,"designated_date": string | null,"id": string,"label": string,"opens_at": string
                  }
                  ComputedFields: never
                  Insert: {
                    "closes_at": string,"competition_id": string,"created_at"?: string,"designated_date"?: string | null,"id"?: string,"label": string,"opens_at": string
                  }
                  Update: {
                    "closes_at"?: string,"competition_id"?: string,"created_at"?: string,"designated_date"?: string | null,"id"?: string,"label"?: string,"opens_at"?: string
                  }
                  Relationships: [
                    {
      foreignKeyName: "trading_windows_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                }
          }
          Views: {
            "cash_balances": {
                  Row: {
                    "cash_usd": number | null,"participant_id": string
                  }
                  ComputedFields: never
                  Relationships: [
                    {
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    }
                  ]
                },"current_settings": {
                  Row: {
                    "allow_historical_prices": boolean,"allowed_kinds": (Database["public"]['Enums']["security_kind"])[],"annualization_days": number,"class_delay_days": number,"competition_id": string,"created_at": string,"created_by": string | null,"dividend_tax_rate": number,"end_date": string | null,"fractional_shares": boolean,"holdings_delay_days": number,"holdings_visibility": Database["public"]['Enums']["visibility"],"id": number,"initial_deadline": string,"initial_price_mode": Database["public"]['Enums']["initial_price_mode"],"launch_date": string,"leaderboard_public": boolean,"max_fill_delay_days": number,"max_holdings": number,"max_position_weight": number | null,"max_stale_days": number,"min_daily_value_usd": number,"min_risk_observations": number,"risk_penalty_lambda": number,"starting_capital": number,"trading_mode": Database["public"]['Enums']["trading_mode"],"transaction_cost_bps": number,"transaction_cost_cap_usd": number | null,"version": number,"window_price_mode": Database["public"]['Enums']["window_price_mode"]
                  }
                  ComputedFields: never
                  Relationships: [
                    {
      foreignKeyName: "competition_settings_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"positions": {
                  Row: {
                    "participant_id": string,"security_id": string | null,"shares": number | null
                  }
                  ComputedFields: never
                  Relationships: [
                    {
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "participants"
      referencedColumns: ["id"]
    },{
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_nav_series"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "ledger_entries_participant_id_fkey"
      columns: ["participant_id"]
isOneToOne: false
      referencedRelation: "public_performance"
      referencedColumns: ["participant_id"]
    },{
      foreignKeyName: "ledger_entries_security_id_fkey"
      columns: ["security_id"]
isOneToOne: false
      referencedRelation: "securities"
      referencedColumns: ["id"]
    }
                  ]
                },"public_nav_series": {
                  Row: {
                    "competition_id": string,"cumulative_return": number | null,"date": string,"display_name": string,"is_benchmark": boolean,"nav": number,"participant_id": string,"status": Database["public"]['Enums']["snapshot_status"]
                  }
                  ComputedFields: never
                  Relationships: [
                    {
      foreignKeyName: "participants_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                },"public_performance": {
                  Row: {
                    "annual_volatility": number | null,"as_of": string,"competition_id": string,"cumulative_return": number,"display_name": string,"holdings_count": number,"is_benchmark": boolean,"max_drawdown": number | null,"n_observations": number,"nav": number,"participant_id": string,"risk_adjusted_score": number | null,"risk_ranking_eligible": boolean,"sharpe": number | null
                  }
                  ComputedFields: never
                  Relationships: [
                    {
      foreignKeyName: "participants_competition_id_fkey"
      columns: ["competition_id"]
isOneToOne: false
      referencedRelation: "competitions"
      referencedColumns: ["id"]
    }
                  ]
                }
          }
          Functions: {
            "admin_approve_participant":
{ Args: { "p_participant_id": string }; Returns: {
              "approved_at": string | null,
"competition_id": string,
"display_name": string,
"id": string,
"is_benchmark": boolean,
"joined_at": string,
"status": Database["public"]['Enums']["participant_status"],
"user_id": string | null
            }
                          SetofOptions: {
        from: "*"
        to: "participants"
        isOneToOne: true
        isSetofReturn: false
      } },
"admin_create_invite":
{ Args: { "p_code": string,"p_competition_id": string,"p_expires_at"?: string,"p_max_uses": number }; Returns: {
              "code": string,
"competition_id": string,
"created_at": string,
"created_by": string | null,
"expires_at": string | null,
"max_uses": number,
"uses": number
            }
                          SetofOptions: {
        from: "*"
        to: "invite_codes"
        isOneToOne: true
        isSetofReturn: false
      } },
"admin_decide_security_request":
{ Args: { "p_approve": boolean,"p_id": number,"p_note"?: string }; Returns: {
              "created_at": string,
"decided_at": string | null,
"decided_by": string | null,
"id": number,
"note": string,
"processed_at": string | null,
"reason": string | null,
"requested_by": string,
"security_id": string | null,
"status": string,
"symbol": string
            }
                          SetofOptions: {
        from: "*"
        to: "security_requests"
        isOneToOne: true
        isSetofReturn: false
      } },
"admin_request_recompute":
{ Args: { "p_competition_id": string,"p_from": string,"p_reason": string }; Returns: {
              "competition_id": string,
"from_date": string,
"id": number,
"processed_at": string | null,
"reason": string,
"requested_at": string,
"requested_by": string | null
            }
                          SetofOptions: {
        from: "*"
        to: "recompute_requests"
        isOneToOne: true
        isSetofReturn: false
      } },
"admin_resolve_exception":
{ Args: { "p_exception_id": number,"p_note": string }; Returns: {
              "competition_id": string | null,
"date": string | null,
"first_seen": string,
"id": number,
"kind": string,
"last_seen": string,
"message": string,
"occurrences": number,
"participant_id": string | null,
"resolution_note": string | null,
"resolved_at": string | null,
"resolved_by": string | null,
"security_id": string | null,
"status": string
            }
                          SetofOptions: {
        from: "*"
        to: "data_exceptions"
        isOneToOne: true
        isSetofReturn: false
      } },
"admin_set_security_eligibility":
{ Args: { "p_eligible": boolean,"p_security_id": string }; Returns: {
              "created_at": string,
"currency": string,
"eligible": boolean,
"feed": string,
"id": string,
"kind": Database["public"]['Enums']["security_kind"],
"mic": string,
"name": string,
"source": string,
"symbol": string
            }
                          SetofOptions: {
        from: "*"
        to: "securities"
        isOneToOne: true
        isSetofReturn: false
      } },
"admin_update_settings":
{ Args: { "p_changes": Json,"p_competition_id": string }; Returns: Json
                           },
"admin_upsert_window":
{ Args: { "p_closes_at": string,"p_competition_id": string,"p_designated_date"?: string,"p_label": string,"p_opens_at": string,"p_window_id": string }; Returns: {
              "closes_at": string,
"competition_id": string,
"created_at": string,
"designated_date": string | null,
"id": string,
"label": string,
"opens_at": string
            }
                          SetofOptions: {
        from: "*"
        to: "trading_windows"
        isOneToOne: true
        isSetofReturn: false
      } },
"cancel_order":
{ Args: { "p_order_id": string }; Returns: {
              "amount_usd": number | null,
"competition_id": string,
"id": string,
"idempotency_key": string | null,
"kind": Database["public"]['Enums']["order_kind"],
"participant_id": string,
"quantity": number | null,
"reason": string | null,
"security_id": string,
"sell_all": boolean,
"seq": number,
"side": Database["public"]['Enums']["order_side"],
"status": Database["public"]['Enums']["order_status"],
"submitted_at": string,
"updated_at": string,
"window_id": string | null
            }
                          SetofOptions: {
        from: "*"
        to: "orders"
        isOneToOne: true
        isSetofReturn: false
      } },
"class_holdings":
{ Args: { "p_competition": string }; Returns: Json
                           },
"class_performance":
{ Args: { "p_competition": string }; Returns: {
              "cumulative_return": number,"date": string,"students": number,"total_nav": number
            }[]
                           },
"classmate_holdings":
{ Args: { "p_competition": string,"p_participant"?: string }; Returns: {
              "as_of": string,"cash": number,"display_name": string,"holdings": Json,"nav": number,"participant_id": string
            }[]
                           },
"classmate_trades":
{ Args: { "p_competition": string,"p_participant": string }; Returns: {
              "currency": string,"fee_usd": number,"fill_date": string,"gross_usd": number,"price_local": number,"quantity": number,"security_id": string,"security_name": string,"side": Database["public"]['Enums']["order_side"]
            }[]
                           },
"holding_costs":
{ Args: { "p_participant": string }; Returns: {
              "cost_usd": number,"security_id": string,"shares": number
            }[]
                           },
"join_competition":
{ Args: { "p_display_name": string,"p_invite_code": string }; Returns: {
              "approved_at": string | null,
"competition_id": string,
"display_name": string,
"id": string,
"is_benchmark": boolean,
"joined_at": string,
"status": Database["public"]['Enums']["participant_status"],
"user_id": string | null
            }
                          SetofOptions: {
        from: "*"
        to: "participants"
        isOneToOne: true
        isSetofReturn: false
      } },
"next_close":
{ Args: { "p_at"?: string,"p_mic": string }; Returns: string
                           },
"next_closes":
{ Args: { "p_at"?: string }; Returns: {
              "close_time": string,"mic": string,"name": string,"next_close": string,"tz": string
            }[]
                           },
"price_changes":
{ Args: { "p_ids": (string)[] }; Returns: {
              "change": number,"last_close": number,"last_date": string,"prev_close": number,"prev_date": string,"security_id": string
            }[]
                           },
"request_security":
{ Args: { "p_note"?: string,"p_symbol": string }; Returns: {
              "created_at": string,
"decided_at": string | null,
"decided_by": string | null,
"id": number,
"note": string,
"processed_at": string | null,
"reason": string | null,
"requested_by": string,
"security_id": string | null,
"status": string,
"symbol": string
            }
                          SetofOptions: {
        from: "*"
        to: "security_requests"
        isOneToOne: true
        isSetofReturn: false
      } },
"search_securities":
{ Args: { "p_feed"?: string,"p_kind"?: string,"p_limit"?: number,"p_mic"?: string,"p_min_daily_value"?: number,"p_offset"?: number,"p_q"?: string,"p_tradable_kinds"?: (string)[] }; Returns: {
              "avg_daily_value_usd": number,"currency": string,"eligible": boolean,"exchange_name": string,"id": string,"kind": string,"last_price": number,"market_cap_usd": number,"mic": string,"name": string,"price_at": string,"price_currency": string,"symbol": string,"total": number
            }[]
                           },
"set_dividend_choice":
{ Args: { "p_competition_id": string,"p_mode": Database["public"]['Enums']["dividend_mode"],"p_security_id": string }; Returns: {
              "chosen_at": string,
"id": number,
"mode": Database["public"]['Enums']["dividend_mode"],
"participant_id": string,
"security_id": string
            }
                          SetofOptions: {
        from: "*"
        to: "dividend_choices"
        isOneToOne: true
        isSetofReturn: false
      } },
"submit_initial_portfolio":
{ Args: { "p_allocations": Json,"p_competition_id": string }; Returns: {
              "amount_usd": number | null,
"competition_id": string,
"id": string,
"idempotency_key": string | null,
"kind": Database["public"]['Enums']["order_kind"],
"participant_id": string,
"quantity": number | null,
"reason": string | null,
"security_id": string,
"sell_all": boolean,
"seq": number,
"side": Database["public"]['Enums']["order_side"],
"status": Database["public"]['Enums']["order_status"],
"submitted_at": string,
"updated_at": string,
"window_id": string | null
            }[]
                          SetofOptions: {
        from: "*"
        to: "orders"
        isOneToOne: false
        isSetofReturn: true
      } },
"submit_order":
{ Args: { "p_amount_usd"?: number,"p_competition_id": string,"p_idempotency_key"?: string,"p_quantity"?: number,"p_security_id": string,"p_sell_all"?: boolean,"p_side": Database["public"]['Enums']["order_side"] }; Returns: {
              "amount_usd": number | null,
"competition_id": string,
"id": string,
"idempotency_key": string | null,
"kind": Database["public"]['Enums']["order_kind"],
"participant_id": string,
"quantity": number | null,
"reason": string | null,
"security_id": string,
"sell_all": boolean,
"seq": number,
"side": Database["public"]['Enums']["order_side"],
"status": Database["public"]['Enums']["order_status"],
"submitted_at": string,
"updated_at": string,
"window_id": string | null
            }
                          SetofOptions: {
        from: "*"
        to: "orders"
        isOneToOne: true
        isSetofReturn: false
      } }
          }
          Enums: {
            "action_kind": "SPLIT"|"DIVIDEND","dividend_mode": "REINVEST"|"CASH","initial_price_mode": "PREVIOUS_FRIDAY_CLOSE"|"NEXT_CLOSE","ledger_kind": "INITIAL_CAPITAL"|"BUY"|"SELL"|"FEE"|"DIVIDEND_REINVEST"|"DIVIDEND_RESIDUAL_CASH"|"DIVIDEND_CASH"|"SPLIT","order_kind": "INITIAL"|"WINDOW"|"CONTINUOUS","order_side": "BUY"|"SELL","order_status": "PENDING"|"ACCEPTED"|"EXECUTED"|"REJECTED"|"CANCELLED","participant_status": "PENDING"|"APPROVED"|"WITHDRAWN","security_kind": "EQUITY"|"ETF"|"LEVERAGED_ETF"|"FUND","snapshot_status": "FINAL"|"PROVISIONAL","trading_mode": "WINDOWS"|"CONTINUOUS","visibility": "PRIVATE"|"AFTER_WINDOW"|"PUBLIC"|"DELAYED","window_price_mode": "NEXT_CLOSE"|"DESIGNATED_DAY_CLOSE"
          }
          CompositeTypes: {
            [_ in never]: never
          }
        }
}

type DatabaseWithoutInternals = Omit<Database, '__InternalSupabase'>

type DefaultSchema = DatabaseWithoutInternals[Extract<keyof Database, "public">]

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never = never
> = DefaultSchemaTableNameOrOptions extends { schema: keyof DatabaseWithoutInternals }
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
  ? (DefaultSchema["Tables"] & DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
      Row: infer R
    }
    ? R
    : never
  : never

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never
> = DefaultSchemaTableNameOrOptions extends { schema: keyof DatabaseWithoutInternals }
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
  ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
      Insert: infer I
    }
    ? I
    : never
  : never

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never = never
> = DefaultSchemaTableNameOrOptions extends { schema: keyof DatabaseWithoutInternals }
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
  ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
      Update: infer U
    }
    ? U
    : never
  : never

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never = never
> = DefaultSchemaEnumNameOrOptions extends { schema: keyof DatabaseWithoutInternals }
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
  ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
  : never

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never = never
> = PublicCompositeTypeNameOrOptions extends { schema: keyof DatabaseWithoutInternals }
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
  ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
  : never

export const Constants = {
  "graphql_public": {
          Enums: {
            
          }
        },"public": {
          Enums: {
            "action_kind": ["SPLIT", "DIVIDEND"],"dividend_mode": ["REINVEST", "CASH"],"initial_price_mode": ["PREVIOUS_FRIDAY_CLOSE", "NEXT_CLOSE"],"ledger_kind": ["INITIAL_CAPITAL", "BUY", "SELL", "FEE", "DIVIDEND_REINVEST", "DIVIDEND_RESIDUAL_CASH", "DIVIDEND_CASH", "SPLIT"],"order_kind": ["INITIAL", "WINDOW", "CONTINUOUS"],"order_side": ["BUY", "SELL"],"order_status": ["PENDING", "ACCEPTED", "EXECUTED", "REJECTED", "CANCELLED"],"participant_status": ["PENDING", "APPROVED", "WITHDRAWN"],"security_kind": ["EQUITY", "ETF", "LEVERAGED_ETF", "FUND"],"snapshot_status": ["FINAL", "PROVISIONAL"],"trading_mode": ["WINDOWS", "CONTINUOUS"],"visibility": ["PRIVATE", "AFTER_WINDOW", "PUBLIC", "DELAYED"],"window_price_mode": ["NEXT_CLOSE", "DESIGNATED_DAY_CLOSE"]
          }
        }
} as const
