# Uploading jstMyRB to Agensi

You upload the **skill**, not the web app. Everything is ready in this folder:

| File | Use |
| --- | --- |
| `release/jstmyrb-1.1.0.zip` | The file to upload. Do not unzip or rename its contents. |
| `listing/logo.png` | Logo, 512 × 512 |
| `listing/1-…png`, `2-…png`, `3-…png` | Screenshots |

Agensi's pages could not be opened while this guide was written. The steps come from its public documentation and your emails, so a button may be named slightly differently.

## Steps

1. **Try it once yourself.** Unzip a copy into your agent's skills folder (for Claude Code, `~/.claude/skills/`), start a new session and say: "Build a sample resume with jstmyrb for a backend engineer role." Check the PDF.
2. **Sign in** at agensi.io.
3. **Turn on Creator Mode**: Dashboard, Settings, Creator Mode.
4. **Fill in your creator profile.** Put the GitHub repository link here. It is the only place it may appear, because listings cannot link to other websites.
5. **Open the submission form**: agensi.io/sell, or "Submit a Skill" in the creator dashboard.
6. **Upload** `release/jstmyrb-1.1.0.zip`. Name, summary, tags, keywords and use cases may fill in by themselves.
7. **Check or paste the fields** from the next section.
8. **Price: Free.** You do not need Stripe or payout details for a free listing.
9. **Tools: select none.** The skill needs none, and Agensi's paid tools would by default spend the buyer's credit without asking.
10. **Add the logo and screenshots**, then submit.
11. **Wait for review.** There is an automated security scan, then a person. Published estimates range from a few hours to two days. If it is sent back, the reason is given: fix it, raise the version, and upload again.
12. **After approval**, install it from your own listing and run the sample once more. Then reply to Joeri with the link.

## Text for the form

**Name**

```
jstMyRB: One-Page Resume Builder
```

**Summary**

```
Tailor a one-page resume PDF to any job from a career vault on your own machine. Ranks your work against the job, fits the page exactly, scores the result and refuses figures that are not in your history.
```

**Category**: the closest to careers, writing or productivity.

**Description**

```
Keep your whole career in one local file, then ask your agent for a resume that fits the job in front of you.

What it does
- Keeps a career vault: a JSON file on your computer with every role, project and skill, each with up to three bullets.
- Ranks your experience and projects against a job description with BM25 and shows which of the job's keywords you are missing.
- Builds a one-page resume as a PDF with selectable text, plus an HTML version you can edit. It chooses the type size and the number of bullets so the page is full but never spills over, and tells you what it cut.
- Offers five templates, your own accent color, custom sections and an optional second page. Also writes Word, plain text, Markdown and JSON Resume files.
- Checks bullets against the XYZ pattern: what you did, the result, and how.
- Scores the resume with a transparent checklist. Real applicant tracking systems do not publish their scores, so treat it as advice.

It will not make things up
When your agent rewrites a bullet, the script compares every figure with your vault. If a number is not there, the build stops and says so.

Private by design
Your own agent does the thinking, so no extra API key is needed. The scripts run locally, use only the Python standard library and make no network calls.

Try saying
- "Turn my old resume into a career vault."
- "Tailor my resume to this job description."
- "Which keywords in this job am I missing?"
- "Make these bullets stronger without making anything up."

Requirements
Python 3.8 or newer. Nothing to install.

Limits
The PDF uses a standard Western font. For other scripts, print the HTML version. Cover letters and job search are not included.

Created by Debanjan Kakati. The original project is open source under the MIT License, which is included with the skill.
```

**Tags**

```
resume, cv, job-search, career, ats, pdf
```

**Keywords**

```
resume builder, tailor resume to job description, one page resume, ats resume checker, resume bullet points, xyz resume format
```

**Use cases**

```
Tailor a resume to a job description
Fit a resume on exactly one page
Turn an old resume into a reusable career vault
Check which job keywords a resume is missing
Rewrite weak bullets without inventing numbers
```

**Compatibility, if asked**: any agent that reads SKILL.md and can run Python 3.8+. Windows, macOS and Linux. No API keys, no network access.

**What changed in this version**: `First release.` If you already uploaded 1.0.0, add 1.1.0 as a new version of the same listing and use:

```
Five templates with your own accent color, optional two-page resumes, Word, plain text, Markdown and JSON Resume export, JSON Resume import, custom sections, and control over section order and headings.
```

## What Joeri agreed to

- A free listing of your own MIT project, under your own account, is fine.
- The MIT licence is untouched. Agensi receives a non-exclusive licence to its copy.
- Attribution and a licence note in plain text are fine in the description. Links are not.
- If you later make it paid, existing users would need to buy it.

## Releasing an update

1. Change the files in `skill/jstmyrb/`.
2. Raise `version` in `SKILL.md` and `__version__` in `scripts/jstmyrb_core/__init__.py`.
3. Run `python skill/build_zip.py`. It checks the upload rules and writes the new zip.
4. Upload the zip as a new version of the listing.
