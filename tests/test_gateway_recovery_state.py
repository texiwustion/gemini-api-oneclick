import time
import unittest
from unittest.mock import AsyncMock, patch

import gateway


class GatewayRecoveryStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_do_restart_clears_runtime_unavailability_state_in_worker_mode(self) -> None:
        container = gateway.Container(1, 8001)
        container.busy = True
        container.cooldown_until = time.time() + 300
        container.error_count = 2
        container.total_errors = 5
        container.last_error = 'stale timeout'
        container.needs_cookie = True
        container.img_blocked = True
        container.healthy = True

        fake_response = AsyncMock()
        fake_response.status_code = 200

        fake_client = AsyncMock()
        fake_client.__aenter__.return_value = fake_client
        fake_client.__aexit__.return_value = False
        fake_client.post.return_value = fake_response

        with patch.object(gateway, 'WORKER_MODE', True), \
             patch.object(gateway.httpx, 'AsyncClient', return_value=fake_client):
            await gateway._do_restart(container)

        self.assertFalse(container.busy)
        self.assertEqual(container.cooldown_until, 0)
        self.assertEqual(container.error_count, 0)
        self.assertEqual(container.total_errors, 0)
        self.assertEqual(container.last_error, '')
        self.assertFalse(container.needs_cookie)
        self.assertFalse(container.img_blocked)
        self.assertFalse(container.healthy)
        self.assertEqual(container.health_fail_count, 0)

    def test_reset_container_runtime_state_clears_runtime_unavailability_state(self) -> None:
        container = gateway.Container(1, 8001)
        container.busy = True
        container.cooldown_until = time.time() + 300
        container.error_count = 3
        container.total_errors = 4
        container.last_error = 'old error'
        container.needs_cookie = True
        container.img_blocked = True
        container.healthy = True

        gateway.reset_container_runtime_state(container, healthy=False)

        self.assertFalse(container.busy)
        self.assertEqual(container.cooldown_until, 0)
        self.assertEqual(container.error_count, 0)
        self.assertEqual(container.total_errors, 0)
        self.assertEqual(container.last_error, '')
        self.assertFalse(container.needs_cookie)
        self.assertFalse(container.img_blocked)
        self.assertFalse(container.healthy)
        self.assertEqual(container.health_fail_count, 0)


if __name__ == '__main__':
    unittest.main()
