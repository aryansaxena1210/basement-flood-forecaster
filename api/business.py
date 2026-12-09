from api.schemas import BusinessAssumptions, BusinessPlan


def plan_day(predicted_calls: float, baseline_calls: float, a: BusinessAssumptions) -> BusinessPlan:
    expected_jobs = predicted_calls * a.share_of_complaints
    extra_jobs = max(0.0, predicted_calls - baseline_calls) * a.share_of_complaints
    crew_cost = a.crew_day_cost_usd

    crews, covered = 0, 0.0
    while crews < a.max_extra_crews:
        next_jobs = min(a.jobs_per_crew_per_day, extra_jobs - covered)
        if next_jobs * a.revenue_per_job_usd <= crew_cost:
            break
        crews += 1
        covered += next_jobs

    revenue = covered * a.revenue_per_job_usd
    cost = crews * crew_cost
    return BusinessPlan(
        expected_jobs=round(expected_jobs, 1),
        extra_jobs=round(extra_jobs, 1),
        extra_crews=crews,
        crew_cost_usd=round(cost, 2),
        jobs_covered=round(covered, 1),
        revenue_if_staffed_usd=round(revenue, 2),
        net_if_staffed_usd=round(revenue - cost, 2),
        revenue_lost_if_not_staffed_usd=round(extra_jobs * a.revenue_per_job_usd, 2),
        jobs_over_capacity=round(extra_jobs - covered, 1),
    )
