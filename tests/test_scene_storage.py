"""Storage tests with a disk-like in-memory backend."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import sys
import types
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/hass_ledvance"
package = types.ModuleType("_scene_storage_test")
package.__path__ = [str(root)]
sys.modules[package.__name__] = package
from _scene_storage_test.scene_storage import SceneStorage

PAYLOAD = "010d0d0000000000000003e801f4"


class Backend:
    def __init__(self):
        self.data = None
        self.fail = False

    async def async_load(self):
        return deepcopy(self.data)

    async def async_save(self, data):
        await asyncio.sleep(0)
        if self.fail:
            raise OSError("disk unavailable")
        self.data = deepcopy(data)


class StorageTests(unittest.IsolatedAsyncioTestCase):
    def run(self, result=None):
        """Restore the runner-owned loop after unittest closes its private loop."""
        try:
            previous_loop = asyncio.get_event_loop()
        except RuntimeError:
            previous_loop = None
        try:
            return super().run(result)
        finally:
            asyncio.set_event_loop(previous_loop)

    async def asyncSetUp(self):
        self.backend = Backend()
        self.store = SceneStorage(self.backend)
        await self.store.async_load()
        self.catalog = json.loads((Path(__file__).parent / "fixtures/tuya_scene_catalog.json").read_text(encoding="utf-8"))

    async def test_crud_and_reload(self):
        a = await self.store.async_create("Lesen", PAYLOAD.upper())
        b = await self.store.async_create("Lesen", PAYLOAD)
        self.assertNotEqual(a.id, b.id)
        self.assertTrue(a.id.startswith("user:"))
        a = await self.store.async_update(a.id, name="Neu")
        await self.store.async_delete(b.id)
        restored = SceneStorage(self.backend)
        await restored.async_load()
        self.assertEqual(restored.users(), (a,))
        self.assertEqual(a.payload, PAYLOAD)

    async def test_long_scene_roundtrip_on_create_update_and_reload(self):
        blocks = [f"324601{i * 30:04x}03e8015e000a00c8" for i in range(9)]
        payload = "f1" + "".join(blocks)
        scene = await self.store.async_create("Long scene", payload)
        self.assertEqual(scene.payload, payload)

        restored = SceneStorage(self.backend)
        await restored.async_load()
        self.assertEqual(restored.users(), (scene,))
        blocks[-1] = "324602016803e8015e001400fa"
        updated_payload = "f1" + "".join(blocks)
        updated = await restored.async_update(scene.id, payload=updated_payload)
        self.assertEqual(updated.payload, updated_payload)

        reloaded = SceneStorage(self.backend)
        await reloaded.async_load()
        self.assertEqual(reloaded.users(), (updated,))

    async def test_catalog_cache_reload_and_isolation(self):
        result = await self.store.async_cache_catalog("device-a", self.catalog)
        self.assertEqual(len(result.presets), 42)
        restored = SceneStorage(self.backend)
        await restored.async_load()
        self.assertEqual(restored.catalog("device-a"), result.presets)
        self.assertEqual(restored.catalog("device-b"), ())

    async def test_keep_good_cache(self):
        result = await self.store.async_cache_catalog("a", self.catalog)
        await self.store.async_cache_catalog("a", [])
        self.catalog[0]["data"].append(None)
        failed = await self.store.async_cache_catalog("a", self.catalog)
        self.assertTrue(failed.errors)
        self.assertEqual(self.store.catalog("a"), result.presets)

    async def test_save_failure(self):
        a = await self.store.async_create("original", PAYLOAD)
        self.backend.fail = True
        with self.assertRaises(OSError):
            await self.store.async_update(a.id, name="changed")
        self.assertEqual(self.store.users(), (a,))

    async def test_concurrent_writes(self):
        scenes = await asyncio.gather(*(self.store.async_create(str(i), PAYLOAD) for i in range(10)))
        self.assertEqual(set(self.store.users()), set(scenes))
        self.assertEqual(len(self.backend.data["users"]), 10)

    async def test_unknown_import(self):
        payload = "fffffeff" + "ffff" * 5
        with self.assertRaises(ValueError):
            await self.store.async_create("unknown", payload)
        a = await self.store.async_create("unknown", payload, imported=True)
        a = await self.store.async_update(a.id, name="renamed")
        restored = SceneStorage(self.backend)
        await restored.async_load()
        self.assertEqual(restored.users(), (a,))
        self.assertEqual(a.payload, payload)

    async def test_invalid_schema_not_overwritten(self):
        self.backend.data = {"schema": 999}
        restored = SceneStorage(self.backend)
        with self.assertRaises(ValueError):
            await restored.async_load()
        with self.assertRaises(RuntimeError):
            await restored.async_create("no", PAYLOAD)
        self.assertEqual(self.backend.data, {"schema": 999})

    async def test_close_drains_inflight_write(self):
        started = asyncio.Event()
        release = asyncio.Event()
        original_save = self.backend.async_save

        async def delayed_save(data):
            started.set()
            await release.wait()
            await original_save(data)

        self.backend.async_save = delayed_save
        write = asyncio.create_task(self.store.async_create("Read", PAYLOAD))
        await started.wait()
        close = asyncio.create_task(self.store.async_close())
        await asyncio.sleep(0)
        self.assertFalse(close.done())
        release.set()
        scene = await write
        await close
        with self.assertRaises(RuntimeError):
            await self.store.async_create("late", PAYLOAD)
        restored = SceneStorage(self.backend)
        await restored.async_load()
        self.assertEqual(restored.users(), (scene,))

    async def test_cancelled_write_preserves_committed_state(self):
        started = asyncio.Event()
        release = asyncio.Event()
        original_save = self.backend.async_save

        async def delayed_save(data):
            started.set()
            await release.wait()
            await original_save(data)

        self.backend.async_save = delayed_save
        write = asyncio.create_task(self.store.async_create("Read", PAYLOAD))
        await started.wait()
        write.cancel()
        release.set()
        with self.assertRaises(asyncio.CancelledError):
            await write
        restored = SceneStorage(self.backend)
        await restored.async_load()
        self.assertEqual(len(restored.users()), 1)
        self.assertEqual(restored.users(), self.store.users())
