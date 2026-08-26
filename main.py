# PiCockpit.com
"""起動時のエントリポイント (ディスパッチャ)。

Pico は電源投入時に `main.py` を自動実行する。このファイル自体は
アプリケーションの実装を持たず、`_DISPATCH` テーブルを引いて
「どのアプリを起動するか」を決めるだけの薄いディスパッチャに徹する。

起動するアプリを切り替えるには、下の `APP` を `_DISPATCH` のキーに
書き換えて Pico へ転送し直す (コードの書き換えはこの 1 行だけで済む)。

アプリを追加するときは、

1. 実装を別モジュール (例: `my_app.py`) として用意し、
2. そのモジュールを起動する関数をこのファイルに定義し、
3. `_DISPATCH` にキーと関数の組を追加する

の 3 ステップで登録する。各起動関数の中で `import` しているのは、
選ばれなかったアプリのモジュールを読み込まずに済ませ、
RAM の少ない Pico でメモリを節約するため (遅延インポート)。
"""

# 起動するアプリ。`_DISPATCH` のキーのいずれかを指定する。
APP = "led_peripheral"


def _run_led_peripheral():
    """BLE ペリフェラル (Nordic UART Service 互換) を起動する。

    接続待ち受け → LED 点灯 → カウンタ送信、を繰り返す常駐ループ。
    通常はこの関数から戻ってこない。
    """
    import led_peripheral

    led_peripheral.demo()


def _run_advertising_check():
    """アドバタイジングペイロードの組み立て／解析だけを確認する。

    BLE ハードウェアを起動せずに動くので、ペイロードの中身を
    手元で確認したいときに使う。実行するとすぐ終了する。
    """
    import ble_advertising

    ble_advertising.demo()


# アプリ名 → 起動関数のディスパッチテーブル。
_DISPATCH = {
    "led_peripheral": _run_led_peripheral,
    "advertising_check": _run_advertising_check,
}


def dispatch(name):
    """`name` に対応するアプリを起動する。

    Args:
        name: `_DISPATCH` のキー。

    Raises:
        ValueError: 未登録のアプリ名が指定された場合。利用可能な名前を
            メッセージに含めるので、コンソールを見れば綴り間違いに気づける。
    """
    entry = _DISPATCH.get(name)
    if entry is None:
        raise ValueError(
            "Unknown app: {} (available: {})".format(name, ", ".join(sorted(_DISPATCH)))
        )
    print("Starting app:", name)
    entry()


if __name__ == "__main__":
    # このファイルを直接実行 (= Pico の起動時) したときだけディスパッチする。
    # 他のモジュールから import されたときは何も起動しない。
    dispatch(APP)
