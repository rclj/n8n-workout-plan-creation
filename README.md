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

## Setup

1. In a Supabase project, run the two SQL files in order.
2. In n8n, create the data table `lab_exercise_library` from the CSV, and the tables
   `lab_processed_events`, `lab_review_queue`, `lab_delivered_plans`, `lab_ai_feedback`
   and `lab_incidents` with the columns shown in the workflow nodes.
3. Import the three workflows. In each node, choose your own data tables and your
   Supabase, OpenAI and Gemini credentials. The Supabase credential needs the project URL
   and a secret key.
4. In the settings of workflows 01 and 02, set workflow 03 as the error workflow.
5. Run workflow 01 once, publish workflow 02, then send the sample request:

   ```sh
   curl -X POST https://YOUR-INSTANCE.app.n8n.cloud/webhook/fitness-assessment \
     -H 'Content-Type: application/json' -d @examples/assessment.json
   ```

6. Open the link in the `review_url` column of `lab_review_queue` to review the plan.

Keys stay in n8n credentials and never go in this repository.

## Known limits

- The webhook has no authentication, so it must not be public in real use.
- A request that fails halfway cannot be sent again. `002_event_claims.sql` has the fix,
  but the workflow does not use it yet.
- The rules cover a small, fictional library. They do not replace professional advice.
