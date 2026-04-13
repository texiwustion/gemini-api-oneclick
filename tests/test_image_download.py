import base64
import unittest
from pathlib import Path

from image_download import download_image_as_base64_via_save


class _FakeImage:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload
        self.calls = []

    async def save(self, *, path: str, cookies=None, verbose: bool = False):
        self.calls.append({
            'path': path,
            'cookies': cookies,
            'verbose': verbose,
        })
        target = Path(path) / 'fake-image.bin'
        target.write_bytes(self.payload)
        return str(target)


class _FailingImage:
    async def save(self, *, path: str, cookies=None, verbose: bool = False):
        raise RuntimeError('boom')


class DownloadImageAsBase64ViaSaveTests(unittest.IsolatedAsyncioTestCase):
    async def test_uses_image_save_and_base64_encodes_saved_bytes(self) -> None:
        payload = b'\x89PNG\r\n\x1a\nhello'
        image = _FakeImage(payload)

        encoded = await download_image_as_base64_via_save(image, cookies={'sid': 'cookie'})

        self.assertEqual(encoded, base64.b64encode(payload).decode('utf-8'))
        self.assertEqual(len(image.calls), 1)
        self.assertEqual(image.calls[0]['cookies'], {'sid': 'cookie'})
        self.assertFalse(image.calls[0]['verbose'])
        self.assertTrue(image.calls[0]['path'])

    async def test_returns_none_when_save_raises(self) -> None:
        encoded = await download_image_as_base64_via_save(_FailingImage())

        self.assertIsNone(encoded)


if __name__ == '__main__':
    unittest.main()
