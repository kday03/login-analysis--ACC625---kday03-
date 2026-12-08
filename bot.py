COURSE = "625"
NETID = "kday03"

# Login-control audit bot. Regenerates FACTS.md on every run; do not hand-edit FACTS.md.
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
DATA = ROOT / "data"
FACTS = ROOT / "FACTS.md"
CHARTS = ROOT / "charts"
AS_OF = pd.Timestamp("2022-12-01")   # "today" for staleness questions
HOLIDAYS = {"Memorial Day": "2022-05-30", "Independence Day": "2022-07-04",
            "Labor Day": "2022-09-05", "Thanksgiving": "2022-11-24"}
EARTH_RADIUS_MI = 3958.8
PLACEHOLDER_COORDS = (38.0, -97.0)   # generic "United States" geolocation default
FLAG_MIN_MILES = 100
FLAG_MIN_MPH = 70
EARLY_HOUR = 5    # attempts before 05:00 count as off-hours
LATE_HOUR = 21    # attempts from 21:00 on count as late evening
DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def load_employees():
    emp = pd.read_csv(DATA / "employee_data.csv", dtype=str, keep_default_na=False)
    for col in ("StartDate", "EndDate"):
        emp[col] = pd.to_datetime(emp[col].replace("", None), format="%m/%d/%Y")
    return emp


def load_log():
    log = pd.read_csv(DATA / "login_log.csv.gz", dtype={"UserName": str})
    log["Date"] = pd.to_datetime(log["Date"], format="%Y-%m-%d")
    return log


def data_profile(emp, log):
    counts = log["LoginSuccess"].value_counts()
    return [
        "## Data profile",
        "",
        f"- Employees: {len(emp):,}",
        f"- Login attempts: {len(log):,}",
        f"- Log date range: {log['Date'].min():%Y-%m-%d} to {log['Date'].max():%Y-%m-%d}",
        f"- Successes: {counts.get('Success', 0):,}; Failures: {counts.get('Failure', 0):,}",
        "",
    ]


def data_quality(emp):
    no_dates = emp[emp["StartDate"].isna() & emp["EndDate"].isna()]
    reversed_ = emp[emp["EndDate"] < emp["StartDate"]]
    lines = ["## Data-quality exceptions (employee file)", ""]
    lines.append(f"- Employees with no start or end date: {len(no_dates)}")
    lines += [f"  - {u}" for u in no_dates["UserName"]]
    lines.append(f"- Employees whose end date comes before their start date: {len(reversed_)}")
    lines += [f"  - {r.UserName}: start {r.StartDate:%Y-%m-%d}, end {r.EndDate:%Y-%m-%d}"
              for r in reversed_.itertuples()]
    lines.append("")
    return lines


def overall_stats(log):
    total = len(log)
    failed = (log["LoginSuccess"] == "Failure").sum()
    pct_failed = round(failed / total * 100, 2)
    return [
        "## Overall login attempts",
        "",
        f"- Total login attempts: {total:,}",
        f"- Percentage of attempts that failed: {pct_failed:.2f}%",
        "",
    ]


def logins_by_day_of_week(log):
    counts = (log["Date"].dt.day_name().value_counts()
              .reindex(DAY_ORDER, fill_value=0))
    chart = plot_day_of_week(counts)
    lines = ["## Login attempts by day of week", "",
             "| Day | Attempts |", "|---|---:|"]
    lines += [f"| {day} | {n:,} |" for day, n in counts.items()]
    lines += ["", f"![Login attempts by day of week]({chart.relative_to(ROOT).as_posix()})", ""]
    return lines


def plot_day_of_week(counts):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    CHARTS.mkdir(exist_ok=True)
    path = CHARTS / "logins_by_day_of_week.png"
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    ax.bar(counts.index, counts.values, color="#257de0", width=0.6)
    ax.set_title("Login attempts by day of week", color="#191919", loc="left")
    ax.set_ylabel("Login attempts", color="#666666")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c2c2c2")
    ax.tick_params(colors="#666666", length=0)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def avg_attempts_per_active_day(emp, log):
    staff = log[log["UserName"].isin(emp["UserName"])]
    active_days = staff[["UserName", "Date"]].drop_duplicates()
    avg = round(len(staff) / len(active_days), 2)
    return [
        "## Average login attempts per employee per active day",
        "",
        f"- Average: {avg:.2f}",
        f"- Based on {len(staff):,} employee attempts over {len(active_days):,} "
        f"employee-days with at least one attempt (non-employee accounts such as Admin excluded)",
        "",
    ]


def employee_login_counts(emp, log):
    counts = (log.groupby(["UserName", "LoginSuccess"]).size()
                 .unstack(fill_value=0)
                 .reindex(columns=["Success", "Failure"], fill_value=0))
    table = emp.merge(counts, left_on="UserName", right_index=True, how="left")
    # Employees with no log rows have no matching counts; their true count is 0.
    table[["Success", "Failure"]] = table[["Success", "Failure"]].fillna(0).astype(int)
    table["EmployeeName"] = table["FirstName"] + " " + table["LastName"]
    table = (table.rename(columns={"Success": "SuccessfulLogins", "Failure": "FailedLogins"})
                  [["UserName", "EmployeeName", "SuccessfulLogins", "FailedLogins"]]
                  .sort_values(["SuccessfulLogins", "UserName"], ascending=[False, True]))
    path = ROOT / "employee_logins.csv"
    table.to_csv(path, index=False)
    no_activity = ((table["SuccessfulLogins"] == 0) & (table["FailedLogins"] == 0)).sum()
    return [
        "## Employee login counts",
        "",
        f"- Saved to `{path.name}`: {len(table):,} rows (one per employee)",
        f"- Employees with no login attempts in the log: {no_activity:,}",
        "",
    ]


def username_failure_rates(emp, log, top_n=15):
    rates = (log.assign(Failed=log["LoginSuccess"].eq("Failure"))
                .groupby("UserName")
                .agg(TotalAttempts=("Failed", "size"), FailedAttempts=("Failed", "sum"))
                .reset_index())
    rates["FailureRate"] = rates["FailedAttempts"] / rates["TotalAttempts"]
    names = emp.assign(EmployeeName=emp["FirstName"] + " " + emp["LastName"])[["UserName", "EmployeeName"]]
    rates = rates.merge(names, on="UserName", how="left")   # keep every log username
    rates["IsEmployee"] = rates["EmployeeName"].notna()
    rates = rates.sort_values(["FailureRate", "TotalAttempts"], ascending=[False, False])
    rates.to_csv(ROOT / "username_failure_rates.csv", index=False)

    lines = ["## Failure rate by username (top 15)", "",
             f"- Usernames in the log: {len(rates):,} "
             f"({(~rates['IsEmployee']).sum()} not in the employee file)",
             "- Full ranking saved to `username_failure_rates.csv`", "",
             "| Rank | UserName | Employee? | Total | Failed | Failure rate |",
             "|---:|---|---|---:|---:|---:|"]
    for i, r in enumerate(rates.head(top_n).itertuples(), 1):
        lines.append(f"| {i} | {r.UserName} | {'Yes' if r.IsEmployee else 'No'} | "
                     f"{r.TotalAttempts:,} | {r.FailedAttempts:,} | {r.FailureRate:.2%} |")
    lines.append("")
    chart = plot_failure_rates(rates.head(top_n), rates["FailureRate"].median())
    lines += [f"![Failure rate by username, top {top_n}]({chart.relative_to(ROOT).as_posix()})", ""]
    return lines


def plot_failure_rates(top, median_rate):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    from matplotlib.ticker import PercentFormatter

    CHARTS.mkdir(exist_ok=True)
    path = CHARTS / "username_failure_rates_top15.png"
    top = top.iloc[::-1]   # highest rate at the top
    colors = ["#257de0" if emp else "#f47230" for emp in top["IsEmployee"]]

    fig, ax = plt.subplots(figsize=(8, 6), dpi=150)
    ax.barh(top["UserName"], top["FailureRate"], color=colors, height=0.6)
    ax.axvline(median_rate, color="#666666", linestyle="--", linewidth=1)
    ax.text(median_rate, len(top) - 0.4, f" Median, all usernames ({median_rate:.2%})",
            color="#666666", fontsize=8, va="bottom")
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(PercentFormatter(1.0))
    ax.set_xlabel("Failure rate (failed ÷ total attempts)", color="#666666")
    ax.set_title("Failure rate by username, top 15", color="#191919", loc="left")
    ax.legend(handles=[Patch(color="#257de0", label="Employee"),
                       Patch(color="#f47230", label="Not in employee file")],
              loc="lower right", frameon=False, labelcolor="#666666")
    ax.grid(axis="x", color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color("#c2c2c2")
    ax.tick_params(colors="#666666", length=0)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def employee_names(emp):
    return emp.assign(EmployeeName=emp["FirstName"] + " " + emp["LastName"])


def post_termination_logins(emp, log):
    joined = log.merge(employee_names(emp), on="UserName", how="inner")
    after = joined[(joined["Date"] - joined["EndDate"]).dt.days >= 1]   # null EndDate never qualifies
    out = (after.assign(LoginDate=after["Date"].dt.strftime("%Y-%m-%d"),
                        EndDate=after["EndDate"].dt.strftime("%Y-%m-%d"))
                [["LogEntry", "EmployeeName", "EndDate", "LoginDate", "LoginSuccess"]]
                .sort_values("LogEntry"))
    out.to_csv(ROOT / "post_termination_logins.csv", index=False)
    summary = (after.groupby(["UserName", "EmployeeName"])
                    .agg(EndDate=("EndDate", "first"), First=("Date", "min"), Last=("Date", "max"),
                         Attempts=("LogEntry", "size"),
                         Successful=("LoginSuccess", lambda s: (s == "Success").sum()))
                    .reset_index().sort_values("Attempts", ascending=False))
    lines = ["## Logins after termination (1+ days after EndDate)", "",
             f"- Login attempts after termination: {len(out):,}, by {len(summary)} former employees",
             f"- Of those, successful: {(out['LoginSuccess'] == 'Success').sum():,}",
             "- Full list saved to `post_termination_logins.csv`", "",
             "| UserName | EmployeeName | EndDate | First login after | Last login | Attempts | Successful |",
             "|---|---|---|---|---|---:|---:|"]
    lines += [f"| {r.UserName} | {r.EmployeeName} | {r.EndDate:%Y-%m-%d} | {r.First:%Y-%m-%d} | "
              f"{r.Last:%Y-%m-%d} | {r.Attempts:,} | {r.Successful:,} |" for r in summary.itertuples()]
    lines.append("")
    return lines


def inactive_accounts(emp, log, days=30):
    current = emp[emp["EndDate"].isna()]
    last = log.groupby("UserName")["Date"].max().rename("LastLogin")
    seen = current.merge(last, left_on="UserName", right_index=True, how="inner")
    seen["TimeToLogin"] = (AS_OF - seen["LastLogin"]).dt.days
    stale = seen[seen["TimeToLogin"] >= days].sort_values("TimeToLogin", ascending=False)
    out = stale.assign(LastLoginDate=stale["LastLogin"].dt.strftime("%Y-%m-%d"))[
        ["UserName", "LastLoginDate", "TimeToLogin"]]
    out.to_csv(ROOT / "inactive_accounts.csv", index=False)
    lines = [f"## Inactive accounts ({days}+ days without a login as of {AS_OF:%Y-%m-%d})", "",
             f"- Current employees (blank EndDate): {len(current):,}; "
             f"with at least one login: {len(seen):,}; never in the log (not tested): {len(current) - len(seen):,}",
             f"- Flagged: {len(out)}", "",
             "| UserName | LastLoginDate | TimeToLogin (days) |", "|---|---|---:|"]
    lines += [f"| {r.UserName} | {r.LastLoginDate} | {r.TimeToLogin} |" for r in out.itertuples()]
    lines.append("")
    return lines


def non_employee_logins(emp, log):
    matched = log.merge(emp[["UserName"]], on="UserName", how="left", indicator=True)
    unmatched = matched[matched["_merge"] == "left_only"]
    outcome = unmatched["LoginSuccess"].value_counts()
    by_country = (unmatched[unmatched["LoginSuccess"] == "Failure"]["Country"]
                  .value_counts().rename_axis("Country").reset_index(name="FailedAttempts"))
    by_country.to_csv(ROOT / "non_employee_failures_by_country.csv", index=False)
    names = ", ".join(sorted(unmatched["UserName"].unique()))
    lines = ["## Login attempts by usernames not in the employee file", "",
             f"- Attempts: {len(unmatched):,} (usernames: {names})",
             f"- Succeeded: {outcome.get('Success', 0):,}; Failed: {outcome.get('Failure', 0):,}", "",
             "| Country | Failed attempts |", "|---|---:|"]
    lines += [f"| {r.Country} | {r.FailedAttempts:,} |" for r in by_country.itertuples()]
    lines.append("")
    return lines


def missing_log_entries(log):
    ids = log["LogEntry"].sort_values().to_numpy()
    expected = pd.RangeIndex(ids[0], ids[-1] + 1)
    missing = expected.difference(ids)
    pd.DataFrame({"MissingLogEntry": missing}).to_csv(ROOT / "missing_log_entries.csv", index=False)

    gap_starts = (pd.Series(missing).diff() != 1).sum()
    # date of the last surviving entry before each missing number
    before = log.set_index("LogEntry")["Date"].sort_index()
    prev_dates = before.reindex(missing, method="ffill").dt.strftime("%Y-%m-%d")
    by_date = prev_dates.value_counts().sort_index()

    lines = ["## Missing LogEntry numbers", "",
             f"- LogEntry range: {ids[0]:,} to {ids[-1]:,} "
             f"({len(expected):,} expected, {len(ids):,} present)",
             f"- Missing numbers: {len(missing):,}, in {gap_starts:,} separate gaps",
             "- Full list saved to `missing_log_entries.csv` (sorted ascending)",
             "- Gaps before the first or after the last entry cannot be detected.", "",
             "| Date of the entry before the gap | Missing |", "|---|---:|"]
    lines += [f"| {d} | {n:,} |" for d, n in by_date.items()]
    lines.append("")
    return lines


def holiday_summary(log):
    hol_dates = pd.to_datetime(list(HOLIDAYS.values()))
    daily = log.groupby("Date").size()
    normal = daily[~daily.index.isin(hol_dates)]
    dow_avg = normal.groupby(normal.index.day_name()).mean()

    rows = []
    for name, d in HOLIDAYS.items():
        d = pd.Timestamp(d)
        day = log[log["Date"] == d]
        dow = d.day_name()
        by_user = day["UserName"].value_counts()
        top_user = by_user.index[0] if len(by_user) else None
        top = day[day["UserName"] == top_user]
        rows.append({
            "Holiday": name, "Date": d.strftime("%Y-%m-%d"), "DayOfWeek": dow,
            "LoginAttempts": len(day),
            "Successful": int((day["LoginSuccess"] == "Success").sum()),
            "Failed": int((day["LoginSuccess"] == "Failure").sum()),
            "DistinctUsers": day["UserName"].nunique(),
            "FailureRate": round((day["LoginSuccess"] == "Failure").mean(), 4) if len(day) else None,
            "SameWeekdayAvg": round(dow_avg[dow], 2),
            "PctOfSameWeekdayAvg": round(len(day) / dow_avg[dow] * 100, 2),
            "SaturdayAvg": round(dow_avg["Saturday"], 2),
            "SundayAvg": round(dow_avg["Sunday"], 2),
            "TopUser": top_user,
            "TopUserAttempts": len(top),
            "TopUserFailed": int((top["LoginSuccess"] == "Failure").sum()),
            "TopUserTopCountry": top["Country"].mode().iat[0] if len(top) else None,
            "AttemptsExcludingTopUser": len(day) - len(top),
        })
    table = pd.DataFrame(rows)
    table.to_csv(ROOT / "holiday_summary.csv", index=False)

    lines = ["## Holidays (company closed)", "",
             "- Expectation: a closed day should look like a weekend, far below a normal weekday. "
             f"Non-holiday averages: Monday {dow_avg['Monday']:,.0f}, Thursday {dow_avg['Thursday']:,.0f}, "
             f"Saturday {dow_avg['Saturday']:,.0f}, Sunday {dow_avg['Sunday']:,.0f} attempts.", "",
             "| Holiday | Date | Day | Attempts | % of same-weekday avg | Distinct users | Failure rate | Top user (attempts) |",
             "|---|---|---|---:|---:|---:|---:|---|"]
    for r in table.itertuples():
        lines.append(f"| {r.Holiday} | {r.Date} | {r.DayOfWeek} | {r.LoginAttempts:,} | "
                     f"{r.PctOfSameWeekdayAvg:.2f}% | {r.DistinctUsers} | {r.FailureRate:.2%} | "
                     f"{r.TopUser} ({r.TopUserAttempts:,}) |")
    lines += ["", "- Full comparison saved to `holiday_summary.csv`", ""]
    for r in table.itertuples():
        if r.TopUserAttempts > r.AttemptsExcludingTopUser:
            lines.append(f"- {r.Holiday}: {r.TopUser} made {r.TopUserAttempts:,} of {r.LoginAttempts:,} attempts "
                         f"({r.TopUserFailed:,} failed), mostly from {r.TopUserTopCountry}. "
                         f"Excluding them: {r.AttemptsExcludingTopUser:,} attempts.")
    lines.append("")
    chart = plot_holidays(table)
    lines += [f"![Holiday login attempts vs. baselines]({chart.relative_to(ROOT).as_posix()})", ""]
    return lines


def plot_holidays(table):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.ticker import FuncFormatter

    CHARTS.mkdir(exist_ok=True)
    path = CHARTS / "holiday_logins_vs_baseline.png"
    x = np.arange(len(table))
    w = 0.26
    series = [("Actual (holiday)", table["LoginAttempts"], "#257de0"),
              ("Same-weekday average (normal working day)", table["SameWeekdayAvg"], "#f47230"),
              ("Sunday average (closed day)", table["SundayAvg"], "#00b894")]

    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    for i, (label, vals, color) in enumerate(series):
        ax.bar(x + (i - 1) * w, vals, w * 0.92, color=color, label=label)
    for xi, r in zip(x, table.itertuples()):
        ax.text(xi - w, r.LoginAttempts, f"{r.LoginAttempts:,}", ha="center", va="bottom",
                fontsize=8, color="#191919")
        if r.TopUserAttempts > r.AttemptsExcludingTopUser:
            ax.text(xi - w, r.LoginAttempts * 0.5, f"{r.TopUserAttempts:,} by\n{r.TopUser}",
                    ha="center", va="center", fontsize=7, color="#ffffff", rotation=90)

    ax.set_xticks(x, [f"{r.Holiday}\n{r.Date} ({r.DayOfWeek[:3]})" for r in table.itertuples()])
    ax.set_ylabel("Login attempts", color="#666666")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title("Holiday login attempts vs. normal and closed-day baselines",
                 color="#191919", loc="left")
    ax.legend(frameon=False, labelcolor="#666666", fontsize=8, loc="upper right")
    ax.set_ylim(0, max(table["LoginAttempts"].max(), table["SameWeekdayAvg"].max()) * 1.18)
    ax.grid(axis="y", color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c2c2c2")
    ax.tick_params(colors="#666666", length=0)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def haversine_miles(lat1, lon1, lat2, lon2):
    import numpy as np
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (np.sin((lat2 - lat1) / 2) ** 2
         + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS_MI * np.arcsin(np.sqrt(a))


def us_login_pairs(log):
    us = log[log["Country"] == "United States"].copy()
    us["Timestamp"] = pd.to_datetime(us["Date"].dt.strftime("%Y-%m-%d") + " " + us["LoginTime"])
    us = us.sort_values(["UserName", "Timestamp", "LogEntry"])
    prev = us.groupby("UserName")[["LogEntry", "Timestamp", "IPAddress", "State",
                                   "Latitude", "Longitude"]].shift()
    pairs = us.join(prev.add_prefix("Prev")).dropna(subset=["PrevLogEntry"])
    pairs["DistanceMiles"] = haversine_miles(pairs["PrevLatitude"], pairs["PrevLongitude"],
                                             pairs["Latitude"], pairs["Longitude"])
    pairs["HoursBetween"] = (pairs["Timestamp"] - pairs["PrevTimestamp"]).dt.total_seconds() / 3600
    pairs["ImpliedMph"] = pairs["DistanceMiles"] / pairs["HoursBetween"].where(pairs["HoursBetween"] > 0)
    pairs["SameDay"] = pairs["Timestamp"].dt.date == pairs["PrevTimestamp"].dt.date
    lat0, lon0 = PLACEHOLDER_COORDS
    pairs["PlaceholderCoords"] = (((pairs["Latitude"] == lat0) & (pairs["Longitude"] == lon0)) |
                                  ((pairs["PrevLatitude"] == lat0) & (pairs["PrevLongitude"] == lon0)))
    return pairs


def distance_flags(log):
    pairs = us_login_pairs(log)
    moved = pairs[pairs["DistanceMiles"] > FLAG_MIN_MILES]
    flagged = moved[moved["ImpliedMph"] > FLAG_MIN_MPH]

    out = pd.DataFrame({
        "UserName": flagged["UserName"],
        "PrevLogEntry": flagged["PrevLogEntry"].astype(int),
        "PrevDate": flagged["PrevTimestamp"].dt.strftime("%Y-%m-%d"),
        "PrevTime": flagged["PrevTimestamp"].dt.strftime("%H:%M:%S"),
        "PrevIP": flagged["PrevIPAddress"], "PrevState": flagged["PrevState"],
        "PrevLat": flagged["PrevLatitude"], "PrevLon": flagged["PrevLongitude"],
        "LogEntry": flagged["LogEntry"],
        "Date": flagged["Timestamp"].dt.strftime("%Y-%m-%d"),
        "Time": flagged["Timestamp"].dt.strftime("%H:%M:%S"),
        "IP": flagged["IPAddress"], "State": flagged["State"],
        "Lat": flagged["Latitude"], "Lon": flagged["Longitude"],
        "LoginSuccess": flagged["LoginSuccess"],
        "DistanceMiles": flagged["DistanceMiles"].round(1),
        "HoursBetween": flagged["HoursBetween"].round(2),
        "ImpliedMph": flagged["ImpliedMph"].round(1),
        "SameDay": flagged["SameDay"],
        "PlaceholderCoords": flagged["PlaceholderCoords"],
    })
    out.to_csv(ROOT / "distance_flags.csv", index=False)

    same_day_moves = (pairs["SameDay"] & (pairs["DistanceMiles"] > 0)).sum()
    lines = ["## Travel distance between consecutive U.S. logins", "",
             f"- Expectation: one person cannot cover the distance between two consecutive logins faster "
             f"than they could travel. Flag a pair when the distance is over {FLAG_MIN_MILES} miles "
             f"(above location-data noise) AND the implied speed is over {FLAG_MIN_MPH} mph "
             "(faster than continuous highway driving).",
             "- Distance: haversine great-circle miles between the two logins' coordinates "
             f"(Earth radius {EARTH_RADIUS_MI} mi). State labels are not used.",
             f"- U.S. consecutive pairs examined: {len(pairs):,}",
             f"- **Pairs flagged: {len(out):,}** ({out['UserName'].nunique()} users); "
             f"**same day: {out['SameDay'].sum():,}**",
             f"- Same-day pairs where the location changed at all: {same_day_moves:,}",
             f"- Fastest implied speed in any pair: {pairs['ImpliedMph'].max():,.1f} mph",
             "- Flags saved to `distance_flags.csv`", "",
             "Sensitivity of the count to the speed threshold (distance > "
             f"{FLAG_MIN_MILES} mi):", "",
             "| Speed threshold | Pairs | Users | Same day |", "|---:|---:|---:|---:|"]
    for mph in (60, 70, 100, 500):
        f = moved[moved["ImpliedMph"] > mph]
        lines.append(f"| > {mph} mph | {len(f):,} | {f['UserName'].nunique()} | {f['SameDay'].sum():,} |")
    lines += ["", "| UserName | Flagged pairs | Median miles | Median hours | Max mph |",
              "|---|---:|---:|---:|---:|"]
    for u, g in out.groupby("UserName"):
        lines.append(f"| {u} | {len(g)} | {g['DistanceMiles'].median():,.1f} | "
                     f"{g['HoursBetween'].median():.2f} | {g['ImpliedMph'].max():.1f} |")
    chart = plot_distance_flags(moved, flagged)
    lines += ["", f"![Distance vs. time between consecutive U.S. logins]({chart.relative_to(ROOT).as_posix()})"]
    lat0, lon0 = PLACEHOLDER_COORDS
    ph = log[(log["Latitude"] == lat0) & (log["Longitude"] == lon0)]
    lines += ["", f"- Data note: {len(ph):,} attempts by {ph['UserName'].nunique()} users sit at "
              f"({lat0}, {lon0}), a generic U.S. geolocation default, so large jumps to or from it "
              "reflect imprecise location data rather than travel.", ""]
    return lines


def plot_distance_flags(moved, flagged):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from matplotlib.ticker import FuncFormatter

    CHARTS.mkdir(exist_ok=True)
    path = CHARTS / "distance_flags_time_vs_distance.png"
    others = moved.drop(flagged.index)
    x_max = moved["HoursBetween"].max() * 1.05
    y_max = moved["DistanceMiles"].max() * 1.12

    fig, ax = plt.subplots(figsize=(9, 5.5), dpi=150)
    ax.scatter(others["HoursBetween"], others["DistanceMiles"], s=10, color="#c2c2c2",
               label=f"Not flagged, moved > {FLAG_MIN_MILES} mi ({len(others):,})", zorder=2)
    users = ", ".join(sorted(flagged["UserName"].unique()))
    ax.scatter(flagged["HoursBetween"], flagged["DistanceMiles"], s=36, color="#257de0",
               edgecolor="#ffffff", linewidth=1, label=f"Flagged ({len(flagged)}): {users}", zorder=3)

    hrs = np.linspace(0, x_max, 100)
    ax.plot(hrs, FLAG_MIN_MPH * hrs, color="#666666", linestyle="--", linewidth=1, zorder=1)
    x_lab = y_max / FLAG_MIN_MPH * 0.92
    ax.text(x_lab, FLAG_MIN_MPH * x_lab, f"  {FLAG_MIN_MPH} mph", color="#666666",
            fontsize=8, va="bottom")
    ax.axhline(FLAG_MIN_MILES, color="#666666", linestyle=":", linewidth=1, zorder=1)
    ax.text(x_max, FLAG_MIN_MILES, f"{FLAG_MIN_MILES} mi ", color="#666666", fontsize=8,
            ha="right", va="bottom")

    ax.set_xlim(0, x_max)
    ax.set_ylim(0, y_max)
    ax.set_xlabel("Hours since previous login", color="#666666")
    ax.set_ylabel("Distance from previous login (miles)", color="#666666")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title("Distance vs. time between consecutive U.S. logins "
                 f"(flag: > {FLAG_MIN_MILES} mi and > {FLAG_MIN_MPH} mph)",
                 color="#191919", loc="left", fontsize=11)
    ax.legend(frameon=False, labelcolor="#666666", fontsize=8, loc="center right")
    ax.grid(color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#c2c2c2")
    ax.tick_params(colors="#666666", length=0)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def time_of_day(log):
    hours = log["LoginTime"].str[:2].astype(int)
    hourly = hours.value_counts().reindex(range(24), fill_value=0)

    early = log[hours < EARLY_HOUR]
    early_days = early[["UserName", "Date"]].drop_duplicates()
    burst = log.merge(early_days, on=["UserName", "Date"], how="inner")
    burst_hourly = (burst["LoginTime"].str[:2].astype(int)
                    .value_counts().reindex(range(24), fill_value=0))

    # each user's late-evening share, overall and month by month
    staff = log.assign(Late=hours >= LATE_HOUR, Month=log["Date"].dt.to_period("M"),
                       Failed=log["LoginSuccess"].eq("Failure"))
    monthly = staff.groupby(["UserName", "Month"])["Late"].mean().groupby("UserName")
    per_user = staff.groupby("UserName").agg(Attempts=("Late", "size"), LateShare=("Late", "mean"),
                                             FailureRate=("Failed", "mean"),
                                             States=("State", "nunique"), IPs=("IPAddress", "nunique"))
    per_user["MonthlyMin"] = monthly.min()
    per_user["MonthlyMax"] = monthly.max()
    per_user = per_user[per_user["Attempts"] >= 100].sort_values("LateShare", ascending=False)
    median_late = per_user["LateShare"].median()

    lines = ["## Time of day (Part 7: own exploration)", "",
             f"- Off-hours rule: attempts before {EARLY_HOUR:02d}:00. Late-evening rule: attempts from "
             f"{LATE_HOUR:02d}:00 on.",
             f"- Attempts between 00:00 and 03:59: {int(hourly[:4].sum()):,}",
             f"- Attempts before {EARLY_HOUR:02d}:00: {len(early):,}, by {early['UserName'].nunique()} "
             f"user(s); successful: {(early['LoginSuccess'] == 'Success').sum():,}", ""]
    if len(early):
        lines += ["| UserName | Date | Attempts before 05:00 | First | Last | Countries | Successful |",
                  "|---|---|---:|---|---|---|---:|"]
        for (u, d), g in early.groupby(["UserName", "Date"]):
            lines.append(f"| {u} | {d:%Y-%m-%d} | {len(g):,} | {g['LoginTime'].min()} | "
                         f"{g['LoginTime'].max()} | {', '.join(sorted(g['Country'].unique()))} | "
                         f"{(g['LoginSuccess'] == 'Success').sum():,} |")
        lines.append("")
    lines += [f"- Late-evening share per user (users with 100+ attempts): median {median_late:.2%}. "
              "Top five, with their lowest and highest monthly share (a steady share points to a "
              "regular schedule rather than a change in behavior):", "",
              "| UserName | Attempts | Late share | Monthly low | Monthly high | Failure rate | States | IPs |",
              "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in per_user.head(5).itertuples():
        lines.append(f"| {r.Index} | {r.Attempts:,} | {r.LateShare:.2%} | {r.MonthlyMin:.2%} | "
                     f"{r.MonthlyMax:.2%} | {r.FailureRate:.2%} | {r.States} | {r.IPs} |")
    lines += ["", "| Hour | Attempts |", "|---:|---:|"]
    lines += [f"| {h:02d}:00 | {n:,} |" for h, n in hourly.items()]
    chart = plot_time_of_day(hourly, burst_hourly, early_days)
    lines += ["", f"![Login attempts by hour of day]({chart.relative_to(ROOT).as_posix()})", ""]
    return lines


def plot_time_of_day(hourly, burst_hourly, early_days):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    CHARTS.mkdir(exist_ok=True)
    path = CHARTS / "logins_by_hour_of_day.png"
    rest = hourly - burst_hourly
    who = ", ".join(f"{r.UserName} {r.Date:%Y-%m-%d}" for r in early_days.itertuples())

    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=150)
    ax.bar(hourly.index, rest.values, width=0.7, color="#257de0", label="All other attempts")
    ax.bar(hourly.index, burst_hourly.values, width=0.7, bottom=rest.values, color="#f47230",
           edgecolor="#ffffff", linewidth=0.5,
           label=f"User-days with attempts before {EARLY_HOUR:02d}:00\n({who})")
    early_total = int(hourly[:EARLY_HOUR].sum())
    if early_total:
        h = int(hourly[:EARLY_HOUR].idxmax())
        ax.annotate(f"{early_total:,} attempts before {EARLY_HOUR:02d}:00,\nall from {who}",
                    xy=(h, hourly[h]), xytext=(-0.4, hourly.max() * 0.42),
                    fontsize=8, color="#191919",
                    arrowprops=dict(arrowstyle="-", color="#666666", linewidth=0.8))
    ax.set_xticks(range(0, 24, 2), [f"{h:02d}:00" for h in range(0, 24, 2)])
    ax.set_xlim(-0.6, 23.6)
    ax.set_ylabel("Login attempts", color="#666666")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title("Login attempts by hour of day", color="#191919", loc="left")
    ax.legend(frameon=False, labelcolor="#666666", fontsize=8, loc="upper left")
    ax.grid(axis="y", color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c2c2c2")
    ax.tick_params(colors="#666666", length=0)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


def main():
    emp, log = load_employees(), load_log()
    out = ["# FACTS", "", f"**ACC {COURSE}, {NETID}**", "",
           "_Generated by bot.py. Do not edit by hand._", ""]
    out += data_profile(emp, log)
    out += data_quality(emp)
    out += overall_stats(log)
    out += logins_by_day_of_week(log)
    out += avg_attempts_per_active_day(emp, log)
    out += employee_login_counts(emp, log)
    out += username_failure_rates(emp, log)
    out += post_termination_logins(emp, log)
    out += inactive_accounts(emp, log)
    out += non_employee_logins(emp, log)
    out += missing_log_entries(log)
    out += holiday_summary(log)
    out += distance_flags(log)
    out += time_of_day(log)
    FACTS.write_text("\n".join(out))
    print(f"Wrote {FACTS.name}")


if __name__ == "__main__":
    main()
