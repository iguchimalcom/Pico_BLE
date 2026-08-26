"""SSD1306 OLED (I2C) へテキストを表示するラッパー。

BLE 経由でセントラルから受信したデータを画面に映すために使う。
SSD1306 ドライバ (ssd1306.py) は Pico 側の lib/ に導入済みであることを前提とし、
このリポジトリには含めない。
"""

from machine import I2C, Pin
from ssd1306 import SSD1306_I2C

_I2C_ID = 0        # GP4 (SDA) / GP5 (SCL) は I2C0 のピン
_SDA_PIN = 4
_SCL_PIN = 5
_I2C_FREQ = 400_000

WIDTH = 128    # 表示解像度。128x32 モジュールなら HEIGHT を 32 に変更する。
HEIGHT = 64

_FONT_WIDTH = 8    # framebuf 組み込みフォント (ASCII のみ) の 1 文字あたりのサイズ
_FONT_HEIGHT = 8


class OLEDDisplay:
    """受信テキストを折り返して OLED に表示するだけのシンプルなラッパー。"""

    def __init__(self, i2c_id=_I2C_ID, sda_pin=_SDA_PIN, scl_pin=_SCL_PIN, width=WIDTH, height=HEIGHT):
        i2c = I2C(i2c_id, sda=Pin(sda_pin), scl=Pin(scl_pin), freq=_I2C_FREQ)
        self._oled = SSD1306_I2C(width, height, i2c)
        self._chars_per_line = width // _FONT_WIDTH
        self._max_lines = height // _FONT_HEIGHT

    def show_text(self, data):
        """受信データ (bytes または str) を折り返して画面に表示する。

        画面に収まらない分は切り捨てる (スクロールはしない)。
        """
        text = self._decode(data) if isinstance(data, (bytes, bytearray)) else data
        lines = self._wrap(text)

        self._oled.fill(0)
        for row, line in enumerate(lines):
            self._oled.text(line, 0, row * _FONT_HEIGHT)
        self._oled.show()

    def _wrap(self, text):
        """単語単位の簡易ワードラップで、表示可能な行数ぶんだけ行のリストを作る。"""
        lines = []
        line = ""
        for word in text.split(" "):
            while len(word) > self._chars_per_line:
                # 1 単語が 1 行に収まらない場合は強制的に行の幅で分割する。
                lines.append(word[: self._chars_per_line])
                word = word[self._chars_per_line :]
            candidate = word if not line else line + " " + word
            if len(candidate) <= self._chars_per_line:
                line = candidate
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
        return lines[: self._max_lines]

    @staticmethod
    def _decode(data):
        """BLE から届く bytes は外部入力なので、不正な UTF-8 でも例外にせず表示する。"""
        try:
            return data.decode("utf-8")
        except UnicodeError:
            return "".join(chr(b) if 32 <= b < 127 else "?" for b in data)
