# Pico_BLE

Raspberry Pi Pico W / Pico 2 W を **BLE ペリフェラル** として動かす MicroPython のサンプルです。
Nordic UART Service (NUS) 互換のサービスを公開し、スマートフォンなどの BLE セントラルと
双方向にテキストをやり取りしながら、接続状態をオンボード LED で表示します。

## 動作の概要

1. 起動すると `mpy-uart` という名前でアドバタイジングを開始します。
2. セントラル (スマホの BLE ターミナルアプリなど) が接続すると、オンボード LED が点灯します。
3. 接続中は 1 秒ごとにカウンタ文字列 (`0_`, `1_`, `2_` …) を Notify で送信します。
4. セントラルから書き込まれたデータは、シリアルコンソールに `RX b'...'` として表示されるほか、
   I2C 接続した SSD1306 OLED ディスプレイにも表示されます。
5. 切断されると LED が消灯し、自動的にアドバタイジングを再開して次の接続を待ちます。

## 必要なもの

| 項目 | 内容 |
| --- | --- |
| ハードウェア | Raspberry Pi Pico W / Pico 2 W (BLE 非搭載の無印 Pico では動きません) |
| ファームウェア | BLE 対応の MicroPython (Pico W 用の公式 `.uf2`) |
| ディスプレイ | SSD1306 搭載の I2C OLED モジュール (128x64。128x32 なら `oled_display.py` の `HEIGHT` を変更) |
| ドライバ | `ssd1306.py` (Pico の `lib/` に導入済みであること。本リポジトリには含めていません) |
| ツール | Thonny、`mpremote`、`rshell` など MicroPython へファイルを転送できるもの |
| セントラル側 | nRF Connect for Mobile、Serial Bluetooth Terminal などの BLE アプリ |

### OLED の配線

| OLED 側 | Pico 側 | 備考 |
| --- | --- | --- |
| SDA | GP4 | I2C0 の SDA |
| SCL | GP5 | I2C0 の SCL |
| VCC | 3V3 | |
| GND | GND | |

## ファイル構成

| ファイル | 役割 |
| --- | --- |
| `main.py` | 電源投入時に自動実行されるエントリポイント。実装は持たず、起動するアプリをディスパッチテーブルから選んで呼び出すだけの薄い層です。 |
| `led_peripheral.py` | ペリフェラル本体。`BLESimplePeripheral` クラスと `demo()` を提供します。 |
| `ble_advertising.py` | アドバタイジングペイロードの組み立て／解析ユーティリティ。MicroPython 公式サンプル由来。 |
| `oled_display.py` | 受信テキストを OLED へ表示するラッパー。I2C 初期化と折り返し表示を担当します。 |

`main.py` はディスパッチャに徹しているため、アプリの実装を変更するときに触るのは
`led_peripheral.py` などの実装モジュール側だけです。

### 起動するアプリを切り替える

`main.py` 冒頭の `APP` を、`_DISPATCH` に登録されているキーへ書き換えるだけです。

```python
APP = "led_peripheral"   # ← ここだけ変える
```

| キー | 起動する内容 |
| --- | --- |
| `led_peripheral` | BLE ペリフェラル本体。接続待ち受け → LED 点灯 → カウンタ送信の常駐ループ (既定)。 |
| `advertising_check` | アドバタイジングペイロードの組み立て／解析の確認。BLE ハードウェアを使わず、すぐ終了します。 |

未登録の名前を指定した場合は、利用可能なキーを並べた `ValueError` がコンソールに出ます。

### アプリを追加する

1. 実装を別モジュール (例: `my_app.py`) として用意する
2. そのモジュールを起動する関数を `main.py` に定義する
3. `_DISPATCH` にキーと関数の組を追加する

```python
def _run_my_app():
    import my_app          # 遅延インポート

    my_app.main()


_DISPATCH = {
    "led_peripheral": _run_led_peripheral,
    "advertising_check": _run_advertising_check,
    "my_app": _run_my_app,
}
```

各起動関数の中で `import` しているのは、選ばれなかったアプリのモジュールを
読み込まずに済ませ、RAM の少ない Pico でメモリを節約するためです。

## 使い方

1. Pico W に BLE 対応の MicroPython ファームウェアを書き込みます。
2. SSD1306 OLED を「OLED の配線」のとおりに接続し、`ssd1306.py` ドライバを
   あらかじめ Pico の `lib/` に転送しておきます (`mpremote mkdir lib` してから
   `mpremote cp ssd1306.py :lib/` など)。
3. `ble_advertising.py` / `led_peripheral.py` / `oled_display.py` / `main.py` を
   Pico のルートディレクトリへ転送します。

   ```sh
   mpremote cp ble_advertising.py :
   mpremote cp led_peripheral.py :
   mpremote cp oled_display.py :
   mpremote cp main.py :
   ```

4. Pico をリセット (または USB を挿し直し) すると `main.py` が自動実行され、
   コンソールに `Starting app: led_peripheral` に続いて `Starting advertising` と表示されます。
5. スマホの BLE アプリでスキャンし、`mpy-uart` に接続します。
6. LED が点灯し、TX キャラクタリスティックの Notify を有効にするとカウンタ文字列が届きます。
   RX キャラクタリスティックへ書き込むと、Pico 側のコンソールと OLED の両方に受信内容が表示されます。

## BLE サービス仕様 (Nordic UART Service 互換)

TX / RX の向きは **ペリフェラル (Pico) から見た向き**です。
セントラル側から見ると TX が「受信」、RX が「送信」になります。

| 名称 | UUID | プロパティ | 向き |
| --- | --- | --- | --- |
| Service | `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` | — | — |
| TX | `6E400003-B5A3-F393-E0A9-E50E24DCCA9E` | Read / Notify | Pico → セントラル |
| RX | `6E400002-B5A3-F393-E0A9-E50E24DCCA9E` | Write / Write Without Response | セントラル → Pico |

## カスタマイズの勘所

- **デバイス名を変える:** `BLESimplePeripheral(ble, name="好きな名前")` のように渡します。
  ただしアドバタイジングパケットは全体で 31 バイトまでなので、名前が長すぎると
  `gap_advertise()` が失敗します。
- **アドバタイジング間隔を変える:** `_advertise(interval_us=...)` の引数 (既定 500,000µs = 500ms) です。
  短くすると発見されやすくなりますが消費電力が増えます。
- **送信データを変える:** `demo()` 内の `p.send(...)` を差し替えます。1 回の Notify で送れるのは
  MTU − 3 バイト (既定では 20 バイト) までなので、長いデータは分割してください。
- **受信時の処理を変える:** `demo()` 内の `on_rx(v)` を書き換えるか、`p.on_write(自作の関数)` を
  呼び出して差し替えます。
- **OLED の画面サイズを変える:** `oled_display.py` の `WIDTH` / `HEIGHT` を書き換えます。
  1 行あたりの文字数と最大表示行数はこの値から自動的に計算されます。

## 既知の問題

- `ble_advertising.py` の `decode_services()` にある 32bit UUID の展開は、上流サンプルのまま
  `struct.unpack("<d", u)` となっています。本来は `"<I"` が正しく、そのままでは 32bit UUID を
  含むペイロードの解析時に例外になります。16bit / 128bit UUID しか使わない本サンプルでは
  この経路を通りません。

## クレジット

ペリフェラルのコードは [PiCockpit.com](https://picockpit.com/) の Pico W BLE 記事、
`ble_advertising.py` は MicroPython 公式リポジトリの
`examples/bluetooth/ble_advertising.py` をベースにしています。
