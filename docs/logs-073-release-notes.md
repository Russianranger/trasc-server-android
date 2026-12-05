# Beta 0.7.3 — categorized logs

The Logs page now separates Active, Server, Client, Build, Launcher and Misc logs
for Custom, Traditional and TAKP. Active is a live cross-category view, grouped
by each log's normal category. It means a nonempty current file was written to
within the last ten seconds; it does not claim that a quiet process has stopped.
Counts refresh every 2.5 seconds while Logs is open, even with Follow output off.
A selected log that becomes quiet remains readable under a clearly labeled
last-viewed group without contributing to the Active count. Rotated history stays
in its normal category. Size and last-modified time identify the selected file.

All three server builders now write compiler output to server-build.log, with
existing rotation/retention. Client compiler and compiler-display logs appear in
Build; game/Wine/graphics logs appear in Client. Existing operation.log history is
retained under Launcher because it can contain mixed older task output.

This is a launcher-only update: no server/client binaries, database migration,
client DLL deployment, gameplay-rule change or offline-bot update is required.
The qualified native payload and matched-release manifest are unchanged.
Application ID and permanent signer are unchanged; version code is 95.
