# Drug Label RAG Project Plan

Nov 7, 2026 · @Sal

## Goal

Build and deploy a RAG assistant over public drug labels, with published accuracy results, to show hands-on LLM and RAG skills for junior AI engineering roles. It fills the main gap on the resume: no shown experience with RAG, embeddings or AI evaluation.

The project suits general AI roles such as Citco's AI Engineering team and Ericsson's Junior AI Developer role. It also builds on years of clinical text and named entity recognition (NER) work.

A chat window alone won't stand out, because RAG chatbots are common. The measured results are what make it a strong proof of concept.

## What it does

The assistant answers questions about drugs from their official labels and cites where each answer came from. Example questions: "Which blood pressure drugs warn about use with potassium supplements?" and "Compare the warnings for these two medications."

- **Cited answers:** each answer shows the drug, label section and label date.
- **Honest refusals:** it says "I don't know" when the labels don't cover something.
- **Filtered search:** it can narrow results by drug or label section.
- **Drug comparison:** an agent runs several searches, then combines the results. Add this last.
- **Clear limits:** it's labelled as a demo and not medical advice.

## Data

The data comes from openFDA, the US Food and Drug Administration's free public data service, which held 262,907 drug labels when checked on November 5, 2026. Labels arrive as JSON already split into sections, so no scraping or PDF reading is needed.

| Source | Best for | Details |
| --- | --- | --- |
| [openFDA label API](https://api.fda.gov/drug/label.json?search=openfda.generic_name:lisinopril&limit=1) | Getting started | Search by drug; no account needed for small downloads |
| [openFDA bulk download](https://open.fda.gov/data/downloads/) | Full data set | 14 zip files, about 1.8 GB compressed |

**Useful fields**

- **Text sections:** `warnings`, `drug_interactions`, `contraindications`, `dosage_and_administration`, `adverse_reactions`, `boxed_warning`.
- **Details for filtering and citations:** brand name, generic name, route, `set_id` and `effective_time` (the label date).

A label can be large. One sample label had about 90,000 characters, including about 12,000 in its warnings section, and lisinopril alone returned 216 labels. The cleaning and chunking steps are in Modules 2 and 3.

Before publishing, read openFDA's terms. The README should credit openFDA and say the project isn't for medical use.

### How the 50 drugs are chosen

The drug list is picked by a script, not by hand, so anyone can rerun it and get the same list. The source is the CMS **Medicare Part D Spending by Drug** dataset. Medicare is US government health insurance for people 65 and over. Part D pays for prescriptions filled at a pharmacy and taken at home (metformin, atorvastatin, ramipril), while Part B covers drugs given in a clinic, such as infusions and chemo. Part D fits this app because it is about everyday take-home drugs. The "Part D Prescribers by Provider and Drug" dataset was avoided because it has one row per doctor per drug, which is millions of rows.

- Data: `https://data.cms.gov/data-api/v1/dataset/7e0b4365-fd63-4a29-8f5e-e0ac9f66a81b/data`
- API docs: data.cms.gov, "Medicare Part D Spending by Drug", API docs tab
- Script: `backend/fetch_labels.py` (run from the Drug Label RAG folder: `python -m backend.fetch_labels`)
- Ranking measure: `Tot_Clms_2024`, the total number of Part D claims in 2024

**Steps**

1. **Download every row.** Call the data API with `size=5000` and `offset=0`, then add the number of rows received to `offset` and call again, until a page comes back empty. The full dataset is about 3,625 rows.
2. **Keep only the "Overall" rows.** Each drug has one row per manufacturer plus one summary row where `Mftr_Name` is `Overall`, which totals all manufacturers. Per-manufacturer rows are partial, so only `Overall` rows are kept. This is done on the server with the query parameter `filter[Mftr_Name]=Overall`, so fewer rows are downloaded.
3. **Drop combination products.** Generic names containing `/` (for example two drugs in one tablet) are skipped, because the app answers questions about single drugs.
4. **Drop supplies that aren't drugs.** Pen needles, syringes, test strips, lancets and blood glucose items appear in Part D but have no FDA drug label. Rows whose generic name contains any of these keywords are dropped: `needle`, `syringe`, `strip`, `lancet`, `blood glucose`.
5. **Add up claims per generic name.** One generic can have several `Overall` rows, one per brand (for example Abilify, Abilify Maintena, Abilify Asimtufii and generic aripiprazole are all `aripiprazole`). Names are trimmed and lowercased, then `Tot_Clms_2024` is summed per `Gnrc_Name`. The API returns numbers as text, so each value is converted to a number first, and blank values count as 0. Summing matters: keeping just one row per name (deduplicating) would throw away claims.
6. **Rank and take the top 50.** Sort by total claims, highest first, and take the first 50.
7. **Clean the name for openFDA.** CMS names are abbreviated, so before searching openFDA: cut the name at the first comma (`insulin glargine,hum.rec.anlog` becomes `insulin glargine`), and expand `hcl` to `hydrochloride`. If that still finds nothing, try searching on just the first word.
8. **Find and save the label.** Search openFDA with `openfda.generic_name` plus `openfda.product_type:"HUMAN PRESCRIPTION DRUG"` and `limit=1`, and save it to `data/labels` in the same format as the first 5 labels (`{"meta": ..., "results": [label]}`). Skip drugs whose file already exists. Salt forms differ between CMS and openFDA (for example `metformin hcl` vs `metformin hydrochloride`), so the search should tolerate that.
9. **Keep the count at 50.** If openFDA returns no label for a drug, skip it and move to the next drug in the ranking (51st, 52nd and so on) until 50 labels are saved. Record which drugs were skipped and why.
10. **Upload and test.** Run `python -m backend.upload_chunks` (it skips labels already in Supabase), then `python -m eval.eval`.

**What the script does so far (as of 2026-11-25)**

`backend/fetch_labels.py` currently does steps 1, 2, 3, 5 and 6: it pages through the API with the `Overall` filter, skips names with `/`, sums `Tot_Clms_2024` per lowercased generic name using `int(... or 0)`, and prints the top 50.

Not done yet:

- Step 4: supply items (needles, strips and so on) are not filtered out, so they can still appear in the top 50.
- Steps 7 to 9: no name cleaning, no openFDA search, no saving of label files, and no "take the next drug" fallback. Because of that, the script should rank more than 50 names (or the whole list) so it has spares when a label isn't found.
- The CMS data year is fixed in the column name `Tot_Clms_2024`. When CMS publishes a newer year the column name changes, so note the year used next to any published drug list.

## Architecture

The app has three parts that run all the time (the React page, the FastAPI server and the Supabase database), two outside services (Gemini and LangSmith) and one script you run on your own computer to load the labels.

```mermaid
flowchart LR
    subgraph PC["Your computer (run once, or when refreshing labels)"]
        LS["Load script (Python)"]
    end
    FDA["openFDA label API"]
    subgraph LIGHT["AWS Lightsail, Docker"]
        FE["React page"]
        API["FastAPI server"]
    end
    DB[("Supabase Postgres + pgvector")]
    GEM["Google Gemini: chat model + embeddings"]
    LSM["LangSmith tracing"]
    USER(["Visitor's browser"])

    FDA -->|label JSON| LS
    LS -->|"rows in: chunks + vectors + details"| DB
    LS -->|"chunk text out, embeddings back"| GEM
    USER -->|"opens page, types question"| FE
    FE -->|question, chat history| API
    API -->|streamed cited answer, SSE| FE
    API -->|"question + label sections out, embedding and answer back"| GEM
    API -->|"query vector out, matching sections back (read only)"| DB
    API -->|"traces out"| LSM
    %% Invisible link: keeps Gemini and Supabase in separate columns so lines don't cross
    GEM ~~~ DB
```

**Components**

| Part | Job | Where it runs |
| --- | --- | --- |
| React page | Chat window, sample questions, citations, demo warning. Holds the chat history in the browser. | Served from Lightsail |
| FastAPI server | Receives questions, runs retrieval, calls Gemini, streams answers, enforces rate and daily limits. Holds all keys. | Docker on Lightsail |
| Supabase | Stores label chunks, their vectors and details (drug, section, `set_id`, label date). Read only for the app. | Supabase cloud |
| Google Gemini | Chat model that writes answers and decides when to search; embedding model that turns text into vectors. | Google cloud |
| LangSmith | Records each Gemini call and search, for debugging and evaluation. | LangSmith cloud |
| Load script | Downloads, cleans, chunks, embeds and uploads labels. | Your computer |
| pytest harness | Sends test questions to the server and scores the answers (Module 5). | Your computer, then GitHub Actions (Module 8) |

The React page never talks to Supabase or Gemini directly, so no keys reach the browser.

**Data loading flow (one time, from Module 2)**

1. The load script downloads labels for 200–500 common drugs from openFDA.
2. It removes duplicates, keeping one recent label per drug.
3. It splits each label by section, then splits long sections into chunks.
4. It attaches the drug name, section, `set_id` and label date to each chunk.
5. It sends the chunks to Gemini's embedding model and gets back a 768-number vector for each.
6. It saves each chunk's text, details and vector to Supabase.

**Question flow (every question, from Module 2)**

1. A visitor types a question in the React page, which sends it to FastAPI with the earlier messages.
2. FastAPI checks the rate and daily limits, then sends the question, history and answer rules to Gemini, with a search tool it may call.
3. Gemini calls the search tool, choosing filters such as drug or section when they help (Module 4).
4. FastAPI embeds the search text with Gemini, then asks Supabase for the closest label chunks. From Module 6 it also runs a keyword search, combines the results and reranks them.
5. FastAPI drops chunks below the relevance threshold and gives the rest to Gemini.
6. Gemini writes an answer using only those chunks, or says it doesn't know.
7. FastAPI streams the answer back to the page with SSE, with the drug, section and label date for each citation. LangSmith records each step.

**How it changes by module**

| Module | Retrieval | What's new |
| --- | --- | --- |
| 1 | Gemini File Search over 5–10 label files stored by Google. No Supabase. | React page, FastAPI, Gemini, LangSmith |
| 2 | Your own search in Supabase pgvector, with Gemini embeddings | Load script, Supabase, search tool |
| 3 | Same, without duplicate labels | Deduplication in the load script |
| 4 | Search filtered by drug, section or route | Filters and cited answers |
| 5 | Unchanged | pytest harness calling the server |
| 6 | Vector plus keyword search, then reranking | Measured improvement |
| 7 | Unchanged | Docker on Lightsail, demo protections |
| 8 | Unchanged, refreshed monthly | GitHub Actions tests, deploys and reloads; LangSmith experiments |
| 9 | Several searches per question for comparisons (optional) | Comparison agent |

In Module 1 the question flow is shorter: FastAPI sends the question and history to Gemini with the File Search tool, and Google does the chunking, embedding and searching out of sight.

### Why Supabase

Use Supabase for the database and keep FastAPI on Lightsail, which removes database admin while keeping the AWS and Docker experience. Supabase is hosted PostgreSQL with pgvector available, so the code and queries stay almost the same as self-hosted Postgres.

The labels are prepared and embedded on your computer, then uploaded to Supabase. After that, the live server only embeds each question, searches and asks the LLM for an answer.

**Watch out for**

- **Free-plan pausing:** free projects have paused after about a week without activity, which would break a live demo. Check current terms, and decide on a paid plan before putting the link on your resume.
- **Storage limit:** the free plan has been about 500 MB. As a rough estimate, 300 full labels make about 27,000 chunks of 1,000 characters, or around 350 MB with 1,536-dimension vectors and an index. Gemini embeddings at 768 dimensions would roughly halve the vector part of that.
- **Saving space:** embed only useful sections, such as warnings, interactions, contraindications and dosage, or keep Gemini embeddings at 768 dimensions.
- **Database keys:** keep the service key on your server only. Keep React away from Supabase if it doesn't need direct access, and turn on row-level security anyway.
- **Connections:** use the connection string Supabase recommends for your server, and test it after deployment.

The free-plan figures are from memory, so confirm them on Supabase's site. If pausing or storage becomes a problem, moving to pgvector on Lightsail is easy because both use PostgreSQL.

## Using the YouTube course

Use the [Agentic RAG Masterclass](https://github.com/theaiautomators/claude-code-agentic-rag-masterclass) as a starting point, then switch to drug labels as soon as retrieval works. There's no need to finish all eight course modules. This is based on the repo's docs; the video itself wasn't reviewed.

This plan follows the course's module structure. Each module below says which course module it comes from and what changes for this project.

| This plan | Course module | Use |
| --- | --- | --- |
| 1. App Shell + Observability | 1. App Shell | Use, without login |
| 2. Own Retrieval + Memory | 2. BYO Retrieval + Memory | Use; the core of the project |
| 3. Deduplication | 3. Record Manager | Borrow ideas for repeated labels |
| 4. Metadata Filters + Citations | 4. Metadata Extraction | Use; filter by drug or section |
| 5. Evaluation Harness | Not in the course (replaces 5. Multi-Format) | Your own addition |
| 6. Hybrid Search + Reranking | 6. Hybrid Search & Reranking | Use; the measured improvement |
| 7. Deployment + Demo Protections | Not in the course (replaces 7. Additional Tools) | Your own addition |
| 8. LLMOps + CI/CD | Not in the course | Your own addition |
| 9. Drug Comparison Agent | 8. Subagents | Optional, later |
| 10. Write-up | Not in the course | README, video, resume |

The course's Module 5 (Multi-Format Support) is skipped because openFDA already provides structured JSON. Module 7 (Additional Tools) is skipped because web search could bring unreliable health information into answers.

**What to change from the course**

- **Google Gemini instead of OpenAI:** use Gemini for chat, file search and embeddings, with one `GEMINI_API_KEY`, since you already have a Google account. The course videos use OpenAI throughout, so the code on screen will differ: Module 1 uses Gemini's File Search tool in place of OpenAI's Responses API, and Module 2 onward calls Gemini through its OpenAI-compatible endpoint. The concepts are the same.
- **Loading data:** replace drag-and-drop uploads with a script that downloads, cleans and bulk-loads labels.
- **Chunking:** split by label section instead of a generic size.
- **Citations:** show the drug, section and label date with each answer.
- **Login and data access:** a public demo should work without an account, using one shared set of labels. The course's rules assume each user has their own documents, so drop the "users only see their own data" rule but keep row-level security on, with read-only access to the labels.
- **Answer rules:** the prompt should use only retrieved label text and refuse when it isn't enough.

**Cautions**

- **Understand the code:** the README says Claude writes the code, but interviewers will expect you to explain it. Writing the data script and evaluation harness yourself would help most.
- **Credit the course:** mention it in your README and describe your own additions clearly.
- **Check before publishing:** the repo shows no license, so don't republish its docs without permission. Keep your repo to your own app code.

## Modules

Get retrieval working on real drug labels first, then add evaluation before any extras. Expect this to take a few weekends. Finish and test each module before starting the next.

### Module 1: App Shell + Observability

**From the course:** Module 1 builds login, a chat window, OpenAI's Responses API (which manages chat threads and file search for you) and LangSmith tracing.

**For this project:** build the same app shell without login, and use Gemini's File Search tool, Google's managed equivalent of OpenAI's file search, over a handful of real drug labels. This gives a working chat app on day one and a baseline to compare against your own retrieval in Module 2.

**Learn:** what RAG is, why managed RAG exists, and its limits: Gemini handles chunking, embedding and retrieval, so you can't see or control how labels are chunked or searched.

**Set up by hand first**

- **Google Gemini:** create an API key in Google AI Studio with your Google account. The free tier is fine for building, but Google may use free-tier prompts to improve its products, so switch the project to paid billing before the public demo. Set a budget alert in Google Cloud, and check whether a hard spending cap is available for the project.
- **LangSmith:** create a free account and an API key for tracing.
- **Tools on your PC:** Python 3.11 or newer, Node.js (for React) and Git.
- **Keys:** put them in a `.env` file on your PC only, add `.env` to `.gitignore`, and never paste them into chat or commit them.
- **Supabase:** not needed until Module 2, since Module 1 has no login and Gemini stores the label files.

**Steps**

- [x] Create the project layout in the `Drug Label RAG` folder: `backend/` (FastAPI in a Python `venv`), `frontend/` (React + TypeScript + Vite + Tailwind + shadcn/ui), `.env.example` and `.gitignore`. (Tailwind, shadcn/ui and `.env.example` not added yet.)
- [x] Start a Git repo with only your own code, no course files.
- [x] Download 5–10 labels for common drugs (for example lisinopril, metformin, atorvastatin) from the openFDA label API and save them as text files, one per drug.
- [x] Upload those files to a Gemini File Search store with a short script using the `google-genai` Python SDK, and save the store name in `.env`.
- [x] Build a FastAPI chat endpoint that calls a current Gemini Flash model with the File Search tool and returns the whole answer at once. Streaming is in the Later list at the end of the plan.
- [x] Write the first answer rules in the system prompt: answer only from the labels, say "I don't know" otherwise, and name the drug and section used.
- [x] Build the chat page in React: message list and input box. (Sample questions and the "Demo only, not medical advice" banner are still to add, by Module 7 at the latest.)
- [x] Keep conversations going by sending the earlier messages with each request, held in the browser for now. Unlike OpenAI's Responses API, Gemini doesn't store the thread for you, so this is a small departure from the course. No accounts and no saved history.
- [x] Turn on LangSmith tracing for every Gemini call, and check that a question shows up as a trace.
- [ ] Try 10 questions, including 2–3 the labels can't answer, and write down how it did. This is the baseline for Module 2.

**Done when:** you can ask a question in the browser, get an answer drawn from the uploaded labels, and see the call in LangSmith.

**Decision for the end of Module 1:** the course asks what to do with the managed Module 1 code when Module 2 moves to its own retrieval and the standard Chat Completions API. With Gemini, Module 2 can call the same models through Gemini's OpenAI-compatible endpoint with the `openai` Python SDK, which keeps the course's pattern and lets you switch providers later.

| Option | Approach | Pros | Cons |
| --- | --- | --- | --- |
| A: Replace | Remove the Gemini File Search code and rebuild on Chat Completions | Clean code, one pattern, easier to explain | Lose Gemini's managed search |
| B: Keep both | Keep Gemini File Search beside Chat Completions, chosen per request | Compare managed and own retrieval side by side | More code, two patterns to explain |

The course chose Option A. Option A also suits this project, because your own retrieval is what you'll show and measure, and the labels-only answer rules are easier to enforce. If you want a "managed vs own retrieval" comparison for the evaluation, keep the Module 1 baseline notes instead of the code.

### Module 2: Own Retrieval + Memory

**From the course:** Module 2 builds uploads, chunking, embeddings, pgvector search, a retrieval tool, the Chat Completions API and saved chat history.

**For this project:** replace uploads with your own load script for openFDA labels.

**Set up by hand first:** create a Supabase project and note its URL and keys in `.env`. Keep the service key on the server only.

**Steps**

- [ ] Carry out the Module 1 decision (Option A: remove the File Search code and delete the Gemini File Search store).
- [ ] Write the openFDA script: download labels for the 200–500 most common drugs. Don't load everything.
- [ ] Split each label by section, then split long sections into smaller chunks.
- [ ] Attach the drug name, section, `set_id` and `effective_time` to every chunk.
- [ ] Embed each chunk with Gemini's embedding model (`gemini-embedding-001`) at 768 dimensions, and store the vector with its text and details in Supabase pgvector. Normalise the vectors, since Google recommends it below the full 3,072 dimensions, and embed questions with the same model and size. Embed only useful sections if storage gets tight.
- [ ] Turn on row-level security with read-only access to the label tables for the app.
- [ ] Add a retrieval tool that Gemini can call through its OpenAI-compatible Chat Completions endpoint, with a relevance threshold.
- [ ] Store chat history yourself, since Chat Completions doesn't remember earlier messages. Keep it in the browser or a short-lived table, because the demo has no accounts.
- [ ] Keep the answer rules: use only retrieved label text and refuse when it isn't enough.
- [ ] Re-run the 10 baseline questions from Module 1 and compare.

**Done when:** answers come from your own search over the labels in Supabase.

### Module 3: Deduplication

**From the course:** Module 3 uses content hashing to skip files that haven't changed.

**For this project:** stop near-identical labels from crowding search results. Lisinopril alone returned 216 labels.

**Steps**

- [ ] Remove duplicates, keeping one recent label per drug (using `set_id` and `effective_time`).
- [ ] Hash each chunk so re-running the load script only adds new or changed labels.
- [ ] Check that a search for a common drug no longer returns many copies of the same text.

### Module 4: Metadata Filters + Citations

**From the course:** Module 4 uses an LLM to extract metadata and filter search by it.

**For this project:** openFDA already supplies the metadata, so no LLM extraction is needed.

**Steps**

- [ ] Add filters by drug, label section and route to the search.
- [ ] Let the LLM choose filters from the question, for example only the warnings section for a warnings question.
- [ ] Show cited answers with the drug, section and label date.

### Module 5: Evaluation Harness

**Not in the course.** This is the main thing that sets the project apart. Write it yourself.

A pytest evaluation harness with 50–100 test questions shows how well the assistant works. Standard label sections such as Warnings and Dosage make it practical to write questions with known answers.

| Measure | What it checks |
| --- | --- |
| Retrieval hit rate | Did search find the right label section? |
| Answer accuracy | Does the answer match the known answer? |
| Citation accuracy | Does the cited section support the answer? |
| Correct refusals | Does it refuse when the labels don't cover the question? |

**Steps**

- [ ] Write 50–100 test questions with known answers and the label section each comes from.
- [ ] Include refusal questions with no answer in the labels.
- [ ] Build the pytest harness to score all four measures.
- [ ] Tighten the refusal rules and test them.
- [ ] Record the first results. Keep notes on what you tried and what failed; these become your interview answers.

### Module 6: Hybrid Search + Reranking

**From the course:** Module 6 adds keyword search, combines it with vector search (RRF) and adds reranking.

**Steps**

- [ ] Add keyword search beside vector search and combine the results.
- [ ] Add reranking.
- [ ] Compare plain vector search with hybrid search or reranking using the Module 5 harness, and publish the difference.

### Module 7: Deployment + Demo Protections (DONE 2026-12-03)

**Live at https://druglabels.salvatoresalpietro.com**

**Not in the course.** Deploy it as a working prototype on AWS Lightsail with Docker, the same setup already used for freepdf2txt. The live server only embeds each question, searches and answers, so a small instance should do. Check memory use before choosing a size.

**Steps**

- [x] Put the FastAPI backend and React build in Docker and deploy to Lightsail. (Done 2026-12-03. Only the backend runs in Docker; the React build is served by nginx. See "How it was actually deployed" below.)
- [ ] **Cost limits:** use paid Gemini billing with a budget alert and a hard cap if available, per-user rate limits and a daily question limit.
- [x] **Secure keys:** keep `GEMINI_API_KEY` and the Supabase service key on the server, never in the React code or the GitHub repo.
- [ ] **Medical warning:** show "Demo only, not medical advice" on the page, with a short notice on each answer.
- [ ] **Privacy:** don't store questions by default, and tell users not to enter personal information. If you log questions, say so.
- [ ] **Fallback handling:** show a friendly message if the LLM API is down or the daily limit is reached.
- [ ] **Sample questions:** put a few on the page so reviewers see it working right away.
- [x] Test the Supabase connection from the server. (Works through a Cloudflare Worker, see below.) Staying on the free plan; a keep-alive ping is still to do.

Deploy by hand in this module. Module 8 automates it.

**How it was actually deployed (2026-12-03)**

Some things differ from the plan above because the Lightsail server is IPv6-only.

- **IPv6-only server:** GitHub, Supabase and LangSmith are IPv4-only, so the server can't reach them directly.
  - Code goes up with WinSCP. There is no `git clone` on the server.
  - Two Cloudflare Workers (`supabase-proxy` and `langsmith-proxy`) forward requests. The server's `.env` sets `SUPABASE_URL` and `LANGSMITH_ENDPOINT` to the Worker URLs.
- **Backend:** Docker container `druglabels`, built and run with `--network host` (needed for IPv6), on port 8000, with `--restart unless-stopped`. The `.env` is passed at run time, never baked into the image.
- **Rate limit:** slowapi, 10 questions a minute per visitor on `/ask`. It keys on the `CF-Connecting-IP` header, so each visitor gets their own limit behind Cloudflare.
- **Frontend:** no Netlify. The Vite build goes to `/var/www/druglabels` on the same server. `App.tsx` calls `${import.meta.env.VITE_API_URL || "/api"}/ask`, and `frontend/.env.development` sets `VITE_API_URL=http://127.0.0.1:8000` for local dev.
- **nginx and Cloudflare:**
  - freepdf2txt.com's own nginx container keeps ports 80/443 and was not touched.
  - The host's systemd nginx serves only druglabels, on port 8443, with a Cloudflare Origin Certificate. It proxies `/api/` to `127.0.0.1:8000`.
  - A Cloudflare Origin Rule rewrites the port to 8443. SSL is set to Full (strict).
  - The Lightsail IPv6 firewall allows 8443 from Cloudflare's IP ranges only.
  - DNS is a proxied AAAA record for `druglabels`.
- **LangSmith tracing** works in production.

**How to redeploy**

1. Backend: upload the changed files with WinSCP, then on the server run `docker build --network host`, `docker rm -f druglabels`, and `docker run` again.
2. Frontend: run `npm run build` on your computer and upload the contents of `dist/` to `/var/www/druglabels`.

**Still to do:** README, Supabase keep-alive ping.

Expect the usual small Lightsail monthly fee plus Gemini usage, and check current prices first.

### Module 8: LLMOps + CI/CD

**Not in the course.** Automate testing, deployment and data refreshes so every change is checked against the evaluation numbers before it goes live. Citco's posting mentions CI/CD, and this shows you can run an LLM app, not just build one.

**Set up by hand first:** put the Lightsail SSH key, `GEMINI_API_KEY`, the Supabase keys and the LangSmith key in GitHub Actions secrets. Never commit them to the repo.

**Steps**

- [ ] **CI on every pull request:** a GitHub Actions workflow runs the unit tests and a small evaluation subset (about 10–20 questions, to keep Gemini costs low).
- [ ] **Quality gates:** fail the check if retrieval hit rate or citation accuracy falls below a set threshold, based on your Module 5 results.
- [ ] **CD on merge to main:** a workflow builds the Docker image, pushes it to GitHub Container Registry, then deploys it to Lightsail over SSH.
- [ ] **Compare evaluation runs:** save the test questions as a LangSmith dataset and log each full run as a LangSmith experiment, so you can compare runs side by side.
- [ ] **Version the settings:** keep the prompt, Gemini model name, embedding size and chunk settings in one versioned config file, and log that version with every evaluation run.
- [ ] **Monthly refresh:** a scheduled workflow re-runs the openFDA load script, skipping unchanged labels using the Module 3 hashes, then re-runs the full evaluation.
- [ ] Add CI status and the latest evaluation numbers to the README.

**Skipped as overkill:** MLflow, Kubeflow and Kubernetes. One small server and a hosted database don't need them, and LangSmith covers experiment tracking.

### Module 9: Drug Comparison Agent (optional)

**From the course:** Module 8 adds subagents with their own context.

**Steps**

- [ ] Only if useful: add an agent that runs a search for each drug, then combines the results to compare them.

### Module 10: Write-up

- [ ] Write the README with a diagram, results table and known limitations. Credit openFDA and the course, and describe your own additions.
- [ ] Record a short demo video in case the site is ever down.
- [ ] Add the project to the resume (see below).

## Later (end of project)

Nice-to-have features, postponed until the main modules are done.

- [ ] **Streaming answers:** stream the answer to the page word by word with SSE (server-sent events), instead of returning it all at once.
- [ ] **New chat button:** a button on the chat page that clears the chat history and starts a fresh conversation.

### Chunking experiments (compare with eval scores)

Current setup: fixed chunks of 1,500 characters with 200 characters of overlap (102 chunks across the 5 test labels), with a "Drug: X (Brand) | Section: Y" header added to each chunk before embedding. Try these once the evaluation harness (Module 5) works. Change one thing at a time, re-run the evaluation after each change, and record the scores, so you know which change made the difference.

- [ ] **Chunk size comparison:** try chunks of 1,000, 1,500 and 2,500 characters. Smaller chunks give more precise matches but less context per chunk, and larger ones the opposite. Change the `size` value in `split_text`, reload the chunks, re-run the evaluation and keep the size that scores best.
- [ ] **Sentence-boundary chunking:** instead of cutting at exactly 1,500 characters, add whole sentences to a chunk until it would pass about 1,500 characters, so no chunk ends mid-word or mid-sentence. Watch for false sentence ends that are common in labels, such as "spp.", "E. coli" and section numbers like "5.1", and don't split on those.
- [ ] **Semantic chunking:** embed each sentence on its own, then start a new chunk wherever the meaning shifts, i.e. where two neighbouring sentences' vectors are less similar. Chunks follow the topic rather than a character count, but it needs many more embedding calls, so check the cost first.
- [ ] **Contextual retrieval:** ask Gemini to write a one-sentence summary of where each chunk fits in its label (for example "From metformin's warnings about lactic acidosis in kidney disease") and add it to the start of the chunk before embedding. This gives more context than the simple drug and section header, but it costs one Gemini call per chunk when loading.

### Retrieval fixes (found while testing Module 2)

- [ ] **Refusals still show sources:** when the answer is "I can't find that in the drug labels I have," the app still lists 5 unrelated sources, because search always returns the top 5 chunks. Fix options, which can be combined: hide the sources when the answer is a refusal; show only the sources Gemini actually cited (the [1], [2] numbers in the answer); or add a similarity cutoff in `match_label_chunks` / `search()` so weak matches aren't returned at all, and refuse without calling Gemini when nothing passes it.
- [ ] **Follow-up questions can pull the wrong drug:** search uses only the newest question, so in "what about its side effects?" it doesn't know which drug "its" means. Fix: before searching, ask Gemini to rewrite the question as a standalone one using the chat history (for example "What are the side effects of ibuprofen?"), then search with the rewritten question.

## Resume and interviews

Add the project to the resume only once it's built, using real numbers and calling it a deployed prototype, not a product.

> Built and deployed a RAG prototype in Python that answers questions from FDA drug labels with cited sources, using FastAPI, React and pgvector, with a pytest evaluation harness reporting \[X\]% answer accuracy.

**Be ready to answer**

- How did you chunk the labels, and why?
- What failed at first, and how did you fix it?
- How do you know it works?
- Which parts did you write yourself, and which came from the course?

**What it won't prove:** production experience, safety for real medical use, or finance and telecom knowledge. It also won't remove the seniority concern on junior postings, so a short cover note explaining the move to LLM engineering would help.
