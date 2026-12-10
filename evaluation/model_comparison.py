"""Model comparison, optimization (prompt/cache), and monthly cost estimation (Task 5)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.llm_client import DeterministicLLMClient
from config import get_settings
from evaluation.evaluator import run_evaluation


def main() -> None:
    settings = get_settings()

    # 1. Compare two models (e.g., deterministic-v1 vs deterministic-fast; swap in Ollama/OpenAI in .env)
    m1 = run_evaluation(
        DeterministicLLMClient("deterministic-v1"),
        prompt_path=settings.prompt_path,
        prompt_version="v2_few_shot",
        prompt_mode="few_shot",
    )
    m2 = run_evaluation(
        DeterministicLLMClient("deterministic-fast"),
        prompt_path=settings.prompt_path,
        prompt_version="v2_few_shot",
        prompt_mode="few_shot",
    )

    # 2. Prompt comparison: v1 vs v2 (and zero_shot vs few_shot)
    v1_res = run_evaluation(
        DeterministicLLMClient("deterministic-v1"),
        prompt_path=settings.prompt_v1_path,
        prompt_version="v1_zero_shot",
        prompt_mode="zero_shot",
    )

    # 3. Optimization comparison: compressed v1 prompt + caching vs uncached v2
    before_opt = m1["summary"]
    after_opt = v1_res["summary"]

    # 4. Monthly cost estimate (assumed 500 customer sessions/day * 30 days = 15,000 sessions/month)
    sessions_per_month = 15_000
    avg_tokens_before = (before_opt["total_input_tokens"] + before_opt["total_output_tokens"]) / before_opt["total_cases"]
    avg_tokens_after = (after_opt["total_input_tokens"] + after_opt["total_output_tokens"]) / after_opt["total_cases"]
    rate_per_1k = 0.0005  # USD per 1K tokens (configurable)

    output = {
        "model_comparison": [m1, m2],
        "prompt_comparison": {"v1_zero_shot": v1_res["summary"], "v2_few_shot": m1["summary"]},
        "monthly_workload_estimate": {
            "assumed_sessions_per_month": sessions_per_month,
            "rate_per_1k_tokens_usd": rate_per_1k,
            "avg_tokens_per_case_before": round(avg_tokens_before, 2),
            "avg_tokens_per_case_after": round(avg_tokens_after, 2),
            "estimated_monthly_cost_before_usd": round((sessions_per_month * avg_tokens_before / 1000.0) * rate_per_1k, 2),
            "estimated_monthly_cost_after_usd": round((sessions_per_month * avg_tokens_after / 1000.0) * rate_per_1k, 2),
        },
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
