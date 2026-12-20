# Adding or updating an app

1. **Write the app.** Start with `desktop-ultra app new <id>` on a server
   running Desktop Ultra. The [app guide](https://github.com/Zayddan/desktop-ultra/blob/main/docs/apps.md)
   covers the manifest, permissions and the JavaScript API.
2. **Publish its source** in a public repository, with a README and an
   open-source license.
3. **Tag the release** (e.g. `v1.0.0`), then **pack it** from that exact
   code: `desktop-ultra app pack <folder>`. It prints the archive's SHA-256
   and a ready-made catalog entry (set `homepage` in the manifest to your
   GitHub repository to have `source`, `maintainers` and `download`
   filled in).
4. **Create a release** in your repository and attach the `.tar.gz` to it.
5. **Open a pull request** here that adds the printed entry to `index.json`.
   Check `download`, `source` and `maintainers`, and keep the list sorted
   by `id`. Only change `index.json`.

```json
{
  "id": "io.github.yourname.notes",
  "name": "Notes",
  "version": "1.0.0",
  "description": "Quick notes, saved in your home folder.",
  "author": "Your Name",
  "homepage": "https://github.com/yourname/notes",
  "license": "MIT",
  "permissions": ["fs.read", "fs.write"],
  "source": { "repo": "https://github.com/yourname/notes", "tag": "v1.0.0" },
  "maintainers": ["yourname"],
  "download": "https://github.com/yourname/notes/releases/download/v1.0.0/io.github.yourname.notes-1.0.0.tar.gz",
  "sha256": "…"
}
```

The CI downloads your archive and checks that:

- its SHA-256 matches the entry;
- it is a plain `.tar.gz`, with no links and no paths leaving its folder;
- its `manifest.json` has the same `id`, `name`, `version` and permissions as
  the entry;
- its files are exactly those of `source.repo` at `source.tag` (in
  `source.path` if the app is in a subfolder), leaving out what `app pack`
  leaves out: names starting with a dot, `node_modules`, `__pycache__` and
  `.tar.gz` files. So what users install is the code anyone can read;
- you are one of the entry's `maintainers`: to add an app, list your GitHub
  account; to change or remove one, you must already be listed. An
  `io.github.<account>.*` id must list that account.

Run the same checks locally with `python3 scripts/validate.py --download --only <id>`.

### Source and maintainers

- `source.repo` is a public GitHub repository, `source.tag` the tag of the
  release. Don't move or delete a tag once its entry is merged.
- `maintainers` lists 1 to 10 GitHub accounts allowed to update the entry. To
  hand an app over, a current maintainer adds the new one in a pull request.

## Updates

Publish a new release, then update `version`, `download` and `sha256` in your
entry. Never change the files of a published release.

## Rules

- One app per pull request; only its author or maintainer may add or update it.
- The `id` is yours: a domain you own, or `io.github.<your-account>.<name>`.
  It never changes.
- Ask only for the permissions the app needs, and say why in its README
  (especially `backend` and `network`).
- No hidden behavior: no tracking, mining, or sending the user's data anywhere
  without saying so clearly in the description.
- No names or logos of other products in a way that suggests the app is
  theirs.
- Apps that break these rules, or stop working, may be removed.

## Withdrawn apps

When an app turns out to be malicious or dangerous, the catalog's maintainers
add it to `revoked` in `index.json`, for all its versions or only some, with
the reason. Servers turn it off where it is already installed and refuse to
install it again. To report an app, open an issue.
