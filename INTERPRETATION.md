# Findings and Interpretation

**Course/NetID:** [fill in, e.g. "ACC 625, jsmith22"]

This file is entirely yours — `bot.py` never reads or writes it. `FACTS.md`, the CSVs, and the charts are the computed half of this lab; this file is the judgment half. Replace every bracketed placeholder below with your actual answer. A few sentences per item is normally enough.

## Part 2 — Logins by day of week

[Does the day-of-week pattern make sense? Does the chart make anything easier to see than the numbers alone?] yes the day of week pattern makes sense due to the lower activity being on the weekend, and the chart makes it easier to compare. 

## Part 3 — The failure-rate list

[What did you notice at the very top of the username failure-rate ranking, and why is it suspicious?]
Admin is a nonemployee and has a 100% failure rate, and is the only non employee.
**Post-termination logins:** [A sentence or two describing what you found.]
logins after termination: 4595 login attempts by 5 former employees after their end date, and 3413 of them were successful
**Inactive accounts (30+ days, not terminated):** [A sentence or two describing what you found.]
inactive accounts: 3 of the current employees do not have a login and have been inactive for more then 40 days. 
**Non-employee logins:** [A sentence or two describing what you found.]
there have been 1277 attempts by Admin, all of which failed. these came from 42 countries, led by china, canada, germany, the UK, and Taiwan. 

## Part 4 — Who deleted the records

Your candidate and one-sentence reasoning: Admin, not an employee and has tried to login many times, trying to cover their tracks 

The agent's take:
- Agent's answer: Justification: "Admin" is not in the employee file, yet it made 1,277 login attempts from more than 120 states or regions in many countries with a 100% failure rate. That pattern looks like credential-stuffing against a privileged account, which makes it the most suspicious identity in the log and a reasonable starting point for the 439 missing entries. However, we have no successful Admin login on record and no link in time between its attempts and the gaps, so this is a lead, not a finding. One explanation still fits the evidence: the deleted entries were Admin's own successful logins, which would explain both why we see none and why the gaps exist.
- Do you agree? [yes/no, and why or why not] yes, the answer just went more in depth on the justification. i agree that the admin is trying to hide their successful logins and thats why there are so many gaps

## Part 5 — Holidays

Your baseline/expectation and what the bot found: i expected low activity on all the holidays, but the bot found that there was a lot on july 4. it also found that there were 73 distinct users and 8533 attempts which is much larger then the others. it is also pointing out that the account EJeanneau51 has the second highest failure rate, 45 days inactive as of december 1, and took up the major majority of the july 4 attempts. 

[What did you expect, and what did the bot compute?]

The agent's take:
- Agent's answer:  I expected a closed holiday to look like a weekend (about 700 to 1,350 logins), not a normal weekday (about 8,000). Memorial Day (164), Labor Day (169) and Thanksgiving (180) fit that expectation, but July 4 had 8,533 logins. Of those, 8,444 were failed attempts on the employee account EJeanneau51 from North Korea, made within about four hours and never locked out. A single successful login from Illinois followed right after the attack, so the account may have been compromised and the lockout control appears to have failed.
- Do you agree? [yes/no, and why or why not] i agree, it brought up the same user, just with more details

## Part 6 — Travel distance

Your threshold and what the bot flagged: flagged 46 pairs of consecutive U.S. logins that were more than 100 miles apart at an implied speed above 70 mph, faster than nonstop highway driving. All 46 belong to MPiddlesden66, who switches between California and Illinois (about 1,780 miles) overnight again and again, and none of the flagged pairs fall on the same day.

[What threshold or rule did you use, and how many pairs did it flag?]

The agent's take:
- Agent's answer: All 46 flagged pairs belong to one employee, MPiddlesden66, who switches between Santa Barbara, CA, and Champaign, IL, on separate days, with each day starting at about 7:50. That pattern looks like two people sharing one login, not travel or a VPN, so the account should be escalated. Taken alone, some pairs are explainable: Jun 28→29 (24 hours, ending at a company address many people share) and Thanksgiving (Nov 23→24, a holiday trip home). Jun 16→17 is not: the user jumped 1,780 miles overnight in about 8 hours, and the first California login failed from an address only they use.
- Do you agree? i agree and the more detialed findings are interesting, with the concept of people sharing a login 

## Part 7 — What we found on our own

[What did you look for? What (if anything) did you find? Do you think it's worth escalating? What's one additional check that would help you decide?]
we checked when logins happen during the day and looked for attempts at unusual hours (like before 5am) and users who log in a lot at night to see if there was a weird change or routine. we found that there were no logins between midnight and 4am and only 2940 before 5am (all failed by the EJeanneu51 account on July 4. we also found that a good amount of employees have a regular routine of logging on at night. the EJeanneu51 account activity is worth escalating because of all of the failed login attempts out of country on a closed holiday. we could check EJeanneu51 successful logins after july 4 and if they came from IP addresses or places the account hadn't used before. 
