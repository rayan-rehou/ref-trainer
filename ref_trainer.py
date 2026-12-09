#!/usr/bin/env python3
"""
Ref Trainer - practise refereeing decisions with AI-generated match situations.

The AI writes match scenarios based on the IFAB Laws of the Game 2026/27.
For each one you make the call: the restart, and the card (if any).
The card is checked by the program itself; the restart is graded by the AI,
because people describe restarts in many different ways ("DFK", "direct free kick"...).

Usage:
    python ref_trainer.py                      # 5 mixed scenarios
    python ref_trainer.py -n 10 --topic offside --level hard
    python ref_trainer.py --stats              # your accuracy per topic (no API call)

During a scenario: type your restart, or "skip", or "quit".
"""

import argparse
import datetime
import json
import os
import sys
from pathlib import Path
from typing import Literal

from openai import OpenAI, AuthenticationError, NotFoundError, APIError
from pydantic import BaseModel

MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
STATS_FILE = Path("ref_stats.json")

TOPICS = [
    "fouls and misconduct",
    "offside",
    "handball",
    "penalty kicks",
    "free kicks and restarts",
    "advantage",
    "goalkeepers",
    "2026/27 law changes",
]

# Recent changes the AI might not know well, given to it as a reminder.
LAW_NOTES_2026_27 = """
Key Laws of the Game 2026/27 changes (effective 1 July 2026):
- Law 15: delayed throw-in -> 5-second visual countdown; if it runs out, throw-in to the opponents.
- Law 16: delayed goal kick -> 5-second visual countdown; if it runs out, corner kick to the opponents.
- Law 17: corner kick also awarded when a goalkeeper holds the ball for more than 8 seconds.
- Law 12: handling to stop a goal, when the goal is not prevented, is no longer a caution.
- Law 12: no caution for a DOGSO offence if advantage is played and a goal is scored.
- Law 12: caution for delaying the restart only for excessive delay, kicking/carrying the ball away,
  touching the ball after a stoppage, or taking a free kick from the wrong spot to force a retake.
- Law 10/14: kicker's accidental double touch on a penalty: if it goes in, retake; if not,
  indirect free kick to the defending team.
- Law 3: a substituted player must leave within 10 seconds.
- Law 5: a player treated on the field must leave for one minute after the restart
  (exceptions: goalkeepers, injuries from a cautionable or sending-off offence).
"""

# --- Colored terminal text ----------------------------------------------------
GREEN, YELLOW, RED, BLUE, BOLD, END = (
    "\033[92m", "\033[93m", "\033[91m", "\033[94m", "\033[1m", "\033[0m"
)


def color(text, c):
    return f"{c}{text}{END}"


# --- The shapes we want the AI to answer in ----------------------------------
class Scenario(BaseModel):
    topic: str
    situation: str
    correct_restart: str  # e.g. "Direct free kick to the defending team where the foul happened"
    correct_card: Literal["none", "yellow", "red"]
    law: str  # e.g. "Law 12"
    explanation: str


class Session(BaseModel):
    scenarios: list[Scenario]


class RestartGrade(BaseModel):
    score: int  # 0 = wrong, 1 = right type but a detail wrong, 2 = correct
    feedback: str


# --- Talking to the API -------------------------------------------------------
def ask_ai(client, instructions, prompt, shape):
    """One API call that returns a filled-in Pydantic object."""
    response = client.responses.parse(
        model=MODEL,
        instructions=instructions,
        input=prompt,
        text_format=shape,
    )
    return response.output_parsed


def make_scenarios(client, n, topic, level):
    instructions = (
        "You are an experienced referee instructor writing training scenarios "
        "based on the IFAB Laws of the Game 2026/27.\n"
        f"{LAW_NOTES_2026_27}\n"
        "Rules for each scenario:\n"
        "- Describe a match situation in 2-4 sentences, using 'Team A' / 'Team B' "
        "and shirt numbers (no real players or clubs).\n"
        "- Stop right before the referee's decision. Do not hint at the answer.\n"
        "- There must be ONE clearly correct decision under the Laws. Avoid optional "
        "competition rules and situations that depend on opinion.\n"
        "- correct_restart says the restart type, which team, and where.\n"
        "- correct_card is for the main offender: none, yellow or red.\n"
        "- explanation: 1-2 sentences, cite the reasoning in the Law."
    )
    prompt = (
        f"Write {n} different scenarios. Topic: {topic}. "
        f"Difficulty: {level} (easy = clear everyday decisions, "
        "hard = tricky situations that test exact knowledge of the Law)."
    )
    return ask_ai(client, instructions, prompt, Session).scenarios


def grade_restart(client, scenario, answer):
    instructions = (
        "You grade a referee's restart decision. Accept abbreviations and different "
        "wording (DFK = direct free kick, IFK = indirect free kick, PK = penalty kick). "
        "Score 2 = correct restart type and team; 1 = correct type but wrong team or "
        "an important detail wrong; 0 = wrong restart. "
        "Feedback: max 2 short sentences, like a referee coach would say it."
    )
    prompt = (
        f"Situation: {scenario.situation}\n"
        f"Correct restart: {scenario.correct_restart}\n"
        f"Referee's answer: {answer}"
    )
    grade = ask_ai(client, instructions, prompt, RestartGrade)
    grade.score = max(0, min(2, grade.score))  # keep it in range, just in case
    return grade


# --- Card input (checked by the program, no AI needed) ------------------------
CARD_WORDS = {
    "": "none", "n": "none", "no": "none", "none": "none",
    "y": "yellow", "yellow": "yellow",
    "r": "red", "red": "red",
}


def ask_card():
    while True:
        answer = input("Card? (n = none, y = yellow, r = red) > ").strip().lower()
        if answer in CARD_WORDS:
            return CARD_WORDS[answer]
        print("  Please type n, y or r.")


# --- Stats saved between sessions ----------------------------------------------
def load_stats():
    if STATS_FILE.exists():
        return json.loads(STATS_FILE.read_text(encoding="utf-8"))
    return {}


def save_stats(stats):
    STATS_FILE.write_text(json.dumps(stats, indent=2), encoding="utf-8")


def show_stats():
    stats = load_stats()
    if not stats:
        print("No stats yet. Play a session first!")
        return
    print(color("\nYour accuracy by topic (weakest first):", BOLD))
    rows = sorted(stats.items(), key=lambda kv: kv[1]["points"] / kv[1]["max"])
    for topic, s in rows:
        pct = round(100 * s["points"] / s["max"])
        bar = "█" * (pct // 10) + "·" * (10 - pct // 10)
        print(f"  {topic:<28} {bar} {pct:>3}%  ({s['scenarios']} played)")


# --- Saving the calls you got wrong -----------------------------------------
def save_review(missed):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M")
    path = Path(f"ref_review_{stamp}.md")
    lines = ["# Ref Trainer review\n"]
    for i, (sc, your_restart, your_card, feedback) in enumerate(missed, 1):
        lines += [
            f"## {i}. {sc.topic} ({sc.law})",
            sc.situation,
            f"- **Your call:** {your_restart or '(skipped)'}, card: {your_card}",
            f"- **Correct call:** {sc.correct_restart}, card: {sc.correct_card}",
            f"- **Why:** {sc.explanation}",
            f"- **Coach:** {feedback}\n",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


# --- The training loop ---------------------------------------------------------
def run_session(client, scenarios):
    stats = load_stats()
    points, max_points, missed = 0, 0, []

    for i, sc in enumerate(scenarios, 1):
        print(color(f"\nScenario {i}/{len(scenarios)}  [{sc.topic}]", BOLD))
        print(color(sc.situation, BLUE))

        restart = input("Restart? > ").strip()
        if restart.lower() == "quit":
            break
        if restart.lower() == "skip":
            restart = ""
        card = ask_card()

        # Restart: graded by the AI (0-2). Card: checked by the program (0-1).
        if restart:
            print(color("  checking with the coach...", YELLOW))
            grade = grade_restart(client, sc, restart)
        else:
            grade = RestartGrade(score=0, feedback="Skipped.")
        card_ok = card == sc.correct_card
        earned = grade.score + (1 if card_ok else 0)

        points += earned
        max_points += 3
        s = stats.setdefault(sc.topic, {"points": 0, "max": 0, "scenarios": 0})
        s["points"] += earned
        s["max"] += 3
        s["scenarios"] += 1

        if earned == 3:
            print(color(f"  ✓ Great call! {grade.feedback}", GREEN))
        else:
            print(color(f"  ✗ {earned}/3. {grade.feedback}", YELLOW if earned else RED))
            if not card_ok:
                print(color(f"  Card: you gave {card}, correct is {sc.correct_card}.", RED))
            print(f"  Correct call: {sc.correct_restart} | card: {sc.correct_card}")
            print(f"  {sc.law}: {sc.explanation}")
            missed.append((sc, restart, card, grade.feedback))

    save_stats(stats)
    if max_points == 0:
        print("No scenarios played. See you next match!")
        return

    pct = round(100 * points / max_points)
    print(color(f"\nSession score: {points}/{max_points} ({pct}%)", BOLD))
    if pct >= 85:
        print("Ready for the big game. 🟨🟥")
    elif pct >= 60:
        print("Solid. Study the calls you missed.")
    else:
        print("Back to the Law book, then try again.")
    if missed:
        print(f"Saved your missed calls to {color(str(save_review(missed)), BOLD)}")
    print("Run with --stats to see your weakest topics.")


def main():
    parser = argparse.ArgumentParser(description="Practise refereeing decisions.")
    parser.add_argument("-n", type=int, default=5, help="number of scenarios (default 5)")
    parser.add_argument("--topic", default="mixed",
                        help=f"one of: {', '.join(TOPICS)} (default: mixed)")
    parser.add_argument("--level", choices=["easy", "medium", "hard"], default="medium")
    parser.add_argument("--stats", action="store_true", help="show your accuracy per topic")
    args = parser.parse_args()

    if args.stats:
        show_stats()
        return

    if args.topic == "mixed":
        topic = "a mix of: " + ", ".join(TOPICS) + ". Set each scenario's topic to one of these."
    elif args.topic in TOPICS:
        topic = args.topic
    else:
        parser.error(f"unknown topic. Choose from: {', '.join(TOPICS)}")

    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("Set your OPENAI_API_KEY environment variable first (see README).")

    client = OpenAI()
    try:
        print(color(f"Preparing {args.n} scenarios ({args.level}) with {MODEL}...", YELLOW))
        scenarios = make_scenarios(client, args.n, topic, args.level)
        run_session(client, scenarios)
    except AuthenticationError:
        sys.exit("Your API key was rejected. Check OPENAI_API_KEY.")
    except NotFoundError:
        sys.exit(f"Model '{MODEL}' not found. Set OPENAI_MODEL to a model your account has "
                 "(see platform.openai.com/docs/models).")
    except APIError as e:
        sys.exit(f"OpenAI API error: {e}")
    except KeyboardInterrupt:
        print("\nFull time! Bye.")


if __name__ == "__main__":
    main()
