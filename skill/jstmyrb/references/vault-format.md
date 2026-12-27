# Vault format

`career_vault.json` is one JSON object. Every section is optional except `personal_info.name` and at least one experience or project. Unknown fields are kept and ignored. A backup exported from the jstMyRB web app works as a vault without changes.

## Sections

| Section | Shape |
| --- | --- |
| `personal_info` | Object: `name`, `email`, `phone`, `location`, `linkedin`, `github`, `website`, and optionally `headline` and `summary`, shown on every resume |
| `education` | List: `institution`, `degree`, `duration`, `gpa`, `location` |
| `skills` | Object: group name to list of skills |
| `coursework` | Object: group name to list of courses |
| `experiences` | List: `id`, `role`, `company`, `duration`, `location`, `tags`, `bullets`, `points_tier` |
| `projects` | List: `id`, `title`, `context`, `tags`, `bullets`, `points_tier` |
| `patents_certifications` | List: `type`, `title`, `details`, `tags` |
| `pors_achievements` | List: `title`, `details`, `tags` (positions of responsibility, leadership) |
| `awards_medals` | List: `title`, `details`, `tags` |
| `other` | List: `section`, `title`, `details`, `tags`. Entries with the same `section` appear together under that heading, such as "Languages" |

## Notes

- **Order**: list experiences newest first. The resume keeps your order.
- **`id`**: a short unique name such as `exp_northwind`. Plans refer to entries by it. Missing ids are generated.
- **`bullets`**: up to three, strongest first, because the first one stays when space is short.
- **`points_tier`** (optional): separate wording for one, two and three bullets. Use it when the one-bullet version should combine several points. Without it, the first one, two or three `bullets` are used.
- **Emphasis**: `<b>...</b>` makes text bold. Everything else is shown as typed.
- **Group names**: `web_tools` is shown as "Web Tools". Names with capitals or spaces are shown as typed.
- **`gpa`**: include the scale, such as `3.7 / 4.0`. A percentage also works.

## Example entry

```json
{
  "id": "exp_harbor",
  "role": "Data Engineering Intern",
  "company": "Harbor Health Analytics",
  "duration": "May 2022 - Dec 2022",
  "location": "Remote",
  "tags": ["data"],
  "bullets": [
    "Built <b>Airflow</b> pipelines that load 14 clinic data feeds, replacing <b>11 hours</b> of manual work each week.",
    "Wrote <b>SQL</b> checks that caught <b>37</b> broken feeds before they reached the dashboard."
  ],
  "points_tier": {
    "1": ["Built and checked <b>Airflow</b> pipelines for 14 clinic data feeds, replacing <b>11 hours</b> of manual work each week."]
  }
}
```

A complete vault for a fictional person is in `examples/sample-vault.json`.
