# Business Model: From a Complaint Forecast to Crews and Dollars

Owner: Person 5 (covering Person 6's "dollar assumptions"). Code: `api/business.py`. Defaults: `api/settings.py`. Every number below can be changed on the dashboard ("Business assumptions") or per request (`GET /forecast?share_of_complaints=0.1&...`).

## The business

A Chicago basement-flood cleanup company: water extraction, drying, cleanup. Its regular schedule is sized for a normal day. The question it faces each evening: **should we call in extra crews for tomorrow or the day after, and how many?**

Customers with a flooded basement don't wait. Mold can start growing within 24 to 48 hours, so if we can't come, they call a competitor. That's why the forecast is worth money: crews scheduled a day ahead catch jobs we'd otherwise lose.

## The chain

For each forecast day:

1. **Our jobs** = predicted 311 complaints x our share of them.
2. **Extra jobs** = (predicted complaints - a normal day for the month) x our share. The regular schedule already covers a normal day.
3. **Extra crews**: add crews one at a time **while the next crew brings in more than it costs**, up to the most we can call in. A crew handles up to 2 jobs a day.
4. **Crew cost** = crews x (technicians per crew x shift hours x hourly wage x overtime multiplier).
5. **If we staff up:** revenue = jobs those crews cover x revenue per job; net = revenue - crew cost.
6. **If we don't:** every extra job goes to a competitor: extra jobs x revenue per job.

Example with the defaults: 106 complaints predicted, 6 on a normal day. That's 100 extra complaints, so 5 extra jobs, so 3 crews (2 + 2 + 1 jobs). The crews cost 3 x $660 = $1,980 and bring in 5 x $4,000 = $20,000, so staffing up nets **$18,020**. Not staffing up loses **$20,000** of jobs.

## The numbers and where they came from

| Setting | Default | Source / reasoning | How sure |
|---|---|---|---|
| Revenue per job | $4,000 | Angi, HomeAdvisor and Fixr all put the average flooded-basement cleanup at about $4,000 (typical range $2,000 to $7,000) in 2026. | Good: three cost guides agree |
| Hourly wage | $22 | Chicago job postings for restoration and mitigation technicians: Paul Davis NW Chicago $19 to $24/h, ServiceMaster DSI $20 to $23/h; Salary.com lists $22/h for Chicago. | Good |
| Overtime multiplier | 1.5 | Illinois law: time and a half for hours over 40 in a week. Storm work comes on top of a normal week. | Certain (it's the law) |
| Technicians per crew | 2 | Typical extraction crew; one person can't safely move pumps and extractors alone. | Reasonable assumption |
| Shift length | 10 h | One long storm day. | Assumption |
| Jobs per crew per day | 2 | Pumping out a basement takes about 1 to 3 hours. Add travel and setting up dryers, and about 2 jobs fit in a 10-hour shift. Drying runs for days, but the equipment does that unattended. | Reasonable assumption |
| Max extra crews | 6 | A mid-size company can call in about 12 extra technicians on short notice. | Assumption |
| **Our share of complaints** | **0.05** (1 job per 20 complaints) | **No data exists for this.** Chicago has many cleanup companies, and many flooded basements are never reported to 311 at all, so "jobs per complaint" is a business-specific number. 1 in 20 fits a larger local company. | **Guess: change it on the dashboard** |

So one extra crew for one storm day costs 2 x 10 x $22 x 1.5 = **$660**.

## Why this approach (and not the first draft's flat rates)

The first API draft used $300 of revenue and $120 of overtime per extra complaint. I replaced it for four reasons:

1. **Money comes from jobs, not complaints.** One company only gets a share of the city's complaints. The share setting makes that explicit, and it's the one number the team should agree on.
2. **The real decision is crews, and crews come in whole units with a limit.** You can't schedule 2.6 crews, and a company can't call in unlimited people. The plan shows whole crews, and on big floods it shows how many jobs exceed even the maximum.
3. **The costs are real labor costs.** A crew-day at overtime pay comes from Chicago wages and Illinois overtime law, instead of a per-complaint guess.
4. **The staffing rule is simple and defensible.** Add a crew while its jobs are worth more than its cost. A job is worth about 6 times a crew-day ($4,000 vs. $660), so even a crew expected to get only a fifth of a job pays for itself. Missing a job costs far more than paying a crew that ends up idle, which is why the plan leans toward calling crews in.

## What this leaves out (say so in the report)

- **"Net" isn't profit.** It's revenue minus the extra crews' overtime. Materials, drying equipment, fuel, disposal and overhead aren't subtracted. Real profit per job is lower.
- **Jobs span several days.** Drying and follow-up visits aren't counted against crew time, only the first visit.
- **The share is a guess.** Every dollar scales with it. Doubling it doubles jobs and lost revenue, though the crew cap limits how much revenue can grow.
- **The model undercounts big floods.** On its holdout years it saw 6 of 13 floods coming, but predicted 219 complaints for a 2,004-complaint flood (`reports/models.md`). On a red day, treat the crew number as a minimum. In practice the cap of 6 crews is usually what binds on those days anyway.
- **Live forecasts use NWS rain forecasts,** which are less exact than the recorded rain the model was trained on.

## Sources

- [Angi: flooded basement cleanup cost (2026)](https://www.angi.com/articles/flooded-basement-cleanup-cost.htm)
- [HomeAdvisor: flooded basement cleanup cost](https://homeadvisor.com/cost/disaster-recovery/clean-a-flooded-basement)
- [Fixr: flooded basement cleanup cost](https://www.fixr.com/costs/flooded-basement-cleanup)
- [Paul Davis of NW Chicago: Mitigation Technician posting](https://www.jobtarget.com/jobs/jt-gt0fui8ln1/mitigation-technician-chicago-illinois)
- [ServiceMaster DSI Chicago: Restoration Technician posting](https://www.jobtarget.com/jobs/jt-wen9qvob0t/restoration-technician-chicago-illinois)
- [Salary.com: Water Restoration Tech pay in Illinois (Chicago hourly)](https://www.salary.com/research/salary/position/water-restoration-tech-salary/il)
- [Illinois Department of Labor: minimum wage and overtime FAQ](https://labor.illinois.gov/faqs/minimum-wage-overtime-faq.html)
- [Basement extraction timeline (restoration company blog: 1 to 3 hours for most basements)](https://waterdamagerestorationstoronto.pages.dev/blog/how-long-does-water-damage-restoration-take)
- [Roto-Rooter: flood damage restoration (citing EPA: mold within 24 to 48 hours)](https://www.rotorooter.com/blog/water-damage-restoration/flood-damage-restoration/)
