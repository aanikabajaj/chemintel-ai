# CHEMINTEL AI

CHEMINTEL AI is a working prototype for industrial chemical intelligence. It includes a data import and quality-review workflow, quote checking and approvals, monthly market series, backtested forecasts, news discovery and analysis, scenarios, profiles, and a 143-chemical catalogue. Interviews are not required to run it. See [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) for scope and assumptions.

**AI status:** forecasting compares statistical baselines with a scikit-learn Random Forest candidate. It only uses the series you import and only displays a forecast when history and holdout-accuracy rules pass. The quote checker is rule-based. Optional supplier-message extraction and article analysis use a local Ollama language model; no cloud LLM is called. Synthetic forecasts are for interface demonstration only.

## Run

Needs Python 3.10 or later. First time only:

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

Run the install command after updating the project too; the current requirements include scikit-learn for the ML forecast candidate.

Start the screen with a clean local database. Old downloaded trade data is not loaded by default:

```powershell
.venv\Scripts\python -m streamlit run app.py
```

Full demo with **mock data** (port 8503): price agent, approval, forecasts, news and industry series. Every quote, series and headline is invented.

```powershell
.venv\Scripts\python run_mock.py
```

Practice copy for demos and user testing (see [docs/user_testing.md](docs/user_testing.md)):

```powershell
.venv\Scripts\python practice.py
```

**Data terms:** this project has no licensed market-price feed. Enter only quotes you are authorized to use, and import only datasets whose terms permit your intended use. Existing local UN Comtrade downloads are not loaded by the default app or the practice demo. Do not run `fetch_trade.py` or `fetch_suppliers.py` or share their saved data unless the required written permission is obtained. See [docs/data_report.md](docs/data_report.md).

The default screen starts empty for quotes and market series. This is intentional: the tool must not invent a current market price. Add authorized quotes in **Quotes**, import a permitted indicator CSV in **Market history**, and add news links manually. The public-data prototype is not a live-price service.

### Optional local language model

Install Ollama separately, install a model whose license permits your use, then set its installed model name before launching Streamlit:

```powershell
$env:OLLAMA_MODEL = "your-installed-model"
$env:OLLAMA_URL = "http://127.0.0.1:11434"
.venv\Scripts\python -m streamlit run app.py
```

Without Ollama, rule-based extraction and non-LLM features remain available. The local model only proposes quote fields or analyzes text you paste; review every result. The app restricts the model endpoint to loopback addresses so text is not sent to a remote service.

### Data preparation

The series importer checks identifiers, periods, values, units, duplicate records, gaps, and possible outliers. It shows a review summary before import and flags unusual data rather than silently deleting or correcting it. For eligible forecasts, you can select imported monthly supply, demand, FX or index series as optional ML context; context is used only when it was available at each historical prediction date. News remains a human-reviewed signal and is not converted into an automatic numeric shock. Use the source register in **Market history** to check status and intended use. See [docs/model_card.md](docs/model_card.md) for model behavior and limits.

Run the tests:

```powershell
.venv\Scripts\python -m unittest discover tests
```

## Audit protection and its limits

Records are sealed with a keyed hash chain. The key and latest seal are stored in `.chemintel` in your user folder, not beside the database. Direct edits, additions, deletions and restoring an old copy are detected, and approval and export are then blocked. It detects tampering but does not prevent it, and someone using your Windows account could read the key. Back up the key with the database: without it the records cannot be verified.

Accounts: create a reviewer with `.venv\Scripts\python add_user.py "Full Name"`, or a data-entry account (cannot approve or export) by adding `entry` at the end. Once any account exists, signing in is required; before that the app runs in open mode where names are typed and not verified. Passwords are stored as salted hashes in `data/users.json`, with no recovery: delete the entry and re-create it. Thresholds are in `Rules` in `src/chemintel/checker.py` and are not yet validated with users. Files in `data/sample/` are invented.
