"""Test the Bbox config flow."""

from unittest.mock import AsyncMock, patch

import pytest
from bboxpy import BboxException
from bboxpy.exceptions import (
    AuthorizationError,
    HttpRequestError,
    ServiceNotFoundError,
    TimeoutExceededError,
)
from homeassistant import config_entries, setup
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.bbox.const import DOMAIN

from .const import INFO, MOCK_USER_INPUT


@pytest.fixture(autouse=True)
def mock_setup_entry():
    """Override async_setup_entry."""
    with patch("custom_components.bbox.async_setup_entry", return_value=True):
        yield


async def test_form_success(
    hass: HomeAssistant,
) -> None:
    """Test a successful setup flow."""
    await setup.async_setup_component(hass, "persistent_notification", {})

    with patch("custom_components.bbox.config_flow.Bbox") as mock_bbox:
        # Simulate a successful connection and info retrieval
        instance = mock_bbox.return_value
        instance.async_login = AsyncMock()
        instance.device.async_get_bbox_summary = AsyncMock(return_value=INFO)

        # Start the config flow
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "user"
        assert not result.get("errors")

        # Simulate user submitting the form
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            MOCK_USER_INPUT,
        )
        await hass.async_block_till_done()

        # Assert the flow finished and created an entry
        assert result2["type"] == FlowResultType.CREATE_ENTRY
        assert result2["title"] == "Bouygues Bbox"  # From INFO fixture
        assert result2["data"] == MOCK_USER_INPUT
        assert result2["result"].unique_id == "012345678901234"  # From INFO fixture


async def test_form_cannot_connect(hass: HomeAssistant) -> None:
    """Test the flow handles connection errors."""
    await setup.async_setup_component(hass, "persistent_notification", {})

    with patch("custom_components.bbox.config_flow.Bbox") as mock_bbox:
        # Simulate a connection error
        instance = mock_bbox.return_value
        instance.async_login.side_effect = HttpRequestError("Connection failed")

        # Start the flow and submit data
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=MOCK_USER_INPUT,
        )

        # Assert the form is shown again with a connection error
        assert result["type"] == FlowResultType.FORM
        assert result["errors"] == {"base": "cannot_connect"}


async def test_form_invalid_auth(hass: HomeAssistant) -> None:
    """Test the flow handles invalid authentication."""
    await setup.async_setup_component(hass, "persistent_notification", {})

    with patch("custom_components.bbox.config_flow.Bbox") as mock_bbox:
        # Simulate an authentication error
        instance = mock_bbox.return_value
        instance.async_login.side_effect = AuthorizationError("Login error")

        # Start the flow and submit data
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=MOCK_USER_INPUT,
        )

        # Assert the form is shown again with an auth error
        assert result["type"] == FlowResultType.FORM
        assert result["errors"] == {"base": "invalid_auth"}


async def test_form_unknown(hass: HomeAssistant) -> None:
    """Test the flow handles invalid authentication."""
    await setup.async_setup_component(hass, "persistent_notification", {})

    with patch("custom_components.bbox.config_flow.Bbox") as mock_bbox:
        # Simulate an authentication error
        instance = mock_bbox.return_value
        instance.async_login.side_effect = BboxException("Unknown error")

        # Start the flow and submit data
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=MOCK_USER_INPUT,
        )

        # Assert the form is shown again with an auth error
        assert result["type"] == FlowResultType.FORM
        assert result["errors"] == {"base": "unknown"}


async def test_form_already_configured(hass: HomeAssistant) -> None:
    """Test the flow aborts if the device is already configured."""
    # Create a mock entry to simulate existing configuration
    MockConfigEntry(
        domain=DOMAIN, unique_id="012345678901234", data=MOCK_USER_INPUT
    ).add_to_hass(hass)

    with patch("custom_components.bbox.config_flow.Bbox") as mock_bbox:
        # Simulate a successful connection and info retrieval
        instance = mock_bbox.return_value
        instance.async_login = AsyncMock()
        instance.device.async_get_bbox_summary = AsyncMock(return_value=INFO)

        # Start the config flow
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] == FlowResultType.FORM
        assert result["step_id"] == "user"
        assert not result.get("errors")

        # Simulate user submitting the form
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            MOCK_USER_INPUT,
        )
        await hass.async_block_till_done()

        # Assert the flow is aborted
        assert result2["type"] == FlowResultType.ABORT
        assert result2["reason"] == "already_configured"


async def test_form_ip_host_disables_ssl_verification(hass: HomeAssistant) -> None:
    """Test SSL verification is disabled when the host is an IP address."""
    with patch("custom_components.bbox.config_flow.Bbox") as mock_bbox:
        instance = mock_bbox.return_value
        instance.async_login = AsyncMock()
        instance.device.async_get_bbox_summary = AsyncMock(return_value=INFO)

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                **MOCK_USER_INPUT,
                "host": "192.168.1.254",
                "use_tls": True,
                "verify_ssl": True,
            },
        )

    assert result2["type"] == FlowResultType.CREATE_ENTRY
    assert result2["data"]["verify_ssl"] is False
    assert mock_bbox.call_args.kwargs["verify_ssl"] is False


@pytest.mark.parametrize(
    ("serial", "reason", "password"),
    [
        ("012345678901234", "reauth_successful", "new_password"),
        ("another_bbox", "wrong_account", "mock_password"),
    ],
)
async def test_reauth(
    hass: HomeAssistant, serial: str, reason: str, password: str
) -> None:
    """Test the password is updated only for the same Bbox."""
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="012345678901234", data=MOCK_USER_INPUT
    )
    entry.add_to_hass(hass)

    with patch("custom_components.bbox.config_flow.Bbox") as mock_bbox:
        instance = mock_bbox.return_value
        instance.device.async_get_bbox_summary = AsyncMock(
            return_value=[{"device": {"serialnumber": serial}}]
        )
        # The first password is rejected
        instance.async_login = AsyncMock(side_effect=[AuthorizationError("no"), None])

        result = await entry.start_reauth_flow(hass)
        assert result["step_id"] == "reauth_confirm"

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"password": "bad_password"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "invalid_auth"}

        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"password": "new_password"}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert entry.data["password"] == password


@pytest.mark.parametrize(
    ("cause", "error"),
    [
        (HttpRequestError("Domain name not found"), "cannot_connect"),
        (TimeoutExceededError("timeout"), "cannot_connect"),
        (ServiceNotFoundError(404, {}), "cannot_connect"),
        (ServiceNotFoundError(401, ""), "invalid_auth"),
        (AuthorizationError("Authorization failed (401)"), "invalid_auth"),
    ],
)
async def test_login_error_cause(
    hass: HomeAssistant, cause: Exception, error: str
) -> None:
    """Test a network error is not reported as a bad password (issue 163)."""
    # Only the request is mocked, to keep the way bboxpy wraps the login errors
    with patch("bboxpy.Bbox.async_request", side_effect=cause):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": config_entries.SOURCE_USER},
            data=MOCK_USER_INPUT,
        )
    assert result["errors"] == {"base": error}
