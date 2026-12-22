'''Olasılıksal ve deflated Sharpe (DSR) hesaplama modülü (G-031).'''

import math
from statistics import NormalDist


def probabilistic_sharpe(sr: float, sr_star: float, n: int, skew: float, kurt: float) -> float:
    '''Probabilistic Sharpe Ratio (PSR) hesaplar.

    sr: Dönem başına Sharpe
    sr_star: Karşılaştırma veya eşik Sharpe
    n: Gözlem sayısı
    skew: Çarpıklık
    kurt: Basıklık (normal dağılımda 3)
    '''
    if n <= 1:
        return 0.0
    
    var_term = 1.0 - skew * sr + ((kurt - 1.0) / 4.0) * (sr ** 2)
    if var_term < 0:
        var_term = 0.0
    
    se = math.sqrt(var_term / (n - 1))
    if se == 0.0:
        return 1.0 if sr > sr_star else 0.0
    
    z = (sr - sr_star) / se
    return NormalDist().cdf(z)


def expected_max_sharpe(n_trials: int, var_sr: float) -> float:
    '''Çok sayıda deneme yapıldığında beklenen maksimum Sharpe artışını hesaplar.'''
    if n_trials <= 1 or var_sr <= 0:
        return 0.0
    
    euler_gamma = 0.5772156649
    nd = NormalDist()
    inv1 = nd.inv_cdf(1.0 - 1.0 / n_trials)
    inv2 = nd.inv_cdf(1.0 - 1.0 / (n_trials * math.e))
    
    return math.sqrt(var_sr) * ((1.0 - euler_gamma) * inv1 + euler_gamma * inv2)
