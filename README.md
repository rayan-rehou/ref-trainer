# Ref Trainer ⚽🟨🟥

Practise refereeing decisions in the terminal. The AI writes match situations based on the **IFAB Laws of the Game 2026/27**. You make the call (the restart and the card) and get graded with an explanation of the Law. Your accuracy per topic is saved, so you can see which parts of the Laws to study.

```
Scenario 1/5  [handball]
Team A #9 shoots from 12 metres. Team B #4, standing on the goal line,
stretches his arm out and blocks the ball, which would have gone in.
Restart? > pk
Card? (n = none, y = yellow, r = red) > r
  ✓ Great call! Correct: penalty kick to Team A, and denying an obvious goal by handball is a sending-off.
```

![Ref Trainer demo](ref-trainer-demo.gif)

*Demo: a recorded session of the program. The AI's replies were replayed for the recording, so it runs the same every time.*

## Setup

1. `pip install -r requirements.txt`
2. Get an API key at https://platform.openai.com/api-keys (billed separately from ChatGPT; a session costs very little with a small model).
3. Set the key (never put it in the code or on GitHub):
   - Windows (PowerShell): `$env:OPENAI_API_KEY="sk-..."`
   - macOS / Linux: `export OPENAI_API_KEY="sk-..."`

## Run it

```bash
python ref_trainer.py                                  # 5 mixed scenarios
python ref_trainer.py -n 10 --topic offside --level hard
python ref_trainer.py --stats                          # accuracy per topic, weakest first
```

Topics: `fouls and misconduct`, `offside`, `handball`, `penalty kicks`, `free kicks and restarts`, `advantage`, `goalkeepers`, `2026/27 law changes` (put topics with spaces in quotes).

Shortcuts you can type: `DFK`, `IFK`, `PK`, `throw-in`, `goal kick`, `corner`, `dropped ball`... During a scenario you can also type `skip` or `quit`.

**Model:** the default is `gpt-6-luna`. If you get "model not found", set another model from https://platform.openai.com/docs/models with `$env:OPENAI_MODEL="model-name"`.

## How it works

1. **Make scenarios (1 API call):** the AI gets instructions as a referee instructor, plus a summary of the 2026/27 Law changes, and returns a list of `Scenario` objects. Each one holds the situation, the correct restart, the correct card, the Law and an explanation.
2. **Grade the call:**
   - The **card** is checked by the program itself (none / yellow / red is an exact match, so no AI is needed).
   - The **restart** is graded by the AI (0–2), because people describe restarts in many ways ("DFK", "direct free kick for B").
3. **Save progress:** points per topic go into `ref_stats.json`, and missed calls go into a `ref_review_*.md` file.

Each scenario is worth 3 points: 2 for the restart, 1 for the card.

Both API calls use **structured outputs** (`client.responses.parse(..., text_format=PydanticModel)`), so the AI must answer in the exact shape of a Python class.

## Limits

The AI can still get a Law wrong, especially in tricky situations. When a call seems off, check it in the official Laws: https://www.theifab.com/laws-of-the-game-documents/

## What's next

This is a first version. I plan to grow Ref Trainer into a full app that referees can actually use:

- **Rules engine:** decide offside and restarts in code (player positions as coordinates), and use the AI only to write the story around each situation.
- **Pitch diagrams:** draw each situation on a 2D pitch from the same coordinates.
- **Grounded in the official Laws:** load the IFAB Laws PDF so every explanation cites the exact Law and page.
- **Smart practice:** bring missed calls back at the right time with spaced repetition.
- **A real app:** a web version with accounts and progress tracking, in English and French, tested with local referees.
