# Desktop Ultra apps

The community catalog of apps for [Desktop Ultra](https://github.com/Zayddan/desktop-ultra),
the web desktop for Linux servers.

Desktop Ultra shows this catalog in its **Apps** app. Each entry points to a
release archive published by the app's author. Desktop Ultra checks the
archive's SHA-256, then shows users what the app is allowed to do before they
install it.

**Catalog address** (Settings → Server → App catalog). It is the default:

```
https://raw.githubusercontent.com/Zayddan/desktop-ultra-apps/main/index.json
```

## Apps

Each app has its own file in [apps/](apps), or open the Apps app on your
server (Discover). `index.json`, which servers read, is built from that folder
and from [revoked.json](revoked.json) after every change: don't edit it.

## Publish yours

Read the [app guide](https://github.com/Zayddan/desktop-ultra/blob/main/docs/apps.md),
then follow [CONTRIBUTING.md](CONTRIBUTING.md).

## A word of caution

Apps are written by their authors, not by the Desktop Ultra project. Pull
requests are checked automatically: the archive must match what is listed and
the app's public source code, and only an app's maintainers can change it.
Merging one does not mean its code has been audited. An app with the `backend`
permission runs a program with the rights of the user who opens it. Install
apps whose authors you trust.

To report a malicious or broken app, open an issue. We remove entries that
break the [rules](CONTRIBUTING.md#rules), and withdraw dangerous apps: servers
then turn them off where they are installed.

## License

The catalog (its entries, scripts and documentation) is under the
[MIT License](LICENSE). Each app keeps its own license, shown in its entry.
