"""Config flow for MBus Reader integration."""
import logging
from typing import Any

import serial.tools.list_ports
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
import homeassistant.helpers.config_validation as cv  # Import cv for validators

from .const import (
    DOMAIN,
    CONF_SERIAL_PORT,
    CONF_BAUDRATE,
    CONF_UPDATE_INTERVAL,
    CONF_PRIMARY_ADDRESS,
    DEFAULT_BAUDRATE,
    DEFAULT_UPDATE_INTERVAL,
    DEFAULT_PRIMARY_ADDRESS,
)

_LOGGER = logging.getLogger(__name__)

class MBusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for MBus Reader."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors = {}

        # Get list of serial ports
        ports = await self.hass.async_add_executor_job(
            serial.tools.list_ports.comports
        )
        port_names = [port.device for port in ports]

        # Define the data schema without vol.Range for primary_address
        data_schema = vol.Schema({
            vol.Required(CONF_SERIAL_PORT): vol.In(port_names),
            vol.Required(CONF_BAUDRATE, default=DEFAULT_BAUDRATE): vol.In(
                [300, 2400, 9600]
            ),
            vol.Required(CONF_UPDATE_INTERVAL, default=DEFAULT_UPDATE_INTERVAL): cv.positive_int,
            vol.Required(CONF_PRIMARY_ADDRESS, default=DEFAULT_PRIMARY_ADDRESS): cv.positive_int,
        })

        if user_input is not None:
            primary_address = user_input[CONF_PRIMARY_ADDRESS]
            update_interval = user_input[CONF_UPDATE_INTERVAL]

            # Validate primary_address and update_interval manually
            if not 1 <= primary_address <= 255:
                errors[CONF_PRIMARY_ADDRESS] = "invalid_primary_address"
            elif not 60 <= update_interval <= 3600:
                errors[CONF_UPDATE_INTERVAL] = "invalid_update_interval"
            else:
                try:
                    # Test serial connection
                    await self.hass.async_add_executor_job(
                        self._test_connection,
                        user_input[CONF_SERIAL_PORT],
                        user_input[CONF_BAUDRATE]
                    )

                    return self.async_create_entry(
                        title=f"MBus Serial GW ({user_input[CONF_SERIAL_PORT]})",
                        data=user_input
                    )
                except serial.SerialException:
                    errors["base"] = "cannot_connect"
                except Exception:  # pylint: disable=broad-except
                    _LOGGER.exception("Unexpected exception")
                    errors["base"] = "unknown"

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )

    def _test_connection(self, port: str, baudrate: int) -> None:
        """Test if we can connect to the serial port."""
        ser = serial.Serial(port, baudrate, timeout=2)
        ser.close()