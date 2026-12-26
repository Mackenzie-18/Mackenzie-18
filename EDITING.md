# How to edit this profile

You can do everything on github.com. No coding tools are needed.

## The basics

1. Open the file you want to change.
2. Click the pencil icon.
3. Make your change, then click **Commit changes**.

Edits to `profile.json` redraw the images automatically. Give it a minute or two, then refresh.

## What to edit

| I want to change... | Edit this |
|---|---|
| Name, role or typing lines | `profile.json` |
| Project card text | `profile.json`, under `projects` |
| Project preview pictures | `docs/peek/`, then the `peek` name in `profile.json` |
| Where a project card links | `README.md`, under PROJECTS |
| The "About me" code | `README.md`, under MORE |
| Contact links | `README.md`, under CONTACT |
| Collapsible sections | `README.md`, under MORE |
| The interactive page | `docs/index.html` (words), `docs/style.css` (looks), `docs/app.js` (behaviour) |
| Colours | `scripts/update_profile.py`, the `THEMES` block near the top |

When you change words that appear in an image, also update that image's `alt="..."` text in
`README.md`. Screen readers use it.

**Don't edit** anything between `START` and `END` comments, the files in `assets/`, or
`docs/data.json`. They are overwritten every day.

## Tips for profile.json

- Keep the quotes and commas exactly as they are. To put a quote mark inside text, write `\"`.
- Keep the last item in a list without a comma after it.

## Add a project

1. Put a picture (`.jpg` or `.svg`, 16:9 works best) in `docs/peek/`.
2. In `profile.json`, copy a block under `projects` and change its words. `"wide": true` makes a big card.
3. In `README.md`, copy a card line under PROJECTS. The first project uses `project-1`, the second
   `project-2`, and so on, in the same order as `profile.json`.

The interactive page picks up the new project by itself.

## Contribution numbers

They come straight from GitHub and can't be typed in. To include work in private repositories, open your
GitHub profile, click **Contribution settings** above the calendar, and turn on **Private contributions**.
Visitors see only the counts, never the repository names.

## Add a tech icon

1. In `profile.json`, copy a line under `tech` and change the label. For `icon`, use a name from
   `scripts/icons.json`. To add a new logo there, copy its path from [Simple Icons](https://simpleicons.org).
   An unknown or empty name shows a small game-pad.
2. In `README.md`, copy an icon line under TECH ICONS. A label such as `Gemini API` becomes the files
   `icon-gemini-api-dark.svg` and `icon-gemini-api-light.svg`.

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
  missing comma or quote in `profile.json`.
- **An old image still shows:** GitHub caches images. Wait a few minutes and refresh.
- **Undo a change:** open the file, click **History**, and copy back the older version.
- **Daily updates stopped:** GitHub can pause schedules in inactive repositories. Open the Actions tab
  and click **Enable workflow**.

## Credits

Logos come from [Simple Icons](https://simpleicons.org) (CC0). They belong to their owners.
