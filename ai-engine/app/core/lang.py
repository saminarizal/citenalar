"""Deteksi bahasa sederhana untuk klaim (Indonesia vs Inggris), tanpa model dan tanpa jaringan.

Dipakai untuk memilih NLI multibahasa bagi klaim berbahasa Indonesia. Cara kerja: hitung kata fungsi yang khas
untuk tiap bahasa; yang lebih banyak menang. Klaim pendek tanpa kata fungsi dianggap "unknown" dan memakai NLI
aktif biasa.
"""

from __future__ import annotations

import re
from typing import Literal

_WORD = re.compile(r"[a-zA-Z]+")

ID_WORDS = frozenset(
    """yang dan di ke dari pada untuk dengan oleh dalam adalah ini itu tersebut sebagai atau juga tidak
    akan dapat bisa lebih karena sehingga bahwa serta antara terhadap secara telah sudah belum masih
    namun tetapi jika maka para setiap semua beberapa banyak hanya sangat menjadi merupakan
    yaitu yakni oleh melalui tentang hingga sejak agar supaya ketika saat kami kita mereka
    menunjukkan meningkatkan menurunkan penelitian hasil memiliki digunakan dilakukan berdasarkan""".split()
)
EN_WORDS = frozenset(
    """the and of to in for with by from on at is are was were be been being this that these those
    it its as or not no can may might will would should which who whom whose than then also such
    into over under between among because while however therefore thus has have had do does did
    increase increases increased decrease reduces reduced shows showed study studies results""".split()
)


def detect_lang(text: str) -> Literal["id", "en", "unknown"]:
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return "unknown"
    n_id = sum(w in ID_WORDS for w in words)
    n_en = sum(w in EN_WORDS for w in words)
    if n_id == n_en:
        return "unknown"
    return "id" if n_id > n_en else "en"
