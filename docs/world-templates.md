# Share a custom world template

A TRASC world template tells another player which launcher settings, server revision, files and client builds your world uses. The player chooses a name and gets a separate world in the switcher. Characters and installed game data travel in a session backup.

## Try the Traditional PEQ example

1. Save the example JSON file on your handheld. [Download traditional-peq.json](https://github.com/Russianranger/trasc-server-android/releases/download/v0.12.0-beta/traditional-peq.json)
2. In the world switcher, choose **Add world → Import template file**. Review the server, source revision, PEQ database, ProjectEQ quests and accepted client executable. Choose a name and select **Create world**.
3. Open the new world’s **Setup**. Install and open its runtime, then open **Template requirements**. Use **Download** for a declared public file or import a local copy. TRASC verifies the complete file’s SHA-256. Review the separate apply action for each file. For a database, check the selected world and seed before confirming.
4. Complete the remaining setup for that world, including maps, server assets, your own compatible game client and source. The example declares the seed and quests. The standard Setup checks cover the other inputs.
5. In **Manage → Updates & builds**, check offline build readiness. A compatible fork with changed build inputs can use **Verify with clean build**. When the build succeeds and the world content is ready, deploy it and start the server.

## Make a template on the handheld

In **Add world**, choose the server family and client. Under **Server source**, enter the compatible fork and preferably its exact Git commit. Open **Template requirements** to add a file or an accepted client build. The file picker can calculate the checksum of a local copy. Create the world, select it in the switcher and use **Export template** to share its JSON. Opening that JSON in another Add world form lets you create a variation.

For each file, give the player a recognizable label and filename. Supply an HTTPS URL for a public download, or leave the URL empty for files the player supplies locally. Use the checksum of the file the player receives, including any ZIP wrapper. A replacement archive needs its own digest even when it contains similar files.

| Requirement | What to supply | Server family |
| --- | --- | --- |
| Build dependency | A pinned ZIP, a source directory under `libs/` or `submodules/`, and the archive’s top-level directory to strip if needed | Triptych-compatible, Traditional |
| Database | A database file or bundle accepted by the family’s database importer | Triptych-compatible, Traditional |
| Quests or maps | An archive using that family’s existing import layout | All three |
| Server assets | A bundle accepted by the Traditional server asset importer | Traditional |
| Supported client build | A label and SHA-256 for the client executable. Any listed digest can match | All three, for the selected client |

A world can declare multiple dependencies. Each content type has one active input, so package related files together. If a fork expects a library under `submodules/example` and its ZIP begins with `example-1.2/include/`, set the target to `submodules/example` and the wrapper to `example-1.2`. The compiler can then read `submodules/example/include/` offline. Choose targets that the fork already uses. A dependency ZIP can contain up to 20,000 entries and 256 MiB of expanded data. Applying a dependency preserves any conflicting files already present in the source and reports their destination for review.

The client check compares the imported executable against the maintainer’s list. A match identifies that executable. The existing launch capabilities still apply to Project Hailstone and The Outer Brood. A fork that needs a different compiler, database layout or client protocol may also need a launcher adapter.

## JSON and offline transfer

Version 1 templates remain importable. Version 2 adds a `requirements` object with `files` and `client_builds` arrays. The example is a complete importable document. Each file requires `id`, `kind`, `label`, `filename` and `sha256`. The optional `url` enables Download. Dependency entries also use `target` and optional `stripRoot`. Each client build requires `label` and `sha256`. Templates accept up to 32 files and 16 client builds.

For a fresh offline installation, keep the template, the matching runtime archive, prepared source, and the declared world content together with the player's client files. Prepared source carries verified build dependencies. A session backup is the choice for moving an existing world with its characters.
