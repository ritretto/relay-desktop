import asyncio, unittest
from unittest.mock import AsyncMock
import bridge
from resilience import supervise,is_transient

class SupervisorTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_transient_then_stop(self):
        stopped=False; waits=[]
        async def run():
            nonlocal stopped
            if not waits:raise bridge.TransientBridgeError("offline")
            stopped=True
        async def sleep(delay):waits.append(delay)
        await supervise(run,lambda:stopped,lambda _:None,sleep)
        self.assertEqual(waits,[3])
    async def test_auth_is_not_retried(self):
        run=AsyncMock(side_effect=bridge.DiscordError(401,0))
        sleep=AsyncMock()
        with self.assertRaises(bridge.DiscordError):await supervise(run,lambda:False,lambda _:None,sleep)
        run.assert_awaited_once();sleep.assert_not_awaited()
    async def test_cancel_propagates(self):
        run=AsyncMock(side_effect=asyncio.CancelledError())
        with self.assertRaises(asyncio.CancelledError):await supervise(run,lambda:False,lambda _:None,AsyncMock())
    def test_codes(self):
        self.assertTrue(is_transient(bridge.DiscordError(503,0)))
        self.assertFalse(is_transient(bridge.DiscordError(403,50007)))
