"""Aynı girdilerle yinelenen hesaplarda ortak hazırlığı bir kez yapmak (G-1294, G-1295).

Çağıran boş bir sözlük (`shared`) açar ve aynı girdilerle yaptığı çağrılara verir: hazırlık ilk çağrıda oraya yazılır,
sonrakiler yeniden hesaplamaz. Sözlük çağıranındır ve işi bitince atılır; modül düzeyinde saklanmaz. Sözlük
kullanılırken girdi tabloları değiştirilmemelidir (saklananlar onlardan kurulur, bir kısmı onların belleğine bakar).
"""

from typing import Callable


def same_inputs(shared: dict | None, name: str, inputs: tuple) -> None:
    """`shared` ilk kullanıldığı girdilere aittir: başka nesnelerle kullanılırsa ValueError, çünkü içindeki hazırlık o
    girdilerden kurulmuştur ve yanlış hazırlık sessizce kullanılmamalı. Karşılaştırma kimlikledir (eşitlikle değil:
    tabloları karşılaştırmak hazırlığın kendisinden pahalı olurdu)."""
    if shared is not None and any(old is not new for old, new in zip(shared.setdefault(name, inputs), inputs)):
        raise ValueError(f"`shared` başka girdilerle kullanılamaz: içindeki hazırlık önceki çağrının girdilerine ait ({name}).")


def once(shared: dict | None, name: str, compute: Callable):
    """`compute()`; `shared` verilmişse sonuç orada saklanır ve yeniden istenince hesaplanmadan döner. Hata veren
    hesap saklanmaz."""
    if shared is None:
        return compute()
    if name not in shared:
        shared[name] = compute()
    return shared[name]
