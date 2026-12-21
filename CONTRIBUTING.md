# Adding or updating an app

1. **Write the app.** Start with `desktop-ultra app new <id>` on a server
   running Desktop Ultra. The [app guide](https://github.com/Zayddan/desktop-ultra/blob/main/docs/apps.md)
   covers the manifest, permissions and the JavaScript API, and the
   [example apps](https://github.com/Zayddan/desktop-ultra-examples) show
   complete ones.
2. **Publish its source** in a public repository, with a README and an
   open-source license.
3. **Tag the release** (e.g. `v1.0.0`), then **pack it** from that exact
   code: `desktop-ultra app pack <folder>`. It prints the archive's SHA-256
   and a ready-made catalog entry (set `homepage` in the manifest to your
   GitHub repository to have `source`, `icon`, `maintainers` and `download`
   filled in). The entry assumes the tag is `v<version>`: if your repository
   holds several apps and you tag them `notes-v1.0.0`, change the tag in
   `source.tag`, `download` and `icon`.
4. **Create a release** in your repository and attach the `.tar.gz` to it.
5. **Open a pull request** here that adds the printed entry as a new file,
   `apps/<id>.json` (e.g. `apps/io.github.yourname.notes.json`), named after
   the app's `id`. Check `download`, `source`, `icon` and `maintainers`.
   Only add that file: `index.json` is made from the `apps/` folder once your
   pull request is merged.

```json
{
  "id": "io.github.yourname.notes",
  "name": "Notes",
  "version": "1.0.0",
  "requires": "0.3.0",
  "description": "Quick notes, saved in your home folder.",
  "author": "Your Name",
  "homepage": "https://github.com/yourname/notes",
  "license": "MIT",
  "icon": "https://raw.githubusercontent.com/yourname/notes/v1.0.0/icon.svg",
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
- its `manifest.json` has the same `id`, `name`, `version`, `requires`,
  permissions and translated names and descriptions as the entry;
- its files are exactly those of `source.repo` at `source.tag` (in
  `source.path` if the app is in a subfolder), leaving out what `app pack`
  leaves out: names starting with a dot, `node_modules`, `__pycache__` and
  `.tar.gz` files. So what users install is the code anyone can read;
- you are one of the entry's `maintainers`: to add an app, list your GitHub
  account; to change or remove one, you must already be listed. An
  `io.github.<account>.*` id must list that account.

Run the same checks locally with `python3 scripts/validate.py --download --only <id>`.
A pull request may only add, change or remove one file, `apps/<id>.json`.

### Source, icon and maintainers

- `source.repo` is a public GitHub repository, `source.tag` the tag of the
  release. Don't move or delete a tag once its entry is merged.
- `icon` (optional) is shown in Discover: the address of your icon in the
  repository at the release tag, a PNG or SVG of at most 256 KB.
- `maintainers` lists 1 to 10 GitHub accounts allowed to update the entry. To
  hand an app over, a current maintainer adds the new one in a pull request.

### Translations

If the manifest has `translations`, `app pack` copies each language's name
and description into the entry, and Discover shows them in that language:

```json
"translations": { "fr": { "name": "Notes", "description": "Des notes rapides, dans votre dossier personnel." } }
```

Desktop Ultra reads them from 0.5.0, so the entry needs `"requires": "0.5.0"`
or later.

## Updates

Publish a new release, then update `version`, `source.tag`, `download`,
`icon` and `sha256` in your app's file, `apps/<id>.json`. Never change the files of a published release.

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
add it to `revoked.json`, for all its versions or only some, with the
reason. Servers turn it off where it is already installed and refuse to
install it again. To report an app, open an issue.
