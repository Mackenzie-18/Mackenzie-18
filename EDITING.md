# How to edit this profile

You can do everything on github.com. No coding tools are needed.

## The basics

1. Open the file you want to change.
2. Click the pencil icon.
3. Make your change, then click **Commit changes**.

Edits to `profile.json` redraw the profile automatically. Give it a minute or two, then refresh.

## Do these first

Recruiters look for a way to reach you. In `profile.json`, under `contacts`, fill in `text` and `url`:

```json
{ "label": "Email", "text": "you@example.com", "url": "mailto:you@example.com" },
{ "label": "LinkedIn", "text": "Your Name", "url": "https://www.linkedin.com/in/your-name/" },
{ "label": "Résumé", "text": "PDF", "url": "https://example.com/resume.pdf" }
```

A contact with an empty `url` stays hidden. Anything you add here is public.

## What to edit

| I want to change... | Edit this |
|---|---|
| Name, role, introduction | `profile.json` |
| Projects, earlier work, toolkit | `profile.json` |
| Contact links | `profile.json`, under `contacts` |
| Collapsible sections and headings | `README.md` |
| Words on the portfolio page | `docs/index.html` |
| Looks of the portfolio page | `docs/style.css` (colours are at the top) |
| Colours of the profile images | `scripts/update_profile.py`, the `THEMES` block near the top |

The portfolio page has its own copy of your introduction and project descriptions in `docs/index.html`.
If you change them in `profile.json`, change them there too.

**Don't edit** anything between `START` and `END` comments, the files in `assets/`, or
`docs/data.json`. They are overwritten every day.

## Tips for profile.json

- Keep the quotes and commas exactly as they are. To put a quote mark inside text, write `\"`.
- Keep the last item in a list without a comma after it.

## Projects

Each block under `projects` becomes one entry. `card` picks its picture:

| `card` | Picture |
|---|---|
| `photos` | Your own pictures in turn. Put 16:9 `.jpg` files in `scripts/photos/` and list them under `photos`. |
| `strip` | Tall pictures side by side, without animation. Same settings as `photos`; about 276 × 720 pixels each. |
| `terminal` | Recorded Null-Delusions sessions. `sessions` picks which ones, counting from 0. |
| `tree` | The search tree in the checkers engine |

For a new project, `photos` is the one to use. It also needs `facts`: up to three numbers with a label.

When a project is online, put its address in `live`. A **Live demo** link then appears here, and a button
appears on the portfolio page.

## The Null-Delusions terminals

Both terminals replay `docs/terminal.json`, which holds real chatbot output. To record it again, run
`scripts/record_terminal.py` on your own computer (its first lines explain how).

**Never put a Gemini API key in this repository.** Everything here is public, so anyone could use your key.

## Contribution numbers

They come straight from GitHub and can't be typed in. To include work in private repositories, open your
GitHub profile, click **Contribution settings** above the calendar, and turn on **Private contributions**.
Visitors see only the counts, never the repository names.

## Turn on blog posts

Put your RSS or Atom link in `profile.json`:

```json
"blog_feed": "https://example.com/feed.xml"
```

Your five latest posts then appear by themselves. Leave it as `""` to hide the section.

## Update the page right now

Open the **Actions** tab, choose **Update profile**, then click **Run workflow**. It also runs by itself
every day.

## If something breaks

- **A red cross on the Actions tab:** open the failed run and read the last lines. The usual cause is a
  missing comma or quote in `profile.json`. Your live profile stays as it was.
- **An old image still shows:** GitHub caches images. Wait five minutes and refresh.
- **Undo a change:** open the file, click **History**, and copy back the older version.
- **Daily updates stopped:** GitHub can pause schedules in inactive repositories. Open the Actions tab
  and click **Enable workflow**.
