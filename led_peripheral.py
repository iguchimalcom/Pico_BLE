# PiCockpit.com
"""Raspberry Pi Pico W 用 BLE ペリフェラル (Nordic UART Service 互換) サンプル。

セントラル (スマホの BLE ターミナルアプリなど) からの接続を待ち受け、

* 接続中はオンボード LED を点灯させる
* 1 秒ごとにカウンタ文字列 ("0_", "1_", ...) を Notify で送信する
* セントラルから書き込まれたデータを受信してコンソールと OLED の両方へ表示する

という動作を行う。実行には BLE 対応の MicroPython ファームウェア
(Pico W / Pico 2 W) と、同じディレクトリに置いた ble_advertising.py、
Pico の lib/ に導入済みの ssd1306.py ドライバ (SDA=GP4 / SCL=GP5 で接続した
SSD1306 OLED 用) が必要。
"""

import bluetooth
import random
import struct
import time
from machine import Pin
from ble_advertising import advertising_payload

from micropython import const

# Pico W ではオンボード LED は GPIO 番号ではなく "LED" という別名で指定する
# (無線チップ側にぶら下がっているため、Pico の GPIO25 直結とは異なる)。
led_onboard = Pin("LED", Pin.OUT)

# --- BLE.irq() コールバックに渡されるイベント番号 ---
_IRQ_CENTRAL_CONNECT = const(1)     # セントラルが接続してきた
_IRQ_CENTRAL_DISCONNECT = const(2)  # セントラルが切断した
_IRQ_GATTS_WRITE = const(3)         # セントラルがキャラクタリスティックへ書き込んだ

# --- キャラクタリスティックのプロパティ (GATT フラグ) ---
_FLAG_READ = const(0x0002)              # セントラルからの読み出しを許可
_FLAG_WRITE_NO_RESPONSE = const(0x0004) # 応答なし書き込みを許可 (Write Without Response)
_FLAG_WRITE = const(0x0008)             # 応答あり書き込みを許可 (Write Request)
_FLAG_NOTIFY = const(0x0010)            # サーバ側からの Notify 送信を許可

# --- Nordic UART Service (NUS) の UUID 定義 ---
# TX / RX の向きはセントラル (スマホ側) から見た呼び名ではなく、
# ペリフェラル (この Pico) から見た向きで命名されている点に注意。
_UART_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
_UART_TX = (
    # Pico → セントラルへ送る側。Notify で通知する。
    bluetooth.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E"),
    _FLAG_READ | _FLAG_NOTIFY,
)
_UART_RX = (
    # セントラル → Pico へ送られてくる側。書き込みを受け付ける。
    bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E"),
    _FLAG_WRITE | _FLAG_WRITE_NO_RESPONSE,
)
# サービス定義は (サービス UUID, (キャラクタリスティック定義, ...)) というタプル。
_UART_SERVICE = (
    _UART_UUID,
    (_UART_TX, _UART_RX),
)

# RX の受信バッファサイズ。既定 (実質 20 バイト前後) のままだと OLED に表示する
# ようなある程度の長さのテキストが途中で切り詰められてしまうため拡張する。
_RX_BUFFER_SIZE = const(200)


class BLESimplePeripheral:
    """NUS 互換のシンプルな BLE ペリフェラル。

    インスタンス化するだけで GATT サービスの登録とアドバタイジング開始まで行う。
    """

    def __init__(self, ble, name="mpy-uart"):
        """BLE を有効化し、UART サービスを登録してアドバタイジングを開始する。

        Args:
            ble: bluetooth.BLE() のインスタンス。
            name: アドバタイズするデバイス名。セントラル側のスキャン結果に表示される。
        """
        self._ble = ble
        self._ble.active(True)          # BLE スタックを起動 (これを忘れると以降の呼び出しが失敗する)
        self._ble.irq(self._irq)        # 接続 / 切断 / 書き込みイベントのハンドラを登録
        # 登録したキャラクタリスティックのハンドル (値の読み書きに使う ID) を受け取る。
        # 戻り値はサービスごとのタプルの入れ子なので、((tx, rx),) の形で分解する。
        ((self._handle_tx, self._handle_rx),) = self._ble.gatts_register_services((_UART_SERVICE,))
        self._ble.gatts_set_buffer(self._handle_rx, _RX_BUFFER_SIZE)
        self._connections = set()       # 現在接続中のセントラルのコネクションハンドル
        self._write_callback = None     # 受信時に呼び出すユーザ定義コールバック
        self._payload = advertising_payload(name=name, services=[_UART_UUID])
        self._advertise()

    def _irq(self, event, data):
        """BLE スタックから呼ばれる割り込みハンドラ。

        割り込みコンテキストで実行されるため、重い処理やメモリ確保は避けること。
        """
        if event == _IRQ_CENTRAL_CONNECT:
            conn_handle, _, _ = data
            print("New connection", conn_handle)
            self._connections.add(conn_handle)
        elif event == _IRQ_CENTRAL_DISCONNECT:
            conn_handle, _, _ = data
            print("Disconnected", conn_handle)
            self._connections.remove(conn_handle)
            # 切断されるとアドバタイジングも止まるので、再度開始して次の接続を待つ。
            self._advertise()
            led_onboard.off()
        elif event == _IRQ_GATTS_WRITE:
            conn_handle, value_handle = data
            value = self._ble.gatts_read(value_handle)
            # RX キャラクタリスティックへの書き込みだけをユーザコールバックへ渡す。
            if value_handle == self._handle_rx and self._write_callback:
                self._write_callback(value)

    def send(self, data):
        """接続中のすべてのセントラルへ Notify でデータを送る。

        1 回の Notify で送れるのは MTU - 3 バイト (既定では 20 バイト) までなので、
        長いデータを送る場合は呼び出し側で分割する必要がある。
        """
        for conn_handle in self._connections:
            self._ble.gatts_notify(conn_handle, self._handle_tx, data)

    def is_connected(self):
        """1 台以上のセントラルと接続中なら True を返す。"""
        return len(self._connections) > 0

    def _advertise(self, interval_us=500000):
        """アドバタイジングを開始する。

        Args:
            interval_us: アドバタイジング間隔 [マイクロ秒]。既定は 500ms。
                短くすると発見されやすくなるが消費電力が増える。
        """
        print("Starting advertising")
        self._ble.gap_advertise(interval_us, adv_data=self._payload)

    def on_write(self, callback):
        """セントラルからデータを受信したときに呼ばれるコールバックを登録する。

        コールバックは受信データ (bytes) を 1 つだけ引数に取る。
        """
        self._write_callback = callback


def demo():
    """接続待ち受け → LED 点灯 → カウンタ送信、を繰り返すデモループ。"""
    from oled_display import OLEDDisplay  # 遅延インポート (未使用時に読み込まないため)

    ble = bluetooth.BLE()
    p = BLESimplePeripheral(ble)
    oled = OLEDDisplay()

    def on_rx(v):
        """セントラルから受信したデータをコンソールと OLED の両方へ表示する。"""
        print("RX", v)
        oled.show_text(v)

    p.on_write(on_rx)

    i = 0
    while True:
        if p.is_connected():
            led_onboard.on()
            # 1 サイクルにつき 3 個続けて送り、Notify がまとめて届く様子を確認する。
            for _ in range(3):
                data = str(i) + "_"
                print("TX", data)
                p.send(data)
                i += 1
        # 未接続のときは何もせず待つ。接続 / 切断の処理は _irq() 側で行われる。
        time.sleep_ms(1000)


if __name__ == "__main__":
    # このファイルを直接実行したときだけ demo() を動かす (import 時は実行されない)。
    demo()
