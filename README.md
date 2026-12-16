# Muller Intuis Home Assistant Integration

A comprehensive Home Assistant integration for Muller Intuis heating systems, providing seamless control of climate, water heaters, and energy monitoring.

## Features

### 🌡️ Climate Control
- **Room-based climate entities** with individual temperature control
- **Multiple HVAC modes**: Heat, Auto, Off
- **Frost Protection (AWAY preset)** - Non-expiring frost-guard mode ("hg"), ideal for long-term-away automations
- **Real-time temperature monitoring** - Current and target temperatures
- **Automatic mode detection** - Manual, scheduled, and frost protection modes
- **Non-expiring manual overrides** - Manual setpoints are sent with a far-future end time, so they persist until explicitly changed instead of silently reverting to the Home schedule after ~48 hours

### 🚿 Water Heater Control
- **Dedicated water heater entities** for hot water management
- **Three operation modes**: Off, Auto, Force-on
- **Module-based control** - Direct API calls to water heater modules (NMW type)
- **Bridge-aware communication** - Proper routing through Zigbee bridges
- **Status monitoring** - Real-time contactor mode and boiler status

### ⚡ Energy Monitoring
- **Room-based energy statistics** for both heating and hot water
- **Cumulative sum statistics** that continue from the last stored value across gaps/outages, rather than resetting to 0
- **Home Assistant Energy Dashboard integration**
- **Historical data backfilling** - Automatic statistics synchronization

### 🏠 System Features
- **Automatic device discovery** - Detects rooms, modules, and device types
- **OAuth2 authentication** with automatic token refresh (1-hour expiry)
- **Real-time status updates** - 30-second polling for responsive control
- **Robust error handling** - Comprehensive logging and error recovery
- **Bridge ID support** - Proper module communication routing

## Installation

> **Note**: This integration does not yet have a config flow, so it can only
> be set up via YAML (see below) — there's no "Add Integration" UI step.
> HACS can still be used to install/update the files; it just won't offer a
> setup wizard afterwards.

### HACS
1. Add this repository as a [custom repository](https://www.hacs.xyz/docs/faq/custom_repositories/) in HACS (it isn't in the default store)
2. Install "Muller Intuis" from HACS
3. Restart Home Assistant
4. Add the YAML configuration below

### Manual Installation
1. Copy the `muller_intuis` folder to your `custom_components` directory
2. Restart Home Assistant
3. Add the YAML configuration below

## Configuration

### YAML Configuration
Add to your `configuration.yaml`:

```yaml
muller_intuis:
  username: your_username
  password: your_password
  client_id: your_client_id
  client_secret: your_client_secret
```

## Entities Created

### Climate Entities
- **Entity ID**: `climate.{room_name}`
- **Features**: Temperature control, HVAC modes, AWAY preset for non-expiring frost protection
- **Attributes**: Current temperature, target temperature, HVAC action

### Water Heater Entities
- **Entity ID**: `water_heater.{room_name}_water_heater`
- **Operation Modes**: Off, Auto, Force On
- **Attributes**: Current operation, availability status

### Energy Statistics
- **Heating Energy**: `muller_intuis:muller_intuis_energy_{home_id}_{room_id}`
- **Hot Water Energy**: `muller_intuis:muller_intuis_hot_water_energy_{home_id}_{room_id}`
- **Integration**: Automatic Home Assistant Energy Dashboard integration

## Device Types Supported

### Climate Modules
- **NMH**: Room heating modules with temperature control
- **FPN**: Muller type designation for heating devices

### Water Heater Modules
- **NMW**: Water heater controller modules
- **NWH**: Alternative water heater module type

### Bridge Modules
- **NMG**: Main gateway/router modules
- **NMR**: Zigbee bridge modules for device communication

## API Integration

### Authentication
- **OAuth2 flow** with automatic token management
- **1-hour token expiry** with automatic refresh
- **Secure credential storage** in Home Assistant

### Data Coordination
- **Configuration data**: One-time fetch of home structure and devices
- **Status updates**: Real-time polling every 30 seconds
- **Energy data**: Historical measurements every hour

### API Endpoints Used
- `/oauth2/token` - Authentication and token refresh
- `/api/homesdata` - Home configuration and device structure
- `/syncapi/v1/homestatus` - Real-time room and module status
- `/syncapi/v1/setstate` - Climate and water heater control
- `/api/gethomemeasure` - Historical energy measurements

## Services

### Climate Services
- `climate.set_temperature` - Set target temperature
- `climate.set_hvac_mode` - Change HVAC mode (heat/auto/off)
- `climate.set_preset_mode` - Set `preset_mode: away` for non-expiring frost protection ("hg"); ideal for a long-term-away automation

### Water Heater Services
- `water_heater.set_operation_mode` - Change water heater mode

## Troubleshooting

### Common Issues

#### Authentication Errors
```
ERROR: Authentication failed
```
**Solution**: Verify username, password, client ID, and client secret

#### Module Detection Issues
```
WARNING: No water heater module found for room
```
**Solution**: Check device logs for module types and bridge assignments

#### Water Heater Shows the Wrong Operation Mode
```
WARNING: Unrecognized water heater contactor_mode '...' for room ...; treating as Off
```
**Solution**: The cloud returned a `contactor_mode` value the integration
doesn't yet map to Off/Auto/Force On (known ones: `off`; `home`/`auto`/
`schedule`; `manual`/`on`/`forced`/`force`/`override`/`temporary_on`).
Check `water_heater.py`'s `_FORCE_ON_MODES`/`_AUTO_MODES` and add the new
value to the appropriate list.

#### Energy Dashboard Shows a Large Negative Spike
This happens if the cumulative sum statistic was ever reset or reseeded
incorrectly (e.g. during an outage, or before the `get_last_statistics`
continuity fix). The integration itself can't fix historical data - use
**Developer Tools → Statistics → Adjust sum** on the affected hour to
correct it manually.

#### Statistics Not Appearing / `HomeAssistantError: Statistics metadata must specify ...`
Means you're on an HA version that added a new required statistics
metadata field this integration didn't yet know about when you hit this.
Check you're on the latest version of the integration and look at the
exact field name in the error to track down which metadata key needs
adding in `sensor.py`.

### Debug Logging
Enable debug logging in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.muller_intuis: debug
```

### Bridge ID Issues
If water heater controls fail:
1. Check that bridge IDs are detected for NMW modules
2. Verify bridge connectivity in module status
3. Review API call structure includes proper bridge routing

## Development

### Architecture
```
muller_intuis/
├── __init__.py              # YAML setup (async_setup) and config-entry setup (async_setup_entry)
├── const.py                 # Constants and configuration
├── coordinator.py           # Data update coordinators
├── models.py                # Data models and API response parsing
├── muller_intuisAPI.py      # API client implementation
├── climate.py               # Climate platform
├── water_heater.py          # Water heater platform
├── sensor.py                # Energy statistics handling
├── services.py              # Statistics-clearing helper (not yet registered as a callable service)
└── manifest.json            # Integration metadata
```

There's no `config_flow.py` yet, so `async_setup_entry` (and the config-entry
code paths it enables) is currently unreachable in practice - see
Installation above.

### Key Classes
- **MullerIntuisConfigCoordinator**: One-time configuration data
- **MullerIntuisDataUpdateCoordinator**: Real-time status updates
- **MullerIntuisEnergyCoordinator**: Historical energy data
- **MullerIntuisEnergyStatisticsHandler**: Energy dashboard integration

### API Client Features
- **Automatic token refresh** - Handles 1-hour token expiry
- **Bridge-aware communication** - Routes commands through proper bridges
- **Error handling** - Comprehensive exception management
- **Cache management** - Intelligent data caching and invalidation

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

### Code Style
- Follow Home Assistant development guidelines
- Formatting/linting/types are enforced via `pre-commit` (black, isort, flake8, mypy) - run `uvx pre-commit run --all-files`
- Include comprehensive logging
- Write docstrings for all methods

### Testing
This project uses [uv](https://docs.astral.sh/uv/) and
[pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component):

```bash
uv sync                # install dependencies (including dev/test group)
uv run pytest          # run the test suite
uvx pre-commit run --all-files   # formatting, lint, type checks
```

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Support

- **Issues**: Report bugs and feature requests on GitHub
- **Discussions**: Community support and questions
- **Documentation**: Additional documentation on the Home Assistant community

## Changelog

### Latest Version
- ✅ **Phantom hot-water statistics**: Fixed bathroom/utility rooms with no real water-heater module getting a second, never-updated `muller_intuis_hot_water_energy_...` statistic series alongside their correct heating one on every restart. If you've restarted before this fix, remove the old phantom entries yourself via Developer Tools → Statistics - this only stops new ones from appearing.
- ✅ **Water heater status reporting**: Fixed Force On reporting as "Off" - the cloud reports `contactor_mode=temporary_on` for a module just set to Force On, but the mapping didn't recognize that value and silently fell back to Off. Unrecognized contactor modes now log a warning instead of defaulting silently.
- ✅ **Non-expiring manual overrides**: Manual setpoints now carry a far-future end time, preventing silent reversion to the Home schedule after ~48 hours
- ✅ **AWAY preset for frost guard**: Renamed from ECO to AWAY to match HA's semantics; use it for long-term-away automations
- ✅ **HA 2026.11 compatibility**: Fixed `mean_type`/`unit_class` statistics metadata requirements, migrated climate/water_heater to `native_*` temperature attributes, and gated device attachment to config-entry setups only
- ✅ **Cumulative sum continuity**: Energy statistics now seed from the last stored value via `get_last_statistics`, instead of resetting to 0 after a gap
- ✅ **Climate Control**: Full HVAC mode support with frost protection
- ✅ **Water Heater Control**: Three-mode operation with bridge routing
- ✅ **OAuth2 Authentication**: Automatic token management
- ✅ **Device Discovery**: Automatic room and module detection
- ✅ **Bridge Support**: Proper module communication routing

### Previous Versions
- Initial climate platform implementation
- Basic API authentication
- Energy sensor prototype

---

**Made with ❤️ for the Home Assistant community**
