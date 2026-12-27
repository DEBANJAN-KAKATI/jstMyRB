# jstMyRB

Build a tailored resume for each job from a single record of your career. jstMyRB runs on your computer and works without an account or an API key.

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

The app starts with a fictional person so you can try everything. When you are ready, choose **Import my resume** to bring in a PDF, Word or text resume, or **Start with a blank vault**.

## What it does

**Home.** Your current resume, application pipeline with next steps, vault totals, saved resumes and imports.

**Resume builder.**

- *AI tailor* reads a job description, shows which skills you have and which are missing, and picks your most relevant work, with AI or with BM25 ranking on your computer.
- *Offline custom* builds from a role button, such as Quant, SDE or Finance, or from any role you type.
- *Design & sections* has five templates, an accent color, two fonts, one or two pages, a headline and summary, and sections you can reorder, rename, hide or add.
- Choose 1, 2 or 3 points per entry, reorder entries, edit skills for one resume only, and check each bullet with the XYZ critic.
- The page is measured with real font metrics, so you see where it ends. *Fit to page* shortens it and tells you what it cut.
- Download PDF, Word, LaTeX, HTML, plain text, Markdown or JSON Resume. Save as many versions as you like.

**Career vault.** Your full history as searchable cards: experience, projects, skills, coursework, education, certifications, leadership, awards and your own sections. Import from a resume, a LinkedIn export or copied profile, public GitHub repositories, a backup or a JSON Resume file. Every change can be undone, and the last 40 versions are kept.

**Applications.** A Kanban board with six stages from Wishlist to Rejected, with interview and offer rates. Drag cards or use the stage list. Each card keeps the exact resume and letter you sent, your notes, the job link and the next date.

**Cover letter.** Drafted from your vault, edited on the page, then copied, printed, downloaded or saved with the application.

**Score.** A checklist of job keywords, measurable results, action verbs and complete sections. It is advice. No real applicant tracking system publishes its score.

## AI is optional

Add a Gemini, OpenAI or Anthropic key, or a local Ollama address, under **Set up AI**. AI can then choose and reword content, improve bullets, read job descriptions and write letters. Your vault content and the job text are sent to that provider when you use these features.

AI wording is compared with your vault. If it contains a figure that is not there, it is thrown away. Read the rest before you send it: the check covers numbers, not every claim.

## Your data

Everything is stored in `data/`, which git ignores: the vault (`resume_agent.db`, with a readable copy in `profile_store.json`) and settings, including API keys (`settings.json`). Set `JSTMYRB_HOME` to keep it somewhere else.

**Back up and sync** saves the vault, applications and saved resumes in one file, which you can restore here or on another device. The app also keeps a copy in your browser and uses it if the server loses the vault. Turn that off in the same window on a shared computer.

**Publish portfolio** commits a public copy of the vault to a GitHub repository you choose. It never includes your phone number, applications, letters, settings or entries marked private.

### Putting it on Vercel

`vercel.json` is included, but read this first: **the app has no login**. Anyone with the address can read and change the vault and use your API keys. Storage there is also temporary and is lost when the server restarts; your browser's copy brings your vault back, but do not rely on it as your only one. Use it for a demo with the sample person, or turn on Vercel's deployment protection.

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

MIT. See [LICENSE](LICENSE). The interface uses the Public Sans typeface (SIL Open Font License) and Lucide icons (ISC). Their licenses are in `static/fonts` and `static/js`.
