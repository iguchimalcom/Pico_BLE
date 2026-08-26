"""BLE アドバタイジングペイロードの生成・解析ユーティリティ。

MicroPython 公式サンプル (micropython/examples/bluetooth/ble_advertising.py) 由来。
Bluetooth Core Specification の「Advertising Data (AD) 構造」を組み立て／読み出しする。

AD 構造は次の 3 つのフィールドの繰り返しで表現される::

    +--------+----------+---------------------+
    | Length | AD Type  | AD Data (Length-1)  |
    +--------+----------+---------------------+
      1 byte   1 byte     Length - 1 bytes

Length には AD Type の 1 バイトも含まれる点に注意 (= データ長 + 1)。
アドバタイジングパケットのペイロードは最大 31 バイトなので、
名前や UUID を詰め込みすぎると gap_advertise() が失敗する。
"""

from micropython import const
import struct
import bluetooth

# --- AD Type の定義 (Bluetooth SIG "Assigned Numbers" より) ---
_ADV_TYPE_FLAGS = const(0x01)              # 検出モード / BR-EDR 対応可否のフラグ
_ADV_TYPE_NAME = const(0x09)               # デバイス名 (Complete Local Name)
_ADV_TYPE_UUID16_COMPLETE = const(0x3)     # 16bit UUID のリスト (完全版)
_ADV_TYPE_UUID32_COMPLETE = const(0x5)     # 32bit UUID のリスト (完全版)
_ADV_TYPE_UUID128_COMPLETE = const(0x7)    # 128bit UUID のリスト (完全版)
_ADV_TYPE_UUID16_MORE = const(0x2)         # 16bit UUID のリスト (一部のみ)
_ADV_TYPE_UUID32_MORE = const(0x4)         # 32bit UUID のリスト (一部のみ)
_ADV_TYPE_UUID128_MORE = const(0x6)        # 128bit UUID のリスト (一部のみ)
_ADV_TYPE_APPEARANCE = const(0x19)         # 外観 (アイコン種別) のコード


def advertising_payload(limited_disc=False, br_edr=False, name=None, services=None, appearance=0):
    """アドバタイジングパケット用のペイロード (bytearray) を組み立てて返す。

    Args:
        limited_disc: True で「限定検出モード」、False で「一般検出モード」。
        br_edr: True で BR/EDR (Classic Bluetooth) 対応を示す。Pico W は BLE のみなので通常 False。
        name: アドバタイズするデバイス名。None なら名前を載せない。
        services: bluetooth.UUID のリスト。バイト長を見て 16/32/128bit を自動判別する。
        appearance: 外観コード (0 なら載せない)。

    Returns:
        bytearray: gap_advertise() の adv_data にそのまま渡せるペイロード。
    """
    payload = bytearray()

    def _append(adv_type, value):
        """1 つの AD 構造 (Length, AD Type, AD Data) を payload の末尾に追加する。"""
        nonlocal payload
        # Length は「AD Type 1 バイト + データ長」なので len(value) + 1。
        payload += struct.pack("BB", len(value) + 1, adv_type) + value

    # Flags は必須。下位ビットで検出モード、0x04 で「BR/EDR 非対応 (= BLE 専用)」を示す。
    _append(
        _ADV_TYPE_FLAGS,
        struct.pack("B", (0x01 if limited_disc else 0x02) + (0x18 if br_edr else 0x04)),
    )

    if name:
        _append(_ADV_TYPE_NAME, name)

    if services:
        # bytes(uuid) の長さで UUID のビット幅を判定して、対応する AD Type で載せる。
        for uuid in services:
            b = bytes(uuid)
            if len(b) == 2:
                _append(_ADV_TYPE_UUID16_COMPLETE, b)
            elif len(b) == 4:
                _append(_ADV_TYPE_UUID32_COMPLETE, b)
            elif len(b) == 16:
                _append(_ADV_TYPE_UUID128_COMPLETE, b)

    if appearance:
        # 外観コードはリトルエンディアンの 16bit。
        _append(_ADV_TYPE_APPEARANCE, struct.pack("<h", appearance))

    return payload


def decode_field(payload, adv_type):
    """ペイロードから指定 AD Type のデータ部だけを取り出してリストで返す。

    同じ AD Type が複数回現れる可能性があるため、戻り値はリスト。
    見つからなければ空リストを返す。
    """
    i = 0
    result = []
    while i + 1 < len(payload):
        # payload[i] が Length、payload[i + 1] が AD Type。
        if payload[i + 1] == adv_type:
            # データ部は AD Type の次から、Length - 1 バイト分。
            result.append(payload[i + 2 : i + payload[i] + 1])
        # 次の AD 構造の先頭へ (Length バイト自身の 1 を足す)。
        i += 1 + payload[i]
    return result


def decode_name(payload):
    """ペイロードからデバイス名を取り出す。名前が無ければ空文字を返す。"""
    n = decode_field(payload, _ADV_TYPE_NAME)
    return str(n[0], "utf-8") if n else ""


def decode_services(payload):
    """ペイロードからサービス UUID を取り出し、bluetooth.UUID のリストで返す。"""
    services = []
    for u in decode_field(payload, _ADV_TYPE_UUID16_COMPLETE):
        services.append(bluetooth.UUID(struct.unpack("<h", u)[0]))
    for u in decode_field(payload, _ADV_TYPE_UUID32_COMPLETE):
        # NOTE: 上流サンプルのまま。本来 32bit なら "<I" が正しく、"<d" (double, 8 バイト)
        #       では 4 バイトのデータを unpack できず例外になる。32bit UUID を使う場合は要修正。
        services.append(bluetooth.UUID(struct.unpack("<d", u)[0]))
    for u in decode_field(payload, _ADV_TYPE_UUID128_COMPLETE):
        # 128bit UUID はバイト列のまま UUID に渡せる。
        services.append(bluetooth.UUID(u))
    return services


def demo():
    """このモジュール単体の動作確認。生成したペイロードを再度デコードして表示する。"""
    payload = advertising_payload(
        name="micropython",
        services=[bluetooth.UUID(0x181A), bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")],
    )
    print(payload)
    print(decode_name(payload))
    print(decode_services(payload))


if __name__ == "__main__":
    # このファイルを直接実行したときだけ demo() を動かす (import 時は実行されない)。
    demo()
