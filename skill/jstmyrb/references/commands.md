# Command reference

Run as `python3 SKILL_DIR/scripts/jstmyrb.py COMMAND`. Add `--json` for structured output.

| Command | What it does | Options |
| --- | --- | --- |
| `init` | Creates a vault. Never overwrites a file. | `--vault PATH`, `--sample` |
| `import` | Turns a JSON Resume file into a vault. Never overwrites a vault. | the file, `--vault PATH` |
| `validate` | Lists errors and warnings. | `--vault PATH` |
| `rank` | Orders entries by fit with a job, and lists job keywords missing from the vault. | `--vault`, `--jd`, `--role`, `--company` |
| `build` | Writes the resume as PDF, HTML and JSON. | the `rank` options, plus `--plan`, `--out`, `--name`, `--paper a4` or `letter`, `--template`, `--accent #RRGGBB`, `--pages 1` or `2`, `--format docx`, `txt`, `md` or `jsonresume` (repeatable), `--no-trim` |
| `score` | Scores a resume written by `build`. | the resume's `.json` file, `--jd` |
| `critique` | Checks bullets against the XYZ pattern. | `--bullet TEXT` (repeatable), `--vault` |

`--jd -` reads the job description from standard input.

Exit codes: 0 success, 1 the vault has errors (`validate` only), 2 the command could not finish.

## Plan file

A JSON object. Every field is optional, and unknown fields are rejected so that typing mistakes are noticed.

| Field | Meaning |
| --- | --- |
| `projects` | Project ids to use, in the order to show them |
| `experiences` | Experience ids to use, in the order to show them |
| `tiers` | Number of bullets per entry, 1 to 3: `{"proj_infra": 2}` |
| `bullets` | Rewritten bullets per entry: `{"proj_infra": ["..."]}` |
| `skills` | Skill groups to show, in order |
| `summary` | One or two sentences under the header. Leave it out unless the user wants it. |
| `headline` | A short line under the name, such as the job title |
| `style` | The look and the sections, described below |
| `keywords` | Job keywords to use instead of the detected ones |

Entries named in `tiers` or `bullets` are pinned: they are never cut to save space.

### Style

```json
{
  "style": {
    "template": "modern",
    "accent": "#1746d1",
    "font": "sans",
    "pages": 1,
    "order": ["summary", "skills", "experiences", "projects", "education"],
    "hidden": ["coursework"],
    "titles": {"projects": "Selected Work"}
  }
}
```

Section keys are `summary`, `education`, `coursework`, `skills`, `experiences`, `projects`, `patents_certifications`, `pors_achievements`, `awards_medals`, and `other:HEADING` for a section of the user's own. Name every section you want to place in `order`: one you leave out stays next to its usual neighbor. Options given on the command line win over `style`.

Every number in `bullets` and `summary` is compared with the vault. The build stops if one is missing there. This check covers digits only, so check words such as "doubled" yourself.

## How the page is fitted

With two pages allowed, the same steps apply to both pages together.

1. Text is measured with the exact character widths of the PDF font.
2. The largest type size from 10.8 down to 9 points that fits is used.
3. If 9 points is still too long, entries drop to two bullets, then one, least relevant first. Next go extra rows, then the least relevant entries.
4. If there is clear space left, entries get another bullet.
5. Every cut is reported.

## How the score works

| Part | Points | Full marks when |
| --- | --- | --- |
| Keywords | 35 | Every detected job keyword appears in the resume |
| Measurable results | 25 | At least 70% of bullets have a figure |
| Action verbs | 20 | Every bullet starts with one |
| Sections | 20 | Contact details, education, bullets and skills are present |

Without a job, keywords are not scored and the other parts are scaled to 100.
