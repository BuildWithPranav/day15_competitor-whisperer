# 🕵️ Competitor Whisperer

> **An autonomous competitive intelligence platform that monitors competitor websites, hiring activity, GitHub development, and advertising signals — then uses AI to predict their next strategic moves and deliver a Monday-Morning War-Room Briefing directly to Slack.**

---

## 📸 Overview

Most companies react to competitors after the market has already moved.

**Competitor Whisperer** continuously tracks public signals across the internet, identifies meaningful changes, analyzes what those changes imply, and generates actionable intelligence before your competitors make their next move.

Instead of manually checking websites, job boards, GitHub repositories, and ad libraries every week, Competitor Whisperer acts as a dedicated intelligence analyst that never sleeps.

Every run produces:

* Strategic competitor summaries
* Newly detected market signals
* Predicted future initiatives
* Threat assessments
* Recommended counter-actions
* Executive-ready Slack briefings

---

# 🏗️ Architecture

```text
┌─────────────────────────────────────────────────────────────┐
│                    Competitor Targets                       │
│                                                             │
│  Websites • GitHub • Job Boards • Ad Libraries             │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                 Parallel Intelligence Engine               │
└──────────────────────────┬──────────────────────────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        ▼                  ▼                  ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│ Website Scan │  │ Hiring Scan  │  │ GitHub Scan  │
│              │  │              │  │              │
│ Page Changes │  │ New Roles    │  │ Commits      │
│ Pricing Diff │  │ Hiring Trends│  │ Releases     │
│ Meta Tags    │  │ Team Growth  │  │ Tech Shifts  │
└──────────────┘  └──────────────┘  └──────────────┘
                           │
                           ▼
                 ┌──────────────────┐
                 │ Ad Intelligence  │
                 │ Meta Ad Library  │
                 └──────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                    Signal Analysis Layer                    │
│                                                             │
│  Detect Changes • Compare History • Generate Signals        │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                AI Intelligence Synthesizer                  │
│                                                             │
│  Executive Summary                                          │
│  Threat Assessment                                          │
│  Predicted Competitor Moves                                 │
│  Strategic Recommendations                                  │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                    Slack War-Room Briefing                  │
└─────────────────────────────────────────────────────────────┘
```

---

# 🤖 How It Works

## 1. Collect Intelligence

The system scans multiple public intelligence sources:

### 🌐 Website Monitoring

Tracks:

* Homepage messaging changes
* Pricing page modifications
* Product launches
* New feature announcements
* Meta tag updates
* Positioning shifts

### 💼 Hiring Intelligence

Monitors:

* Greenhouse boards
* Lever boards

Identifies:

* AI hiring pushes
* Enterprise sales expansion
* New product teams
* Geographic expansion signals

### 💻 GitHub Intelligence

Tracks:

* New repositories
* Releases
* Commit velocity
* Technology stack shifts
* Open-source initiatives

### 📢 Ad Intelligence

Monitors:

* Meta Ad Library
* Messaging changes
* New campaign themes
* Offer positioning

---

## 2. Detect Meaningful Changes

Each new snapshot is compared against historical data stored locally.

The platform identifies:

* What's changed
* When it changed
* Why it matters

Noise is filtered out so only meaningful signals move forward.

---

## 3. Predict Competitor Strategy

The AI layer synthesizes all collected evidence and answers questions like:

* Are they moving upmarket?
* Are they building AI products?
* Are they entering new markets?
* Are they raising enterprise focus?
* Are they launching a new product soon?

The result is a structured intelligence report rather than a collection of raw observations.

---

## 4. Deliver Actionable Briefings

The final report is automatically formatted into a:

# Monday Morning War-Room Briefing

Including:

* Executive summary
* Threat levels
* Key competitor moves
* Supporting evidence
* Recommended actions

Delivered directly to Slack.

---

# 📁 Project Structure

```text
competitor-whisperer/
│
├── src/
│   └── competitor_whisperer/
│       │
│       ├── pipeline.py
│       ├── briefing.py
│       ├── models.py
│       ├── config.py
│       ├── store.py
│       │
│       ├── collectors/
│       │   ├── website.py
│       │   ├── jobs.py
│       │   ├── github.py
│       │   └── ads.py
│       │
│       ├── analysis/
│       │   ├── analyzer.py
│       │   └── roles.py
│       │
│       └── notify/
│           └── slack.py
│
├── tests/
├── config.example.yaml
├── .env.example
├── Dockerfile
├── pyproject.toml
└── README.md
```

---

# ⚡ Quick Start

## 1. Clone Repository

```bash
git clone <repo-url>
cd competitor-whisperer
```

## 2. Install

```bash
python -m venv .venv

source .venv/bin/activate
# Windows:
# .venv\Scripts\activate

pip install -e .
```

---

## 3. Configure

```bash
cp config.example.yaml config.yaml
cp .env.example .env
```

Add:

```env
OPENAI_API_KEY=
SLACK_WEBHOOK_URL=
GITHUB_TOKEN=
META_AD_LIBRARY_ACCESS_TOKEN=
```

---

## 4. Dry Run

```bash
whisperer run --dry-run
```

Runs the complete pipeline without external dependencies.

---

## 5. Production Run

```bash
whisperer run
```

Pipeline:

```text
Collect
   ↓
Analyze
   ↓
Generate Intelligence
   ↓
Create Briefing
   ↓
Send To Slack
```

---

# 📡 Intelligence Sources

| Source     | Purpose                       |
| ---------- | ----------------------------- |
| Websites   | Product & positioning changes |
| GitHub     | Engineering activity          |
| Lever      | Hiring signals                |
| Greenhouse | Hiring signals                |
| Meta Ads   | Marketing intelligence        |

---

# 📊 Example Output

```json
{
  "executive_summary": "Competitor A is aggressively moving toward enterprise customers.",
  "predicted_moves": [
    "Launch enterprise tier",
    "Expand AI feature suite"
  ],
  "evidence": [
    "New Enterprise pricing page",
    "Hiring VP Enterprise Sales",
    "AI Engineering positions opened"
  ],
  "threat_level": "HIGH",
  "recommended_actions": [
    "Accelerate enterprise roadmap",
    "Strengthen customer retention"
  ]
}
```

---

# ⚙️ Configuration

Example:

```yaml
enabled_sources:
  - website
  - github
  - jobs
  - ads

request_delay: 1.0

openai_model: gpt-4o-mini
```

Each competitor can have:

```yaml
website_targets:
github_targets:
jobs_targets:
ads_targets:
```

allowing fully customized monitoring.

---

# 🚀 Production Roadmap

### Phase 1 — Intelligence Engine

✅ Website Monitoring

✅ GitHub Tracking

✅ Job Board Tracking

✅ Meta Ad Monitoring

✅ Slack Briefings

---

### Phase 2 — Agency Ready

* Multi-client support
* Scheduled monitoring
* Historical trend analysis
* Competitor scorecards
* Alert thresholds

---

### Phase 3 — SaaS Platform

* Team dashboards
* Competitor watchlists
* Custom AI analysts
* Email + Slack delivery
* Executive reporting

---

# 🛠 Built With

* FastAPI
* OpenAI GPT-4o
* Python 3.11+
* HTTPX
* Pydantic v2
* SQLite
* Slack Webhooks
* Structlog
* GitHub API
* Meta Ad Library API

---

# 🎯 Ideal For

* Startups
* Product Teams
* Founders
* Growth Teams
* Agencies
* Venture Studios
* Competitive Intelligence Teams

---

**Built to answer one question:**

> *"What are our competitors doing today that will affect us tomorrow?"*

**Competitor Whisperer turns public signals into strategic advantage.**
--- 

*Day 15/27 — Built by Pranav | IIT Kharagpur · AI Automation Agency*
