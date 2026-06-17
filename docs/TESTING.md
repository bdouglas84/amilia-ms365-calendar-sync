<!-- generated-by: gsd-doc-writer -->
# Testing

## Test Framework and Setup

The project uses **pytest** (`8.3.4`) with **pytest-mock** (`3.14.0`) for mocking support. Both are listed in `requirements-dev.txt`.

Install all dependencies (including dev) before running tests:

```bash
pip install -r requirements-dev.txt
```

No external services, databases, or environment variables are required to run the test suite. All tests are fully offline and use in-process fixtures.

## Running Tests

Run the full test suite from the project root:

```bash
pytest
```

Run a specific test file:

```bash
pytest tests/test_differ.py
pytest tests/test_hasher.py
pytest tests/test_keys.py
```

Run a specific test by name:

```bash
pytest tests/test_differ.py::test_mixed_diff
```

Run with verbose output to see each test name:

```bash
pytest -v
```

## Test File Naming Convention

Test files follow the `test_*.py` naming convention and live in the `tests/` directory at the project root.

| File | Module Under Test | What It Covers |
|---|---|---|
| `tests/test_hasher.py` | `amilia_calendar/sync/hasher.py` | SHA-256 content hash determinism and field sensitivity |
| `tests/test_keys.py` | `amilia_calendar/sync/keys.py` | Composite key derivation per reservation type and UTC normalization |
| `tests/test_differ.py` | `amilia_calendar/sync/differ.py` | Three-way diff logic: create / update / delete / skip decisions |

## Shared Fixtures

Fixtures are defined in `tests/conftest.py` and are automatically available to all test files.

Fixture data is loaded from `tests/fixtures/sample_reservations.json`, which contains one representative reservation of each type:

| Fixture | Reservation Type | State |
|---|---|---|
| `rental_contract` | `RentalContract` | Active |
| `admin_booking` | `AdminBooking` | Active |
| `facility_booking` | `FacilityBooking` | Active |
| `activity` | `Activity` | Active |
| `cancelled_contract` | `RentalContract` | `IsCancelled=True` |
| `client_reservation` | `ClientReservation` | Active |

Tests that do not need fixture data construct `Reservation` objects directly via `Reservation.model_validate()` with inline dictionaries.

## Writing New Tests

1. Create a file named `test_<module>.py` in the `tests/` directory.
2. Import the module under test and any shared fixtures from `conftest.py` by name — pytest injects them automatically.
3. For reservation objects, use `Reservation.model_validate(dict)` to build test inputs without hitting the Amilia API.
4. Use `caplog` (built-in pytest fixture) to assert on log output for warning and error paths, as demonstrated in `test_keys.py`.

## Coverage Requirements

No coverage threshold is configured. There is no `.nycrc`, `c8` config, or `pytest-cov` setup in `requirements-dev.txt` or any pytest config file.

## CI Integration

No CI pipeline is configured for this project. There are no `.github/workflows/` files. Tests are run manually from the developer's local environment.
