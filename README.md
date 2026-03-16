# Sentinel: Autonomous AI Inbox Engine 🤖✉️

Sentinel is an autonomous, persistent AI assistant engineered to run locally, interact with your Gmail inbox, browse the web, and execute tools via a robust ReAct (Reasoning and Acting) loop. It connects via Telegram for a smooth Mobile/Desktop chat experience and is powered by **Groq** (LLaMA 3 models) for near-instant inference.

## 🌟 Core Features

- **Autonomous Email Management (Phase 1 & 2):**
  - **Universal Search:** Uses standard Gmail syntax (`is:unread`, `from:boss@company.com`) to filter, read, and summarize emails.
  - **Drafting:** Composes emails and securely saves them to your Drafts folder for review.
  - **Sending (HITL):** Capable of sending emails directly—but strictly guarded by a **Human-in-the-Loop (HITL)** approval prompt in Telegram.
- **Web Browsing & Interaction:** Uses Playwright to navigate pages, extract DOM maps, type text, and click elements autonomously.
- **Persistent Memory:** SQLite-backed long-term memory with automatic background compaction to prevent context window overflow.
- **Proactive Engagement:** Uses APScheduler to wake up every 30 minutes, check its environment (or emails), and proactively message the user if needed.
- **Local Execution Jail:** File operations are strictly confined to the `/workspace` directory, ensuring system safety.

---

## 🏗️ Architecture Stack

- **LLM Engine:** Groq API (LLaMA 3.1 8B for fast tool calling, LLaMA 3.3 70B for deep follow-ups).
- **Communication:** Telegram Bot API (`python-telegram-bot` v20+).
- **Email API:** Google Workspace Gmail API (`google-api-python-client`).
- **Web Automation:** Playwright (Chromium).
- **Database:** SQLite3 (`memory.db`), running optimally with WAL mode.
- **Deployment:** Docker & Docker Compose.

---

## 🚀 Quick Setup & Onboarding

If you are collaborating on or deploying this repository, follow these steps strictly.

### 0. Clone the Repository
```bash
git clone https://github.com/1gnoxx/sentinel.git
cd sentinel
```

### 1. Prerequisites
- Docker and Docker Compose installed.
- A Groq API Key.
- A Telegram Bot Token (from [@BotFather](https://t.me/botfather)).
- Your personal Telegram User ID (from [@userinfobot](https://t.me/userinfobot)).
- Google Cloud Console Project with the **Gmail API** enabled.

### 2. Configure Environment Variables
Create a `.env` file in the root directory:

```env
GROQ_API_KEY=your_groq_key_here
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_USER_ID=your_numerical_telegram_id
WORKSPACE_DIR=/app/workspace
```
*(Note: Do not commit `.env`. It is ignored in `.gitignore`.)*

### 3. Setup Gmail Authentication
Sentinel requires OAuth 2.0 to access your Gmail. 

1. Go to Google Cloud Console → API & Services → Credentials.
2. Create an **OAuth 2.0 Client ID** (Type: Desktop App).
3. Download the JSON file and rename it to `credentials.json`. Place it in the root directory.
4. **First-time Auth:** Run the local helper script to generate your token:
   ```bash
   pip install google-auth-oauthlib google-api-python-client
   python auth_gmail.py
   ```
5. A browser window will open. Log in with the Google Account you want Sentinel to manage. 
6. This generates `token.json` in your root directory. 

*(Note: Both `credentials.json` and `token.json` are ignored in `.gitignore` to prevent credential leaks).*

### 4. Build and Run
Deploy Sentinel using Docker Compose. The `Dockerfile` handles installing all Python dependencies and Playwright browsers.

```bash
docker compose up --build -d
```

To view the live logs:
```bash
docker compose logs -f
```

---

## 🧠 The ReAct Loop & HITL

Sentinel operates on a strict ReAct loop configured in `main.py`.

1. **User Request:** Arrives via Telegram.
2. **Context Assembly:** SQLite history is fetched and prepended to the system prompt (`SOUL.md`).
3. **Tool Execution:** The LLM decides to call a tool (e.g., `search_emails`, `web_search`).
4. **HITL Intercept:** If the tool is in the `DANGEROUS_TOOLS` list (like `send_email` or `write_local_file`), execution halts.
5. **Approval Flow:** A Telegram message with an Inline Keyboard (Approve/Deny) is sent to the user.
   - **Approve:** The tool executes and the loop continues.
   - **Deny (Fallback):** For `send_email`, a denial safely routes the parameters to `draft_email` instead, saving the work without sending it.

---

## 🛡️ Security Policies

- **Never commit `.env`, `credentials.json`, `token.json`, or `memory.db`.**
- **Workspace Jail:** Any new file operations in `skills/system_ops.py` must use `get_safe_path` to ensure they do not escape the designated `/workspace` directory.
- **HITL Enforcement:** Never remove `send_email` or `write_local_file` from the `DANGEROUS_TOOLS` array in `executor.py`. Autonomous destructive actions are strictly prohibited.
