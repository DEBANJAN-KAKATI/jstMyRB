# jstMyRB

Build a one-page resume for each job from a single record of your career. jstMyRB runs on your computer and works without an account or an API key.

It comes in two forms that share the same engine:

- **The web app**, in this folder.
- **An agent skill** in [`skill/jstmyrb`](skill/jstmyrb), for Claude Code and other agents that read `SKILL.md`.

![A tailored one-page resume](skill/listing/1-one-page-resume.png)

## Start the app

You need Python 3.10 or newer.

```bash
pip install -r requirements.txt
```

```bash
python run.py
```

Your browser opens at `http://127.0.0.1:8000`. On Windows you can double-click `Start_jstMyRB.bat` instead.

The app starts with a fictional person so you can try everything. Choose **Start my own vault** when you are ready.

## What it does

**Resume.** Paste a job description and the app picks the most relevant experience, projects and skills with BM25 ranking. Choose one, two or three bullets for each entry, reorder them, and edit the wording. The page is measured with real font metrics, so you know whether it fits. If it does not, *Fit to page* shortens it and tells you what it cut. Download a PDF with selectable text, HTML or LaTeX.

**Vault.** Your full history: details, experience, projects, skills, coursework, education, certifications, leadership and awards. Import from LinkedIn's data export, public GitHub repositories or a JSON backup. Every change can be undone, and the last 40 versions are kept.

**Applications.** A board from wishlist to offer. Each card keeps the exact resume and letter you sent.

**Letter.** A cover letter drafted from your vault that you edit on the page.

**Score.** A checklist of job keywords, measurable results, action verbs and complete sections. It is advice. No real applicant tracking system publishes its score.

## AI is optional

Add a Gemini, OpenAI or Anthropic key, or a local Ollama address, under **AI settings**. AI can then choose and reword content, improve bullets, read job descriptions and write letters. Your vault content and the job text are sent to that provider when you use these features.

AI wording is compared with your vault. If it contains a figure that is not there, it is thrown away. Read the rest before you send it: the check covers numbers, not every claim.

## Your data

Everything is stored in `data/`, which git ignores: the vault (`resume_agent.db`, with a readable copy in `profile_store.json`) and settings, including API keys (`settings.json`). Set `JSTMYRB_HOME` to keep it somewhere else.

**Publish to portfolio** commits a public copy of the vault to a GitHub repository you choose. It never includes your phone number, applications, letters, settings or entries marked private.

### Putting it on Vercel

`vercel.json` is included, but read this first: **the app has no login**. Anyone with the address can read and change the vault and use your API keys. Storage there is also temporary and is lost when the server restarts. Use it for a demo with the sample person, or turn on Vercel's deployment protection.

## The skill

The skill in `skill/jstmyrb` needs only Python 3.8 and has no dependencies. To use it with Claude Code, copy that folder to `~/.claude/skills/`. To package it, run `python skill/build_zip.py`. [`skill/UPLOAD_GUIDE.md`](skill/UPLOAD_GUIDE.md) covers listing it on a marketplace.

## Tests

```bash
pip install -r requirements-dev.txt
```

```bash
python -m unittest discover -s tests
```

The browser check clicks through every feature and needs Node with Playwright:

```bash
node tests/browser/check.js
```

All tests use temporary folders and never touch your vault.

## Layout

```
run.py, server.py        start the app; the API
portfolio_routes.py      portfolio publishing and LinkedIn import
agent/                   vault, tailoring, tracker, letters, AI providers
static/, templates/      the interface; the letter page
skill/jstmyrb/           the skill, and the engine the app shares (scripts/jstmyrb_core)
skill/build_zip.py       checks and packs the skill
tests/                   unit, API and browser tests
```

## License

MIT. See [LICENSE](LICENSE).
