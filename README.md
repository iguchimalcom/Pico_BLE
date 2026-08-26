# Pico_BLE

Raspberry Pi Pico W / Pico 2 W を **BLE ペリフェラル** として動かす MicroPython のサンプルです。
Nordic UART Service (NUS) 互換のサービスを公開し、スマートフォンなどの BLE セントラルと
双方向にテキストをやり取りしながら、接続状態をオンボード LED で表示します。

## 動作の概要

1. 起動すると `mpy-uart` という名前でアドバタイジングを開始します。
2. セントラル (スマホの BLE ターミナルアプリなど) が接続すると、オンボード LED が点灯します。
3. 接続中は 1 秒ごとにカウンタ文字列 (`0_`, `1_`, `2_` …) を Notify で送信します。
4. セントラルから書き込まれたデータは、シリアルコンソールに `RX b'...'` として表示されます。
5. 切断されると LED が消灯し、自動的にアドバタイジングを再開して次の接続を待ちます。

## 必要なもの

| 項目 | 内容 |
| --- | --- |
| ハードウェア | Raspberry Pi Pico W / Pico 2 W (BLE 非搭載の無印 Pico では動きません) |
| ファームウェア | BLE 対応の MicroPython (Pico W 用の公式 `.uf2`) |
| ツール | Thonny、`mpremote`、`rshell` など MicroPython へファイルを転送できるもの |
| セントラル側 | nRF Connect for Mobile、Serial Bluetooth Terminal などの BLE アプリ |

## ファイル構成

| ファイル | 役割 |
| --- | --- |
| `main.py` | Pico の電源投入時に自動実行されるエントリポイント。 |
| `led_peripheral.py` | ペリフェラル本体。`main.py` と**同一内容**です (下記の注意を参照)。 |
| `ble_advertising.py` | アドバタイジングペイロードの組み立て／解析ユーティリティ。MicroPython 公式サンプル由来。 |

> **注意:** `main.py` と `led_peripheral.py` は現状まったく同じ内容です。
> `main.py` は「電源を入れるだけで自動実行される」ため、`led_peripheral.py` は
> Thonny などから手動実行したり内容を確認したりするためのコピーとして残しています。
> 実装を変更する際は **両方のファイルを同じ内容に保ってください**。

## 使い方

1. Pico W に BLE 対応の MicroPython ファームウェアを書き込みます。
2. `ble_advertising.py` と `main.py` を Pico のルートディレクトリへ転送します。

   ```sh
   mpremote cp ble_advertising.py :
   mpremote cp main.py :
   ```

3. Pico をリセット (または USB を挿し直し) すると `main.py` が自動実行され、
   コンソールに `Starting advertising` と表示されます。
4. スマホの BLE アプリでスキャンし、`mpy-uart` に接続します。
5. LED が点灯し、TX キャラクタリスティックの Notify を有効にするとカウンタ文字列が届きます。
   RX キャラクタリスティックへ書き込むと、Pico 側のコンソールに受信内容が表示されます。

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

## 既知の問題

- `ble_advertising.py` の `decode_services()` にある 32bit UUID の展開は、上流サンプルのまま
  `struct.unpack("<d", u)` となっています。本来は `"<I"` が正しく、そのままでは 32bit UUID を
  含むペイロードの解析時に例外になります。16bit / 128bit UUID しか使わない本サンプルでは
  この経路を通りません。

## クレジット

ペリフェラルのコードは [PiCockpit.com](https://picockpit.com/) の Pico W BLE 記事、
`ble_advertising.py` は MicroPython 公式リポジトリの
`examples/bluetooth/ble_advertising.py` をベースにしています。
