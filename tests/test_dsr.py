'''Olasılıksal ve deflated Sharpe (DSR) testleri (G-031).'''

import pytest

from vela.validation.dsr import (
    probabilistic_sharpe,
    expected_max_sharpe,
)


def test_probabilistic_sharpe_known_values():
    '''Belirli girdilerle Probabilistic Sharpe Ratio (PSR) değerleri doğrulanmalıdır.'''
    psr1 = probabilistic_sharpe(0.1, 0.0, 253, 0.0, 3.0)
    assert pytest.approx(psr1, abs=1e-4) == 0.943346

    psr2 = probabilistic_sharpe(0.05, 0.0, 500, -0.5, 6.0)
    assert pytest.approx(psr2, abs=1e-4) == 0.864668

    psr3 = probabilistic_sharpe(0.1, expected_max_sharpe(10, 0.01), 253, 0.0, 3.0)
    assert pytest.approx(psr3, abs=1e-4) == 0.181444


def test_expected_max_sharpe_known_values():
    '''Beklenen maksimum Sharpe değerleri doğrulanmalıdır.'''
    assert expected_max_sharpe(1, 0.01) == 0.0

    ems10 = expected_max_sharpe(10, 0.01)
    assert pytest.approx(ems10, abs=1e-4) == 0.157460

    ems100 = expected_max_sharpe(100, 0.01)
    assert pytest.approx(ems100, abs=1e-4) == 0.253060
