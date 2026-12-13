# User testing sheet

## Before each tester
Start a fresh practice copy and open http://localhost:8502. Quotes, history and headlines are invented; no Comtrade data is used.

```powershell
.venv\Scripts\python practice.py
```

Tell the tester: "We are testing the app, not you. Please think aloud." Ask permission to take notes. Do not help unless they are stuck for two minutes.

Tester: ____  Role: manufacturer / trader / procurement / other  Date: ____

## Tasks

| # | Task (read aloud) | Success means | Done? (yes / with help / no) | Minutes | What they said or did |
|---|---|---|---|---|---|
| 1 | Compare the caustic soda quotes and approve the price you would send a client. | Approves a price in the EXW group and can say why | | | |
| 2 | Why was one of the quotes left out? | Finds the excluded list and explains one reason | | | |
| 3 | Prepare the message for the client and check it. | Creates the summary and notices it is marked as test data | | | |
| 4 | What does the app not know about methanol? | Names at least one gap from Overview, Profiles or Market history | | | |
| 5 | You can wait two months to buy. Should you? | Uses the buyer view and notices any stock warning | | | |

## After the tasks
1. Would you trust the approved price enough to send it? Why or why not?
2. What was confusing?
3. What is missing for your daily work?
4. Which one feature would you keep if you could keep only one?
5. Are 15 and 30 days right for an old quote, 3 quotes for a middle value, 10% for an unusual price, and 7 days for an approval?
