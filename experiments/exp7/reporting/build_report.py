#!/usr/bin/env python3
"""Build the standalone Exp7 report from the validated AutoTest2D records."""

import argparse
import collections
from datetime import datetime
from html import escape
import json
import math
from pathlib import Path
import statistics
from zoneinfo import ZoneInfo


EXPERIMENT = Path(__file__).resolve().parents[1]
STAGES = {
    "calibration": "Calibration",
    "fresh": "Exact current observations",
    "interaction": "Hearing and view interactions",
    "stale": "Visual gaps",
    "extended": "Mechanism checks",
}
SIDES = ("l", "r")
NORMAL_95 = 1.959964
FIELDS = {
    "self-pos": "self position",
    "self-vel": "self velocity",
    "self-angle": "self orientation",
    "player-pos": "player position",
    "player-vel": "player velocity",
    "player-body": "player body angle",
    "ball-pos": "ball position",
    "ball-vel": "ball velocity",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def statistics_for(scores):
    """Scores are tuples with the first team as the numerator team."""
    n = len(scores)
    wins = sum(a > b for a, b in scores)
    draws = sum(a == b for a, b in scores)
    losses = n - wins - draws
    goals = [sum(row[i] for row in scores) for i in (0, 1)]
    return {
        "n": n,
        "wdl": [wins, draws, losses],
        "goals": goals,
        "avg": [value / n for value in goals] if n else [None, None],
        "expected": wins / (wins + losses) if wins + losses else None,
        "half_draw": (wins + .5 * draws) / n if n else None,
    }


def paired_interval(values):
    if len(values) < 2:
        return None
    mean = statistics.mean(values)
    half = NORMAL_95 * statistics.stdev(values) / math.sqrt(len(values))
    return [mean - half, mean + half]


def summarize_games(games, symmetric):
    by_side = {s: [] for s in SIDES}
    treatment = []
    pairs = collections.defaultdict(list)
    for pair, side, seed, order, left, right in games:
        by_side[side].append((left, right))
        a, b = (left, right) if side == "l" else (right, left)
        treatment.append((a, b))
        pairs[pair].append((seed, order, a - b, 1. if a > b else .5 if a == b else 0.))
    complete_pairs = [rows for rows in pairs.values() if len(rows) == 2]
    if not symmetric and any(a[:2] != b[:2] for a, b in complete_pairs):
        raise ValueError("Side-swapped games have different seeds")
    pooled = statistics_for(treatment)
    pooled["goal_margin"] = (pooled["goals"][0] - pooled["goals"][1]) / pooled["n"] if pooled["n"] else None
    pooled["goal_ci"] = paired_interval([statistics.mean(row[2] for row in p) for p in complete_pairs])
    pooled["win_ci"] = paired_interval([statistics.mean(row[3] for row in p) for p in complete_pairs])
    pooled["pairs"] = len(complete_pairs)
    return pooled, {side: statistics_for(by_side[side]) for side in SIDES}


def check_summary(group, pooled, planned, archived):
    if archived is None:
        return
    values = {
        "complete": pooled["n"] == planned,
        "expected": planned,
        "games": pooled["n"],
        "paired_seeds": pooled["pairs"],
        "goals": pooled["goals"],
        "treatment_wdl": pooled["wdl"],
    }
    if any(archived[key] != val for key, val in values.items()):
        raise ValueError(f"Game records and archived summary disagree for {group}")
    for actual, saved in (
        (pooled["goal_margin"], archived["goal_margin"]),
        (pooled["half_draw"], archived["win_equivalent"]),
        (pooled["goal_ci"], archived["goal_margin_ci95"]),
        (pooled["win_ci"], archived["win_equivalent_ci95"]),
    ):
        a = actual if isinstance(actual, list) else [actual]
        b = saved if isinstance(saved, list) else [saved]
        if len(a) != len(b) or any(
            (x != y if x is None or y is None else not math.isclose(x,y,abs_tol=1e-12))
            for x,y in zip(a,b)
        ):
            raise ValueError(f"Recomputed statistics disagree for {group}")


VIEW_NAMES = {
    "adaptive": "Adaptive view",
    "adaptive-every": "Adaptive view every cycle",
    "wide": "360° view",
    "wide-every": "360° view every cycle",
}


def field_names(keys, scope):
    objects = collections.defaultdict(list)
    for key in keys:
        kind, _ = key.split("-", 1)
        objects[kind].append(FIELDS[key].removeprefix(kind + " "))
    parts = []
    for kind, names in objects.items():
        subject = kind
        if kind == "player":
            subject = {"teammates": "teammate", "opponents": "opponent"}.get(scope, kind)
        if len(names) == (2 if kind == "ball" else 3):
            parts.append(subject + " state")
        else:
            parts.append(subject + " " + " + ".join(names))
    return " and ".join(parts)


def comparison(cell):
    test, baseline = cell["treatment"], cell["control"]
    shared = []
    for key, value in (("noise", test["noise"].capitalize() + " noise"),
                       ("view", VIEW_NAMES[test["view"]]),
                       ("hear", "Hearing on" if test["hear"] else "Hearing off")):
        if test[key] == baseline[key]:
            shared.append(value)
    if cell["keep_uniforms"]:
        shared.append("Persistent uniform numbers")
    if test == baseline:
        return dict(title="Identical settings", names=["Left side", "Right side"],
                    shared=shared, mirror=True)

    names = []
    for side, other in ((test, baseline), (baseline, test)):
        changes = []
        if side["noise"] != other["noise"]:
            changes.append(side["noise"].capitalize())
        if side["view"] != other["view"]:
            changes.append(VIEW_NAMES[side["view"]])
        if side["hear"] != other["hear"]:
            changes.append("Hearing on" if side["hear"] else "Hearing off")
        for key, prefix, suffix in (
            ("fresh", "Exact ", " on current sightings"),
            ("stale", "Exact ", " during sighting gaps"),
            ("missing", "Fill missing ", ""),
        ):
            if side[key] and (side[key] != other[key] or side["scope"] != other["scope"]
                              or (key == "stale" and side["age"] != other["age"])):
                if key == "fresh" and all(field.startswith("self-") for field in side[key]):
                    suffix = ""
                change = prefix + field_names(side[key], side["scope"]) + suffix
                if key == "stale" and side["age"] != other["age"]:
                    change += {"preserve": " (keep age)", "half": " (halve age)",
                               "zero": " (set age to zero)"}[side["age"]]
                changes.append(change)
        names.append(" · ".join(changes) or "Standard estimates")
    return dict(title=" vs ".join(names), names=names, shared=shared, mirror=False)


def conclusion(group):
    pooled = group["pooled"]
    n = pooled["n"]
    if n < group["planned"]:
        return f"{n} of {group['planned']} games are available. This group's result is provisional."
    if group["status"] == "pending_audit":
        return "All game records are present. The run has yet to write the completed group audit."
    if group["unexercised"]:
        fields = ", ".join(group["unexercised"])
        return f"Enabled measurements had no recorded applications or deliveries ({fields}). Interpret the score with that coverage in mind."
    ci = pooled["win_ci"]
    if group["treatment"] == group["control"]:
        return "Both teams use identical settings. These matches show how the left and right sides scored under those shared settings."
    test, baseline = group["comparison"]["names"]
    direction = f"favored {test}" if ci[0] > .5 else f"favored {baseline}" if ci[1] < .5 else None
    goals = pooled["goal_ci"]
    gd = f"favored {test}" if goals[0] > 0 else f"favored {baseline}" if goals[1] < 0 else None
    if direction and gd == direction:
        return f"Both the win rate and the mean goal margin {direction} in this group."
    if direction and gd:
        return f"The win rate {direction}, while the mean goal margin {gd}."
    if direction:
        return f"The win rate {direction}. The goal margin interval includes zero."
    if gd:
        return f"The mean goal margin {gd}. The win-rate interval includes 50%."
    return "The win-rate interval includes 50% and the goal-margin interval includes zero. This run leaves the size and direction of a match effect uncertain."


def gather(suites):
    groups = []
    pending = []
    seen = set()
    for suite_path in suites:
        plan = read_json(suite_path/"suite.json")
        count = plan["pairs"]*2
        # Freeze the file lists at the beginning of this suite's snapshot.
        summaries = read_json(suite_path/"summary.json") if (suite_path/"summary.json").is_file() else {}
        filenames = {c["name"]: sorted((suite_path/"groups"/c["name"]/"games").glob("*.json"))
                     for c in plan["cells"]}
        for cell in plan["cells"]:
            name = cell["name"]
            if name in seen:
                raise ValueError(f"Duplicate group in source suites: {name}")
            seen.add(name)
            files = filenames[name]
            if not files:
                pending.append({"name":name,"stage":cell["stage"],"planned":count})
                continue
            games = []
            for path in files:
                raw = read_json(path)
                side, pair = raw["treatment_side"], raw["pair"]
                left, right = raw["score"]
                key = f"{pair:04d}-{side}"
                if (not 1<=pair<=plan["pairs"] or side not in SIDES or path.stem!=key
                        or raw["key"]!=key or min(left,right)<0 or len(raw["observers"])!=22):
                    raise ValueError(f"Invalid validated game record: {path}")
                games.append([pair,side,raw["seed"],raw["order_seed"],left,right])
            if len(games)>count:
                raise ValueError(f"Too many game records for {name}")
            stats, legs = summarize_games(games,cell["treatment"]==cell["control"])
            summary = summaries.get(name)
            check_summary(name,stats,count,summary)
            status = ("complete" if summary and summary["complete"] else
                      "pending_audit" if len(games)==count else "partial")
            group = dict(**cell, suite=suite_path.name, planned=count, status=status,
                         pooled=stats, legs=legs,
                         unexercised=summary.get("unexercised",[]) if summary else [],
                         comparison=comparison(cell))
            group["conclusion"] = conclusion(group)
            groups.append(group)
    return groups,pending


def takeaways(groups, family_size):
    """Show evidence for lessons whose source groups finished and passed audit."""
    by_name = {g["name"]: g for g in groups if g["status"] == "complete" and not g["unexercised"]}
    # A Bonferroni check over all groups in the configured report. This does
    # not assume independent groups, which reuse simulator seeds.
    width_factor = statistics.NormalDist().inv_cdf(1 - .05/(2*family_size)) / NORMAL_95

    def pct(value):
        return f"{100*value:.1f}%"

    def band(keys, metric="half_draw"):
        values = [by_name[key]["pooled"][metric] for key in keys]
        lo, hi = pct(min(values)), pct(max(values))
        return lo if lo == hi else f"{lo}–{hi}"

    def evidence(keys):
        rows = []
        for key in keys:
            group = by_name[key]
            comp, score = group["comparison"], group["pooled"]
            name = escape(" · ".join([comp["title"], *comp["shared"]]))
            low, high = score["win_ci"]
            rate = score["half_draw"]
            adjusted_low = rate + (low - rate)*width_factor
            adjusted_high = rate + (high - rate)*width_factor
            check = ("Above 50%" if adjusted_low > .5 else
                     "Below 50%" if adjusted_high < .5 else "Unclear")
            expected = pct(score["expected"]) if score["expected"] is not None else "—"
            rows.append(
                f'<tr><th scope="row"><a href="#group-{escape(key)}">{name}</a></th>'
                f'<td><strong>{pct(rate)}</strong><small>{pct(low)} to {pct(high)}</small></td>'
                f'<td>{expected}</td><td>{score["goal_margin"]:+.2f}</td>'
                f'<td>{check}</td></tr>'
            )
        return ('<details class="lesson-evidence"><summary>Results and confidence ranges</summary>'
                '<div class="scroll"><table><thead><tr><th scope="col">Comparison</th>'
                '<th scope="col">Win rate and 95% range</th><th scope="col">Expected win rate</th>'
                '<th scope="col">Goal difference per game</th><th scope="col">Stricter check</th>'
                f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>')

    sections = {}
    def add(section, title, confidence, keys, message):
        if all(key in by_name for key in keys):
            sections.setdefault(section, []).append(
                f'<li><h4>{title}</h4><span class="lesson-rating {confidence.lower()}">{confidence}</span>'
                f'<p>{message()}</p>{evidence(keys)}</li>'
            )

    sight, gaps, fresh = "Vision, hearing and noise", "When information is missing", "When objects are seen"

    wide_on = ("wide-vs-adaptive-q-hear", "wide-vs-adaptive-g-hear")
    wide_off = ("wide-vs-adaptive-q-quiet", "wide-vs-adaptive-g-quiet")
    width_only = ("wide-every-vs-adaptive-every-q", "wide-every-vs-adaptive-every-g")
    cadence_only = ("adaptive-every-vs-adaptive-q", "adaptive-every-vs-adaptive-g")
    add(sight, "Seeing more of the field helped most", "Strong",
        wide_on + wide_off + width_only + cadence_only,
        lambda: "Real 360° vision every cycle beat normal adaptive vision in both noise modes. "
        f"The win rate was {band(wide_on)} with hearing and {band(wide_off)} without it "
        "(about 73% and 87% when draws are left out). Widening the view helped even at the same "
        "update speed. Faster updates alone gave no clear gain with an adaptive view.")

    hear_adaptive = ("hear-vs-quiet-q-a", "hear-vs-quiet-g-a")
    hear_wide = ("hear-vs-quiet-q-f", "hear-vs-quiet-g-f")
    add(sight, "Teammate messages helped most with limited vision", "Strong",
        hear_adaptive + hear_wide,
        lambda: f"Turning on hearing reached {band(hear_adaptive)} with adaptive view and "
        f"{band(hear_wide)} with 360° vision. The tests compare hearing on and off. "
        "Whether a learned predictor can replace those messages is still open.")

    noise_wide = ("gaussian-vs-quantized-f-hear", "gaussian-vs-quantized-f-quiet")
    noise_adaptive = ("gaussian-vs-quantized-a-hear", "gaussian-vs-quantized-a-quiet")
    add(sight, "Gaussian looked better with 360° vision", "Tentative",
        noise_wide + noise_adaptive,
        lambda: f"Gaussian reached {band(noise_wide)} with full view, with similar scores with "
        "hearing on and off. With adaptive view it reached "
        f"{band(noise_adaptive[:1])} with hearing and {band(noise_adaptive[1:])} without it. "
        "This tests each sensor with its matching librcsc localizer. A prediction model was never compared.")

    gap_ball_both = ("stale-ball-all-q-hear", "stale-ball-all-g-hear")
    gap_ball_vel = ("stale-ball-vel-q-hear", "stale-ball-vel-g-hear")
    gap_ball_pos = ("stale-ball-pos-q-hear", "stale-ball-pos-g-hear")
    add(gaps, "Start with ball velocity when the ball is out of sight", "Strong",
        gap_ball_both + gap_ball_vel + gap_ball_pos,
        lambda: f"With hearing on, exact position and velocity reached {band(gap_ball_both)}. "
        f"Velocity alone reached {band(gap_ball_vel)}. Position alone reached {band(gap_ball_pos)}. "
        "We have a clear reason to work on velocity and little evidence that adding position improves on velocity alone.")

    gap_players_on = ("stale-player-pos-q-hear", "stale-player-pos-g-hear")
    gap_players_off = ("stale-player-pos-q-quiet", "stale-player-pos-g-quiet")
    gap_players_all = ("stale-player-all-q-hear", "stale-player-all-g-hear")
    gap_players_age = ("stale-player-pos-age-half-q", "stale-player-pos-age-zero-q",
                       "stale-player-pos-age-half-g", "stale-player-pos-age-zero-g")
    add(gaps, "Replacing unseen-player positions hurt the current team", "Strong",
        gap_players_on + gap_players_off + gap_players_all + gap_players_age,
        lambda: f"Exact position for already identified tracks reached {band(gap_players_on)} with hearing "
        f"and {band(gap_players_off)} without it. Giving exact velocity and body angle with that position "
        "still lost with hearing on. Halving the position age or setting it to zero also left the team below 50%. "
        "Use this as a reason to check how the planner handles predicted tracks before applying them broadly.")

    gap_joint_on = ("stale-player-and-ball-q-hear", "stale-player-and-ball-g-hear")
    gap_joint_off = ("stale-player-and-ball-q-quiet", "stale-player-and-ball-g-quiet")
    add(gaps, "Correcting unseen ball and players together helped with hearing off", "Strong",
        gap_joint_off + gap_joint_on,
        lambda: f"The combined change reached {band(gap_joint_off)} with hearing off and "
        f"{band(gap_joint_on)} with hearing on. The hearing-off test changed both ball and player state. "
        "A ball-only test with hearing off would tell us how much came from the ball.")

    missing_all = ("missing-all-q", "missing-all-g")
    missing_ball = ("missing-ball-vel-q", "missing-ball-vel-g")
    add(gaps, "Fill in missing motion on objects that are already visible", "Strong",
        missing_all + missing_ball,
        lambda: f"Filling in missing player velocity, player body angle and ball velocity reached {band(missing_all)}. "
        "Ball velocity on its own improved goal difference, with an uncertain win-rate effect. "
        "The server kept uniform numbers visible in these games, so check the benefit again with normal identity fading.")

    self_pos = tuple(f"fresh-self-pos-{noise}-{view}-{hear}"
                     for noise in ("q", "g") for view in ("a", "f") for hear in ("hear", "quiet"))
    self_all = ("fresh-self-all-q-a-hear", "fresh-self-all-g-a-hear",
                "fresh-self-all-q-a-quiet", "fresh-self-all-g-a-quiet")
    add(fresh, "Self position alone gave no clear match benefit", "Unclear", self_pos + self_all,
        lambda: "All eight position-only win-rate ranges include 50%. "
        f"With adaptive view and hearing, correcting self position, velocity and direction together reached "
        f"{band(self_all[:2])}. That is worth testing again. The gain was uncertain, and Gaussian did not "
        "show a dependable advantage over quantized for self position alone.")

    player_example = ("fresh-player-pos-q-a-hear", "fresh-player-vel-q-a-hear",
                      "fresh-player-body-q-a-hear", "fresh-player-all-q-a-hear")
    player_other = ("fresh-player-all-g-a-hear", "fresh-player-pos-q-f-hear", "fresh-player-pos-g-f-hear",
                    "fresh-player-pos-q-f-quiet", "fresh-player-pos-g-f-quiet",
                    "fresh-player-pos-teammates-q", "fresh-player-pos-opponents-q",
                    "fresh-player-pos-teammates-g", "fresh-player-pos-opponents-g")

    def player_message():
        pos, vel, body, all_fields = (pct(by_name[k]["pooled"]["expected"]) for k in player_example)
        return (f"In the quantized adaptive test with hearing, the percentages with draws excluded were "
                f"{pos} for position, {vel} for velocity, {body} for body angle and {all_fields} for all three. "
                "All four win-rate ranges include 50%. These games leave both the individual gains and any "
                "loss from combining fields uncertain. The planner uses the fields together, so their effects "
                "can overlap. Fresh player-only tests also gave no dependable win gain in Gaussian or when "
                "we corrected only teammates or only opponents.")

    add(fresh, "Fresh player fields alone gave no dependable win gain", "Unclear",
        player_example + player_other, player_message)

    ball_gaussian_pos = ("fresh-ball-pos-g-a-hear", "fresh-ball-pos-g-a-quiet")
    ball_gaussian_both = ("fresh-ball-all-g-a-hear", "fresh-ball-all-g-a-quiet")
    ball_gaussian_vel = ("fresh-ball-vel-g-a-hear", "fresh-ball-vel-g-a-quiet")
    ball_wide_quantized = ("fresh-ball-all-q-f-hear", "fresh-ball-all-q-f-quiet")
    ball_wide_gaussian = ("fresh-ball-all-g-f-hear", "fresh-ball-all-g-f-quiet")
    add(fresh, "Exact fresh ball position alone hurt with adaptive Gaussian vision", "Strong",
        ball_gaussian_pos + ball_gaussian_both + ball_gaussian_vel + ball_wide_quantized + ball_wide_gaussian,
        lambda: f"Giving exact ball position with an adaptive Gaussian view reached {band(ball_gaussian_pos)} "
        f"with and without hearing. Giving both ball fields still reached only {band(ball_gaussian_both)}. "
        f"Under quantized 360° vision, giving both ball fields reached {band(ball_wide_quantized)}. "
        "The useful correction depends on what the team can see and how it uses the ball state.")

    all_wide = tuple(f"fresh-all-fields-{noise}-f-{hear}"
                     for noise in ("q", "g") for hear in ("hear", "quiet"))
    all_adaptive = tuple(f"fresh-all-fields-{noise}-a-{hear}"
                         for noise in ("q", "g") for hear in ("hear", "quiet"))
    add(fresh, "Correcting self, players and ball together worked with 360° vision", "Strong",
        all_wide + all_adaptive,
        lambda: f"Exact current fields reached {band(all_wide)} with 360° vision in both noise modes. "
        f"With adaptive view the rates were {band(all_adaptive)} and all four ranges included 50%. "
        "This is a gain from coordinated current information under wide coverage.")

    paired_fresh = ("fresh-self-and-ball-q-a-hear", "fresh-self-and-player-g-a-hear",
                    "fresh-player-and-ball-g-a-hear")
    add(fresh, "Test self and object corrections together in normal view", "Tentative", paired_fresh,
        lambda: f"With adaptive view and hearing, exact self and ball reached {band(paired_fresh[:1])} in quantized. "
        f"Exact self and players reached {band(paired_fresh[1:2])} in Gaussian. "
        f"In Gaussian, exact players and ball with self still estimated reached {band(paired_fresh[2:])}. "
        "These are useful combinations to retest with the planner.")

    return "\n".join(f'<section class="lesson-section"><h3>{title}</h3><ul>{"".join(items)}</ul></section>'
                     for title, items in sections.items()) or "<p>Lessons appear after their source groups finish.</p>"


def retrospective(groups):
    """Compare the live model runs with the closest completed Exp7 tests."""
    completed = {g["name"]: g for g in groups if g["status"] == "complete" and not g["unexercised"]}
    rows = []

    def add(experiment, task, setup, reduction, wdl, earlier_url, exact, key, takeaway):
        group = completed.get(key)
        if not group:
            return
        wins, draws, losses = wdl
        score = group["pooled"]
        model_rate = 100*wins/(wins + losses)
        exact_rate = ("All games drawn" if score["expected"] is None
                      else f'{100*score["expected"]:.1f}% expected wins')
        rows.append(f"""
          <tr>
            <th scope="row"><a href="{earlier_url}">{experiment} · {task}</a><small>{setup}</small></th>
            <td>{reduction}<strong class="history-rate">{model_rate:.1f}% expected wins</strong>
              <small>{wins + draws + losses} games</small></td>
            <td><a href="#group-{key}">{exact}</a>
              <strong class="history-rate">{exact_rate}</strong><small>{score["n"]} games</small></td>
            <td>{takeaway}</td>
          </tr>""")

    add(
        "Exp2", "Self position",
        "Quantized · adaptive vision · hearing on",
        "<strong>27% less position error</strong><small>4.32 → 3.15 cm</small>",
        (43, 15, 42), "../../exp2/reports/steps/07-live-100-games.md",
        "Exact self position only", "fresh-self-pos-q-a-hear",
        "Both results leave the match effect unclear. Better absolute self position may change little "
        "when a kick depends on the ball’s position relative to the player.",
    )

    add(
        "Exp3", "Positions of visible players",
        "Quantized · 360° every cycle · hearing off",
        "<strong>33% less relative position error</strong><small>79.06 → 52.75 cm</small>",
        (43, 17, 40), "../../exp3/reports/31-live-results.md",
        "Exact field position of visible players", "fresh-player-pos-q-f-quiet",
        "Position-only correction gave no clear win gain. Exp7 replaced field coordinates, so "
        "relative distance could still carry self error. Exp3 also kept shirt numbers visible.",
    )

    add(
        "Exp4", "Ball position and velocity",
        "Quantized · 360° every cycle · hearing off",
        "<strong>7% less position error, 24% less velocity error</strong>"
        "<small>The model also changed player position, velocity and body angle.</small>",
        (24, 11, 25), "../../exp4/reports/05-live-f4-60-games.html",
        "Exact ball position and velocity on current sightings", "fresh-ball-all-q-f-quiet",
        "The earlier stack could still guess the wrong ball direction after a kick. Exp7 shows that "
        "accurate ball state can help. Test ball correction on its own next.",
    )

    add(
        "Exp5", "Positions of unseen players",
        "Adaptive vision · hearing off · original sighting age kept",
        "<strong>62% less position error</strong><small>142.32 → 53.78 cm under 50 m</small>",
        (78, 22, 100), "../../exp5/reports/final/report.html",
        "Exact field position of previously seen players", "stale-player-pos-q-quiet",
        "The model and exact-input setups each lost more often than they won. Exp5 had noise-free sightings and Exp7 "
        "had quantized sightings. Check how Helios uses older tracks before refining this model.",
    )

    add(
        "Exp6", "Positions of visible players",
        "Gaussian · 360° every cycle · hearing off",
        "<strong>22% less position error</strong><small>55.67 → 43.47 cm under 50 m</small>",
        (92, 31, 77), "../../exp6/reports/live-gru.md",
        "Exact field position of visible players", "fresh-player-pos-g-f-quiet",
        "The earlier score was promising and uncertain. The model kept positions within 5 m unchanged "
        "and limited shifts to 25 cm. Exp7 replaced more positions. Retest the model with sides swapped.",
    )

    if not rows:
        return "<p>The table fills in when the matching Exp7 groups finish.</p>"
    return ('<div class="scroll history-table" tabindex="0" role="region" aria-label="Models and exact inputs">'
            '<table><thead><tr><th scope="col">What we tried to improve</th><th scope="col">Earlier model</th>'
            '<th scope="col">Closest Exp7 test</th><th scope="col">What we learned</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suites",nargs="+",type=Path,help="Directories containing AutoTest2D suite.json")
    parser.add_argument("-o","--output",type=Path,default=EXPERIMENT/"reports/report.html")
    args=parser.parse_args()
    timestamp=datetime.now(ZoneInfo("America/Halifax")).strftime("%Y-%m-%d %H:%M %Z")
    groups,pending=gather(args.suites)
    if not groups:
        parser.error("No validated game records found")
    sources=[str(p.resolve()) for p in args.suites]
    payload=dict(groups=groups,pending=pending,stages=STAGES,fields=FIELDS,snapshot=timestamp,sources=sources)
    # Escaping '<' protects the script boundary even for arbitrary text fields.
    raw=json.dumps(payload,separators=(",",":"),ensure_ascii=False).replace("<","\\u003c")
    template=Path(__file__).with_name("template.html").read_text(encoding="utf-8")
    content=(template.replace("{{TAKEAWAYS}}",takeaways(groups, len(groups) + len(pending)))
              .replace("{{RETROSPECTIVE}}", retrospective(groups))
              .replace("{{REPORT_DATA}}",raw))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    tmp=args.output.with_suffix(".tmp")
    tmp.write_text(content,encoding="utf-8")
    tmp.replace(args.output)
    print(f"{args.output}: {sum(g['pooled']['n'] for g in groups):,} validated games, "
          f"{sum(g['status']=='complete' for g in groups)} complete groups, "
          f"{sum(g['status']!='complete' for g in groups)} in progress, {len(pending)} not started")


if __name__=="__main__":
    main()
