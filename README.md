# AI workout plans with a trainer in the loop (n8n)

A fitness assessment comes in, an AI agent drafts a 4-week plan, fixed rules check it,
and a trainer approves it before anything is delivered.

This is a learning and demo project. All people and data are fictional, and it has not
run in production.

## How it works

1. A webhook receives the assessment, validates it and answers `202 Accepted`.
2. The request ID is claimed, so sending the same assessment twice has no effect.
3. An agent searches a library of 40 exercises (RAG) and drafts the plan as JSON.
4. Python rules check injuries, equipment, level, volume, session length and balance.
   Errors go back to the agent, for up to three attempts.
5. A second model scores the plan. The score informs the trainer and blocks nothing.
6. The workflow waits up to 48 hours for the trainer to approve, ask for changes or reject.
7. An approved plan, edited or not, goes through the same Python rules again before delivery.
8. Each run sends a trace and scores to Langfuse: the searches, the plan, the rule checks,
   the model's score and the trainer's decision. It sends the client ID but not the name or
   free-text notes, and a Langfuse failure does not stop the workflow.

A follow-up assessment for the same client uses the last approved plan: it progresses
what worked and never brings back an exercise the trainer removed.

## Contents

| Path | What it is |
| --- | --- |
| `workflows/01-build-exercise-index.json` | Embeds the exercise library and stores it in Supabase |
| `workflows/02-assessment-to-plan.json` | The main workflow |
| `workflows/03-error-handler.json` | Logs failures from the other workflows |
| `data/exercise_library.csv` | The 40 exercises |
| `examples/assessment.json` | A sample request |
| `supabase/001_vector_store.sql` | pgvector table and search function for the exercises |
| `supabase/002_event_claims.sql` | Process-once claims that allow a retry after a failure |
| `scripts/clean_export.py` | Prepares a workflow downloaded from n8n for Git |
| `scripts/check_workflows.py` | Finds broken connections, written keys and missing retries |
| `tests/` | Tests for the training rules and for what is sent to Langfuse |
| `tests/sql/` | Tests for the Supabase SQL, run on a temporary database |
| `scripts/deploy.py` | Sends the main workflow to n8n through its API |
| `.github/workflows/ci.yml` | Runs the checks and tests on every pull request |
| `.github/workflows/deploy.yml` | After a merge: staging, then production |

## Setup

1. In a Supabase project, run the two SQL files in order.
2. In n8n, create the data table `lab_exercise_library` from the CSV, and the tables
   `lab_processed_events`, `lab_review_queue`, `lab_delivered_plans`, `lab_ai_feedback`
   and `lab_incidents` with the columns shown in the workflow nodes.
3. Import the three workflows. In each node, choose your own data tables and your
   Supabase, OpenAI and Gemini credentials. The Supabase credential needs the project URL
   and a secret key. For Langfuse, use a Basic Auth credential with the public key as the
   user and the secret key as the password. The URLs point to the EU region.
4. In the settings of workflows 01 and 02, set workflow 03 as the error workflow.
5. Run workflow 01 once, publish workflow 02, then send the sample request:

   ```sh
   curl -X POST https://YOUR-INSTANCE.app.n8n.cloud/webhook/fitness-assessment \
     -H 'Content-Type: application/json' -d @examples/assessment.json
   ```

6. Open the link in the `review_url` column of `lab_review_queue` to review the plan.

Keys stay in n8n credentials and never go in this repository.

## Changing a workflow

1. Edit it in n8n, then download it as JSON.
2. Clean it: `python scripts/clean_export.py DOWNLOADED.json workflows/02-assessment-to-plan.json`
3. Run the same checks as CI (needs Python and Node.js):

   ```sh
   python scripts/check_workflows.py
   pip install pytest && python -m pytest
   ```

4. Open a pull request. CI must pass before merging.
5. Merge. The deploy to staging starts, then the deploy to production.

## Deploying

`main` is what should be running. Each merge runs CI again, deploys to the `staging`
environment and then to `production`. **By default this is a simulation**: it shows what it
would do and sends nothing to n8n.

To deploy for real, set these in each GitHub environment (Settings > Environments):

| Name | Kind | Value |
| --- | --- | --- |
| `DEPLOY_MODE` | variable | `real` |
| `N8N_BASE_URL` | variable | `https://YOUR-INSTANCE.app.n8n.cloud` |
| `N8N_WORKFLOW_ID` | variable | The workflow to update. For staging, an unpublished copy |
| `N8N_API_KEY` | secret | An n8n API key (not available on the n8n free trial) |

Add a required reviewer to `production` before you do, or a merge goes live with no approval.
Required reviewers need a public repository, except on GitHub Enterprise.

Only workflow 02 is deployed. The deploy keeps each environment's credentials, data tables,
webhook path and error workflow. SQL is tested in CI but applied to Supabase by hand.

To roll back, open Actions > Deploy > Run workflow and give the last good commit. Then
revert the bad change in a pull request, so that `main` matches production again.

## Known limits

- The webhook has no authentication, so it must not be public in real use.
- A request that fails halfway cannot be sent again. `002_event_claims.sql` has the fix,
  but the workflow does not use it yet.
- CI tests the rules, not the quality of the plans. A prompt change still needs a review.
- The rules cover a small, fictional library. They do not replace professional advice.
