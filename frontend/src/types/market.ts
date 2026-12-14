export type RunStatus =
  | "running"
  | "awaiting_clarification"
  | "awaiting_plan_approval"
  | "completed"
  | "failed";

export interface HiringRequestInput {
  role: string;
  location: string;
  seniority?: string;
  work_mode?: string;
  employment_type?: string;
  currency?: string;
  additional_requirements?: string;
  auto_approve_plan?: boolean;
  use_demo_data?: boolean;
  user_id?: string;
}

export interface SearchPlan {
  title_variants: string[];
  location: string;
  country_code: string;
  date_days: number;
  target_postings: number;
  work_mode_filter?: string | null;
  rationale: string;
}

export interface ActivityEvent {
  timestamp: string;
  node: string;
  status: "started" | "completed" | "paused" | "warning" | "error";
  summary: string;
}

export interface DedupStats {
  retrieved: number;
  unique: number;
  relevant: number;
  with_salary: number;
}

export interface AnalysisStatusResponse {
  thread_id: string;
  status: RunStatus;
  current_node: string;
  role: string;
  location: string;
  is_request_clear?: boolean | null;
  clarification_questions: string[];
  clarification_answers: Record<string, string>;
  search_plan?: SearchPlan | null;
  search_attempt: number;
  maximum_retries: number;
  search_queries_executed: string[];
  dedup_stats: DedupStats;
  insufficient_results: boolean;
  batches_processed: number;
  interrupt_payload?: Record<string, any> | null;
  activity_log: ActivityEvent[];
  errors: string[];
  demo_mode: boolean;
}

export interface MarketInsight {
  title: string;
  description: string;
  confidence: "High" | "Medium" | "Low";
  supporting_postings: number;
  supporting_evidence: string[];
  calculation_or_reasoning: string;
}

export interface SkillFrequency {
  skill: string;
  category: "technical" | "soft";
  count: number;
  percentage: number;
}

export interface MarketBriefReport {
  thread_id: string;
  generated_at: string;
  role: string;
  location: string;
  demo_mode: boolean;
  summary: string;
  insights: MarketInsight[];
  recommendations: {
    suggested_job_title: string;
    recommended_salary_band?: string | null;
    top_skills: string[];
    hiring_recommendations: string[];
  };
  hiring_outlook: {
    label: "Favourable" | "Competitive" | "Hard to fill";
    reason: string;
  };
  demand_metrics: {
    total_retrieved: number;
    total_unique: number;
    total_relevant: number;
    posts_last_24h: number;
    posts_last_7d: number;
    posts_last_14d: number;
    posts_last_30d_plus: number;
    posts_missing_date: number;
    recency_distribution: { bucket: string; count: number }[];
    top_employers: { employer: string; count: number; share_pct: number }[];
    seniority_distribution: { seniority: string; count: number; share_pct: number }[];
    location_distribution: { location: string; count: number; share_pct: number }[];
  };
  compensation_metrics: {
    currency: string;
    period: string;
    disclosed_count: number;
    disclosure_rate_pct: number;
    excluded_invalid_count: number;
    other_currencies_detected: Record<string, number>;
    min_salary?: number | null;
    max_salary?: number | null;
    median_salary?: number | null;
    p25_salary?: number | null;
    p75_salary?: number | null;
    middle_50_range?: string | null;
    normalization_assumptions: string[];
    salary_distribution_buckets: { range: string; count: number }[];
    salary_records: {
      id: string;
      title: string;
      employer: string;
      original_min?: number | null;
      original_max?: number | null;
      original_period: string;
      annual_min?: number | null;
      annual_max?: number | null;
      annual_mid?: number | null;
      currency: string;
      is_predicted: boolean;
      url: string;
    }[];
  };
  skills_metrics: {
    total_postings_analyzed: number;
    total_postings_with_skills: number;
    top_technical_skills: SkillFrequency[];
    top_soft_skills: SkillFrequency[];
    all_skills: SkillFrequency[];
  };
  run_notes: {
    original_request: string;
    questions_asked: string[];
    user_answers: Record<string, string>;
    search_queries: string[];
    search_attempts: number;
    total_jobs_fetched: number;
    unique_jobs_analyzed: number;
    relevant_jobs_analyzed: number;
    batches_processed: number;
    missing_data: string[];
    assumptions: string[];
    errors_and_limitations: string[];
    confidence_thresholds_rationale: string;
  };
}

export interface JobPosting {
  id: string;
  provider_id?: string | null;
  source: string;
  is_synthetic: boolean;
  title: string;
  employer: string;
  location: string;
  country_code: string;
  description: string;
  url: string;
  posted_at?: string | null;
  age_days?: number | null;
  salary_min?: number | null;
  salary_max?: number | null;
  salary_currency?: string | null;
  salary_period: string;
  normalized_annual_min?: number | null;
  normalized_annual_max?: number | null;
  normalized_annual_mid?: number | null;
  normalized_currency?: string | null;
  seniority_detected?: string | null;
  work_mode_detected?: string | null;
  relevance_score: number;
}

export interface HistoryRunItem {
  thread_id: string;
  role: string;
  location: string;
  status: RunStatus;
  created_at: string;
  updated_at: string;
  jobs_analyzed: number;
  hiring_outlook?: string | null;
  demo_mode: boolean;
}

export interface HistoryResponse {
  total_runs: number;
  total_jobs_analyzed: number;
  runs: HistoryRunItem[];
}
