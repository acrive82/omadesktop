# Omadesktop

Save an Omarchy desktop with a name and a screenshot, then reopen its apps on an empty Hyprland workspace.

![Omadesktop displaying a saved workspace](docs/screenshot.png)

1. Arrange the apps on the desktop you want to save.
2. Open Omadesktop on that desktop and choose **Save selection**. Give the layout a name. Omadesktop hides its window while taking the screenshot.
3. Select the saved layout, enter the destination desktop number, and choose **Apply**.

Omadesktop captures the numbered workspace on the active monitor. It restores Dwindle splits and scales floating windows to the target monitor. It records each app's launch command and working directory. An app must be able to open another window when launched. Open tabs, unsaved edits, and running terminal jobs are managed by the apps themselves. Exit fullscreen and ungroup or unpin windows before saving. Split restoration uses Dwindle with `preserve_split` and `use_active_for_splits` enabled. If an app fails during restore, windows that already opened stay in place.

Layouts and screenshots are stored locally in `${XDG_DATA_HOME:-~/.local/share}/omadesktop/layouts`.

| Key | Action |
| --- | --- |
| Ctrl+S | Save selection |
| Space | Apply the selected layout |
| ? | Show keyboard shortcuts |
| Q | Quit |

## Build on Omarchy

Requires Qt 6 including Qt Quick and Qt Wayland, Hyprland with Lua dispatchers, Python 3, `grim`, `qmake6`, and a C++17 compiler.

```sh
./bin/build
./build/omadesktop open
./bin/test
./bin/package
./bin/install
```

The local package and its source archive are built in `build/package`. `bin/install` installs the package and its launcher entry.

The binary also provides `omadesktop list --json`, `omadesktop capture --json "Writing"`, and `omadesktop apply --json <layout-id> 4`.

## Omarchy Package Repository

After publishing a tagged GitHub release, use its tarball URL and SHA-256 in the recipe, add the GitHub release watch to `.omarchy/package.json`, and copy the recipe and metadata into `pkgbuilds/omadesktop/`. The install files ship in the tagged source. Generate the ownership entries with `bin/release-owners omadesktop` and validate the build in the Omarchy package repository before opening the package PR.

[Omarchy package contribution guide](https://github.com/omacom/omarchy-pkgs#contribute-a-package)
