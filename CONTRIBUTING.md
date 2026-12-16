# Contribution guidelines

Contributing to this project should be as easy and transparent as possible, whether it's:

- Reporting a bug
- Discussing the current state of the code
- Submitting a fix
- Proposing new features

## Github is used for everything

Github is used to host code, to track issues and feature requests, as well as accept pull requests.

Pull requests are the best way to propose changes to the codebase.

1. Fork the repo and create your branch from `main`.
2. If you've changed something, update the documentation.
3. Make sure your code lints (using `scripts/lint`).
4. Test your contribution (using `scripts/test`).
5. Issue that pull request!

## Any contributions you make will be under the MIT Software License

In short, when you submit code changes, your submissions are understood to be under the same [MIT License](http://choosealicense.com/licenses/mit/) that covers the project. Feel free to contact the maintainers if that's a concern.

## Report bugs using Github's [issues](../../issues)

GitHub issues are used to track public bugs.
Report a bug by [opening a new issue](../../issues/new/choose); it's that easy!

## Write bug reports with detail, background, and sample code

**Great Bug Reports** tend to have:

- A quick summary and/or background
- Steps to reproduce
  - Be specific!
  - Give sample code if you can.
- What you expected would happen
- What actually happens
- Notes (possibly including why you think this might be happening, or stuff you tried that didn't work)

People *love* thorough bug reports. I'm not even kidding.

## Use a Consistent Coding Style

Use [black](https://github.com/ambv/black) to make sure the code follows the style.

## Test your code modification

This custom component is based on [integration_blueprint_template](https://github.com/ludeeus/integration_blueprint).

It comes with a development environment in a container, easy to launch
if you use Visual Studio Code. With this container you will have a stand alone
Home Assistant instance running and already configured with the included
[`configuration.yaml`](./config/configuration.yaml) file.

### Setup

    scripts/setup

Installs runtime dependencies and test suite. Run once, or after `requirements.txt` /  `requirements-test.txt` changes.

### Running Home Assistant locally

    scripts/develop

### Linting

    scripts/lint

### Running tests

    scripts/test

Please run `scripts/test` locally and make sure it passes before opening a
pull request. Tests also run automatically on every push and pull request
via GitHub Actions.

## Releasing (maintainers)

Releases are built and published by the **Release** workflow. The release notes come from `CHANGELOG.md`, and the release includes `aruba_device_tracker.zip`, which is what HACS and the Marketplace install.

1. In one pull request:
   - bump `version` in `custom_components/aruba_device_tracker/manifest.json` (for example `2.4.0`, or `2.4.0-beta.1` for a beta);
   - add the notes to the top of `CHANGELOG.md` under a heading with the same version and a leading `v`, such as `## v2.4.0 - 2026-12-20`. Use `###` for the sections inside it (`### New`, `### Fixes`), one level below the version.

   The **Validate** check fails if the version has no notes. To preview what the release will show, run `scripts/release-notes v2.4.0`.
2. Merge it, then tag the merged commit and push the tag:

       git switch main && git pull
       git tag v2.4.0
       git push origin v2.4.0

3. The workflow runs lint, tests and validation, checks the tag matches `manifest.json`, builds the zip and publishes the release with the notes and the zip. A beta tag is marked as a pre-release. Stable releases get the star line added at the end, so don't write it in `CHANGELOG.md`.

If a check fails, no release is created. Fix the problem, then delete the tag and push it again:

    git tag -d v2.4.0 && git push origin :v2.4.0

To fix the notes after publishing, edit the release on GitHub and make the same change in `CHANGELOG.md`.

Don't create releases from GitHub's **Draft a new release** page. That skips the checks, and the release is public before the zip is attached, so an install in that gap fails.

To attach a zip to an older release that has none, go to **Actions → Release → Run workflow** and enter its tag.

## License

By contributing, you agree that your contributions will be licensed under its MIT License.
