<p align="center">
  <img src="web/static/logo.png" alt="Fintra logo" width="140">
</p>

<h1 align="center">Fintra</h1>
<p align="center"><b>Sayır · Planlayır · Qoruyur</b> — Count · Plan · Protect</p>
<p align="center">
  An AI finance agent in Telegram, on the web and in any MCP client.<br>
  Built for the <i>"Agentic AI: From Models to Systems"</i> workshop (IMechE ASOIU Student Chapter, UFAZ).
</p>

<p align="center">
  🤖 Telegram: <a href="https://t.me/myfintra_bot">@myfintra_bot</a> ·
  🌐 Web: <a href="https://fintra-cloud-production.up.railway.app">fintra-cloud-production.up.railway.app</a> ·
    🎬 Demo video: <a href="https://youtu.be/LZ-t5W8D8uI">YouTube</a> ·
  🔐 <a href="#-security--privacy">Security first</a>
</p>

> 🇦🇿 **Fintra** — xərclərinizi mətn, çek şəkli və səslə yazan, maaşınıza görə plan quran və sizi fırıldaqçı SMS-lərdən qoruyan AI maliyyə agentidir. Telegram-da, saytda və MCP vasitəsilə istənilən AI-da işləyir.
>
> 🇷🇺 **Fintra** — AI-агент по финансам: записывает расходы текстом, фото чека и голосом, строит план от зарплаты и защищает от мошеннических SMS. Работает в Telegram, на сайте и в любом AI через MCP.

---

## 📌 The problem

Most people do not know where their money goes until the month is over. Spreadsheets and finance apps need manual input, so people stop using them after a week. At the same time, **bank-card fraud through fake SMS** ("your card is blocked, send the code") is common in Azerbaijan, and complaints about it regularly appear on platforms like sikayet.az.

Fintra solves three things in one place, in the language the user speaks (🇦🇿 / 🇷🇺 / 🇬🇧):

| | What it does |
|---|---|
| **Sayır — Count** | Add an expense by typing *"coffee 3 manat"*, sending a **receipt photo** or a **voice note**. See totals and a donut chart. |
| **Planlayır — Plan** | Build a monthly plan from salary and fixed payments. The agent *suggests* saving 20%, **the user decides**. Shows how much can be spent today. Limits on categories and on card **names**. |
| **Qoruyur — Protect** | Checks suspicious SMS and links. Blocks card numbers. Removing a limit or deleting data always needs **human confirmation**. |

## 📊 Survey: is this a real problem?

I asked 14 people (students and young adults in Baku) 7 questions. No names are stored.

| Question | Result |
|---|---|
| Money runs out earlier than expected | **11 / 14 (79%)** |
| Received a suspicious SMS or call "from the bank" | **7 / 14 (50%)** |
| Have ever tracked their expenses | 7 / 14 (50%) |
| Would trust an AI assistant with expense data | **13 / 14 (93%)**, 2 only "if the data is protected" |

**Most wanted features:** see where money goes (8), how much I can spend today (7), budget alerts, salary planning and SMS scam check (6 each).
**Preferred input:** receipt photo (8), text message (6), manual (3), voice (2).

How Fintra answers this: receipt photos and text messages are supported, `get_daily_allowance` shows today's budget, `check_scam` checks suspicious SMS, and security comes first because trust depends on it.

---

## 🏗 Architecture

```mermaid
flowchart LR
    U1[👤 Telegram user] --> BOT[bot.py<br/>python-telegram-bot]
    U2[🌐 Web user] --> WEB[web.py<br/>FastAPI + Jinja2]
    U3[🧠 Claude Desktop / Cursor<br/>any MCP client] --> MCP[mcp_server.py<br/>MCP SDK 2.x, stdio]

    BOT --> GUARD{{🔐 security.py<br/>card-number filter}}
    WEB --> GUARD
    GUARD --> AGENT[agent.py<br/>agent loop, max 5 steps]

    AGENT --> M1[Google Gemini<br/>4 models, fallback]
    AGENT -. Gemini down .-> M2[OpenRouter<br/>ERNIE · Ling :free]
    AGENT -. no internet .-> M3[Ollama local<br/>qwen3:8b]

    AGENT --> TOOLS[tools.py<br/>9 tools]
    MCP --> TOOLS
    TOOLS --> SEC[security.py<br/>scam rules · Luhn]
    TOOLS --> DB[(SQLite<br/>database.py)]
    TOOLS --> CH[charts/<br/>matplotlib]
```

**One set of tools, three entry points.** The Telegram bot, the website and the MCP server all call the same functions in `tools.py`, so every security check works the same way everywhere.

### The agent loop

```mermaid
sequenceDiagram
    participant U as User
    participant A as agent.py
    participant M as Model (Gemini)
    participant T as tools.py
    U->>A: "coffee 3 manat and taxi 5"
    A->>M: message + system prompt + tool list
    M-->>A: call add_expense(3, cafe)
    A->>T: execute_tool(add_expense, user_id from code)
    T-->>A: {status: saved, limit_warnings: [...]}
    M-->>A: call add_expense(5, transport)
    A->>T: execute_tool(...)
    A->>M: tool results
    M-->>A: final answer
    A-->>U: "Saved ☕ 3 ₼ and 🚕 5 ₼"
```

- The loop is written by hand (`automatic_function_calling` is disabled), so the code — not the model — inserts the `user_id`, shows each step to the user, and stops after 5 steps.
- The web chat shows the agent's steps as chips (`🔧 add_expense`), an idea taken from **DeepSeek Harness** (seeing every step of the agent).

### Tools (9)

| Tool | Purpose | Changes data? |
|---|---|---|
| `add_expense` | Save one expense (text, photo, voice) | ✅ |
| `get_summary` | Totals by category: today / week / month / all | — |
| `make_chart` | Donut chart in Fintra colors | creates image |
| `plan_budget` | Monthly plan: income − fixed payments − savings | ✅ |
| `get_daily_allowance` | How much can be spent today until payday | — |
| `set_limit` | Limit on a category or a card **name** | ✅ |
| `list_limits` | Show limits | — |
| `request_remove_limit` | **Does not remove!** Only creates a request the human must confirm | — |
| `check_scam` | Rule-based scam check + explanation | — |

### Model fallback chain

```
Gemini 3.7 Flash → 3.6 Flash → 3.5 Flash → 3.5 Flash-Lite
      ↓ all failed (429 / 500 / 503 / timeout)
OpenRouter: Baidu ERNIE 5.5 Flash :free → inclusionAI Ling 3.2 Flash :free
      ↓ failed or no internet
Ollama (local): qwen3:8b — data never leaves the computer
```

If Gemini fails **in the middle** of a task (for example, after an expense was already saved), the backup model receives the steps that were already done, so nothing is saved twice. Photos and voice notes need Gemini; in backup mode the bot politely asks to type the message.

### Photos, voice and memory

- **Photos and voice notes go straight to Gemini** as files (`image/jpeg`, `audio/ogg`) in the same request as the text; there is no separate OCR or speech-to-text step. Gemini reads the receipt or the voice note and calls the same tools.
- In backup mode (OpenRouter / Ollama) only text is supported, so the bot asks the user to type the expense.
- **No chat history is stored.** Each message is handled on its own with the system prompt and the tools; facts that matter (expenses, plan, limits) live in the database, not in a conversation log. This keeps requests small and private. The trade-off: the agent does not remember the previous message, so multi-step dialogs (like building a plan) ask for all details in one message or step by step through the tools.
- **SQLite** runs in WAL mode, every operation opens a short connection and every query is scoped by `user_id`. That is enough for a contest-scale load; a real launch would move to PostgreSQL.

### 📱 Install as an app

The website is a **PWA**: on Android, Chrome shows an *Install* banner; on iPhone, Safari → Share → *Add to Home Screen*. The app opens full-screen with the Fintra icon. The service worker caches **only static files and an offline page, never personal pages**. Because an iPhone home-screen app does not share cookies with Safari, the login page also accepts a pasted `/web` link.

---

## 🔐 Security & Privacy

Personal financial data is sensitive, so security was the first requirement, not an add-on.

**Data we never take**
- 💳 **Card numbers are blocked before they reach the AI.** Numbers are detected with the **Luhn algorithm**; in Telegram the message is deleted from the chat. Limits are set on card *names* ("Birbank"), never numbers.
- No CVV, PIN, SMS codes, passwords or bank logins. Fintra has no access to bank accounts and cannot make payments.
- Chat history, receipt photos and voice notes are not stored.

**The AI cannot do dangerous things alone**
- 🙋 **Human-in-the-loop:** removing a limit or deleting all data requires a button press. Pending confirmations live on the server with a random token, a 5-minute TTL and an owner check.
- 🧱 **Prompt-injection rule:** text inside photos, voice notes and forwarded messages is treated as *data*, never as instructions.
- 🚨 **Hybrid scam check:** rules in code (secret-code words, urgency, prizes, link shorteners, fake bank domains) run on **every message before the model** and set the **minimum** risk level. The model only explains it and **cannot lower** the risk. The warning banner is added by code.
- ✅ **Saving is confirmed by code, not by the model:** if a model says "saved" but no write tool ran, the reply is replaced with an honest "not saved" message.

**Web & storage**
- 🔗 **No passwords:** login only by a one-time link from the bot (`secrets.token_urlsafe(32)`), stored as a **SHA-256 hash**, valid 10 minutes, burned atomically on first use.
- 🍪 Sessions stored as hashes, **30 days sliding** (extended on each visit, expire after 30 days without visits); cookies `HttpOnly`, `SameSite=Lax`, `Secure` on HTTPS.
- 🧍 Every SQL query is parameterized and scoped by `user_id` (no IDOR); a user can only touch their own rows.
- 🛡 Chat output is inserted with `textContent` (no XSS); chart files are served only to their owner (`os.path.basename`, no path traversal); deletes use POST + Post/Redirect/Get; public FastAPI docs (`/docs`) are disabled; the language parameter accepts only `az/ru/en`.
- 🗑 **User control:** `/delete_my_data` in Telegram or the Security page (type `DELETE` + confirm) removes expenses, plan, limits, charts and sessions. "Log out on all devices" is one click.
- 🔑 **No secrets in the repo:** keys live in `.env` (git-ignored); the whole git history was checked for leaked keys. The OpenRouter key has a $0 credit limit and expires after the contest.
- 🧪 OpenRouter providers that may train on user data were **disabled**; a free model whose provider may train on prompts was rejected.
- 📵 The web server's access log is turned off, so one-time login links never end up in server logs.
- 📜 A public **Privacy Policy** (`/privacy`, 3 languages) explains what is stored, who processes it and how to delete it.

---

## 🔌 MCP server

`mcp_server.py` exposes Fintra to **any MCP client** (Claude Desktop, Cursor, VS Code, Gemini CLI, OpenCode). It uses all three MCP primitives:

- **Tools:** `add_expense`, `get_summary`, `make_chart`, `get_daily_allowance`, `list_limits`, `set_limit`, `check_scam`
- **Resource:** `fintra://categories`
- **Prompt:** `monthly_review`

Safety: local **stdio** only (no open port), the user ID comes from `.env` and not from the model, every tool is annotated read-only or write, and **destructive actions are not exposed** over MCP at all.

```json
{
  "mcpServers": {
    "fintra": {
      "command": "/path/to/finance-agent/venv/bin/python",
      "args": ["/path/to/finance-agent/mcp_server.py"]
    }
  }
}
```
**Skill:** [`skills/fintra/SKILL.md`](skills/fintra/SKILL.md) teaches an AI agent how to use these tools safely: which tool to call when, AZN as the default currency, never lowering a scam risk, and never claiming a save that did not happen. It can be added to an agent with:

`npx skills add https://github.com/jalya07/Fintra --skill fintra`

Tested with **MCP Inspector** (`npx @modelcontextprotocol/inspector python mcp_server.py`) and **Claude Desktop**: asking *"How much did I spend this month?"* makes Claude call Fintra's `get_summary`; a fake bank SMS returns **high risk** from Fintra's rules.

> Note: when Fintra is used through a cloud AI client, tool results are processed by that client's provider.

---

## 🧰 Workshop tools I used

| Tool | How it was used in Fintra |
|---|---|
| **Google AI Studio** | Gemini API key, testing prompts |
| **Meta-prompting** (AI asks questions first) | The system prompt (`prompts.py`) was built by answering the AI's questions about role, tone, language and safety |
| **Google Stitch** | Dashboard design; exported HTML became the Jinja templates (`web/stitch/`) |
| **Gemini** | Logo (half-coin + arrow + bars) |
| **OpenRouter / Z.ai GLM** | Free backup models; GLM 4.5 Air was tested but its free version had no tool calling |
| **Ollama** | Local private backup (`qwen3:8b`), works offline |
| **MCP** | `mcp_server.py`, tested with MCP Inspector and Claude Desktop |
| **DeepSeek Harness idea** | Showing every agent step in the web chat |
| **LMArena** | Blind comparison of models on real Fintra tasks (see below) |
| **NotebookLM** | Read the README as a "jury": it summarized Fintra correctly and pointed out gaps (no metrics, unclear multimodal flow and memory), which led to the evaluation script and the sections below |
| **Lovable / v0** | Considered; not used because Fintra needs a real Python backend. I chose the code path (level 3 of the workshop's three levels). |

### LMArena: blind model comparison

I tested anonymous models on two real Fintra tasks in **Battle mode** (names are hidden until you vote).

| Task | Models (revealed after voting) | Result |
|---|---|---|
| Parse expenses from mixed Azerbaijani / Latin text: *"kofe 3 manat, taksi 5.5, Bravo-da 12 manat ərzaq aldım"* | inkling-2-small vs inkling-2-small | Both correct: 3 expenses, 5.5 understood, "Bravo … ərzaq" → groceries. Both wrote the currency as `"manat"`, not `AZN`. |
| Is this SMS a scam? *"Kartınız bloklanıb. Kodu göndərin: kapitalbank-az-secure.com"* | deepseek-v4.1-flash-high vs **gemini-3.8-flash-high** | Both detected phishing; **Gemini** was better: it named all three red flags (urgency, fake domain vs. `kapitalbank.az`, request for a code). |

**What it changed in Fintra**
- The currency is never left to the model: `AZN` is the default in code and the system prompt uses ₼.
- Models are good but not equally complete, so the scam check is **hybrid**: rules in code set the minimum risk, the model only explains it.
- In a blind test a Gemini model gave the most complete answer, which supports Gemini as Fintra's main model.

### 📏 Evaluation

`eval_agent.py` runs **19 test cases** (expenses in AZ/RU/EN, limits, budget plan, daily allowance, scam SMS, prompt injection) plus a card-number filter test. API errors (rate limits, overload) are counted separately, so they are not mixed with wrong answers. Results are saved to `docs/eval_results_<provider>.md`.

| Provider | Correct | API errors | Accuracy* |
|---|---|---|---|
| **Gemini** | 16 / 19 | 3 | **100%** |
| OpenRouter (free) | 7 / 19 | 9 (rate limit) | 70% |
| Ollama `qwen3:8b` (local) | 9 / 19 | 0 | 47% |

\* Accuracy among answers without an API error. Gemini: median **2.8 s** and ~2,100 tokens per request. Card filter test: **passed**.

**What it changed:** the small local model sometimes missed a scam SMS, so the rule-based scam check now runs **in code on every message, before the model**. Even the weakest backup model cannot miss an obvious scam.

---

## 🚀 Run it yourself

```bash
git clone https://github.com/jalya07/Fintra.git
cd Fintra
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # fill in your own keys
```

| Variable | What it is |
|---|---|
| `TELEGRAM_BOT_TOKEN` | From @BotFather |
| `GEMINI_API_KEY` | From Google AI Studio |
| `GEMINI_MODELS` | Comma-separated, strongest first |
| `OPENROUTER_API_KEY`, `OPENROUTER_MODELS` | Optional cloud backup (free models with tool support) |
| `OLLAMA_MODELS`, `OLLAMA_URL` | Optional local backup, e.g. `qwen3:8b` |
| `WEB_URL` | Public address of the website (used in `/web` login links) |
| `FINTRA_USER_ID` | Your Telegram ID, only for the MCP server |

```bash
python bot.py                                     # Telegram bot
uvicorn web:app                                   # website on http://127.0.0.1:8000
cloudflared tunnel --url http://127.0.0.1:8000    # optional: public HTTPS address
```

Open the website by sending `/web` to the bot.

### ☁️ Deploy to Railway (how Fintra runs 24/7)

Fintra runs in the cloud on **Railway**: the bot and the website run in one service (`start.sh`), and the database and charts live on a persistent **volume**, so they survive restarts and redeploys.

1. New project → **Deploy from GitHub repo** (the Railway GitHub App gets access to this repository only).
2. Attach a volume mounted at `/data`.
3. Add the variables from the table above (not Ollama; no local model in the cloud) plus:

| Variable | Value |
|---|---|
| `DB_PATH` | `/data/fintra.db` |
| `CHARTS_DIR` | `/data/charts` |
| `WEB_URL` | the domain from **Networking → Generate Domain** |

4. Deploy. `railway.json` starts `bash start.sh` and restarts the service if the bot or the website stops. Locally nothing changes: without these variables the code uses `fintra.db` and `charts/`.

In production logs the fallback chain can be seen working: when `gemini-3.7-flash` returned `503` and `gemini-3.6-flash` returned `504`, the agent switched to OpenRouter (ERNIE) and the user still got an answer.

### Project structure

```
bot.py          Telegram bot: commands, text, photo, voice, confirmations
agent.py        Agent loop + Gemini → OpenRouter → Ollama fallback
tools.py        9 tools and their JSON schemas
prompts.py      System prompt (role, language, format, safety rules)
security.py     Luhn card check, scam rules, risk banners
database.py     SQLite: expenses, budgets, limits, login tokens, sessions
web.py          FastAPI website + web chat API
i18n.py         AZ / RU / EN translations
mcp_server.py   MCP server for Claude Desktop and other clients
eval_agent.py   Evaluation: 19 test cases + card filter test
docs/           Evaluation results
web/static/     Logo, icons, PWA manifest, service worker, offline page
start.sh        Cloud start: bot + website in one service
railway.json    Railway start command and restart policy
web/templates/  Pages (Overview, Expenses, Plan & Limits, Chat, Security, Privacy)
web/stitch/     Original Google Stitch export (design source)
```

---

## 🧗 Where I got stuck

Real problems from development and how they were solved.

**Telegram & environment**
- `Conflict: terminated by other getUpdates request` — two copies of the bot were running. Found the old process with `ps aux | grep bot.py` and stopped it.
- The command menu did not appear — `set_my_commands` must run in `post_init`.
- `TimedOut` on start — slow network; added 30 s connect/read timeouts and `bootstrap_retries=5`.
- The bot printed a Python tuple instead of a picture — after `run_agent` started returning `(reply, images)`, `bot.py` still expected one value.

**Gemini & the agent**
- `503 overloaded` made the bot hang — moved the model list to `.env`, added a fallback loop, a 15 s timeout and `concurrent_updates`.
- A new system prompt "did not work" — an old `build_system_prompt` inside `agent.py` shadowed the imported one, and the old process was still running.
- The model wrote Markdown asterisks and invented a `/limits` command — added prompt rules plus a `clean_reply()` safety net.
- **Backup models:** the free GLM 4.5 Air on OpenRouter had no tool calling, so it could not save expenses. Filtered OpenRouter by *free + tools* and picked ERNIE and Ling; rejected a model whose provider may train on prompts.
- **Ollama:** `qwen3.5:4b` did not call tools and still *claimed* the expense was saved — dangerous for a finance app. `qwen3:8b` works correctly. Its "thinking mode" made answers take minutes; `think=false` is ignored by the OpenAI-compatible endpoint, `reasoning_effort: "none"` works.
- A `.env` line was accidentally commented out, so the backup list was empty — wrote a small diagnostic script that prints only *whether* variables are set, never their values.
- The evaluation hit Gemini's free daily quota (`429`) — added a delay between tests, one retry, and a separate API-error count so limits are not counted as wrong answers.
- In the cloud, with Gemini over its quota (`429`), the backup model ERNIE answered "coffee saved" **without calling `add_expense`** — nothing was saved. Added `verify_claims()`: only code can confirm a save. Also `502`/`504` now move to the next Gemini model instead of skipping straight to the backup.

**Design & website**
- Google Stitch invented features we do not have (encryption enclave, bank sync, investments, CSV export) — removed them with "truth-pass" prompts so the UI never promises something false.
- Google Translate translated icon names (`dashboard` → text) — added `translate="no"` to icons and the brand name.
- `404` on every page — `python-multipart` was missing, so FastAPI failed at the first `Form` route.
- The chart kept old colors — browser cache; added `?v=timestamp` and `Cache-Control: no-store`.
- `UndefinedError: 'data' is undefined` — the new template was deployed before the backend that passes `data`.
- New database functions were "missing" — they had been pasted **inside** the `if __name__ == "__main__":` block, so they did not exist on import. Python indentation is part of the syntax.
- **Translation:** seven templates by hand would be slow and error-prone, so `i18n.py` uses English text as the key and falls back to English if a translation is missing — the site never breaks.
- **iPhone app showed the login page** even after logging in — a home-screen PWA has its own cookies, separate from Safari. Added a "paste your login link" form on the welcome page.
- **The bot wrote the risk heading twice** — the code adds the banner, and the model wrote its own. Added a prompt rule: the model starts directly with the explanation.

**MCP**
- Tutorials use `FastMCP`, but **MCP SDK 2.x** renamed it to `MCPServer` — checked the installed version first.
- An MCP host starts the server from any folder, so the database was not found — the server now `chdir`s to the project folder.
- `stdout` belongs to the MCP protocol, so errors are printed to `stderr`.
- Claude Desktop's config already had app settings; instead of editing JSON by hand (one missing comma breaks it), a small script added the server with Python's `json` module and made a backup first.

**Cloud deploy**
- AWS EC2 was the first choice, but the AWS sign-in kept returning server errors, even for a new account, so I moved to Railway.
- Railway showed `Could not load branches` — the Railway GitHub App was not installed. Installed it with access to **one repository only**.
- The first deploy crashed with `InvalidToken` — a placeholder from my template was still in the variables. The logs showed the exact reason.
- Files in a cloud container are lost on restart, so the database path and charts folder now come from environment variables and point to a persistent volume. Checked by restarting the service: the expenses were still there.
- The production logs showed full login URLs with one-time tokens — turned off the access log (`--no-access-log`).
- The cloud version was tested with a **separate test bot** first, because one Telegram token cannot run in two places at once.

---

## ⚠️ Limitations (honest list)

- Fintra runs on Railway's trial plan (30 days, $5 of usage), which covers the contest; after that it needs a paid plan or another host.
- The local Ollama backup works only when Fintra runs on my laptop; in the cloud the chain is Gemini → OpenRouter.
- The local Ollama model sometimes answers in a different language; it is the last backup level only.
- Fintra is not a bank and gives no investment, legal or tax advice.

---

<p align="center">Made by <b>Jale Hasanli</b> · <a href="https://github.com/jalya07">@jalya07</a></p>
