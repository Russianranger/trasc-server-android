# Permanent TRASC release signing

Starting with Beta 0.7.1, the installable release uses application ID
`io.github.russianranger.trasc.release`. It installs alongside the earlier preview.
The Java/JNI namespace stays unchanged. The public identity and certificate
fingerprint are locked in `release-signing.json` and `release-signing.sha256`.

The private recovery archive is **TRASC-Release-Signing-Backup.zip**. It contains
`trasc-release.p12`, alias `trasc-release`, and `store-password.txt`. The PKCS12
store and key use the same password. Keep a second private copy. Never commit,
log, upload to public build artifacts, or cache the key or password. Restore this
key for every future release; do not generate a replacement for a routine build.

## Offline signing

The qualified CI build produces an unsigned release APK. On a private host with
Android Build Tools 35.0.0, sign it using file-based password arguments:

```sh
apksigner sign --ks /private/trasc-release.p12 \
  --ks-key-alias trasc-release \
  --ks-pass file:/private/store-password.txt \
  --alignment-preserved true \
  --v1-signing-enabled false --v2-signing-enabled true \
  --v3-signing-enabled true --v4-signing-enabled false \
  --out signed.apk unsigned.apk
apksigner verify --verbose --print-certs signed.apk
```

For this PKCS12 key, omit `--key-pass`: apksigner uses the store password for
the private key. Supplying the same one-line password file twice consumes two
lines and fails at end-of-file. Preserve the already-qualified ZIP alignment
so the public signature recipe can reconstruct identical bytes.

Compare the certificate SHA-256 with the locked fingerprint. Keep all APK bytes
unchanged after signing. The minimum supported Android API is 26, which supports
v2 signatures.

For Beta 0.7.1, `scripts/apk-offline-signature.py create` records the public APK
signing block for one exact unsigned build. The recipe contains only public
signature/certificate bytes, exact unsigned/signed hashes and build provenance.
It cannot sign a new or modified APK. The publication workflow retrieves the
successful build, requires the regression/APK/fresh-install gates, reconstructs
the exact already-signed APK and verifies it with standard Android apksigner.
Only the public recipe may differ between the qualified and publication commits.
Future builds must be signed again with the same private key and a higher version
code; old recipes cannot be reused for changed APKs.
