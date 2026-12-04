import importlib.util
import io
from pathlib import Path
import struct
import unittest
import zipfile

spec = importlib.util.spec_from_file_location('offline_signature', Path(__file__).resolve().parents[1]/'scripts/apk-offline-signature.py')
signature = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signature)

class OfflineSignatureTests(unittest.TestCase):
    def setUp(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('payload', b'unchanged compiled payload')
        self.unsigned = stream.getvalue()
        offset, end = signature.layout(self.unsigned)
        block = b'public signature fixture' + b'APK Sig Block 42'
        eocd = bytearray(self.unsigned[end:])
        struct.pack_into('<I', eocd, 16, offset + len(block))
        self.signed = self.unsigned[:offset]+block+self.unsigned[offset:end]+eocd
        self.record = signature.create(self.unsigned, self.signed, 'a'*40, 7,
            {'application_id': 'example', 'certificate_sha256': 'b'*64})

    def test_exact_payload_roundtrip(self):
        self.assertEqual(signature.apply(self.unsigned, self.record), self.signed)

    def test_different_build_cannot_reuse_signature(self):
        with self.assertRaisesRegex(ValueError, 'different unsigned APK'):
            signature.apply(self.unsigned.replace(b'unchanged',b'othercode'), self.record)

    def test_altered_signature_is_rejected(self):
        self.record['signed_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'differs'):
            signature.apply(self.unsigned, self.record)

    def test_signer_payload_change_cannot_be_transported(self):
        with self.assertRaisesRegex(ValueError, 'payload bytes'):
            signature.create(self.unsigned, self.signed.replace(b'unchanged',b'othercode'), 'a'*40, 7,
                {'application_id': 'example', 'certificate_sha256': 'b'*64})
