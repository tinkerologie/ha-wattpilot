"""Tests for serving Wattpilot dashboard cards."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.wattpilot import async_setup, frontend
from custom_components.wattpilot.const import DOMAIN
from custom_components.wattpilot.frontend import (
    CARD_FILES,
    FRONTEND_PATH,
    FRONTEND_URL_BASE,
    _frontend_digest,
    async_register_frontend,
    async_unregister_frontend,
)

from .conftest import ENTRY_DATA

MANIFEST = Path(frontend.__file__).parent / "manifest.json"


def _expected_urls() -> dict[str, str]:
    version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    digest = _frontend_digest(FRONTEND_PATH)
    urls: dict[str, str] = {}
    for filename in CARD_FILES:
        path = FRONTEND_PATH / filename
        if not path.is_file():
            continue
        base = f"{FRONTEND_URL_BASE}/{filename}"
        urls[base] = f"{base}?v={version}-{digest}"
    return urls


class FakeResources:
    """A storage resource collection with the Home Assistant CRUD contract."""

    def __init__(self, items: list[dict] | None = None) -> None:
        """Initialize fake resources."""
        self.items = items or []
        self.async_get_info = AsyncMock(return_value={"resources": len(self.items)})
        self.async_create_item = AsyncMock(side_effect=self._create)
        self.async_update_item = AsyncMock(side_effect=self._update)
        self.async_delete_item = AsyncMock(side_effect=self._delete)

    def async_items(self) -> list[dict]:
        """Return loaded resources."""
        return list(self.items)

    def _create(self, data: dict) -> dict:
        item = {
            "id": f"res-{len(self.items)}",
            "url": data["url"],
            "type": data["res_type"],
        }
        self.items.append(item)
        return item

    def _update(self, item_id: str, data: dict) -> dict:
        item = next(it for it in self.items if it["id"] == item_id)
        item.update(url=data["url"], type=data["res_type"])
        return item

    def _delete(self, item_id: str) -> None:
        self.items = [it for it in self.items if it["id"] != item_id]


@pytest.fixture
def http(hass: HomeAssistant):
    """Pretend the web components are loaded with a storage dashboard."""
    mock = MagicMock()
    mock.async_register_static_paths = AsyncMock()
    hass.http = mock
    hass.config.components.update({"http", "frontend", "lovelace"})
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=FakeResources())
    return mock


async def test_registers_bundle_once(
    hass: HomeAssistant, http: MagicMock, enable_custom_integrations: None
) -> None:
    """The static path and the Lovelace module resources register once."""
    expected = _expected_urls()
    with (
        patch.object(frontend, "ResourceStorageCollection", FakeResources),
        patch.object(frontend, "add_extra_js_url") as add_js,
    ):
        await async_register_frontend(hass)
        await async_register_frontend(hass)

    http.async_register_static_paths.assert_awaited_once()
    (configs,) = http.async_register_static_paths.await_args.args
    assert [(c.url_path, c.path, c.cache_headers) for c in configs] == [
        (FRONTEND_URL_BASE, str(FRONTEND_PATH), False)
    ]
    resources = hass.data[LOVELACE_DATA].resources
    assert [item["url"] for item in resources.items] == list(expected.values())
    assert resources.async_create_item.await_count == len(expected)
    add_js.assert_not_called()


async def test_updates_resource_when_bundle_changes(
    hass: HomeAssistant, http: MagicMock, enable_custom_integrations: None
) -> None:
    """Resource entries are updated when digest differs."""
    stale_url = f"{FRONTEND_URL_BASE}/wattpilot-cards.js?v=old"
    resources = FakeResources([{"id": "res-0", "url": stale_url, "type": "module"}])
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=resources)

    with patch.object(frontend, "ResourceStorageCollection", FakeResources):
        await async_register_frontend(hass)

    assert any("wattpilot-cards.js" in item["url"] for item in resources.items)
    resources.async_update_item.assert_awaited()


async def test_deletes_stale_bundle_resources_on_upgrade(
    hass: HomeAssistant, http: MagicMock, enable_custom_integrations: None
) -> None:
    """Stale individual bundle entries from earlier releases are deleted."""
    stale_resources = [
        {
            "id": "res-old-server",
            "url": f"{FRONTEND_URL_BASE}/wattpilot-old-card.js?v=old",
            "type": "module",
        },
        {
            "id": "res-old-storage",
            "url": f"{FRONTEND_URL_BASE}/wattpilot-stale-card.js",
            "type": "module",
        },
        {
            "id": "res-old-storage-dup",
            "url": f"{FRONTEND_URL_BASE}/wattpilot-stale-card.js?v=older",
            "type": "module",
        },
        {
            "id": "res-unrelated",
            "url": "/hacsfiles/custom-card/card.js",
            "type": "module",
        },
    ]
    resources = FakeResources(stale_resources)
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=resources)

    with patch.object(frontend, "ResourceStorageCollection", FakeResources):
        await async_register_frontend(hass)

    remaining_urls = [item["url"] for item in resources.items]
    assert not any("wattpilot-old-card.js" in url for url in remaining_urls)
    assert not any("wattpilot-stale-card.js" in url for url in remaining_urls)
    assert any("wattpilot-cards.js" in url for url in remaining_urls)
    assert any("/hacsfiles/custom-card/card.js" in url for url in remaining_urls)
    assert resources.async_delete_item.await_count == 3


async def test_skips_when_http_or_frontend_missing(hass: HomeAssistant) -> None:
    """Registration is skipped when http or frontend is not loaded."""
    hass.config.components = {"sensor"}
    mock_http = MagicMock()
    mock_http.async_register_static_paths = AsyncMock()
    hass.http = mock_http

    await async_register_frontend(hass)
    mock_http.async_register_static_paths.assert_not_called()


async def test_falls_back_to_extra_js_url_in_yaml_mode(
    hass: HomeAssistant, http: MagicMock, enable_custom_integrations: None
) -> None:
    """YAML mode falls back to add_extra_js_url."""
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=None)
    with patch.object(frontend, "add_extra_js_url") as add_js:
        await async_register_frontend(hass)

    assert add_js.call_count > 0


async def test_logs_error_on_exception(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    enable_custom_integrations: None,
) -> None:
    """Exceptions are logged and do not raise."""
    hass.config.components.update({"http", "frontend"})
    mock_http = MagicMock()
    mock_http.async_register_static_paths = AsyncMock(
        side_effect=RuntimeError("disk full")
    )
    hass.http = mock_http

    await async_register_frontend(hass)
    assert "Unable to register optional dashboard card frontend" in caplog.text
    assert not hass.data.get(frontend._REGISTERED)


def test_frontend_digest_helper(tmp_path: Path) -> None:
    """Test _frontend_digest handles valid, empty, and missing paths."""
    f = tmp_path / "test.js"
    f.write_text("console.log('hi');")
    sub = tmp_path / "chunks"
    sub.mkdir()
    f2 = sub / "chunk.js"
    f2.write_text("console.log('chunk');")
    digest = _frontend_digest(tmp_path)
    assert len(digest) == 8

    missing = tmp_path / "nonexistent"
    assert _frontend_digest(missing) == "none"

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert _frontend_digest(empty_dir) == "none"


async def test_async_setup_registers_frontend(
    hass: HomeAssistant, http: MagicMock, enable_custom_integrations: None
) -> None:
    """async_setup invokes async_register_frontend."""
    with patch("custom_components.wattpilot.async_register_frontend") as mock_reg:
        result = await async_setup(hass, {})
        assert result is True
        mock_reg.assert_awaited_once_with(hass)


async def test_unregister_removes_extra_js_urls_and_allows_reregister(
    hass: HomeAssistant, http: MagicMock, enable_custom_integrations: None
) -> None:
    """async_unregister_frontend removes YAML-mode extra JS URLs and resets state."""
    expected = list(_expected_urls().values())
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=None)

    with (
        patch.object(frontend, "add_extra_js_url") as add_js,
        patch.object(frontend, "remove_extra_js_url") as remove_js,
    ):
        await async_register_frontend(hass)
        assert [c.args[1] for c in add_js.call_args_list] == expected

        async_unregister_frontend(hass)
        assert [c.args[1] for c in remove_js.call_args_list] == expected
        assert not hass.data.get(frontend._REGISTERED)

        # Calling unregister again is a safe no-op.
        async_unregister_frontend(hass)
        assert remove_js.call_count == len(expected)

        # Re-registering adds the extra JS URL again without re-registering static paths.
        await async_register_frontend(hass)
        assert add_js.call_count == len(expected) * 2
        http.async_register_static_paths.assert_awaited_once()


async def test_unload_entry_cleans_up_extra_js_urls_only_after_last_entry(
    hass: HomeAssistant,
    http: MagicMock,
    connect_charger: AsyncMock,
    enable_custom_integrations: None,
) -> None:
    """remove_extra_js_url runs only when the last loaded config entry unloads."""
    expected = list(_expected_urls().values())
    hass.data[LOVELACE_DATA] = SimpleNamespace(resources=None)

    entry1 = MockConfigEntry(
        domain=DOMAIN, title="Garage 1", unique_id="12345678", data=dict(ENTRY_DATA)
    )
    entry2 = MockConfigEntry(
        domain=DOMAIN,
        title="Garage 2",
        unique_id="87654321",
        data={**ENTRY_DATA, "friendly_name": "Garage 2", "ip_address": "192.168.1.101"},
    )
    entry1.add_to_hass(hass)

    with (
        patch.object(frontend, "add_extra_js_url") as add_js,
        patch.object(frontend, "remove_extra_js_url") as remove_js,
    ):
        assert await hass.config_entries.async_setup(entry1.entry_id)
        entry2.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry2.entry_id)
        await hass.async_block_till_done()
        assert [c.args[1] for c in add_js.call_args_list] == expected

        # Unloading the first entry keeps frontend registered for the second entry.
        assert await hass.config_entries.async_unload(entry1.entry_id)
        await hass.async_block_till_done()
        remove_js.assert_not_called()

        # Unloading the last remaining entry cleans up the extra JS URLs.
        assert await hass.config_entries.async_unload(entry2.entry_id)
        await hass.async_block_till_done()
        assert [c.args[1] for c in remove_js.call_args_list] == expected

        # Reloading an entry re-registers the extra JS URLs cleanly.
        assert await hass.config_entries.async_setup(entry1.entry_id)
        await hass.async_block_till_done()
        assert add_js.call_count == len(expected) * 2
        assert await hass.config_entries.async_unload(entry1.entry_id)
        await hass.async_block_till_done()
