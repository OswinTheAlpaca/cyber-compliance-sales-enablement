# Cyber Compliance Sales Enablement

A local command-line tool for finding approved answers to security questionnaire
questions. It matches a question against a CSV answer library, checks the
answer's sensitivity and related control status, and only displays the answer
when the release policy allows it.

This project includes a **mock Drata API** for local development. The app
queries that API by default; the mock API reads its sample control statuses
from `data/mock_drata_controls.json`. This is not a connection to a real Drata
account.

## What you need

- Python 3.10 or newer
- Git, if you need to clone the repository
- A Gemini API key only if you want AI-assisted question matching

## Install

Clone the repository, then enter its folder:

```shell
git clone https://github.com/OswinTheAlpaca/cyber-compliance-sales-enablement.git
cd cyber-compliance-sales-enablement
```

Create and activate a virtual environment:

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` in place of
`python` in the commands below.

**macOS or Linux**

```shell
python3 -m venv .venv
source .venv/bin/activate
```

Install the required packages:

```shell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Configure

Create your local environment file from the example:

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**macOS or Linux**

```shell
cp .env.example .env
```

Edit `.env` and choose one of these matching options:

- **Use Gemini for uncertain matches:** keep `RERANKER_PROVIDER=gemini` and
  set `GEMINI_API_KEY` to your key. `GEMINI_MODEL` is set to
  `gemini-3.5-flash-lite` in the example.
- **Run without AI:** set `RERANKER_PROVIDER=none`. No Gemini key is needed;
  weaker or ambiguous matches will not be automatically selected.

The example configures the app to use the local mock API:

```dotenv
DRATA_CONTROLS_SOURCE=api
DRATA_CONTROLS_URL=http://127.0.0.1:8765/v1/controls
```

No Drata credentials are needed for the mock. The mock API is bound to
`127.0.0.1` and serves only control IDs and statuses from the local JSON
fixture.

## Run the program

The mock API and the questionnaire app run in separate terminals. Activate the
virtual environment in both terminals if you created one.

1. In the first terminal, start the mock API from the repository folder:

   ```shell
   python mock_drata_api.py
   ```

   Leave it running. It serves `GET /v1/controls` at
   `http://127.0.0.1:8765/v1/controls`. Stop it with `Ctrl+C` when finished.

2. In a second terminal, start the app:

   ```shell
   python main.py
   ```

3. Enter a security question at the prompt. For example:

   ```text
   Do you encrypt data at rest?
   ```

   Type `quit` or `exit` to leave the app.

If the mock API is not running or the configured URL is unreachable, startup
fails with an error; the app does not silently switch to reading the JSON file.
If you run the mock on another port, update `DRATA_CONTROLS_URL` in `.env` to
match it. For example, `python mock_drata_api.py --port 8766` requires the URL
`http://127.0.0.1:8766/v1/controls`.

## How matching and answer release work

- A unique, very close match (95% similarity or higher) can be selected without
  AI. When there is no unique direct match, configured AI can help rank a
  shortlist of up to five candidates.
- A weak, ambiguous, or unmatched question does not receive a guessed answer.
  The app asks for clarification or reports that it found no close match.
- A matched answer is shown only when its sensitivity is `public` **and** its
  linked control has status `passing`. Restricted, failing, unknown, and
  unmapped cases show a generic message asking the user to contact the Security
  team.
- When Gemini is enabled, it receives the user's question and candidate
  question text to help select a match. It does not receive answer text or
  control data. Do not send sensitive information to an external AI service
  unless your organization's policy permits it.

## Review questions that need new answers

Questions that do not match or have multiple plausible matches are saved in the
local review queue at `data/question_review.sqlite3`. To list pending items:

```shell
python main.py --review
```

Review and resolve commands do not require the mock API to be running.

Add an approved question and answer to `data/questions_library.csv`, then
resolve its review item using the ID shown in the list:

```shell
python main.py --resolve 1
```

Replace `1` with the actual item ID. Pending items remain until resolved;
resolved items are automatically removed after 90 days. The local database is
ignored by Git. It stores the question and lookup outcome for review, not the
answer or control details.

The answer library CSV uses these columns:

```text
question_id,canonical_question,answer,drata_control_id,sensitivity_flag,category
```

`drata_control_id` links an answer to a control returned by the mock API.
Answers with no matching control are treated as unmapped and restricted.

## Using the JSON file directly

The normal workflow is for the app to query the mock API, which reads the JSON
fixture. To bypass the API for local troubleshooting, set this in `.env`:

```dotenv
DRATA_CONTROLS_SOURCE=file
```

The app then reads `data/mock_drata_controls.json` directly. Remove that
setting or change it back to `api` to use the mock API again.

## Run tests

From the repository folder, with the virtual environment active:

```shell
python -m unittest discover -s tests
```
