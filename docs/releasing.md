# Releasing a version

A release is a tested snapshot people can download. GitHub builds the
**Source code (zip)** download for every release automatically, so there is nothing to
build or upload: you only tag a commit and write what changed.

The README's download step links to
`https://github.com/Baghestani-Shaghayegh/ambient-youtube-studio/releases/latest`,
which always opens the newest release. Until the first release exists, that link shows
a 404, so publish `v1.0.0` before anyone follows the new README.

## Version numbers

`vMAJOR.MINOR.PATCH`, for example `v1.4.2`:

- **PATCH** (`v1.4.3`): bug fixes only. Users can update without reading anything.
- **MINOR** (`v1.5.0`): new features; existing `channel/` settings keep working.
- **MAJOR** (`v2.0.0`): users must change something, such as a renamed setting in
  `channel/channel.yaml` or a new required key in `.env`. Say exactly what in the notes.

## Before you release

1. On a clean copy (a fresh clone or the zip from **Code → Download ZIP**), follow the
   README's *Your first video* steps and make a 60-second preview from `scenes/`
   test files. This is what a new user does first, so it must work.
2. If anything touching uploads changed, run `/publish` on a test video. It stays
   private, so this is safe.
3. Check no secrets or personal data are in git: `git status` is clean and
   `git ls-files | grep -Ei 'token|secret|credentials|\.env$'` prints nothing
   except `.env.example`.

## Publish it (in the browser)

1. On GitHub, open the repo → **Releases** (right side) → **Draft a new release**.
2. **Choose a tag** → type the new version, such as `v1.0.0` → **Create new tag on
   publish**. Target: `main`.
3. Title: the same version, such as `v1.0.0`.
4. Click **Generate release notes**, then rewrite them in plain words for channel owners:
   what they can now do, what got fixed, and for a MAJOR version, what they must change.
5. Leave **Set as the latest release** ticked and click **Publish release**.

The README link now downloads this version.

## Publish it (from a terminal)

```bash
git checkout main && git pull
git tag -a v1.0.0 -m "v1.0.0"
git push origin v1.0.0
```

Then finish steps 3–5 above on the tag's release page, or with the GitHub CLI:
`gh release create v1.0.0 --generate-notes`.

## If a release is broken

Don't delete it, since people may have it. Fix the bug, publish the next PATCH version,
and add a line to the broken release's notes: "Has a bug in X, use vN.N.N instead".
