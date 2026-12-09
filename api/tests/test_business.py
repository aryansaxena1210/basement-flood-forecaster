from api.business import plan_day
from api.schemas import BusinessAssumptions

A = BusinessAssumptions()


def test_crew_day_cost():
    assert A.crew_day_cost_usd == 660.0


def test_normal_day_needs_no_extra_crews():
    p = plan_day(6, 6, A)
    assert (p.extra_jobs, p.extra_crews, p.net_if_staffed_usd, p.revenue_lost_if_not_staffed_usd) == (0, 0, 0, 0)


def test_storm_day():
    p = plan_day(106, 6, A)
    assert p.expected_jobs == 5.3
    assert p.extra_jobs == 5.0
    assert p.extra_crews == 3
    assert p.crew_cost_usd == 1980.0
    assert p.revenue_if_staffed_usd == 20000.0
    assert p.net_if_staffed_usd == 18020.0
    assert p.revenue_lost_if_not_staffed_usd == 20000.0
    assert p.jobs_over_capacity == 0.0


def test_big_flood_hits_the_crew_limit():
    p = plan_day(1006, 6, A)
    assert p.extra_crews == 6
    assert p.jobs_covered == 12.0
    assert p.net_if_staffed_usd == 12 * 4000 - 6 * 660
    assert p.jobs_over_capacity == 38.0
    assert p.revenue_lost_if_not_staffed_usd == 200000.0


def test_a_crew_is_only_added_when_it_pays_for_itself():
    assert plan_day(6 + 2, 6, A).extra_crews == 0
    assert plan_day(6 + 4, 6, A).extra_crews == 1
    cheap_jobs = BusinessAssumptions(revenue_per_job_usd=300)
    assert plan_day(206, 6, cheap_jobs).extra_crews == 0


def test_no_crews_allowed():
    p = plan_day(506, 6, BusinessAssumptions(max_extra_crews=0))
    assert p.extra_crews == 0 and p.jobs_over_capacity == p.extra_jobs == 25.0
