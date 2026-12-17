import json
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.sync.batches import (
    MAX_BATCH_BYTES,
    _wire_size,
    receive_exchange,
    send_exchange,
)
from app.sync.signatures import DeviceSigningKey


class MemoryTransport:
    def __init__(self):
        self.messages = []
        self.index = 0

    def send_msg(self, _sock, message):
        self.messages.append(json.loads(json.dumps(message)))

    def recv_msg(self, _sock):
        if self.index >= len(self.messages):
            return None
        message = self.messages[self.index]
        self.index += 1
        return message


def _identity():
    return DeviceSigningKey(
        "user-uuid",
        "device-uuid",
        Ed25519PrivateKey.generate()
    )


class TestSyncBatches(unittest.TestCase):
    def test_roundtrip_splits_large_collections_into_signed_batches(self):
        identity = _identity()
        transport = MemoryTransport()
        exchange = {
            "categories": [{"uuid": "category-1", "name": "Chants"}],
            "functions": [],
            "songs": [
                {"uuid": f"song-{index}", "title": "a" * 230}
                for index in range(8)
            ],
            "programs": [{"uuid": "program-1", "status": "SHARED"}],
        }

        send_exchange(
            transport, None, exchange, "pull", identity, max_batch_bytes=700
        )

        self.assertGreater(len(transport.messages), 3)
        self.assertTrue(all(
            _wire_size(message) <= 700 for message in transport.messages
        ))
        received = receive_exchange(
            transport, None, "pull", identity.public_key,
            max_batch_bytes=700
        )
        self.assertEqual(received, exchange)

    def test_tampered_batch_is_rejected_before_it_is_returned(self):
        identity = _identity()
        transport = MemoryTransport()
        send_exchange(
            transport,
            None,
            {
                "categories": [],
                "functions": [],
                "songs": [{"uuid": "song-1", "title": "Original"}],
                "programs": [],
            },
            "push",
            identity
        )
        batch = next(
            message for message in transport.messages
            if message["message"]["type"] == "SYNC_BATCH"
        )
        batch["message"]["items"][0]["title"] = "Modified"

        with self.assertRaisesRegex(ValueError, "signature"):
            receive_exchange(transport, None, "push", identity.public_key)

    def test_empty_exchange_has_a_valid_start_and_end(self):
        identity = _identity()
        transport = MemoryTransport()
        empty = {name: [] for name in (
            "categories", "functions", "songs", "programs"
        )}

        send_exchange(transport, None, empty, "pull", identity)

        self.assertEqual(
            receive_exchange(
                transport, None, "pull", identity.public_key
            ),
            empty
        )

    def test_single_oversized_item_is_rejected(self):
        identity = _identity()
        transport = MemoryTransport()

        with self.assertRaisesRegex(ValueError, "dépasse"):
            send_exchange(
                transport,
                None,
                {
                    "categories": [],
                    "functions": [],
                    "songs": [{"uuid": "song-1", "content": "x" * 2000}],
                    "programs": [],
                },
                "pull",
                identity,
                max_batch_bytes=700
            )

        self.assertEqual(transport.messages, [])


if __name__ == "__main__":
    unittest.main()
