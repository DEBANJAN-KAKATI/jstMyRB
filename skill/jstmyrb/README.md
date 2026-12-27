# jstMyRB: one-page resume builder

Tailors a one-page resume to a job, using a career history file that stays on your machine.

## Try it

Ask your agent:

- "Turn my old resume into a career vault."
- "Tailor my resume to this job description."
- "Which keywords in this job am I missing?"
- "Make these bullets stronger without making anything up."

Or run the script yourself, with a fictional person:

```
python3 scripts/jstmyrb.py init --sample
python3 scripts/jstmyrb.py build --jd examples/sample-job.txt --role "Backend Engineer"
```

The PDF is written to `resume-output/`.

## What it does

- Ranks your experience and projects against the job.
- Fits the result on exactly one A4 or US Letter page, and says what it cut.
- Writes a PDF with real, selectable text and an HTML version you can edit. Word, plain text, Markdown and JSON Resume on request.
- Offers five templates, your own accent color, and sections you can rename, reorder or add.
- Allows two pages when you ask for them.
- Refuses rewritten bullets that contain figures you never provided.
- Scores the result with a published checklist, not a black box.

## What it needs

Python 3.8 or newer. There is nothing to install, no account and no API key. The scripts read and write local files only.

## Files

| Path | Contents |
| --- | --- |
| `SKILL.md` | Instructions for the agent |
| `scripts/` | The command-line tool, plain Python |
| `references/` | Vault format, bullet guide, command reference |
| `assets/` | Empty vault template and font widths |
| `examples/` | A fictional vault, job and plan |

## Limits

- The PDF uses a standard Western font. For other scripts, print the HTML version instead.
- Keyword matching covers common skills in software, data, finance, product and engineering. For other fields it falls back to words the job repeats, and your agent can supply its own list.
- The score is a checklist, not a prediction of any employer's software.

MIT License. Copyright (c) 2026 Debanjan Kakati.
